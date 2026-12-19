"""ClienteQdrant contra um servidor HTTP local falso (sem rede externa nem Qdrant real)."""
import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from revisor_fiscal.rag.qdrant import ClienteQdrant, QdrantIndisponivel


class Falso:
    """Respostas por (método, caminho): lista consumida em ordem; último item se repete."""

    def __init__(self):
        self.respostas: dict[tuple[str, str], list[tuple[int, object]]] = {}
        self.pedidos: list[tuple[str, str, object, str | None]] = []

    def responder(self, metodo, caminho, *respostas):
        self.respostas[(metodo, caminho)] = list(respostas)


@pytest.fixture
def servidor():
    falso = Falso()

    class Tratador(BaseHTTPRequestHandler):
        def _tratar(self):
            tamanho = int(self.headers.get("Content-Length") or 0)
            corpo = json.loads(self.rfile.read(tamanho)) if tamanho else None
            falso.pedidos.append((self.command, self.path, corpo, self.headers.get("api-key")))
            fila = falso.respostas.get((self.command, self.path)) or [(500, {})]
            status, dados = fila.pop(0) if len(fila) > 1 else fila[0]
            bruto = dados if isinstance(dados, bytes) else json.dumps(dados).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(bruto)))
            self.end_headers()
            self.wfile.write(bruto)

        do_GET = do_POST = do_PUT = _tratar

        def log_message(self, *args):
            pass

    http = HTTPServer(("127.0.0.1", 0), Tratador)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    falso.cliente = ClienteQdrant(f"http://127.0.0.1:{http.server_port}", "chave-teste", timeout=2)
    yield falso
    http.shutdown()


def ok(resultado):
    return (200, {"result": resultado})


@pytest.mark.parametrize("url", ["ftp://x", "https://", "http://qdrant.exemplo.com"])
def test_url_invalida(url):
    with pytest.raises(ValueError):
        ClienteQdrant(url, "k")


def test_https_usa_porta_443():
    assert ClienteQdrant("https://cluster.exemplo.com", "k")._porta == 443


@pytest.mark.parametrize("status,trecho", [(401, "chave"), (403, "chave"), (404, "não encontrada"), (500, "HTTP 500")])
def test_erros_http(servidor, status, trecho):
    servidor.responder("GET", "/collections", (status, {}))
    with pytest.raises(QdrantIndisponivel, match=trecho):
        servidor.cliente.listar_colecoes()


def test_json_invalido_e_chave_enviada(servidor):
    servidor.responder("GET", "/collections", (200, b"nao-json"))
    with pytest.raises(QdrantIndisponivel, match="ValueError|JSONDecodeError"):
        servidor.cliente.listar_colecoes()
    assert servidor.pedidos[0][3] == "chave-teste"


def test_colecoes_aliases_e_contagem(servidor):
    servidor.responder("GET", "/collections", ok({"collections": [{"name": "a"}, {"name": "b"}]}))
    servidor.responder("GET", "/aliases", ok({"aliases": [{"alias_name": "atual", "collection_name": "a"}]}))
    servidor.responder("POST", "/collections/a/points/count", ok({"count": 7}))
    c = servidor.cliente
    assert c.listar_colecoes() == {"a", "b"}
    assert c.aliases() == {"atual": "a"}
    assert c.colecao_do_alias("atual") == "a"
    with pytest.raises(QdrantIndisponivel, match="não existe"):
        c.colecao_do_alias("outro")
    assert c.contar_pontos("a") == 7


@pytest.mark.parametrize("metodo,caminho,resposta,chamada", [
    ("GET", "/collections", ok({}), lambda c: c.listar_colecoes()),
    ("GET", "/aliases", ok(None), lambda c: c.aliases()),
    ("POST", "/collections/a/points/count", ok({"count": -1}), lambda c: c.contar_pontos("a")),
    ("POST", "/collections/a/points/count", ok({"count": True}), lambda c: c.contar_pontos("a")),
    ("POST", "/collections/a/points/query/batch", ok([{"x": 1}]), lambda c: c.buscar_lote("a", [{}])),
    ("POST", "/collections/a/points/query/batch", ok([]), lambda c: c.buscar_lote("a", [{}])),
])
def test_respostas_malformadas(servidor, metodo, caminho, resposta, chamada):
    servidor.responder(metodo, caminho, resposta)
    with pytest.raises(QdrantIndisponivel):
        chamada(servidor.cliente)


def test_percorrer_payloads_paginado_e_quebrado(servidor):
    caminho = "/collections/a/points/scroll"
    servidor.responder("POST", caminho, ok({"points": [{"id": 1}], "next_page_offset": 2}),
                       ok({"points": [{"id": 2}], "next_page_offset": None}))
    assert [p["id"] for p in servidor.cliente.percorrer_payloads("a")] == [1, 2]
    assert servidor.pedidos[-1][2]["offset"] == 2 and servidor.pedidos[-1][2]["with_vector"] is False
    servidor.responder("POST", caminho, ok({"points": [], "next_page_offset": 5}))
    with pytest.raises(QdrantIndisponivel, match="Inventário"):
        list(servidor.cliente.percorrer_payloads("a"))
    servidor.responder("POST", caminho, ok({"points": "x"}))
    with pytest.raises(QdrantIndisponivel):
        list(servidor.cliente.percorrer_payloads("a"))


def test_percorrer_com_vetor(servidor):
    servidor.responder("POST", "/collections/a/points/scroll",
                       ok({"points": [{"id": 1}], "next_page_offset": 9}), ok({"points": None}))
    assert [p["id"] for p in servidor.cliente.percorrer("a")] == [1]
    assert servidor.pedidos[-1][2]["offset"] == 9


def test_criar_gravar_alias_e_busca(servidor):
    c = servidor.cliente
    servidor.responder("PUT", "/collections/nova", ok(True))
    servidor.responder("PUT", "/collections/nova/index?wait=true", ok(True))
    c.criar_colecao("nova", 4)
    assert sum(1 for p in servidor.pedidos if p[1].endswith("index?wait=true")) == 7
    servidor.responder("PUT", "/collections/nova/points?wait=true", ok(True))
    c.gravar("nova", [{"id": i} for i in range(130)])
    lotes = [len(p[2]["points"]) for p in servidor.pedidos if p[1] == "/collections/nova/points?wait=true"]
    assert lotes == [64, 64, 2]
    servidor.responder("GET", "/aliases", ok({"aliases": [{"alias_name": "atual"}]}))
    servidor.responder("POST", "/collections/aliases", ok(True))
    c.apontar_alias("atual", "nova")
    assert [list(a) for a in servidor.pedidos[-1][2]["actions"]] == [["delete_alias"], ["create_alias"]]
    c.apontar_alias("novo", "nova")
    assert [list(a) for a in servidor.pedidos[-1][2]["actions"]] == [["create_alias"]]
    servidor.responder("POST", "/collections/nova/points/query/batch", ok([{"points": [{"id": 1}]}]))
    assert c.buscar_lote("nova", [{"query": [0, 0, 0, 1]}]) == [[{"id": 1}]]
    assert servidor.pedidos[-1][2]["searches"][0]["with_payload"] is True


@pytest.mark.parametrize("erro,trecho", [
    (TimeoutError(), "a tempo"), (socket.gaierror(), "não encontrado"),
    (ConnectionRefusedError(), "recusou a conexão"), (OSError(), "OSError"),
])
def test_falhas_de_rede(monkeypatch, erro, trecho):
    import revisor_fiscal.rag.qdrant as q

    class Conexao:
        def __init__(self, *a, **k):
            pass

        def request(self, *a):
            raise erro

        def close(self):
            pass

    monkeypatch.setattr(q, "HTTPConnection", Conexao)
    with pytest.raises(QdrantIndisponivel, match=trecho):
        ClienteQdrant("http://localhost", "").listar_colecoes()
