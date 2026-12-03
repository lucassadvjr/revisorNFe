"""Monta, por item da revisão, o bloco "No Bluesoft": produto, figura e regra esperadas.

Junta as peças do espelho (catálogo de produtos, nomes de figuras e regras importadas) com a orientação de
entrada já calculada. Só lê: não escreve no ERP nem altera a revisão gravada. O bloco é recalculado a cada
consulta com as referências importadas no momento, e cada parte aparece só se a referência correspondente existe.
"""
from datetime import date

from .catalogo_erp import CatalogoERP
from .cest import CatalogoCEST
from .gtin import gtin_valido
from .espelho_bluesoft import RegraFigura, conferir_com_xml, regras_aplicaveis
from .figuras_bluesoft import Figura, figuras_compativeis

_RAMOS = {"atacadista": "atacado", "fabricante": "indústria", "varejista": "varejo"}


def _regime_fornecedor(resultado: dict) -> str:
    return "simples" if resultado.get("regime_emitente") in ("simples_nacional", "mei") else "normal"


def _par_ncm_cest(ncm: str, cest: str, catalogo_cest: CatalogoCEST) -> dict | None:
    """O CEST combina com o NCM no Convênio ICMS 142/18? Devolve também a descrição do item no anexo."""
    if not cest:
        return None
    registros = catalogo_cest.por_cest.get(cest)
    if registros is None:
        return {"cest": cest, "combina": None, "descricao": "CEST ausente do recorte do Convênio ICMS 142/18."}
    return {"cest": cest, "combina": any(ncm.startswith(r.prefixos) for r in registros),
            "descricao": next((r.descricao for r in registros if r.descricao), "")}


def evidencia_divergencia(produto: dict, catalogo_cest: CatalogoCEST) -> dict:
    """Quando XML e cadastro divergem em NCM/CEST, mostra qual par (NCM, CEST) é coerente com o Convênio 142/18.

    É pista, não veredito: o par coerente com a tabela tende a ser o certo, mas só a classificação do produto decide.
    """
    ncm, cest = produto.get("ncm") or {}, produto.get("cest") or {}
    return {"xml": {"ncm": ncm.get("xml"), **(_par_ncm_cest(ncm.get("xml") or "", cest.get("xml") or "", catalogo_cest) or {})},
            "erp": {"ncm": ncm.get("erp"), **(_par_ncm_cest(ncm.get("erp") or "", cest.get("erp") or "", catalogo_cest) or {})}}


def ficha_cadastro(item: dict, catalogo: CatalogoERP, figura: dict | None, catalogo_cest: CatalogoCEST | None) -> dict:
    """Dados do XML para cadastrar um produto que não foi localizado, com as ressalvas que o fiscal precisa ver.

    É rascunho de conferência: nome, NCM e CEST são os do fornecedor, que podem estar errados, e a figura é só
    sugerida. O Revisor não cadastra nada no ERP.
    """
    gtin = str(item.get("gtin") or "")
    ncm, cest = str(item.get("ncm") or ""), str(item.get("cest") or "")
    avisos = []
    if ncm in catalogo.ncm_concentrados:
        avisos.append(f"O NCM {ncm} concentra {catalogo.ncm_concentrados[ncm]:.0%} do cadastro da loja: confirme se é o NCM do produto.")
    candidatos = []
    if catalogo_cest and len(ncm) == 8:
        registros = [r for r in catalogo_cest.buscar(ncm, cest or None) if ncm.startswith(r.prefixos)]
        if cest and not registros:
            avisos.append(f"O CEST {cest} do XML não combina com o NCM {ncm} no Convênio ICMS 142/18: confirme com o fornecedor.")
        if not cest and registros:
            candidatos = [{"cest": r.rotulo, "descricao": r.descricao} for r in {r.rotulo: r for r in registros}.values()][:5]
            avisos.append("O XML não traz CEST, mas o NCM consta no Convênio ICMS 142/18: confira se o item exige CEST.")
    if not gtin_valido(gtin):
        avisos.append("O GTIN do XML é inválido ou ausente: cadastre sem GTIN ou peça o código de barras ao fornecedor.")
    return {"nome": item.get("descricao"), "gtin": gtin if gtin_valido(gtin) else None, "ncm": ncm, "cest": cest or None,
            "cest_candidatos": candidatos, "unidade": item.get("u_com"), "origem": item.get("origem"),
            "codigo_no_fornecedor": item.get("codigo_produto"),
            "figuras_sugeridas": [f["nome"] for f in (figura or {}).get("figuras", [])],
            "parecidos": catalogo.parecidos(str(item.get("descricao") or "")), "avisos": avisos}


def montar_bloco(resultado: dict, *, catalogo: CatalogoERP | None, figuras: list[Figura],
                 regras_por_figura: dict[str, list[RegraFigura]], hoje: date, ramo_loja: str | None = None,
                 catalogo_cest: CatalogoCEST | None = None) -> dict | None:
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
        if catalogo_cest and bloco.get("produto", {}).get("estado") == "divergente":
            bloco["produto"]["evidencia_cest"] = evidencia_divergencia(bloco["produto"], catalogo_cest)
        if catalogo and bloco["produto"]["estado"] in ("nao_encontrado", "sem_gtin_valido"):
            bloco["cadastro_sugerido"] = ficha_cadastro(item, catalogo, bloco.get("figura"), catalogo_cest)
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
