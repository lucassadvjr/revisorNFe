"""Leis de fundamentação: validação, premissas e consolidação em "Parâmetros do parecer" (R20)."""
import json
from collections.abc import Iterator
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from painel import RAIZ, ConfiguracaoIA, PainelHTTP
from revisor_fiscal import parametros_analista as pa
from revisor_fiscal.historico import Historico
from revisor_fiscal.llm_analyzer import ParecerIndisponivel, _preparar_contexto
from revisor_fiscal.lotes_parecer import parametros_do_parecer


def test_normaliza_e_recusa_entradas_ruins() -> None:
    ok = pa.normalizar({"instrucoes": "  Pesquise o RICMS/SP.\x00 ", "leis": ["A", "A", " ", "B"], "pesquisar_web": True})
    assert ok == {"instrucoes": "Pesquise o RICMS/SP.", "leis": ["A", "B"], "pesquisar_web": True}
    for ruim in ({"instrucoes": "x" * 1501}, {"leis": ["x"] * 13}, {"leis": ["x" * 141]}, {"leis": "RICMS"},
                 {"pesquisar_web": "sim"}, {"outro": 1}, [], {"instrucoes": 3}):
        with pytest.raises(ValueError):
            pa.normalizar(ruim)


def test_premissa_muda_a_identificacao_sha256() -> None:
    base = {"itens": [], "modo_analise": "real"}
    a = parametros_do_parecer(dict(base))
    b = parametros_do_parecer(dict(base, parametros_analista=pa.normalizar({"instrucoes": "Pesquise o CEST."})))
    c = parametros_do_parecer(dict(base, parametros_analista=pa.normalizar({"instrucoes": "Pesquise o CEST."})))
    assert "Parâmetros do analista" not in a["conteudo"] and "Pesquise o CEST." in b["conteudo"]
    assert a["sha256"] != b["sha256"] and b["sha256"] == c["sha256"]


def test_contexto_da_ia_recebe_parametros_e_pesquisa() -> None:
    dados = {"itens": [], "parametros_analista": {"instrucoes": "X", "leis": [], "pesquisar_web": True},
             "pesquisa_previa": {"notas": [], "aviso": "sem busca"}}
    contexto = json.loads(_preparar_contexto(dados))
    assert contexto["parametros_analista"]["instrucoes"] == "X" and contexto["pesquisa_previa"]["aviso"] == "sem busca"


class ComBusca:
    provedor, modelo = "gemini", "falso"

    def __init__(self, notas, paginas) -> None:
        self.notas, self.paginas, self.pedido = notas, paginas, None

    def pesquisar_estruturado(self, sistema, usuario, esquema):
        self.pedido = usuario
        return json.dumps({"notas": self.notas}), self.paginas


DADOS = {"itens": [{"numero": 1, "ncm": "19059090", "cfop": "5405", "descricao": "Biscoito"}], "alertas": ["Item 1: CEST ausente"]}
PARAMS = pa.normalizar({"instrucoes": "Pesquise tributo ausente.", "pesquisar_web": True})
NOTA = {"assunto": "ST de biscoitos", "resumo": "Ver Anexo do RICMS/SP."}






@pytest.fixture
def servidor(tmp_path: Path) -> Iterator[tuple[HTTPConnection, ConfiguracaoIA, Historico]]:
    historico, configuracao = Historico(tmp_path / "p.sqlite3"), ConfiguracaoIA()
    handler = partial(PainelHTTP, historico=historico, configuracao=configuracao, demonstracao=False)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as srv:
        thread = Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        cliente = HTTPConnection("127.0.0.1", srv.server_port, timeout=10)
        try:
            yield cliente, configuracao, historico
        finally:
            cliente.close()
            srv.shutdown()
            thread.join()








def test_leis_ficam_em_parametros_do_parecer_e_chegam_ao_parecer(servidor, monkeypatch, tmp_path) -> None:
    from revisor_fiscal import parametros
    monkeypatch.setattr(parametros, "caminho", tmp_path / "parametros-parecer.json")
    cliente, configuracao, historico = servidor
    cliente.request("GET", "/api/parametros-parecer")
    publico = json.loads(cliente.getresponse().read())
    assert publico["leis"] == list(pa.LEIS_PADRAO) and publico["padrao_leis"] == list(pa.LEIS_PADRAO)
    corpo = json.dumps({"instrucoes": "Cite o pedido.", "leis": ["RICMS/SP, art. 3º do Anexo II", "RICMS/SP, art. 3º do Anexo II"]})
    cliente.request("POST", "/api/parametros-parecer", corpo.encode(), {"Content-Type": "application/json"})
    resposta = cliente.getresponse()
    assert resposta.status == 200 and json.loads(resposta.read())["leis"] == ["RICMS/SP, art. 3º do Anexo II"]
    cliente.request("POST", "/api/parametros-parecer", json.dumps({"leis": ["x" * 200]}).encode(), {"Content-Type": "application/json"})
    resposta = cliente.getresponse()
    assert resposta.status == 400 and "140" in json.loads(resposta.read())["mensagem"]
    cliente.request("GET", "/api/parametros-analista")
    resposta = cliente.getresponse()
    resposta.read()
    assert resposta.status == 404  # rota antiga: um só lugar para os parâmetros

    capturado = {}

    def falso(dados, analisador, salvar, **_):
        capturado.update(dados)
        return "parecer", []
    import painel
    monkeypatch.setattr(painel, "gerar_por_grupos", falso)
    handler = PainelHTTP.__new__(PainelHTTP)
    handler.configuracao, handler.historico = configuracao, historico
    PainelHTTP._gerar_parecer(handler, {"itens": [], "alertas": [], "pesquisa_previa": {"notas": []}})
    assert capturado["parametros_analista"]["leis"] == ["RICMS/SP, art. 3º do Anexo II"]
    assert "pesquisa_previa" not in capturado


def test_assinatura_dos_parametros_so_muda_com_leis_diferentes_do_padrao() -> None:
    from revisor_fiscal import parametros
    base = parametros.validar({})
    assert parametros.assinatura(base) == parametros.assinatura({k: v for k, v in base.items() if k != "leis"})
    assert parametros.assinatura({**base, "leis": ["Outra lei"]}) != parametros.assinatura(base)
