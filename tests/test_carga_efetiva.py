"""Carga efetiva × declarada e pRedBC preenchido com a base aplicada."""
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from revisor_fiscal.cbenef import carregar_edicoes
from revisor_fiscal.icms import conferir_carga
from revisor_fiscal.models import Item, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar

RAIZ = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).parent / "fixtures" / "predbc_invertido.xml"
ITEM = Item(1, "PRODUTO", "07032090", None, "20", None, "SP020030", "5102",
            aliquota="18.00", reducao="61.11", base_icms="120.40", valor_icms="21.67", v_prod="309.60")


def _revisar():
    nota = ler_nfe(FIXTURE)
    edicoes = carregar_edicoes(RAIZ / "cbenef-sp-20260901.json")
    return revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False,
                   edicoes_cbenef=edicoes, hoje=date(2026, 11, 30))


def _codigos(resultado, numero):
    prefixo = f"Item {numero}: "
    return [codigo_de(a) for a in resultado.alertas + resultado.erros if a.startswith(prefixo)]


def test_carga_coerente_quando_percentuais_explicam_o_destaque():
    carga = conferir_carga(ITEM)
    assert carga["estado"] == "coerente"
    assert carga["carga_efetiva"] == "7.00"
    assert carga["carga_nominal"] == "7.00"


def test_predbc_invertido_identificado_com_reducao_coerente():
    carga = conferir_carga(replace(ITEM, reducao="38.89"))
    assert carga["estado"] == "predbc_invertido"
    assert carga["carga_efetiva"] == "7.00"
    assert carga["carga_nominal"] == "11.00"
    assert carga["predbc_esperado"] == "61.11"


def test_carga_divergente_sem_padrao_de_inversao():
    carga = conferir_carga(replace(ITEM, reducao="50.00"))
    assert carga["estado"] == "divergente"


@pytest.mark.parametrize("campos", [{"cst": "40"}, {"valor_icms": None}, {"v_prod": "abc"}, {"csosn": "101"}])
def test_carga_fora_do_recorte_ou_sem_dados(campos):
    assert conferir_carga(replace(ITEM, **campos)) is None


def test_nota_8973_um_achado_por_item_em_vez_de_base_e_carga_divergentes():
    resultado = _revisar()
    for numero in (1, 2, 3):
        codigos = _codigos(resultado, numero)
        assert codigos.count("PREDBC_INVERTIDO") == 1
        assert "BASE_ICMS_DIVERGENTE" not in codigos
    itens = {i["numero"]: i for i in resultado.itens}
    assert itens[1]["carga_efetiva_xml"] == "7.00"
    assert itens[3]["carga_efetiva_xml"] == "12.00"
    assert itens[1]["cobertura"]["Carga efetiva × declarada"] == "divergente"


def test_alho_com_carga_efetiva_da_cesta_nao_abre_hipotese_do_art39():
    codigos = _codigos(_revisar(), 1)
    assert "CESTA_CARGA_DIVERGE_7" not in codigos
    assert not [c for c in codigos if c.startswith("ART39")]


def test_cebola_com_carga_efetiva_de_12_aponta_o_art39():
    resultado = _revisar()
    mensagem = next(a for a in resultado.alertas
                    if a.startswith("Item 3: ") and codigo_de(a) == "CESTA_CARGA_DIVERGE_7")
    assert "Carga efetiva de 12.00%" in mensagem
    assert "art. 39 (SP020390)" in mensagem
