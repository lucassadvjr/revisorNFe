"""Auditoria A13: diferimento (gDif) e devolução de tributo (gDevTrib) no cálculo do IBS/CBS (dados fictícios)."""
from revisor_fiscal.ibscbs import conferir_ibscbs
from tests.ibscbs_xml import item_ibscbs

DIF_UF_100 = "<pIBSUF>0.10</pIBSUF><gDif><pDif>100.0000</pDif><vDif>0.03</vDif></gDif><vIBSUF>0.00</vIBSUF>"


def test_parser_le_gdif_e_gdevtrib_por_esfera():
    item = item_ibscbs(cbs="<pCBS>0.90</pCBS><gDif><pDif>40.0000</pDif><vDif>0.10</vDif></gDif>"
                           "<gDevTrib><vDevTrib>0.02</vDevTrib></gDevTrib><vCBS>0.13</vCBS>")
    assert item.ibscbs["pDifCBS"] == "40.0000" and item.ibscbs["vDifCBS"] == "0.10"
    assert item.ibscbs["vDevTribCBS"] == "0.02"


def test_diferimento_total_zera_o_valor_e_verifica():
    item = item_ibscbs(cst="510", classe="510001", uf=DIF_UF_100, vibs="0.00",
                       cbs="<pCBS>0.90</pCBS><gDif><pDif>100.0000</pDif><vDif>0.25</vDif></gDif><vCBS>0.00</vCBS>")
    conferencia = conferir_ibscbs(item)
    assert conferencia["estado"] == "verificado", conferencia
    assert conferencia["parcelas"]["CBS"]["diferido"] == "0.25"


def test_diferimento_parcial_desconta_o_valor_diferido():
    item = item_ibscbs(cst="510", classe="510001",
                       cbs="<pCBS>0.90</pCBS><gDif><pDif>40.0000</pDif><vDif>0.10</vDif></gDif><vCBS>0.15</vCBS>")
    assert conferir_ibscbs(item)["estado"] == "verificado"


def test_vdif_incoerente_com_pdif_diverge():
    item = item_ibscbs(cbs="<pCBS>0.90</pCBS><gDif><pDif>50.0000</pDif><vDif>0.99</vDif></gDif><vCBS>0.25</vCBS>")
    conferencia = conferir_ibscbs(item)
    assert conferencia["estado"] == "divergente"
    assert any("vDif" in d and "0.12" in d for d in conferencia["divergencias"])


def test_devolucao_de_tributo_nao_vira_divergencia_mas_fica_sem_comprovacao():
    item = item_ibscbs(cbs="<pCBS>0.90</pCBS><gDevTrib><vDevTrib>0.05</vDevTrib></gDevTrib><vCBS>0.20</vCBS>")
    conferencia = conferir_ibscbs(item)
    assert conferencia["estado"] == "inconclusivo"
    assert "vDevTrib" in conferencia["motivo"] and "NT 2025.002" in conferencia["motivo"]


def test_devolucao_que_nao_explica_o_valor_continua_divergente():
    item = item_ibscbs(cbs="<pCBS>0.90</pCBS><gDevTrib><vDevTrib>0.05</vDevTrib></gDevTrib><vCBS>0.90</vCBS>")
    assert conferir_ibscbs(item)["estado"] == "divergente"


def test_percentual_diferido_fora_de_0_a_100_diverge():
    item = item_ibscbs(cst="510", classe="510001",
                       cbs="<pCBS>0.90</pCBS><gDif><pDif>150.0000</pDif><vDif>0.37</vDif></gDif><vCBS>0.00</vCBS>")
    conferencia = conferir_ibscbs(item)
    assert conferencia["estado"] == "divergente" and any("pDif" in d for d in conferencia["divergencias"])
