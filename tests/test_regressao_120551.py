"""Regressão da NF-e 120551 (bebidas SP→SP, modBCST 5) e cenários sintéticos do ICMS-ST e da regra dos 90%."""
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
import time

import pytest

from revisor_fiscal.icms import conferir_icms_st
from revisor_fiscal.models import Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.pmpf import indicio_modalidade_st, recalcular_por_iva
from revisor_fiscal.regras import classe_de, consolidar_achados
from revisor_fiscal.reviewer import revisar

FIXTURE = Path(__file__).parent / "fixtures" / "nfe_reais_anonimizadas" / "nfe_sp_bebidas_120551.xml"


@pytest.fixture(scope="module")
def nota():
    return ler_nfe(FIXTURE)


@pytest.fixture(scope="module")
def resultado(nota):
    return revisar(nota, Regime.NORMAL, Regime.NORMAL)


def test_fixture_nao_traz_identificacao_original():
    texto = FIXTURE.read_text(encoding="utf-8")
    for dado in ("07526557008194", "00772675000159", "40163494860", "Ambev", "HORTIFRUTI", "Signature"):
        assert dado not in texto


def test_item_15_st_bruto_negativo_nao_e_divergencia(resultado):
    st = resultado.itens[14]["conferencia_icms_st"]
    assert (st["icms_presumido"], st["icms_proprio_deduzido"], st["st_bruto"]) == ("10.90", "11.19", "-0.29")
    assert (st["calculado"], st["estado"], st["resultado_negativo"]) == ("0.00", "verificado", "sim")
    assert not any(a["codigo"] == "ICMS_ST_DIVERGENTE" for a in resultado.achados)


def test_st_positivo_e_divergente(nota):
    item = nota.itens[2]  # item 3: 171.84 × 20% − 20.68 = 13.69
    assert conferir_icms_st(item)["estado"] == "verificado"
    errado = conferir_icms_st(replace(item, icms_st="15.00"))
    assert (errado["estado"], errado["diferenca"]) == ("divergente", "1.31")


def test_st_zero_com_bruto_positivo_diverge(nota):
    item = replace(nota.itens[2], icms_st="0.00")
    assert conferir_icms_st(item)["estado"] == "divergente"


def test_item_15_indicio_de_modalidade(resultado):
    modalidade = resultado.itens[14]["conferencia_modalidade_st"]
    assert (modalidade["valor_operacao"], modalidade["referencia_implicita"], modalidade["proporcao"]) == (
        "57.58", "54.48", "105.69")
    assert modalidade["referencia_unitaria_implicita"] == "4.5400"
    assert modalidade["estado"] == "inconclusivo"
    indicios = [a for a in resultado.achados if a["codigo"] == "ST_MODALIDADE_INDICIO"]
    assert sorted(a["item"] for a in indicios) == [15, 45]


@pytest.mark.parametrize("valor, estado", [("89.99", "verificado"), ("90.00", "inconclusivo"), ("90.01", "inconclusivo")])
def test_limite_de_90_por_cento(nota, valor, estado):
    item = replace(nota.itens[14], v_prod=valor, v_outro=None, v_ipi=None, base_icms_st="100.00")
    assert indicio_modalidade_st(nota, item)["estado"] == estado


def test_indicio_fora_do_recorte(nota):
    assert indicio_modalidade_st(nota, replace(nota.itens[14], modalidade_base_st="4")) is None
    assert indicio_modalidade_st(nota, replace(nota.itens[14], ncm="22029100")) is None
    assert indicio_modalidade_st(nota, replace(nota.itens[14], cfop="5102")) is None


def test_recalculo_por_iva_hipotetico():
    memoria = recalcular_por_iva(Decimal("57.58"), Decimal("140"), Decimal("20"), Decimal("11.19"), Decimal("2"))
    assert memoria == {"valor_operacao": "57.58", "iva_st": "140.00", "base_st": "138.19", "icms_presumido": "27.64",
                       "icms_proprio": "11.19", "icms_st": "16.45", "fcp_st": "2.76", "st_mais_fcp": "19.21"}
    assert recalcular_por_iva(Decimal("10"), Decimal("0"), Decimal("18"), Decimal("5"))["icms_st"] == "0.00"


def test_consolidacao_por_causa_raiz(resultado):
    consolidacao = resultado.consolidacao
    assert consolidacao["ocorrencias"] == len(resultado.achados)
    assert consolidacao["irregularidades_comprovadas"] == 0
    assert consolidacao["impacto_potencial"] is None
    pis = next(c for c in consolidacao["causas"] if c["codigo"] == "PIS_COFINS_NCM_CONDICAO")
    assert pis["ocorrencias"] == 51 and pis["classe"] == "informação complementar necessária"
    assert sum(consolidacao["por_classe"].values()) == consolidacao["ocorrencias"]


def test_classes_nao_marcam_cobertura_como_irregularidade():
    assert classe_de("PMPF_FORA_RECORTE", "cobertura") == "cobertura legislativa insuficiente"
    assert classe_de("ICMS_ST_DIVERGENTE", "erro") == "divergência matemática"
    assert classe_de("ST_MODALIDADE_INDICIO", "alerta") == "indício de irregularidade jurídica"
    assert consolidar_achados([])["causas_distintas"] == 0


def test_modbcst_fora_do_leiaute(nota):
    nota_invalida = replace(nota, itens=(replace(nota.itens[14], modalidade_base_st="9"),))
    achados = revisar(nota_invalida, Regime.NORMAL, Regime.NORMAL).achados
    assert any(a["codigo"] == "MODBCST_INVALIDO" for a in achados)


def test_desempenho_nota_com_muitos_itens(nota):
    grande = replace(nota, itens=tuple(replace(i, numero=n) for n, i in enumerate(nota.itens * 6, 1)))
    inicio = time.perf_counter()
    revisar(grande, Regime.NORMAL, Regime.NORMAL)
    assert time.perf_counter() - inicio < 15
