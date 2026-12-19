"""A03: cada evidência da IA é validada sozinha (página, pertinência, dispositivo, excerto, vigência e vínculo com o item)."""
import json

from revisor_fiscal import pesquisa_ia

CERVEJA = {"numero": 1, "descricao": "Cerveja pilsen lata 350 ml", "ncm": "22030000", "cest": "0302100", "cfop": "5405"}
REMEDIO = {"numero": 2, "descricao": "Dipirona 500 mg", "ncm": "30049099", "cest": "1300100", "cfop": "5405"}
NOTEBOOK = {"numero": 3, "descricao": "Notebook 14 pol", "ncm": "84713012", "cfop": "5102", "cst": "40"}
PAGINA_BEBIDAS = "https://legislacao.fazenda.sp.gov.br/Paginas/Portaria-CAT-68-2019-bebidas.aspx"
EXCERTO_BEBIDAS = "Item 3.0 - Cerveja, inclusive chope, classificada na posição 2203 da NCM, CEST 03.021.00."


def _resultado(*itens, emissao="2026-12-10"):
    alertas, achados = [], []
    regras = {1: ("CEST_AUSENTE_ST", "NCM_CEST", "CEST ausente em item com ST."),
              2: ("CEST_AUSENTE_ST", "NCM_CEST", "CEST ausente em item com ST."),
              3: ("CBENEF_SEM_EDICAO", "CBENEF", "Nenhuma edição de cBenef cobre a emissão.")}
    for item in itens:
        codigo, regra, texto = regras[item["numero"]]
        mensagem = f"Item {item['numero']}: {texto}"
        alertas.append(mensagem)
        achados.append({"codigo": codigo, "regra": regra, "item": item["numero"], "severidade": "alerta",
                        "mensagem": mensagem, "fonte": "", "vigencia": ""})
    return {"itens": list(itens), "alertas": alertas, "achados": achados, "emissao": emissao}


def _citacao(url=PAGINA_BEBIDAS, dispositivo="Portaria CAT 68/2019, Anexo, item 3.0", excerto=EXCERTO_BEBIDAS,
             vigencia="2019-08-01"):
    return {"url": url, "dispositivo": dispositivo, "excerto": excerto, "vigencia": vigencia}


def _bruto(*decisoes):
    return json.dumps({"decisoes": [
        {"indice": i, "decisao": d, "justificativa": "Confere com a norma.", "evidencias": ev,
         "citacoes": cit, "dado_faltante": ""} for i, (d, ev, cit) in enumerate(decisoes)]})


def _validar(resultado, bruto, paginas):
    pacote, _ = pesquisa_ia.montar_pacote(resultado, resultado["alertas"])
    return pesquisa_ia.validar(pacote, bruto, [{"url": u} for u in paginas])


def test_citacao_valida_resolve_o_item_ancorado():
    [saida] = _validar(_resultado(CERVEJA), _bruto(("correto", ["xml", "web"], [_citacao()])), [PAGINA_BEBIDAS])
    assert saida["decisao"] == "correto" and saida["fontes"] == [PAGINA_BEBIDAS]


def test_pagina_oficial_impertinente_nao_resolve():
    inss = "https://www.gov.br/inss/pt-br/direitos-e-deveres/aposentadorias"
    cit = _citacao(url=inss, dispositivo="Lei 8.213/1991, art. 48",
                   excerto="A aposentadoria por idade será devida ao segurado que cumprir a carência exigida.")
    saida = _validar(_resultado(CERVEJA, REMEDIO), _bruto(("correto", ["xml", "web"], [cit]), ("correto", ["xml", "web"], [cit])), [inss])
    assert [s["decisao"] for s in saida] == ["inconclusivo", "inconclusivo"]


def test_home_do_dominio_nao_e_dispositivo():
    home = "https://legislacao.fazenda.sp.gov.br"
    [saida] = _validar(_resultado(CERVEJA), _bruto(("correto", ["xml", "web"], [_citacao(url=home)])), [home])
    assert saida["decisao"] == "inconclusivo"


def test_norma_conhecida_impertinente_descartada():
    lc123 = "https://www.planalto.gov.br/ccivil_03/leis/lcp/lcp123.htm"
    cit = _citacao(url=lc123, dispositivo="LC 123/2006, art. 23",
                   excerto="Notebook NCM 8471.30.12: as microempresas optantes não farão jus a créditos relativos.")
    [saida] = _validar(_resultado(NOTEBOOK), _bruto(("correto", ["xml", "web"], [cit])), [lc123])
    assert saida["decisao"] == "inconclusivo"


def test_url_citada_precisa_ter_vindo_da_busca():
    [saida] = _validar(_resultado(CERVEJA), _bruto(("correto", ["xml", "web"], [_citacao()])), [])
    assert saida["decisao"] == "inconclusivo"


def test_pagina_de_um_produto_nao_resolve_outro_no_lote():
    cit = _citacao()
    saida = _validar(_resultado(CERVEJA, REMEDIO, NOTEBOOK),
                     _bruto(("correto", ["xml", "web"], [cit]), ("correto", ["xml", "web"], [cit]), ("correto", ["xml", "web"], [cit])),
                     [PAGINA_BEBIDAS])
    assert [s["decisao"] for s in saida] == ["correto", "inconclusivo", "inconclusivo"]


def test_citacao_exige_dispositivo_excerto_e_vigencia():
    casos = [_citacao(dispositivo=""), _citacao(dispositivo="conforme a portaria"), _citacao(excerto="Cerveja 2203."),
             _citacao(vigencia=""), _citacao(vigencia="data incerta"), _citacao(vigencia="2027-01-01")]
    for cit in casos:
        [saida] = _validar(_resultado(CERVEJA), _bruto(("correto", ["xml", "web"], [cit])), [PAGINA_BEBIDAS])
        assert saida["decisao"] == "inconclusivo", cit


def test_sem_data_de_emissao_nao_presume_vigencia():
    [saida] = _validar(_resultado(CERVEJA, emissao=None), _bruto(("correto", ["xml", "web"], [_citacao()])), [PAGINA_BEBIDAS])
    assert saida["decisao"] == "inconclusivo" and "emissão" in saida["dado_faltante"]


def test_excerto_copiado_do_alerta_nao_e_evidencia():
    resultado = _resultado(CERVEJA)
    cit = _citacao(excerto=resultado["alertas"][0] + " CEST 0302100 posição 2203 da NCM.")
    resultado["achados"][0]["mensagem"] = resultado["alertas"][0] = cit["excerto"]
    [saida] = _validar(resultado, _bruto(("correto", ["xml", "web"], [cit])), [PAGINA_BEBIDAS])
    assert saida["decisao"] == "inconclusivo"


def test_divergente_so_com_o_alerta_do_motor_e_inconclusivo():
    [saida] = _validar(_resultado(CERVEJA), _bruto(("divergente", ["motor", "web"], [])), [])
    assert saida["decisao"] == "inconclusivo"
    [saida] = _validar(_resultado(CERVEJA), _bruto(("divergente", ["xml", "motor"], [])), [])
    assert saida["decisao"] == "inconclusivo"


def test_divergente_com_xml_e_citacao_valida_e_aceito():
    [saida] = _validar(_resultado(CERVEJA), _bruto(("divergente", ["xml", "web"], [_citacao()])), [PAGINA_BEBIDAS])
    assert saida["decisao"] == "divergente"


def test_esquema_pede_citacoes_estruturadas():
    item = pesquisa_ia.ESQUEMA["properties"]["decisoes"]["items"]
    assert "citacoes" in item["required"]
    assert set(item["properties"]["citacoes"]["items"]["required"]) == {"url", "dispositivo", "excerto", "vigencia"}
