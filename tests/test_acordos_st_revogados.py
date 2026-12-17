"""Protocolos de ST de cosméticos (segmento 20) revogados a partir de 01/04/2026 (Despacho CONFAZ 10/2026)."""
from datetime import date

import pytest

from revisor_fiscal import acordos_st

REVOGADOS = {"MT": "Protocolo ICMS 7/2008", "AL": "Protocolo ICMS 12/2007", "MS": "Protocolo ICMS 12/2007",
             "MG": "Protocolo ICMS 36/2009", "AP": "Protocolo ICMS 55/2011", "PE": "Protocolo ICMS 95/2008",
             "RJ": "Protocolo ICMS 104/2012", "PR": "Protocolo ICMS 164/2010", "DF": "Protocolo ICMS 215/2012",
             "RS": "Protocolo ICMS 98/2009"}


@pytest.mark.parametrize("uf", sorted(REVOGADOS))
def test_acordo_vale_ate_31_03_2026(uf):
    tabela = acordos_st.validar(acordos_st.carregar())
    resultado = acordos_st.classificar("2000100", uf, date(2026, 3, 31), tabela)
    assert resultado["estado"] == "acordo"
    assert any(ato in resultado["ato"] for ato in (REVOGADOS[uf], "Protocolo ICMS 10/2008"))


@pytest.mark.parametrize("uf", sorted(REVOGADOS))
def test_acordo_deixa_de_valer_em_01_04_2026(uf):
    resultado = acordos_st.classificar("2000100", uf, date(2026, 4, 1), acordos_st.carregar())
    assert resultado["estado"] != "acordo"


def test_outro_segmento_nao_e_afetado():
    assert acordos_st.classificar("1700100", "MT", date(2026, 3, 1), acordos_st.carregar())["estado"] != "acordo"


def test_ausencia_continua_nao_mapeada():
    """Só PR e MG têm levantamento completo; nas demais UFs a falta de acordo não vira 'sem_acordo'."""
    assert acordos_st.carregar()["ufs_mapeadas"] == ["MG", "PR"]
