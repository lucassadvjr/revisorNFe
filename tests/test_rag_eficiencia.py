"""Avaliação contextual e reaproveitamento de embeddings sem baixar dados privados."""
from dataclasses import replace
from datetime import date

import pytest

from revisor_fiscal.rag.ingestao import Trecho, texto_para_vetor

BASE = Trecho("A", "GO, art. A", "https://appasp.economia.go.gov.br/x", "PMPF unidade", "2026-01-01", None, "GO")
MODELO = "modelo-teste"


class Vet:
    modelo = MODELO
    dimensao = 2

    def __init__(self):
        self.chamadas = []

    def gerar(self, textos, tarefa):
        self.chamadas.append(list(textos))
        return [[1.0, 0.0] for _ in textos]


class Cluster:
    def __init__(self, pontos):
        self.pontos = pontos

    def aliases(self):
        return {"legislacao": "ativa"}

    def percorrer(self, nome):
        assert nome == "ativa"
        yield from self.pontos

    def contar_pontos(self, nome):
        return len(self.pontos)


def _ponto(t=BASE, modelo=MODELO, vetor=None):
    return {"id": t.codigo, "payload": t.payload(modelo), "vector": vetor if vetor is not None else [0.0, 1.0]}


@pytest.mark.parametrize("mudanca", ["nenhuma", "texto", "modelo", "dimensao", "nan", "zero", "duplicado"])
def test_reuso_somente_vetor_identico_e_valido(mudanca):
    from revisor_fiscal.rag.ingestao import gerar_com_reuso
    p = _ponto()
    if mudanca == "texto":
        p["payload"]["texto"] = "outro"
    elif mudanca == "modelo":
        p["payload"]["modelo_embeddings"] = "outro"
    elif mudanca == "dimensao":
        p["vector"] = [1.0]
    elif mudanca == "nan":
        p["vector"] = [float("nan"), 1.0]
    elif mudanca == "zero":
        p["vector"] = [0.0, 0.0]
    pontos = [p, p] if mudanca == "duplicado" else [p]
    vet = Vet()
    novo = replace(BASE, codigo="B", texto="novo dispositivo")
    valores, reusados = gerar_com_reuso([BASE, novo], Cluster(pontos), vet)
    if mudanca == "nenhuma":
        assert reusados == 1
        assert valores == [[0.0, 1.0], [1.0, 0.0]]
        assert vet.chamadas == [[texto_para_vetor(novo)]]
    else:
        assert reusados == 0
        assert valores == [[1.0, 0.0], [1.0, 0.0]]
        assert vet.chamadas == [[texto_para_vetor(BASE), texto_para_vetor(novo)]]


def test_reuso_completo_nao_chama_api():
    from revisor_fiscal.rag.ingestao import gerar_com_reuso
    vet = Vet()
    valores, n = gerar_com_reuso([BASE], Cluster([_ponto()]), vet)
    assert n == 1 and valores == [[0.0, 1.0]] and vet.chamadas == []


PERGUNTAS = [{"id": "g1", "pergunta": "PMPF unidade", "esperado": "A", "origem": "GO",
              "destino": "GO", "emissao": "2026-12-18"}]


def test_busca_contextual_local_exclui_origem_destino_e_futuro():
    from revisor_fiscal.rag.avaliacao import buscar_contextual_local, VetorizadorLexical, avaliar
    trechos = [replace(BASE, uf_emitente="GO"),
               replace(BASE, codigo="B", uf_emitente="SP"),
               replace(BASE, codigo="C", uf_destinatario="SP"),
               replace(BASE, codigo="D", inicio="2027-01-01"),
               replace(BASE, codigo="E", consultado_em="2026-12-17")]
    resp = buscar_contextual_local(PERGUNTAS, trechos, VetorizadorLexical(64), 5)
    assert resp == [["A"]]
    assert avaliar(PERGUNTAS, lambda _: resp)["pass@5"] == 1


def test_busca_contextual_remota_usa_colecao_candidata_e_filtro():
    from revisor_fiscal.rag.avaliacao import buscar_contextual_qdrant
    from revisor_fiscal.rag.recuperador import filtro_da_rota, nota_minima

    class Busca:
        def buscar_lote(self, nome, consultas):
            assert nome == "legislacao_v20"
            assert consultas[0]["filter"] == filtro_da_rota("GO", "GO", date(2026, 12, 18), MODELO)
            assert consultas[0]["score_threshold"] == nota_minima(MODELO)
            assert len(consultas) == 2
            return [[{"payload": {"codigo": "A"}}], [{"payload": {"codigo": "A"}}]]

    assert buscar_contextual_qdrant(PERGUNTAS, Busca(), Vet(), "legislacao_v20", 5) == [["A"]]


@pytest.mark.parametrize("resp", [[], [["A"], ["B"]]])
def test_grader_recusa_resposta_incompleta(resp):
    from revisor_fiscal.rag.avaliacao import avaliar
    with pytest.raises(ValueError, match="resultados"):
        avaliar(PERGUNTAS, lambda _: resp)
