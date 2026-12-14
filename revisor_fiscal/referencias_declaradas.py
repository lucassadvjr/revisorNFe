"""Triagem temporal de referências legais citadas no XML, independente do mérito fiscal."""

from __future__ import annotations

from datetime import date
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .models import Item, Nota


_ATO = re.compile(
    r"\b(decreto|lei(?:\s+complementar)?|conv[êe]nio\s+icms|rc)\s*"
    r"(?:n[.º°o]*\s*)?(\d{1,3}(?:\.\d{3})+|\d{1,6})\s*(?:/|,?\s+de\s+)(\d{2}|\d{4})(?!\d)",
    re.IGNORECASE,
)
_RICMS = re.compile(r"\bart(?:igo)?\.?\s*(\d{1,3})(?:[ºo°])?\b[^.;]{0,75}\bRICMS\b", re.IGNORECASE)
_ANEXO = re.compile(r"\banexo\s+([ivxlcdm]+)\b", re.IGNORECASE)
_TIPI = {
    "Decreto 8950/2016": (date(2022, 5, 1), "Decreto 10.923/2021, art. 5º, I",
                           "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2021/decreto/d10923.htm"),
    "Decreto 10923/2021": (date(2022, 8, 1), "Decreto 11.158/2022, arts. 6º e 7º",
                            "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2022/decreto/d11158.htm"),
}
_FONTES = {
    "RICMS, art. 391": "https://legislacao.fazenda.sp.gov.br/Paginas/art391.aspx",
    "RICMS, art. 3, Anexo II": "https://legislacao.fazenda.sp.gov.br/Paginas/an2art003.aspx",
    "Lei 10925/2004": "https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l10.925.htm",
}
_NOMES_ATOS = {"decreto": "Decreto", "lei": "Lei", "lei complementar": "Lei Complementar",
               "convênio icms": "Convênio ICMS", "convenio icms": "Convênio ICMS", "rc": "RC"}


def extrair_referencias(texto: str | None) -> tuple[str, ...]:
    """Extrai identificadores, sem manter o texto livre de infCpl, infAdFisco ou infAdProd."""
    texto = texto or ""
    referencias = []
    for tipo, numero, ano in _ATO.findall(texto):
        nome = _NOMES_ATOS[" ".join(tipo.lower().split())]
        referencias.append(f"{nome} {numero.replace('.', '')}/{ano}")
    for trecho in _RICMS.finditer(texto):
        anexo = _ANEXO.search(trecho[0])
        complemento = f", Anexo {anexo[1].upper()}" if anexo else ""
        referencias.append(f"RICMS, art. {trecho[1]}{complemento}")
    return tuple(dict.fromkeys(referencias))


def referencias_declaradas(nota: Nota, item: Item) -> list[dict[str, str]]:
    """Classifica a edição citada na data da emissão, sem endossar seu enquadramento."""
    registros = []
    for origem, referencias in (("infCpl", nota.referencias_informacoes), ("infAdFisco", nota.referencias_fisco),
                                ("infAdProd", item.referencias_informacoes)):
        for referencia in referencias:
            entrada = {"origem": origem, "referencia": referencia, "estado": "a_verificar",
                       "motivo": "Confirme o dispositivo aplicável e sua redação na data da emissão."}
            if referencia in _TIPI:
                corte, substituto, fonte = _TIPI[referencia]
                entrada["fonte"] = fonte
                if nota.emissao and nota.emissao >= corte:
                    entrada.update(estado="revogada", motivo=f"Revogada em {corte:%d/%m/%Y} por {substituto}.")
            elif referencia in _FONTES:
                entrada["fonte"] = _FONTES[referencia]
            registros.append(entrada)
    return registros
