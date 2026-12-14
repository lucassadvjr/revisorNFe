"""Exclusões da ST em SP em 2026 (Portarias SRE 64/2025, 94/2025, 9/2026, 19/2026, 20/2026 e 34/2026).

Casos tirados das anotações de revogação do texto consolidado da Portaria CAT 68/2019 (PDF enviado pelo usuário).
"""
from dataclasses import replace
from datetime import date, timedelta

import pytest

from revisor_fiscal.st_exclusoes import carregar, conferir_exclusao_st
from tests.test_vigencias import ITEM, _nota

CASOS = [  # (CEST, início, ato) — anexo inteiro ou item avulso
    ("1300100", date(2026, 1, 1), "Portaria SRE 64/2025"),   # Anexo IX, medicamentos
    ("0200100", date(2026, 1, 1), "Portaria SRE 64/2025"),   # Anexo X, bebidas alcoólicas
    ("1701000", date(2026, 1, 1), "Portaria SRE 64/2025"),   # Anexo XVI, item 12
    ("2000100", date(2026, 4, 1), "Portaria SRE 94/2025"),   # Anexo XI, perfumaria e higiene
    ("0300300", date(2026, 7, 1), "Portaria SRE 9/2026"),    # Anexo III, item 3
    ("1002800", date(2026, 7, 1), "Portaria SRE 9/2026"),    # Anexo XVII, item 27
    ("2200100", date(2026, 8, 1), "Portaria SRE 20/2026"),   # Anexo XII, ração "pet"
    ("2108800", date(2026, 8, 1), "Portaria SRE 19/2026"),   # Anexo XXII, item 89, ventiladores
    ("0100100", date(2026, 10, 1), "Portaria SRE 34/2026"),  # Anexo XIV, autopeças
    ("1600100", date(2026, 10, 1), "Portaria SRE 34/2026"),  # Anexo VII, pneus
]


@pytest.mark.parametrize(("cest", "inicio", "ato"), CASOS)
def test_cest_sai_da_st_na_data_do_ato(cest, inicio, ato):
    item = replace(ITEM, ncm="00000000", cest=cest, cst="60", csosn=None, cfop="5405", cbenef=None)
    assert conferir_exclusao_st(_nota(inicio - timedelta(days=1)), item) == []
    [mensagem] = conferir_exclusao_st(_nota(inicio), item)
    assert ato in mensagem and inicio.strftime("%d/%m/%Y") in mensagem


def test_item_ainda_na_st_nao_alerta_em_2026():
    """Refrigerante (03.010.00, item 9 do Anexo III) continua na ST."""
    item = replace(ITEM, ncm="22021000", cest="0301000", cst="60", csosn=None, cfop="5405", cbenef=None)
    assert conferir_exclusao_st(_nota(date(2026, 12, 1)), item) == []


def test_toda_exclusao_tem_cest_de_sete_digitos():
    for e in carregar():
        assert all(len(c) == 7 and c.isdigit() for c in e.get("cest", []))
