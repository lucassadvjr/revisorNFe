"""Limites do ICMS desonerado (revisor_fiscal.desoneracao) e sua passagem pelo motor e pelo Gemini."""
from dataclasses import replace
from datetime import date
from io import BytesIO
from pathlib import Path

import pytest

from revisor_fiscal.desoneracao import alertas_desoneracao, conferir_desoneracao
from revisor_fiscal.models import Item, Regime
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import codigo_de
from revisor_fiscal.reviewer import revisar

SINTETICOS = Path(__file__).parent / "fixtures" / "xml_sinteticos"
HOJE = date(2026, 12, 13)


def _item(**campos) -> Item:
    base = Item(1, "ITEM", "07108000", None, "40", None, None, "5102", v_prod="100.00")
    return replace(base, **campos)


def test_sem_desoneracao_nao_se_aplica():
    assert conferir_desoneracao(_item()) is None


def test_desoneracao_dentro_dos_limites():
    conferencia = conferir_desoneracao(_item(v_icms_deson="18.00", mot_des_icms="9", ind_deduz_deson="1"))
    assert conferencia["estado"] == "verificado" and alertas_desoneracao(conferencia) == []


@pytest.mark.parametrize("campos, trecho", [
    ({"cst": "00", "v_icms_deson": "5.00", "mot_des_icms": "9"}, "CST 00"),
    ({"v_icms_deson": "5.00"}, "sem motDesICMS"),
    ({"mot_des_icms": "9"}, "sem vICMSDeson"),
    ({"v_icms_deson": "5.00", "mot_des_icms": "2"}, "motDesICMS 2"),
    ({"v_icms_deson": "150.00", "mot_des_icms": "9"}, "maior que o valor da operação R$ 100.00"),
    ({"v_icms_deson": "-1.00", "mot_des_icms": "9"}, "negativo"),
    ({"v_icms_deson": "5.00", "mot_des_icms": "9", "ind_deduz_deson": "2"}, "indDeduzDeson 2"),
])
def test_limites_violados_viram_alerta_com_codigo(campos, trecho):
    conferencia = conferir_desoneracao(_item(**campos))
    assert conferencia["estado"] == "divergente"
    (alerta,) = alertas_desoneracao(conferencia)
    assert trecho in alerta and codigo_de(alerta) == "DESONERACAO_LIMITE"


def _nota(grupo: str, total: str = ""):
    texto = (SINTETICOS / "cst_40.xml").read_text(encoding="utf-8")
    texto = texto.replace("<CST>40</CST>", "<CST>40</CST>" + grupo)
    texto = texto.replace("<vProd>100.00</vProd></ICMSTot>", "<vProd>100.00</vProd>" + total + "</ICMSTot>")
    return ler_nfe(BytesIO(texto.encode()))


def _saida(nota):
    return revisar(nota, Regime.LUCRO_REAL, Regime.LUCRO_REAL, hoje=HOJE).para_saida(nota)


def test_motor_e_pesquisa_do_gemini():
    from revisor_fiscal.pesquisa_ia import montar_pacote
    dados = _saida(_nota("<vICMSDeson>150.00</vICMSDeson><motDesICMS>9</motDesICMS>"))
    assert dados["itens"][0]["cobertura"]["ICMS desonerado (limites)"] == "divergente"
    alerta = next(a for a in dados["alertas"] if codigo_de(a) == "DESONERACAO_LIMITE")
    (pacote,), fora = montar_pacote(dados, [alerta])
    assert fora == [] and "motDesICMS" in pacote["pergunta"]


def test_motor_marca_verificado_e_soma_o_total_desonerado():
    dados = _saida(_nota("<vICMSDeson>18.00</vICMSDeson><motDesICMS>9</motDesICMS>", "<vICMSDeson>20.00</vICMSDeson>"))
    assert dados["itens"][0]["cobertura"]["ICMS desonerado (limites)"] == "verificado"
    assert not any(codigo_de(a) == "DESONERACAO_LIMITE" for a in dados["alertas"])
    assert any(a.startswith("ICMSTot/vICMSDeson R$ 20.00 difere da soma dos itens R$ 18.00") for a in dados["alertas"])
