"""Conferência do ICMS próprio destacado nos CST 00, 10, 20 e 70."""
import re
from decimal import Decimal, ROUND_HALF_UP
from .models import Item, Nota
from .tolerancias import PADRAO, Tolerancias
from .validators import validar_grupo_icms

FONTE = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"


def conferir_icms(item: Item, finalidade: str | None, tolerancias: Tolerancias = PADRAO) -> dict[str, str]:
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
    esperado = (Decimal(item.base_icms) * Decimal(item.aliquota) / 100).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)
    diferenca = Decimal(item.valor_icms) - esperado
    limite = tolerancias.valor_reais
    return {**evidencia, **valores, "calculado": str(esperado), "diferenca": f"{diferenca:.2f}",
            "tolerancia": f"{limite:.2f}", "estado": "verificado" if abs(diferenca) <= limite else "divergente"}


_NUMERO = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
_VALOR_MONETARIO = re.compile(r"[0-9]{1,13}(?:\.[0-9]{1,2})?")
_PERCENTUAL = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,4})?")


def _dec(valor: str | None) -> Decimal | None:
    return Decimal(valor) if valor is not None and _NUMERO.fullmatch(valor) else None


def conferir_base_icms(item: Item, finalidade: str | None, ind_final: str | None = None,
                       tolerancias: Tolerancias = PADRAO) -> dict[str, str]:
    """Compara vBC com a base integral do item, reduzida por pRedBC nos CST 20 e 70.

    Base integral = vProd + vFrete + vSeg + vOutro − vDesc, acrescida de vIPI quando indFinal=1:
    o IPI só fica fora da base em operação entre contribuintes para industrialização ou
    comercialização (CF, art. 155, § 2º, XI). Conferência aritmética: não
    avalia o enquadramento no benefício. Limites: não considera desoneração
    nem arredondamentos do emitente além da tolerância (R$ 0,01 mais 0,01% da base integral,
    pois pRedBC costuma vir arredondado). Fonte: MOC Anexo I, grupos ICMS00, 10, 20 e 70.
    """
    base = {"regra": "MOC vBC (ICMS00/10/20/70)", "fonte": FONTE}
    if item.cst not in {"00", "10", "20", "70"} or finalidade not in ("1", None):
        return {**base, "estado": "fora do recorte",
                "motivo": "A conferência abrange CST 00, 10, 20 e 70 em NF-e normal (finNFe 1)."}
    faltas = ["finNFe"] if finalidade is None else []
    parcelas = {"vFrete": item.v_frete, "vSeg": item.v_seg, "vOutro": item.v_outro, "vDesc": item.v_desc}
    incluir_ipi = ind_final == "1" and item.v_ipi is not None
    if incluir_ipi:
        parcelas["vIPI"] = item.v_ipi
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
    frete, seguro, outros, desconto = (Decimal(parcelas[c] or "0") for c in ("vFrete", "vSeg", "vOutro", "vDesc"))
    ipi = Decimal(parcelas.get("vIPI") or "0")
    integral = Decimal(item.v_prod) + frete + seguro + outros - desconto + ipi
    if integral < 0:
        return {**base, "estado": "inconclusivo", "motivo": "Composição simplificada resultou em base integral negativa."}
    esperado = (integral * (1 - reducao / 100)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    tolerancia = tolerancias.valor_reais + (integral * tolerancias.base_relativa_pct / 100).quantize(Decimal("0.01"))
    diferenca = Decimal(item.base_icms) - esperado
    if incluir_ipi:
        base["ipi_na_base"] = "vIPI somado à base: indFinal=1 (CF, art. 155, § 2º, XI)."
    return {**base, "base_integral": f"{integral:.2f}", "calculado": str(esperado), "vBC": item.base_icms,
            "diferenca": f"{diferenca:.2f}", "tolerancia": f"{tolerancia:.2f}",
            "estado": "verificado" if abs(diferenca) <= tolerancia else "divergente"}


def conferir_icms_st(item: Item, tolerancias: Tolerancias = PADRAO) -> dict[str, str]:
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
    limite = tolerancias.valor_reais
    return {**base, **valores, "calculado": str(esperado), "diferenca": f"{diferenca:.2f}", "tolerancia": f"{limite:.2f}",
            "estado": "verificado" if abs(diferenca) <= limite else "divergente"}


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


TOLERANCIA_INVERSAO = Decimal("0.05")  # pontos percentuais entre vBC/base integral e pRedBC.


def base_integral(item: Item, ind_final: str | None = None) -> Decimal | None:
    """Soma vProd + vFrete + vSeg + vOutro − vDesc (+ vIPI se indFinal=1); None se houver parcela inválida."""
    if not _VALOR_MONETARIO.fullmatch(item.v_prod or ""):
        return None
    ipi = item.v_ipi if ind_final == "1" else None
    parcelas = (item.v_frete, item.v_seg, item.v_outro, item.v_desc, ipi)
    if any(valor is not None and not _VALOR_MONETARIO.fullmatch(valor) for valor in parcelas):
        return None
    frete, seguro, outros, desconto, ipi_valor = (Decimal(valor or "0") for valor in parcelas)
    total = Decimal(item.v_prod) + frete + seguro + outros - desconto + ipi_valor
    return total if total > 0 else None


def conferir_carga(item: Item, ind_final: str | None = None,
                   tolerancias: Tolerancias = PADRAO) -> dict[str, str] | None:
    """Compara a carga efetiva (vICMS ÷ base integral) com a carga pelos percentuais do XML.

    A carga nominal (pICMS × (1 − pRedBC/100)) descreve o que o emitente declarou; a efetiva
    descreve o imposto realmente destacado. Quando divergem e vBC/base integral coincide com o
    próprio pRedBC, o campo de redução foi preenchido com o percentual da base aplicada
    (pRedBC "invertido"). Regra aritmética; não avalia o direito ao benefício.
    Fonte: MOC, Anexo I, grupos ICMS00 e ICMS20 (N14 pRedBC = percentual de redução da BC).
    Limites: desoneração fora da base; IPI só entra com indFinal=1; tolerância padrão de 0,02 p.p.
    """
    if item.cst not in {"00", "20"} or item.csosn:
        return None
    integral = base_integral(item, ind_final)
    numeros = {"vBC": item.base_icms, "vICMS": item.valor_icms}
    if integral is None or any(not _VALOR_MONETARIO.fullmatch(v or "") for v in numeros.values()):
        return None
    if not _PERCENTUAL.fullmatch(item.aliquota or ""):
        return None
    reducao_texto = item.reducao if item.reducao is not None else ("0" if item.cst == "00" else None)
    if reducao_texto is None or not _PERCENTUAL.fullmatch(reducao_texto) or Decimal(reducao_texto) > 100:
        return None
    centesimo = Decimal("0.01")
    aliquota, reducao = Decimal(item.aliquota), Decimal(reducao_texto)
    nominal = (aliquota * (1 - reducao / 100)).quantize(centesimo, rounding=ROUND_HALF_UP)
    efetiva = (Decimal(item.valor_icms) / integral * 100).quantize(centesimo, rounding=ROUND_HALF_UP)
    base_aplicada = (Decimal(item.base_icms) / integral * 100).quantize(centesimo, rounding=ROUND_HALF_UP)
    dados = {"base_integral": f"{integral:.2f}", "carga_nominal": f"{nominal:.2f}",
             "carga_efetiva": f"{efetiva:.2f}", "base_aplicada_percentual": f"{base_aplicada:.2f}",
             "pRedBC": reducao_texto, "pICMS": item.aliquota, "tolerancia_pp": f"{tolerancias.carga_pontos_pct:.2f}"}
    if abs(efetiva - nominal) <= tolerancias.carga_pontos_pct:
        return {**dados, "estado": "coerente"}
    invertido = (item.cst == "20" and reducao not in (0, 100)
                 and abs(base_aplicada - reducao) <= TOLERANCIA_INVERSAO
                 and abs(base_aplicada - (100 - reducao)) > TOLERANCIA_INVERSAO)
    if invertido:
        return {**dados, "estado": "predbc_invertido", "predbc_esperado": f"{100 - reducao:.2f}"}
    return {**dados, "estado": "divergente"}


# Resolução do Senado Federal 22/1989 (12% para destino SP) e 13/2012 (4% para importados).
FONTE_ALIQUOTA_INTERESTADUAL = "https://www.planalto.gov.br/ccivil_03/Congresso/RSF/RSF13-2012.htm"
ORIGENS_4 = frozenset({"1", "2", "3", "8"})  # Tabela de origem do MOC: importados e CI > 40%.


def conferir_aliquota_interestadual(nota: Nota, item: Item) -> dict[str, str] | None:
    """Compara pICMS com a alíquota interestadual esperada para mercadoria destinada a SP.

    Destino SP: 12% (RSF 22/1989), ou 4% para origem 1, 2, 3 ou 8 (RSF 13/2012). Origens 6 e 7
    (sem similar nacional, lista CAMEX) e 4/5 seguem 12%. Limites: não trata exceções da RSF
    13/2012 (ex.: gás natural) nem verifica a FCI; só CST 00, 10, 20, 70 e 90 com pICMS.
    """
    if (nota.uf_destinatario != "SP" or nota.uf_emitente in ("SP", "", "EX") or not item.cfop.startswith("6")
            or item.cst not in {"00", "10", "20", "70", "90"} or item.origem is None):
        return None
    if not _PERCENTUAL.fullmatch(item.aliquota or ""):
        return None
    esperada = Decimal(4 if item.origem in ORIGENS_4 else 12)
    declarada = Decimal(item.aliquota)
    return {"origem": item.origem, "pICMS": item.aliquota, "esperada": f"{esperada:.2f}",
            "fonte": FONTE_ALIQUOTA_INTERESTADUAL,
            "estado": "verificado" if declarada == esperada else "divergente"}
