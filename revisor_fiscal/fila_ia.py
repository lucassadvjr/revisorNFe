"""Fila de pareceres persistida na mesma linha da revisão e processada fora do HTTP."""
from contextlib import closing
import json
import logging
from multiprocessing import get_context
from pathlib import Path
import sqlite3
from threading import Event
from time import time, perf_counter
from uuid import uuid4
from .banco import conectar

from .llm_analyzer import AnalisadorContextual, ParecerIndisponivel
from .lotes_parecer import gerar_por_grupos


LIMITE_SEM_PROGRESSO = 300
MAX_TENTATIVAS = 4


def novo(analisador: AnalisadorContextual) -> dict:
    """Cria o pedido que acompanha a transação de inserção da revisão."""
    return dict(estado="pendente", provedor=analisador.provedor, modelo=analisador.modelo,
                tentativas=0, disponivel=0)


def aviso_configuracao(fila: dict, analisador: AnalisadorContextual | None) -> str | None:
    """Explica como restaurar a configuração necessária para um pedido aberto."""
    if fila["estado"] == "concluido":
        return None
    if analisador and (analisador.provedor, analisador.modelo) == (fila["provedor"], fila["modelo"]):
        return None
    if fila["estado"] == "executando" and fila["disponivel"] > time():
        return None
    return (f"Este pedido usa {fila['provedor']} / {fila['modelo']}. "
            "Aplique esse provedor e modelo na configuração de IA para continuar.")


def reservar(caminho: Path, analisador: AnalisadorContextual) -> tuple[int, dict] | None:
    """Reserva atomicamente um trabalho compatível, inclusive após expiração."""
    agora = time()
    with closing(conectar(caminho)) as banco, banco:
        banco.execute("BEGIN IMMEDIATE")
        linha = banco.execute("""
            SELECT id, resultado FROM revisoes
            WHERE json_extract(resultado,'$.fila_ia.estado') IN ('pendente','aguardando','executando')
              AND json_extract(resultado,'$.fila_ia.disponivel') <= ?
              AND json_extract(resultado,'$.fila_ia.provedor') = ?
              AND json_extract(resultado,'$.fila_ia.modelo') = ?
            ORDER BY id LIMIT 1
        """, (agora, analisador.provedor, analisador.modelo)).fetchone()
        if not linha:
            return None
        numero, bruto = linha
        dados = json.loads(bruto)
        fila = dados["fila_ia"]
        fila.update(estado="executando", reserva=uuid4().hex, disponivel=agora + LIMITE_SEM_PROGRESSO,
                    tentativas=fila["tentativas"] + 1)
        banco.execute("UPDATE revisoes SET resultado=? WHERE id=?", (json.dumps(dados), numero))
        return numero, dados


def processar(caminho: Path, numero: int, dados: dict, analisador: AnalisadorContextual, concorrencia: int = 1) -> None:
    """Grava grupos e resultado somente enquanto a reserva pertence ao processo."""
    fila = dados["fila_ia"]
    token = fila["reserva"]
    versao_inicial = dados.get("versao_conferencias", 0)
    def salvar() -> None:
        if fila["estado"] == "executando":
            fila["disponivel"] = time() + LIMITE_SEM_PROGRESSO
        with closing(conectar(caminho)) as banco, banco:
            payload = json.dumps(dados, ensure_ascii=False)
            mudou = banco.execute("""UPDATE revisoes
                SET resultado=CASE
                    WHEN COALESCE(json_extract(resultado,'$.versao_conferencias'),0) <> ?
                    THEN json_set(?, '$.versao_conferencias',
                         json_extract(resultado,'$.versao_conferencias'),
                         '$.estado_validacao_parecer','desatualizado')
                    ELSE ? END
                WHERE id=? AND json_extract(resultado,'$.fila_ia.reserva')=?""",
                (versao_inicial, payload, payload, numero, token)).rowcount
            if not mudou:
                raise RuntimeError("Reserva do parecer expirada.")
    inicio = perf_counter()
    try:
        texto, fontes = gerar_por_grupos(dados, analisador, salvar, concorrencia=concorrencia)
    except ParecerIndisponivel as exc:
        dados["aviso_parecer"] = str(exc)
        if dados.get("parecer_deterministico"):
            dados.update(parecer=dados["parecer_deterministico"], fontes_citadas=[],
                         origem_parecer="pendente", modelo_parecer="regras determinísticas; interpretação pendente",
                         estado_validacao_parecer="inconsistente")
        atraso = getattr(exc, "espera", None)
        if atraso is not None and fila["tentativas"] < MAX_TENTATIVAS:
            fila.update(estado="aguardando", disponivel=time() + atraso * 2 ** (fila["tentativas"] - 1))
        else:
            fila.update(estado="interrompido", disponivel=0)
    else:
        dados.update(parecer=texto, fontes_citadas=fontes,
                     origem_parecer=analisador.provedor if dados.get("parecer_usa_ia") else "motor",
                     modelo_parecer=analisador.modelo if dados.get("parecer_usa_ia") else "regras determinísticas",
                     estado_validacao_parecer="consistente")
        dados.setdefault("tempos_segundos", {})["parecer"] = round(perf_counter() - inicio, 3)
        dados.pop("aviso_parecer", None)
        fila.update(estado="concluido", disponivel=0)
    fila.pop("reserva")
    salvar()


def _recuperar_processo(caminho: Path, numero: int, token: str, *, expirou: bool) -> None:
    """Reagenda a reserva abandonada usando o último progresso salvo."""
    with closing(conectar(caminho)) as banco, banco:
        banco.execute("BEGIN IMMEDIATE")
        linha = banco.execute("SELECT resultado FROM revisoes WHERE id=?", (numero,)).fetchone()
        if linha is None:
            return
        dados = json.loads(linha[0])
        fila = dados.get("fila_ia", {})
        if fila.get("reserva") != token or fila.get("estado") != "executando":
            return
        fila.pop("reserva")
        tentar = fila["tentativas"] < MAX_TENTATIVAS
        fila.update(estado="aguardando" if tentar else "interrompido",
                    disponivel=time() + 15 * 2 ** (fila["tentativas"] - 1) if tentar else 0)
        motivo = "O parecer excedeu o tempo sem progresso." if expirou else "O processo do parecer foi encerrado."
        dados["aviso_parecer"] = motivo + (" A fila retomará os grupos pendentes." if tentar else " Limite de tentativas atingido.")
        banco.execute("UPDATE revisoes SET resultado=? WHERE id=?", (json.dumps(dados), numero))


def _reserva_expirada(caminho: Path, numero: int, token: str) -> bool:
    with closing(conectar(caminho)) as banco:
        return banco.execute("""SELECT 1 FROM revisoes WHERE id=?
            AND json_extract(resultado,'$.fila_ia.reserva')=?
            AND json_extract(resultado,'$.fila_ia.estado')='executando'
            AND json_extract(resultado,'$.fila_ia.disponivel')<=?""",
            (numero, token, time())).fetchone() is not None


def despachar(caminho: Path, configuracao, parar: Event, concorrencia: int = 1) -> None:
    """Executa um processo por revisão, compartilhando a configuração atual do painel."""
    while not parar.wait(1):
        analisador = configuracao.analisador
        if not analisador or not configuracao.geracao.acquire(blocking=False):
            continue
        try:
            trabalho = reservar(caminho, analisador)
            if trabalho:
                processo = get_context("spawn").Process(target=processar,
                    args=(caminho, *trabalho, analisador, concorrencia), daemon=True)
                processo.start()
                numero, dados = trabalho
                token = dados["fila_ia"]["reserva"]
                expirou = False
                try:
                    while processo.is_alive() and not parar.is_set():
                        processo.join(timeout=1)
                        if processo.is_alive() and _reserva_expirada(caminho, numero, token):
                            expirou = True
                            break
                finally:
                    if processo.is_alive():
                        processo.kill()
                    processo.join()
                    processo.close()
                    _recuperar_processo(caminho, numero, token, expirou=expirou)
        except (sqlite3.Error, OSError):
            logging.exception("Falha ao despachar parecer")
        finally:
            configuracao.geracao.release()
