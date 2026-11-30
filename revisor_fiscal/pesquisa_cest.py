"""Extrai, sob comando explícito, linhas do portal oficial do CONFAZ."""
import re
from html.parser import HTMLParser

FONTE = "https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18"


class TabelaConfaz(HTMLParser):
    """Extrai linhas com colunas item, CEST, NCM e descrição."""

    def __init__(self) -> None:
        super().__init__()
        self.linhas: list[tuple[str, str, tuple[str, ...], str]] = []
        self.registros_fora_extracao = 0
        self.registros_lidos = 0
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
            item, cest, ncm, descricao = self.colunas[:4]
            if re.search(r"\d", cest):
                self.registros_lidos += 1
                prefixos = re.findall(r"(?<![\d.])\d{4}(?:\.\d{2}(?:\.\d{2})?)?(?![\d.])", ncm)
                if re.fullmatch(r"\d{2}\.\d{3}\.\d{2}", cest) and prefixos:
                    self.linhas.append((item, cest.replace(".", ""),
                                        tuple(p.replace(".", "") for p in prefixos), descricao))
                else:
                    self.registros_fora_extracao += 1
