"""IVA-ST oficial de SP por CEST, conforme a portaria do segmento vigente na data de emissão.

Fonte: iva-st-sp.json, extraído da Portaria SRE 12/2026 (DOE 25/03/2026), Anexo Único, com a alteração da Portaria
SRE-52/26. Ela cobre a indústria alimentícia (Anexo XVI da Portaria CAT 68/19; RICMS/SP, art. 313-X) de 01/05/2026
a 31/03/2027 (revogada pela Portaria SRE-54/26).
Pendente: a SRE-54/26 (a partir de 01/04/2027) e as portarias dos demais segmentos. A descrição do CEST (limites de
embalagem, exceções) não é conferida aqui.
"""
from datetime import date
from decimal import Decimal
from functools import lru_cache
import json
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parents[1] / "iva-st-sp.json"


@lru_cache(maxsize=1)
def carregar() -> dict:
    """Lê a tabela oficial de IVA-ST (uma vez por processo)."""
    return json.loads(ARQUIVO.read_text(encoding="utf-8"))


def iva_st_oficial(cest: str | None, emissao: date | None) -> tuple[Decimal, str] | None:
    """(IVA-ST original em %, referência) do CEST na data de emissão; None fora da vigência ou da tabela."""
    if not cest or emissao is None:
        return None
    tabela = carregar()
    if not date.fromisoformat(tabela["inicio"]) <= emissao <= date.fromisoformat(tabela["fim"]):
        return None
    codigo = "".join(c for c in str(cest) if c.isdigit())
    for item in tabela["itens"]:
        if item["cest"] == codigo and (item["fim"] is None or emissao <= date.fromisoformat(item["fim"])):
            return (Decimal(item["iva_st"]),
                    f"{tabela['ato']}, Anexo Único, item {item['item']} (CEST {codigo}); confira a descrição do item")
    return None
