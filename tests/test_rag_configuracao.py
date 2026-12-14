"""RAG fase 2: Qdrant configurado pelo painel, chave no perfil Windows e uso da cópia local."""
import json
import os
import types
from contextlib import contextmanager
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

import painel
from revisor_fiscal import credenciais
from revisor_fiscal.historico import Historico
from revisor_fiscal.llm_analyzer import AnalisadorGemini
from revisor_fiscal.rag.cache import CacheLocal, ClienteComReserva
from revisor_fiscal.rag.qdrant import ClienteQdrant, QdrantIndisponivel
from revisor_fiscal.rag.recuperador import RecuperadorLegislacao


@pytest.fixture
def windows_falso(tmp_path, monkeypatch):
    monkeypatch.setattr(credenciais, "os", types.SimpleNamespace(
        name="nt", environ={"LOCALAPPDATA": str(tmp_path)}, replace=os.replace))
    monkeypatch.setattr(credenciais, "_dpapi", lambda dados, proteger: dados[::-1])
    return tmp_path


def test_credenciais_qdrant_protegem_so_a_chave(windows_falso):
    credenciais.salvar_qdrant("https://c.cloud.qdrant.io:6333", "chave-de-leitura")
    gravado = (windows_falso / "RevisorFiscalSP" / "qdrant.json").read_text(encoding="utf8")
    assert "chave-de-leitura" not in gravado and "https://c.cloud.qdrant.io:6333" in gravado
    assert credenciais.carregar_qdrant() == ("https://c.cloud.qdrant.io:6333", "chave-de-leitura")


def test_credenciais_qdrant_fora_do_windows(monkeypatch):
    monkeypatch.setattr(credenciais, "os", types.SimpleNamespace(name="posix", environ={}, replace=os.replace))
    assert credenciais.carregar_qdrant() is None
    with pytest.raises(OSError, match="Windows"):
        credenciais.salvar_qdrant("https://c.cloud.qdrant.io", "k")


def test_variavel_de_ambiente_tem_prioridade_sobre_o_perfil(monkeypatch):
    monkeypatch.setattr(painel.credenciais, "carregar_qdrant", lambda: ("https://perfil.qdrant.io", "kp"))
    monkeypatch.delenv("QDRANT_URL", raising=False)
    monkeypatch.delenv("QDRANT_CHAVE_LEITURA", raising=False)
    assert painel._configuracao_qdrant() == ("https://perfil.qdrant.io", "kp", "perfil")
    monkeypatch.setenv("QDRANT_URL", "https://env.qdrant.io")
    monkeypatch.setenv("QDRANT_CHAVE_LEITURA", "ke")
    assert painel._configuracao_qdrant() == ("https://env.qdrant.io", "ke", "ambiente")
    monkeypatch.delenv("QDRANT_URL")
    monkeypatch.setattr(painel.credenciais, "carregar_qdrant", lambda: None)
    assert painel._configuracao_qdrant() is None


def test_recuperador_usa_remoto_com_copia_local(tmp_path, monkeypatch):
    monkeypatch.setattr(painel, "_configuracao_qdrant", lambda: ("https://c.cloud.qdrant.io", "k", "perfil"))
    monkeypatch.setattr(painel, "_caminho_cache_rag", lambda: tmp_path / "rag" / "legislacao.sqlite3")
    recuperador = painel._recuperador_legislacao(AnalisadorGemini("chave"))
    assert isinstance(recuperador.cliente, ClienteComReserva)
    assert isinstance(recuperador.cliente.remoto, ClienteQdrant)
    assert recuperador.cliente.cache.caminho == tmp_path / "rag" / "legislacao.sqlite3"


@contextmanager
def _painel(tmp_path):
    handler = partial(painel.PainelHTTP, historico=Historico(tmp_path / "h.sqlite3"), demonstracao=False)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=10)
        try:
            yield cliente
        finally:
            cliente.close()
            servidor.shutdown()
            thread.join()


def _pedir(cliente, metodo, rota, corpo=None):
    cliente.request(metodo, rota, None if corpo is None else json.dumps(corpo), {"Content-Type": "application/json"})
    resposta = cliente.getresponse()
    return resposta.status, json.loads(resposta.read())


def test_revisao_com_qdrant_fora_usa_copia_local_e_avisa(tmp_path, monkeypatch):
    class Remoto:
        def buscar_lote(self, colecao, consultas):
            raise QdrantIndisponivel("O Qdrant não respondeu a tempo.")

    class Vetorizador:
        modelo = "m1"

        def gerar(self, textos, tarefa="RETRIEVAL_QUERY"):
            return [[1.0, 0.0] for _ in textos]

    class Origem:
        def colecao_do_alias(self, alias):
            return "legislacao_v7"

        def percorrer(self, colecao):
            yield {"id": "1", "vector": [1.0, 0.0], "payload": {
                "codigo": "RICMS-SP-art313-A", "dispositivo": "RICMS/SP, art. 313-A", "url": "https://x",
                "texto": "Art. 313-A ...", "uf_destinatario": "SP", "modelo_embeddings": "m1",
                "inicio_dia": 0, "fim_dia": 99_999_999}}

    cache = CacheLocal(tmp_path / "rag.sqlite3")
    cache.sincronizar(Origem(), "legislacao")
    recuperador = RecuperadorLegislacao(ClienteComReserva(Remoto(), cache), Vetorizador())
    monkeypatch.setattr(painel, "_recuperador_legislacao", lambda analisador: recuperador)
    xml = (Path(__file__).parent / "fixtures" / "predbc_invertido.xml").read_bytes()
    with _painel(tmp_path) as cliente:
        cliente.request("POST", "/api/revisar?emitente=auto&destinatario=lucro_real", xml,
                        {"Content-Type": "application/xml"})
        resposta = cliente.getresponse()
        corpo = json.loads(resposta.read())
    assert resposta.status == 200, corpo
    assert any(f["codigo"] == "RICMS-SP-art313-A" for f in corpo["fontes_legais"])
    assert "cópia local" in corpo["aviso_rag"] and "legislacao_v7" in corpo["aviso_rag"]


def test_api_configuracao_qdrant_testa_salva_e_nunca_devolve_a_chave(tmp_path, monkeypatch):
    salvas, sincronizadas = [], []
    monkeypatch.delenv("QDRANT_URL", raising=False)
    monkeypatch.delenv("QDRANT_CHAVE_LEITURA", raising=False)
    monkeypatch.setattr(painel.credenciais, "salvar_qdrant", lambda url, chave: salvas.append((url, chave)))
    monkeypatch.setattr(painel.credenciais, "carregar_qdrant", lambda: salvas[-1] if salvas else None)
    monkeypatch.setattr(painel.ClienteQdrant, "colecao_do_alias", lambda self, alias: "legislacao_v2")
    monkeypatch.setattr(painel, "_sincronizar_rag_em_segundo_plano", lambda: sincronizadas.append(True))
    monkeypatch.setattr(painel, "_caminho_cache_rag", lambda: tmp_path / "rag.sqlite3")
    with _painel(tmp_path) as cliente:
        status, corpo = _pedir(cliente, "GET", "/api/configuracao-qdrant")
        assert status == 200 and corpo["configurado"] is False
        status, corpo = _pedir(cliente, "POST", "/api/configuracao-qdrant",
                               {"url": "https://c.cloud.qdrant.io:6333", "chave": "segredo-leitura"})
        assert status == 200, corpo
        assert corpo["versao_remota"] == "legislacao_v2" and "segredo-leitura" not in json.dumps(corpo)
        status, corpo = _pedir(cliente, "GET", "/api/configuracao-qdrant")
    assert salvas == [("https://c.cloud.qdrant.io:6333", "segredo-leitura")]
    assert sincronizadas == [True]
    assert corpo["configurado"] is True and corpo["origem"] == "perfil"
    assert corpo["url"] == "https://c.cloud.qdrant.io:6333" and "segredo-leitura" not in json.dumps(corpo)
    assert corpo["versao_local"] is None and corpo["trechos_locais"] == 0


@pytest.mark.parametrize("corpo, trecho", [
    ({"url": "http://c.cloud.qdrant.io", "chave": "k"}, "HTTPS"),
    ({"url": "https://c.cloud.qdrant.io"}, "chave"),
])
def test_api_configuracao_qdrant_recusa_dados_invalidos(tmp_path, monkeypatch, corpo, trecho):
    monkeypatch.setattr(painel.credenciais, "salvar_qdrant", lambda *a: pytest.fail("não deveria salvar"))
    with _painel(tmp_path) as cliente:
        status, resposta = _pedir(cliente, "POST", "/api/configuracao-qdrant", corpo)
    assert status == 400 and trecho in resposta["mensagem"]


def test_api_configuracao_qdrant_nao_salva_se_a_conexao_falha(tmp_path, monkeypatch):
    def falha(self, alias):
        raise QdrantIndisponivel("O Qdrant recusou a chave de API.")

    monkeypatch.setattr(painel.ClienteQdrant, "colecao_do_alias", falha)
    monkeypatch.setattr(painel.credenciais, "salvar_qdrant", lambda *a: pytest.fail("não deveria salvar"))
    with _painel(tmp_path) as cliente:
        status, resposta = _pedir(cliente, "POST", "/api/configuracao-qdrant",
                                  {"url": "https://c.cloud.qdrant.io", "chave": "k"})
    assert status == 400 and "recusou a chave" in resposta["mensagem"]
