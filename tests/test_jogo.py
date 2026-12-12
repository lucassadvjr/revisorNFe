"""Easter egg privado: KOF '98 pelo EmulatorJS com arquivos do usuário em jogo/."""
import json
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread

import pytest

import painel
from painel import ConfiguracaoIA, PainelHTTP, estado_jogo


def _montar(pasta, *, nucleo=True, bios=True, rom=True):
    dados = pasta / "EmulatorJS-main" / "data"
    (dados / "cores").mkdir(parents=True)
    (dados / "loader.js").write_text("// loader")
    if nucleo:
        (dados / "cores" / "fbneo-wasm.data").write_bytes(b"x")
    if bios:
        (pasta / "neogeo.zip").write_bytes(b"PK")
    if rom:
        (pasta / "kof98.zip").write_bytes(b"PK" * 10)


def test_estado_lista_o_que_falta(tmp_path):
    assert estado_jogo(tmp_path)["faltando"][0].startswith("EmulatorJS")
    _montar(tmp_path, nucleo=False, bios=False)
    faltando = estado_jogo(tmp_path)["faltando"]
    assert any("FBNeo" in f for f in faltando) and "neogeo.zip" in faltando and "kof98.zip" not in faltando


def test_estado_completo(tmp_path):
    _montar(tmp_path)
    assert estado_jogo(tmp_path) == {"disponivel": True, "faltando": [], "dados": "EmulatorJS-main/data/"}


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    _montar(tmp_path)
    (tmp_path.parent / "segredo.txt").write_text("não pode sair")
    monkeypatch.setattr(painel, "PASTA_JOGO", tmp_path)
    handler = partial(PainelHTTP, historico=None, configuracao=ConfiguracaoIA(), demonstracao=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as srv:
        Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        conexao = HTTPConnection("127.0.0.1", srv.server_port, timeout=5)
        yield conexao
        conexao.close()
        srv.shutdown()


def _get(cliente, rota):
    cliente.request("GET", rota)
    resposta = cliente.getresponse()
    return resposta, resposta.read()


def test_serve_arquivos_e_bloqueia_saida_da_pasta(cliente):
    resposta, corpo = _get(cliente, "/jogo/arquivos/kof98.zip")
    assert resposta.status == 200 and corpo == b"PK" * 10 and resposta.headers["Content-Type"] == "application/zip"
    for rota in ("/jogo/arquivos/../segredo.txt", "/jogo/arquivos/%2e%2e/segredo.txt", "/jogo/arquivos/nada.zip"):
        assert _get(cliente, rota)[0].status == 404, rota


def test_politica_do_emulador_so_na_pagina_do_jogo(cliente):
    jogo, _ = _get(cliente, "/jogo")
    assert jogo.status == 200 and "'wasm-unsafe-eval'" in jogo.headers["Content-Security-Policy"]
    raiz, _ = _get(cliente, "/")
    assert "wasm-unsafe-eval" not in raiz.headers["Content-Security-Policy"]
    resposta, corpo = _get(cliente, "/api/jogo")
    assert json.loads(corpo)["disponivel"] is True
