from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest

from revisor_fiscal.homologacao import comparar
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import (
    NAO_CLASSIFICADO, PADROES, REGRAS, classificar, codigo_de, montar_achados, separar_item,
)
from revisor_fiscal.models import Regime
from revisor_fiscal.reviewer import revisar

EXEMPLO = Path(__file__).resolve().parents[1] / "exemplo.xml"


def test_registro_consistente():
    assert all(p.regra in REGRAS for p in PADROES)
    codigos = [p.codigo for p in PADROES]
    assert len(codigos) == len(set(codigos)), "código duplicado"
    for regra in REGRAS.values():
        assert regra.id and regra.descricao and regra.fonte and regra.vigencia
    assert codigo_de("Snapshot CEST: hash da fonte ausente.") == "CEST_SNAPSHOT_PENDENTE"
    assert codigo_de("Snapshot CEST ausente. Atualize com comando.") == "CEST_SNAPSHOT_AUSENTE"
    assert codigo_de("Nenhum candidato CEST localizado no snapshot local para este NCM.") == "CEST_SEM_CANDIDATOS_LOCAL"


@pytest.mark.parametrize("modo", [False, True])
def test_toda_mensagem_do_exemplo_tem_codigo(modo):
    resultado = revisar(ler_nfe(EXEMPLO), Regime.NORMAL, Regime.LUCRO_REAL, demonstracao=modo)
    mensagens = resultado.erros + resultado.alertas
    assert mensagens
    assert [m for m in mensagens if codigo_de(m) == NAO_CLASSIFICADO] == []


def test_classificacao_ignora_prefixo_do_item():
    texto = "Hipótese SP020390, art. 39, inciso IX (carga de 12%). Confirme."
    assert codigo_de(texto) == codigo_de("Item 7: " + texto) == "ART39_HIPOTESE"
    assert separar_item("Item 12: abc") == (12, "abc") and separar_item("abc") == (None, "abc")
    assert classificar("mensagem nova qualquer") == (NAO_CLASSIFICADO, "ESCOPO")


def test_achados_trazem_regra_fonte_e_severidade():
    achados = montar_achados(["Item 2: CFOP 5102 é de entrada."], ["Item 1: Sem vigência carregada para a emissão."])
    erro, alerta = achados
    assert (erro.codigo, erro.regra, erro.item, erro.severidade) == ("CFOP_ENTRADA", "CFOP", 2, "erro")
    assert (alerta.codigo, alerta.item, alerta.severidade) == ("VIGENCIA_AUSENTE", 1, "alerta")
    assert alerta.fonte == REGRAS["VIGENCIA"].fonte


def _resultado(alertas):
    return SimpleNamespace(status="revisada", itens=[{"numero": 1}], alertas=alertas, erros=[])


def test_gabarito_por_codigo_sobrevive_a_mudanca_de_redacao():
    gabarito = {"sha256_xml": "a", "criterios": [
        {"item": 1, "campo": "alerta", "codigo": "ART39_HIPOTESE", "esperado": True}]}
    antigo = _resultado(["Item 1: Hipótese SP020390, art. 39, inciso IX (carga de 12%)."])
    reescrito = _resultado(["Item 1: Hipótese SP020390, art. 39, inciso IX. Redação nova do alerta."])
    assert comparar(antigo, gabarito, "a")["divergencias"] == 0
    assert comparar(reescrito, gabarito, "a")["divergencias"] == 0
    assert comparar(_resultado([]), gabarito, "a")["divergencias"] == 1


def test_gabarito_antigo_por_trecho_continua_valido():
    gabarito = {"sha256_xml": "a", "criterios": [
        {"item": 1, "campo": "alerta", "trecho": "inciso IX", "esperado": True}]}
    assert comparar(_resultado(["Item 1: Hipótese SP020390, inciso IX."]), gabarito, "a")["divergencias"] == 0


@pytest.mark.parametrize("criterio", [
    {"trecho": "a", "codigo": "B"}, {}, {"codigo": " "},
])
def test_criterio_exige_exatamente_um_entre_codigo_e_trecho(criterio):
    gabarito = {"sha256_xml": "a", "criterios": [{"item": 1, "campo": "alerta", "esperado": True, **criterio}]}
    with pytest.raises(ValueError):
        comparar(_resultado([]), gabarito, "a")
