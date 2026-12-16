"""PMPF usa a tabela completa da Portaria SRE 27/2026 quando a linha não está entre as curadas."""
from dataclasses import replace
from io import BytesIO

from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.pmpf import conferir_iva_refrigerante, conferir_pmpf
from tests.test_pmpf import XML


def _item(descricao, cest, ncm, q, v_prod, base, mod="0"):
    nota = replace(ler_nfe(BytesIO(XML.encode())), ind_final="0")
    item = replace(nota.itens[0], descricao=descricao, cest=cest, ncm=ncm, u_com="UN", q_com=q, u_trib="UN",
                   q_trib=q, v_prod=v_prod, base_icms_st=base, modalidade_base_st=mod)
    return nota, item


def test_cerveja_fora_das_curadas_usa_a_tabela_completa():
    nota, item = _item("CERV BOHEMIA LATA 350ML", "0302103", "22030000", "12.0000", "30.00", "55.20")
    pmpf = conferir_pmpf(nota, item)
    assert (pmpf["estado"], pmpf["linha"], pmpf["base_referencia"]) == ("verificado", "1.47", "55.20")
    assert "Anexo III" in pmpf["ato"]


def test_diferenca_pela_tabela_completa_fica_para_conferencia():
    nota, item = _item("REFRIG GUARANA ANTARCTICA PET 2L", "0301001", "22021000", "6.0000", "30.00", "10.00")
    pmpf = conferir_pmpf(nota, item)
    assert (pmpf["estado"], pmpf["linha"], pmpf["base_referencia"]) == ("inconclusivo", "2.22", pmpf["base_referencia"])
    assert "submarca" in pmpf["motivo"]


def test_iva_de_referencia_da_cerveja_vem_do_anexo_iii():
    nota, item = _item("CERV BOHEMIA LATA 350ML", "0302103", "22030000", "12.0000", "55.20", "132.48", mod="4")
    iva = conferir_iva_refrigerante(nota, replace(item, mva_st="140.00"), "fabricante")
    assert (iva["estado"], iva["margem_referencia"]) == ("verificado", "140.00")
    assert "Anexo III" in iva["ato_iva"]
