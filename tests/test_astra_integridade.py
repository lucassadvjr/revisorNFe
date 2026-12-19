from dataclasses import replace
from pathlib import Path

import pytest

from revisor_fiscal.integridade import conferir_vnf, conferir_produto
from revisor_fiscal.parser import ler_nfe


@pytest.fixture
def nota():
    return ler_nfe(Path(__file__).resolve().parents[1] / "exemplo.xml")


@pytest.mark.parametrize("total,diferenca", [("90", None), ("99", "9.00"), ("100", "10.00")])
def test_vnf_deduzido(nota, total, diferenca):
    item = replace(nota.itens[0], ind_deduz_deson="1", v_icms_deson="10")
    mensagens = conferir_vnf(replace(nota, itens=[item], totais={"vProd": "100", "vNF": total, "vICMSDeson": "10"}))
    if diferenca is None:
        assert not mensagens
    else:
        assert "totais R$ 90.00" in mensagens[0]
        assert f"(diferença R$ {diferenca})" in mensagens[0]


@pytest.mark.parametrize("valor", [None, "abc"])
def test_deducao_incerta(nota, valor):
    item = replace(nota.itens[0], ind_deduz_deson="1", v_icms_deson=valor)
    mensagens = conferir_vnf(replace(nota, itens=[item], totais={"vProd": "100", "vNF": "90", "vICMSDeson": "10"}))
    assert "inconclusivo" in mensagens[0] and "difere" not in mensagens[0]


def test_tributavel_independente(nota):
    item = replace(nota.itens[0], q_com="abc", v_prod="100", q_trib="2", v_un_trib="60")
    assert any("120.00" in msg for msg in conferir_produto(item))
