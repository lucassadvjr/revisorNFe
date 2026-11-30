from dataclasses import replace
import pytest
from revisor_fiscal.icms import conferir_base_icms, conferir_icms
from revisor_fiscal.models import Item

ITEM = Item(1, "Teste", "07122000", None, "20", None, "SP020030", "5102", "18", "66.67", "92.81", "16.71")


@pytest.mark.parametrize("base,valor,estado", [
    ("92.81","16.71","verificado"), ("92.81","16.72","verificado"),
    ("92.81","16.73","divergente"), ("92.81","16.69","divergente"),
    ("0.25","0.05","verificado"), (None,"16.71","inconclusivo"), ("NaN","0","inconclusivo")])
def test_comparar_icms(base, valor, estado):
    r = conferir_icms(replace(ITEM, base_icms=base, valor_icms=valor), "1")
    assert r["estado"] == estado
    if base == "0.25":
        assert r["calculado"] == "0.05"


def test_finalidade():
    assert conferir_icms(ITEM, None)["estado"] == "inconclusivo"
    assert conferir_icms(ITEM, "4")["estado"] == "fora do recorte"

@pytest.mark.parametrize("cst", ["00", "10", "20", "70"])
def test_icms_proprio_desde_xml(cst):
    from io import BytesIO
    from revisor_fiscal.parser import ler_nfe
    from revisor_fiscal.reviewer import revisar
    from revisor_fiscal.models import Regime

    st = "<vBCST>200</vBCST><pICMSST>18</pICMSST><vICMSST>18</vICMSST>" if cst in ("10", "70") else ""
    xml = f"""<NFe><infNFe><ide><mod>55</mod><dEmi>2026-11-24</dEmi><finNFe>1</finNFe></ide>
    <emit><enderEmit><UF>SP</UF></enderEmit></emit><dest><CNPJ>12345678000100</CNPJ><enderDest><UF>SP</UF></enderDest></dest>
    <det nItem="1"><prod><xProd>Teste</xProd><NCM>07122000</NCM><CFOP>5102</CFOP></prod>
    <imposto><ICMS><ICMS{cst}><CST>{cst}</CST><vBC>100</vBC><pICMS>12</pICMS><vICMS>12.03</vICMS>{st}
    </ICMS{cst}></ICMS></imposto></det></infNFe></NFe>"""
    nota = ler_nfe(BytesIO(xml.encode()))
    resultado = revisar(nota, Regime.NORMAL, Regime.NORMAL, demonstracao=False)
    evidencia = resultado.itens[0]["conferencia_icms"]
    assert (evidencia["calculado"], evidencia["diferenca"], evidencia["estado"]) == ("12.00", "0.03", "divergente")


@pytest.mark.parametrize("cst", ["51", "60", "90"])
def test_cst_fora_do_recorte(cst):
    assert conferir_icms(replace(ITEM, cst=cst), "1")["estado"] == "fora do recorte"


@pytest.mark.parametrize("cst", ["40", "41"])
def test_icms40_nao_aplicavel(cst):
    """CST 40/41 não prevê pICMS nem pRedBC (MOC N06): a ausência é esperada."""
    assert conferir_icms(replace(ITEM, cst=cst), "1")["estado"] == "não aplicável"


def test_reducao_38_89_confere_com_base_de_61_11():
    """A reducao de 38,89% deixa 61,11% da base integral."""
    item = replace(ITEM, cst="20", v_prod="100.00", base_icms="61.11", reducao="38.89")

    resultado = conferir_base_icms(item, "1")

    assert resultado["base_integral"] == "100.00"
    assert resultado["calculado"] == "61.11"
    assert resultado["estado"] == "verificado"


@pytest.mark.parametrize("alteracoes,campo", [
    ({"v_frete": "invalido"}, "vFrete"),
    ({"v_desc": "invalido"}, "vDesc"),
])
def test_base_icms_nao_trata_valor_adicional_invalido_como_zero(alteracoes, campo):
    item = replace(ITEM, cst="20", v_prod="100.00", base_icms="61.11", reducao="38.89", **alteracoes)

    resultado = conferir_base_icms(item, "1")

    assert resultado["estado"] == "inconclusivo"
    assert campo in resultado["motivo"]


def test_base_icms_reducao_fora_do_intervalo_fica_inconclusiva():
    item = replace(ITEM, cst="20", v_prod="100.00", base_icms="0", reducao="100.01")

    resultado = conferir_base_icms(item, "1")

    assert resultado["estado"] == "inconclusivo"
    assert "0 a 100%" in resultado["motivo"]
