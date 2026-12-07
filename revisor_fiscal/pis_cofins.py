"""Conferência do PIS e da COFINS destacados por item e orientação do crédito na entrada.

Aritmética (leiaute, MOC grupos Q e S): valor = vBC × alíquota/100 (PISAliq, PISOutr) ou
qBCProd × vAliqProd (PISQtde); PISNT não traz base nem valor; CST do PIS igual ao da COFINS;
soma dos itens contra ICMSTot/vPIS e vCOFINS. A composição da base é apenas descrita (valor do
item, com ou sem a exclusão do ICMS); não se conclui sobre ela.

Crédito na entrada (regra simplificada, Leis 10.637/2002 e 10.833/2003, art. 3º): só no regime
não cumulativo (Lucro Real); aquisição para revenda dá crédito, salvo bens não sujeitos ao
pagamento (§ 2º, II: alíquota zero, isenção, suspensão, monofásicos na revenda); a base exclui o
ICMS destacado (§ 2º, III, incluído pela Lei 14.592/2023); alíquotas de 1,65% e 7,6%.
Pendências: CST × NCM (monofásicos, alíquota zero) sem tabela local; CST 02 e regimes especiais
(ex.: bebidas frias) a confirmar com o contador; insumo e ativo têm regras próprias. PIS e COFINS
são substituídos pela CBS a partir de 2027 (EC 132/2023).
"""
import re
from decimal import Decimal, ROUND_HALF_UP

from .memoria_calculo import moeda
from .models import Item, Nota

MOC = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"
LEI_CREDITO = "https://www.planalto.gov.br/ccivil_03/leis/2002/l10637.htm"
CENTAVO = Decimal("0.01")
_NUMERO = re.compile(r"[0-9]{1,13}(?:\.[0-9]{1,4})?")
CST_TRIBUTADO = frozenset({"01", "02", "03"})
CST_SEM_CREDITO = {"04": "monofásica, revenda a alíquota zero", "05": "substituição tributária",
                   "06": "alíquota zero", "07": "isenta", "08": "sem incidência", "09": "suspensão"}
ALIQUOTAS_CREDITO = {"PIS": Decimal("1.65"), "COFINS": Decimal("7.6")}


def _dec(valor: str | None) -> Decimal | None:
    return Decimal(valor) if valor is not None and _NUMERO.fullmatch(valor) else None


def _conferir(nome: str, campos: dict[str, str]) -> dict[str, object]:
    if not campos:
        return {"estado": "inconclusivo", "motivo": f"Grupo {nome} ausente no item."}
    base = {"grupo": campos.get("grupo"), "CST": campos.get("CST")}
    valor = _dec(campos.get("valor"))
    if campos.get("grupo", "").endswith("NT"):
        if campos.get("vBC") or campos.get("valor"):
            return {**base, "estado": "divergente", "motivo": f"{nome}NT não deve trazer base nem valor."}
        return {**base, "estado": "verificado", "calculado": "0.00", "motivo": "Sem tributação: grupo sem base nem valor."}
    if "qBCProd" in campos:
        quantidade, unitario = _dec(campos.get("qBCProd")), _dec(campos.get("vAliqProd"))
        if None in (quantidade, unitario, valor):
            return {**base, "estado": "inconclusivo", "motivo": "qBCProd, vAliqProd ou valor ausente."}
        calculado = (quantidade * unitario).quantize(CENTAVO, rounding=ROUND_HALF_UP)
        formula = {"qBCProd": str(quantidade), "vAliqProd": str(unitario)}
    else:
        vbc, aliquota = _dec(campos.get("vBC")), _dec(campos.get("aliquota"))
        if None in (vbc, aliquota, valor):
            return {**base, "estado": "inconclusivo", "motivo": "vBC, alíquota ou valor ausente."}
        calculado = (vbc * aliquota / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)
        formula = {"vBC": str(vbc), "aliquota": str(aliquota)}
    diferenca = valor - calculado
    return {**base, **formula, "valor": str(valor), "calculado": str(calculado), "diferenca": str(diferenca),
            "tolerancia": "0.01", "estado": "verificado" if abs(diferenca) <= CENTAVO else "divergente"}


def _composicao_base(item: Item, vbc: Decimal | None) -> str | None:
    """Descreve a base declarada frente ao valor do item; não conclui sobre a regra aplicável."""
    produto = _dec(item.v_prod)
    if vbc is None or produto is None:
        return None
    parcelas = [_dec(v) or Decimal(0) for v in (item.v_frete, item.v_seg, item.v_outro)]
    valor_item = produto + sum(parcelas) - (_dec(item.v_desc) or Decimal(0))
    icms = _dec(item.valor_icms) or Decimal(0)
    if abs(vbc - valor_item) <= CENTAVO:
        return "igual ao valor do item"
    if icms and abs(vbc - (valor_item - icms)) <= CENTAVO:
        return "valor do item menos o ICMS destacado"
    if not icms:
        return f"diferente do valor do item ({moeda(valor_item)})"
    return f"diferente do valor do item ({moeda(valor_item)}) e do valor sem o ICMS ({moeda(valor_item - icms)})"


def conferir_pis_cofins(item: Item) -> dict[str, object] | None:
    """Confere PIS e COFINS do item; None quando a nota não traz nenhum dos dois grupos."""
    if not item.pis and not item.cofins:
        return None
    pis, cofins = _conferir("PIS", item.pis), _conferir("COFINS", item.cofins)
    estados = {pis["estado"], cofins["estado"]}
    cst_igual = item.pis.get("CST") == item.cofins.get("CST")
    estado = ("divergente" if "divergente" in estados or not cst_igual
              else "inconclusivo" if "inconclusivo" in estados else "verificado")
    composicao = _composicao_base(item, _dec(item.pis.get("vBC")))
    return {"estado": estado, "PIS": pis, "COFINS": cofins, "cst_igual": cst_igual,
            **({"composicao_base": composicao} if composicao else {}), "fonte": MOC}


def alertas_pis_cofins(conferencia: dict[str, object]) -> list[str]:
    """Apontamentos do item; a aritmética divergente e o CST diferente entre PIS e COFINS."""
    alertas = []
    if not conferencia["cst_igual"]:
        alertas.append(f"CST do PIS ({conferencia['PIS'].get('CST')}) difere do CST da COFINS "
                       f"({conferencia['COFINS'].get('CST')}). Em regra as duas seguem o mesmo tratamento; confira com o fornecedor.")
    for nome in ("PIS", "COFINS"):
        parte = conferencia[nome]
        if parte["estado"] != "divergente":
            continue
        if "calculado" in parte and "valor" in parte:
            alertas.append(f"{nome}: valor destacado R$ {parte['valor']} difere do calculado R$ {parte['calculado']} "
                           f"(diferença R$ {parte['diferenca']}). Confira a base e a alíquota.")
        else:
            alertas.append(f"{nome}: {parte['motivo']}")
    return alertas


def conferir_totais_pis_cofins(nota: Nota) -> list[str]:
    """Soma dos itens contra ICMSTot/vPIS e vCOFINS."""
    alertas = []
    for total, atributo in (("vPIS", "pis"), ("vCOFINS", "cofins")):
        declarado = _dec(nota.totais.get(total))
        if declarado is None or not any(getattr(i, atributo) for i in nota.itens):
            continue
        soma = sum((_dec(getattr(i, atributo).get("valor")) or Decimal(0) for i in nota.itens), Decimal(0))
        if abs(declarado - soma) > CENTAVO:
            alertas.append(f"ICMSTot/{total} R$ {declarado:.2f} difere da soma dos itens R$ {soma:.2f}. Confira o total da contribuição.")
    return alertas


def credito_entrada(item: dict, regime_destinatario: str, finalidade: str) -> dict[str, str]:
    """Orientação do crédito de PIS/COFINS para a loja, com estimativa quando a regra é clara."""
    pis = item.get("pis") or {}
    cst = pis.get("CST") or (item.get("cofins") or {}).get("CST")
    if not cst:
        return {"texto": "XML sem grupo de PIS/COFINS no item; confira a regra de crédito no pedido."}
    if regime_destinatario in ("simples_nacional", "mei"):
        return {"texto": "Sem crédito de PIS/COFINS: loja no Simples Nacional."}
    if regime_destinatario == "lucro_presumido":
        return {"texto": "Sem crédito de PIS/COFINS: Lucro Presumido apura no regime cumulativo."}
    prefixo = "" if regime_destinatario == "lucro_real" else "Se a loja for do Lucro Real (não cumulativo): "
    if cst in CST_SEM_CREDITO:
        return {"texto": prefixo + f"sem crédito de PIS/COFINS: aquisição {CST_SEM_CREDITO[cst]} (CST {cst}; "
                "Leis 10.637/2002 e 10.833/2003, art. 3º, § 2º, II)."}
    if finalidade == "uso_consumo":
        return {"texto": prefixo + "em regra sem crédito: material de uso e consumo não é bem para revenda nem insumo de produção."}
    if finalidade in ("ativo", "industrializacao"):
        regra = "encargos de depreciação do ativo (art. 3º, VI)" if finalidade == "ativo" else "insumo de produção (art. 3º, II)"
        return {"texto": prefixo + f"crédito pela regra de {regra}; confirme o enquadramento com o contador."}
    if cst == "02" or cst not in CST_TRIBUTADO:
        return {"texto": prefixo + f"CST {cst}: tratamento diferenciado ou não padronizado; confirme com o contador se há crédito na revenda."}
    produto = _dec(item.get("v_prod"))
    if produto is None:
        return {"texto": prefixo + "crédito na revenda (art. 3º, I), base sem o ICMS destacado (art. 3º, § 2º, III)."}
    base = produto + sum((_dec(item.get(c)) or Decimal(0) for c in ("v_frete", "v_seg", "v_outro")), Decimal(0))
    base -= (_dec(item.get("v_desc")) or Decimal(0)) + (_dec(item.get("valor_icms")) or Decimal(0))
    valores = {nome: (base * aliquota / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)
               for nome, aliquota in ALIQUOTAS_CREDITO.items()}
    texto = (prefixo + f"crédito na revenda estimado em PIS {moeda(valores['PIS'])} e COFINS {moeda(valores['COFINS'])} "
             f"(1,65% e 7,6% sobre {moeda(base)}, valor do item sem o ICMS; Leis 10.637/2002 e 10.833/2003, art. 3º, I e § 2º, III). "
             "Confirme se o produto não é monofásico nem de alíquota zero na revenda.")
    return {"texto": texto, "base": f"{base:.2f}", "pis": f"{valores['PIS']:.2f}",
            "cofins": f"{valores['COFINS']:.2f}", "fonte": LEI_CREDITO}
