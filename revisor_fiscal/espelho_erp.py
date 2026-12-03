"""Monta, por item da revisão, o bloco "No Bluesoft": produto, figura e regra esperadas.

Junta as peças do espelho (catálogo de produtos, nomes de figuras e regras importadas) com a orientação de
entrada já calculada. Só lê: não escreve no ERP nem altera a revisão gravada. O bloco é recalculado a cada
consulta com as referências importadas no momento, e cada parte aparece só se a referência correspondente existe.
"""
from datetime import date

from .catalogo_erp import CatalogoERP
from .espelho_bluesoft import RegraFigura, conferir_com_xml, regras_aplicaveis
from .figuras_bluesoft import Figura, figuras_compativeis

_RAMOS = {"atacadista": "atacado", "fabricante": "indústria", "varejista": "varejo"}


def _regime_fornecedor(resultado: dict) -> str:
    return "simples" if resultado.get("regime_emitente") in ("simples_nacional", "mei") else "normal"


def montar_bloco(resultado: dict, *, catalogo: CatalogoERP | None, figuras: list[Figura],
                 regras_por_figura: dict[str, list[RegraFigura]], hoje: date, ramo_loja: str | None = None) -> dict | None:
    """Bloco por item, ou None quando não há orientação de entrada ou nenhuma referência importada."""
    orientacao = resultado.get("orientacao_entrada")
    if not orientacao or not (catalogo or figuras or regras_por_figura):
        return None
    cfops = {o.get("numero"): o.get("cfop_entrada") for o in orientacao.get("itens", [])}
    ramo = _RAMOS.get(str((resultado.get("contexto_declarado") or {}).get("atividade") or ""))
    itens = []
    for item in resultado.get("itens", []):
        bloco: dict = {"numero": item.get("numero")}
        if catalogo:
            bloco["produto"] = catalogo.conferir_item(item)
        if figuras:
            bloco["figura"] = figuras_compativeis(figuras, item)
        # Regras só das figuras sugeridas para o item e com regras importadas.
        nomes = [f["nome"] for f in (bloco.get("figura") or {}).get("figuras", []) if f["nome"] in regras_por_figura]
        if nomes and cfops.get(item.get("numero")):
            bloco["regras"] = []
            for nome in nomes:
                aplicaveis = regras_aplicaveis(
                    regras_por_figura[nome], cfop=cfops[item["numero"]], uf_origem=str(resultado.get("uf_emitente") or ""),
                    uf_destino=str(resultado.get("uf_destinatario") or ""), data=hoje,
                    regime_fornecedor=_regime_fornecedor(resultado), ramo_fornecedor=ramo, ramo_loja=ramo_loja)
                bloco["regras"].append({"figura": nome, **conferir_com_xml(aplicaveis, item)})
        itens.append(bloco)
    return {"itens": itens, "referencias": {
        "produtos": catalogo.total if catalogo else 0, "figuras": len(figuras), "figuras_com_regras": sorted(regras_por_figura)}}
