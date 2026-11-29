from pathlib import Path
import re

import pytest

from revisor_fiscal.parser import ler_nfe


FIXTURES = Path(__file__).parent / "fixtures" / "xml_sinteticos"
CST_GRUPOS = {
    "00": "ICMS00", "10": "ICMS10", "20": "ICMS20", "30": "ICMS30",
    "40": "ICMS40", "41": "ICMS40", "50": "ICMS40", "51": "ICMS51",
    "53": "ICMS53", "60": "ICMS60", "70": "ICMS70", "90": "ICMS90",
}
CSOSN_GRUPOS = {
    "101": "ICMSSN101", "102": "ICMSSN102", "103": "ICMSSN102",
    "201": "ICMSSN201", "202": "ICMSSN202", "203": "ICMSSN202",
    "300": "ICMSSN102", "400": "ICMSSN102", "500": "ICMSSN500", "900": "ICMSSN900",
}


@pytest.mark.parametrize(("codigo", "grupo"), CST_GRUPOS.items())
def test_xml_sintetico_de_cada_cst(codigo, grupo):
    nota = ler_nfe(FIXTURES / f"cst_{codigo}.xml")
    item, = nota.itens
    assert item.grupo_icms == grupo
    assert item.cst == codigo
    assert item.csosn is None
    if codigo in {"40", "41", "50"}:
        assert item.aliquota is None and item.valor_icms is None


@pytest.mark.parametrize(("codigo", "grupo"), CSOSN_GRUPOS.items())
def test_xml_sintetico_de_cada_csosn(codigo, grupo):
    nota = ler_nfe(FIXTURES / f"csosn_{codigo}.xml")
    item, = nota.itens
    assert item.grupo_icms == grupo
    assert item.csosn == codigo
    assert item.cst is None


def test_xml_sintetico_conserva_campos_st_desoneracao_e_importacao():
    caminho = FIXTURES / "tributos_especiais.xml"
    nota = ler_nfe(caminho)
    item, = nota.itens
    assert (item.origem, item.v_prod, item.v_icms_deson, item.mot_des_icms) == ("1", "100.00", "1.00", "9")
    assert (item.base_icms_st, item.mva_st, item.reducao_st, item.aliquota_st, item.icms_st) == (
        "100.00", "40.00", "0.00", "18.00", "7.00")
    xml = caminho.read_text(encoding="utf-8")
    for campo in ("vBCFCP", "pFCP", "vFCP", "vBCFCPST", "pFCPST", "vFCPST", "pDif", "vICMSDif"):
        assert re.search(fr"<{campo}>[^<]+</{campo}>", xml)
