"""Fila de confirmação por produto no painel: listar presunções, decidir e reaplicar nas próximas revisões."""
import json
from collections.abc import Iterator
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from painel import PainelHTTP
from revisor_fiscal.historico import Historico

JSON = {"Content-Type": "application/json"}
XML = {"Content-Type": "application/xml"}
FIXTURE = Path(__file__).parent / "fixtures" / "predbc_invertido.xml"


@pytest.fixture
def conexao(tmp_path: Path) -> Iterator[HTTPConnection]:
    handler = partial(PainelHTTP, historico=Historico(tmp_path / "f.sqlite3"), demonstracao=False)
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=10)
    try:
        yield cliente
    finally:
        cliente.close()
        servidor.shutdown()
        servidor.server_close()
        thread.join()


def _chamar(conexao, metodo, caminho, corpo=None, cabecalhos=JSON):
    conexao.request(metodo, caminho, corpo, cabecalhos if corpo is not None else {})
    resposta = conexao.getresponse()
    return resposta.status, json.loads(resposta.read())


def _revisar(conexao) -> dict:
    status, dados = _chamar(conexao, "POST", "/api/revisar?emitente=auto&destinatario=lucro_real&finalidade=revenda",
                            FIXTURE.read_bytes(), XML)
    assert status == 200
    return dados


def test_fila_lista_decide_e_reaplica(conexao):
    _revisar(conexao)
    status, dados = _chamar(conexao, "GET", "/api/fila-produtos")
    assert status == 200 and dados["fila"], dados
    primeiro = dados["fila"][0]
    assert {"chave", "tema", "descricao", "ocorrencias", "grau", "base"} <= set(primeiro)
    decisao = {"chave": primeiro["chave"], "tema": primeiro["tema"], "decisao": "confirmado"}
    status, resposta = _chamar(conexao, "POST", "/api/fila-produtos", json.dumps(decisao).encode())
    assert status == 200 and resposta["salvo"] is True
    _, depois = _chamar(conexao, "GET", "/api/fila-produtos")
    assert (primeiro["chave"], primeiro["tema"]) not in {(f["chave"], f["tema"]) for f in depois["fila"]}
    assert depois["decididos"] == 1
    nova = _revisar(conexao)
    provas = [p for i in nova["itens"] if i.get("chave_produto") == primeiro["chave"] for p in i["provas"]
              if p["tema"] == primeiro["tema"]]
    assert provas and all(p["grau"] == "comprovado_norma" and "contador" in p["base"] for p in provas)


def test_decisao_invalida_recusada(conexao):
    status, _ = _chamar(conexao, "POST", "/api/fila-produtos",
                        json.dumps({"chave": "gtin:1", "tema": "cest", "decisao": "talvez"}).encode())
    assert status == 400
    status, _ = _chamar(conexao, "POST", "/api/fila-produtos",
                        json.dumps({"chave": "gtin:1", "tema": "xpto", "decisao": "confirmado"}).encode())
    assert status == 400
