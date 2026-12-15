"""Embeddings Gemini: HTTP 429 (limite por minuto) espera e tenta de novo, com teto de tentativas."""
import json

import pytest

from revisor_fiscal import embeddings
from revisor_fiscal.embeddings import EmbeddingsGemini, EmbeddingsIndisponiveis


def _conexao(status_seq):
    estados = iter(status_seq)

    class Conexao:
        def __init__(self, host, timeout):
            pass

        def request(self, metodo, rota, corpo, cabecalhos):
            self.n = len(json.loads(corpo)["requests"])
            self.status = next(estados)

        def getresponse(self):
            return self

        def getheader(self, nome, padrao=None):
            return "7" if nome.lower() == "retry-after" else padrao

        def read(self, *_):
            return json.dumps({"embeddings": [{"values": [1.0, 0.0]}] * self.n}).encode()

        def close(self):
            pass
    return Conexao


def test_429_espera_retry_after_e_repete(monkeypatch):
    esperas = []
    monkeypatch.setattr(embeddings, "HTTPSConnection", _conexao([429, 429, 200]))
    cliente = EmbeddingsGemini("chave", dimensao=2, esperar=esperas.append)
    assert len(cliente.gerar(["a", "b"])) == 2
    assert esperas == [7, 7]


def test_429_desiste_depois_do_teto(monkeypatch):
    esperas = []
    monkeypatch.setattr(embeddings, "HTTPSConnection", _conexao([429] * 10))
    cliente = EmbeddingsGemini("chave", dimensao=2, esperar=esperas.append, tentativas=3)
    with pytest.raises(EmbeddingsIndisponiveis, match="limite"):
        cliente.gerar(["a"])
    assert len(esperas) == 2


def test_outro_erro_nao_repete(monkeypatch):
    esperas = []
    monkeypatch.setattr(embeddings, "HTTPSConnection", _conexao([400, 200]))
    with pytest.raises(EmbeddingsIndisponiveis, match="400"):
        EmbeddingsGemini("chave", dimensao=2, esperar=esperas.append).gerar(["a"])
    assert esperas == []


def test_tamanho_do_lote_configuravel(monkeypatch):
    enviados = []
    base = _conexao([200] * 10)

    class Conexao(base):
        def request(self, metodo, rota, corpo, cabecalhos):
            super().request(metodo, rota, corpo, cabecalhos)
            enviados.append(self.n)

    monkeypatch.setattr(embeddings, "HTTPSConnection", Conexao)
    assert len(EmbeddingsGemini("chave", dimensao=2, lote=20).gerar(["a"] * 45)) == 45
    assert enviados == [20, 20, 5]
