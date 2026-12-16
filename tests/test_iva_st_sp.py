"""IVA-ST oficial da indústria alimentícia (Portaria SRE 12/2026, Anexo Único) por CEST e data de emissão."""
from datetime import date
from decimal import Decimal

from revisor_fiscal.iva_st_sp import iva_st_oficial


def test_chocolate_branco_na_vigencia():
    iva, referencia = iva_st_oficial("1700100", date(2026, 12, 10))
    assert iva == Decimal("72.41")
    assert "SRE 12/2026" in referencia and "item 1" in referencia


def test_aceita_cest_com_pontos():
    assert iva_st_oficial("17.023.00", date(2026, 6, 1))[0] == Decimal("71.11")


def test_antes_do_inicio_e_depois_da_revogacao_nao_ha_iva():
    assert iva_st_oficial("1700100", date(2026, 4, 30)) is None
    assert iva_st_oficial("1700100", date(2027, 4, 1)) is None


def test_item_revogado_pela_sre_52_vale_ate_31_01_2027():
    assert iva_st_oficial("1702600", date(2027, 1, 31))[0] == Decimal("48.60")
    assert iva_st_oficial("1702600", date(2027, 2, 1)) is None


def test_cest_fora_da_portaria_ou_sem_dados():
    assert iva_st_oficial("2100100", date(2026, 12, 1)) is None
    assert iva_st_oficial(None, date(2026, 12, 1)) is None
    assert iva_st_oficial("1700100", None) is None


def test_tabela_completa():
    from revisor_fiscal.iva_st_sp import carregar
    itens = carregar()["itens"]
    assert len(itens) == 69
    assert all(0 < Decimal(i["iva_st"]) < 200 for i in itens)
