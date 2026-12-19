"""Contexto editorial de busca separado da fonte legal e reuso seguro."""
from dataclasses import replace
from pathlib import Path

import pytest

from revisor_fiscal.rag.ingestao import Trecho, ler_corpus, validar, texto_para_vetor, gerar_com_reuso

BASE = Trecho("A", "Art. 2", "https://appasp.economia.go.gov.br/x",
              "Entra em vigor na data de sua publicação.", "2026-01-01", None, "GO")
CONTEXTO = "Vigência da tabela cBenef da NF-e"
RAIZ = Path(__file__).resolve().parents[1]


def test_contexto_indexado_sem_alterar_texto_literal():
    trecho = replace(BASE, contexto_busca=CONTEXTO)
    assert CONTEXTO in texto_para_vetor(trecho)
    assert BASE.texto in texto_para_vetor(trecho)
    assert trecho.payload("m")["texto"] == BASE.texto
    assert trecho.payload("m")["contexto_busca"] == CONTEXTO


def test_compatibilidade_trecho_sem_contexto():
    assert texto_para_vetor(BASE) == f"{BASE.dispositivo}\n{BASE.texto}"
    assert "contexto_busca" not in BASE.payload("m")


@pytest.mark.parametrize("valor", [None, 1, [], " " * 2, "x" * 301, "x\n y", "x\x00y"])
def test_contexto_invalido(valor):
    with pytest.raises(ValueError, match="contexto_busca"):
        validar(replace(BASE, contexto_busca=valor))


@pytest.mark.parametrize("anterior,novo,reuso", [
    ("", "", True), ("", CONTEXTO, False), (CONTEXTO, CONTEXTO, True),
    (CONTEXTO, "outro tema", False), (CONTEXTO, "", False),
])
def test_reuso_considera_todo_texto_indexado(anterior, novo, reuso):
    class Cluster:
        def aliases(self):
            return {"legislacao": "ativa"}
        def percorrer(self, nome):
            yield {"payload": replace(BASE, contexto_busca=anterior).payload("m"), "vector": [1., 0.]}
        def contar_pontos(self, nome):
            return 1

    class Vet:
        modelo = "m"
        dimensao = 2
        def gerar(self, textos, tarefa):
            assert not reuso
            assert textos == [texto_para_vetor(replace(BASE, contexto_busca=novo))]
            return [[0., 1.]]

    vetores, n = gerar_com_reuso([replace(BASE, contexto_busca=novo)], Cluster(), Vet())
    assert n == int(reuso)
    assert vetores == ([[1., 0.]] if reuso else [[0., 1.]])


def test_trechos_go_tem_contexto_explicitamente_separado():
    trechos = ler_corpus(RAIZ / "corpus" / "legislacao-go")
    assert len(trechos) >= 40
    assert all(t.contexto_busca and t.texto and t.url for t in trechos)
