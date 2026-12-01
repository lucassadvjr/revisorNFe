"""Memória de cálculo: contas escritas com os valores do XML."""
from datetime import date
from pathlib import Path

from revisor_fiscal.memoria_calculo import moeda, passos_nota
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.reviewer import revisar

FIXTURES = Path(__file__).parent / "fixtures"


def _memoria(nome):
    nota = ler_nfe(FIXTURES / nome)
    return revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30)).memoria_calculo


def test_moeda_brasileira():
    assert moeda("1234.5") == "R$ 1.234,50" and moeda("-0.01") == "R$ -0,01"


def test_nota_de_cerveja_mostra_cada_conta_e_confere_tudo():
    memoria = _memoria("st_pauta_ibscbs.xml")
    assert set(memoria["resumo"]) == {"confere"}
    passos = {p["titulo"]: p for p in memoria["itens"][0]["passos"]}
    assert passos["Base de cálculo do ICMS"]["formula"] == "Base integral: R$ 37,54 (vProd) + R$ 0,57 (vOutro) = R$ 38,11"
    assert passos["ICMS próprio"]["formula"] == "R$ 38,11 × 20% = R$ 7,62"
    assert passos["ICMS-ST"]["formula"] == "R$ 54,81 × 20% − R$ 7,62 (ICMS próprio) = R$ 3,34"
    assert passos["CBS"]["xml"] == "R$ 0,25"
    vnf = next(p for p in memoria["nota"] if p["titulo"] == "Total da nota (vNF)")
    assert vnf["calculado"] == "R$ 192,94" and vnf["estado"] == "confere"


def test_predbc_invertido_explica_as_duas_cargas():
    passos = {p["titulo"]: p for p in _memoria("predbc_invertido.xml")["itens"][2]["passos"]}
    carga = passos["Carga tributária do item"]
    assert carga["estado"] == "diverge" and "Efetiva: R$ 16,71 ÷ R$ 139,20 = 12%" in carga["formula"]
    assert "33,33%" in carga["observacao"]


def test_total_divergente():
    itens = [{"numero": 1, "v_prod": "10.00", "ind_tot": "1"}, {"numero": 2, "v_prod": "5.00", "ind_tot": "0"}]
    passo, = [p for p in passos_nota(itens, {"vProd": "15.00"}) if p["titulo"].startswith("Total · Produtos")]
    assert passo["estado"] == "diverge" and passo["diferenca"] == "R$ 5,00"
