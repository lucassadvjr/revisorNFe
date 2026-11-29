import sqlite3
from revisor_fiscal.backup import copiar
from revisor_fiscal.fila_ia import novo, reservar, processar
from revisor_fiscal.historico import Historico
from revisor_fiscal.llm_analyzer import FalhaTemporaria
import pytest


class Modelo:
    modelo = provedor = "teste"

    def gerar_contextual(self, dados):
        return "Conferido.", []


def test_backup_retomada_e_reserva_exclusiva(tmp_path):
    caminho = tmp_path / "piloto.db"
    h = Historico(caminho)
    modelo = Modelo()
    n = h.salvar({"itens": [{"numero": 1}], "alertas": ["A"], "fila_ia": novo(modelo)}, "2026-11-01", "SP")
    h.conferir(n, ["A"], True, "correto")
    antigo = reservar(caminho, modelo)
    assert reservar(caminho, modelo) is None
    copia = tmp_path / "restaurado.db"
    copiar(caminho, copia)
    with pytest.raises(FileExistsError):
        copiar(caminho, copia)
    with sqlite3.connect(copia) as db:
        db.execute("UPDATE revisoes SET resultado=json_set(resultado,'$.fila_ia.disponivel',0)")
    atual = reservar(copia, modelo)
    with pytest.raises(RuntimeError, match="expirada"):
        processar(copia, *antigo, modelo)
    from multiprocessing import get_context
    processo = get_context("spawn").Process(target=processar, args=(copia, *atual, modelo))
    processo.start()
    processo.join(15)
    assert processo.exitcode == 0
    processo.close()
    restaurado = Historico(copia).obter(n)
    assert restaurado["fila_ia"]["estado"] == "concluido"
    assert restaurado["decisoes_alertas"]["A"] == "correto"
    assert h.obter(n)["fila_ia"]["estado"] == "executando"


def test_falha_temporaria_persiste_espera(tmp_path):
    class Ocupado(Modelo):
        def gerar_contextual(self, dados):
            raise FalhaTemporaria("HTTP 429", 120)
    caminho = tmp_path / "fila.db"
    h = Historico(caminho)
    modelo = Ocupado()
    n = h.salvar({"itens": [{"numero": 1}], "fila_ia": novo(modelo)}, "2026-11-01", "SP")
    processar(caminho, *reservar(caminho, modelo), modelo)
    assert h.obter(n)["fila_ia"]["estado"] == "aguardando"
    assert reservar(caminho, modelo) is None

def test_pedido_aguarda_modelo_original_apos_reinicio(tmp_path):
    from revisor_fiscal.fila_ia import aviso_configuracao
    caminho = tmp_path / "fila.db"
    h = Historico(caminho)
    modelo = Modelo()
    pedido = novo(modelo)
    numero = h.salvar({"itens": [{"numero": 1}], "fila_ia": pedido}, "2026-11-01", "SP")
    outro = Modelo()
    outro.modelo = "outro"
    assert reservar(caminho, outro) is None
    for ativo in (outro, None):
        assert "teste / teste" in aviso_configuracao(pedido, ativo)
    assert aviso_configuracao(pedido, modelo) is None
    assert reservar(caminho, modelo)[0] == numero

def test_recuperacao_preserva_parciais_e_respeita_limite(tmp_path, monkeypatch):
    from revisor_fiscal import fila_ia

    banco = tmp_path / "fila.db"
    historico = Historico(banco)
    modelo = Modelo()
    parcial = {"grupo": ["Conferido", []]}
    numero = historico.salvar({"fila_ia": novo(modelo), "pareceres_parciais": parcial},
                             "2026-11-01", "SP")
    agora = 1000
    monkeypatch.setattr(fila_ia, "time", lambda: agora)
    for tentativa in range(1, fila_ia.MAX_TENTATIVAS + 1):
        _, dados = reservar(banco, modelo)
        token = dados["fila_ia"]["reserva"]
        assert not fila_ia._reserva_expirada(banco, numero, token)
        agora += fila_ia.LIMITE_SEM_PROGRESSO
        assert fila_ia._reserva_expirada(banco, numero, token)
        fila_ia._recuperar_processo(banco, numero, "reserva-antiga", expirou=True)
        assert historico.obter(numero)["fila_ia"]["estado"] == "executando"
        fila_ia._recuperar_processo(banco, numero, token, expirou=True)
        resultado = historico.obter(numero)
        assert resultado["pareceres_parciais"] == parcial
        assert reservar(banco, modelo) is None
        agora += 120
    assert resultado["fila_ia"]["estado"] == "interrompido"
    assert reservar(banco, modelo) is None
