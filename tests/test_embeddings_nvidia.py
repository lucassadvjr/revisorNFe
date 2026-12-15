"""Embeddings NVIDIA (integrate.api.nvidia.com/v1/embeddings) para o RAG, alternativa ao limite diário do Gemini."""
import json

import pytest

from revisor_fiscal import embeddings
from revisor_fiscal.embeddings import EmbeddingsIndisponiveis, EmbeddingsNvidia


def _fake(monkeypatch, status=(200,) * 20, dim=4):
    enviados, estados = [], iter(status)

    class Conexao:
        def __init__(self, host, timeout=None):
            self.host = host

        def request(self, metodo, rota, corpo, cabecalhos):
            enviados.append({"host": self.host, "rota": rota, "corpo": json.loads(corpo), "cab": cabecalhos})
            self.status = next(estados)

        def getresponse(self):
            return self

        def getheader(self, nome, padrao=None):
            return "3" if nome.lower() == "retry-after" else padrao

        def read(self, *_):
            n = len(enviados[-1]["corpo"]["input"])
            # fora de ordem de propósito: a API devolve "index"
            return json.dumps({"data": [{"index": i, "embedding": [float(i + 1)] + [0.0] * (dim - 1)}
                                        for i in reversed(range(n))]}).encode()

        def close(self):
            pass

    monkeypatch.setattr(embeddings, "HTTPSConnection", Conexao)
    return enviados


def test_requisicao_modelo_tipo_e_dimensao(monkeypatch):
    enviados = _fake(monkeypatch)
    vetores = EmbeddingsNvidia("nvapi-x", dimensao=4).gerar(["a", "b"], "RETRIEVAL_QUERY")
    [e] = enviados
    assert e["host"] == "integrate.api.nvidia.com" and e["rota"] == "/v1/embeddings"
    assert e["cab"]["Authorization"] == "Bearer nvapi-x"
    assert e["corpo"]["model"] == "nvidia/nemotron-3.5-embed-1b" and e["corpo"]["input_type"] == "query"
    assert e["corpo"]["dimensions"] == 4 and e["corpo"]["truncate"] == "END"
    assert [v[0] for v in vetores] == [1.0, 2.0]          # reordenado pelo index


def test_documento_vira_passage_e_lote_de_50(monkeypatch):
    enviados = _fake(monkeypatch)
    EmbeddingsNvidia("nvapi-x", dimensao=4).gerar(["t"] * 120)
    assert [len(e["corpo"]["input"]) for e in enviados] == [50, 50, 20]
    assert enviados[0]["corpo"]["input_type"] == "passage"
    assert EmbeddingsNvidia("nvapi-x").modelo == "nvidia/nemotron-3.5-embed-1b"


def test_429_repete_e_401_explica(monkeypatch):
    esperas = []
    _fake(monkeypatch, status=(429, 200))
    assert len(EmbeddingsNvidia("nvapi-x", dimensao=4, esperar=esperas.append).gerar(["a"])) == 1
    assert esperas == [3]
    _fake(monkeypatch, status=(401,))
    with pytest.raises(EmbeddingsIndisponiveis, match="NVIDIA_API_KEY"):
        EmbeddingsNvidia("nvapi-x", dimensao=4).gerar(["a"])


def test_vetor_de_tamanho_errado_e_recusado(monkeypatch):
    _fake(monkeypatch, dim=3)
    with pytest.raises(EmbeddingsIndisponiveis, match="inválidos"):
        EmbeddingsNvidia("nvapi-x", dimensao=4).gerar(["a"])


def test_painel_usa_nvidia_quando_configurado(monkeypatch):
    import painel
    from revisor_fiscal.llm_analyzer import AnalisadorGemini, AnalisadorNvidia
    monkeypatch.setattr(painel, "_cliente_rag", lambda: object())
    monkeypatch.setenv("RAG_EMBEDDINGS", "nvidia")
    monkeypatch.setenv("NVIDIA_API_KEY", "nvapi-amb")
    rec = painel._recuperador_legislacao(AnalisadorGemini("g-chave"))
    assert isinstance(rec.vetorizador, EmbeddingsNvidia) and rec.vetorizador._chave == "nvapi-amb"
    monkeypatch.delenv("NVIDIA_API_KEY")
    rec = painel._recuperador_legislacao(AnalisadorNvidia("nvapi-painel"))
    assert rec.vetorizador._chave == "nvapi-painel"
    assert painel._recuperador_legislacao(None) is None      # sem provedor externo autorizado, nada sai da máquina


def test_cli_de_ingestao_e_avaliacao_exigem_chave_nvidia(monkeypatch, capsys):
    from revisor_fiscal.rag import avaliacao, ingestao
    for v in ("NVIDIA_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("QDRANT_URL", "https://q.exemplo")
    monkeypatch.setenv("QDRANT_CHAVE_ESCRITA", "x")
    with pytest.raises(SystemExit):
        ingestao.main(["--pasta", "corpus/portarias-sp", "--versao", "9", "--motor", "nvidia"])
    assert "NVIDIA_API_KEY" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        avaliacao.main(["--motor", "nvidia"])
    assert "NVIDIA_API_KEY" in capsys.readouterr().err
