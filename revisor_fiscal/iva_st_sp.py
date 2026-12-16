"""IVA-ST oficial de SP por CEST, conforme a portaria do segmento vigente na data de emissão.

Fonte: iva-st-sp.json, com o Anexo Único das Portarias SRE 12/2026 (indústria alimentícia, Anexo XVI da CAT 68/19,
RICMS/SP art. 313-X, de 01/05/2026) e SRE 32/2026 (eletrônicos, Anexo XXII, art. 313-Z20, de 01/08/2026), com as
alterações das SRE-34/26 e 52/26. As duas são revogadas a partir de 01/04/2027 pela SRE-54/26, que também tira esses
anexos da ST. Pendente: as portarias dos demais segmentos. A descrição do CEST (limites de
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
    """(IVA-ST original em %, referência) do CEST na data de emissão; None fora da vigência ou das tabelas."""
    if not cest or emissao is None:
        return None
    codigo = "".join(c for c in str(cest) if c.isdigit())
    for portaria in carregar()["portarias"]:
        if not date.fromisoformat(portaria["inicio"]) <= emissao <= date.fromisoformat(portaria["fim"]):
            continue
        for item in portaria["itens"]:
            if item["cest"] == codigo and (item["fim"] is None or emissao <= date.fromisoformat(item["fim"])):
                return (Decimal(item["iva_st"]),
                        f"{portaria['ato']}, Anexo Único, item {item['item']} (CEST {codigo}); confira a descrição do item")
    return None
