"""Rotas e persistência da configuração de tolerâncias do painel."""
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
from revisor_fiscal.tolerancias import PADRAO, Tolerancias

JSON = {"Content-Type": "application/json"}
XML = {"Content-Type": "application/xml"}
FIXTURE = Path(__file__).parent / "fixtures" / "predbc_invertido.xml"


def _servidor(banco: Path, **opcoes):
    handler = partial(PainelHTTP, historico=Historico(banco), demonstracao=False, **opcoes)
    servidor = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
    thread.start()
    return servidor, thread


@pytest.fixture
def conexao(tmp_path: Path) -> Iterator[HTTPConnection]:
    servidor, thread = _servidor(tmp_path / "t.sqlite3")
    cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=5)
    try:
        yield cliente
    finally:
        cliente.close()
        servidor.shutdown()
        servidor.server_close()
        thread.join()


def _chamar(conexao, metodo, corpo=None, cabecalhos=JSON):
    conexao.request(metodo, "/api/configuracao-tolerancias", None if corpo is None else json.dumps(corpo).encode(),
                    cabecalhos if corpo is not None else {})
    resposta = conexao.getresponse()
    return resposta.status, json.loads(resposta.read())


def test_padrao_inicial_e_limites_para_a_tela(conexao):
    status, dados = _chamar(conexao, "GET")
    assert status == 200 and dados["valores"] == PADRAO.valores() == dados["padrao"]
    assert dados["personalizada"] is False and dados["editavel"] is True and dados["atualizado_em"] is None
    assert dados["limites"]["valor_reais"] == {"unidade": "R$", "maximo": "1.00"}
    assert dados["limites"]["carga_pontos_pct"]["unidade"] == "p.p."


def test_salva_persiste_e_restaura(conexao):
    status, dados = _chamar(conexao, "POST", {**PADRAO.valores(), "valor_reais": "0,03"})
    assert status == 200 and dados["valores"]["valor_reais"] == "0.03" and dados["personalizada"] is True
    assert dados["atualizado_em"]
    assert _chamar(conexao, "GET")[1]["valores"]["valor_reais"] == "0.03"
    status, dados = _chamar(conexao, "POST", {"restaurar": True})
    assert status == 200 and dados["valores"] == PADRAO.valores() and dados["personalizada"] is False


def test_revisao_usa_e_registra_a_preferencia(conexao):
    _chamar(conexao, "POST", {"valor_reais": "0.02"})
    conexao.request("POST", "/api/revisar?emitente=auto&destinatario=lucro_real&finalidade=revenda",
                    FIXTURE.read_bytes(), XML)
    resposta = conexao.getresponse()
    revisao = json.loads(resposta.read())
    assert resposta.status == 200, revisao
    assert revisao["tolerancias"]["valor_reais"] == "0.02" and revisao["tolerancias"]["personalizada"] is True


@pytest.mark.parametrize("corpo", [
    {"valor_reais": "1.01"}, {"valor_reais": "-1"}, {"valor_reais": "1e-2"}, {"valor_reais": True},
    {"inexistente": "0.01"}, [], {"restaurar": False},
])
def test_valores_invalidos_sao_recusados_sem_gravar(conexao, corpo):
    status, dados = _chamar(conexao, "POST", corpo)
    assert status == 400 and dados["mensagem"]
    assert _chamar(conexao, "GET")[1]["personalizada"] is False


def test_corpo_nao_json_e_tipo_errado(conexao):
    conexao.request("POST", "/api/configuracao-tolerancias", b"{", JSON)
    resposta = conexao.getresponse()
    assert resposta.status == 400 and "inválido" in json.loads(resposta.read())["mensagem"]
    conexao.request("POST", "/api/configuracao-tolerancias", b"{}", {"Content-Type": "text/plain"})
    assert conexao.getresponse().status == 415


def test_preferencia_corrompida_volta_ao_padrao(tmp_path):
    banco = tmp_path / "c.sqlite3"
    Historico(banco).salvar_preferencia("tolerancias", {"valor_reais": "9"})
    servidor, thread = _servidor(banco)
    cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=5)
    try:
        status, dados = _chamar(cliente, "GET")
        assert status == 200 and dados["valores"] == PADRAO.valores()
    finally:
        cliente.close()
        servidor.shutdown()
        servidor.server_close()
        thread.join()


def test_tolerancia_fixada_pelo_processo_e_somente_leitura(tmp_path):
    fixas = Tolerancias.de_dados({"valor_reais": "0.04"})
    servidor, thread = _servidor(tmp_path / "f.sqlite3", tolerancias=fixas)
    cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=5)
    try:
        status, dados = _chamar(cliente, "GET")
        assert status == 200 and dados["valores"]["valor_reais"] == "0.04" and dados["editavel"] is False
        status, dados = _chamar(cliente, "POST", {"valor_reais": "0.01"})
        assert status == 409 and "fixadas" in dados["mensagem"]
    finally:
        cliente.close()
        servidor.shutdown()
        servidor.server_close()
        thread.join()


def test_rota_recusa_host_estranho(conexao):
    conexao.request("POST", "/api/configuracao-tolerancias", b"{}", {**JSON, "Host": "exemplo.com"})
    assert conexao.getresponse().status in (400, 403)
