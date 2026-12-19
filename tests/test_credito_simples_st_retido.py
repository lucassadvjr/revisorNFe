"""Crédito do Simples (vCredICMSSN × pCredSN) e ICMS-ST retido anteriormente (CST 60 / CSOSN 500)."""
from dataclasses import replace
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest

from revisor_fiscal.cadastro import Contexto
from revisor_fiscal.credito_simples import alertas_credito_simples, conferir_credito_simples
from revisor_fiscal.entrada import _credito
from revisor_fiscal.models import Item, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar
from revisor_fiscal.st_retido import alertas_st_retido, conferir_st_retido

SINTETICOS = Path(__file__).parent / "fixtures" / "xml_sinteticos"
HOJE = date(2026, 12, 13)


def _item(**campos) -> Item:
    return replace(Item(1, "ITEM", "07108000", None, None, None, None, "5102", v_prod="100.00"), **campos)


@pytest.mark.parametrize("valor, base", [("2.56", "vProd"), ("2.69", "valor da operação")])
def test_credito_confere_com_vprod_ou_com_o_valor_da_operacao(valor, base):
    item = _item(csosn="101", percentual_credito="2.56", credito_simples=valor, v_frete="5.00")
    conferencia = conferir_credito_simples(item)
    assert conferencia["estado"] == "verificado" and conferencia["base_usada"] == base
    assert alertas_credito_simples(conferencia) == []


def test_credito_que_nao_fecha_vira_alerta_com_as_duas_contas():
    item = _item(csosn="101", percentual_credito="2.56", credito_simples="3.00", v_desc="10.00")
    conferencia = conferir_credito_simples(item)
    assert conferencia["estado"] == "divergente"
    assert conferencia["calculos"] == {"vProd": "2.56", "valor da operação": "2.30"}
    (alerta,) = alertas_credito_simples(conferencia)
    assert codigo_de(alerta) == "CREDITO_SIMPLES_DIVERGE"
    assert "R$ 2.56 sobre vProd" in alerta and "R$ 2.30 sobre valor da operação" in alerta


def test_percentual_acima_do_teto_do_simples():
    conferencia = conferir_credito_simples(_item(csosn="101", percentual_credito="7.00", credito_simples="7.00"))
    assert conferencia["estado"] == "divergente"
    assert [codigo_de(a) for a in alertas_credito_simples(conferencia)] == ["CREDITO_SIMPLES_PERCENTUAL"]


def test_credito_sem_valor_avisa_e_sem_campos_nao_se_aplica():
    parcial = conferir_credito_simples(_item(csosn="201", percentual_credito="2.00"))
    assert parcial["estado"] == "incompleto" and "vCredICMSSN" in parcial["motivo"]
    assert [codigo_de(a) for a in alertas_credito_simples(parcial)] == ["CREDITO_SIMPLES_INCOMPLETO"]
    assert conferir_credito_simples(_item(csosn="102")) is None
    assert conferir_credito_simples(_item(cst="00", percentual_credito="2.00")) is None


def test_csosn_sem_direito_a_credito_com_campos_de_credito():
    conferencia = conferir_credito_simples(_item(csosn="102", percentual_credito="2.00", credito_simples="2.00"))
    assert [codigo_de(a) for a in alertas_credito_simples(conferencia)] == ["CREDITO_SIMPLES_CSOSN"]


def test_entrada_nao_chama_de_permitido_o_credito_que_diverge():
    item = {"csosn": "101", "credito_simples": "3.00", "percentual_credito": "2.56",
            "conferencia_credito_simples": {"estado": "divergente", "motivos": ["vCredICMSSN R$ 3.00 difere."]}}
    texto = _credito(item, "revenda", "lucro_real")
    assert texto.startswith("Crédito do Simples a confirmar") and "permitido" not in texto
    item["conferencia_credito_simples"] = {"estado": "verificado", "motivos": []}
    assert _credito(item, "revenda", "lucro_real").startswith("Crédito do Simples permitido")


def _retido(**campos) -> Item:
    padrao = {"cst": "60", "grupo_icms": "ICMS60", "base_st_retido": "120.00", "aliquota_st_retido": "20.00",
              "icms_substituto": "12.00", "icms_st_retido": "12.00"}
    return _item(**(padrao | campos))


def test_st_retido_confere():
    conferencia = conferir_st_retido(_retido())
    assert conferencia["estado"] == "verificado" and conferencia["calculado"] == "12.00"


def test_st_retido_aceita_pst_com_fcp_deduzindo_o_fcp_retido():
    conferencia = conferir_st_retido(_retido(icms_st_retido="9.60", fcp={"vFCPSTRet": "2.40"}))
    assert conferencia["estado"] == "verificado" and conferencia["leitura"] == "deduzindo vFCPSTRet"


def test_st_retido_divergente_vira_alerta():
    conferencia = conferir_st_retido(_retido(icms_st_retido="24.00"))
    assert conferencia["estado"] == "divergente"
    (alerta,) = alertas_st_retido(conferencia)
    assert codigo_de(alerta) == "ST_RETIDO_DIVERGE" and "Portaria CAT 42/2018" in alerta


def test_st_retido_sem_substituto_fica_sem_dados_e_fora_de_cst60_nao_se_aplica():
    parcial = conferir_st_retido(_retido(icms_substituto=None))
    assert parcial["estado"] == "sem dados" and parcial["ausentes"] == ["vICMSSubstituto"]
    assert alertas_st_retido(parcial) == []
    assert conferir_st_retido(_item(cst="60", grupo_icms="ICMS60")) is None
    assert conferir_st_retido(_retido(cst="10", grupo_icms="ICMS10")) is None


def _xml(arquivo: str, antigo: str, novo: str):
    texto = (SINTETICOS / arquivo).read_text(encoding="utf-8")
    assert antigo in texto
    return ler_nfe(BytesIO(texto.replace(antigo, novo).encode()))


def test_motor_le_e_confere_o_credito_do_simples_no_xml():
    nota = _xml("csosn_101.xml", "<vICMS>18.00</vICMS></ICMSSN101>",
                "<pCredSN>2.56</pCredSN><vCredICMSSN>3.00</vCredICMSSN></ICMSSN101>")
    resultado = revisar(nota, Regime.SIMPLES_NACIONAL, Regime.LUCRO_REAL, hoje=HOJE)
    item = resultado.itens[0]
    assert item["cobertura"]["Crédito do Simples (cálculo)"] == "divergente"
    assert "CREDITO_SIMPLES_DIVERGE" in [codigo_de(a) for a in resultado.alertas]


def test_motor_le_vicmssubstituto_e_confere_o_st_retido_no_xml():
    nota = _xml("cst_60.xml", "<vICMS>18.00</vICMS></ICMS60>",
                "<vBCSTRet>120.00</vBCSTRet><pST>20.00</pST><vICMSSubstituto>12.00</vICMSSubstituto>"
                "<vICMSSTRet>12.00</vICMSSTRet></ICMS60>")
    assert nota.itens[0].icms_substituto == "12.00"
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, hoje=HOJE)
    item = resultado.itens[0]
    assert item["conferencia_st_retido"]["estado"] == "verificado"
    assert item["cobertura"]["ICMS-ST retido anteriormente"] == "verificado"
    assert not [a for a in resultado.alertas if codigo_de(a) == "ST_RETIDO_DIVERGE"]


def test_memoria_de_calculo_mostra_as_duas_contas():
    from revisor_fiscal.memoria_calculo import passos_item
    from revisor_fiscal.reviewer import _Trabalho, _conferir_st_e_valores, _conferir_tributos_do_item
    item = _retido(csosn=None, icms_st_retido="24.00")
    simples = _item(csosn="101", percentual_credito="2.56", credito_simples="2.56")
    nota = ler_nfe(SINTETICOS / "cst_60.xml")
    titulos = []
    for alvo in (item, simples):
        t = _Trabalho(alvo, {"cobertura": {}}, [], [], None)
        _conferir_tributos_do_item(nota, alvo, t)
        _conferir_st_e_valores(nota, alvo, t, Contexto())
        titulos += [(p["titulo"], p["estado"], p.get("calculado")) for p in passos_item(t.dados, {})]
    assert ("ICMS-ST retido anteriormente", "diverge", "R$ 12,00") in titulos
    assert ("Crédito do Simples (CSOSN 101)", "confere", "R$ 2,56") in titulos


def test_parecer_trata_as_duas_contas_como_mecanicas():
    from revisor_fiscal.fundamentos_deterministicos import contexto_interpretativo, gerar_fundamentos
    nota = _xml("cst_60.xml", "<vICMS>18.00</vICMS></ICMS60>",
                "<vBCSTRet>120.00</vBCSTRet><pST>20.00</pST><vICMSSubstituto>12.00</vICMSSubstituto>"
                "<vICMSSTRet>24.00</vICMSSTRet></ICMS60>")
    dados = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, hoje=HOJE).para_saida(nota)
    texto = gerar_fundamentos(dados)
    assert "ICMS-ST retido anteriormente (divergente)" in texto and "calculado R$ 12.00" in texto
    assert not [a for a in contexto_interpretativo(dados)["alertas"] if codigo_de(a) == "ST_RETIDO_DIVERGE"]


def test_sem_dados_e_informativo_no_parecer_e_na_conclusao():
    from revisor_fiscal.conclusao import lacunas
    from revisor_fiscal.fundamentos_deterministicos import gerar_fundamentos
    nota = _xml("cst_60.xml", "<vICMS>18.00</vICMS></ICMS60>", "<vICMSSTRet>12.00</vICMSSTRet></ICMS60>")
    dados = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, hoje=HOJE).para_saida(nota)
    texto = gerar_fundamentos(dados)
    trecho = texto[texto.index("ICMS-ST retido anteriormente (sem dados)"):].split("\nItem ")[0]
    assert "informativo" in trecho and "Falta dado para concluir" not in trecho
    relevantes, informativos = lacunas(dados)
    assert {"item": 1, "campo": "conferencia_st_retido", "estado": "sem dados"} in informativos
    assert not [r for r in relevantes if r["campo"] == "conferencia_st_retido"]


class _GeminiFalso:
    """Simula o Gemini com Google Search: guarda o pedido e devolve a decisão pedida."""
    provedor, modelo = "gemini", "falso"

    def __init__(self, decisao, paginas):
        self.decisao, self.paginas, self.pedidos = decisao, paginas, []

    def pesquisar_estruturado(self, sistema, usuario, esquema):
        import json
        self.pedidos.append(json.loads(usuario))
        n = len(self.pedidos[-1]["alertas"])
        citacao = {"url": self.paginas[0], "dispositivo": "MOC da NF-e, Anexo I, item N27d (NT 2016.002)",
                   "excerto": "vICMSSTRet: valor do ICMS-ST retido = vBCSTRet × pST − vICMSSubstituto.",
                   "vigencia": "2016-10-01"}
        return json.dumps({"decisoes": [{"indice": i, "decisao": self.decisao, "justificativa": "Norma oficial consultada.",
                                         "evidencias": ["web", "xml"], "citacoes": [citacao], "dado_faltante": ""}
                                        for i in range(n)]}), \
            [{"url": url} for url in self.paginas]

    def completar(self, *args):
        raise AssertionError("com busca disponível, não usa a geração sem busca")


def _dados_divergentes():
    nota = _xml("cst_60.xml", "<vICMS>18.00</vICMS></ICMS60>",
                "<vBCSTRet>120.00</vBCSTRet><pST>20.00</pST><vICMSSubstituto>12.00</vICMSSubstituto>"
                "<vICMSSTRet>24.00</vICMSSTRet></ICMS60>")
    # O painel acrescenta a data de emissão aos dados antes da pesquisa (A03 confere a vigência da norma citada).
    return dict(revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, hoje=HOJE).para_saida(nota), emissao=nota.emissao.isoformat())


def test_gemini_recebe_o_criterio_legal_e_os_campos_da_conta():
    from revisor_fiscal import pesquisa_ia
    dados = _dados_divergentes()
    alerta = next(a for a in dados["alertas"] if codigo_de(a) == "ST_RETIDO_DIVERGE")
    gemini = _GeminiFalso("divergente", ["https://www.nfe.fazenda.gov.br/portal/listaConteudo.aspx"])
    saida = pesquisa_ia.pesquisar(gemini, dados, [alerta])
    (enviado,) = gemini.pedidos[0]["alertas"]
    assert "vBCSTRet × pST − vICMSSubstituto" in enviado["pergunta"]
    xml = next(e for e in enviado["evidencias"] if e["id"] == "xml")["texto"]
    assert '"icms_substituto": "12.00"' in xml and '"base_st_retido": "120.00"' in xml
    assert [d["decisao"] for d in saida["decididas"]] == ["divergente"]


def test_gemini_so_confirma_com_pagina_oficial_da_busca():
    from revisor_fiscal import pesquisa_ia
    dados = _dados_divergentes()
    alerta = next(a for a in dados["alertas"] if codigo_de(a) == "ST_RETIDO_DIVERGE")
    sem_oficial = pesquisa_ia.pesquisar(_GeminiFalso("correto", ["https://blog.com.br/st"]), dados, [alerta])
    assert sem_oficial["decididas"] == [] and len(sem_oficial["inconclusivas"]) == 1
    oficial = pesquisa_ia.pesquisar(_GeminiFalso("correto", ["https://www.confaz.fazenda.gov.br/moc"]), dados, [alerta])
    assert oficial["decididas"][0]["decisao"] == "correto" and "confaz.fazenda.gov.br" in oficial["decididas"][0]["resposta"]


def test_alertas_do_simples_tambem_vao_para_a_pesquisa():
    from revisor_fiscal.pesquisa_ia import pesquisavel
    assert pesquisavel("Item 1: Crédito do Simples: vCredICMSSN R$ 3.00 difere de pCredSN 2.56% × base (x).")
    assert pesquisavel("Item 1: Crédito do Simples: pCredSN 7.00% acima do maior percentual de ICMS possível.")
    assert not pesquisavel("Fatura: vLiq R$ 1.00 difere de vOrig R$ 2.00 − vDesc R$ 0.00.")


@pytest.mark.parametrize("vicmsst, estado", [("7.20", "verificado"), ("19.00", "verificado"), ("6.00", "divergente"), ("26.00", "divergente")])
def test_st_do_simples_respeita_os_limites_do_imposto_proprio(vicmsst, estado):
    from revisor_fiscal.icms import conferir_st_simples
    # vBCST 140 × 18% = 25,20; próprio implícito = 25,20 − vICMSST; teto = 100 × 18% = 18,00.
    item = _item(csosn="201", base_icms_st="140.00", aliquota_st="18.00", icms_st=vicmsst)
    conferencia = conferir_st_simples(item)
    assert conferencia["estado"] == estado and conferencia["teto_proprio"] == "18.00"
    assert conferir_st_simples(_item(csosn="102", base_icms_st="140.00", aliquota_st="18.00", icms_st="6.00")) is None


def test_st_do_simples_no_motor_e_na_pesquisa_do_gemini():
    from revisor_fiscal.pesquisa_ia import montar_pacote
    nota = _xml("csosn_201.xml", "</ICMSSN201>",
                "<modBCST>4</modBCST><vBCST>140.00</vBCST><pICMSST>18.00</pICMSST><vICMSST>30.00</vICMSST></ICMSSN201>")
    dados = revisar(nota, Regime.SIMPLES_NACIONAL, Regime.LUCRO_REAL, hoje=HOJE).para_saida(nota)
    assert dados["itens"][0]["cobertura"]["ICMS-ST do Simples (limites)"] == "divergente"
    alerta = next(a for a in dados["alertas"] if codigo_de(a) == "ST_SIMPLES_LIMITE")
    (pacote,), fora = montar_pacote(dados, [alerta])
    assert fora == [] and "optante do Simples substituto" in pacote["pergunta"]


def test_csosn_com_credito_sem_os_campos_e_incompleto():
    """C24 da matriz de cruzamentos: CSOSN 101/201 exigem pCredSN e vCredICMSSN; ausência não é silêncio."""
    item = Item(numero=1, descricao="P", ncm="22021000", cest=None, cst=None, csosn="101", cbenef=None,
                cfop="5102", grupo_icms="ICMSSN101", v_prod="100.00")
    conferencia = conferir_credito_simples(item)
    assert conferencia is not None and conferencia["estado"] == "incompleto"
    assert any("pCredSN" in a for a in alertas_credito_simples(conferencia))
    assert conferir_credito_simples(replace(item, csosn="900", grupo_icms="ICMSSN900")) is None
