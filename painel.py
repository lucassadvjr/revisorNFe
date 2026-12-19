"""Servidor HTTP local do painel de revisão."""
import argparse
from base64 import b64encode
from collections import deque
import hashlib
from hmac import compare_digest, digest
from functools import partial
import json
import ipaddress
import os
import tempfile
import re
from secrets import token_hex
import sqlite3
import socket
import traceback
from dataclasses import asdict, dataclass, field
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from threading import Lock, Thread, Event
from revisor_fiscal.conclusao import concluir
from revisor_fiscal.confirmacoes import TEMAS as TEMAS_PROVA
from revisor_fiscal import backup, fila_ia, jogo_drive, parametros, pesquisa_ia
from revisor_fiscal.banco import VERSAO_ESQUEMA
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, unquote, urlsplit

from revisor_fiscal.cadastro import Contexto, consultar_cadastro
from revisor_fiscal import credenciais
from revisor_fiscal.models import Nota, Regime
from revisor_fiscal.historico import Historico, RevisaoDuplicada
from revisor_fiscal.turso import do_ambiente as turso_do_ambiente
from revisor_fiscal.embeddings import EmbeddingsGemini, EmbeddingsIndisponiveis, EmbeddingsNvidia, EmbeddingsOllama
from revisor_fiscal.rag.cache import CacheLocal, ClienteComReserva
from revisor_fiscal.rag.ingestao import COLECAO_ALIAS
from revisor_fiscal.rag.qdrant import ClienteQdrant, QdrantIndisponivel
from revisor_fiscal.rag.recuperador import RecuperadorLegislacao
from revisor_fiscal.semantica import Semantica, preparar as preparar_semantica
from revisor_fiscal.llm_analyzer import (
    MODELO_GEMINI_PADRAO, AnalisadorEazyData, AnalisadorComReserva, AnalisadorContextual, AnalisadorFreeLLM, AnalisadorGemini, AnalisadorNvidia, AnalisadorOllama, AnalisadorOpenRouter, FalhaTemporaria, ParecerIndisponivel, ParecerInconsistente,
)
from time import monotonic, perf_counter, time
from math import ceil
from revisor_fiscal import tabela_loja
from revisor_fiscal.cenarios import sugerir_cenarios
from revisor_fiscal.memoria_parecer import MemoriaParecer
from revisor_fiscal.lotes_parecer import campos_origem_parecer, config_atual, gerar_por_grupos
from revisor_fiscal.auditoria import registrar_parecer, registrar_revisao
from revisor_fiscal.base_legal import BaseLegal
from revisor_fiscal.cbenef import Edicao, carregar_edicoes
from revisor_fiscal.cest import CatalogoCEST
from datetime import date
from revisor_fiscal import blueajuda, diagnostico_cest, diagnostico_ncm, espelho_erp
from revisor_fiscal.referencias_erp import ReferenciasERP, LIMITE_TEXTO
from revisor_fiscal.entrada import FINALIDADES as ROTULOS_FINALIDADE, orientar_entrada
from revisor_fiscal.parser import XMLInvalido, ler_nfe
from revisor_fiscal.reviewer import revisar
from revisor_fiscal.tolerancias import PADRAO, Tolerancias, carregar_tolerancias

RAIZ = Path(__file__).resolve().parent
CATALOGO_OFICIAL = RAIZ / "cbenef-sp-20260901.json"
LIMITE_XML = 5 * 1024 * 1024
ROTA_REVISAO_HISTORICO = r"/api/historico/([1-9][0-9]{0,17})"
COOKIE_RENDER = "__Host-revisor-sessao"
DURACAO_SESSAO_RENDER = 8 * 60 * 60
PAGINAS_RENDER = frozenset({"/", "/revisao", "/historico", "/guia-entrada", "/configuracoes", "/blueajuda", "/fila-produtos"})
# Finalidade da compra pela loja: muda o CFOP de entrada e o direito ao crédito no ERP.
FINALIDADES = frozenset({"", *ROTULOS_FINALIDADE})
ARQUIVOS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/revisao": ("index.html", "text/html; charset=utf-8"),
    "/historico": ("index.html", "text/html; charset=utf-8"),
    "/guia-entrada": ("index.html", "text/html; charset=utf-8"),
    "/fila-produtos": ("index.html", "text/html; charset=utf-8"),
    "/configuracoes": ("index.html", "text/html; charset=utf-8"),
    "/js/rotas.js": ("js/rotas.js", "text/javascript; charset=utf-8"),
    "/js/fila.js": ("js/fila.js", "text/javascript; charset=utf-8"),
    "/js/movimento.js": ("js/movimento.js", "text/javascript; charset=utf-8"),
    "/js/circuito.js": ("js/circuito.js", "text/javascript; charset=utf-8"),
    "/js/arena.js": ("js/arena.js", "text/javascript; charset=utf-8"),
    "/arena.css": ("arena.css", "text/css; charset=utf-8"),
    "/estilo.css": ("estilo.css", "text/css; charset=utf-8"),
    "/js/base.js": ("js/base.js", "text/javascript; charset=utf-8"),
    "/js/formulario.js": ("js/formulario.js", "text/javascript; charset=utf-8"),
    "/js/alertas.js": ("js/alertas.js", "text/javascript; charset=utf-8"),
    "/js/conclusao.js": ("js/conclusao.js", "text/javascript; charset=utf-8"),
    "/js/itens.js": ("js/itens.js", "text/javascript; charset=utf-8"),
    "/js/acoes.js": ("js/acoes.js", "text/javascript; charset=utf-8"),
    "/js/bluesoft.js": ("js/bluesoft.js", "text/javascript; charset=utf-8"),
    "/js/ferramentas.js": ("js/ferramentas.js", "text/javascript; charset=utf-8"),
    "/js/danfe.js": ("js/danfe.js", "text/javascript; charset=utf-8"),
    "/danfe.css": ("danfe.css", "text/css; charset=utf-8"),
    "/arcade.css": ("arcade.css", "text/css; charset=utf-8"),
    "/js/hud.js": ("js/hud.js", "text/javascript; charset=utf-8"),
    # Ajuda do Bluesoft: página própria, sem script nem estilo inline (CSP).
    "/blueajuda": ("blueajuda/blueajuda.html", "text/html; charset=utf-8"),
    "/jogo": ("jogo/jogo.html", "text/html; charset=utf-8"),
    "/jogo/jogo.js": ("jogo/jogo.js", "text/javascript; charset=utf-8"),
    "/jogo/jogo.css": ("jogo/jogo.css", "text/css; charset=utf-8"),
    "/blueajuda/blueajuda.css": ("blueajuda/blueajuda.css", "text/css; charset=utf-8"),
    "/blueajuda/blueajuda.js": ("blueajuda/blueajuda.js", "text/javascript; charset=utf-8"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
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


PROVEDORES_EXTERNOS = ("gemini", "freellm", "eazydata", "openrouter", "nvidia")


def _analisador_externo(provedor: str, modelo: str | None = None) -> AnalisadorContextual:
    """Carrega as credenciais do único provedor autorizado na inicialização."""
    if provedor == "gemini":
        chave = _chave_gemini()
        if not chave:
            try:
                salvo = credenciais.carregar()
            except (OSError, ValueError, KeyError, UnicodeError):
                raise ValueError("Chave salva indisponível. Informe a chave da API Gemini no painel.") from None
            if salvo:
                chave, modelo_salvo = salvo
                modelo = modelo or modelo_salvo
        if not chave:
            raise ValueError("Defina GEMINI_API_KEY ou configure uma chave Gemini no painel.")
        return AnalisadorGemini(chave, modelo or MODELO_GEMINI_PADRAO)
    if provedor == "freellm":
        return AnalisadorFreeLLM(_chave_freellm())
    if provedor == "eazydata":
        return AnalisadorEazyData(_chave_configurada("EAZYDATA_API_KEY"),
                                  _chave_configurada("EAZYDATA_MODEL") or AnalisadorEazyData.modelo_padrao)
    if provedor == "nvidia":
        return AnalisadorNvidia(_chave_configurada("NVIDIA_API_KEY"),
                                modelo or _chave_configurada("NVIDIA_MODEL") or AnalisadorNvidia.modelo_padrao)
    return AnalisadorOpenRouter(_chave_configurada("OPENROUTER_API_KEY"))


def _gemini_salvo() -> AnalisadorContextual | None:
    """Reabre o Gemini salvo no perfil Windows: salvar exigiu o consentimento de envio externo no painel."""
    try:
        salvo = credenciais.carregar()
    except (OSError, ValueError, KeyError, UnicodeError) as exc:
        print(f"Chave Gemini salva indisponível ({exc}). Configure a IA no painel.")
        return None
    if not salvo:
        return None
    chave, modelo = salvo
    try:
        analisador = AnalisadorGemini(chave, modelo or MODELO_GEMINI_PADRAO)
    except ValueError:
        analisador = AnalisadorGemini(chave)
    print(f"IA: Gemini ({analisador.modelo}) carregado da chave salva no perfil Windows.")
    return analisador


def _caminho_cache_rag() -> Path:
    """Cópia local do índice: %LOCALAPPDATA%\\RevisorFiscalSP\\rag no Windows; ~/.cache/revisor-fiscal/rag fora dele."""
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "RevisorFiscalSP"
    else:
        base = Path.home() / ".cache" / "revisor-fiscal"
    return base / "rag" / "legislacao.sqlite3"


def _configuracao_qdrant() -> tuple[str, str, str] | None:
    """(URL, chave de leitura, origem): variáveis de ambiente têm prioridade sobre o perfil Windows."""
    url, chave = os.environ.get("QDRANT_URL"), os.environ.get("QDRANT_CHAVE_LEITURA")
    if url and chave:
        return url, chave, "ambiente"
    try:
        salvo = credenciais.carregar_qdrant()
    except (OSError, ValueError, KeyError, UnicodeError):
        salvo = None
    return (*salvo, "perfil") if salvo else None


def _cliente_rag() -> ClienteComReserva | None:
    """Qdrant remoto com a cópia local como reserva; None sem configuração ou com URL inválida."""
    configuracao = _configuracao_qdrant()
    if configuracao is None:
        return None
    try:
        return ClienteComReserva(ClienteQdrant(configuracao[0], configuracao[1]), CacheLocal(_caminho_cache_rag()))
    except (ValueError, OSError, sqlite3.Error):
        return None


def _sincronizar_rag_em_segundo_plano() -> None:
    """Atualiza a cópia local sem atrasar a abertura do painel; falha só mantém a cópia anterior."""
    def tarefa() -> None:
        cliente = _cliente_rag()
        if cliente and cliente.sincronizar(COLECAO_ALIAS):
            print(f"Base de legislação: cópia local atualizada ({cliente.cache.versao()}, {cliente.cache.total()} trechos).")
    Thread(target=tarefa, daemon=True).start()


def _recuperador_legislacao(analisador) -> RecuperadorLegislacao | None:
    """RAG de legislação (docs/rag-qdrant.md): ativo com o Qdrant configurado e um provedor externo autorizado.

    Embeddings do Gemini por padrão (chave do Gemini ativo). Com ``RAG_EMBEDDINGS=nvidia`` (índice gravado com o
    modelo da NVIDIA), usa a chave do provedor NVIDIA ativo ou ``NVIDIA_API_KEY``. Sem provedor externo autorizado
    no painel, nenhuma consulta sai da máquina.
    """
    ativo = getattr(analisador, "principal", analisador)
    if not isinstance(ativo, (AnalisadorGemini, AnalisadorNvidia, AnalisadorOpenRouter, AnalisadorEazyData,
                              AnalisadorFreeLLM)):
        return None
    cliente = _cliente_rag()
    if cliente is None:
        return None
    try:
        if os.getenv("RAG_EMBEDDINGS", "").strip().lower() == "nvidia":
            chave = ativo._chave if isinstance(ativo, AnalisadorNvidia) else _chave_configurada("NVIDIA_API_KEY")
            return RecuperadorLegislacao(cliente, EmbeddingsNvidia(chave))
        if not isinstance(ativo, AnalisadorGemini):
            return None
        return RecuperadorLegislacao(cliente, EmbeddingsGemini(ativo._chave))
    except ValueError:
        return None


_VETORES_OFICIAIS: list[Semantica | None] = []


def _semantica_da_nota(nota, analisador) -> Semantica | None:
    """Casamento semântico do CEST (revisor_fiscal/semantica.py) com os vetores oficiais versionados da NVIDIA.

    Mesmas condições do RAG: só com provedor externo autorizado no painel (a descrição dos itens sai da máquina) e
    chave da NVIDIA (provedor ativo ou NVIDIA_API_KEY). Sem isso, ou com falha da API, o motor segue sem semântica.
    """
    ativo = getattr(analisador, "principal", analisador)
    if not isinstance(ativo, (AnalisadorGemini, AnalisadorNvidia, AnalisadorOpenRouter, AnalisadorEazyData,
                              AnalisadorFreeLLM)):
        return None
    if not _VETORES_OFICIAIS:
        _VETORES_OFICIAIS.append(Semantica.carregar())
    chave = ativo._chave if isinstance(ativo, AnalisadorNvidia) else _chave_configurada("NVIDIA_API_KEY")
    if not chave or _VETORES_OFICIAIS[0] is None:
        return None
    try:
        return preparar_semantica(_VETORES_OFICIAIS[0], [i.descricao for i in nota.itens], EmbeddingsNvidia(chave))
    except (EmbeddingsIndisponiveis, ValueError):
        return None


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
            "provedor_reserva": analisador.reserva.provedor if isinstance(analisador, AnalisadorComReserva) else None,
        }


def _provedor_com_busca(analisador) -> bool:
    """O provedor atual consegue pesquisar na web? (hoje, só o Gemini)"""
    return analisador is not None and pesquisa_ia._busca(analisador) is not None


class _TentativasRender:
    """Janela por processo para a senha compartilhada; não confia em IPs encaminhados."""

    def __init__(self) -> None:
        self.falhas: deque[float] = deque()
        self.trava = Lock()

    def conferir(self, recebida: bytes, esperada: bytes) -> tuple[bool, int]:
        """Retorna se a senha confere e quantos segundos aguardar se bloqueada."""
        with self.trava:
            agora = monotonic()
            while self.falhas and self.falhas[0] <= agora - 60:
                self.falhas.popleft()
            if len(self.falhas) >= 10:
                return False, ceil(self.falhas[0] + 60 - agora)
            if compare_digest(recebida, esperada):
                return True, 0
            self.falhas.append(agora)
            return False, 0


# Easter egg privado (KOF '98 pelo EmulatorJS): arquivos do usuário em jogo/, nunca distribuídos pelo projeto.
# REVISOR_PASTA_JOGO aponta para outra pasta (ex.: disco persistente do Render, fora do repositório).
PASTA_JOGO = Path(os.environ.get("REVISOR_PASTA_JOGO") or RAIZ / "jogo")
TIPOS_JOGO = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json",
              ".wasm": "application/wasm", ".zip": "application/zip", ".data": "application/octet-stream",
              ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2"}
# O emulador precisa de WebAssembly, workers e estilos inline; só a página /jogo recebe essa política.
# Por padrão o EmulatorJS (código e núcleos) vem do CDN oficial; as ROMs continuam saindo só deste servidor.
# REVISOR_EMULADOR_LOCAL=1 usa a pasta data/ do pacote em vez do CDN.
CDN_EMULADOR = "https://cdn.emulatorjs.org/stable/data/"
_CDN = "https://cdn.emulatorjs.org"
CSP_JOGO = (f"default-src 'self'; script-src 'self' 'unsafe-eval' 'wasm-unsafe-eval' blob: {_CDN}; "
            f"worker-src 'self' blob:; style-src 'self' 'unsafe-inline' {_CDN}; img-src 'self' data: blob: {_CDN}; "
            f"media-src 'self' blob:; connect-src 'self' blob: data: {_CDN}; font-src 'self' data: {_CDN}; "
            "base-uri 'self'; form-action 'self'; frame-ancestors 'none'")


# Jogos de Neo Geo exigem a BIOS neogeo.zip; os demais (ex.: CPS1 como sf2) rodam sem ela no FBNeo.
JOGOS_NEOGEO = {"kof94", "kof95", "kof96", "kof97", "kof98", "kof99", "kof2000", "kof2001", "kof2002",
                "mslug", "mslug2", "mslugx", "mslug3", "samsho2", "garou", "rbff2"}
NOMES_JOGOS = {"kof98": "The King of Fighters '98", "sf2": "Street Fighter II"}


def estado_jogo(pasta: Path | None = None) -> dict:
    """Jogos (.zip) em jogo/, o que falta para cada um e onde está a pasta data/ do EmulatorJS."""
    pasta = pasta or PASTA_JOGO
    usar_cdn = os.environ.get("REVISOR_EMULADOR_LOCAL", "").strip() not in ("1", "true", "sim")
    dados = None if usar_cdn else next((p for p in sorted(pasta.glob("*/data")) + [pasta / "data"] if (p / "loader.js").is_file()), None)
    faltando = []
    if usar_cdn:
        pass
    elif dados is None:
        faltando.append("EmulatorJS extraído (pasta com data/loader.js)")
    elif not any(dados.glob("cores/fbneo*")):
        faltando.append("núcleo FBNeo em data/cores (pacote @emulatorjs/core-fbneo)")
    bios = (pasta / "neogeo.zip").is_file()

    def versao(arquivo: Path) -> str:
        """Muda quando o arquivo muda: evita que o cache do EmulatorJS no navegador sirva uma ROM/BIOS antiga."""
        info = arquivo.stat()
        return f"{info.st_size}-{int(info.st_mtime)}"

    jogos = []
    for rom in sorted(pasta.glob("*.zip")):
        nome = rom.stem.lower()
        if nome == "neogeo" or nome.startswith("emulatorjs"):
            continue
        precisa_bios = nome in JOGOS_NEOGEO
        jogos.append({"id": nome, "arquivo": rom.name, "titulo": NOMES_JOGOS.get(nome, rom.stem),
                      "versao": versao(rom),
                      "versao_bios": versao(pasta / "neogeo.zip") if precisa_bios and bios else "",
                      "bios": "neogeo.zip" if precisa_bios else "",
                      "faltando": ["neogeo.zip"] if precisa_bios and not bios else []})
    if not jogos:
        faltando.append("ao menos uma ROM .zip")
    caminho = CDN_EMULADOR if usar_cdn else (dados.relative_to(pasta).as_posix() + "/" if dados else "")
    pronto = not faltando and any(not j["faltando"] for j in jogos)
    resposta = {"disponivel": pronto, "faltando": faltando, "dados": caminho, "jogos": jogos}
    if jogo_drive.estado["situacao"] != "inativo":
        resposta["drive"] = dict(jogo_drive.estado)
    return resposta


SENHA_REDE_MINIMA = 10


def configurar_rede(ip: str, porta: int, senha: str) -> tuple[str, str]:
    """Valida o modo de rede e devolve (endereço de escuta, Host esperado).

    Escuta só no IP informado (a interface da VPN, ex.: Radmin 26.x.x.x), nunca em todas as interfaces, e exige
    senha em REVISOR_SENHA_REDE. Simplificação local: uma senha compartilhada, sem identidade individual."""
    try:
        endereco = ipaddress.ip_address(ip.strip())
    except ValueError:
        raise ValueError(f"--rede exige o IP da máquina na VPN (ex.: 26.1.2.3), não {ip!r}.") from None
    if endereco.is_unspecified or endereco.version != 4:
        raise ValueError("--rede exige um IP IPv4 específico da VPN; 0.0.0.0 exporia o painel em todas as redes.")
    if len(senha) < SENHA_REDE_MINIMA:
        raise ValueError(f"Defina REVISOR_SENHA_REDE com pelo menos {SENHA_REDE_MINIMA} caracteres antes de usar --rede.")
    return str(endereco), f"{endereco}:{porta}"


class PainelHTTP(BaseHTTPRequestHandler):
    tentativas_render = _TentativasRender()
    timeout = 60  # segundos sem tráfego: uma conexão parada não prende a thread do servidor

    def finish(self) -> None:
        """Entrega a resposta antes de fechar um POST recusado com corpo ainda em trânsito."""
        try:
            if self.close_connection and getattr(self, "command", None) == "POST":
                self.wfile.flush()
                self.connection.shutdown(socket.SHUT_WR)
                self.connection.settimeout(0.05)
                prazo = monotonic() + 0.05
                restante = 65536
                while restante and monotonic() < prazo:
                    bloco = self.connection.recv(min(restante, 8192))
                    if not bloco:
                        break
                    restante -= len(bloco)
        except OSError:
            pass
        finally:
            super().finish()

    def __init__(
        self, *args, edicoes_cbenef: tuple[Edicao, ...] = (),
        historico: Historico | None = None, base_legal: BaseLegal | None = None,
        analisador: AnalisadorContextual | None = None,
        vetorizador: EmbeddingsOllama | None = None,
        configuracao: ConfiguracaoIA | None = None,
        demonstracao: bool = False,
        catalogo_cest: CatalogoCEST | None = None,
        tolerancias: Tolerancias | None = None,
        host_render: str | None = None,
        senha_render: str = "",
        esquema_render: str = "https",
    ) -> None:
        self.host_render = host_render
        # Render: HTTPS no domínio da plataforma. Rede privada (Radmin VPN, configurar_rede): HTTP no IP:porta,
        # com o tráfego cifrado pela própria VPN; o cookie de sessão perde só o atributo Secure.
        self.origem_render = f"{esquema_render}://{host_render}"
        self.cookie_seguro = esquema_render == "https"
        self.autorizacao_render = (
            "Basic " + b64encode(f"revisor:{senha_render}".encode()).decode("ascii") if senha_render else ""
        )
        self.chave_sessao_render = digest(senha_render.encode(), f"revisor-sessao:{host_render}".encode(), "sha256")
        self.tolerancias = tolerancias  # fixadas por --tolerancias-json; None = preferência gravada no banco
        self.edicoes_cbenef = edicoes_cbenef
        self.historico = historico
        self.base_legal = base_legal
        self.configuracao = configuracao if configuracao is not None else ConfiguracaoIA(analisador)
        self.demonstracao = demonstracao
        self.catalogo_cest = catalogo_cest
        self.vetorizador = vetorizador
        super().__init__(*args)

    def parse_request(self) -> bool:
        """Restringe a autoridade HTTP antes de despachar qualquer método."""
        if not super().parse_request():
            return False
        if self.host_render:
            if self.command == "GET" and self.path == "/healthz":
                self._json(HTTPStatus.OK, {"status": "ok", "commit": os.environ.get("RENDER_GIT_COMMIT")})
                return False
            return self._autorizar_render()
        # Só nomes de loopback: um domínio externo apontado para 127.0.0.1 (DNS rebinding) é recusado.
        enderecos = {f"{nome}:{self.server.server_port}" for nome in ("127.0.0.1", "localhost")}
        host = self.headers.get_all("Host") or []
        if (len(host) != 1 or host[0].lower() not in enderecos
                or self.headers.get_all("Origin") not in (None, [f"http://{host[0].lower()}"])):
            self.close_connection = True
            self._json(HTTPStatus.FORBIDDEN, {"mensagem": "Abra o painel pelo endereço 127.0.0.1 ou localhost."})
            return False
        return True

    def _autorizar_render(self) -> bool:
        host = self.headers.get_all("Host")
        origem = self.headers.get_all("Origin")
        if host != [self.host_render] or origem not in (None, [self.origem_render]):
            self.close_connection = True
            self._json(HTTPStatus.FORBIDDEN, {"mensagem": "Use a URL HTTPS configurada para o painel."})
            return False
        if not self.autorizacao_render:
            self.close_connection = True
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Configure a senha do painel (REVISOR_RENDER_PASSWORD no Render, REVISOR_SENHA_REDE na rede)."})
            return False
        rota = self.path.partition("?")[0]
        if self.command == "GET" and rota in {"/login.css", "/favicon.svg"}:
            arquivo = (RAIZ / "web" / rota.lstrip("/")).read_bytes()
            tipo = "text/css; charset=utf-8" if rota == "/login.css" else "image/svg+xml"
            self._asset(arquivo, tipo)
            return False
        if self.command == "POST" and rota == "/login":
            self._protegido(self._login_render)
            return False
        if self.command == "GET" and rota == "/login":
            self._tela_login_render("/")
            return False
        cabecalhos = self.headers.get_all("Authorization") or []
        if self._sessao_render_valida():
            return True
        if len(cabecalhos) == 1:
            valido = self._conferir_acesso_render(cabecalhos[0].encode())
            if valido is not False:
                return valido is True
        self.close_connection = True
        if self.command == "GET" and rota in PAGINAS_RENDER:
            self._tela_login_render(rota)
        else:
            self._json(HTTPStatus.UNAUTHORIZED, {"mensagem": "Abra o painel e entre para continuar."})
        return False

    def _conferir_acesso_render(self, credencial: bytes) -> bool | None:
        """Retorna None se a resposta de limite já foi enviada."""
        valido, espera = self.tentativas_render.conferir(credencial, self.autorizacao_render.encode())
        if not espera:
            return valido
        self.close_connection = True
        self.send_response(HTTPStatus.TOO_MANY_REQUESTS)
        self.send_header("Retry-After", str(espera))
        self.send_header("Cache-Control", "no-store")
        corpo = f"Muitas tentativas de acesso. Tente novamente em {espera} s.".encode()
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)
        return None

    def _sessao_render_valida(self) -> bool:
        try:
            cookies = SimpleCookie(self.headers.get("Cookie", ""))
        except CookieError:
            return False
        sessao = cookies.get(COOKIE_RENDER)
        token = sessao.value if sessao else ""
        partes = re.fullmatch(r"(\d{1,12}\.[a-f0-9]{32})\.([a-f0-9]{64})", token)
        if not partes or int(partes[1].split(".", 1)[0]) <= int(time()):
            return False
        assinatura = digest(self.chave_sessao_render, partes[1].encode(), "sha256").hex()
        return compare_digest(assinatura, partes[2])

    def _tela_login_render(self, destino: str, erro: bool = False) -> None:
        pagina = (RAIZ / "web" / "login.html").read_text(encoding="utf-8")
        aviso = '<p class="erro" role="alert" id="erro-senha">Senha incorreta. Confira e tente novamente.</p>'
        pagina = pagina.replace("__DESTINO__", destino if destino in PAGINAS_RENDER else "/")
        pagina = pagina.replace("<!--ERRO-->", aviso if erro else "")
        pagina = pagina.replace("__ATRIBUTOS_SENHA__", 'aria-invalid="true" aria-describedby="erro-senha"' if erro else "")
        # Em POST de navegação, no-referrer transforma Origin em null.
        self._responder(HTTPStatus.UNAUTHORIZED if erro else HTTPStatus.OK, pagina.encode(),
                        "text/html; charset=utf-8", referrer_policy="same-origin")

    def _login_render(self) -> None:
        self.close_connection = True
        if self.headers.get_all("Origin") != [self.origem_render]:
            self._json(HTTPStatus.FORBIDDEN, {"mensagem": "Envie o formulário pela página de entrada do painel."})
            return
        try:
            tamanhos = self.headers.get_all("Content-Length") or []
            if (len(tamanhos) != 1 or not 0 < int(tamanhos[0]) <= 8192
                    or self.headers.get("Transfer-Encoding")
                    or self.headers.get_content_type() != "application/x-www-form-urlencoded"):
                raise ValueError
            dados = parse_qs(self.rfile.read(int(tamanhos[0])).decode("utf-8"), max_num_fields=2)
            senha, = dados.get("senha", [""])
            destino, = dados.get("destino", ["/"])
        except ValueError:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "Formulário de acesso inválido."})
            return
        credencial = b"Basic " + b64encode(f"revisor:{senha}".encode())
        valido = self._conferir_acesso_render(credencial)
        if valido is None:
            return
        if not valido:
            self._tela_login_render(destino, erro=True)
            return
        token = f"{int(time()) + DURACAO_SESSAO_RENDER}.{token_hex(16)}"
        assinatura = digest(self.chave_sessao_render, token.encode(), "sha256").hex()
        self.send_response(HTTPStatus.SEE_OTHER)
        self.send_header("Location", destino if destino in PAGINAS_RENDER else "/")
        self.send_header("Set-Cookie", f"{COOKIE_RENDER}={token}.{assinatura}; Path=/;{' Secure;' if self.cookie_seguro else ''} HttpOnly; SameSite=Lax; Max-Age={DURACAO_SESSAO_RENDER}")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def end_headers(self, *, referrer_policy: str = "no-referrer") -> None:
        """Aplica as políticas de isolamento inclusive a respostas de erro."""
        self.send_header("Referrer-Policy", referrer_policy)
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Content-Security-Policy", CSP_JOGO if self.path.startswith("/jogo") else
                         "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                         "base-uri 'self'; form-action 'self'; frame-ancestors 'none'")
        super().end_headers()

    def _arquivo_jogo(self, relativo: str, *, corpo: bool = True) -> None:
        """Arquivo da pasta jogo/ do usuário, sem sair dela; enviado em blocos (a ROM tem dezenas de MB)."""
        raiz = PASTA_JOGO.resolve()
        try:
            caminho = (raiz / relativo).resolve()
            caminho.relative_to(raiz)
        except (ValueError, OSError):
            caminho = None
        if caminho is None or not caminho.is_file():
            self._json(HTTPStatus.NOT_FOUND, {"mensagem": "Arquivo do jogo ausente."})
            return
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", TIPOS_JOGO.get(caminho.suffix.lower(), "application/octet-stream"))
        self.send_header("Content-Length", str(caminho.stat().st_size))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not corpo:
            return
        with caminho.open("rb") as arquivo:
            while bloco := arquivo.read(1 << 20):
                self.wfile.write(bloco)

    def _asset(self, dados: bytes, tipo: str) -> None:
        etag = '"' + hashlib.sha256(dados).hexdigest() + '"'
        candidatos = ",".join(self.headers.get_all("If-None-Match") or []).split(",")
        if any(tag.strip().removeprefix("W/") in ("*", etag) for tag in candidatos):
            self.send_response(HTTPStatus.NOT_MODIFIED)
            self.send_header("Cache-Control", "private, no-cache")
            self.send_header("ETag", etag)
            self.end_headers()
            return
        self._responder(HTTPStatus.OK, dados, tipo, etag=etag)

    def _responder(self, status: HTTPStatus, dados: bytes, tipo: str, *, referrer_policy: str = "no-referrer",
                   etag: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(dados)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "private, no-cache" if etag else "no-store")
        if etag:
            self.send_header("ETag", etag)
        self.end_headers(referrer_policy=referrer_policy)
        self.wfile.write(dados)

    def _json(self, status: HTTPStatus, dados: dict[str, object]) -> None:
        # Toda resposta com uma revisão leva a conclusão calculada no backend (fonte única do painel).
        if isinstance(dados, dict) and "itens" in dados and "status" in dados:
            dados = {**dados, "conclusao": concluir(dados)}
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self._responder(status, corpo, "application/json; charset=utf-8")

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        """Registra apenas o status e o tamanho da resposta HTTP."""
        self.log_message("HTTP %s (%s bytes)", code, size)

    def _originais_referenciadas(self, nota: Nota) -> dict[str, dict]:
        """Revisões gravadas das NF-e referenciadas por uma NF complementar (finNFe 2), por chave."""
        if self.historico is None or nota.finalidade_nfe != "2":
            return {}
        try:
            return {chave: original for chave in nota.referencias if (original := self.historico.por_chave(chave))}
        except sqlite3.Error:
            return {}

    def _aplicar_perfis(self, nota, destinatario: Regime, contexto: Contexto, finalidade: str
                        ) -> tuple[Regime, Contexto, str, dict[str, dict]]:
        """Completa o que o usuário deixou em branco com o último contexto declarado por CNPJ.

        O valor informado no formulário sempre prevalece. O resultado registra o que foi reaproveitado
        e quando, para que a premissa fique visível na revisão e no parecer.
        """
        if self.historico is None:
            return destinatario, contexto, finalidade, {}
        aplicados: dict[str, dict] = {}
        try:
            perfil_dest = self.historico.perfil(nota.cnpj_destinatario, "destinatario") or {}
            perfil_forn = self.historico.perfil(nota.cnpj_emitente, "fornecedor") or {}
        except sqlite3.Error:
            return destinatario, contexto, finalidade, {}
        if destinatario == Regime.A_CONFIRMAR and perfil_dest.get("regime"):
            try:
                destinatario = Regime(perfil_dest["regime"])
                aplicados.setdefault("destinatario", {})["regime"] = perfil_dest["regime"]
            except ValueError:
                pass
        if not finalidade and perfil_dest.get("finalidade") in FINALIDADES:
            finalidade = perfil_dest["finalidade"]
            aplicados.setdefault("destinatario", {})["finalidade"] = finalidade
        campos = {}
        if not contexto.cnae and perfil_forn.get("cnae"):
            campos["cnae"] = perfil_forn["cnae"]
        if not contexto.atividade and perfil_forn.get("atividade"):
            campos["atividade"] = perfil_forn["atividade"]
        if campos:
            try:
                contexto = Contexto(**{**asdict(contexto), **campos})
                aplicados["fornecedor"] = campos
            except ValueError:
                pass
        for papel, perfil in (("destinatario", perfil_dest), ("fornecedor", perfil_forn)):
            if papel in aplicados:
                aplicados[papel] |= {"atualizado_em": perfil.get("atualizado_em"),
                                     "revisao_origem": perfil.get("revisao_origem")}
        return destinatario, contexto, finalidade, aplicados

    def _guardar_perfis(self, nota, destinatario: Regime, contexto: Contexto, finalidade: str,
                        revisao: int | None, aplicados: dict[str, dict]) -> None:
        """Grava apenas o que o usuário declarou nesta revisão; valores reaproveitados não renovam a origem."""
        if self.historico is None:
            return
        declarados = {
            "destinatario": {"regime": destinatario.value, "finalidade": finalidade},
            "fornecedor": asdict(contexto),
        }
        try:
            for papel, cnpj in (("destinatario", nota.cnpj_destinatario), ("fornecedor", nota.cnpj_emitente)):
                campos = {c: v for c, v in declarados[papel].items() if c not in aplicados.get(papel, {})}
                self.historico.salvar_perfil(cnpj, papel, campos, revisao)
        except sqlite3.Error:
            pass

    def _consultar_perfis(self, emitente: str, destinatario: str) -> None:
        try:
            dados = {"fornecedor": self.historico.perfil(emitente, "fornecedor") if self.historico else None,
                     "destinatario": self.historico.perfil(destinatario, "destinatario") if self.historico else None}
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Histórico indisponível."})
            return
        self._json(HTTPStatus.OK, dados)

    def _cadastro_com_cache(self, cnpj: str, fonte: str) -> dict:
        if self.historico is None:
            return consultar_cadastro(cnpj, fonte)
        try:
            cadastro = self.historico.cadastro_cache(cnpj, fonte)
        except sqlite3.Error:
            cadastro = None
        if cadastro is not None:
            return cadastro
        cadastro = consultar_cadastro(cnpj, fonte)
        try:
            self.historico.salvar_cadastro_cache(cnpj, fonte, cadastro)
        except sqlite3.Error:
            pass
        return cadastro

    def _metodo_nao_permitido(self) -> None:
        """Métodos fora do contrato respondem 405 em JSON, sem a página HTML padrão do servidor."""
        self.send_response(HTTPStatus.METHOD_NOT_ALLOWED)
        corpo = json.dumps({"mensagem": "Método não permitido."}, ensure_ascii=False).encode("utf-8")
        self.send_header("Allow", "GET, POST")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(corpo)

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = _metodo_nao_permitido

    def do_HEAD(self) -> None:
        """HEAD só para os arquivos do jogo (o EmulatorJS consulta o tamanho de ROMs grandes antes de baixar)."""
        caminho = urlsplit(self.path).path
        if caminho.startswith("/jogo/arquivos/"):
            self._protegido(lambda: self._arquivo_jogo(unquote(caminho.removeprefix("/jogo/arquivos/")), corpo=False))
            return
        self._metodo_nao_permitido()

    def do_GET(self) -> None:
        """Entrega os arquivos estáticos do painel e as consultas de leitura."""
        self._protegido(self._get)

    def do_POST(self) -> None:
        """Revisa XML, registra conferências, configura e aciona a IA."""
        self._protegido(self._post)

    def _protegido(self, tratar) -> None:
        """Rede de segurança: falha inesperada vira 500 em JSON e o detalhe fica só no terminal."""
        try:
            tratar()
        except (BrokenPipeError, ConnectionResetError):
            raise
        except Exception:  # noqa: BLE001 - última barreira antes da resposta HTTP
            traceback.print_exc()
            try:
                self._json(HTTPStatus.INTERNAL_SERVER_ERROR,
                           {"mensagem": "Falha interna no painel. O detalhe foi registrado no terminal."})
            except OSError:
                pass

    def _get(self) -> None:
        self.consulta = urlsplit(self.path).query
        self.path = urlsplit(self.path).path  # parâmetros de consulta não alteram as rotas GET
        if self.path == "/api/jogo":
            self._json(HTTPStatus.OK, estado_jogo())
            return
        if self.path.startswith("/jogo/arquivos/"):
            self._arquivo_jogo(unquote(self.path.removeprefix("/jogo/arquivos/")))
            return
        if consulta := re.fullmatch(r"/api/cnpj/([0-9A-Z]{12}[0-9]{2})(/alternativa)?", self.path):
            fonte = "CNPJ.ws" if consulta[2] else "BrasilAPI"
            try:
                dados = self._cadastro_com_cache(consulta[1], fonte)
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
        if perfis := re.fullmatch(r"/api/perfis/([0-9A-Z]{12}[0-9]{2})/([0-9A-Z]{12}[0-9]{2})", self.path):
            self._consultar_perfis(perfis[1], perfis[2])
            return
        if self.path == "/api/parametros-parecer":
            self._json(HTTPStatus.OK, self._parametros_publicos())
            return
        if self.path == "/api/tabela-loja":
            self._json(HTTPStatus.OK, {"tabela": tabela_loja.resumo(tabela_loja.carregar()), "modelo": tabela_loja.MODELO})
            return
        if self.path == "/api/configuracao-ia":
            self._json(HTTPStatus.OK, self.configuracao.publica())
            return
        if self.path == "/api/configuracao-qdrant":
            self._json(HTTPStatus.OK, self._estado_qdrant())
            return
        if self.path == "/api/configuracao-tolerancias":
            self._responder_tolerancias()
            return
        if self.path == "/api/fila-produtos":
            if self.historico is None:
                self._json(HTTPStatus.CONFLICT, {"mensagem": "Sem banco de histórico para a fila de produtos."})
            else:
                self._json(HTTPStatus.OK, self.historico.fila_produtos())
            return
        if self.path == "/api/historico" or self.path.startswith("/api/historico/"):
            self._consultar_historico()
            return
        if self.path == "/api/blueajuda/temas":
            self._json(HTTPStatus.OK, {"aviso": blueajuda.carregar_conteudo()["aviso"], "confianca": blueajuda.carregar_conteudo()["confianca"],
                                       "fontes": blueajuda.carregar_conteudo()["fontes"], "temas": blueajuda.indice(),
                                       "ia": self.configuracao.analisador is not None})
            return
        if tema := re.fullmatch(r"/api/blueajuda/temas/([a-z0-9-]{1,60})", self.path):
            self._ajuda_tema(tema[1])
            return
        arquivo = ARQUIVOS.get(self.path)
        if self.path == "/api/bluesoft/referencias":
            self._consultar_bluesoft()
            return
        if self.path == "/api/bluesoft/diagnostico-ncm":
            self._diagnostico_ncm()
            return
        if self.path == "/api/bluesoft/diagnostico-cest":
            self._diagnostico_cest()
            return
        if arquivo is None:
            self._json(HTTPStatus.NOT_FOUND, {"mensagem": "Página inexistente."})
            return
        nome, tipo = arquivo
        dados = (RAIZ / "web" / nome).read_bytes()
        if nome.endswith((".css", ".js", ".svg")):
            self._asset(dados, tipo)
        else:
            self._responder(HTTPStatus.OK, dados, tipo)

    def _ajuda_tema(self, identificador: str) -> None:
        """Tema curado completo, com o tutorial já gerado pela IA para o conteúdo-fonte atual (se houver)."""
        tema = blueajuda.tema_por_id(identificador)
        if tema is None:
            self._json(HTTPStatus.NOT_FOUND, {"mensagem": "Tema inexistente."})
            return
        hash_fonte = blueajuda.hash_tema(tema)
        gerado = self.historico.tutorial_blueajuda(identificador, hash_fonte) if self.historico else None
        self._json(HTTPStatus.OK, {"tema": tema, "hash": hash_fonte, "tutorial": gerado,
                                   "ia": self.configuracao.analisador is not None})

    def _ajuda_corpo(self) -> dict | None:
        """Lê o JSON pequeno das rotas da ajuda; responde o erro e devolve None se inválido."""
        if self.headers.get("Content-Type") != "application/json":
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"mensagem": "Envie JSON."})
            return None
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
            if not 0 <= tamanho <= 2048:
                raise ValueError
            dados = json.loads(self.rfile.read(tamanho) or b"{}")
            if not isinstance(dados, dict):
                raise ValueError
        except ValueError:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "Corpo inválido."})
            return None
        return dados

    def _ajuda_ia(self, identificador: str, gerar) -> None:
        """Executa uma chamada de IA da ajuda com o mesmo bloqueio de geração do parecer."""
        tema = blueajuda.tema_por_id(identificador)
        if tema is None:
            self._json(HTTPStatus.NOT_FOUND, {"mensagem": "Tema inexistente."})
            return
        analisador = self.configuracao.analisador
        if analisador is None:
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Configure a IA (FreeLLMAPI, Gemini ou Ollama) no painel principal para usar este recurso. O conteúdo do tema continua disponível sem ela."})
            return
        if not self.configuracao.geracao.acquire(blocking=False):
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Há uma geração em andamento. Tente de novo em instantes."})
            return
        try:
            resultado = gerar(analisador, tema)
        except blueajuda.BlueAjudaInvalida as exc:
            self._json(HTTPStatus.BAD_GATEWAY, {"mensagem": f"{exc} Tente novamente; o conteúdo-fonte do tema continua válido."})
        except ParecerIndisponivel as exc:
            self._json(HTTPStatus.BAD_GATEWAY, {"mensagem": str(exc)})
        else:
            self._json(HTTPStatus.OK, {**resultado, "provedor": analisador.provedor, "modelo": analisador.modelo})
        finally:
            self.configuracao.geracao.release()

    def _ajuda_tutorial(self, identificador: str) -> None:
        if self._ajuda_corpo() is None:
            return

        def gerar(analisador, tema: dict) -> dict:
            conteudo = blueajuda.gerar_tutorial(analisador, tema)
            if self.historico:
                self.historico.salvar_tutorial_blueajuda(identificador, blueajuda.hash_tema(tema), analisador.provedor,
                                                         analisador.modelo, conteudo)
            return conteudo
        self._ajuda_ia(identificador, gerar)

    def _ajuda_pergunta(self, identificador: str) -> None:
        dados = self._ajuda_corpo()
        if dados is None:
            return
        pergunta = dados.get("pergunta")
        if not isinstance(pergunta, str) or not pergunta.strip() or len(pergunta) > blueajuda.LIMITE_PERGUNTA:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": f"Escreva uma pergunta de até {blueajuda.LIMITE_PERGUNTA} caracteres."})
            return
        self._ajuda_ia(identificador, lambda analisador, tema: blueajuda.responder_pergunta(analisador, tema, pergunta))

    def _referencias(self) -> ReferenciasERP | None:
        """Referências do Bluesoft no mesmo banco do histórico; None sem banco."""
        if self.historico is None:
            return None
        if getattr(self.historico, "_referencias_erp", None) is None:
            self.historico._referencias_erp = ReferenciasERP(self.historico.caminho)
        return self.historico._referencias_erp

    def _anexar_bluesoft(self, dados: dict) -> None:
        """Calcula o bloco "No Bluesoft" na hora; falha das referências nunca derruba a revisão."""
        try:
            if referencias := self._referencias():
                carregado = referencias.carregar()
                if bloco := espelho_erp.montar_bloco(dados, catalogo=carregado["catalogo"], figuras=carregado["figuras"],
                                                     regras_por_figura=carregado["regras_por_figura"], hoje=date.today(),
                                                     ramo_loja=carregado["ramo_loja"], catalogo_cest=self.catalogo_cest):
                    dados["bluesoft"] = bloco
                    return
        except (sqlite3.Error, ValueError, KeyError):
            dados["aviso_bluesoft"] = "As referências do Bluesoft estão ilegíveis. Importe-as novamente."
        dados.pop("bluesoft", None)

    def _consultar_bluesoft(self) -> None:
        referencias = self._referencias()
        if referencias is None:
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Não há banco para guardar as referências."})
            return
        try:
            self._json(HTTPStatus.OK, referencias.resumo())
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Referências indisponíveis."})

    def _diagnostico_ncm(self) -> None:
        """Triagem do cadastro importado: NCM suspeito, GTIN inválido e duplicado. ?formato=csv baixa a planilha."""
        referencias = self._referencias()
        try:
            catalogo = referencias.carregar()["catalogo"] if referencias else None
        except (sqlite3.Error, ValueError, KeyError):
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "As referências do Bluesoft estão ilegíveis. Importe-as novamente."})
            return
        if catalogo is None:
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Importe o cadastro de produtos antes de pedir o diagnóstico."})
            return
        diagnostico = diagnostico_ncm.diagnosticar(catalogo.produtos, catalogo_cest=self.catalogo_cest, mantidos=referencias.mantidos("ncm"))
        if parse_qs(self.consulta).get("formato") == ["csv"]:
            self._responder(HTTPStatus.OK, diagnostico_ncm.para_csv(diagnostico).encode("utf-8"), "text/csv; charset=utf-8")
            return
        diagnostico["suspeitos_total"] = len(diagnostico["suspeitos"])
        diagnostico["suspeitos"] = [s for s in diagnostico["suspeitos"] if s["nivel"] == "capitulo"][:50]
        diagnostico["gtin_duplicados"] = diagnostico["gtin_duplicados"][:20]
        self._json(HTTPStatus.OK, diagnostico)

    def _diagnostico_cest(self) -> None:
        """CEST do cadastro importado contra o recorte do Convênio ICMS 142/18. ?formato=csv baixa a planilha."""
        referencias = self._referencias()
        try:
            catalogo = referencias.carregar()["catalogo"] if referencias else None
        except (sqlite3.Error, ValueError, KeyError):
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "As referências do Bluesoft estão ilegíveis. Importe-as novamente."})
            return
        if catalogo is None:
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Importe o cadastro de produtos antes de pedir o diagnóstico."})
            return
        if self.catalogo_cest is None:
            self._json(HTTPStatus.CONFLICT, {"mensagem": "O recorte do CEST não está carregado neste painel."})
            return
        diagnostico = diagnostico_cest.conferir_cest_cadastro(
            catalogo.produtos, self.catalogo_cest, mantidos={d: referencias.mantidos(d) for d in ("cest", "sem_cest")})
        if parse_qs(self.consulta).get("formato") == ["csv"]:
            self._responder(HTTPStatus.OK, diagnostico_cest.para_csv(diagnostico).encode("utf-8"), "text/csv; charset=utf-8")
            return
        diagnostico["sem_cest"] = diagnostico["sem_cest"][:30]
        diagnostico["cest_incompativel"] = diagnostico["cest_incompativel"][:30]
        diagnostico["cest_inexistente"] = diagnostico["cest_inexistente"][:10]
        self._json(HTTPStatus.OK, diagnostico)

    def _importar_bluesoft(self) -> None:
        """Importa figuras, regras de uma figura ou catálogo de produtos; cada tipo substitui o anterior."""
        referencias = self._referencias()
        if referencias is None:
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Não há banco para guardar as referências."})
            return
        if self.headers.get_content_type() != "application/json":
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"mensagem": "Envie os dados em JSON."})
            return
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
            if not 0 < tamanho <= LIMITE_TEXTO:
                raise ValueError("Tamanho da importação inválido (máximo 12 MB).")
            dados = json.loads(self.rfile.read(tamanho).decode("utf-8"))
            if not isinstance(dados, dict) or not isinstance(dados.get("texto", ""), str):
                raise ValueError("Envie {\"tipo\": ..., \"texto\": ...}.")
            tipo, texto = dados.get("tipo"), dados.get("texto", "")
            if dados.get("apagar"):
                referencias.apagar(tipo, str(dados.get("figura", "")))
                resposta = {"apagado": tipo}
            elif tipo == "figuras":
                resposta = referencias.importar_figuras(texto)
            elif tipo == "regras":
                resposta = referencias.importar_regras(str(dados.get("figura", "")), texto)
            elif tipo == "catalogo":
                resposta = referencias.importar_catalogo(texto)
            elif tipo == "decisao":
                resposta = referencias.decidir(str(dados.get("dominio", "")), str(dados.get("codigo", "")),
                                               str(dados.get("valor", "")), str(dados.get("decisao", "")))
            elif tipo == "ramo_loja":
                resposta = referencias.definir_ramo_loja(texto)
            else:
                raise ValueError("Tipo desconhecido: use figuras, regras ou catalogo.")
        except (UnicodeError, json.JSONDecodeError):
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "JSON de importação inválido."})
            return
        except ValueError as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc)})
            return
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Não foi possível gravar as referências."})
            return
        self._json(HTTPStatus.OK, {**resposta, "resumo": referencias.resumo()})

    def _consultar_historico(self) -> None:
        try:
            if self.path == "/api/historico":
                registros = self.historico.recentes() if self.historico else []
                self._json(HTTPStatus.OK, {"revisoes": registros})
                return
            referencia = re.fullmatch(ROTA_REVISAO_HISTORICO, self.path)
            resultado = self.historico.obter(int(referencia[1])) if self.historico and referencia else None
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Histórico indisponível."})
            return
        if resultado is None:
            self._json(HTTPStatus.NOT_FOUND, {"mensagem": "Revisão não encontrada."})
            return
        if resultado.get("modo_analise") == "real" and "orientacao_entrada" not in resultado:
            resultado["orientacao_entrada"] = orientar_entrada(resultado)
        tabela = resultado.get("tabela_cbenef") or {}
        edicao = next((edicao for edicao in self.edicoes_cbenef if edicao.versao == tabela.get("versao")
                      and edicao.fonte == tabela.get("fonte") and edicao.inicio.isoformat() == tabela.get("inicio")), None)
        if edicao:
            for item in resultado.get("itens", []):
                beneficio = edicao.codigos.get(item.get("cbenef"))
                if beneficio and beneficio.descricao_abreviada and beneficio.dispositivo == item.get("dispositivo_cbenef"):
                    item.setdefault("descricao_cbenef", beneficio.descricao_abreviada)
        self._anexar_bluesoft(resultado)
        if fila := resultado.get("fila_ia"):
            if aviso := fila_ia.aviso_configuracao(fila, self.configuracao.analisador):
                resultado["aviso_configuracao_fila"] = aviso
        self._json(HTTPStatus.OK, resultado)

    def _parametros_publicos(self) -> dict:
        atual = parametros.carregar()
        analisador = self.configuracao.analisador
        return {**atual, "limite_instrucoes": parametros.LIMITE_INSTRUCOES,
                "pesquisa_disponivel": getattr(analisador, "pesquisar", None) is not None,
                "padrao_dominios": list(parametros.DOMINIOS_OFICIAIS), "padrao_leis": list(parametros.LEIS_PADRAO),
                "limite_leis": parametros.LIMITE_LEIS, "limite_lei": parametros.LIMITE_LEI}

    def _salvar_parametros(self) -> None:
        """Grava instruções, pesquisa web e domínios oficiais usados no próximo parecer."""
        if self.headers.get("Content-Type") != "application/json":
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"mensagem": "Envie os parâmetros em JSON."})
            return
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
            if not 0 < tamanho <= 64 * 1024:
                raise ValueError("Tamanho dos parâmetros inválido.")
            parametros.salvar(json.loads(self.rfile.read(tamanho)))
        except (ValueError, UnicodeDecodeError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc) or "Parâmetros inválidos."})
            return
        except OSError:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Não foi possível gravar os parâmetros."})
            return
        self._json(HTTPStatus.OK, {**self._parametros_publicos(), "mensagem": "Parâmetros salvos. Valem para os próximos pareceres."})

    def _importar_tabela_loja(self) -> None:
        """Importa (ou remove) a tabela fiscal da loja: JSON {"fonte", "csv"} ou {"remover": true}."""
        if self.headers.get("Content-Type") != "application/json":
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"mensagem": "Envie a tabela em JSON."})
            return
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
            if not 0 < tamanho <= 3 * tabela_loja.MAX_BYTES:
                raise ValueError("Tamanho da tabela inválido.")
            pedido = json.loads(self.rfile.read(tamanho))
            if not isinstance(pedido, dict):
                raise ValueError("Pedido inválido.")
            if pedido.get("remover") is True:
                tabela_loja.remover()
                self._json(HTTPStatus.OK, {"tabela": None, "mensagem": "Tabela da loja removida."})
                return
            if not isinstance(pedido.get("csv"), str) or not isinstance(pedido.get("fonte"), str):
                raise ValueError("Envie a fonte e o conteúdo do CSV.")
            tabela = tabela_loja.ler_csv(pedido["csv"].encode("utf-8"), pedido["fonte"])
            tabela_loja.salvar(tabela)
        except (ValueError, UnicodeError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc) or "Tabela inválida."})
            return
        except OSError:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Não foi possível gravar a tabela."})
            return
        resumo = tabela_loja.resumo(tabela)
        self._json(HTTPStatus.OK, {"tabela": resumo, "mensagem": f"Tabela importada: {resumo['linhas']} linhas. "
                                   "Vale para as próximas revisões."})

    def _tolerancias_ativas(self) -> Tolerancias:
        """Limites desta revisão: os fixados pelo processo, a preferência gravada ou o padrão."""
        if self.tolerancias is not None:
            return self.tolerancias
        try:
            gravada = self.historico.preferencia("tolerancias") if self.historico else None
            return Tolerancias.de_dados(gravada["valor"]) if gravada else PADRAO
        except (sqlite3.Error, ValueError, KeyError, TypeError):
            return PADRAO  # preferência ilegível não impede a revisão; o painel mostra o padrão

    def _responder_tolerancias(self) -> None:
        ativas = self._tolerancias_ativas()
        gravada = None
        if self.tolerancias is None and self.historico:
            try:
                gravada = self.historico.preferencia("tolerancias")
            except sqlite3.Error:
                gravada = None
        self._json(HTTPStatus.OK, {
            "valores": ativas.valores(), "padrao": PADRAO.valores(),
            "limites": {campo: {"unidade": unidade, "maximo": format(maximo, "f")}
                        for campo, unidade, maximo in Tolerancias.LIMITES},
            "personalizada": ativas != PADRAO, "atualizado_em": gravada["atualizado_em"] if gravada else None,
            "editavel": self.tolerancias is None and self.historico is not None,
        })

    def _decidir_produto(self) -> None:
        """Grava a decisão do contador (confirmado/rejeitado) para um produto e um tema da fila."""
        if self.historico is None:
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Sem banco de histórico para a fila de produtos."})
            return
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
            if not 0 < tamanho <= 4096:
                raise ValueError
            dados = json.loads(self.rfile.read(tamanho).decode("utf-8"))
            chave, tema, decisao = dados["chave"], dados["tema"], dados["decisao"]
            if (not isinstance(chave, str) or not re.fullmatch(r"(gtin|cprod):[0-9A-Za-z:._/-]{1,80}", chave)
                    or tema not in TEMAS_PROVA or decisao not in ("confirmado", "rejeitado")):
                raise ValueError
        except (ValueError, KeyError, TypeError, UnicodeDecodeError):
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "Informe chave do produto, tema e decisão "
                                                            "(confirmado ou rejeitado)."})
            return
        descricao = str(dados.get("descricao", ""))[:200]
        self.historico.decidir_produto(chave, tema, decisao, descricao=descricao)
        self._json(HTTPStatus.OK, {"salvo": True})

    def _salvar_tolerancias(self) -> None:
        if self.tolerancias is not None or self.historico is None:
            self._json(HTTPStatus.CONFLICT, {"mensagem": "As tolerâncias foram fixadas ao iniciar o painel "
                                                          "(--tolerancias-json) ou não há banco de preferências."})
            return
        if self.headers.get_content_type() != "application/json":
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"mensagem": "Envie as tolerâncias em JSON."})
            return
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
            if not 0 < tamanho <= 4096:
                raise ValueError("Tamanho da configuração inválido.")
            bruto = self.rfile.read(tamanho)
            dados = json.loads(bruto.decode("utf-8"), parse_float=str)
            if isinstance(dados, dict) and dados == {"restaurar": True}:
                novas = PADRAO
            else:
                novas = Tolerancias.de_dados(dados)
        except (UnicodeError, json.JSONDecodeError):
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "JSON de tolerâncias inválido."})
            return
        except ValueError as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc)})
            return
        try:
            if novas == PADRAO:
                self.historico.apagar_preferencia("tolerancias")
            else:
                self.historico.salvar_preferencia("tolerancias", novas.valores())
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Não foi possível gravar as tolerâncias."})
            return
        self._responder_tolerancias()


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
            if provedor in PROVEDORES_EXTERNOS and dados.get("autorizar_envio_externo") is not True:
                raise ValueError("Autorize o envio de dados fiscais ao provedor externo selecionado.")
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
                elif not chave:
                    analisador = _analisador_externo("gemini", modelo or None)
                elif not re.fullmatch(r"[!-~]+", chave):
                    raise ValueError("A chave contém espaços internos ou caracteres invisíveis. Copie novamente o valor da chave.")
                else:
                    analisador = AnalisadorGemini(chave, modelo or MODELO_GEMINI_PADRAO)
                if dados.get("lembrar") is True:
                    # Reaplicar sem redigitar também salva: usa a chave já carregada nesta execução.
                    chave = chave or getattr(analisador, "_chave", "")
                    if not chave:
                        raise ValueError("Para salvar neste computador, preencha a chave uma vez.")
                    try:
                        credenciais.salvar(chave, analisador.modelo)
                    except (OSError, AttributeError) as exc:
                        raise ValueError(f"Falha ao salvar a chave protegida no perfil Windows: {exc}") from None
            elif provedor == "eazydata":
                chave = dados.get("chave", "").strip()
                if not chave and isinstance(atual, AnalisadorEazyData):
                    chave = atual._chave
                analisador = AnalisadorEazyData(chave or _chave_configurada("EAZYDATA_API_KEY"),
                                               modelo or _chave_configurada("EAZYDATA_MODEL") or AnalisadorEazyData.modelo_padrao)
            elif provedor == "openrouter":
                chave = dados.get("chave", "").strip()
                if not chave and isinstance(atual, AnalisadorOpenRouter):
                    chave = atual._chave
                modelo_openrouter = modelo or AnalisadorOpenRouter.modelo_padrao
                analisador = AnalisadorOpenRouter(chave or _chave_configurada("OPENROUTER_API_KEY"),
                                                  modelo_openrouter)
            elif provedor == "nvidia":
                chave = dados.get("chave", "").strip()
                chave = re.sub(r"^(?:Bearer\s+)", "", chave, flags=re.I).strip()
                if not chave and isinstance(atual, AnalisadorNvidia):
                    chave = atual._chave
                analisador = AnalisadorNvidia(chave or _chave_configurada("NVIDIA_API_KEY"),
                                              modelo or _chave_configurada("NVIDIA_MODEL") or AnalisadorNvidia.modelo_padrao)
            elif provedor == "freellm":
                chave = dados.get("chave", "").strip()
                chave = re.sub(r"^(?:\$env:|export\s+)?FREELLM_API_KEY\s*=\s*", "", chave, flags=re.I).strip()
                if len(chave) >= 2 and chave[0] == chave[-1] and chave[0] in ("'", '"'):
                    chave = chave[1:-1].strip()
                if not chave and isinstance(atual, AnalisadorFreeLLM):
                    chave = atual._chave  # reaplica sem pedir a chave de novo
                # Chave digitada fica só na memória do processo; nunca em arquivo nem na resposta.
                analisador = AnalisadorFreeLLM(chave or _chave_freellm(), modelo or "auto")
            elif provedor == "ollama":
                porta = dados.get("porta", 11434)
                if not modelo or type(porta) is not int or not 1024 <= porta <= 65535:
                    raise ValueError("Informe o modelo Ollama e uma porta entre 1024 e 65535.")
                analisador = AnalisadorOllama(modelo, porta)
            elif provedor == "simulado":
                analisador = None
            else:
                raise ValueError("Selecione um provedor de IA.")
        except (json.JSONDecodeError, UnicodeError, TypeError, AttributeError):
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "Configuração inválida."})
            return
        except ValueError as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc)})
            return
        self.configuracao.analisador = analisador
        self._json(HTTPStatus.OK, self.configuracao.publica())

    def _estado_qdrant(self) -> dict[str, object]:
        """Estado público da base de legislação; nunca inclui a chave."""
        configuracao = _configuracao_qdrant()
        estado: dict[str, object] = {"configurado": configuracao is not None, "url": None, "origem": None,
                                     "versao_local": None, "trechos_locais": 0}
        if configuracao:
            estado.update(url=configuracao[0], origem=configuracao[2])
        try:
            cache = CacheLocal(_caminho_cache_rag())
            estado.update(versao_local=cache.versao(), trechos_locais=cache.total())
        except (OSError, sqlite3.Error):
            pass
        return estado

    def _salvar_qdrant(self) -> None:
        """Testa a URL e a chave de leitura no Qdrant e, se responder, guarda no perfil Windows."""
        if self.headers.get("Content-Type") != "application/json":
            self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"mensagem": "Envie a configuração em JSON."})
            return
        try:
            tamanho = int(self.headers.get("Content-Length", "0"))
            if not 0 < tamanho <= 4096:
                raise ValueError("Tamanho da configuração inválido.")
            dados = json.loads(self.rfile.read(tamanho))
            url, chave = str(dados.get("url") or "").strip(), str(dados.get("chave") or "").strip()
            if not chave or not re.fullmatch(r"[!-~]+", chave):
                raise ValueError("Informe a chave somente leitura do Qdrant.")
            versao = ClienteQdrant(url, chave).colecao_do_alias(COLECAO_ALIAS)
            try:
                credenciais.salvar_qdrant(url, chave)
            except OSError as exc:
                raise ValueError(f"Falha ao salvar a chave protegida no perfil Windows: {exc}") from None
        except (json.JSONDecodeError, UnicodeError, TypeError, AttributeError):
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "Configuração inválida."})
            return
        except QdrantIndisponivel as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": f"Não foi possível usar o Qdrant: {exc}"})
            return
        except ValueError as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc)})
            return
        _sincronizar_rag_em_segundo_plano()
        self._json(HTTPStatus.OK, {**self._estado_qdrant(), "versao_remota": versao})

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

    def _sugerir_cenarios(self) -> None:
        """Até 3 cenários de conclusão por alerta pendente, sugeridos pela IA; nada é gravado."""
        analisador = self.configuracao.analisador
        if analisador is None:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": "Configure o FreeLLMAPI, o Gemini ou o Ollama para sugerir cenários."})
            return
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            if self.headers.get("Content-Type") != "application/json" or not 0 < tamanho <= 262_144:
                raise ValueError("Envie os alertas em JSON (até 256 KB).")
            pedido = json.loads(self.rfile.read(tamanho))
            if isinstance(pedido, dict) and isinstance(pedido.get("nota"), dict):
                pedido["nota"]["instrucoes_revisor"] = config_atual().get("instrucoes") or ""
        except (ValueError, UnicodeError) as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc) if isinstance(exc, ValueError) and not isinstance(
                exc, json.JSONDecodeError) else "JSON inválido."})
            return
        if not self.configuracao.geracao.acquire(blocking=False):
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Há uma geração da IA em andamento. Tente em instantes."})
            return
        try:
            self._json(HTTPStatus.OK, sugerir_cenarios(analisador, pedido))
        except ValueError as exc:
            status = HTTPStatus.BAD_GATEWAY if isinstance(exc, ParecerIndisponivel) else HTTPStatus.BAD_REQUEST
            self._json(status, {"mensagem": str(exc)})
        finally:
            self.configuracao.geracao.release()

    def _analise_ia(self, dados: dict[str, object], analisador) -> None:
        """A IA decide as pendências de enquadramento antes do parecer; as contas seguem com o motor.

        Falha da IA não impede o parecer: vira aviso e as pendências continuam com a pessoa.
        """
        dados.pop("aviso_analise_ia", None)
        identificador = dados.get("id_historico")
        if analisador is None or not self.historico or not identificador or dados.get("modo_analise") != "real":
            return
        feitos = set(dados.get("alertas_confirmados", []))
        pendentes = [a for a in dict.fromkeys(dados.get("alertas", [])) if a not in feitos]
        try:
            saida = pesquisa_ia.pesquisar(analisador, dados, pendentes)
            gravados = self.historico.conferir_pela_ia(
                identificador, [(d["alerta"], d["decisao"], d["resposta"]) for d in saida["decididas"]])
            atual = self.historico.obter(identificador) or {}
        except (ParecerIndisponivel, FalhaTemporaria, ValueError, sqlite3.Error) as exc:
            dados["aviso_analise_ia"] = f"A análise da IA não concluiu ({exc}). As pendências continuam com você."
            return
        for chave in ("alertas_confirmados", "decisoes_alertas", "respostas_conferencia", "alertas_decididos_pela_ia",
                      "versao_conferencias"):
            if chave in atual:
                dados[chave] = atual[chave]
        dados["analise_ia"] = {"resolvidas": gravados, "inconclusivas": saida["inconclusivas"],
                               "conflitos": [i["alerta"] for i in saida["inconclusivas"] if i.get("conflito")],
                               "com_o_revisor": saida["com_o_revisor"], "usou_busca_web": saida["usou_busca_web"],
                               "aviso_busca_web": saida["aviso_busca_web"],
                               "provedor": analisador.provedor, "modelo": analisador.modelo}

    def _gerar_parecer(self, dados: dict[str, object]) -> None:
        analisador = self.configuracao.analisador
        inicio = perf_counter()
        categoria_falha = None
        try:
            if config_atual().get("ia_decide_pendencias"):
                # Opt-in: a IA grava decisões de enquadramento; sem a opção, toda decisão é do revisor.
                self._analise_ia(dados, analisador)
            # Leis de fundamentação geral vêm de "Parâmetros do parecer"; as instruções seguem em instrucoes_revisor
            # e a pesquisa na web do parecer é a de pesquisa_web.py (uma só de cada).
            dados["parametros_analista"] = {"instrucoes": "", "pesquisar_web": False,
                                            "leis": config_atual().get("leis") or []}
            dados.pop("pesquisa_previa", None)
            def salvar_grupo() -> None:
                if self.historico and dados.get("id_historico"):
                    self.historico.atualizar(dados["id_historico"], dados)
            usado = analisador
            if (analisador is not None and self.historico and dados.get("id_historico")
                    and dados.get("modo_analise") == "real"):
                # Mesmo produto e mesmo contexto de uma revisão anterior: reaproveita o parecer do item.
                usado = MemoriaParecer(analisador, self.historico.caminho, dados["id_historico"])
            parecer, citacoes = gerar_por_grupos(dados, usado, salvar_grupo)
            dados.setdefault("tempos_segundos", {})["parecer"] = round(perf_counter() - inicio, 3)
            dados.update(parecer=parecer, fontes_citadas=citacoes, estado_validacao_parecer="consistente",
                         **campos_origem_parecer(dados))
            dados.pop("aviso_parecer", None)
        except ParecerIndisponivel as exc:
            categoria_falha = type(exc).__name__
            dados["aviso_parecer"] = str(exc)
            if dados.get("parecer_deterministico"):
                dados.update(parecer=dados["parecer_deterministico"], fontes_citadas=[],
                             origem_parecer="pendente", modelo_parecer="regras determinísticas; interpretação pendente",
                             estado_validacao_parecer="inconsistente")
            elif isinstance(exc, ParecerInconsistente):
                dados["estado_validacao_parecer"] = "inconsistente"
        if dados.get("modo_analise") != "demonstracao":
            registrar_parecer(dados, "interrompido" if categoria_falha else "concluido",
                              perf_counter() - inicio, canal="http", categoria_falha=categoria_falha)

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
                    if not self.configuracao.analisador:
                        raise ValueError("Nenhum provedor de IA ativo nesta execução do painel. Aplique a "
                                         "configuração em Configuração da IA (ou salve a chave Gemini no perfil Windows).")
                    if not 0 < tamanho <= LIMITE_XML:
                        raise ValueError("Respostas inválidas.")
                    respostas = json.loads(self.rfile.read(tamanho))
                    if not isinstance(respostas, dict):
                        raise ValueError("Respostas inválidas.")
                    self.historico.solicitar_conclusao(identificador, respostas, fila_ia.novo(self.configuracao.analisador))
                except ValueError as exc:
                    self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc)})
                    return
                self._json(HTTPStatus.OK, self.historico.obter(identificador))
                return
            if dados.get("origem_parecer") not in {*PROVEDORES_EXTERNOS, "ollama", "misto", "nao_registrada"}:
                if dados.get("modo_analise") not in {"real", "conferencia_documental"} and not self.demonstracao:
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

    def _pesquisar_pendencias(self, revisao: int) -> None:
        """A IA pesquisa os alertas pendentes de enquadramento; o que ela sustenta com fonte sai das pendências."""
        analisador = self.configuracao.analisador
        if not self.historico or (resultado := self.historico.obter(revisao)) is None:
            self._json(HTTPStatus.NOT_FOUND, {"mensagem": "Revisão inexistente."})
            return
        if analisador is None:
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Configure a IA (FreeLLMAPI, Gemini ou Ollama) no painel para pesquisar as pendências."})
            return
        if resultado.get("modo_analise") != "real":
            self._json(HTTPStatus.CONFLICT, {"mensagem": "A pesquisa vale só para revisões reais."})
            return
        feitos = set(resultado.get("alertas_confirmados", []))
        pendentes = [a for a in dict.fromkeys(resultado.get("alertas", [])) if a not in feitos]
        if not self.configuracao.geracao.acquire(blocking=False):
            self._json(HTTPStatus.CONFLICT, {"mensagem": "Há uma geração em andamento. Tente de novo em instantes."})
            return
        try:
            saida = pesquisa_ia.pesquisar(analisador, resultado, pendentes)
            gravados = self.historico.conferir_pela_ia(
                revisao, [(d["alerta"], d["decisao"], d["resposta"]) for d in saida["decididas"]])
        except (ParecerIndisponivel, FalhaTemporaria, ValueError) as exc:
            self._json(HTTPStatus.BAD_GATEWAY, {"mensagem": f"{exc} As pendências continuam como estavam."})
            return
        except sqlite3.Error:
            self._json(HTTPStatus.SERVICE_UNAVAILABLE, {"mensagem": "Falha ao salvar as decisões da pesquisa."})
            return
        finally:
            self.configuracao.geracao.release()
        self._json(HTTPStatus.OK, {"resolvidas": gravados, "inconclusivas": saida["inconclusivas"],
                                   "conflitos": [i["alerta"] for i in saida["inconclusivas"] if i.get("conflito")],
                                   "com_o_revisor": saida["com_o_revisor"], "usou_busca_web": saida["usou_busca_web"],
                                   "aviso_busca_web": saida["aviso_busca_web"],
                                   "provedor": analisador.provedor, "modelo": analisador.modelo})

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
            atual = self.historico.obter(revisao) or {}
            self._json(HTTPStatus.OK, {"salvo": True, "conclusao": concluir(atual)})

    def _post(self) -> None:
        """Despacha as rotas POST; revisão de XML (/api/revisar, /api/exemplo) em _revisar_xml."""
        destino = urlsplit(self.path)
        simples = {"/api/parametros-parecer": self._salvar_parametros, "/api/tabela-loja": self._importar_tabela_loja,
                   "/api/cenarios": self._sugerir_cenarios, "/api/testar-ia": self._testar_ia,
                   "/api/configuracao-ia": self._salvar_configuracao,
                   "/api/configuracao-qdrant": self._salvar_qdrant,
                   "/api/configuracao-tolerancias": self._salvar_tolerancias,
                   "/api/fila-produtos": self._decidir_produto,
                   "/api/bluesoft/importar": self._importar_bluesoft}
        if destino.path in simples:
            simples[destino.path]()
            return
        if revisao := re.fullmatch(ROTA_REVISAO_HISTORICO + r"/(pesquisar-pendencias|parecer|conferencia)", destino.path):
            acoes = {"pesquisar-pendencias": self._pesquisar_pendencias,
                     "parecer": self._recuperar_parecer, "conferencia": self._conferir_alertas}
            acoes[revisao[2]](int(revisao[1]))
            return
        if ajuda := re.fullmatch(r"/api/blueajuda/temas/([a-z0-9-]{1,60})/(tutorial|pergunta)", destino.path):
            (self._ajuda_tutorial if ajuda[2] == "tutorial" else self._ajuda_pergunta)(ajuda[1])
            return
        self._revisar_xml(destino)

    def _revisar_xml(self, destino) -> None:
        """Revisa um XML enviado pelo formulário ou usa o exemplo local."""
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
        demonstracao = self.demonstracao or destino.path == "/api/exemplo"
        try:
            xml = (RAIZ / "exemplo.xml").read_bytes() if destino.path == "/api/exemplo" else self.rfile.read(tamanho)
            nota = ler_nfe(BytesIO(xml))
            if not nota.em_escopo:
                ignorada = revisar(nota, Regime.A_CONFIRMAR, Regime.A_CONFIRMAR)
                dados = ignorada.para_saida(nota, demonstracao=demonstracao)
                if not demonstracao:
                    registrar_revisao(dados, "sem_registro", hash_xml=hashlib.sha256(xml).hexdigest())
                self._json(HTTPStatus.OK, dados)
                return
            try:
                destinatario = Regime(parametros.get("destinatario", [""])[0])
            except ValueError:
                raise ValueError("Informe o regime do destinatário na data da emissão.") from None
            finalidade = parametros.get("finalidade", [""])[0]
            if finalidade not in FINALIDADES:
                raise ValueError("Finalidade da compra inválida.")
            informado = parametros.get("emitente", ["auto"])[0]
            emitente = nota.regime_emitente_xml() if informado == "auto" else Regime(informado)
            contexto = Contexto(**{campo: parametros.get(campo, [""])[0] for campo in Contexto.__dataclass_fields__})
            perfis_aplicados = {}
            if not demonstracao:
                destinatario, contexto, finalidade, perfis_aplicados = self._aplicar_perfis(
                    nota, destinatario, contexto, finalidade)
            fichas = json.loads(unquote(self.headers.get("X-Fichas", "{}")))
            originais = self._originais_referenciadas(nota) if not demonstracao else {}
            inicio_motor = perf_counter()
            resultado = revisar(
                nota, emitente, destinatario, originais=originais,
                edicoes_cbenef=self.edicoes_cbenef if destino.path != "/api/exemplo" else (),
                demonstracao=demonstracao,
                catalogo_cest=self.catalogo_cest, contexto=contexto, fichas=fichas,
                tolerancias=self._tolerancias_ativas(), finalidade_compra=finalidade,
                semantica=(None if demonstracao else _semantica_da_nota(nota, self.configuracao.analisador)),
                confirmacoes=(self.historico.confirmacoes_produto() if self.historico and not demonstracao else None),
            )
        except XMLInvalido as exc:
            self._json(HTTPStatus.BAD_REQUEST, {
                "mensagem": "Não foi possível ler a NF-e. Envie o XML original completo.",
                "detalhe": str(exc),
            })
            return
        except ValueError as exc:
            self._json(HTTPStatus.BAD_REQUEST, {"mensagem": str(exc)})
            return
        dados = resultado.para_saida(nota, demonstracao=demonstracao)
        if not demonstracao:
            dados["cnpj_emitente"] = nota.cnpj_emitente
        if not demonstracao:
            dados["tempos_segundos"] = {"motor": round(perf_counter() - inicio_motor, 3)}
        if resultado.status == "revisada" and contexto != Contexto():
            dados["contexto_declarado"] = asdict(contexto)
        if resultado.status == "revisada":
            dados["finalidade_compra"] = finalidade or None
            if perfis_aplicados:
                dados["perfis_aplicados"] = perfis_aplicados
            dados["operacao"] = {
                "tipo": nota.tipo_operacao, "natureza": nota.natureza_operacao, "destino": nota.destino_operacao,
                "ind_ie_destinatario": nota.ind_ie_destinatario, "destinatario": nota.nome_destinatario,
                "cnpj_destinatario": nota.cnpj_destinatario, "emitente": nota.nome_emitente,
                "informacoes_complementares": nota.informacoes_complementares,
            }
        if resultado.status == "revisada":
            dados["documento"] = {"numero": nota.numero_nota, "serie": nota.serie, "chave": nota.chave,
                                  "referencias": list(nota.referencias)}
            dados.update(
                emissao=nota.emissao.isoformat(), uf_emitente=nota.uf_emitente, uf_fornecedor=nota.uf_fornecedor,
                ind_final=nota.ind_final,
                crt_emitente=nota.crt, finalidade_nfe=nota.finalidade_nfe,
                origem_parecer="simulado" if demonstracao else "pendente",
            )
            if nota.uf_destinatario != "SP":
                dados["aviso_parecer"] = (
                    "A IA pode explicar as verificações documentais disponíveis para MG."
                    if self.configuracao.analisador else
                    "Configure um provedor de IA para explicar as verificações documentais desta NF-e."
                )
            elif not demonstracao:
                dados["aviso_parecer"] = ("Parecer pendente." if self.configuracao.analisador
                                          else "Parecer pendente. Configure um provedor de IA para gerar.")
        if resultado.status == "revisada" and not demonstracao:
            dados["orientacao_entrada"] = orientar_entrada(dados)
        if resultado.status == "revisada" and not demonstracao:
            self._anexar_bluesoft(dados)
        if self.base_legal and resultado.status == "revisada":
            try:
                dados["fontes_legais"] = self.base_legal.buscar(nota)
            except sqlite3.Error:
                dados["aviso_base_legal"] = "Consulta à base legal indisponível."
        recuperador = (_recuperador_legislacao(self.configuracao.analisador)
                       if resultado.status == "revisada" and not demonstracao else None)
        if recuperador:
            try:
                presentes = {f["codigo"] for f in dados.get("fontes_legais", [])}
                dados.setdefault("fontes_legais", []).extend(recuperador.buscar(nota, presentes))
                cliente_rag = getattr(recuperador, "cliente", None)
                if getattr(cliente_rag, "usou_reserva", False):
                    dados["aviso_rag"] = ("Qdrant indisponível: trechos de legislação vindos da cópia local "
                                          f"({cliente_rag.cache.versao()}).")
            except (QdrantIndisponivel, EmbeddingsIndisponiveis) as exc:
                dados["aviso_rag"] = f"Base de legislação (Qdrant) indisponível: {exc}"
        salvar_historico = self.historico and destino.path == "/api/revisar" and nota.emissao and resultado.status == "revisada"
        hash_xml = hashlib.sha256(xml).hexdigest() if salvar_historico or not demonstracao else None
        persistencia = "sem_registro"
        embeddings = None
        modelo_embeddings = self.vetorizador.modelo if self.vetorizador else None
        if salvar_historico:
            dados["hash_xml"] = hash_xml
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
            except RevisaoDuplicada as exc:
                if not demonstracao:
                    registrar_revisao(dados, "duplicada", revisao_id=exc.identificador)
                self._json(HTTPStatus.CONFLICT, {"mensagem": str(exc), "revisao_existente": exc.identificador})
                return
            except sqlite3.Error:
                persistencia = "indisponivel"
                dados["aviso_historico"] = "Revisão concluída. O histórico está indisponível para gravação."
            else:
                persistencia = "salva"
                try:
                    if sugestoes := self.historico.sugestoes_memoria(dados, dados["id_historico"]):
                        dados["sugestoes_memoria"] = sugestoes
                except sqlite3.Error:
                    pass
                self._guardar_perfis(nota, destinatario, contexto, finalidade, dados["id_historico"], perfis_aplicados)
        if not demonstracao:
            registrar_revisao(dados, persistencia, hash_xml=hash_xml)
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
    host_render = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip().lower() or None
    porta_padrao = os.environ.get("PORT", "10000") if host_render else 8771
    cli.add_argument("--porta", type=int, default=porta_padrao)
    cli.add_argument("--banco", type=Path, default=RAIZ / "historico.sqlite3")
    cli.add_argument("--rede", metavar="IP", help="Compartilha o painel na rede privada (ex.: IP do Radmin VPN). "
                     "Exige a senha em REVISOR_SENHA_REDE; as outras máquinas abrem http://IP:porta.")
    provedores = cli.add_mutually_exclusive_group()
    provedores.add_argument("--modelo-ollama", help="Modelo de texto instalado no Ollama local.")
    provedores.add_argument("--modelo-gemini", help="Sobrescreve o modelo padrão da API Gemini.")
    cli.add_argument("--autorizar-ia-externa", choices=PROVEDORES_EXTERNOS,
                     help="Autoriza o provedor externo a receber contexto fiscal nesta execução.")
    cli.add_argument("--reserva-ia-externa", choices=("gemini", "freellm"),
                     help="Autoriza explicitamente um segundo provedor, como reserva do Gemini ou FreeLLMAPI.")
    cli.add_argument("--modelo-embeddings", help="Modelo de embeddings instalado no Ollama local.")
    cli.add_argument("--porta-ollama", type=int, default=11434)
    cli.add_argument("--base-legal-json", type=Path, default=RAIZ / "exemplo-base-legal.json",
                     help="Importa fontes legais para o banco local (padrão: Portaria SRE 70/2025).")
    cli.add_argument("--cbenef-json", type=Path, default=CATALOGO_OFICIAL,
                     help="Catálogo de edições cBenef SP (padrão: edição oficial 20260901).")
    cli.add_argument("--validade-cest-dias", type=int, default=90,
                     help="Idade máxima do snapshot CEST em dias (padrão: 90).")
    cli.add_argument("--tolerancias-json", type=Path,
                     help="Fixa as tolerâncias aritméticas nesta execução (a aba de configuração fica somente leitura).")
    cli.add_argument("--concorrencia-ia", type=int, choices=(1, 2), default=2, help="Chamadas simultâneas por parecer na fila.")
    args = cli.parse_args()
    global PASTA_JOGO
    if jogo_drive.configurado() and not os.environ.get("REVISOR_PASTA_JOGO"):
        PASTA_JOGO = Path(tempfile.gettempdir()) / "revisor-jogo"
    jogo_drive.iniciar(PASTA_JOGO)
    principal, reserva = args.autorizar_ia_externa, args.reserva_ia_externa
    if args.modelo_ollama and principal:
        cli.error("Escolha Ollama local ou autorize um provedor externo.")
    if args.modelo_gemini and principal != "gemini":
        cli.error("Use --autorizar-ia-externa gemini para configurar um modelo Gemini.")
    if reserva and {principal, reserva} != {"gemini", "freellm"}:
        cli.error("A reserva externa exige autorização para Gemini e FreeLLMAPI, em papéis diferentes.")
    if not 1024 <= args.porta_ollama <= 65535:
        cli.error("A porta do Ollama deve estar entre 1024 e 65535.")
    try:
        analisador: AnalisadorContextual | None = None
        if args.modelo_ollama:
            analisador = AnalisadorOllama(args.modelo_ollama, args.porta_ollama)
        elif principal:
            analisador = _analisador_externo(principal, args.modelo_gemini)
            if reserva:
                analisador = AnalisadorComReserva(analisador, _analisador_externo(reserva))
        else:
            analisador = _gemini_salvo()
        tolerancias = carregar_tolerancias(args.tolerancias_json) if args.tolerancias_json else None
        edicoes = carregar_edicoes(args.cbenef_json) if args.cbenef_json else ()
        catalogo_cest = CatalogoCEST.carregar(RAIZ / "cest-confaz.json", args.validade_cest_dias)
        parametros.caminho = Path(args.banco).resolve().parent / "parametros-parecer.json"
        tabela_loja.caminho = Path(args.banco).resolve().parent / "tabela-fiscal-loja.json"
        if copia := backup.antes_de_migrar(args.banco, VERSAO_ESQUEMA):
            print(f"Cópia de segurança do banco antes da atualização: {copia}")
        historico = Historico(args.banco, remoto=turso_do_ambiente())  # memória de produto compartilhada, se configurada
        base_legal = BaseLegal(args.banco)
        backup.marcar_versao(args.banco, VERSAO_ESQUEMA)
        vetorizador = EmbeddingsOllama(args.modelo_embeddings, args.porta_ollama) if args.modelo_embeddings else None
        if args.base_legal_json:
            base_legal.importar(args.base_legal_json)
        if (RAIZ / "base-legal-cbenef-sp.json").exists():  # cBenef → artigo dos Anexos I/II (rag/vincular_cbenef.py)
            base_legal.importar(RAIZ / "base-legal-cbenef-sp.json")
    except (OSError, ValueError, sqlite3.Error) as exc:
        cli.error(str(exc))
    configuracao = ConfiguracaoIA(analisador)
    _sincronizar_rag_em_segundo_plano()  # cópia local de reserva da base de legislação, se o Qdrant estiver configurado
    handler = partial(
        PainelHTTP, edicoes_cbenef=edicoes, historico=historico,
        base_legal=base_legal, configuracao=configuracao, vetorizador=vetorizador,
        catalogo_cest=catalogo_cest, tolerancias=tolerancias,
    )
    if args.rede:
        try:
            endereco, host_rede = configurar_rede(args.rede, args.porta, os.environ.get("REVISOR_SENHA_REDE", ""))
        except ValueError as erro:
            raise SystemExit(str(erro)) from None
        handler = partial(handler, host_render=host_rede, senha_render=os.environ["REVISOR_SENHA_REDE"],
                          esquema_render="http")
    elif host_render:
        handler = partial(handler, host_render=host_render, senha_render=os.environ.get("REVISOR_RENDER_PASSWORD", ""))
    if not args.rede:
        endereco = "0.0.0.0" if host_render else "127.0.0.1"
    with ThreadingHTTPServer((endereco, args.porta), handler) as servidor:
        url = (f"http://{host_rede}" if args.rede else f"https://{host_render}" if host_render
               else f"http://127.0.0.1:{servidor.server_port}")
        print(f"Painel disponível em {url}", flush=True)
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
