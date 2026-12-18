"""Conferência do ICMS próprio destacado nos CST 00, 10, 20 e 70."""
import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from .models import Item, Nota
from .integridade import validar_cfop_uf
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


MODALIDADES_BC = {"0": "margem de valor agregado", "1": "pauta", "2": "preço tabelado máximo",
                  "3": "valor da operação"}  # MOC N13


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
    fecha = abs(diferenca) <= tolerancia
    modalidade = item.modalidade_base
    if modalidade is not None and modalidade != "3":
        # Matriz de cruzamentos, C07: a composição pelo valor da operação só vale para modBC 3. Pendente: refazer
        # margem (0), pauta (1) e preço tabelado (2) quando houver tabela oficial do produto.
        nome = MODALIDADES_BC.get(modalidade, "modalidade desconhecida")
        if fecha:
            base["observacao"] = (f"modBC {modalidade} ({nome}) declarado, mas a base é o valor da operação; "
                                  "a modalidade informada não corresponde à conta.")
        else:
            return {**base, "base_integral": f"{integral:.2f}", "vBC": item.base_icms, "estado": "inconclusivo",
                    "motivo": f"modBC {modalidade} ({nome}): a base não se recalcula pelo valor da operação."}
    return {**base, "base_integral": f"{integral:.2f}", "calculado": str(esperado), "vBC": item.base_icms,
            "diferenca": f"{diferenca:.2f}", "tolerancia": f"{tolerancia:.2f}",
            "estado": "verificado" if fecha else "divergente"}


def conferir_icms_st(item: Item, tolerancias: Tolerancias = PADRAO) -> dict[str, str]:
    """Recalcula o passo final do ICMS-ST: max(0, vBCST × pICMSST − ICMS próprio), com o resultado bruto na memória.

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
    presumido = (Decimal(item.base_icms_st) * Decimal(item.aliquota_st) / 100).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP)
    bruto = presumido - proprio
    # ST devido não é negativo: o ICMS próprio maior que o presumido não gera ST a recolher (nem crédito).
    esperado = max(Decimal("0.00"), bruto)
    diferenca = Decimal(item.icms_st) - esperado
    limite = tolerancias.valor_reais
    memoria = {"icms_presumido": f"{presumido:.2f}", "icms_proprio_deduzido": f"{proprio:.2f}",
               "st_bruto": f"{bruto:.2f}", "formula": "max(0, vBCST × pICMSST − ICMS próprio)"}
    resultado = {**base, **valores, **memoria, "calculado": f"{esperado:.2f}", "diferenca": f"{diferenca:.2f}",
                 "tolerancia": f"{limite:.2f}", "estado": "verificado" if abs(diferenca) <= limite else "divergente"}
    if bruto < 0:
        # Matemática fechada, mas base ST abaixo da base própria pede conferir modalidade e preço de referência.
        resultado["resultado_negativo"] = "sim"
    return resultado


CSOSN_COM_ST = frozenset({"201", "202", "203"})


def conferir_st_simples(item: Item, tolerancias: Tolerancias = PADRAO) -> dict[str, object] | None:
    """Limites do ICMS-ST de fornecedor do Simples (CSOSN 201, 202 e 203), sem presumir a regra de dedução.

    O XML do Simples não traz o ICMS próprio deduzido; ele é implícito: vBCST × pICMSST − vICMSST.
    Qualquer que seja a regra de dedução, esse valor não pode ser negativo nem passar do imposto da
    operação à alíquota do ST ((vProd + vFrete + vSeg + vOutro + vIPI − vDesc) × pICMSST, leitura folgada). Fora desses limites
    a conta está errada. Fonte: MOC 7.0, Anexo I, grupos ICMSSN201/202 (N10d, N10g).
    Pendente: a regra exata do ICMS próprio deduzido pelo substituto optante do Simples (LC 123/2006,
    art. 13, § 1º, XIII, "a"; Resolução CGSN 140/2018) não foi conferida; o alerta vai à pesquisa do Gemini.
    """
    if item.csosn not in CSOSN_COM_ST:
        return None
    valores = {"vBCST": _dec(item.base_icms_st), "pICMSST": _dec(item.aliquota_st), "vICMSST": _dec(item.icms_st)}
    if None in valores.values():
        return None
    resultado: dict[str, object] = {"regra": "MOC ICMSSN201/202", "fonte": FONTE, "CSOSN": item.csosn,
                                    **{nome: str(valor) for nome, valor in valores.items()}}
    bruto = valores["vBCST"] * valores["pICMSST"] / 100
    proprio = (bruto - valores["vICMSST"]).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    partes = [_dec(v) for v in (item.v_prod, item.v_frete, item.v_seg, item.v_outro, item.v_ipi)]
    operacao = sum((v for v in partes if v is not None), Decimal(0)) - (_dec(item.v_desc) or Decimal(0))
    teto = (operacao * valores["pICMSST"] / 100).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    limite = tolerancias.valor_reais
    resultado.update(proprio_implicito=str(proprio), teto_proprio=str(teto), valor_operacao=str(operacao))
    if proprio < -limite:
        resultado.update(estado="divergente", motivo=f"vICMSST R$ {valores['vICMSST']} maior que vBCST × pICMSST "
                                                     f"R$ {bruto.quantize(Decimal('0.01'))}: o imposto próprio deduzido seria negativo.")
    elif partes[0] is not None and proprio - teto > limite:
        resultado.update(estado="divergente", motivo=f"ICMS próprio deduzido implícito R$ {proprio} maior que o imposto "
                                                     f"da operação à alíquota do ST R$ {teto}: vICMSST parece baixo.")
    else:
        resultado["estado"] = "verificado"
    return resultado


FONTE_ST_MG = ("https://www.fazenda.mg.gov.br/empresas/legislacao_tributaria/"
               "ricms_2023_seco/anexovii2023_2.html")


def conferir_base_mva(nota: Nota, item: Item) -> dict[str, str] | None:
    """Recompõe a base ST com o percentual declarado e os encargos do XML no recorte local."""
    if item.modalidade_base_st != "4":
        return None
    dados = {"estado": "inconclusivo", "vBCST": item.base_icms_st or "",
             "pMVAST": item.mva_st or "", "pRedBCST": item.reducao_st if item.reducao_st is not None else "0"}
    rota = nota.uf_emitente, nota.uf_destinatario
    if rota in {("MG", "MG"), ("SP", "MG")}:
        dados.update(fonte=FONTE_ST_MG, dispositivo="RICMS/MG, Anexo VII, Parte 1, art. 20, I, b, 2")
        cfops = {"5401", "5403"} if rota[0] == "MG" else {"6401", "6403"}
        if (nota.finalidade_nfe != "1" or nota.tipo_operacao not in (None, "1")
                or nota.emissao is None or nota.emissao < date(2023, 7, 1)
                or nota.ind_final != "0" or item.cfop not in cfops or inconsistencias_rota_mg(nota, item)):
            return {**dados, "motivo": "Recorte mineiro: saída normal para revenda, com rota coerente e CFOP de retenção."}
    elif rota[1] == "SP" and rota[0] not in (None, "SP") and item.cfop in {"6401", "6403"}:
        # Entrada interestadual em SP com retenção pelo remetente: a recomposição com a MVA declarada é a
        # mesma conta (Convênio ICMS 142/2018; RICMS/SP, art. 41). Se a MVA é a ajustada certa fica para
        # IVA_REFERENCIA. Pendente: conferir a cláusula do convênio com o contador.
        if nota.finalidade_nfe != "1":
            return {**dados, "motivo": "Recorte interestadual: saída normal para SP com CFOP 6401 ou 6403."}
    elif (rota != ("SP", "SP") or nota.finalidade_nfe != "1" or item.cfop not in {"5401", "5403"}):
        return {**dados, "motivo": "Recorte local: saída interna normal com CFOP 5401 ou 5403, ou interestadual "
                                   "para SP com CFOP 6401 ou 6403."}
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


# Fontes das alíquotas gerais aplicadas no recorte interestadual.
FONTE_ALIQUOTA_INTERESTADUAL = "https://legis.senado.leg.br/norma/586152/publicacao"
FONTE_ALIQUOTA_IMPORTADOS = "https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2012/congresso/rsf-13-2012.htm"
ORIGENS_4 = frozenset({"1", "2", "3", "8"})  # Tabela de origem do MOC: importados e CI > 40%.


ROTAS_MG = frozenset({("MG", "MG"), ("MG", "SP"), ("SP", "MG")})


def inconsistencias_rota_mg(nota: Nota, item: Item) -> list[str]:
    """Identifica conflitos documentais antes de aplicar uma referência de alíquota.

    Fonte: MOC, campos B11, B11a e I08. Operações especiais podem envolver entrega
    em outra UF e exigem conferência manual da rota fiscal.
    """
    rota = nota.uf_emitente, nota.uf_destinatario
    if rota not in ROTAS_MG or nota.finalidade_nfe not in (None, "1"):
        return []
    esperado = "1" if rota[0] == rota[1] else "2"
    motivos = []
    if nota.destino_operacao not in (None, esperado):
        motivos.append(f"idDest {nota.destino_operacao} diverge da rota {rota[0]} → {rota[1]}")
    if validar_cfop_uf(item, *rota, nota.tipo_operacao):
        motivos.append(f"CFOP {item.cfop} incompatível com as UFs e o sentido da operação")
    return motivos


def conferir_aliquota_interestadual(nota: Nota, item: Item) -> dict[str, str] | None:
    """Compara o pICMS nas entradas interestaduais para SP e de SP para MG e GO.

    Referências gerais: RSF 22/1989 (12%; 7% de SP para N, NE, CO e ES, como SP→GO) e RSF 13/2012 (4%).
    Pendente: exceções por mercadoria, confirmação da FCI e demais UFs com destino a MG.
    """
    destino = nota.uf_destinatario
    origem = nota.uf_emitente
    if ((destino != "SP" and (origem, destino) not in {("SP", "MG"), ("SP", "GO")})
            or origem in (destino, "", "EX") or not item.cfop.startswith("6")
            or item.cst not in {"00", "10", "20", "70", "90"}
            or item.origem not in {"0", "1", "2", "3", "4", "5", "6", "7", "8"}):
        return None
    if not _PERCENTUAL.fullmatch(item.aliquota or ""):
        return None
    if motivos := inconsistencias_rota_mg(nota, item):
        return {"estado": "inconclusivo", "motivo": ". ".join(motivos), "fonte": FONTE}
    esperada = Decimal(4 if item.origem in ORIGENS_4 else 7 if (origem, destino) == ("SP", "GO") else 12)
    declarada = Decimal(item.aliquota)
    return {"origem": item.origem, "pICMS": item.aliquota, "esperada": f"{esperada:.2f}",
            "fonte": FONTE_ALIQUOTA_IMPORTADOS if esperada == 4 else FONTE_ALIQUOTA_INTERESTADUAL,
            "estado": "verificado" if declarada == esperada else "divergente"}


FONTE_ALIQUOTA_INTERNA_MG = "https://www.fazenda.mg.gov.br/empresas/legislacao_tributaria/ricms_2023_seco/anexoi2023_2.html"


PRODUTOS_ALIQUOTA_12_MG = (
    (r"1006[0-9]{4}", r"^arroz\b", "arroz"),
    (r"07133[1-5][0-9]{2}", r"^feij[aã]o\b", "feijão"),
    (r"11022000", r"^fub[aá]\b", "fubá de milho"),
    (r"11022000", r"^farinha (?:de )?milho\b", "farinha de milho"),
    (r"11062000", r"^farinha (?:de )?mandioca\b", "farinha de mandioca"),
)


def conferir_aliquota_interna_mg(nota: Nota, item: Item) -> dict[str, str] | None:
    """Compara o pICMS dos alimentos do subitem 4.2 nas vendas internas de MG com CST 00.

    RICMS/MG (Decreto 48.589/2023), Anexo I, Parte 1, subitem 4.2, desde 01/07/2023.
    Limite: NCM e descrição compatíveis com origem 0 declarada. Regimes especiais e
    classificações fora dos padrões da tabela exigem análise própria.
    """
    if ((nota.uf_emitente, nota.uf_destinatario) != ("MG", "MG")
            or nota.emissao is None or nota.emissao < date(2023, 7, 1)
            or nota.finalidade_nfe != "1" or nota.tipo_operacao not in (None, "1")
            or item.cfop not in {"5101", "5102"} or item.cst != "00" or item.origem != "0"
            or validar_grupo_icms(item)):
        return None
    produto = next((nome for ncm, descricao, nome in PRODUTOS_ALIQUOTA_12_MG
                    if re.fullmatch(ncm, item.ncm)
                    and re.search(descricao, item.descricao.strip(), re.IGNORECASE)), None)
    if produto is None:
        return None
    dados = {"produto": produto, "esperada": "12.00", "fonte": FONTE_ALIQUOTA_INTERNA_MG,
             "dispositivo": "RICMS/MG, Anexo I, Parte 1, subitem 4.2"}
    if motivos := inconsistencias_rota_mg(nota, item):
        return {**dados, "estado": "inconclusivo", "motivo": ". ".join(motivos)}
    if not _PERCENTUAL.fullmatch(item.aliquota or ""):
        return {**dados, "estado": "inconclusivo", "motivo": "pICMS ausente ou inválido"}
    return {**dados, "estado": "verificado" if Decimal(item.aliquota) == 12 else "divergente",
            "pICMS": item.aliquota}
