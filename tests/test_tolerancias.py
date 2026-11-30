"""Validação dos parâmetros de triagem e efeito nas regras existentes."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
import hashlib
import json

import pytest

from revisor_fiscal.cadastro import Contexto
from revisor_fiscal.cesta import conferir_art39, conferir_cesta
from revisor_fiscal.icms import conferir_base_icms, conferir_icms, conferir_icms_st
from revisor_fiscal.integridade import conferir_produto, conferir_totais
from revisor_fiscal.llm_analyzer import _preparar_contexto
from revisor_fiscal.lotes_parecer import gerar_por_grupos
from revisor_fiscal.models import Item, Nota, Regime
from revisor_fiscal.reviewer import revisar
from revisor_fiscal.reuso import versao_dados
from revisor_fiscal.tolerancias import PADRAO, Tolerancias


ITEM = Item(1, "Produto sintético", "16010000", None, "10", None, None, "5102",
            "12", None, "100.00", "12.03", base_icms_st="100.00", aliquota_st="18",
            icms_st="6.00", v_prod="100.03", q_com="10", v_un_com="10")
NOTA = Nota("55", "SP", "SP", True, date(2026, 11, 24), "3", (ITEM,), "0",
            finalidade_nfe="1", totais={"vProd": "100.06"})
FLEXIVEL = replace(PADRAO, valor_reais=Decimal("0.05"), totais_reais=Decimal("0.05"),
                  produto_reais=Decimal("0.05"), carga_pontos_pct=Decimal("0.05"))


@pytest.mark.parametrize("campo,unidade,maximo", Tolerancias.LIMITES)
def test_limites(campo: str, unidade: str, maximo: Decimal) -> None:
    assert getattr(replace(PADRAO, **{campo: Decimal(0)}), campo) == 0
    assert getattr(replace(PADRAO, **{campo: maximo}), campo) == maximo
    for invalido in (Decimal("-0.01"), maximo + Decimal("0.01"), Decimal("NaN"), Decimal("Infinity"), 0.01):
        with pytest.raises(ValueError, match=campo):
            replace(PADRAO, **{campo: invalido})


@pytest.mark.parametrize("calcular", [conferir_icms, conferir_base_icms, conferir_icms_st])
def test_tolerancia_em_reais(calcular) -> None:
    argumentos = (ITEM,) if calcular is conferir_icms_st else (ITEM, "1")
    padrao = calcular(*argumentos)
    flexivel = calcular(*argumentos, tolerancias=FLEXIVEL)
    assert (padrao["estado"], flexivel["estado"]) == ("divergente", "verificado")
    assert abs(Decimal(padrao["diferenca"])) == Decimal("0.03")
    assert padrao["calculado"] == flexivel["calculado"]
    assert flexivel["tolerancia"] == ("0.06" if calcular is conferir_base_icms else "0.05")


def test_parcela_relativa_da_base() -> None:
    item = replace(ITEM, base_icms="1000.20", v_prod="1000.00")
    tolerancias = replace(PADRAO, base_relativa_pct=Decimal("0.02"))
    assert conferir_base_icms(item, "1")["estado"] == "divergente"
    assert conferir_base_icms(item, "1", tolerancias=tolerancias)["tolerancia"] == "0.21"
    assert conferir_base_icms(item, "1", tolerancias=tolerancias)["estado"] == "verificado"


def test_tolerancias_de_totais_e_produto_sao_independentes() -> None:
    so_totais = replace(PADRAO, totais_reais=Decimal("0.05"))
    assert conferir_totais(NOTA)
    assert conferir_totais(NOTA, tolerancias=so_totais) == []
    assert conferir_produto(ITEM, tolerancias=so_totais)
    assert conferir_produto(ITEM, tolerancias=FLEXIVEL) == []


def test_carga_nominal_em_pontos_percentuais_preserva_art39_legado() -> None:
    item = replace(ITEM, cst="00", cbenef="SP020030", aliquota="7.03")
    assert any("Diverge dos 7%" in alerta for alerta in conferir_cesta(NOTA, item, Regime.LUCRO_REAL))
    assert not any("Diverge dos 7%" in alerta for alerta in
                   conferir_cesta(NOTA, item, Regime.LUCRO_REAL, tolerancias=FLEXIVEL))
    for carga, esperado in (("12.005", "coincide com"), ("12.006", "difere de"), ("12.030", "difere de")):
        item = replace(item, aliquota=carga)
        argumentos = (NOTA, item, Regime.LUCRO_REAL, Contexto())
        assert any(esperado in alerta for alerta in conferir_art39(*argumentos))
        assert any("coincide com" in alerta for alerta in conferir_art39(*argumentos, tolerancias=FLEXIVEL))


def test_revisar_encaminha_tolerancias_sem_mudar_formula() -> None:
    argumentos = (NOTA, Regime.NORMAL, Regime.LUCRO_REAL)
    padrao = revisar(*argumentos, demonstracao=False)
    relaxado = revisar(*argumentos, demonstracao=False, tolerancias=FLEXIVEL)
    assert padrao.itens[0]["conferencia_icms"]["estado"] == "divergente"
    assert relaxado.itens[0]["conferencia_icms"]["estado"] == "verificado"
    assert any("ICMS destacado" in erro for erro in padrao.erros)
    assert not any("ICMS destacado" in erro for erro in relaxado.erros)


def test_rastreabilidade_distingue_tolerancias_no_parecer_e_na_impressao() -> None:
    legado = {"itens": [{"numero": 1}]}
    padrao = {**legado, "tolerancias": PADRAO.registrar()}
    customizado = {**legado, "tolerancias": FLEXIVEL.registrar()}
    assert versao_dados(legado) == versao_dados(padrao) != versao_dados(customizado)
    assert json.loads(_preparar_contexto(legado))["tolerancias"] == PADRAO.registrar()
    assert json.loads(_preparar_contexto(customizado))["tolerancias"] == FLEXIVEL.registrar()

    class AnalisadorTeste:
        provedor = "teste"
        modelo = "teste"

        def gerar_contextual(self, dados: dict) -> tuple[str, list[str]]:
            return "Parecer de teste", []

    for dados in (padrao, customizado):
        gerar_por_grupos(dados, AnalisadorTeste(), lambda: None)
        parametros = dados["parametros_parecer"]
        assert parametros["premissa_tolerancias"] in parametros["conteudo"]
        assert parametros["sha256"] == hashlib.sha256(parametros["conteudo"].encode()).hexdigest()
    assert padrao["parametros_parecer"]["sha256"] != customizado["parametros_parecer"]["sha256"]


def test_contrato_das_evidencias_de_calculo() -> None:
    resultado = revisar(NOTA, Regime.NORMAL, Regime.LUCRO_REAL,
                       demonstracao=False, tolerancias=FLEXIVEL)
    item = resultado.itens[0]
    esperadas = (
        (item["conferencia_icms"], "+0.03"),
        (item["conferencia_base_icms"], "-0.03"),
        (item["conferencia_icms_st"], "+0.03"),
        (item["conferencia_produto"], "+0.03"),
        (resultado.conferencias_totais["vProd"], "+0.03"),
    )
    for conferencia, diferenca in esperadas:
        evidencia = conferencia["evidencia"]
        assert evidencia.keys() == {
            "formula", "operandos", "esperado", "observado", "diferenca", "diferenca_pct_base",
            "tolerancia", "unidade", "dentro_da_tolerancia", "diferenca_nao_nula",
        }
        assert evidencia["formula"] and evidencia["operandos"]
        assert all(o.keys() == {"campo", "rotulo", "valor", "origem_xml"} for o in evidencia["operandos"])
        assert Decimal(evidencia["diferenca"]) == Decimal(diferenca)
        assert evidencia["diferenca"][0] == diferenca[0]
        assert evidencia["unidade"] == "R$"
        assert evidencia["dentro_da_tolerancia"] is True
        assert evidencia["diferenca_nao_nula"] is True
        assert conferencia["estado"] == "verificado"
    assert Decimal(item["conferencia_icms"]["evidencia"]["diferenca_pct_base"]) == Decimal("0.03")
    assert resultado.conferencias_totais["vProd"]["evidencia"]["diferenca_pct_base"] is None


def test_evidencia_distingue_exato_divergente_e_inconclusivo() -> None:
    divergente = conferir_icms(ITEM, "1")
    assert divergente["estado"] == "divergente"
    assert divergente["evidencia"]["dentro_da_tolerancia"] is False
    assert divergente["evidencia"]["diferenca_nao_nula"] is True
    assert divergente["diferenca"] == "0.03"

    exato = conferir_icms(replace(ITEM, valor_icms="12.00"), "1")["evidencia"]
    assert exato["dentro_da_tolerancia"] is True
    assert exato["diferenca_nao_nula"] is False

    invalido = conferir_icms(replace(ITEM, aliquota="x" * 100), None)
    assert invalido["estado"] == "inconclusivo"
    assert "finNFe" in invalido["motivo"] and "pICMS" in invalido["motivo"]
    campos = {o["campo"]: o["valor"] for o in invalido["evidencia"]["operandos"]}
    assert campos["finNFe"] is None
    assert campos["pICMS"] == "x" * 80 + "…"
    assert invalido["evidencia"]["diferenca"] is None

    fora = conferir_icms_st(replace(ITEM, cst="00"))
    assert fora["estado"] == "fora do recorte"
    assert fora["evidencia"]["esperado"] is None
