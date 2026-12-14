"""Itens 1, 23, 44, 88, 98, 103 e 104 do Anexo XXII da Portaria CAT 68/2019 saem da ST em 01/02/2027 (SRE 52/2026).

CEST conferido no texto da Portaria CAT 68/2019 enviado pelo usuário: o número do item não coincide com o CEST.
"""
from dataclasses import replace
from datetime import date

import pytest

from revisor_fiscal.st_exclusoes import conferir_exclusao_st
from tests.test_vigencias import ITEM, _nota

CESTS = {"2100100": "73211100", "2102300": "84509000", "2104500": "85165000", "2108700": "82149000",
         "2109800": "84212100", "2110200": "85163100", "2110300": "85163200"}


@pytest.mark.parametrize("cest", sorted(CESTS))
def test_sai_da_st_em_fevereiro_de_2027(cest):
    item = replace(ITEM, ncm=CESTS[cest], cest=cest, cst="60", csosn=None, cfop="5405", cbenef=None)
    assert conferir_exclusao_st(_nota(date(2027, 1, 31)), item) == []
    [mensagem] = conferir_exclusao_st(_nota(date(2027, 2, 1)), item)
    assert "Portaria SRE 52/2026" in mensagem


@pytest.mark.parametrize("cest", ["2108600", "2108500"])
def test_itens_ainda_na_st_saem_em_abril(cest):
    """Itens do Anexo XXII sem revogação anterior (antenas, item 87) só saem com a SRE 54/2026.

    Os vizinhos 21.044.00, 21.088.00 e 21.098.01 saíram antes, em 01/08/2026 (SRE 19/2026).
    """
    item = replace(ITEM, ncm="85165000", cest=cest, cst="60", csosn=None, cfop="5405", cbenef=None)
    assert conferir_exclusao_st(_nota(date(2027, 3, 15)), item) == []
    [mensagem] = conferir_exclusao_st(_nota(date(2027, 4, 1)), item)
    assert "Portaria SRE 54/2026" in mensagem


@pytest.mark.parametrize("cest", ["2104400", "2108800", "2109801"])
def test_vizinhos_ja_sairam_em_agosto_de_2026(cest):
    item = replace(ITEM, ncm="85165000", cest=cest, cst="60", csosn=None, cfop="5405", cbenef=None)
    [mensagem] = conferir_exclusao_st(_nota(date(2026, 8, 1)), item)
    assert "Portaria SRE 19/2026" in mensagem
