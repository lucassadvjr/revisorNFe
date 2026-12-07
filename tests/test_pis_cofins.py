"""PIS e COFINS: leitura dos grupos, aritmética, coerência, totais e crédito na entrada."""
from dataclasses import replace
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest

from revisor_fiscal.models import Item, Nota, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.pis_cofins import conferir_pis_cofins, conferir_totais_pis_cofins, credito_entrada
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar

FIXTURE = Path(__file__).parent / "fixtures" / "st_pauta_ibscbs.xml"
ALIQ = {"grupo": "PISAliq", "CST": "01", "vBC": "932.79", "aliquota": "1.65", "valor": "15.39"}
ALIQ_COFINS = {"grupo": "COFINSAliq", "CST": "01", "vBC": "932.79", "aliquota": "7.60", "valor": "70.89"}
ITEM = Item(1, "FIGO SECO", "08042020", None, "20", None, None, "5102", v_prod="1060.00", base_icms="1060.00",
            valor_icms="127.21", pis=ALIQ, cofins=ALIQ_COFINS)


def test_parser_le_grupos_aliquota_quantidade_e_nao_tributado():
    import re
    xml = FIXTURE.read_text(encoding="utf-8")
    xml = re.sub(r"<PIS>.*?</PIS>", "<PIS><PISQtde><CST>03</CST><qBCProd>15.0000</qBCProd><vAliqProd>0.0370</vAliqProd>"
                 "<vPIS>0.56</vPIS></PISQtde></PIS>", xml, count=1, flags=re.S)
    xml = re.sub(r"<COFINS>.*?</COFINS>", "<COFINS><COFINSNT><CST>06</CST></COFINSNT></COFINS>", xml, count=1, flags=re.S)
    item = ler_nfe(BytesIO(xml.encode())).itens[0]
    assert item.pis == {"grupo": "PISQtde", "CST": "03", "qBCProd": "15.0000", "vAliqProd": "0.0370", "valor": "0.56"}
    assert item.cofins == {"grupo": "COFINSNT", "CST": "06"}
    conferencia = conferir_pis_cofins(item)
    assert conferencia["PIS"]["estado"] == "verificado" and conferencia["PIS"]["calculado"] == "0.56"
    assert conferencia["cst_igual"] is False and conferencia["estado"] == "divergente"


def test_aritmetica_e_composicao_da_base():
    conferencia = conferir_pis_cofins(replace(ITEM, v_prod="1060.00"))
    assert conferencia["estado"] == "verificado"
    assert conferencia["composicao_base"] == "valor do item menos o ICMS destacado"
    errado = conferir_pis_cofins(replace(ITEM, pis={**ALIQ, "valor": "16.00"}))
    assert errado["estado"] == "divergente" and errado["PIS"]["diferenca"] == "0.61"


def test_nao_tributado_com_valor_e_divergente():
    conferencia = conferir_pis_cofins(replace(ITEM, pis={"grupo": "PISNT", "CST": "06", "valor": "1.00"},
                                              cofins={"grupo": "COFINSNT", "CST": "06"}))
    assert conferencia["PIS"]["estado"] == "divergente" and conferencia["COFINS"]["estado"] == "verificado"


def test_revisao_aponta_codigos_e_totais():
    nota = Nota("55", "SP", "SP", True, date(2026, 11, 20), "3",
                (replace(ITEM, pis={**ALIQ, "valor": "16.00"}, cofins={**ALIQ_COFINS, "CST": "02"}),),
                ind_final="0", totais={"vPIS": "15.39", "vCOFINS": "70.89"})
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
    codigos = {codigo_de(a) for a in resultado.alertas}
    assert {"PIS_COFINS_DIVERGE", "PIS_COFINS_CST_DIFERENTE", "PIS_COFINS_TOTAL_DIVERGE"} <= codigos
    assert resultado.itens[0]["cobertura"]["PIS/COFINS (cálculo)"] == "divergente"
    titulos = [p["titulo"] for p in resultado.memoria_calculo["itens"][0]["passos"]]
    assert "PIS (CST 01)" in titulos and "COFINS (CST 02)" in titulos
    assert conferir_totais_pis_cofins(replace(nota, totais={"vPIS": "16.00", "vCOFINS": "70.89"})) == []


def _item_dict(**campos):
    base = {"v_prod": "1060.00", "valor_icms": "127.21", "pis": ALIQ, "cofins": ALIQ_COFINS}
    return {**base, **campos}


@pytest.mark.parametrize("regime,finalidade,item,trecho", [
    ("lucro_real", "revenda", {}, "PIS R$ 15,39 e COFINS R$ 70,89"),
    ("lucro_presumido", "revenda", {}, "cumulativo"),
    ("simples_nacional", "revenda", {}, "Simples Nacional"),
    ("lucro_real", "revenda", {"pis": {"CST": "06"}}, "alíquota zero (CST 06"),
    ("lucro_real", "revenda", {"pis": {"CST": "04"}}, "monofásica"),
    ("lucro_real", "revenda", {"pis": {"CST": "02"}}, "confirme com o contador"),
    ("lucro_real", "uso_consumo", {}, "uso e consumo"),
    ("lucro_real", "ativo", {}, "depreciação"),
    ("regime_normal", "revenda", {}, "Se a loja for do Lucro Real"),
    ("lucro_real", "revenda", {"pis": {}, "cofins": {}}, "XML sem grupo de PIS/COFINS"),
])
def test_credito_pis_cofins_na_entrada(regime, finalidade, item, trecho):
    assert trecho in credito_entrada(_item_dict(**item), regime, finalidade)["texto"]


def test_credito_estimado_exclui_icms_da_base():
    credito = credito_entrada(_item_dict(), "lucro_real", "revenda")
    assert (credito["base"], credito["pis"], credito["cofins"]) == ("932.79", "15.39", "70.89")
