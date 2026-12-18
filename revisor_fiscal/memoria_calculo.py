"""Memória de cálculo: cada conferência numérica do motor escrita como conta, com os valores do XML.

Não recalcula regras: apresenta as evidências que as conferências já registraram (conferencia_*)
e acrescenta a composição da base e os totais da nota. Serve à tela, ao JSON e à impressão.
Fontes: as de cada conferência (MOC, Anexo I; NT 2025.002; Portaria SRE 27/2026; RSF 13/2012).
"""
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from .tolerancias import PADRAO, Tolerancias

MOC = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"
ROTULOS_ESTADO = {"verificado": "confere", "coerente": "confere", "divergente": "diverge",
                  "predbc_invertido": "diverge", "inconclusivo": "inconclusivo"}


_NUMERO = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")


def _dec(valor: Any) -> Decimal | None:
    """Número finito ou None: NaN, infinito e notação científica não entram nas contas."""
    if valor is None:
        return None
    if type(valor) is Decimal:
        # Resultado de conta anterior: finito é aceito sem reformatar o texto.
        return valor if valor.is_finite() and "E" not in str(valor) else None
    texto = str(valor).strip()
    if not _NUMERO.fullmatch(texto):
        return None
    try:
        return Decimal(texto)
    except InvalidOperation:
        return None


def moeda(valor: Any) -> str:
    """R$ no formato brasileiro; texto original quando não é número."""
    numero = _dec(valor)
    if numero is None:
        return str(valor)
    return "R$ " + f"{numero:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(valor: Any) -> str:
    numero = _dec(valor)
    return (f"{numero.normalize():f}".replace(".", ",") if numero is not None else str(valor)) + "%"


def _passo(titulo: str, formula: str, estado: str, *, xml: Any = None, calculado: Any = None,
           diferenca: Any = None, tolerancia: Any = None, nota: str = "", fonte: str = MOC) -> dict[str, str]:
    passo = {"titulo": titulo, "formula": formula, "estado": ROTULOS_ESTADO.get(estado, estado), "fonte": fonte}
    for chave, valor in (("xml", xml), ("calculado", calculado), ("diferenca", diferenca), ("tolerancia", tolerancia)):
        if valor not in (None, ""):
            passo[chave] = moeda(valor)
    if nota:
        passo["observacao"] = nota
    return passo


def _base_integral(item: dict) -> tuple[str, Decimal] | None:
    partes = [("vProd", item.get("v_prod"), 1), ("vFrete", item.get("v_frete"), 1), ("vSeg", item.get("v_seg"), 1),
              ("vOutro", item.get("v_outro"), 1), ("vDesc", item.get("v_desc"), -1)]
    if item.get("conferencia_base_icms", {}).get("ipi_na_base"):
        partes.append(("vIPI", item.get("v_ipi"), 1))
    termos, total = [], Decimal(0)
    for nome, valor, sinal in partes:
        numero = _dec(valor)
        if numero is None or (nome != "vProd" and numero == 0):
            continue
        total += sinal * numero
        termos.append(("− " if sinal < 0 else "+ ") + f"{moeda(numero)} ({nome})")
    if not termos:
        return None
    return " ".join(termos).removeprefix("+ "), total


def passos_item(item: dict, nota: dict) -> list[dict[str, str]]:
    """Contas do item na ordem em que um conferente as faria."""
    passos = []
    base = item.get("conferencia_base_icms") or {}
    integral = _base_integral(item)
    if base.get("estado") in ("verificado", "divergente") and integral:
        texto, total = integral
        reducao = _dec(item.get("reducao")) or Decimal(0)
        composta = " + " in texto or " − " in texto
        formula = f"Base integral: {texto} = {moeda(total)}" if composta else f"Base integral: {texto}"
        if reducao:
            formula += f" → × (1 − {pct(reducao)}) = {moeda(base['calculado'])}"
        passos.append(_passo("Base de cálculo do ICMS", formula, base["estado"], xml=base.get("vBC"),
                             calculado=base.get("calculado"), diferenca=base.get("diferenca"),
                             tolerancia=base.get("tolerancia"), nota=base.get("ipi_na_base", "")))
    icms = item.get("conferencia_icms") or {}
    if icms.get("estado") in ("verificado", "divergente"):
        passos.append(_passo("ICMS próprio", f"{moeda(icms['vBC'])} × {pct(icms['pICMS'])} = {moeda(icms['calculado'])}",
                             icms["estado"], xml=icms.get("vICMS"), calculado=icms.get("calculado"),
                             diferenca=icms.get("diferenca"), tolerancia=icms.get("tolerancia")))
    carga = item.get("conferencia_carga") or {}
    if carga:
        formula = (f"Declarada: {pct(carga['pICMS'])} × (1 − {pct(carga['pRedBC'])}) = {pct(carga['carga_nominal'])} · "
                   f"Efetiva: {moeda(item.get('valor_icms'))} ÷ {moeda(carga['base_integral'])} = {pct(carga['carga_efetiva'])}")
        nota_carga = (f"vBC é {pct(carga['base_aplicada_percentual'])} da base integral; o pRedBC coerente seria "
                      f"{pct(carga['predbc_esperado'])}." if carga["estado"] == "predbc_invertido" else "")
        passos.append(_passo("Carga tributária do item", formula, carga["estado"], nota=nota_carga))
    inter = item.get("conferencia_aliquota_interestadual") or {}
    if inter.get("motivo"):
        passos.append(_passo("Alíquota interestadual", inter["motivo"], inter["estado"], fonte=inter.get("fonte", MOC)))
    elif inter:
        passos.append(_passo("Alíquota interestadual", f"Origem {inter['origem']} → esperada {pct(inter['esperada'])}; "
                             f"XML {pct(inter['pICMS'])}", inter["estado"], fonte=inter.get("fonte", MOC)))
    if mg := item.get("conferencia_aliquota_interna_mg"):
        leitura = mg.get("motivo") or f"{mg['produto']}: XML {pct(mg['pICMS'])}; referência {pct(mg['esperada'])}"
        passos.append(_passo("Alíquota interna de MG", leitura, mg["estado"], fonte=mg["fonte"]))
    if go := item.get("conferencia_aliquota_interna_go"):
        leitura = go.get("motivo") or (
            f"{go['produto']}: referência {pct(go['aliquota_base'])} + "
            f"{go['adicional_protege']} p.p. = {pct(go['esperada'])}; "
            f"XML pICMS {pct(go['pICMS'])}, pFCP {pct(go['pFCP']) if go['pFCP'] is not None else 'não informado'}; "
            f"forma {go['forma']}"
        )
        passos.append(_passo("Alíquota interna de GO", leitura, go["estado"], fonte=go["fonte"],
                             nota="Triagem por NCM e descrição; verificar classificação e regimes especiais."))
    st = item.get("conferencia_icms_st") or {}
    if st.get("estado") in ("verificado", "divergente"):
        proprio = f" − {moeda(st['vICMS'])} (ICMS próprio)" if "vICMS" in st else ""
        passos.append(_passo("ICMS-ST", f"{moeda(st['vBCST'])} × {pct(st['pICMSST'])}{proprio} = {moeda(st['calculado'])}",
                             st["estado"], xml=st.get("vICMSST"), calculado=st.get("calculado"),
                             diferenca=st.get("diferenca"), tolerancia=st.get("tolerancia")))
    mva = item.get("conferencia_base_mva") or {}
    if mva.get("estado") in ("verificado", "divergente"):
        passos.append(_passo("Base da ST pela MVA", f"{moeda(mva['base_operacao'])} × (1 + {pct(mva['pMVAST'])}) × "
                             f"(1 − {pct(mva['pRedBCST'])}) = {moeda(mva['calculado'])}", mva["estado"],
                             xml=mva.get("vBCST"), calculado=mva.get("calculado"), diferenca=mva.get("diferenca"),
                             tolerancia=mva.get("tolerancia"), fonte=mva.get("fonte", MOC)))
    if go_st := item.get("conferencia_st_mva_go"):
        passos.append(_passo("MVA-ST de referência em GO",
                             f"XML {pct(go_st['mva_xml'])}; tabela {pct(go_st['mva_referencia'])}",
                             go_st["mva_estado"], fonte=go_st["fonte_mva"], nota=go_st["limite"]))
        passos.append(_passo("Base da ST pela MVA declarada em GO",
                             f"{moeda(go_st['base_operacao'])} × (1 + {pct(go_st['mva_xml'])}) = {moeda(go_st['base_calculada'])}",
                             go_st["base_estado"], xml=go_st["base_xml"], calculado=go_st["base_calculada"],
                             diferenca=go_st["diferenca_base"], tolerancia=go_st["tolerancia"],
                             fonte=go_st["fonte_base"], nota=go_st["limite"]))
    if go_pmpf := item.get("conferencia_pmpf_go"):
        passos.append(_passo("Base da ST pelo PMPF de GO",
                             f"{go_pmpf['unidades']} unidades × {moeda(go_pmpf['preco'])} = {moeda(go_pmpf['base_calculada'])}",
                             go_pmpf["estado"], xml=go_pmpf["base_xml"], calculado=go_pmpf["base_calculada"],
                             diferenca=go_pmpf["diferenca_base"], tolerancia=go_pmpf["tolerancia"],
                             fonte=go_pmpf["fonte"], nota=go_pmpf["limite"]))
    if leitura := item.get("conferencia_mva_interestadual"):
        passos.append(_passo("MVA em operação interestadual", f"[(1 + MVA original) × (1 − ALQ inter) ÷ (1 − ALQ intra)] − 1",
                             "informativo", nota=leitura["texto"], fonte=leitura["fonte"]))
    pmpf = item.get("conferencia_pmpf") or {}
    if pmpf.get("base_referencia"):
        passos.append(_passo("Base da ST pelo PMPF", (f"{pmpf['unidades']} unidades" if "unidades" in pmpf else f"{pmpf['quantidade_packs']} packs")
                             + f" × {moeda(pmpf['preco'])} (linha {pmpf.get('linha', '?')}) = "
                             f"{moeda(pmpf['base_referencia'])}", pmpf["estado"], xml=pmpf.get("base_xml"),
                             calculado=pmpf.get("base_referencia"), diferenca=pmpf.get("diferenca"),
                             tolerancia=pmpf.get("tolerancia"), fonte=pmpf.get("fonte", MOC)))
    for nome, fcp in (item.get("conferencia_fcp") or {}).items():
        campos = fcp.get("campos", {})
        valores = list(campos.values())
        if fcp.get("estado") in ("verificado", "divergente") and len(valores) >= 3:
            deducao = f" − {moeda(campos['vFCP'])} (FCP próprio)" if _dec(campos.get("vFCP")) else ""
            passos.append(_passo(nome, f"{moeda(valores[0])} × {pct(valores[1])}{deducao} = {moeda(fcp['calculado'])}",
                                 fcp["estado"], xml=valores[2], calculado=fcp.get("calculado"),
                                 diferenca=fcp.get("diferenca"), tolerancia="0.01"))
    retido = item.get("conferencia_st_retido") or {}
    if retido.get("estado") in ("verificado", "divergente"):
        c = retido["campos"]
        deducao = f" − {moeda(c['vFCPSTRet'])} (vFCPSTRet)" if retido.get("leitura") == "deduzindo vFCPSTRet" else ""
        passos.append(_passo("ICMS-ST retido anteriormente", f"{moeda(c['vBCSTRet'])} × {pct(c['pST'])} − "
                             f"{moeda(c['vICMSSubstituto'])} (vICMSSubstituto){deducao} = {moeda(retido['calculado'])}",
                             retido["estado"], xml=c.get("vICMSSTRet"), calculado=retido.get("calculado"),
                             diferenca=retido.get("diferenca"), tolerancia="0.01", fonte=retido.get("fonte", MOC),
                             nota="Valores usados no ressarcimento ou complemento do ICMS-ST (Portaria CAT 42/2018)."))
    credito = item.get("conferencia_credito_simples") or {}
    if credito.get("calculado"):
        passos.append(_passo(f"Crédito do Simples (CSOSN {credito.get('CSOSN')})",
                             f"{moeda(credito['base'])} ({credito.get('base_usada')}) × {pct(credito['pCredSN'])} = "
                             f"{moeda(credito['calculado'])}", credito["estado"], xml=credito.get("vCredICMSSN"),
                             calculado=credito["calculado"], diferenca=credito.get("diferenca"), tolerancia="0.01",
                             fonte=credito.get("fonte", MOC),
                             nota="Só se transfere em compra para comercialização ou industrialização (LC 123/2006, art. 23)."))
    dif = item.get("conferencia_diferimento") or {}
    if dif.get("estado") in ("verificado", "divergente"):
        c = dif["campos"]
        passos.append(_passo("ICMS diferido", f"{moeda(c['vICMSOp'])} × {pct(c['pDif'])} = {moeda(dif['vICMSDif_calculado'])}; "
                             f"devido {moeda(c['vICMSOp'])} − {moeda(c['vICMSDif'])} = {moeda(dif['vICMS_calculado'])}",
                             dif["estado"], xml=c.get("vICMSDif"), calculado=dif.get("vICMSDif_calculado")))
    contribuicoes = item.get("conferencia_pis_cofins") or {}
    for nome in ("PIS", "COFINS"):
        parte = contribuicoes.get(nome) or {}
        if "qBCProd" in parte:
            formula = f"{parte['qBCProd']} × {moeda(parte['vAliqProd'])} = {moeda(parte['calculado'])}"
        elif "vBC" in parte:
            formula = f"{moeda(parte['vBC'])} × {pct(parte['aliquota'])} = {moeda(parte['calculado'])}"
        elif parte.get("estado") in ("verificado", "divergente"):
            formula = f"{parte.get('grupo')} (CST {parte.get('CST')}): sem base nem valor"
        else:
            continue
        observacao = f"Base: {contribuicoes['composicao_base']}." if nome == "PIS" and contribuicoes.get("composicao_base") else ""
        if not contribuicoes.get("cst_igual", True):
            observacao = (observacao + " CST do PIS difere do CST da COFINS.").strip()
        passos.append(_passo(f"{nome} (CST {parte.get('CST')})", formula, parte["estado"], xml=parte.get("valor"),
                             calculado=parte.get("calculado"), diferenca=parte.get("diferenca"),
                             tolerancia=parte.get("tolerancia"), nota=observacao))
    ipi = item.get("conferencia_ipi") or {}
    if ipi.get("calculado"):
        dados_ipi = item.get("ipi") or {}
        formula = (f"{moeda(dados_ipi.get('vBC'))} × {pct(dados_ipi.get('pIPI'))} = {moeda(ipi['calculado'])}"
                   if ipi.get("formula") == "vBC × pIPI" else
                   f"{dados_ipi.get('qUnid')} × {moeda(dados_ipi.get('vUnid'))} = {moeda(ipi['calculado'])}")
        passos.append(_passo(f"IPI (CST {ipi.get('CST')})", formula, ipi["estado"], xml=ipi.get("vIPI"),
                             calculado=ipi["calculado"], diferenca=ipi.get("diferenca"), tolerancia="0.01",
                             nota="Crédito de IPI só para industrial ou equiparado; no comércio o IPI integra o custo."))
    ibs = item.get("conferencia_ibscbs") or {}
    for nome, parcela in (ibs.get("parcelas") or {}).items():
        reducao = (f" (alíquota cheia {pct(parcela['aliquota_cheia'])}, redução {pct(parcela['reducao'])})"
                   if "aliquota_cheia" in parcela else "")
        passos.append(_passo(nome, f"{moeda(ibs['base'])} × {pct(parcela['aliquota'])}{reducao} = {moeda(parcela['calculado'])}",
                             "divergente" if any(d.startswith(nome) for d in ibs.get("divergencias", [])) else "verificado",
                             xml=parcela["xml"], calculado=parcela["calculado"], tolerancia="0.01",
                             diferenca=_dec(parcela["xml"]) - _dec(parcela["calculado"]),
                             fonte=ibs.get("fonte", MOC)))
    return passos


CAMPOS_TOTAIS = (("vProd", "v_prod", "Produtos (indTot=1)"), ("vBC", "base_icms", "Base do ICMS"),
                 ("vICMS", "valor_icms", "ICMS"), ("vST", "icms_st", "ICMS-ST"), ("vIPI", "v_ipi", "IPI"),
                 ("vPIS", "valor_pis", "PIS"), ("vCOFINS", "valor_cofins", "COFINS"),
                 ("vFrete", "v_frete", "Frete"), ("vOutro", "v_outro", "Outras despesas"), ("vDesc", "v_desc", "Desconto"))
PARCELAS_VNF = (("vProd", 1), ("vST", 1), ("vFCPST", 1), ("vFrete", 1), ("vSeg", 1), ("vOutro", 1), ("vII", 1),
                ("vIPI", 1), ("vIPIDevol", 1), ("vServ", 1), ("vDesc", -1))


def _valor_item(item: dict, campo: str):
    """Campo do item; PIS e COFINS vêm dos grupos lidos pelo parser."""
    if campo in ("valor_pis", "valor_cofins"):
        return (item.get(campo.removeprefix("valor_")) or {}).get("valor")
    return item.get(campo)


def passos_nota(itens: list[dict], totais: dict[str, str], tolerancias: Tolerancias = PADRAO) -> list[dict[str, str]]:
    """Soma dos itens contra ICMSTot e recomposição do vNF (MOC W16)."""
    passos = []
    limite = tolerancias.totais_reais
    for total, campo, titulo in CAMPOS_TOTAIS:
        declarado = _dec(totais.get(total))
        if declarado is None:
            continue
        valores = [(_dec(_valor_item(i, campo)) or Decimal(0)) for i in itens
                   if total != "vProd" or i.get("ind_tot") == "1"]
        if not any(valores) and not declarado:
            continue
        soma = sum(valores, Decimal(0))
        diferenca = declarado - soma
        passos.append(_passo(f"Total · {titulo}", " + ".join(moeda(v) for v in valores) + f" = {moeda(soma)}",
                             "verificado" if abs(diferenca) <= limite else "divergente",
                             xml=declarado, calculado=soma, diferenca=diferenca, tolerancia=f"{limite:.2f}"))
    vnf = _dec(totais.get("vNF"))
    if vnf is not None:
        termos, soma = [], Decimal(0)
        for campo, sinal in PARCELAS_VNF:
            numero = _dec(totais.get(campo))
            if numero:
                soma += sinal * numero
                termos.append(("− " if sinal < 0 else "+ ") + f"{moeda(numero)} ({campo})")
        deson = _dec(totais.get("vICMSDeson")) or Decimal(0)
        confere = abs(vnf - soma) <= limite or (deson and abs(vnf - soma + deson) <= limite)
        passos.append(_passo("Total da nota (vNF)", " ".join(termos).removeprefix("+ ") + f" = {moeda(soma)}",
                             "verificado" if confere else "divergente", xml=vnf, calculado=soma,
                             diferenca=vnf - soma, tolerancia=f"{limite:.2f}",
                             nota=f"Desoneração declarada: {moeda(deson)}." if deson else ""))
    return passos


def montar_memoria(itens: list[dict], totais: dict[str, str], tolerancias: Tolerancias = PADRAO) -> dict[str, Any]:
    """Memória de cálculo da revisão: contas por item e da nota, com contagem por estado."""
    por_item = [{"numero": item.get("numero"), "descricao": item.get("descricao"), "passos": passos_item(item, {})}
                for item in itens]
    nota = passos_nota(itens, totais, tolerancias)
    estados = [p["estado"] for grupo in por_item for p in grupo["passos"]] + [p["estado"] for p in nota]
    return {"itens": [i for i in por_item if i["passos"]], "nota": nota,
            "resumo": {estado: estados.count(estado) for estado in ("confere", "diverge", "inconclusivo") if estado in estados}}
