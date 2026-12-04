"""Orientação de conferência da entrada no ERP, por item, a partir do resultado da revisão.

Separa três camadas pedidas pelo fluxo de entrada:
1. o que o fornecedor declarou no XML (CFOP, CST/CSOSN, cBenef, carga);
2. a regra que se aplica à loja destinatária (CFOP de entrada e crédito, pela finalidade e regime);
3. o que confrontar com o pedido de compra (vínculo xPed/nItemPed, unidades, carga efetiva).

Regra simplificada e não exaustiva. Fontes: Tabela de CFOP (Convênio s/nº de 1970 e Ajustes
SINIEF), LC 87/1996 arts. 20 e 33. Pendências: CFOPs de operações especiais (remessas,
devoluções, consignação), crédito de ICMS-ST por ressarcimento e regras próprias da loja no ERP.
O Revisor orienta a conferência; não efetua lançamento.
"""
from decimal import Decimal, InvalidOperation
from typing import Any

FINALIDADES = {
    "revenda": "Revenda",
    "industrializacao": "Industrialização",
    "uso_consumo": "Uso e consumo",
    "ativo": "Ativo imobilizado",
}
# Sufixo do CFOP de entrada (após o dígito 1 interno / 2 interestadual): (sem ST, com ST).
SUFIXOS = {
    "revenda": ("102", "403"),
    "industrializacao": ("101", "401"),
    "uso_consumo": ("556", "407"),
    "ativo": ("551", "406"),
}
CFOP_ST = frozenset({"5401", "5402", "5403", "5405", "6401", "6402", "6403", "6404"})
CST_ST = frozenset({"10", "30", "60", "70"})
CSOSN_ST = frozenset({"201", "202", "203", "500"})
CST_SEM_DESTAQUE = frozenset({"40", "41", "50"})
CSOSN_SEM_CREDITO = frozenset({"102", "103", "300", "400"})


def _moeda(valor: Any) -> str | None:
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, ValueError):
        return None
    if not numero.is_finite():
        return None
    return f"R$ {numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _quantidade(valor: Any) -> str:
    try:
        numero = Decimal(str(valor)).normalize()
    except (InvalidOperation, ValueError):
        return str(valor)
    if not numero.is_finite():
        return str(valor)
    return f"{numero:f}".replace(".", ",")


def _percentual(valor: Any) -> str:
    return str(valor).replace(".", ",") + "%"


def _com_st(item: dict) -> bool:
    return (item.get("cfop") in CFOP_ST or item.get("cst") in CST_ST or item.get("csosn") in CSOSN_ST
            or item.get("icms_st") is not None or item.get("icms_st_retido") is not None)


def _declarado(item: dict) -> str:
    partes = [f"CFOP {item.get('cfop')}"]
    if item.get("cst"):
        partes.append(f"CST {item['cst']}")
    if item.get("csosn"):
        partes.append(f"CSOSN {item['csosn']}")
    if item.get("cbenef"):
        partes.append(f"cBenef {item['cbenef']}")
    carga = item.get("carga_efetiva_xml") or item.get("carga_nominal_xml")
    if carga is not None:
        partes.append(f"carga {_percentual(carga)}")
    if item.get("icms_st"):
        partes.append(f"ICMS-ST {_moeda(item['icms_st'])}")
    return " · ".join(partes)


def _cfop_entrada(item: dict, interna: bool, finalidade: str) -> tuple[str | None, str]:
    cfop = str(item.get("cfop") or "")
    digito = "1" if interna else "2"
    if len(cfop) != 4 or cfop[0] not in "56":
        return None, f"CFOP {cfop or 'ausente'} não é de saída para o destinatário; confira a natureza da operação."
    if cfop[1:3] == "91":  # 591x/691x: bonificação, amostra e afins mantêm o sufixo na entrada.
        return f"{digito}.{cfop[1:]}", "Operação sem venda (bonificação, brinde ou amostra): confira o pedido e o estoque."
    if cfop[1] not in "14":
        return None, f"CFOP {cfop} não é de venda; confira remessa, devolução ou outra natureza antes da entrada."
    st = _com_st(item)
    if not finalidade:
        sufixo = SUFIXOS["revenda"][st]
        return None, (f"Informe a finalidade da compra. Se for revenda: {digito}.{sufixo}"
                      + (" (mercadoria com ST)." if st else "."))
    sufixo = SUFIXOS[finalidade][st]
    motivo = f"{FINALIDADES[finalidade]}{' de mercadoria com ST' if st else ''}, operação {'interna' if interna else 'interestadual'}."
    return f"{digito}.{sufixo}", motivo


def _credito(item: dict, finalidade: str, regime_destinatario: str) -> str:
    if regime_destinatario in ("simples_nacional", "mei"):
        return "Loja no Simples Nacional: o ICMS destacado não é apropriado como crédito."
    if finalidade == "uso_consumo":
        return "Sem crédito de ICMS: material de uso e consumo (LC 87/96, art. 33, I)."
    prefixo = "Confirme o regime da loja. " if regime_destinatario in ("", "a_confirmar", None) else ""
    if _com_st(item) and item.get("cst") not in ("00", "20"):
        return prefixo + "Sem crédito: mercadoria com ICMS-ST; a saída subsequente não tem débito próprio."
    if item.get("cst") in CST_SEM_DESTAQUE:
        return prefixo + "Sem ICMS destacado no item; não há crédito a apropriar."
    if item.get("csosn") in CSOSN_SEM_CREDITO:
        return prefixo + "Fornecedor do Simples sem permissão de crédito no item (CSOSN " + item["csosn"] + ")."
    if item.get("csosn") in ("101", "201", "900") and item.get("credito_simples"):
        return (prefixo + f"Crédito do Simples permitido: {_moeda(item['credito_simples'])}"
                + (f" ({_percentual(item['percentual_credito'])})." if item.get("percentual_credito") else "."))
    if item.get("valor_icms"):
        texto = f"Crédito do ICMS destacado: {_moeda(item['valor_icms'])}"
        carga = item.get("carga_efetiva_xml")
        if carga:
            texto += f" (carga efetiva {_percentual(carga)})"
        if finalidade == "ativo":
            texto += ", apropriado em 1/48 por mês no CIAP (LC 87/96, art. 20, § 5º)"
        return prefixo + texto + "."
    return prefixo + "Sem valor de ICMS no item; confira a regra de crédito no pedido."


def _ressalva_credito(item: dict, erros: list[str]) -> str:
    """Aviso de que o motor registrou divergência no item; o valor do crédito vem do XML e não foi validado."""
    numero = item.get("numero")
    com_erro = any(str(msg).startswith(f"Item {numero}: ") for msg in erros)
    carga_invertida = (item.get("conferencia_carga") or {}).get("estado") == "predbc_invertido"
    if com_erro or carga_invertida:
        return " Atenção: o motor registrou divergência neste item. Confirme o valor do crédito antes de lançar."
    return ""


def _confrontos(item: dict) -> list[str]:
    conferir = []
    if item.get("pedido"):
        conferir.append(f"Pedido {item['pedido']}" + (f", item {item['item_pedido']}" if item.get("item_pedido") else "")
                        + " informado pelo fornecedor.")
    else:
        conferir.append("XML sem número do pedido (xPed): vincule o pedido manualmente.")
    u_com, u_trib = (item.get("u_com") or "").upper(), (item.get("u_trib") or "").upper()
    if u_com and u_trib and u_com != u_trib:
        conferir.append(f"Unidades diferentes: {_quantidade(item.get('q_com'))} {u_com} comercial × "
                        f"{_quantidade(item.get('q_trib'))} {u_trib} "
                        "tributável. Confira o fator de conversão no cadastro.")
    carga = item.get("conferencia_carga") or {}
    if carga.get("estado") == "predbc_invertido":
        conferir.append(f"pRedBC do XML não explica o destaque: configure a regra pela carga efetiva "
                        f"{_percentual(carga['carga_efetiva'])}, não por redução de {_percentual(carga['pRedBC'])}.")
    if item.get("v_prod") and item.get("q_com"):
        conferir.append(" ".join(filter(None, ("Quantidade", _quantidade(item["q_com"]), u_com)))
                        + f" · valor {_moeda(item['v_prod'])}.")
    return conferir


def orientar_entrada(dados: dict[str, Any]) -> dict[str, Any] | None:
    """Monta a orientação por item; None quando a revisão não é de nota destinada a SP."""
    if dados.get("status") != "revisada" or dados.get("uf_destinatario") != "SP":
        return None
    finalidade = dados.get("finalidade_compra") or ""
    if finalidade not in FINALIDADES:
        finalidade = ""
    regime = str(dados.get("regime_destinatario") or "")
    interna = dados.get("uf_emitente") == dados.get("uf_destinatario")
    itens = []
    for item in dados.get("itens", []):
        cfop, motivo = _cfop_entrada(item, interna, finalidade)
        itens.append({
            "numero": item.get("numero"), "descricao": item.get("descricao"),
            "fornecedor": _declarado(item), "cfop_entrada": cfop, "motivo": motivo,
            "credito": _credito(item, finalidade, regime) + _ressalva_credito(item, dados.get("erros", [])),
            "conferir": _confrontos(item),
        })
    return {
        "finalidade": finalidade or None,
        "rotulo_finalidade": FINALIDADES.get(finalidade, "Não informada"),
        "operacao": "interna" if interna else "interestadual",
        "regime_destinatario": regime or None,
        "itens": itens,
        "limites": ("Orientação de conferência. CFOPs especiais, ressarcimento de ST e regras próprias da loja "
                    "no ERP não são avaliados."),
    }
