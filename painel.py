"""Servidor HTTP local do painel de revisão."""
import argparse
import hashlib
from functools import partial
import json
import os
import re
import sqlite3
import subprocess
from dataclasses import asdict, dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Lock, Thread, Event
from revisor_fiscal import fila_ia
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, unquote, urlsplit

from revisor_fiscal.cadastro import Contexto, consultar_cadastro
from revisor_fiscal import credenciais
from revisor_fiscal.models import Regime
from revisor_fiscal.historico import Historico
from revisor_fiscal.embeddings import EmbeddingsIndisponiveis, EmbeddingsOllama
from revisor_fiscal.llm_analyzer import (
    MODELO_GEMINI_PADRAO, AnalisadorComReserva, AnalisadorContextual, AnalisadorFreeLLM, AnalisadorGemini, AnalisadorOllama, ParecerIndisponivel, ParecerInconsistente,
)
from time import perf_counter
from revisor_fiscal.memoria_parecer import MemoriaParecer
from revisor_fiscal.lotes_parecer import gerar_por_grupos
from revisor_fiscal.base_legal import BaseLegal
from revisor_fiscal.cbenef import Edicao, carregar_edicoes
from revisor_fiscal.cest import CatalogoCEST
from revisor_fiscal.parser import XMLInvalido, ler_nfe
from revisor_fiscal.reviewer import revisar
from revisor_fiscal.tolerancias import PADRAO, Tolerancias, carregar_tolerancias

RAIZ = Path(__file__).resolve().parent
CATALOGO_OFICIAL = RAIZ / "cbenef-sp-20260901.json"
LIMITE_XML = 5 * 1024 * 1024
ARQUIVOS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/estilo.css": ("estilo.css", "text/css; charset=utf-8"),
    "/painel.js": ("painel.js", "text/javascript; charset=utf-8"),
}


def _chave_configurada(variavel: str) -> str:
    """Prioriza a chave do projeto e usa o ambiente quando ela está ausente."""
    try:
        linhas = (RAIZ / ".env").read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        linhas = []
    except (OSError, UnicodeError):
        raise ValueError("Não foi possível ler o .env do projeto em UTF-8.") from None
    for linha in linhas:
        nome, separador, valor = linha.partition("=")
        if separador and nome.strip() == variavel:
            valor = valor.strip()
            if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in ("'", '"'):
                valor = valor[1:-1]
            return valor
    return os.getenv(variavel, "").strip()


def _chave_freellm() -> str:
    return _chave_configurada("FREELLM_API_KEY")


def _chave_gemini() -> str:
    return _chave_configurada("GEMINI_API_KEY") or _chave_configurada("GOOGLE_API_KEY")


def _com_reserva(atual: AnalisadorContextual | None) -> AnalisadorContextual | None:
    if isinstance(atual, AnalisadorFreeLLM) and (chave := _chave_gemini()):
        return AnalisadorComReserva(atual, AnalisadorGemini(chave))
    if isinstance(atual, AnalisadorGemini) and (chave := _chave_freellm()):
        return AnalisadorComReserva(atual, AnalisadorFreeLLM(chave))
    return atual


@dataclass
class ConfiguracaoIA:
    analisador: AnalisadorContextual | None = None
    geracao: Lock = field(default_factory=Lock)

    def publica(self) -> dict[str, object]:
        analisador = self.analisador
        return {
            "provedor": analisador.provedor if analisador else "simulado",
            "modelo": analisador.modelo if analisador else "",
            "porta": analisador.porta if isinstance(analisador, AnalisadorOllama) else 11434,
            "gemini_padrao": MODELO_GEMINI_PADRAO,
        }


class PainelHTTP(BaseHTTPRequestHandler):
    def __init__(
        self, *args, edicoes_cbenef: tuple[Edicao, ...] = (),
        historico: Historico | None = None, base_legal: BaseLegal | None = None,
        analisador: AnalisadorContextual | None = None,
        vetorizador: EmbeddingsOllama | None = None,
        configuracao: ConfiguracaoIA | None = None,
        demonstracao: bool = False,
        catalogo_cest: CatalogoCEST | None = None,
        tolerancias: Tolerancias | None = None,
    ) -> None:
        self.edicoes_cbenef = edicoes_cbenef
        self.historico = historico
        self.base_legal = base_legal
        self.configuracao = configuracao if configuracao is not None else ConfiguracaoIA(analisador)
        self.demonstracao = demonstracao
        self.catalogo_cest = catalogo_cest
        self.tolerancias = tolerancias
        self.vetorizador = vetorizador
        super().__init__(*args)

    def _responder(self, status: HTTPStatus, dados: bytes, tipo: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(dados)

    def _json(self, status: HTTPStatus, dados: dict[str, object]) -> None:
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self._responder(status, corpo, "application/json; charset=utf-8")

    def do_GET(self) -> None:
        """Entrega os arquivos estáticos do painel."""
        if consulta := re.fullmatch(r"/api/cnpj/([0-9]{14})(/alternativa)?", self.path):
            fonte = "CNPJ.ws" if consulta[2] else "BrasilAPI"
            try:
                dados = consultar_cadastro(consulta[1], fonte)
            except HTTPError as exc:
                with exc:
                    status, motivo = {
                        403: (HTTPStatus.FORBIDDEN, f"Acesso à consulta recusado (HTTP 403, {fonte})."),
                        404: (HTTPStatus.NOT_FOUND, f"CNPJ não encontrado em {fonte}."),
                        429: (HTTPStatus.TOO_MANY_REQUESTS, f"Limite de consultas de {fonte} atingido. Tente mais tarde."),
                    }.get(exc.code, (HTTPStatus.BAD_GATEWAY, f"{fonte} indisponível."))
                self._json(status, {"mensagem": motivo + " Você pode informar o CNAE manualmente."})
            except (TimeoutError, URLError, OSError) as exc:
                expirou = isinstance(getattr(exc, "reason", exc), TimeoutError)
                motivo = "Tempo de consulta esgotado." if expirou else f"Falha de conexão com {fonte}."
                self._json(HTTPStatus.GATEWAY_TIMEOUT if expirou else HTTPStatus.BAD_GATEWAY,
                           {"mensagem": motivo + " Você pode informar o CNAE manualmente."})
            except ValueError:
                self._json(HTTPStatus.BAD_GATEWAY, {"mensagem": "Resposta cadastral inválida. Informe o CNAE manualmente."})
            else:
                self._json(HTTPStatus.OK, dados)
            return
        if self.path == "/api/configuracao-tolerancias":
            self._configuracao_tolerancias()
            return
        if self.path == "/api/configuracao-ia":
            self._json(HTTPStatus.OK, self.configuracao.publica())
            return
        if self.path == "/api/historico" or self.path.startswith("/api/historico/"):
            self._consultar_historico()
            return
        arquivo = ARQUIVOS.get(self.path)
        if arquivo is None:
            self._json(HTTPStatus.NOT_FOUND, {"mensagem": "Página inexistente."})
            return
        nome, tipo = arquivo
        self._responder(HTTPStatus.OK, (RAIZ / "web" / nome).read_bytes(), tipo)

    def _preferencia_tolerancias(self, novo: Tolerancias | None = None) -> dict[str, object]:
        if self.tolerancias is not None or self.historico is None:
            valores = (self.tolerancias or PADRAO).valores()
            return {"valores": valores, "anterior": None, "alterada_em": None, "editavel": False}
        preferencia = self.historico.preferencia(
            "tolerancias", novo.valores() if novo is not None else None, padrao=PADRAO.valores(),
        )
        return {**preferencia, "editavel": True}

    def _configuracao_tolerancias(self) -> None:
        novo = None
        if self.command == "POST":
            if self.tolerancias is not None or self.historico is None:
                self._json(HTTPStatus.CONFLICT, {"mensagem": "Tolerâncias fixadas pelo processo ou sem banco de preferências."})
                return
            if self.headers.get_content_type() != "application/json":
                self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"mensagem": "Envie application/json."})
                return
            try:
                tamanho = int(self.headers.get("Content-Length", "0"))
                if tamanho > 4096:
                    self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"mensagem": "A configuração excede 4 KiB."})
                    return
                if tamanho <= 0:
                    raise ValueError("Informe um corpo JSON com tamanho válido.")
                bruto = self.rfile.read(tamanho)
                if len(bruto) != tamanho:
                    raise ValueError("O corpo da configuração está incompleto.")
                dados = json.loads(bruto.decode("utf-8"), parse_float=str)
                restaurar = isinstance(dados, dict) and dados.keys() == {"restaurar"} and dados["restaurar"] is True
                novo = PADRAO if restaurar else Tolerancias.de_dados(dados)
            except (UnicodeError, json.JSONDecodeError):
                self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "JSON de tolerâncias inválido."})
                return
            except ValueError as exc:
                self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc)})
                return
        try:
            preferencia = self._preferencia_tolerancias(novo)
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Banco de preferências indisponível."})
            return
        self._json(HTTPStatus.OK, {**preferencia, "padrao": PADRAO.valores(),
                                  "personalizada": preferencia["valores"] != PADRAO.valores()})

    def _consultar_historico(self) -> None:
        try:
            if self.path == "/api/historico":
                registros = self.historico.recentes() if self.historico else []
                self._json(HTTPStatus.OK, {"revisoes": registros})
                return
            referencia = re.fullmatch(r"/api/historico/([1-9][0-9]{0,17})", self.path)
            resultado = self.historico.obter(int(referencia[1])) if self.historico and referencia else None
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Histórico indisponível."})
            return
        if resultado is None:
            self._json(HTTPStatus.NOT_FOUND, {"mensagem": "Revisão não encontrada."})
            return
        if fila := resultado.get("fila_ia"):
            if aviso := fila_ia.aviso_configuracao(fila, self.configuracao.analisador):
                resultado["aviso_configuracao_fila"] = aviso
        self._json(HTTPStatus.OK, resultado)

    def _salvar_configuracao(self) -> None:
        if self.headers.get("Content-Type") != "application/json":
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"mensagem": "Envie a configuração em JSON."})
            return
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
            if not 0 < tamanho <= 4096:
                raise ValueError("Tamanho da configuração inválido.")
            dados = json.loads(self.rfile.read(tamanho))
            provedor = dados.get("provedor")
            modelo = dados.get("modelo", "").strip()
            atual = self.configuracao.analisador
            if isinstance(atual, AnalisadorComReserva):
                atual = atual.principal
            if modelo and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}", modelo):
                raise ValueError("Informe um identificador de modelo válido.")
            if provedor == "gemini":
                chave = dados.get("chave", "").strip()
                chave = re.sub(r"^(?:\$env:|export\s+)?GEMINI_API_KEY\s*=\s*", "", chave, flags=re.I).strip()
                if len(chave) >= 2 and chave[0] == chave[-1] and chave[0] in ("'", '"'):
                    chave = chave[1:-1].strip()
                if not chave and isinstance(atual, AnalisadorGemini):
                    analisador = atual.com_modelo(modelo or MODELO_GEMINI_PADRAO)
                elif not chave and (configurada := _chave_gemini()):
                    analisador = AnalisadorGemini(configurada, modelo or MODELO_GEMINI_PADRAO)
                elif not chave:
                    raise ValueError("O campo Chave da API Gemini está vazio. Cole a chave e aplique a configuração.")
                elif not re.fullmatch(r"[!-~]+", chave):
                    raise ValueError("A chave contém espaços internos ou caracteres invisíveis. Copie novamente o valor da chave.")
                else:
                    analisador = AnalisadorGemini(chave, modelo or MODELO_GEMINI_PADRAO)
                if dados.get("lembrar") is True:
                    if not chave:
                        raise ValueError("Para salvar neste computador, preencha a chave uma vez.")
                    try:
                        credenciais.salvar(chave, analisador.modelo)
                    except (OSError, TimeoutError, subprocess.SubprocessError):
                        raise ValueError("Falha ao salvar a chave protegida no perfil Windows.") from None
            elif provedor == "freellm":
                analisador = AnalisadorFreeLLM(_chave_freellm(), modelo or "auto")
            elif provedor == "ollama":
                porta = dados.get("porta", 11434)
                if not modelo or type(porta) is not int or not 1 <= porta <= 65535:
                    raise ValueError("Informe o modelo Ollama e uma porta entre 1 e 65535.")
                analisador = AnalisadorOllama(modelo, porta)
            elif provedor == "simulado":
                analisador = None
            else:
                raise ValueError("Selecione um provedor de IA.")
            analisador = _com_reserva(analisador)
        except (json.JSONDecodeError, UnicodeError, TypeError, AttributeError):
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "Configuração inválida."})
            return
        except ValueError as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc)})
            return
        self.configuracao.analisador = analisador
        self._json(HTTPStatus.OK, self.configuracao.publica())

    def _testar_ia(self) -> None:
        """Exercita a configuração ativa com dados sintéticos e o esquema de produção."""
        analisador = self.configuracao.analisador
        if analisador is None:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "Aplique a configuração do FreeLLMAPI, Gemini ou Ollama antes do teste."})
            return
        if not self.configuracao.geracao.acquire(blocking=False):
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Há uma geração em andamento."})
            return
        try:
            analisador.gerar_contextual({
                "itens": [{"numero": 1, "cfop": "5102", "cobertura": {"Formato do CFOP": "verificado"}}],
                "erros": [], "alertas": [], "fontes_legais": [],
            })
        except ParecerIndisponivel as exc:
            self._json(HTTPStatus.BAD_GATEWAY, {"mensagem": str(exc)})
        else:
            self._json(HTTPStatus.OK, {"mensagem": f"{analisador.provedor} · {analisador.modelo}: resposta estruturada validada."})
        finally:
            self.configuracao.geracao.release()

    def _gerar_parecer(self, dados: dict[str, object]) -> None:
        analisador = self.configuracao.analisador
        if analisador is None:
            dados["aviso_parecer"] = "Configure um provedor de IA no painel."
            return
        try:
            def salvar_grupo() -> None:
                if self.historico and dados.get("id_historico"):
                    self.historico.atualizar(dados["id_historico"], dados)
            inicio = perf_counter()
            if analisador and self.historico and dados.get("id_historico") and dados.get("modo_analise") == "real":
                analisador = MemoriaParecer(analisador, self.historico.caminho, dados["id_historico"])
            parecer, citacoes = gerar_por_grupos(dados, analisador, salvar_grupo)
            dados.setdefault("tempos_segundos", {})["parecer"] = round(perf_counter() - inicio, 3)
            dados.update(parecer=parecer, fontes_citadas=citacoes, estado_validacao_parecer="consistente", origem_parecer=analisador.provedor,
                         modelo_parecer=analisador.modelo)
            dados.pop("aviso_parecer", None)
        except ParecerIndisponivel as exc:
            dados["aviso_parecer"] = str(exc)
            if isinstance(exc, ParecerInconsistente):
                dados["estado_validacao_parecer"] = "inconsistente"

    def _recuperar_parecer(self, identificador: int) -> None:
        if not self.configuracao.geracao.acquire(blocking=False):
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Já há um parecer em processamento."})
            return
        try:
            dados = self.historico.obter(identificador) if self.historico else None
            if not dados or dados.get("status") != "revisada":
                self._json(HTTPStatus.NOT_FOUND, {"mensagem": "Revisão não encontrada."})
                return
            if self.headers.get("Content-Type") == "application/json":
                try:
                    tamanho = int(self.headers.get("Content-Length", 0))
                    if not 0 < tamanho <= LIMITE_XML or not self.configuracao.analisador:
                        raise ValueError("Selecione um provedor de IA e informe as respostas.")
                    respostas = json.loads(self.rfile.read(tamanho))
                    if not isinstance(respostas, dict):
                        raise ValueError("Respostas inválidas.")
                    self.historico.solicitar_conclusao(identificador, respostas, fila_ia.novo(self.configuracao.analisador))
                except ValueError as exc:
                    self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc)})
                    return
                self._json(HTTPStatus.OK, self.historico.obter(identificador))
                return
            if dados.get("origem_parecer") not in {"gemini", "ollama", "freellm"}:
                if dados.get("modo_analise") != "real" and not self.demonstracao:
                    self._json(HTTPStatus.CONFLICT, {
                        "mensagem": "Essa revisão usou regras de demonstração. Reenvie o XML para revisar com a base oficial.",
                    })
                    return
                if "fila_ia" in dados:
                    fila = dados["fila_ia"]
                    if aviso := fila_ia.aviso_configuracao(fila, self.configuracao.analisador):
                        self._json(HTTPStatus.CONFLICT, {"mensagem": aviso})
                        return
                    if fila["estado"] == "interrompido" and self.configuracao.analisador:
                        self.historico.reenfileirar(identificador, fila_ia.novo(self.configuracao.analisador))
                    self._json(HTTPStatus.OK, self.historico.obter(identificador))
                    return
                self._gerar_parecer(dados)
                self.historico.atualizar(identificador, dados)
                dados = self.historico.obter(identificador)
            self._json(HTTPStatus.OK, dados)
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Histórico indisponível."})
        finally:
            self.configuracao.geracao.release()

    def _conferir_alertas(self, revisao: int) -> None:
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            if not 0 < tamanho <= LIMITE_XML or self.headers.get("Content-Type") != "application/json":
                raise ValueError
            dados = json.loads(self.rfile.read(tamanho))
            if not isinstance(dados, dict) or not isinstance(dados.get("confirmar"), bool):
                raise ValueError
            alertas = dados.get("alertas")
            if not isinstance(alertas, list) or not alertas or not all(isinstance(a, str) for a in alertas):
                raise ValueError
            if not self.historico:
                raise ValueError
            decisao = dados.get("decisao", "anterior")
            if decisao not in ("correto", "divergente", "anterior"):
                raise ValueError
            resposta = dados.get("resposta", "")
            if not isinstance(resposta, str) or len(resposta) > 480:
                raise ValueError
            self.historico.conferir(revisao, alertas, dados["confirmar"], decisao, resposta)
        except (ValueError, RecursionError):
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "Confira os alertas selecionados nesta revisão."})
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Falha ao salvar a conferência."})
        else:
            self._json(HTTPStatus.OK, {"salvo": True})

    def do_POST(self) -> None:
        """Revisa um XML enviado pelo formulário ou usa o exemplo local."""
        destino = urlsplit(self.path)
        tentativa = re.fullmatch(r"/api/historico/([1-9][0-9]{0,17})/parecer", destino.path)
        conferencia = re.fullmatch(r"/api/historico/([1-9][0-9]{0,17})/conferencia", destino.path)
        if destino.path in {"/api/configuracao-ia", "/api/testar-ia", "/api/configuracao-tolerancias"} or tentativa or conferencia:
            endereco = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get("Host") != endereco or self.headers.get("Origin") not in (None, f"http://{endereco}"):
                self._json(HTTPStatus.FORBIDDEN, {"mensagem": "Abra o painel pelo endereço 127.0.0.1."})
                return
            if destino.path == "/api/testar-ia":
                self._testar_ia()
            elif destino.path == "/api/configuracao-tolerancias":
                self._configuracao_tolerancias()
            elif conferencia:
                self._conferir_alertas(int(conferencia[1]))
            elif tentativa:
                self._recuperar_parecer(int(tentativa[1]))
            else:
                self._salvar_configuracao()
            return
        if destino.path not in {"/api/revisar", "/api/exemplo"}:
            self._json(HTTPStatus.NOT_FOUND, {"mensagem": "Rota inexistente."})
            return
        if self.headers.get("Content-Type") != "application/xml":
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"mensagem": "Envie um XML."})
            return
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
            if tamanho < 0:
                raise ValueError
        except ValueError:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "Tamanho de arquivo inválido."})
            return
        if tamanho > LIMITE_XML:
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"mensagem": "O XML excede 5 MiB."})
            return

        parametros = parse_qs(destino.query)
        try:
            xml = (RAIZ / "exemplo.xml").read_bytes() if destino.path == "/api/exemplo" else self.rfile.read(tamanho)
            nota = ler_nfe(BytesIO(xml))
            tolerancias = Tolerancias.de_dados(self._preferencia_tolerancias()["valores"])
            if not nota.em_escopo:
                ignorada = revisar(nota, Regime.A_CONFIRMAR, Regime.A_CONFIRMAR, tolerancias=tolerancias)
                self._json(HTTPStatus.OK, asdict(ignorada))
                return
            try:
                destinatario = Regime(parametros.get("destinatario", [""])[0])
            except ValueError:
                raise ValueError("Informe o regime do destinatário na data da emissão.") from None
            informado = parametros.get("emitente", ["auto"])[0]
            emitente = nota.regime_emitente_xml() if informado == "auto" else Regime(informado)
            demonstracao = self.demonstracao or destino.path == "/api/exemplo"
            contexto = Contexto(**{campo: parametros.get(campo, [""])[0] for campo in Contexto.__dataclass_fields__})
            fichas = json.loads(unquote(self.headers.get("X-Fichas", "{}")))
            inicio_motor = perf_counter()
            resultado = revisar(
                nota, emitente, destinatario,
                edicoes_cbenef=self.edicoes_cbenef if destino.path != "/api/exemplo" else (),
                demonstracao=demonstracao,
                catalogo_cest=self.catalogo_cest, contexto=contexto, fichas=fichas,
                tolerancias=tolerancias,
            )
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Banco de preferências indisponível."})
            return
        except (XMLInvalido, ValueError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc)})
            return
        dados = asdict(resultado)
        if not demonstracao:
            dados["tempos_segundos"] = {"motor": round(perf_counter() - inicio_motor, 3)}
        if resultado.status == "revisada" and contexto != Contexto():
            dados["contexto_declarado"] = asdict(contexto)
        if resultado.status == "revisada":
            dados["documento"] = {"numero": nota.numero_nota, "serie": nota.serie, "chave": nota.chave}
            dados.update(
                cnpj_destinatario=nota.cnpj_destinatario, cnpj_emitente=nota.cnpj_emitente, emissao=nota.emissao.isoformat(), uf_emitente=nota.uf_emitente, ind_final=nota.ind_final,
                origem_parecer="simulado" if demonstracao else "pendente",
                modo_analise="demonstracao" if demonstracao else "real",
            )
            if not demonstracao:
                dados["aviso_parecer"] = "Parecer pendente. Configure um provedor de IA para gerar."
        if self.base_legal and resultado.status == "revisada":
            try:
                dados["fontes_legais"] = self.base_legal.buscar(nota)
            except sqlite3.Error:
                dados["aviso_base_legal"] = "Consulta à base legal indisponível."
        salvar_historico = self.historico and destino.path == "/api/revisar" and nota.emissao and resultado.status == "revisada"
        embeddings = None
        modelo_embeddings = self.vetorizador.modelo if self.vetorizador else None
        if salvar_historico:
            dados["hash_xml"] = hashlib.sha256(xml).hexdigest()
            inicio_busca = perf_counter()
            if self.vetorizador:
                try:
                    vetores = self.vetorizador.gerar([item.descricao for item in nota.itens])
                    embeddings = {item.numero: vetor for item, vetor in zip(nota.itens, vetores, strict=True)}
                    dados["modelo_embeddings"] = modelo_embeddings
                except EmbeddingsIndisponiveis as exc:
                    dados["aviso_similaridade"] = f"{exc} Busca lexical utilizada."
            try:
                dados["casos_semelhantes"] = self.historico.semelhantes(
                    nota, emitente, destinatario, dados["hash_xml"], modo_analise=dados["modo_analise"],
                    modelo_embeddings=modelo_embeddings, embeddings=embeddings,
                    contexto_resultado=dados,
                )
            except sqlite3.Error:
                dados["aviso_similaridade"] = "Consulta de casos semelhantes indisponível."
            if not demonstracao:
                dados["tempos_segundos"]["casos_e_embeddings"] = round(perf_counter() - inicio_busca, 3)
        if (salvar_historico and not demonstracao and self.configuracao.analisador
                and parametros.get("parecer") == ["posterior"]):
            dados["fila_ia"] = fila_ia.novo(self.configuracao.analisador)
            dados["aviso_parecer"] = "Parecer na fila local."
        if salvar_historico:
            try:
                dados["id_historico"] = self.historico.salvar(
                    dados, nota.emissao.isoformat(), nota.uf_emitente, nota=nota,
                    modelo_embeddings=modelo_embeddings, embeddings=embeddings,
                )
            except sqlite3.Error:
                dados["aviso_historico"] = "Revisão concluída. O histórico está indisponível para gravação."
        if self.configuracao.analisador and resultado.status == "revisada":
            if dados.get("id_historico") and dados.get("fila_ia"):
                self._json(HTTPStatus.OK, dados)
                return
            dados.pop("fila_ia", None)
            if dados.get("id_historico") and parametros.get("parecer") == ["posterior"]:
                dados["gerar_parecer_apos_revisao"] = True
            elif self.configuracao.geracao.acquire(blocking=False):
                try:
                    self._gerar_parecer(dados)
                    if identificador := dados.get("id_historico"):
                        self.historico.atualizar(identificador, dados)
                except sqlite3.Error:
                    dados["aviso_historico"] = "O parecer foi gerado, mas a atualização do histórico falhou."
                finally:
                    self.configuracao.geracao.release()
            else:
                dados["aviso_parecer"] = "Já há um parecer em processamento. Tente novamente depois."
        self._json(HTTPStatus.OK, dados)


def main() -> None:
    """Executa o painel pela interface de loopback."""
    cli = argparse.ArgumentParser(description="Abre o painel local do revisor fiscal.")
    cli.add_argument("--porta", type=int, default=8771)
    cli.add_argument("--banco", type=Path, default=RAIZ / "historico.sqlite3")
    provedores = cli.add_mutually_exclusive_group()
    provedores.add_argument("--modelo-ollama", help="Modelo de texto instalado no Ollama local.")
    provedores.add_argument("--modelo-gemini", help="Sobrescreve o modelo padrão da API Gemini.")
    cli.add_argument("--modelo-embeddings", help="Modelo de embeddings instalado no Ollama local.")
    cli.add_argument("--porta-ollama", type=int, default=11434)
    cli.add_argument("--base-legal-json", type=Path, default=RAIZ / "exemplo-base-legal.json",
                     help="Importa fontes legais para o banco local (padrão: Portaria SRE 70/2025).")
    cli.add_argument("--cbenef-json", type=Path, default=CATALOGO_OFICIAL,
                     help="Catálogo de edições cBenef SP (padrão: edição oficial 20260901).")
    cli.add_argument("--validade-cest-dias", type=int, default=90,
                     help="Idade máxima do snapshot CEST em dias (padrão: 90).")
    cli.add_argument("--concorrencia-ia", type=int, choices=(1, 2), default=2, help="Chamadas simultâneas por parecer na fila.")
    cli.add_argument("--tolerancias-json", type=Path, help="Fixa as tolerâncias nesta execução do painel.")
    args = cli.parse_args()
    try:
        tolerancias = carregar_tolerancias(args.tolerancias_json) if args.tolerancias_json else None
        edicoes = carregar_edicoes(args.cbenef_json) if args.cbenef_json else ()
        catalogo_cest = CatalogoCEST.carregar(RAIZ / "cest-confaz.json", args.validade_cest_dias)
        historico = Historico(args.banco)
        base_legal = BaseLegal(args.banco)
        vetorizador = EmbeddingsOllama(args.modelo_embeddings, args.porta_ollama) if args.modelo_embeddings else None
        if args.base_legal_json:
            base_legal.importar(args.base_legal_json)
    except (OSError, ValueError, sqlite3.Error) as exc:
        cli.error(str(exc))
    if not 1 <= args.porta_ollama <= 65535:
        cli.error("A porta do Ollama deve estar entre 1 e 65535.")
    chave = _chave_gemini()
    modelo_salvo = None
    try:
        chave_free = _chave_freellm()
    except ValueError as exc:
        cli.error(str(exc))
    if not chave and not args.modelo_ollama and (not chave_free or args.modelo_gemini):
        try:
            salvo = credenciais.carregar()
            if salvo:
                chave, modelo_salvo = salvo
        except (OSError, ValueError, KeyError, subprocess.SubprocessError):
            print("Chave salva indisponível. Atualize a configuração de IA no painel.")
    if args.modelo_gemini and not chave:
        cli.error("Defina GEMINI_API_KEY para usar o Gemini.")
    analisador: AnalisadorContextual | None = None
    if args.modelo_ollama:
        analisador = AnalisadorOllama(args.modelo_ollama, args.porta_ollama)
    elif chave_free and not args.modelo_gemini:
        try:
            analisador = AnalisadorFreeLLM(chave_free)
        except ValueError as exc:
            cli.error(str(exc))
    elif chave:
        try:
            analisador = AnalisadorGemini(chave, args.modelo_gemini or modelo_salvo or MODELO_GEMINI_PADRAO)
        except ValueError as exc:
            cli.error(str(exc))
    configuracao = ConfiguracaoIA(_com_reserva(analisador))
    handler = partial(
        PainelHTTP, edicoes_cbenef=edicoes, historico=historico,
        base_legal=base_legal, configuracao=configuracao, vetorizador=vetorizador,
        catalogo_cest=catalogo_cest, tolerancias=tolerancias,
    )
    with ThreadingHTTPServer(("127.0.0.1", args.porta), handler) as servidor:
        print(f"Painel disponível em http://127.0.0.1:{servidor.server_port}", flush=True)
        if analisador:
            print(f"Parecer: {analisador.provedor} ({analisador.modelo})", flush=True)
        parar = Event()
        Thread(target=fila_ia.despachar, args=(args.banco, configuracao, parar, args.concorrencia_ia), daemon=True).start()
        try:
            servidor.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            parar.set()


if __name__ == "__main__":
    main()
