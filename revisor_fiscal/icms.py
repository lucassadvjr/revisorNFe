"""Conferência do ICMS próprio destacado nos CST 00, 10, 20 e 70."""
import re
from decimal import Decimal, ROUND_HALF_UP
from .models import Item, Nota
from .validators import validar_grupo_icms

FONTE = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"


def conferir_icms(item: Item, finalidade: str | None) -> dict[str, str]:
    """Compara vICMS com a base própria declarada do XML, conforme N17-20."""
    evidencia = {"regra": "MOC N17-20", "fonte": FONTE}
    if item.cst in {"40", "41"}:
        return {"regra": "MOC N06 (ICMS40)", "fonte": FONTE, "estado": "não aplicável",
                "motivo": "O grupo ICMS40 para CST 40 ou 41 não prevê pICMS nem pRedBC do ICMS próprio."}
    if item.cst not in {"00", "10", "20", "70"} or finalidade not in ("1", None):
        return {**evidencia, "estado": "fora do recorte", "motivo": "A conferência abrange CST 00, 10, 20 e 70 em NF-e normal (finNFe 1)."}
    valores = {"vBC": item.base_icms, "pICMS": item.aliquota, "vICMS": item.valor_icms}
    limites = {"vBC": (13, 2), "pICMS": (3, 4), "vICMS": (13, 2)}
    faltas = []
    if finalidade is None:
        faltas.append("finNFe")
    for nome, valor in valores.items():
        inteiros, casas = limites[nome]
        if not re.fullmatch(rf"[0-9]{{1,{inteiros}}}(?:\.[0-9]{{1,{casas}}})?", valor or ""):
            faltas.append(nome)
    if faltas:
        return {**evidencia, "estado": "inconclusivo", "motivo": "Ausente ou inválido: " + ", ".join(faltas)}
    centavo = Decimal("0.01")
    esperado = (Decimal(item.base_icms) * Decimal(item.aliquota) / 100).quantize(centavo, rounding=ROUND_HALF_UP)
    diferenca = Decimal(item.valor_icms) - esperado
    return {**evidencia, **valores, "calculado": str(esperado), "diferenca": f"{diferenca:.2f}",
            "tolerancia": "0.01", "estado": "verificado" if abs(diferenca) <= centavo else "divergente"}


_NUMERO = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
_VALOR_MONETARIO = re.compile(r"[0-9]{1,13}(?:\.[0-9]{1,2})?")
_PERCENTUAL = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,4})?")


def _dec(valor: str | None) -> Decimal | None:
    return Decimal(valor) if valor is not None and _NUMERO.fullmatch(valor) else None


def conferir_base_icms(item: Item, finalidade: str | None) -> dict[str, str]:
    """Compara vBC com a base integral do item, reduzida por pRedBC nos CST 20 e 70.

    Base integral = vProd + vFrete + vSeg + vOutro − vDesc. Conferência aritmética: não
    avalia o enquadramento no benefício. Limites: não considera IPI na base, desoneração
    nem arredondamentos do emitente além da tolerância (R$ 0,01 mais 0,01% da base integral,
    pois pRedBC costuma vir arredondado). Fonte: MOC Anexo I, grupos ICMS00, 10, 20 e 70.
    """
    base = {"regra": "MOC vBC (ICMS00/10/20/70)", "fonte": FONTE}
    if item.cst not in {"00", "10", "20", "70"} or finalidade not in ("1", None):
        return {**base, "estado": "fora do recorte",
                "motivo": "A conferência abrange CST 00, 10, 20 e 70 em NF-e normal (finNFe 1)."}
    faltas = ["finNFe"] if finalidade is None else []
    parcelas = {"vFrete": item.v_frete, "vSeg": item.v_seg, "vOutro": item.v_outro, "vDesc": item.v_desc}
    obrigatorios = {"vProd": item.v_prod, "vBC": item.base_icms}
    faltas.extend(nome for nome, valor in obrigatorios.items() if not _VALOR_MONETARIO.fullmatch(valor or ""))
    faltas.extend(nome for nome, valor in parcelas.items()
                  if valor is not None and not _VALOR_MONETARIO.fullmatch(valor))
    reducao = Decimal(0)
    if item.cst in {"20", "70"}:
        percentual = item.reducao or ""
        if not _PERCENTUAL.fullmatch(percentual) or Decimal(percentual) > 100:
            faltas.append("pRedBC")
        else:
            reducao = Decimal(percentual)
    if faltas:
        return {**base, "estado": "inconclusivo", "motivo": "Ausente ou inválido: " + ", ".join(faltas)}
    frete, seguro, outros, desconto = (Decimal(valor or "0") for valor in parcelas.values())
    integral = Decimal(item.v_prod) + frete + seguro + outros - desconto
    if integral < 0:
        return {**base, "estado": "inconclusivo", "motivo": "Composição simplificada resultou em base integral negativa."}
    esperado = (integral * (1 - reducao / 100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    tolerancia = Decimal("0.01") + (integral * Decimal("0.0001")).quantize(Decimal("0.01"))
    diferenca = Decimal(item.base_icms) - esperado
    return {**base, "base_integral": f"{integral:.2f}", "calculado": str(esperado), "vBC": item.base_icms,
            "diferenca": f"{diferenca:.2f}", "tolerancia": f"{tolerancia:.2f}",
            "estado": "verificado" if abs(diferenca) <= tolerancia else "divergente"}


def conferir_icms_st(item: Item) -> dict[str, str]:
    """Recalcula somente o passo final do ICMS-ST: vBCST × pICMSST − ICMS próprio.

    Abrange CST 10, 30 e 70. No CST 30 o ICMS próprio é zero. Limites: a formação da base
    (MVA, pauta, protocolo/convênio, FCP-ST) não é verificada, e CSOSN 201/202/203 ficam
    fora. Fonte: MOC Anexo I, grupos ICMS10, 30 e 70.
    """
    base = {"regra": "MOC ICMS-ST (ICMS10/30/70)", "fonte": FONTE}
    if item.cst not in {"10", "30", "70"}:
        return {**base, "estado": "fora do recorte", "motivo": "A conferência abrange CST 10, 30 e 70."}
    valores = {"vBCST": item.base_icms_st, "pICMSST": item.aliquota_st, "vICMSST": item.icms_st}
    if item.cst != "30":
        valores["vICMS"] = item.valor_icms
    faltas = [nome for nome, valor in valores.items() if _dec(valor) is None]
    if faltas:
        return {**base, "estado": "inconclusivo", "motivo": "Ausente ou inválido: " + ", ".join(faltas)}
    proprio = Decimal(0) if item.cst == "30" else Decimal(item.valor_icms)
    esperado = (Decimal(item.base_icms_st) * Decimal(item.aliquota_st) / 100 - proprio).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)
    diferenca = Decimal(item.icms_st) - esperado
    return {**base, **valores, "calculado": str(esperado), "diferenca": f"{diferenca:.2f}", "tolerancia": "0.01",
            "estado": "verificado" if abs(diferenca) <= Decimal("0.01") else "divergente"}


def conferir_base_mva(nota: Nota, item: Item) -> dict[str, str] | None:
    """Recompõe a base ST com o percentual declarado e os encargos do XML no recorte local."""
    if item.modalidade_base_st != "4":
        return None
    dados = {"estado": "inconclusivo", "vBCST": item.base_icms_st or "",
             "pMVAST": item.mva_st or "", "pRedBCST": item.reducao_st if item.reducao_st is not None else "0"}
    if (nota.uf_emitente, nota.uf_destinatario, nota.finalidade_nfe) != ("SP", "SP", "1") or item.cfop not in {"5401", "5403"}:
        return {**dados, "motivo": "Recorte local: saída interna normal com CFOP 5401 ou 5403."}
    if (item.cst not in {"10", "30", "70"} and item.csosn not in {"201", "202", "203"}) or validar_grupo_icms(item):
        return {**dados, "motivo": "O grupo ICMS deve indicar retenção de ST na operação atual."}

    parcelas = {"vProd": item.v_prod, "vFrete": item.v_frete, "vSeg": item.v_seg,
                "vOutro": item.v_outro, "vIPI": item.v_ipi}
    invalidos = [campo for campo, valor in {**parcelas, "vBCST": item.base_icms_st,
                "vDesc": item.v_desc, "vICMSDeson": item.v_icms_deson}.items()
                if (campo in {"vProd", "vBCST"} or valor is not None)
                and not _VALOR_MONETARIO.fullmatch(valor or "")]
    for campo in ("pMVAST", "pRedBCST"):
        if not _PERCENTUAL.fullmatch(dados[campo]):
            invalidos.append(campo)
    if invalidos:
        return {**dados, "motivo": "Ausente ou inválido: " + ", ".join(invalidos) + "."}
    margem, reducao = Decimal(dados["pMVAST"]), Decimal(dados["pRedBCST"])
    if reducao > 100:
        return {**dados, "motivo": "pRedBCST acima de 100%."}
    if Decimal(item.v_desc or "0") or Decimal(item.v_icms_deson or "0"):
        return {**dados, "motivo": "Desconto ou desoneração exigem validação da composição da base."}

    centavo = Decimal("0.01")
    valores = {campo: Decimal(valor or "0") for campo, valor in parcelas.items()}
    operacao = sum(valores.values(), Decimal(0))
    if operacao <= 0:
        return {**dados, "motivo": "Valor da operação precisa ser maior que zero."}
    esperada = (operacao * (1 + margem / 100) * (1 - reducao / 100)).quantize(centavo, rounding=ROUND_HALF_UP)
    diferenca = Decimal(dados["vBCST"]) - esperada
    return {**dados, **{campo: f"{valor:.2f}" for campo, valor in valores.items()},
            "base_operacao": f"{operacao:.2f}", "calculado": f"{esperada:.2f}", "diferenca": f"{diferenca:.2f}",
            "tolerancia": "0.01", "estado": "verificado" if abs(diferenca) <= centavo else "divergente"}
