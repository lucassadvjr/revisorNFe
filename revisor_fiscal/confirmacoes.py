"""Fila de confirmação por produto: uma decisão do contador vale para todas as ocorrências do mesmo produto.

O motor presume enquadramentos (palavras da descrição, condição presumida). A decisão humana sobre o produto
transforma a presunção em prova: ``confirmado`` vira comprovado_norma e ``rejeitado`` vira refutado, sempre com
quem decidiu e quando na base. O produto é identificado pelo GTIN válido ou, sem ele, pelo código do fornecedor.
Fonte: critério interno de revisão (17/12/2026). Pendente: persistir as decisões no banco do painel e expirar
a decisão quando a legislação do tema mudar.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping

from .gtin import gtin_valido
from .prova import prova

_FRACOS = frozenset({"presumido", "hipotese"})
# Temas de prova de revisor_fiscal/prova.coletar que aceitam decisão do contador.
TEMAS = frozenset({"cest", "ibscbs_anexo", "pis_cofins_ncm", "art3", "art39"})


def chave_produto(gtin: str | None, cnpj_emitente: str | None, codigo_produto: str | None) -> str | None:
    """``gtin:<código>`` quando o GTIN é válido; senão ``cprod:<CNPJ>:<código>``; None sem identificação."""
    if gtin and gtin_valido(gtin):
        return f"gtin:{gtin.strip()}"
    if cnpj_emitente and codigo_produto:
        return f"cprod:{cnpj_emitente}:{codigo_produto.strip()}"
    return None


def aplicar(provas: list[dict], decisoes: Mapping[str, Mapping[str, str]]) -> list[dict]:
    """Provas do item com as decisões do contador por tema aplicadas às presunções e hipóteses."""
    saida = []
    for p in provas:
        decisao = decisoes.get(p.get("tema", "")) if p.get("grau") in _FRACOS else None
        if decisao and decisao.get("decisao") in ("confirmado", "rejeitado"):
            grau = "comprovado_norma" if decisao["decisao"] == "confirmado" else "refutado"
            base = f"{decisao['decisao']} pelo {decisao.get('por') or 'contador'} em {decisao.get('em', '')}".strip()
            p = {"tema": p["tema"], **prova(grau, f"{base}; antes: {p.get('base', '')}")}
        saida.append(p)
    return saida


def fila(entradas: Iterable[Mapping]) -> list[dict]:
    """Presunções a confirmar agrupadas por produto e tema, da mais frequente para a menos frequente."""
    grupos: dict[tuple[str, str], dict] = {}
    for e in entradas:
        if not e.get("chave"):
            continue
        for p in e.get("provas") or []:
            if p.get("grau") not in _FRACOS:
                continue
            g = grupos.setdefault((e["chave"], p["tema"]), {
                "chave": e["chave"], "tema": p["tema"], "descricao": e.get("descricao", ""),
                "grau": p["grau"], "base": p.get("base", ""), "ocorrencias": 0})
            g["ocorrencias"] += 1
    return sorted(grupos.values(), key=lambda g: (-g["ocorrencias"], g["chave"], g["tema"]))
