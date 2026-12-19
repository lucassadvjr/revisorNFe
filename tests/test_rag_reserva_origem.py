"""Evita que o corpus do destino monopolize a busca da operação GO→SP."""
from datetime import date

import pytest

from revisor_fiscal.rag.recuperador import filtro_da_rota


def _ponto(codigo, score=0.9):
    return {"payload": {"codigo": codigo}, "score": score}


@pytest.mark.parametrize("geral,origem,limite,esperado", [
    (["SP1","SP2","SP3","SP4"], ["GO1","GO2"], 4, ["SP1","GO1","GO2","SP2"]),
    (["GO1","SP1","SP2","SP3"], ["GO1","GO2"], 4, ["GO1","GO2","SP1","SP2"]),
    (["SP1","SP2","SP3","SP4"], [], 4, ["SP1","SP2","SP3","SP4"]),
    ([], ["GO1","GO2","GO3"], 4, ["GO1","GO2","GO3"]),
    (["SP1","GO1","SP2","GO2"], ["GO1","GO2"], 1, ["SP1"]),
])
def test_reserva_preserva_primeiro_global_e_nao_duplica(geral, origem, limite, esperado):
    from revisor_fiscal.rag.recuperador import mesclar_origem
    resp = mesclar_origem(list(map(_ponto, geral)), list(map(_ponto, origem)), limite)
    assert [p["payload"]["codigo"] for p in resp] == esperado


@pytest.mark.parametrize("origem", ["GO", "SP", "MG"])
def test_consulta_de_origem_mesmo_vetor_e_filtros(origem):
    from revisor_fiscal.rag.recuperador import buscar_com_reserva_origem

    class Cliente:
        def buscar_lote(self, nome, consultas):
            assert nome == "candidata"
            assert len(consultas) == (2 if origem == "GO" else 1)
            assert consultas[0] == base
            if origem == "GO":
                assert consultas[1]["query"] == base["query"]
                assert consultas[1]["score_threshold"] == base["score_threshold"]
                assert consultas[1]["filter"]["must"] == base["filter"]["must"] + [
                    {"key": "uf_emitente", "match": {"value": "GO"}}]
                return [[_ponto("SP1"), _ponto("SP2"), _ponto("SP3")], [_ponto("GO1")]]
            return [[_ponto("SP1"), _ponto("SP2"), _ponto("SP3")]]

    base = {"query": [1, 0], "filter": filtro_da_rota(origem, "SP", date(2026, 12, 17), "m"),
            "limit": 3, "score_threshold": 0.37}
    [resp] = buscar_com_reserva_origem(Cliente(), "candidata", [base], [origem])
    assert [p["payload"]["codigo"] for p in resp] == (
        ["SP1","GO1","SP2"] if origem == "GO" else ["SP1","SP2","SP3"])
