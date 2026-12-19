from dataclasses import replace
from pathlib import Path

import pytest

from revisor_fiscal.credito_simples import conferir_credito_simples, alertas_credito_simples
from revisor_fiscal.entrada import _credito_simples
from revisor_fiscal.integridade import conferir_totais
from revisor_fiscal.parser import ler_nfe
from revisor_fiscal.regras import codigo_de


@pytest.fixture
def nota():
    return ler_nfe(Path(__file__).resolve().parents[1] / "exemplo.xml")


@pytest.mark.parametrize("csosn", ["101", "201"])
@pytest.mark.parametrize("p,v", [("-2", "-2"), (None, "2"), ("abc", "2"), ("2", "abc"), ("2", None), ("NaN", "2")])
def test_credito_inseguro(nota, csosn, p, v):
    dados = dict(csosn=csosn, percentual_credito=p, credito_simples=v, v_prod="100")
    conf = conferir_credito_simples(replace(nota.itens[0], **dados))
    assert conf["estado"] != "verificado"
    assert alertas_credito_simples(conf)
    for item in (dados, dict(dados, conferencia_credito_simples=conf)):
        assert "permitido" not in _credito_simples(item, "revenda")


@pytest.mark.parametrize("campo", ["vBC", "vICMS", "vBCST", "vFCP", "vIPI", "vProd"])
def test_total_invalido(nota, campo):
    mensagens = conferir_totais(replace(nota, totais={campo: "abc"}))
    assert [codigo_de(m) for m in mensagens] == ["TOTAL_INCONCLUSIVO"]


def test_icms_sem_total(nota):
    item = replace(nota.itens[0], valor_icms="12")
    mensagens = conferir_totais(replace(nota, itens=[item], totais={"vNF": "100"}))
    assert any("vICMS inconclusivo" in m for m in mensagens)
