"""Conferência do ICMS próprio destacado nos CST 00, 10, 20 e 70."""
import re
from decimal import Decimal, ROUND_HALF_UP
from .evidencias import Operando, evidencia_calculo, operando
from .models import Item
from .tolerancias import PADRAO, Tolerancias

FONTE = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"


def conferir_icms(item: Item, finalidade: str | None, *, tolerancias: Tolerancias = PADRAO) -> dict:
    """Compara vICMS com a base própria declarada do XML, conforme N17-20."""
    formula = "vBC × pICMS ÷ 100"
    operandos = _operandos_icms(item, {"vBC": item.base_icms, "pICMS": item.aliquota})
    evidencia = {"regra": "MOC N17-20", "fonte": FONTE,
                "evidencia": evidencia_calculo(formula, operandos)}
    if item.cst in {"40", "41"}:
        return {**evidencia, "regra": "MOC N06 (ICMS40)", "estado": "não aplicável",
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
        observado_valido = _dec(item.valor_icms) if "vICMS" not in faltas else None
        if finalidade is None:
            operandos.append(operando("finNFe", None, "ide/finNFe"))
        operandos.extend(_operandos_icms(item, {"vICMS": item.valor_icms}))
        evidencia["evidencia"] = evidencia_calculo(
            formula, operandos, observado=observado_valido, tolerancia=tolerancias.valor_reais)
        return {**evidencia, "estado": "inconclusivo", "motivo": "Ausente ou inválido: " + ", ".join(faltas)}
    centavo = Decimal("0.01")
    esperado = (Decimal(item.base_icms) * Decimal(item.aliquota) / 100).quantize(centavo, rounding=ROUND_HALF_UP)
    observado = Decimal(item.valor_icms)
    diferenca = observado - esperado
    return {**evidencia, **valores, "calculado": str(esperado), "diferenca": f"{diferenca:.2f}",
            "tolerancia": format(tolerancias.valor_reais, "f"),
            "evidencia": evidencia_calculo(formula, operandos, esperado=esperado, observado=observado,
                                          tolerancia=tolerancias.valor_reais, base=Decimal(item.base_icms)),
            "estado": "verificado" if abs(diferenca) <= tolerancias.valor_reais else "divergente"}


_NUMERO = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")


def _dec(valor: str | None) -> Decimal | None:
    return Decimal(valor) if valor is not None and _NUMERO.fullmatch(valor) else None


def _operandos_icms(item: Item, valores: dict[str, str | None]) -> list[Operando]:
    grupo = item.grupo_icms
    prefixo = "det/imposto/ICMS" + (f"/{grupo}" if grupo else "")
    return [operando(campo, valor, f"{prefixo}/{campo}") for campo, valor in valores.items()]


def conferir_base_icms(item: Item, finalidade: str | None, *, tolerancias: Tolerancias = PADRAO) -> dict:
    """Compara vBC com a base integral do item, reduzida por pRedBC nos CST 20 e 70.

    Base integral = vProd + vFrete + vSeg + vOutro − vDesc. Conferência aritmética: não
    avalia o enquadramento no benefício. Limites: não considera IPI na base, desoneração
    nem arredondamentos do emitente além da tolerância (R$ 0,01 mais 0,01% da base integral,
    pois pRedBC costuma vir arredondado). Fonte: MOC Anexo I, grupos ICMS00, 10, 20 e 70.
    """
    tem_reducao = item.cst in {"20", "70"}
    formula = "vProd + vFrete + vSeg + vOutro − vDesc"
    if tem_reducao:
        formula = f"({formula}) × (1 − pRedBC ÷ 100)"
    campos_adicionais = {
        "vFrete": item.v_frete, "vSeg": item.v_seg, "vOutro": item.v_outro, "vDesc": item.v_desc,
    }
    operandos = [operando(campo, valor, f"det/prod/{campo}")
                 for campo, valor in {"vProd": item.v_prod, **campos_adicionais}.items()]
    if tem_reducao:
        operandos.extend(_operandos_icms(item, {"pRedBC": item.reducao}))
    base = {"regra": "MOC vBC (ICMS00/10/20/70)", "fonte": FONTE,
            "evidencia": evidencia_calculo(formula, operandos)}
    if item.cst not in {"00", "10", "20", "70"} or finalidade not in ("1", None):
        return {**base, "estado": "fora do recorte",
                "motivo": "A conferência abrange CST 00, 10, 20 e 70 em NF-e normal (finNFe 1)."}
    faltas = ["finNFe"] if finalidade is None else []
    produto, vbc = _dec(item.v_prod), _dec(item.base_icms)
    reducao = _dec(item.reducao) if tem_reducao else Decimal(0)
    if produto is None:
        faltas.append("vProd")
    if vbc is None:
        faltas.append("vBC")
    if reducao is None:
        faltas.append("pRedBC")
    for nome, valor in campos_adicionais.items():
        if valor is not None and _dec(valor) is None:
            faltas.append(nome)
    if faltas:
        if finalidade is None:
            operandos.append(operando("finNFe", None, "ide/finNFe"))
        operandos.extend(_operandos_icms(item, {"vBC": item.base_icms}))
        base["evidencia"] = evidencia_calculo(formula, operandos, observado=vbc)
        return {**base, "estado": "inconclusivo", "motivo": "Ausente ou inválido: " + ", ".join(dict.fromkeys(faltas))}
    if reducao < 0 or reducao > 100:
        return {**base, "estado": "inconclusivo", "motivo": "pRedBC fora do intervalo de 0 a 100%."}
    acrescimos = sum((_dec(v) if v is not None else Decimal(0) for v in
                      (item.v_frete, item.v_seg, item.v_outro)), Decimal(0))
    desconto = _dec(item.v_desc) if item.v_desc is not None else Decimal(0)
    if any(_dec(valor) is not None and _dec(valor) < 0 for valor in
           (item.v_frete, item.v_seg, item.v_outro, item.v_desc)):
        return {**base, "estado": "inconclusivo", "motivo": "Valores de frete, seguro, outras despesas e desconto devem ser não negativos."}
    integral = produto + acrescimos - desconto
    if integral < 0:
        return {**base, "estado": "inconclusivo", "motivo": "vDesc excede a soma de vProd, vFrete, vSeg e vOutro."}
    esperado = (integral * (1 - reducao / 100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    parcela_relativa = (integral * tolerancias.base_relativa_pct / 100).quantize(Decimal("0.01"))
    tolerancia = tolerancias.valor_reais + parcela_relativa
    diferenca = vbc - esperado
    return {**base, "base_integral": f"{integral:.2f}", "calculado": str(esperado), "vBC": item.base_icms,
            "diferenca": f"{diferenca:.2f}", "tolerancia": format(tolerancia, "f"),
            "evidencia": evidencia_calculo(formula, operandos, esperado=esperado, observado=vbc,
                                          tolerancia=tolerancia, base=integral),
            "estado": "verificado" if abs(diferenca) <= tolerancia else "divergente"}


def conferir_icms_st(item: Item, *, tolerancias: Tolerancias = PADRAO) -> dict:
    """Recalcula somente o passo final do ICMS-ST: vBCST × pICMSST − ICMS próprio.

    Abrange CST 10, 30 e 70. No CST 30 o ICMS próprio é zero. Limites: a formação da base
    (MVA, pauta, protocolo/convênio, FCP-ST) não é verificada, e CSOSN 201/202/203 ficam
    fora. Fonte: MOC Anexo I, grupos ICMS10, 30 e 70.
    """
    formula = "vBCST × pICMSST ÷ 100 − vICMS"
    operandos = _operandos_icms(item, {"vBCST": item.base_icms_st, "pICMSST": item.aliquota_st})
    operandos.extend([operando("vICMS", "0", None)] if item.cst == "30"
                     else _operandos_icms(item, {"vICMS": item.valor_icms}))
    base = {"regra": "MOC ICMS-ST (ICMS10/30/70)", "fonte": FONTE,
            "evidencia": evidencia_calculo(formula, operandos)}
    if item.cst not in {"10", "30", "70"}:
        return {**base, "estado": "fora do recorte", "motivo": "A conferência abrange CST 10, 30 e 70."}
    valores = {"vBCST": item.base_icms_st, "pICMSST": item.aliquota_st, "vICMSST": item.icms_st}
    if item.cst != "30":
        valores["vICMS"] = item.valor_icms
    faltas = [nome for nome, valor in valores.items() if _dec(valor) is None]
    if faltas:
        operandos.extend(_operandos_icms(item, {"vICMSST": item.icms_st}))
        base["evidencia"] = evidencia_calculo(formula, operandos, observado=_dec(item.icms_st),
                                             tolerancia=tolerancias.valor_reais)
        return {**base, "estado": "inconclusivo", "motivo": "Ausente ou inválido: " + ", ".join(faltas)}
    proprio = Decimal(0) if item.cst == "30" else Decimal(item.valor_icms)
    esperado = (Decimal(item.base_icms_st) * Decimal(item.aliquota_st) / 100 - proprio).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)
    observado = Decimal(item.icms_st)
    diferenca = observado - esperado
    return {**base, **valores, "calculado": str(esperado), "diferenca": f"{diferenca:.2f}",
            "tolerancia": format(tolerancias.valor_reais, "f"),
            "evidencia": evidencia_calculo(formula, operandos, esperado=esperado, observado=observado,
                                          tolerancia=tolerancias.valor_reais, base=Decimal(item.base_icms_st)),
            "estado": "verificado" if abs(diferenca) <= tolerancias.valor_reais else "divergente"}
