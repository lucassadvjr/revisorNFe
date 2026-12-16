"""Portaria SRE 27/2026, art. 2º, IV: a partir de 01/01/2027, sem nova pauta, base = preço praticado + IVA-ST."""
from dataclasses import replace
from datetime import date
from io import BytesIO

from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.pmpf import conferir_iva_refrigerante, conferir_pmpf
from tests.test_pmpf import XML

JANEIRO = date(2027, 1, 15)


def _nota_item(**campos):
    nota = replace(ler_nfe(BytesIO(XML.encode())), ind_final="0", emissao=JANEIRO)
    return nota, replace(nota.itens[0], **campos)


def test_preco_tabelado_em_2027_pede_conferencia_da_modalidade():
    nota, item = _nota_item()  # modBCST 5 (pauta)
    pmpf = conferir_pmpf(nota, item)
    assert pmpf["estado"] == "inconclusivo" and "fora_recorte" not in pmpf
    assert "art. 2º, IV" in pmpf["motivo"] and "IVA-ST" in pmpf["motivo"]


def test_iva_em_2027_dispensa_a_regra_dos_90_por_cento():
    nota, item = _nota_item(modalidade_base_st="4", mva_st="66.00", v_prod="10.00")
    iva = conferir_iva_refrigerante(nota, item, "fabricante")
    assert (iva["estado"], iva["margem_referencia"]) == ("verificado", "66.00")
    assert "art. 2º, IV" in iva["ato_iva"]


def test_cerveja_em_2027_usa_140():
    nota, item = _nota_item(modalidade_base_st="4", mva_st="66.00", ncm="22030000", cest="0302103",
                            descricao="CERV BOHEMIA LATA 350ML")
    iva = conferir_iva_refrigerante(nota, item, "atacadista")
    assert (iva["estado"], iva["margem_referencia"]) == ("divergente", "140.00")
