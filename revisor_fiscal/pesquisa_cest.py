"""Pesquisa linhas candidatas na publicação consolidada do CONFAZ."""
from datetime import UTC, datetime
from hashlib import sha256
from threading import Lock
from time import monotonic
import re
from html.parser import HTMLParser
from urllib.request import urlopen

FONTE = "https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18"


class TabelaConfaz(HTMLParser):
    """Extrai linhas com colunas item, CEST, NCM e descrição."""

    def __init__(self) -> None:
        super().__init__()
        self.linhas: list[tuple[str, tuple[str, ...], str]] = []
        self.colunas: list[str] = []
        self.texto: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag == "tr":
            self.colunas = []
        elif tag in ("td", "th"):
            self.texto = []
        elif self.texto is not None and tag in ("br", "p"):
            self.texto.append(" ")

    def handle_data(self, data: str) -> None:
        if self.texto is not None:
            self.texto.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self.texto is not None:
            self.colunas.append(" ".join("".join(self.texto).split()))
            self.texto = None
        elif tag == "tr" and len(self.colunas) >= 4:
            _, cest, ncm, descricao = self.colunas[:4]
            if re.fullmatch(r"\d{2}\.\d{3}\.\d{2}", cest):
                prefixos = re.findall(r"(?<![\d.])\d{4}(?:\.\d{2}(?:\.\d{2})?)?(?![\d.])", ncm)
                self.linhas.append((cest.replace(".", ""), tuple(p.replace(".", "") for p in prefixos), descricao))


_lock = Lock()
_cache: TabelaConfaz | None = None
_expira = 0.0


def consultar_publicacao() -> TabelaConfaz:
    """Compartilha uma publicação válida por uma hora entre revisões locais."""
    global _cache, _expira
    with _lock:
        if _cache is None or monotonic() >= _expira:
            _cache = _baixar_publicacao()
            _expira = monotonic() + 3600
        return _cache


def _baixar_publicacao() -> TabelaConfaz:
    """Baixa a publicação uma vez para pesquisar os itens da nota em memória."""
    tabela = TabelaConfaz()
    with urlopen(FONTE, timeout=5) as resposta:
        corpo = resposta.read()
        tabela.consultada_em = datetime.now(UTC).isoformat()
        tabela.versao = sha256(corpo).hexdigest()
        tabela.feed(corpo.decode(resposta.headers.get_content_charset() or "utf-8", errors="replace"))
    tabela.close()
    if not tabela.linhas:
        raise ValueError("Formato da publicação não reconhecido")
    return tabela
