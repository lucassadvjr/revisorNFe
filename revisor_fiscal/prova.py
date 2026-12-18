"""Grau de prova de cada enquadramento do item e as duas taxas da revisão (comprovado × presumido).

Ausência de alerta não é prova: o item só conta como comprovado quando nenhum enquadramento dele depende de
presunção (palavra-chave da descrição, condição presumida, inciso pelo capítulo do NCM) ou de hipótese.

Graus, do mais forte ao mais fraco:
- comprovado_nota: só campos do XML (aritmética, CFOP de transferência, CST × cClassTrib);
- comprovado_norma: o NCM consta literalmente do texto legal, sem condição pendente;
- presumido: depende de heurística ou presunção declarada em ``base``;
- hipotese: há enquadramento possível sem elemento que o sustente;
- refutado: a norma afasta o enquadramento declarado (NCM fora do anexo, código excluído).
Fonte: critério interno de revisão (17/12/2026). Pendente: graus dos demais diagnósticos (ST, PMPF, pescado).
"""
from __future__ import annotations

from collections.abc import Iterable

GRAUS = ("comprovado_nota", "comprovado_norma", "presumido", "hipotese", "refutado")
_FRACOS = frozenset({"presumido", "hipotese"})


def prova(grau: str, base: str) -> dict[str, str]:
    """Registro de prova validado."""
    if grau not in GRAUS:
        raise ValueError(f"Grau de prova inválido: {grau}")
    return {"grau": grau, "base": base}


def coletar(dados: dict) -> list[dict[str, str]]:
    """Provas declaradas pelos diagnósticos do item, com o tema de origem."""
    fontes = {
        "cest": dados.get("diagnostico_cest"),
        "ibscbs_anexo": dados.get("enquadramento_ibscbs"),
        "pis_cofins_ncm": (dados.get("conferencia_pis_cofins") or {}).get("cst_ncm"),
        "aliquota_interna_go": dados.get("conferencia_aliquota_interna_go"),
        "st_mva_go": dados.get("conferencia_st_mva_go"),
        "pmpf_go": dados.get("conferencia_pmpf_go"),
        "art3": {"prova": dados.get("prova_art3")} if dados.get("prova_art3") else None,
        "art39": {"prova": dados.get("prova_art39")} if dados.get("prova_art39") else None,
    }
    return [{"tema": tema, **fonte["prova"]} for tema, fonte in fontes.items()
            if isinstance(fonte, dict) and isinstance(fonte.get("prova"), dict)]


def resumo_provas(itens: Iterable[dict], itens_com_alerta: set) -> dict[str, int]:
    """Comprovados (sem alerta, com provas, nenhuma fraca), presumidos, não avaliados (sem prova) e sem conclusão."""
    total = comprovados = presumidos = nao_avaliados = 0
    for item in itens:
        total += 1
        if item.get("numero") in itens_com_alerta:
            continue
        if not item.get("provas"):
            nao_avaliados += 1  # sem nenhuma prova: ausência de alerta não é comprovação
        elif any(p.get("grau") in _FRACOS for p in item.get("provas") or []):
            presumidos += 1
        else:
            comprovados += 1
    return {"total": total, "comprovados": comprovados, "presumidos": presumidos, "nao_avaliados": nao_avaliados,
            "sem_conclusao": total - comprovados - presumidos - nao_avaliados}
