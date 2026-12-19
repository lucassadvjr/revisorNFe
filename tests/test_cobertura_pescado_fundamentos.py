"""Ramos de icms_pescado e fundamentos_deterministicos sem teste dedicado (casos sintéticos)."""
from dataclasses import replace
from datetime import date
from io import BytesIO

import pytest

from revisor_fiscal import fundamentos_deterministicos as fd
from revisor_fiscal.cadastro import Contexto
from revisor_fiscal.icms_pescado import alertas_icms_pescado, conferir_icms_pescado
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from tests.test_auditoria_pescado import XML

ATACADO = Contexto("4634603", "atacadista")


def _nota(**mudancas):
    nota = ler_nfe(BytesIO(XML))
    return replace(nota, **mudancas), nota.itens[0]


@pytest.mark.parametrize("mudanca_nota,mudanca_item,contexto,finalidade,esperado", [
    ({"emissao": None}, {}, ATACADO, "revenda", "cobertura_insuficiente"),
    ({"finalidade_nfe": "4"}, {}, ATACADO, "revenda", "inconclusivo"),
    ({}, {"cfop": "5405"}, ATACADO, "revenda", "inconclusivo"),
    ({"destino_operacao": "2"}, {}, ATACADO, "revenda", "inconclusivo"),
    ({"ind_final": "1"}, {}, ATACADO, "revenda", "inconclusivo"),
    ({"ind_final": "0"}, {}, ATACADO, "uso_consumo", "inconclusivo"),
    ({"ind_final": "1"}, {}, ATACADO, "", "afastado"),
    ({}, {}, Contexto("4634603", "varejista"), "revenda", "afastado"),
    ({}, {}, Contexto("4634603", "fabricante"), "revenda", "inconclusivo"),
    ({"ind_ie_destinatario": "9"}, {}, ATACADO, "revenda", "inconclusivo"),
])
def test_diferimento_por_operacao(mudanca_nota, mudanca_item, contexto, finalidade, esperado):
    nota, item = _nota(**mudanca_nota)
    diag = conferir_icms_pescado(nota, replace(item, **mudanca_item), contexto, finalidade, Regime.NORMAL)
    assert diag["diferimento"]["estado"] == esperado


def test_fora_do_recorte_e_posicoes():
    nota, item = _nota()
    assert conferir_icms_pescado(replace(nota, uf_emitente="MG"), item, ATACADO, "revenda", Regime.NORMAL) is None
    assert conferir_icms_pescado(nota, replace(item, ncm="02011000"), ATACADO, "revenda", Regime.NORMAL) is None
    crust = conferir_icms_pescado(nota, replace(item, ncm="03061100"), ATACADO, "revenda", Regime.NORMAL)
    assert crust["diferimento"]["estado"] == "afastado" and crust["alternativas"] == []
    cozido = conferir_icms_pescado(nota, replace(item, descricao="FILE COZIDO"), ATACADO, "revenda", Regime.NORMAL)
    assert cozido["estado"] == "cobertura_insuficiente"


def test_situacoes_declaradas():
    nota, item = _nota()
    confere = conferir_icms_pescado(nota, replace(item, cst="51", cbenef=None), ATACADO, "revenda", Regime.NORMAL)
    assert confere["estado"] == "confere" and alertas_icms_pescado(confere) == []
    simples = conferir_icms_pescado(nota, replace(item, cbenef=None), ATACADO, "revenda", Regime.SIMPLES_NACIONAL)
    assert simples["estado"] == "inconclusivo" and "regime do emitente" in simples["resumo"]
    excl = Contexto("1020101", "atacadista")
    cst51 = conferir_icms_pescado(nota, replace(item, cst="51"), excl, "revenda", Regime.NORMAL)
    assert cst51["estado"] == "divergente" and "CST 51" in cst51["resumo"]
    art39 = conferir_icms_pescado(nota, replace(item, cbenef="SP020390"), excl, "revenda", Regime.NORMAL)
    assert art39["estado"] == "inconclusivo" and "art. 3º, VIII" in art39["resumo"]
    afastado = conferir_icms_pescado(nota, item, excl, "revenda", Regime.NORMAL)
    assert "Confirmar o fundamento" in afastado["resumo"]
    assert alertas_icms_pescado(afastado)[0].startswith("ICMS do pescado")
    antiga = conferir_icms_pescado(replace(nota, emissao=date(2018, 11, 30)), item, ATACADO, "revenda", Regime.NORMAL)
    assert antiga["estado"] == "cobertura_insuficiente"


def test_referencia_aliquota_mg():
    assert "indisponível" in fd._referencia_aliquota_mg({})
    assert fd._referencia_aliquota_mg({"conferencia_aliquota_interna_mg": {"motivo": "Sem tabela"}}) == "Sem tabela."
    texto = fd._referencia_aliquota_mg({"conferencia_aliquota_interna_mg": {"produto": "feijão", "pICMS": "7", "esperada": "12"}})
    assert texto == "Feijão: pICMS do XML 7%; referência 12%."


@pytest.mark.parametrize("regra,item,trecho", [
    ("IVA_REFERENCIA", {"conferencia_iva": {"motivo": "Sem ato"}}, "Sem ato"),
    ("IVA_REFERENCIA", {"conferencia_iva": {"ato_iva": "Port. 1", "linha": "3", "atividade_declarada": "atacado",
                                            "valor_operacao": "10", "limite_operacao": "9"}}, "Item 3"),
    ("PMPF", {"conferencia_pmpf": {}}, "pendente"),
    ("PMPF", {"conferencia_pmpf": {"ato": "Port. 2", "linha": "4", "preco": "5", "q_com": "1", "u_com": "CX",
                                   "q_trib": "6", "u_trib": "UN"}}, "item 4"),
    ("ALIQUOTA_INTERESTADUAL", {"conferencia_aliquota_interestadual": {"motivo": "Sem origem"}}, "Sem origem"),
    ("ALIQUOTA_INTERESTADUAL", {"conferencia_aliquota_interestadual": {"origem": "0", "pICMS": "12", "esperada": "12"}}, "MG → SP"),
    ("PIS_COFINS", {"conferencia_pis_cofins": {"PIS": {"CST": "01"}, "composicao_base": "vProd"}}, "base vProd"),
    ("IPI", {"conferencia_ipi": {"CST": "50", "grupo": "IPITrib"}}, "IPI CST 50"),
    ("CREDITO_SIMPLES", {"conferencia_credito_simples": {"CSOSN": "101", "calculos": {"vProd": "2"}, "motivo": "ok"}}, "calculado R$ 2"),
    ("ST_SIMPLES", {"conferencia_st_simples": {"CSOSN": "201", "motivo": "teto"}}, "teto"),
    ("DESONERACAO", {"conferencia_desoneracao": {"CST": "40", "motivo": "sem motivo"}}, "CST 40"),
    ("ST_RETIDO", {"conferencia_st_retido": {"campos": {"pST": "18"}, "calculado": "3", "leitura": "x", "motivo": "m"}}, "pST=18"),
    ("IBSCBS", {"conferencia_ibscbs": {"motivo": "sem cClassTrib"}}, "sem cClassTrib"),
    ("IBSCBS", {"conferencia_ibscbs": {"base": "100", "parcelas": {"CBS": {"aliquota": "0.9", "calculado": "0.90", "xml": "0.90"}}}}, "CBS 0.9%"),
    ("GRUPO_ICMS", {}, "Grupo declarado: ausente"),
    ("MG_ARROZ_ALIQUOTA", {}, "indisponível"),
    ("CFOP", {"cfop": "5102"}, "CFOP 5102"),
    ("REGRA_INEXISTENTE", {}, "registrados pelo motor"),
])
def test_texto_evidencia(regra, item, trecho):
    assert trecho in fd._texto_evidencia(regra, item, {"uf_emitente": "MG"})


@pytest.mark.parametrize("estado,regra,item,trecho", [
    ("divergente", "IVA_REFERENCIA", {"conferencia_iva": {}}, "Inconclusivo"),
    ("divergente", "IVA_REFERENCIA", {"conferencia_iva": {"ato_iva": "a", "margem_xml": "50", "margem_referencia": "40"}}, "Divergência frente"),
    ("verificado", "PMPF", {"conferencia_pmpf": {}}, "Inconclusivo"),
    ("verificado", "PMPF", {"conferencia_pmpf": {"base_referencia": "10", "preco": "5", "quantidade_packs": "2",
                                                 "base_xml": "10", "diferenca": "0"}}, "Base coincide"),
    ("verificado", "CARGA_EFETIVA", {"conferencia_carga": {"estado": "coerente", "carga_efetiva": "12", "carga_nominal": "12"}}, "Carga conferida"),
    ("divergente", "CARGA_EFETIVA", {"conferencia_carga": {"estado": "predbc_invertido", "pRedBC": "33", "predbc_esperado": "67",
                                                           "carga_efetiva": "12", "carga_nominal": "12"}}, "preenchimento"),
    ("divergente", "CARGA_EFETIVA", {"conferencia_carga": {}}, "confira vBC"),
    ("verificado", "MG_ALIMENTOS_ALIQUOTA", {}, "coincide"),
    ("verificado", "ICMS_PROPRIO", {"conferencia_icms": {"vICMS": "1.00", "calculado": "1.00", "diferenca": "0.00", "tolerancia": "0.01"}}, "Aritmética conferida"),
    ("inconclusivo", "ICMS_PROPRIO", {"conferencia_icms": {"motivo": "sem pICMS"}}, "sem pICMS"),
    ("localizado", "CFOP", {}, "passou nos critérios"),
    ("divergente", "CFOP", {}, "identificou divergência"),
    ("sem dados", "CFOP", {}, "informativo"),
    ("fora do recorte", "CFOP", {}, "não se enquadra"),
    ("outro", "CFOP", {}, "não permite conclusão"),
])
def test_conclusao(estado, regra, item, trecho):
    assert trecho in fd._conclusao(estado, regra, item)


def test_regra_do_item_e_fundamentos():
    assert fd._regra_do_item("BASE_MVA", {"conferencia_base_mva": {"dispositivo": "x"}}) == "BASE_MVA_MG"
    assert fd._regra_do_item("MG_ALIMENTOS_ALIQUOTA", {"conferencia_aliquota_interna_mg": {"produto": "arroz"}}) == "MG_ARROZ_ALIQUOTA"
    texto = fd.gerar_fundamentos({"itens": [{"numero": 1, "cobertura": {"Formato do CFOP": "pendente"}, "cfop": "5102"}]})
    assert "Certeza: Falta dado para concluir" in texto and "Para concluir:" in texto


def test_aplicavel_com_cst_tributado_diverge():
    nota, item = _nota()
    diag = conferir_icms_pescado(nota, replace(item, cbenef=None), ATACADO, "revenda", Regime.NORMAL)
    assert diag["estado"] == "divergente" and "CST declarado (20)" in diag["resumo"]
