"""Item declarado com ST depois que o CEST saiu do regime em SP (Portarias SRE 64/2025, 94/2025, 9, 19, 20, 34, 52 e
54/2026).

Fonte: st-exclusoes-sp.json, CAT 68/2019 e atos alteradores (https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-CAT-68-de-2019.aspx). Vigência: a partir da
data de cada ato. Limites: operação interna SP→SP e entrada interestadual com retenção para SP (CST 10/30/70, CSOSN 201-203 ou CFOP 6401/6403); só itens com CEST; exclusões de 2026 extraídas das anotações do texto
consolidado da Portaria CAT 68/2019. Em 18/12/2026 foram conferidos no portal oficial 55 CEST com lacunas
de inclusão ou datas (CAT 68/2019, CAT 91/2021, SRE 18/2022, 69/2022, 64/2025, 94/2025, 9/2026).
A CAT 57/2021 revogou códigos de bebidas com reenquadramento: não tratá-los como dispensa da ST.
Pendente: conferir os demais atos e validar NCM, descrição e outras hipóteses aplicáveis à operação. Itens 13, 13.1, 13.2 e 15 do Anexo III
(energéticos e isotônicos; SRE 54/2026, desde 01/04/2027): CEST 03.013.00, 03.013.01, 03.013.02 e 03.015.00. Itens 1, 23, 44, 88, 98, 103 e 104 do Anexo XXII (SRE 52/2026, desde 01/02/2027): CEST
conferido no texto consolidado da Portaria CAT 68/2019 (21.001.00, 21.023.00, 21.045.00, 21.087.00, 21.098.00,
21.102.00 e 21.103.00); o restante do Anexo XXII sai em 01/04/2027 (SRE 54/2026). A regra aponta a incoerência; a tributação correta e o estoque (Portaria CAT 28/2020) ficam
para conferência.
"""
from __future__ import annotations

import json
from datetime import date
from functools import lru_cache
from pathlib import Path

from .models import Item, Nota

ARQUIVO = Path(__file__).resolve().parents[1] / "st-exclusoes-sp.json"
CST_COM_ST = frozenset({"10", "30", "60", "70"})
CSOSN_COM_ST = frozenset({"201", "202", "203", "500"})
CFOP_ST = frozenset({"5401", "5402", "5403", "5405"})
# Entrada interestadual em SP: só a retenção feita pelo remetente para SP (CST 60/CSOSN 500 é ST da origem).
CST_RETENCAO = frozenset({"10", "30", "70"})
CSOSN_RETENCAO = frozenset({"201", "202", "203"})
CFOP_RETENCAO = frozenset({"6401", "6403"})


@lru_cache(maxsize=1)
def carregar() -> tuple[dict, ...]:
    """Lê e valida o catálogo: datas ISO e alvo (lista de CEST ou segmento de dois dígitos)."""
    exclusoes = json.loads(ARQUIVO.read_text(encoding="utf-8"))["exclusoes"]
    for e in exclusoes:
        date.fromisoformat(e["inicio"])
        if not (e.get("cest") or len(e.get("segmento", "")) == 2) or not e["fonte"].startswith("https://"):
            raise ValueError(f"Exclusão de ST malformada: {e}")
    return tuple(exclusoes)


def _formatar(cest: str) -> str:
    return f"{cest[:2]}.{cest[2:5]}.{cest[5:]}"


def exclusao_vigente(cest: str | None, emissao: date | None) -> dict | None:
    """Exclusão da ST paulista em vigor na emissão para o CEST (individual tem prioridade); None se não houver."""
    digitos = "".join(c for c in (cest or "") if c.isdigit())
    if len(digitos) != 7 or not emissao:
        return None
    for e in sorted(carregar(), key=lambda e: (not e.get("cest"), e["inicio"])):
        if (digitos in e.get("cest", ()) or digitos[:2] == e.get("segmento")) and emissao >= date.fromisoformat(e["inicio"]):
            return e
    return None


def conferir_exclusao_st(nota: Nota, item: Item) -> list[str]:
    """Aponta CEST excluído da ST em SP que ainda veio com ST: interna SP→SP ou retida na entrada interestadual."""
    cest = "".join(c for c in (item.cest or "") if c.isdigit())
    if len(cest) != 7 or not nota.emissao or nota.uf_destinatario != "SP":
        return []
    interna = nota.uf_emitente == "SP"
    if interna and not (item.cst in CST_COM_ST or item.csosn in CSOSN_COM_ST or item.cfop in CFOP_ST):
        return []
    if not interna and not (item.cfop.startswith("6") and (
            item.cst in CST_RETENCAO or item.csosn in CSOSN_RETENCAO or item.cfop in CFOP_RETENCAO)):
        return []
    contexto = "" if interna else f" (entrada interestadual de {nota.uf_emitente}, ST retida para SP)"
    # Exclusão individual tem prioridade: é a mais antiga e a mais específica.
    candidatas = sorted(carregar(), key=lambda e: (not e.get("cest"), e["inicio"]))
    for e in candidatas:
        if (cest in e.get("cest", ()) or cest[:2] == e.get("segmento")) and nota.emissao >= date.fromisoformat(e["inicio"]):
            inicio = date.fromisoformat(e["inicio"]).strftime("%d/%m/%Y")
            return [f"CEST {_formatar(cest)} excluído da substituição tributária em SP desde {inicio} ({e['ato']}, "
                    f"{e['trecho']}), mas o item veio com ST{contexto} (CST/CSOSN {item.cst or item.csosn}, CFOP {item.cfop}). "
                    f"Confirme NCM, descrição, eventual outro enquadramento de ST e, se aplicável, a tributação normal e o estoque (Portaria CAT 28/2020). {e['fonte']}"]
    return []
