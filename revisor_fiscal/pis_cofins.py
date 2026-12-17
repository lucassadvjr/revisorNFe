"""Conferência do PIS e da COFINS destacados por item e orientação do crédito na entrada.

Aritmética (leiaute, MOC grupos Q e S): valor = vBC × alíquota/100 (PISAliq, PISOutr) ou
qBCProd × vAliqProd (PISQtde); PISNT não traz base nem valor; CST do PIS igual ao da COFINS;
soma dos itens contra ICMSTot/vPIS e vCOFINS. A composição da base é apenas descrita (valor do
item, com ou sem a exclusão do ICMS); não se conclui sobre ela.

Crédito na entrada (regra simplificada, Leis 10.637/2002 e 10.833/2003, art. 3º): só no regime
não cumulativo (Lucro Real); aquisição para revenda dá crédito, salvo bens não sujeitos ao
pagamento (§ 2º, II: alíquota zero, isenção, suspensão, monofásicos na revenda); a base exclui o
ICMS destacado (§ 2º, III, incluído pela Lei 14.592/2023); alíquotas de 1,65% e 7,6%.
CST × NCM (mapa-pis-cofins-ncm.json, recorte de supermercado): NCM com alíquota zero (Lei
10.865/2004, art. 28, III; Lei 10.925/2004, art. 1º) não deveria vir tributado (CST 01 a 03); NCM de
incidência concentrada (Lei 10.147/2000; Lei 13.097/2015) espera CST 02 do fabricante ou importador
e 04 (ou 06) na revenda. Itens condicionais (tipo de leite ou queijo, Ex TIPI) viram conferência, não
divergência. Pendências: autopeças, combustíveis e demais regimes fora do recorte; CST 02 a confirmar
com o contador; insumo e ativo têm regras próprias. PIS e COFINS
são substituídos pela CBS a partir de 2027 (EC 132/2023).
"""
import json
import re
import unicodedata
from pathlib import Path
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from .memoria_calculo import moeda
from .models import Item, Nota
from .prova import prova

CAMINHO_MAPA_NCM = Path(__file__).resolve().parents[1] / "mapa-pis-cofins-ncm.json"

MOC = "https://www.confaz.fazenda.gov.br/legislacao/arquivo-manuais/moc7-anexo-i-leiaute-e-rv.pdf"
LEI_CREDITO = "https://www.planalto.gov.br/ccivil_03/leis/2002/l10637.htm"
CENTAVO = Decimal("0.01")
_NUMERO = re.compile(r"[0-9]{1,13}(?:\.[0-9]{1,4})?")
CST_TRIBUTADO = frozenset({"01", "02", "03"})
CST_SEM_CREDITO = {"04": "monofásica, revenda a alíquota zero", "05": "substituição tributária",
                   "06": "alíquota zero", "07": "isenta", "08": "sem incidência", "09": "suspensão"}
GRUPO_POR_CST = {**dict.fromkeys(CST_SEM_CREDITO, "NT"), "01": "Aliq", "02": "Aliq", "03": "Qtde"}
ALIQUOTAS_CREDITO = {"PIS": Decimal("1.65"), "COFINS": Decimal("7.6")}


def _dec(valor: str | None) -> Decimal | None:
    return Decimal(valor) if valor is not None and _NUMERO.fullmatch(valor) else None


def _conferir(nome: str, campos: dict[str, str]) -> dict[str, object]:
    if not campos:
        return {"estado": "inconclusivo", "motivo": f"Grupo {nome} ausente no item."}
    cst, grupo = campos.get("CST", ""), campos.get("grupo", "")
    base = {"grupo": grupo, "CST": cst}
    if cst in CST_SEM_CREDITO:
        base["tratamento_declarado"] = CST_SEM_CREDITO[cst]
    valor = _dec(campos.get("valor"))
    esperado = GRUPO_POR_CST.get(cst)
    if esperado and grupo != nome + esperado:
        return {**base, "estado": "divergente", "tipo_verificacao": "estrutural",
                "motivo": f"CST {cst} pede o grupo {nome}{esperado}, mas o XML traz {grupo or 'nenhum'}."}
    if grupo == nome + "NT":
        base["tipo_verificacao"] = "estrutural"
        if any(chave in campos for chave in ("vBC", "aliquota", "valor", "qBCProd", "vAliqProd")):
            return {**base, "estado": "divergente", "motivo": f"{nome}NT não deve trazer base nem valor."}
        return {**base, "estado": "verificado", "calculado": "0.00",
                "motivo": "Grupo sem base nem valor. O fundamento do tratamento depende da avaliação jurídica."}
    base["tipo_verificacao"] = "matemática"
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
    regra = regra_ncm(item.get("ncm"))
    if regra and cst in CST_TRIBUTADO and cst not in CST_ESPERADO[regra["tratamento"]]:
        tipo = "alíquota zero" if regra["tratamento"] == "aliquota_zero" else "incidência concentrada"
        ressalva = f" se {regra['condicao']}" if regra.get("condicao") else ""
        return {"texto": prefixo + f"crédito duvidoso: o NCM tem {tipo}{ressalva} ({regra['norma']}), mas veio tributado "
                f"no CST {cst}. Não aproveite o crédito antes de confirmar com o fornecedor e o contador.", "fonte": regra["fonte"]}
    produto = _dec(item.get("v_prod"))
    if produto is None:
        return {"texto": prefixo + "crédito na revenda (art. 3º, I), base sem o ICMS destacado (art. 3º, § 2º, III)."}
    base = produto + sum((_dec(item.get(c)) or Decimal(0) for c in ("v_frete", "v_seg", "v_outro")), Decimal(0))
    base -= (_dec(item.get("v_desc")) or Decimal(0)) + (_dec(item.get("valor_icms")) or Decimal(0))
    valores = {nome: (base * aliquota / 100).quantize(CENTAVO, rounding=ROUND_HALF_UP)
               for nome, aliquota in ALIQUOTAS_CREDITO.items()}
    texto = (prefixo + f"crédito na revenda estimado em PIS {moeda(valores['PIS'])} e COFINS {moeda(valores['COFINS'])} "
             f"(1,65% e 7,6% sobre {moeda(base)}, valor do item sem o ICMS; Leis 10.637/2002 e 10.833/2003, art. 3º, I e § 2º, III). "
             "O NCM não consta do mapa local de alíquota zero e incidência concentrada.")
    return {"texto": texto, "base": f"{base:.2f}", "pis": f"{valores['PIS']:.2f}",
            "cofins": f"{valores['COFINS']:.2f}", "fonte": LEI_CREDITO}


def _carregar_mapa_ncm() -> dict:
    """Carrega o mapa versionado de NCM com alíquota zero ou incidência concentrada."""
    dados = json.loads(CAMINHO_MAPA_NCM.read_text(encoding="utf-8"))
    tratamentos = {"aliquota_zero", "monofasico", "monofasico_ou_zero"}
    if dados.get("versao") != 1 or not dados.get("regras") or any(
            r.get("tratamento") not in tratamentos or not str(r.get("fonte", "")).startswith("https://")
            or not r.get("prefixos") for r in dados["regras"]):
        raise ValueError("Mapa de PIS/COFINS por NCM ausente ou inválido.")
    return dados


MAPA_NCM = _carregar_mapa_ncm()
FIM_VIGENCIA = date.fromisoformat(MAPA_NCM["vigencia_legal_fim"])
# Transferência entre estabelecimentos do mesmo titular não é receita: PIS/COFINS não incide (Lei 10.637/2002 e
# Lei 10.833/2003, art. 1º). Pendente: confirmar com o contador o crédito na transferência de mercadoria para revenda.
CFOP_TRANSFERENCIA = frozenset({"151", "152", "408", "409"})
FONTE_RECEITA = "https://www.planalto.gov.br/ccivil_03/leis/2003/l10.833.htm"
# Bebidas frias (Lei 13.097/2015): indústria e importador tributam (art. 25, com redução na venda ao varejista);
# a alíquota zero do art. 28 é só da receita do varejista e não vale para quem industrializa (§ 1º, I).
CFOP_VENDA_INDUSTRIA = frozenset({"101", "401"})
CST_ESPERADO = {"aliquota_zero": ("06",), "monofasico": ("02", "04"), "monofasico_ou_zero": ("02", "04", "06")}


def regra_ncm(ncm: str | None) -> dict | None:
    """Regra do mapa para o NCM; vale o prefixo mais longo, e exclusões anulam a regra."""
    if not ncm or not re.fullmatch(r"[0-9]{8}", ncm):
        return None
    melhor, tamanho = None, 0
    for regra in MAPA_NCM["regras"]:
        if ncm in regra.get("exclusoes", ()):
            continue
        for prefixo in regra["prefixos"]:
            if ncm.startswith(prefixo) and len(prefixo) > tamanho:
                melhor, tamanho = regra, len(prefixo)
    return melhor


def _normalizar(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().upper()


def _condicao_pela_descricao(regra: dict, descricao: str, csts: dict) -> str | None:
    """Motivo quando a descrição resolve a condição da regra (confirma com CST zero; fora com CST tributado)."""
    texto, declarados = _normalizar(descricao), [c for c in csts.values() if c]
    confirma = bool(regra.get("confirma")) and re.search(regra["confirma"], texto)
    if confirma and declarados and all(c == "06" for c in declarados):
        return f"A descrição atende à condição do {regra['norma']} e o CST é 06 (alíquota zero)."
    fora = (regra.get("fora") and re.search(regra["fora"], texto)) or (regra.get("excecao_estreita") and not confirma)
    if fora and declarados and all(c in CST_TRIBUTADO for c in declarados):
        return f"A descrição não indica produto da condição do {regra['norma']}: a tributação é a esperada."
    return None


def conferir_cst_ncm(item: Item, emissao: date | None, crt: str | None) -> dict[str, object] | None:
    """Compara o CST do PIS/COFINS com o tratamento do NCM no mapa. None sem grupo de PIS/COFINS.

    Inclui ``prova`` (revisor_fiscal/prova.py): transferência pelo CFOP é comprovada pela nota; condição lida nas
    palavras da descrição (inclusive a decisão do iogurte) é presumida.
    """
    resultado = _conferir_cst_ncm(item, emissao, crt)
    if resultado is not None:
        resultado["prova"] = _prova_cst_ncm(resultado)
    return resultado


def _prova_cst_ncm(r: dict) -> dict[str, str] | None:
    estado, motivo = r.get("estado"), str(r.get("motivo", ""))
    if estado == "verificado" and "transferência" in motivo:
        return prova("comprovado_nota", "CFOP de transferência entre estabelecimentos")
    if estado == "verificado" and "descrição" in motivo:
        return prova("presumido", f"condição do {r.get('norma', 'mapa')} pelas palavras da descrição")
    if estado == "verificado":
        return prova("comprovado_norma", f"NCM no {r.get('norma') or 'mapa'} sem condição pendente")
    if estado == "inconclusivo":
        return prova("hipotese", f"condição do {r.get('norma', 'mapa')} não verificada")
    if estado == "divergente":
        return prova("refutado", f"CST incompatível com o tratamento do NCM ({r.get('norma', 'mapa')})")
    return None


def _conferir_cst_ncm(item: Item, emissao: date | None, crt: str | None) -> dict[str, object] | None:
    csts = {"PIS": item.pis.get("CST"), "COFINS": item.cofins.get("CST")}
    cst = csts["PIS"] or csts["COFINS"]
    if not cst:
        return None
    if crt in ("1", "4"):
        return {"estado": "fora do recorte", "motivo": "emitente do Simples Nacional", "cst": cst}
    if emissao and emissao > FIM_VIGENCIA:
        return {"estado": "fora do recorte", "motivo": MAPA_NCM["nota_fim"], "cst": cst}
    if item.cfop[1:] in CFOP_TRANSFERENCIA and not any(c in CST_TRIBUTADO for c in csts.values() if c):
        return {"estado": "verificado", "cst": cst, "csts_declarados": csts, "fonte": FONTE_RECEITA,
                "motivo": "Na transferência entre estabelecimentos não há receita: PIS/COFINS não incide "
                          "(Lei 10.637/2002 e Lei 10.833/2003, art. 1º)."}
    regra = regra_ncm(item.ncm)
    if regra and regra["id"] == "L13097_14" and item.cfop[1:] in CFOP_VENDA_INDUSTRIA:
        base = {"cst": cst, "csts_declarados": csts, "tratamento": "bebida_fria_industria",
                "norma": "Lei 13.097/2015, arts. 25 e 28", "descricao": regra["descricao"], "fonte": regra["fonte"],
                "condicao": None, "esperado": ["01", "02"]}
        if all(c in ("01", "02") for c in csts.values() if c):
            return {**base, "estado": "verificado"}
        if any(c in ("04", "06", "07") for c in csts.values() if c):
            return {**base, "estado": "divergente", "cst": next(c for c in csts.values() if c in ("04", "06", "07"))}
    if (regra and regra["id"] == "L13097_14" and item.cfop[1:] not in CFOP_TRANSFERENCIA
            and all(c in ("01", "02") for c in csts.values() if c)):
        return {"estado": "verificado", "cst": cst, "csts_declarados": csts, "tratamento": "bebida_fria_tributada",
                "norma": "Lei 13.097/2015, arts. 14, 25 e 28", "descricao": regra["descricao"], "fonte": regra["fonte"],
                "motivo": "Bebida fria tributada pelo fornecedor: indústria, importador e atacadista tributam; só a "
                          "receita do varejista tem alíquota zero (art. 28)."}
    if regra and regra.get("condicao"):
        lida = _condicao_pela_descricao(regra, item.descricao, csts)
        if lida:
            return {"estado": "verificado", "cst": cst, "csts_declarados": csts, "tratamento": regra["tratamento"],
                    "norma": regra["norma"], "descricao": regra["descricao"], "fonte": regra["fonte"], "motivo": lida}
    if regra is None:
        estado = "sem correspondência no recorte"
        return {"estado": estado, "cst": cst, "motivo": (
            f"CST {cst} sem norma de alíquota zero ou incidência concentrada no mapa local; confirme o fundamento com o fornecedor."
            if cst in CST_SEM_CREDITO else "NCM fora do mapa de alíquota zero e incidência concentrada.")}
    edicao = regra
    if inicio := regra.get("vigencia_inicio"):
        if emissao is None or emissao < date.fromisoformat(inicio):
            return {"estado": "fora do recorte", "cst": cst, "csts_declarados": csts,
                    "motivo": "Data de emissão ausente ou anterior ao início da regra no mapa local.",
                    "fonte": regra["fonte"], "vigencia_inicio": inicio}
        anterior = regra.get("edicao_anterior")
        if anterior and emissao <= date.fromisoformat(anterior["fim"]):
            edicao = anterior
    esperado = CST_ESPERADO[regra["tratamento"]]
    tributacao_incompativel = [(nome, codigo) for nome, codigo in csts.items()
                               if codigo in CST_TRIBUTADO and codigo not in esperado]
    resultado = {"cst": cst, "csts_declarados": csts, "tratamento": regra["tratamento"],
                 "norma": edicao["norma"], "descricao": regra["descricao"], "fonte": edicao["fonte"],
                 "condicao": regra.get("condicao"), "esperado": list(esperado)}
    if tributacao_incompativel:
        resultado["cst"] = tributacao_incompativel[0][1]
        resultado["contribuicoes_tributadas"] = [nome for nome, _ in tributacao_incompativel]
        resultado["estado"] = "inconclusivo" if regra.get("condicao") else "divergente"
    elif regra.get("condicao"):
        resultado["estado"] = "inconclusivo"
    elif not all(codigo in esperado for codigo in csts.values()):
        resultado.update(estado="inconclusivo", motivo="Confira ausências, CST diferente do esperado no mapa ou outro fundamento legal.")
    else:
        resultado["estado"] = "verificado"
    return resultado


def alertas_cst_ncm(item: Item, conferencia: dict[str, object] | None) -> list[str]:
    """Mensagens de divergência entre o CST de PIS/COFINS e o tratamento previsto para o NCM."""
    if not conferencia or conferencia["estado"] not in ("divergente", "inconclusivo"):
        return []
    cst, norma, descricao = conferencia["cst"], conferencia["norma"], conferencia["descricao"]
    if conferencia["estado"] == "inconclusivo":
        if not conferencia["condicao"]:
            return []
        if not conferencia.get("contribuicoes_tributadas"):
            return [f"PIS/COFINS: NCM {item.ncm} pode ter alíquota zero ou incidência concentrada ({norma}: {descricao}). "
                    f"Confira: {conferencia['condicao']}."]
        return [f"PIS/COFINS: NCM {item.ncm} pode ter alíquota zero ou incidência concentrada ({norma}: {descricao}), "
                f"mas o item veio tributado no CST {cst}. Confira: {conferencia['condicao']}."]
    if conferencia["tratamento"] == "bebida_fria_industria":
        return [f"PIS/COFINS: NCM {item.ncm} é bebida fria vendida pela indústria (CFOP {item.cfop}) no CST {cst}. "
                "A alíquota zero do art. 28 da Lei 13.097/2015 vale só para a receita do varejista e não para quem "
                "industrializa (§ 1º, I); a indústria tributa (art. 25, com redução na venda ao varejista: CST 01 ou 02). "
                "Confirme com o fornecedor; o crédito da loja depende do tributo efetivamente devido."]
    if conferencia["tratamento"] == "aliquota_zero":
        return [f"PIS/COFINS: NCM {item.ncm} tem alíquota zero ({norma}: {descricao}), mas o item veio tributado "
                f"no CST {cst}. Confirme com o fornecedor; sem contribuição devida, a loja não toma crédito."]
    return [f"PIS/COFINS: NCM {item.ncm} está na incidência concentrada ({norma}: {descricao}), mas o item veio "
            f"no CST {cst}. O esperado é CST 02 do fabricante ou importador e 04 na revenda; confirme com o fornecedor."]
