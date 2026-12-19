"""Referências de MVA de Goiás por CEST, NCM e janela documentada.

Fonte: mva-st-go.json, Decreto 10.799/2025 (Apêndice II do Anexo VIII).
O catálogo não determina incidência, responsabilidade ou modalidade aplicável.
Registros com condições específicas continuam disponíveis para pesquisa,
não para aplicação automática. Ausência, erro ou ambiguidade falham fechado.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ARQUIVO = Path(__file__).resolve().parents[1] / "mva-st-go.json"
_CONDICOES = frozenset({"art39_sem_preco", "art40_par12_preco_sugerido"})


@dataclass(frozen=True)
class ReferenciaMvaGO:
    """Linha legal imutável; margens em percentuais, sem inferir alíquota."""

    cest: str
    ncm: tuple[str, ...]
    descricao: str
    ato: str
    dispositivo: str
    fonte: str
    inicio: date
    fim: date | None
    consultado_em: date
    mva_interna: Decimal
    mva_4: Decimal
    mva_7: Decimal
    mva_12: Decimal
    condicao: str


def _data(valor: object) -> date:
    if not isinstance(valor, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", valor):
        raise ValueError("Data ISO inválida")
    return date.fromisoformat(valor)


def _margem(valor: object) -> Decimal:
    if not isinstance(valor, str) or not re.fullmatch(r"[0-9]{1,4}(?:\.[0-9]{1,4})?", valor):
        raise ValueError("Margem inválida")
    return Decimal(valor)


def _linha(dados: dict) -> ReferenciaMvaGO:
    cest, ncms = dados["cest"], dados["ncm"]
    if not isinstance(cest, str) or not re.fullmatch(r"[0-9]{7}", cest):
        raise ValueError("CEST inválido")
    if (not isinstance(ncms, list) or not ncms
            or any(not isinstance(n, str) or not re.fullmatch(r"[0-9]{4}(?:[0-9]{2}(?:[0-9]{1,2})?)?", n)
                   for n in ncms) or len(set(ncms)) != len(ncms)):
        raise ValueError("NCM inválido")
    campos = ("descricao", "ato", "dispositivo", "fonte", "condicao")
    if any(not isinstance(dados[c], str) or not dados[c].strip() for c in campos):
        raise ValueError("Metadados ausentes")
    if dados["condicao"] not in _CONDICOES:
        raise ValueError("Condição não reconhecida")
    url = urlsplit(dados["fonte"])
    if url.scheme != "https" or url.netloc != "appasp.economia.go.gov.br":
        raise ValueError("Fonte GO oficial não reconhecida")
    inicio, consulta = _data(dados["inicio"]), _data(dados["consultado_em"])
    fim = None if dados["fim"] is None else _data(dados["fim"])
    if inicio > consulta or (fim is not None and fim < inicio):
        raise ValueError("Janela inválida")
    return ReferenciaMvaGO(cest, tuple(ncms), dados["descricao"], dados["ato"],
                           dados["dispositivo"], dados["fonte"], inicio, fim, consulta,
                           *(_margem(dados[c]) for c in ("mva_interna", "mva_4", "mva_7", "mva_12")),
                           dados["condicao"])


def _sobreposicao(a: ReferenciaMvaGO, b: ReferenciaMvaGO) -> bool:
    return (a.cest == b.cest
            and max(a.inicio, b.inicio) <= min(a.fim or date.max, b.fim or date.max)
            and any(x.startswith(y) or y.startswith(x) for x in a.ncm for y in b.ncm))


@lru_cache(maxsize=8)
def _carregar(caminho: Path) -> tuple[ReferenciaMvaGO, ...]:
    try:
        dados = json.loads(caminho.read_text(encoding="utf-8"))
        itens = dados["itens"]
        if not isinstance(itens, list) or not itens or any(not isinstance(i, dict) for i in itens):
            return ()
        linhas = tuple(_linha(i) for i in itens)
        if any(_sobreposicao(a, b) for i, a in enumerate(linhas) for b in linhas[i + 1:]):
            return ()
        return linhas
    except (OSError, UnicodeError, ValueError, KeyError, TypeError):
        return ()


def carregar_catalogo_mva_go(caminho: Path | None = None) -> tuple[ReferenciaMvaGO, ...]:
    """Lê o catálogo uma vez por caminho; arquivo inválido ou ambíguo não é usado."""
    return _carregar(ARQUIVO if caminho is None else caminho)


def referencia_mva_go(cest: str | None, ncm: str, emissao: date | None, *,
                      catalogo: tuple[ReferenciaMvaGO, ...] | None = None) -> ReferenciaMvaGO | None:
    """Localiza uma única linha na data da nota; não confirma suas condições."""
    if not cest or not re.fullmatch(r"[0-9]{7}", cest) or not re.fullmatch(r"[0-9]{8}", ncm) or emissao is None:
        return None
    linhas = carregar_catalogo_mva_go() if catalogo is None else catalogo
    candidatas = [linha for linha in linhas
                  if linha.cest == cest and any(ncm.startswith(n) for n in linha.ncm)
                  and linha.inicio <= emissao <= linha.consultado_em
                  and (linha.fim is None or emissao <= linha.fim)]
    return candidatas[0] if len(candidatas) == 1 else None
