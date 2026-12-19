import json

import pytest

from revisor_fiscal.pesquisa_ia import validar


@pytest.mark.parametrize("alteracao", [
    {"indice": False}, {"indice": 0.0}, {"indice": []}, {"decisao": []},
    {"justificativa": ["texto"]}, {"evidencias": ["web", "inventada"]},
    {"evidencias": ["web", 1]}, {"dado_faltante": {}},
])
def test_malformada_nao_decide(alteracao):
    assert executar([alteracao]) == "inconclusivo"


def test_indice_duplicado_ou_fora_do_lote():
    assert executar([{}, {}]) == "inconclusivo"
    assert executar([{}, {"indice": 1}]) == "inconclusivo"
    assert executar([{}, {"indice": -1}]) == "inconclusivo"


def executar(alteracoes):
    alerta = dict(alerta="teste", evidencias=[], codigo="CREDITO_SIMPLES_DIVERGE", severidade="alerta")
    base = dict(indice=0, decisao="correto", justificativa="teste", evidencias=["web"], dado_faltante="")
    bruto = json.dumps({"decisoes": [base | item for item in alteracoes]})
    return validar([alerta], bruto, [{"url": "https://legislacao.fazenda.sp.gov.br"}])[0]["decisao"]
