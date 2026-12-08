"""Matriz de cenários (tools/matriz_cenarios.py) e as correções que ela revelou."""
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from matriz_cenarios import avaliar, cenarios, cenarios_cfop  # noqa: E402

from revisor_fiscal.entrada import orientar_entrada  # noqa: E402
from revisor_fiscal.interestadual import difal_contribuinte, mva_equivalentes  # noqa: E402
from revisor_fiscal.models import Item, Nota, Regime  # noqa: E402
from revisor_fiscal.regras import codigo_de  # noqa: E402
from revisor_fiscal.reviewer import revisar  # noqa: E402

CENARIOS = list(cenarios())


def test_matriz_tem_todas_as_combinacoes():
    assert len(CENARIOS) == 294
    rotulos = {r for r, _, _ in CENARIOS}
    assert "inter CSOSN 500 ativo finNFe 1" in rotulos and "interna CST 51 revenda finNFe 4" in rotulos


@pytest.mark.parametrize("rotulo,nota,finalidade", CENARIOS, ids=[c[0] for c in CENARIOS])
def test_cenario_sem_lacuna(rotulo, nota, finalidade):
    assert avaliar(rotulo, nota, finalidade) == []


def _entrada(item, finalidade, uf="SP"):
    dados = {"status": "revisada", "uf_emitente": uf, "uf_destinatario": "SP", "finalidade_compra": finalidade,
             "regime_destinatario": "lucro_real", "itens": [item]}
    return orientar_entrada(dados)["itens"][0]


@pytest.mark.parametrize("item,finalidade,trecho", [
    ({"cst": "10", "cfop": "5403", "icms_st": "72.00", "valor_icms": "180.00"}, "ativo", "CIAP"),
    ({"cst": "10", "cfop": "5403", "icms_st": "72.00", "valor_icms": "180.00"}, "revenda", "saída subsequente"),
    ({"cst": "51", "cfop": "5102", "valor_icms": "0.00"}, "revenda", "ICMS diferido"),
    ({"csosn": "900", "cfop": "5102", "valor_icms": "180.00"}, "revenda", "LC 123/2006, art. 23"),
    ({"csosn": "900", "cfop": "5102", "valor_icms": "180.00", "credito_simples": "12.50"}, "revenda", "Crédito do Simples"),
])
def test_credito_corrigido(item, finalidade, trecho):
    base = {"numero": 1, "descricao": "X", "v_prod": "1000.00", "q_com": "1", "u_com": "UN"}
    assert trecho in _entrada({**base, **item}, finalidade)["credito"]


@pytest.mark.parametrize("item,esperado", [
    ({"cst": "40"}, "DIFAL não estimado"),
    ({"cst": "51", "base_icms": "1000.00", "valor_icms": "0.00"}, "DIFAL não estimado"),
    ({"cst": "20", "base_icms": "666.70", "valor_icms": "80.00", "reducao": "33.33"}, "Base reduzida na origem"),
    ({"csosn": "102"}, "alíquota interestadual de 12%"),
])
def test_difal_por_situacao_na_origem(item, esperado):
    assert esperado in difal_contribuinte({"v_prod": "1000.00", "origem": "0", **item})["texto"]
    assert difal_contribuinte({"v_prod": "1000.00", "cst": "00"}) is None


def test_mva_ajustada_reproduz_exemplo_da_sefaz_sp():
    leitura = mva_equivalentes({"mva_st": "42.00", "aliquota": "12.00", "aliquota_st": "18.00"})
    assert leitura["ajustada_se_original"] == "52.39"
    assert mva_equivalentes({"mva_st": "52.39", "aliquota": "12.00", "aliquota_st": "18.00"})["original_se_ajustada"] == "42.00"
    assert "52,39%" in leitura["texto"] or "42%" in leitura["texto"]
    assert mva_equivalentes({"mva_st": "40", "aliquota": "18", "aliquota_st": "18"}) is None


def test_revisao_interestadual_com_st_e_diferimento():
    item = Item(1, "PRODUTO", "21069090", "1700100", "10", None, None, "6403", "12.00", None, "1000.00", "120.00",
                origem="0", v_prod="1000.00", q_com="1", u_com="UN", grupo_icms="ICMS10", base_icms_st="1523.90",
                mva_st="52.39", aliquota_st="18.00", icms_st="154.30", modalidade_base_st="4")
    nota = Nota("55", "MG", "SP", True, date(2026, 11, 20), "3", (item,), ind_final="0")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
    assert resultado.itens[0]["conferencia_mva_interestadual"]["original_se_ajustada"] == "42.00"
    passos = [p["titulo"] for p in resultado.memoria_calculo["itens"][0]["passos"]]
    assert "MVA em operação interestadual" in passos
    diferido = replace(item, cst="51", grupo_icms="ICMS51", cfop="6102", icms_st=None, base_icms_st=None, mva_st=None,
                       aliquota_st=None, cest=None, valor_icms="0.00")
    resultado = revisar(replace(nota, itens=(diferido,)), Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False,
                        hoje=date(2026, 11, 30))
    assert "DIFERIMENTO_INTERESTADUAL" in {codigo_de(a) for a in resultado.alertas}


ESPECIAIS = list(cenarios_cfop())


@pytest.mark.parametrize("rotulo,nota,finalidade,esperado", ESPECIAIS, ids=[c[0] for c in ESPECIAIS])
def test_cfop_especial(rotulo, nota, finalidade, esperado):
    assert avaliar(rotulo, nota, finalidade) == []


def test_transferencia_e_nao_contribuinte():
    base = {"numero": 1, "descricao": "X", "v_prod": "1000.00", "q_com": "1", "u_com": "UN", "cst": "41"}
    entrada = _entrada({**base, "cfop": "5152"}, "revenda")
    assert entrada["cfop_entrada"] == "1.152" and "LC 204/2023" in entrada["motivo"]
    item = Item(1, "PRODUTO", "21069090", None, "00", None, None, "6108", "18.00", None, "1000.00", "180.00",
                origem="0", v_prod="1000.00", q_com="1", u_com="UN", grupo_icms="ICMS00")
    nota = Nota("55", "MG", "SP", True, date(2026, 11, 20), "3", (item,), ind_final="1", ind_ie_destinatario="9")
    resultado = revisar(nota, Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=False, hoje=date(2026, 11, 30))
    assert "NAO_CONTRIBUINTE" in {codigo_de(a) for a in resultado.alertas}
