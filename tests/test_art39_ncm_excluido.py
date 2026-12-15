"""SP020390 declarado em NCM fora do art. 39 (ex.: suco de laranja 2009.1, exceção do inciso XIII) não pode passar calado.

Caso real: NF-e Spal 25015018 (13/12/2026), item 25 "Del Valle 100% Laranja 1L", NCM 20091200, CST 20, pRedBC 33,33.
Fonte: RICMS/SP, Anexo II, art. 39, XIII (https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx).
"""
from datetime import date

from revisor_fiscal.cadastro import Contexto
from revisor_fiscal.cesta import conferir_art39
from revisor_fiscal.models import Item, Nota, Regime


def _caso(ncm: str, cbenef: str | None = "SP020390"):
    item = Item(25, "Del Valle 100% Laranja 1L 06un", ncm, None, "20", None, cbenef, "5102", "18", "33.33")
    nota = Nota("55", "SP", "SP", True, date(2026, 12, 13), "3", (item,), "0")
    return " ".join(conferir_art39(nota, item, Regime.LUCRO_REAL, Contexto()))


def test_suco_de_laranja_com_sp020390_e_apontado():
    texto = _caso("20091200")
    assert "SP020390" in texto and "2009.1" in texto and "an2art039" in texto


def test_ncm_fora_de_todo_inciso_com_sp020390_e_apontado():
    assert "nenhum inciso" in _caso("99999999")


def test_sem_cbenef_e_ncm_fora_continua_silencioso():
    assert _caso("20091200", None) == ""
