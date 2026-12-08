"""GTIN, embalagem, fator de conversão e custo por unidade para a entrada."""
from datetime import date

import pytest

from revisor_fiscal.embalagem import analisar_embalagem, conferir_gtin, gtin_valido, ler_embalagem, observacoes_gtin
from revisor_fiscal.entrada import orientar_entrada
from revisor_fiscal.models import Item, Nota, Regime
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar


@pytest.mark.parametrize("codigo,valido", [
    ("7894904571956", True), ("17894904571953", True), ("14895229150222", True), ("96385074", True),
    ("036000291452", True), ("7894904571957", False), ("789490457195", False), ("SEM GTIN", False), ("", False),
    ("78949045719AB", False),
])
def test_digito_verificador_gs1(codigo, valido):
    assert gtin_valido(codigo) is valido


def test_alerta_so_para_gtin_invalido():
    assert conferir_gtin("SEM GTIN", "7894904571956") == []
    alertas = conferir_gtin("7894904571957", "SEM GTIN")
    assert [codigo_de(a) for a in alertas] == ["GTIN_INVALIDO"] and "cEAN 7894904571957" in alertas[0]


@pytest.mark.parametrize("gtin,trib,trecho", [
    ("17894904571953", "7894904571956", "contém o da unidade 7894904571956"),
    ("14895229150222", "14895229150222", "é GTIN-14"),
    ("7894904571956", "7894904571956", "GTIN 7894904571956."),
    ("17894904571953", "7908298009077", "não derivam"),
    ("SEM GTIN", "SEM GTIN", "código do fornecedor (A1)"),
    ("7894904571957", "7894904571956", None),
])
def test_observacoes_do_par_de_gtin(gtin, trib, trecho):
    linhas = observacoes_gtin(gtin, trib, "A1")
    assert (trecho in " ".join(linhas)) if trecho else linhas == []


@pytest.mark.parametrize("descricao,unidades,conteudo", [
    ("MARG DORIANA CS 12X500G", 12, "500G"), ("AGUA 6 X 1,5L", 6, "1,5L"), ("CX C/12", 12, None),
    ("CAIXA COM 24 UN", 24, None), ("FD/6", 6, None), ("TAMPA 1/2 POL", None, None),
    ("ALHO 200G CAIXA COM", None, None), ("CX 12KG", None, None), ("LEITE 1L", None, None),
])
def test_embalagem_lida_da_descricao(descricao, unidades, conteudo):
    achado = ler_embalagem(descricao)
    assert (achado or {}).get("unidades") == unidades and (achado or {}).get("conteudo") == conteudo


def _item(**campos):
    base = {"descricao": "MARG DORIANA CS 12X500G", "q_com": "1.0000", "u_com": "CX", "q_trib": "6.0000",
            "u_trib": "KG", "v_prod": "90.18"}
    return {**base, **campos}


def test_fator_pela_descricao_confere_com_o_peso_e_custo_por_unidade():
    resultado = analisar_embalagem(_item())
    texto = " ".join(resultado["linhas"])
    assert resultado["fator"] == "12" and resultado["origem_fator"] == "descrição"
    assert "Conteúdo confere: 1 CX × 12 × 500G = 6 KG" in texto
    assert (resultado["custo_total"], resultado["custo_comercial"], resultado["custo_unidade"]) == ("90.18", "90.18", "7.52")


def test_conteudo_que_nao_confere():
    texto = " ".join(analisar_embalagem(_item(q_trib="5.0000"))["linhas"])
    assert "Conteúdo não confere" in texto and "6 KG, mas o XML traz 5 KG" in texto


def test_fator_do_xml_tem_precedencia_e_aponta_conflito_com_a_descricao():
    resultado = analisar_embalagem(_item(descricao="REFRI CX C/12", u_trib="UN", q_trib="6", q_com="1"))
    texto = " ".join(resultado["linhas"])
    assert resultado["fator"] == "6" and resultado["origem_fator"] == "XML"
    assert "Fator do XML: 1 CX = 6 UN" in texto and "indica 12 por embalagem" in texto
    assert resultado["custo_unidade"] == "15.03"


def test_custo_soma_ipi_st_frete_e_desconta():
    resultado = analisar_embalagem(_item(descricao="ITEM", u_com="UN", u_trib="UN", q_trib="2", q_com="2",
                                         v_prod="100.00", v_desc="10.00", v_frete="5.00", v_ipi="6.50",
                                         icms_st="12.30", fcp={"vFCPST": "1.20"}))
    assert (resultado["custo_total"], resultado["custo_comercial"], resultado["custo_unidade"]) == ("115.00", "57.50", None)
    assert resultado["fator"] is None


@pytest.mark.parametrize("descricao,q_trib,fator", [
    ("COUVE FLOR SEARA NATURE 300G", "5.4000", "18"), ("INCRIVEL HBG CARNE LUVA 226G", "2.7100", "12"),
    ("SUCO 1,5L", "9.0000", None), ("COUVE FLOR 300G", "5.5000", None), ("PICANHA KG", "5.4000", None),
])
def test_fator_estimado_pelo_conteudo_da_unidade(descricao, q_trib, fator):
    resultado = analisar_embalagem(_item(descricao=descricao, q_trib=q_trib))
    assert resultado["fator"] == fator
    if fator:
        assert resultado["origem_fator"] == "peso" and "Embalagem estimada pelo conteúdo" in resultado["linhas"][0]


def test_unidades_diferentes_sem_fator():
    texto = " ".join(analisar_embalagem(_item(descricao="COUVE FLOR 300G", q_trib="5.5000"))["linhas"])
    assert "Unidades diferentes: 1 CX comercial × 5,5 KG tributável" in texto


def test_entrada_traz_detalhes_por_item_e_revisao_aponta_gtin_invalido():
    item = Item(1, "MARG DORIANA CS 12X500G", "15171000", None, "00", None, None, "5102", "18.00", None, "90.18", "16.23",
                v_prod="90.18", q_com="1.0000", u_com="CX", q_trib="6.0000", u_trib="KG",
                gtin="17894904571953", gtin_trib="7894904571957", codigo_produto="M1")
    nota = Nota("55", "SP", "SP", True, date(2026, 11, 20), "3", (item,), ind_final="0")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
    assert "GTIN_INVALIDO" in {codigo_de(a) for a in resultado.alertas}
    dados = {"status": "revisada", "uf_emitente": "SP", "uf_destinatario": "SP", "finalidade_compra": "revenda",
             "regime_destinatario": "lucro_real", "itens": [{**resultado.itens[0]}]}
    entrada = orientar_entrada(dados)["itens"][0]
    assert entrada["embalagem"]["custo_unidade"] == "7.52"
    assert any("12 unidades por CX" in linha for linha in entrada["detalhes"])
