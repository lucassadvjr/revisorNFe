"""Parâmetros do analista: validação, API, entrada nas premissas e pesquisa prévia na web."""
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


def test_pesquisa_previa_so_aceita_dominio_oficial_e_leva_as_instrucoes() -> None:
    ia = ComBusca([NOTA], [{"url": "https://legislacao.fazenda.sp.gov.br"}, {"url": "https://blog.com"}])
    saida = pa.pesquisa_previa(ia, DADOS, PARAMS)
    assert saida["notas"] == [{**NOTA, "fontes": ["https://legislacao.fazenda.sp.gov.br"]}]
    assert "Pesquise tributo ausente." in ia.pedido and "RICMS/SP" in ia.pedido
    sem_oficial = pa.pesquisa_previa(ComBusca([NOTA], [{"url": "https://blog.com"}]), DADOS, PARAMS)
    assert sem_oficial["notas"] == [] and "oficial" in sem_oficial["aviso"]


def test_pesquisa_previa_nao_derruba_o_parecer() -> None:
    class SemBusca:
        provedor, modelo = "ollama", "x"
    assert "não faz busca" in pa.pesquisa_previa(SemBusca(), DADOS, PARAMS)["aviso"]

    class Cai(ComBusca):
        def pesquisar_estruturado(self, *a):
            raise ParecerIndisponivel("fora do ar")
    assert "falhou" in pa.pesquisa_previa(Cai([], []), DADOS, PARAMS)["aviso"]

    class Lixo(ComBusca):
        def pesquisar_estruturado(self, *a):
            return "não é json", []
    assert "inválido" in pa.pesquisa_previa(Lixo([], []), DADOS, PARAMS)["aviso"]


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


def _chamar(cliente, metodo, corpo=None, tipo="application/json"):
    cliente.request(metodo, "/api/parametros-analista", None if corpo is None else (corpo if isinstance(corpo, bytes) else json.dumps(corpo).encode()),
                    {"Content-Type": tipo} if corpo is not None else {})
    resposta = cliente.getresponse()
    return resposta.status, json.loads(resposta.read())


def test_api_grava_restaura_e_valida(servidor) -> None:
    cliente, configuracao, _ = servidor
    status, dados = _chamar(cliente, "GET")
    assert status == 200 and dados["valores"] == pa.PADRAO and not dados["personalizados"] and dados["busca_web"] is False
    configuracao.analisador = ComBusca([], [])
    novos = {"instrucoes": "Pesquise IPI.", "leis": ["RICMS/SP"], "pesquisar_web": True}
    status, dados = _chamar(cliente, "POST", novos)
    assert status == 200 and dados["valores"] == novos and dados["personalizados"] and dados["busca_web"] is True
    assert _chamar(cliente, "GET")[1]["valores"] == novos
    assert _chamar(cliente, "POST", {"instrucoes": "x" * 2000})[0] == 400
    assert _chamar(cliente, "POST", b"{", )[0] == 400
    assert _chamar(cliente, "POST", novos, tipo="text/plain")[0] == 415
    assert _chamar(cliente, "POST", b" " * 9000)[0] == 400
    status, dados = _chamar(cliente, "POST", {"restaurar": True})
    assert status == 200 and dados["valores"] == pa.PADRAO and not dados["personalizados"]


def test_parecer_leva_parametros_e_pesquisa_na_revisao(servidor, monkeypatch) -> None:
    cliente, configuracao, historico = servidor
    configuracao.analisador = ComBusca([NOTA], [{"url": "https://www.fazenda.sp.gov.br"}])
    _chamar(cliente, "POST", {"instrucoes": "Pesquise tributo ausente.", "pesquisar_web": True})
    capturado = {}

    def falso(dados, analisador, salvar, **_):
        capturado.update(dados)
        return "parecer", []
    import painel
    monkeypatch.setattr(painel, "gerar_por_grupos", falso)
    handler = PainelHTTP.__new__(PainelHTTP)
    handler.configuracao, handler.historico = configuracao, historico
    dados = {"itens": [], "alertas": []}
    PainelHTTP._gerar_parecer(handler, dados)
    assert capturado["parametros_analista"]["instrucoes"] == "Pesquise tributo ausente."
    assert capturado["pesquisa_previa"]["notas"][0]["fontes"] == ["https://www.fazenda.sp.gov.br"]
    # Desligar a pesquisa remove as anotações da próxima geração.
    _chamar(cliente, "POST", {"pesquisar_web": False})
    dados = {"itens": [], "alertas": [], "pesquisa_previa": {"notas": []}}
    PainelHTTP._gerar_parecer(handler, dados)
    assert "pesquisa_previa" not in capturado or "pesquisa_previa" not in dados
