"""Conclusão estruturada da revisão: fonte única para painel, histórico e exportação.

Ordem de decisão: fora de escopo → divergente (erro do motor ou divergência confirmada) → pendente
(alerta sem decisão, conferência antiga sem decisão, conferência documental ou lacuna relevante) → sem divergências.

Lacuna relevante: diagnóstico de item (`diagnostico_*`, `conferencia_*`, `enquadramento_*`) cujo estado impede
concluir o enquadramento, ou referência declarada revogada. Limite informativo: estado que só delimita o recorte
(fora do recorte, não aplicável) e não muda a conclusão. A lista de estados é simplificação local, revisada em 12/12/2026.
"""
from __future__ import annotations

from .regras import bloqueante

PREFIXOS = ("diagnostico_", "conferencia_", "enquadramento_")
ESTADOS_RELEVANTES = frozenset({"inconclusivo", "cobertura_insuficiente", "divergente", "condicional",
                                "depende_da_regra", "ambiguo", "a_verificar"})
ESTADOS_INFORMATIVOS = frozenset({"fora do recorte", "não aplicável", "nao_se_aplica", "fora de cobertura", "sem dados"})


def _plural(n: int, um: str, varios: str) -> str:
    return f"{n} {um if n == 1 else varios}"


def lacunas(resultado: dict) -> tuple[list[dict], list[dict]]:
    """Separa lacunas relevantes de limites informativos, item a item."""
    relevantes, informativos = [], []
    for item in resultado.get("itens") or []:
        if not isinstance(item, dict):
            continue
        for campo, valor in item.items():
            if campo.startswith(PREFIXOS) and isinstance(valor, dict) and isinstance(valor.get("estado"), str):
                registro = {"item": item.get("numero"), "campo": campo, "estado": valor["estado"]}
                if valor["estado"] in ESTADOS_RELEVANTES:
                    relevantes.append(registro)
                elif valor["estado"] in ESTADOS_INFORMATIVOS:
                    informativos.append(registro)
        if any(isinstance(r, dict) and r.get("estado") == "revogada" for r in item.get("referencias_declaradas") or []):
            relevantes.append({"item": item.get("numero"), "campo": "referencias_declaradas", "estado": "revogada"})
    return relevantes, informativos


def concluir(resultado: dict) -> dict:
    """Devolve {tipo, mensagem, motivos, lacunas, informativos}; tipo ∈ fora-escopo, divergente, pendente, sem-divergencias."""
    if resultado.get("status") and resultado["status"] != "revisada":
        return {"tipo": "fora-escopo", "mensagem": resultado.get("mensagem") or "Nota fora do escopo da revisão.",
                "motivos": [], "lacunas": [], "informativos": [], "indicios": []}
    erros = resultado.get("erros") or []
    todos = list(dict.fromkeys(resultado.get("alertas") or []))
    alertas = [a for a in todos if bloqueante(a)]
    indicios = [a for a in todos if not bloqueante(a)]
    feitos = set(resultado.get("alertas_confirmados") or [])
    decisoes = resultado.get("decisoes_alertas") or {}
    divergentes = [a for a in alertas if a in feitos and decisoes.get(a) == "divergente"]
    pendentes = [a for a in alertas if a not in feitos]
    antigas = [a for a in alertas if a in feitos and decisoes.get(a, "anterior") == "anterior"]
    relevantes, informativos = lacunas(resultado)
    base = {"lacunas": relevantes, "informativos": informativos, "indicios": indicios}
    if erros or divergentes:
        motivos = [m for m in (erros and _plural(len(erros), "divergência do motor", "divergências do motor"),
                               divergentes and _plural(len(divergentes), "divergência confirmada na conferência",
                                                       "divergências confirmadas na conferência")) if m]
        return {"tipo": "divergente", "mensagem": "Revisar antes da entrada: " + " e ".join(motivos) + ".",
                "motivos": motivos, **base}
    motivos = [m for m in (pendentes and _plural(len(pendentes), "alerta aguarda decisão", "alertas aguardam decisão"),
                           antigas and _plural(len(antigas), "conferência antiga sem decisão explícita",
                                               "conferências antigas sem decisão explícita")) if m]
    if motivos:
        return {"tipo": "pendente", "mensagem": "Conclusão pendente de comprovação: " + " e ".join(motivos) + ".",
                "motivos": motivos, **base}
    if resultado.get("modo_analise") == "conferencia_documental" or relevantes:
        motivo = ("conferência documental" if resultado.get("modo_analise") == "conferencia_documental"
                  else _plural(len(relevantes), "lacuna de enquadramento", "lacunas de enquadramento"))
        return {"tipo": "pendente", "motivos": [motivo], **base,
                "mensagem": "Verificações executadas sem divergências abertas. Enquadramento fiscal ainda sujeito "
                            "à conferência indicada no diagnóstico."}
    return {"tipo": "sem-divergencias", "mensagem": "Sem divergências nas verificações executadas.",
            "motivos": [], **base}
