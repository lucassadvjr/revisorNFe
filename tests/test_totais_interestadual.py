"""vNF, IPI na base, alíquota interestadual, ST na entrada e campos lidos para o confronto com o pedido."""
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal.icms import conferir_aliquota_interestadual, conferir_base_icms
from revisor_fiscal.integridade import conferir_vnf, validar_cfop_uf
from revisor_fiscal.models import Item, Nota, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar

FIXTURES = Path(__file__).parent / "fixtures"
ITEM = Item(1, "FONE", "85183000", "2105700", "00", None, None, "6102", aliquota="12.00",
            base_icms="100.00", valor_icms="12.00", origem="0", v_prod="100.00")
NOTA = Nota("55", "MG", "SP", True, date(2026, 11, 25), "3", (ITEM,), ind_final="0", finalidade_nfe="1")


def _totais(**extras):
    base = {"vProd": "100.00", "vNF": "100.00"}
    return replace(NOTA, totais={**base, **extras})


def test_vnf_recomposto_com_frete_ipi_e_st():
    assert conferir_vnf(_totais(vFrete="10.00", vIPI="5.00", vST="3.00", vNF="118.00")) == []


def test_vnf_divergente_vira_alerta_com_codigo_proprio():
    alerta, = conferir_vnf(_totais(vNF="999.00"))
    assert codigo_de(alerta) == "TOTAL_VNF_DIVERGE"
    assert "899.00" in alerta


def test_vnf_aceita_as_duas_composicoes_da_desoneracao():
    assert conferir_vnf(_totais(vICMSDeson="7.00", vNF="93.00")) == []
    assert conferir_vnf(_totais(vICMSDeson="7.00", vNF="100.00")) == []


def test_ipi_entra_na_base_quando_consumidor_final():
    item = replace(ITEM, cfop="5102", v_ipi="10.00", base_icms="110.00")
    assert conferir_base_icms(item, "1", "1")["estado"] == "verificado"
    assert conferir_base_icms(item, "1", "0")["estado"] == "divergente"


@pytest.mark.parametrize("origem,aliquota,estado", [
    ("2", "4.00", "verificado"), ("0", "12.00", "verificado"), ("1", "12.00", "divergente"),
    ("0", "4.00", "divergente"), ("6", "12.00", "verificado"), ("8", "4.00", "verificado"),
])
def test_aliquota_interestadual_por_origem(origem, aliquota, estado):
    conf = conferir_aliquota_interestadual(NOTA, replace(ITEM, origem=origem, aliquota=aliquota))
    assert conf["estado"] == estado


def test_aliquota_interestadual_fora_do_recorte_interno():
    assert conferir_aliquota_interestadual(replace(NOTA, uf_emitente="SP"), replace(ITEM, cfop="5102")) is None


def test_revisao_interestadual_alerta_origem_e_st_na_entrada():
    item = replace(ITEM, origem="0", aliquota="4.00", valor_icms="4.00")
    resultado = revisar(replace(NOTA, itens=(item,)), Regime.NORMAL, Regime.LUCRO_REAL,
                        demonstracao=False, hoje=date(2026, 11, 30))
    codigos = {codigo_de(a) for a in resultado.alertas}
    assert {"ALIQUOTA_INTERESTADUAL_DIVERGE", "ST_ENTRADA_SEM_RETENCAO"} <= codigos
    assert resultado.itens[0]["cobertura"]["Alíquota interestadual"] == "divergente"


def test_nota_de_entrada_do_emitente_aceita_cfop_de_entrada():
    item = replace(ITEM, cfop="1202")
    assert validar_cfop_uf(item, "SP", "SP", "0") == []
    assert validar_cfop_uf(item, "SP", "SP", "1")
    assert validar_cfop_uf(replace(item, cfop="2202"), "SP", "SP", "0")


def test_parser_le_pedido_operacao_e_informacoes_complementares():
    nota = ler_nfe(FIXTURES / "predbc_invertido.xml")
    assert nota.tipo_operacao == "1"
    assert nota.natureza_operacao == "VENDA"
    assert nota.ind_ie_destinatario == "1"
    assert nota.informacoes_complementares == "Pedido PC-1001."
    assert (nota.itens[0].pedido, nota.itens[0].item_pedido) == ("PC-1001", "1")
    assert nota.itens[1].pedido is None


def test_parser_le_grupo_ibscbs():
    xml = (FIXTURES / "predbc_invertido.xml").read_text(encoding="utf-8").replace(
        "</ICMS></imposto>",
        "</ICMS><IBSCBS><CST>000</CST><cClassTrib>000001</cClassTrib><gIBSCBS><vBC>309.60</vBC>"
        "<gIBSUF><pIBSUF>0.1000</pIBSUF><vIBSUF>0.31</vIBSUF></gIBSUF><vIBS>0.31</vIBS>"
        "<gCBS><pCBS>0.9000</pCBS><vCBS>2.79</vCBS></gCBS></gIBSCBS></IBSCBS></imposto>", 1)
    from io import BytesIO
    item = ler_nfe(BytesIO(xml.encode())).itens[0]
    assert item.ibscbs == {"CST": "000", "cClassTrib": "000001", "vBC": "309.60", "pIBSUF": "0.1000",
                           "vIBSUF": "0.31", "vIBS": "0.31", "pCBS": "0.9000", "vCBS": "2.79"}


def test_vnf_segue_ind_deduz_deson_dos_itens():
    deduz = replace(ITEM, v_icms_deson="7.00", ind_deduz_deson="1")
    nota = replace(_totais(vICMSDeson="7.00", vNF="93.00"), itens=(deduz,))
    assert conferir_vnf(nota) == []
    assert conferir_vnf(replace(nota, totais={**nota.totais, "vNF": "100.00"}))
    nao_deduz = replace(nota, itens=(replace(deduz, ind_deduz_deson="0"),))
    assert conferir_vnf(replace(nao_deduz, totais={**nota.totais, "vNF": "100.00"})) == []


@pytest.mark.parametrize("campo, item_campos", [
    ("vSeg", {"v_seg": "3.00"}), ("vOutro", {"v_outro": "3.00"}), ("vBCST", {"base_icms_st": "3.00"}),
    ("vFCP", {"fcp": {"vFCP": "3.00"}}), ("vFCPST", {"fcp": {"vFCPST": "3.00"}}),
    ("vFCPSTRet", {"fcp": {"vFCPSTRet": "3.00"}}),
])
def test_icmstot_soma_seguro_outras_base_st_e_fcp(campo, item_campos):
    from revisor_fiscal.integridade import conferir_totais
    item = replace(Item(1, "ITEM", "07108000", None, "00", None, None, "5102", v_prod="100.00", ind_tot="1"),
                   **item_campos)
    nota = replace(NOTA, itens=(item,), totais={"vProd": "100.00", campo: "5.00"})
    (alerta,) = conferir_totais(nota)
    assert alerta.startswith(f"ICMSTot/{campo} R$ 5.00 difere da soma dos itens R$ 3.00")
    assert codigo_de(alerta) == "TOTAL_DIVERGE"
    assert conferir_totais(replace(nota, totais={"vProd": "100.00", campo: "3.00"})) == []
