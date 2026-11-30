"""Testes HTTP do painel local com o motor fiscal real."""
import json
from collections.abc import Iterator
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from io import BytesIO
from threading import Thread
from pathlib import Path
from types import SimpleNamespace

import pytest

from painel import CATALOGO_OFICIAL, LIMITE_XML, RAIZ, ConfiguracaoIA, PainelHTTP
from revisor_fiscal.llm_analyzer import AnalisadorGemini
from revisor_fiscal.embeddings import EmbeddingsIndisponiveis, EmbeddingsOllama
from revisor_fiscal.llm_analyzer import AnalisadorOllama, ParecerIndisponivel
from revisor_fiscal.historico import Historico
from revisor_fiscal.base_legal import BaseLegal
from revisor_fiscal.cbenef import carregar_edicoes
from revisor_fiscal.cest import CatalogoCEST
from tools.gerar_historico_ui import criar_xml_fixture, popular_banco

PARAMETROS = "?emitente=lucro_presumido&destinatario=simples_nacional"
XML = {"Content-Type": "application/xml"}


def test_api_tolerancias_persiste_snapshot_e_restaura_padrao(tmp_path: Path) -> None:
    """Verifica a API real e SQLite com o handler em memória."""
    banco = tmp_path / "tolerancias.sqlite3"
    rota = "/api/configuracao-tolerancias"

    def chamar(metodo: str, url: str, corpo: bytes = b"", *, tipo: str = "application/json",
               host: str = "127.0.0.1:8771", origem: str = "http://127.0.0.1:8771") -> tuple[int, dict]:
        entrada = BytesIO(
            f"{metodo} {url} HTTP/1.0\r\nHost: {host}\r\nOrigin: {origem}\r\n"
            f"Content-Length: {len(corpo)}\r\nContent-Type: {tipo}\r\n\r\n".encode() + corpo
        )
        saida = BytesIO()
        transporte = SimpleNamespace(makefile=lambda *_: entrada, sendall=saida.write)
        PainelHTTP(transporte, ("127.0.0.1", 0), SimpleNamespace(server_port=8771),
                   historico=Historico(banco))
        cabecalho, dados = saida.getvalue().split(b"\r\n\r\n", 1)
        return int(cabecalho.splitlines()[0].split()[1]), json.loads(dados)

    assert chamar("POST", rota, b"{}", host="externo")[0] == 403
    assert chamar("POST", rota, b"{}", origem="http://externo")[0] == 403
    assert chamar("POST", rota, b"{}", tipo="text/plain")[0] == 415
    assert chamar("POST", rota, b" " * 4097)[0] == 413
    assert chamar("POST", rota, b"{")[0] == 400
    assert chamar("POST", rota, b'{"valor_reais":1.01}')[0] == 400
    assert chamar("POST", rota, b'{"valor_reais":1e999999999999999999999}')[0] == 400
    assert chamar("GET", rota)[1]["valores"]["valor_reais"] == "0.01"
    codigo, configuracao = chamar("POST", rota, b'{"valor_reais":"0,050"}')
    assert codigo == 200 and configuracao["personalizada"]
    assert configuracao["valores"]["valor_reais"] == "0.05"
    assert configuracao["anterior"]["valor_reais"] == "0.01"
    assert chamar("GET", rota)[1] == configuracao

    xml = (RAIZ / "exemplo.xml").read_bytes()
    codigo, revisao = chamar("POST", "/api/revisar" + PARAMETROS, xml, tipo="application/xml")
    assert codigo == 200
    assert revisao["tolerancias"]["valor_reais"] == "0.05"
    assert revisao["tolerancias"]["personalizada"]

    codigo, restaurada = chamar("POST", rota, b'{"restaurar":true}')
    assert codigo == 200 and not restaurada["personalizada"]
    assert restaurada["anterior"]["valor_reais"] == "0.05"
    assert Historico(banco).obter(revisao["id_historico"])["tolerancias"] == revisao["tolerancias"]


def test_reaproveitamento_importa_e_grava_decisao(tmp_path: Path) -> None:
    """Exercita o handler HTTP e SQLite com transporte em memória."""
    xml = tmp_path / "nota.xml"
    banco = tmp_path / "historico.sqlite3"
    criar_xml_fixture(RAIZ / "exemplo.xml", xml)
    origens = popular_banco(banco, xml)
    historico = Historico(banco)
    edicoes = carregar_edicoes(CATALOGO_OFICIAL)
    catalogo = CatalogoCEST.carregar(RAIZ / "cest-confaz.json", 90)

    def requisicao(metodo: str, rota: str, corpo: bytes = b"", tipo: str = "application/json") -> dict:
        entrada = BytesIO(
            f"{metodo} {rota} HTTP/1.0\r\nHost: 127.0.0.1:8771\r\n"
            f"Content-Length: {len(corpo)}\r\nContent-Type: {tipo}\r\n\r\n".encode() + corpo
        )
        saida = BytesIO()
        transporte = SimpleNamespace(makefile=lambda *_: entrada, sendall=saida.write)
        PainelHTTP(transporte, ("127.0.0.1", 0), SimpleNamespace(server_port=8771), historico=historico,
                   edicoes_cbenef=edicoes, catalogo_cest=catalogo)
        cabecalho, dados = saida.getvalue().split(b"\r\n\r\n", 1)
        assert cabecalho.splitlines()[0].split()[1] == b"200", dados
        return json.loads(dados)

    resultado = requisicao("POST", "/api/revisar?emitente=auto&destinatario=a_confirmar",
                           xml.read_bytes(), "application/xml")
    candidatos = [
        (caso, conferencia)
        for caso in resultado["casos_semelhantes"]
        if caso.get("decisao_pendente_de_confirmacao") is True
        for conferencia in caso["conferencias"]
        if f"Item {caso['item']}: {conferencia['alerta']}" in resultado["alertas"]
    ]
    assert {conferencia["decisao"] for _, conferencia in candidatos} == {"correto", "divergente"}
    assert {caso["revisao_id"] for caso, _ in candidatos} == set(origens[:2])
    caso, conferencia = candidatos[0]
    assert conferencia["resposta"].startswith("Decisão sintética")
    alerta = f"Item {caso['item']}: {conferencia['alerta']}"
    rota = f"/api/historico/{resultado['id_historico']}"
    assert alerta not in requisicao("GET", rota).get("alertas_confirmados", [])
    requisicao("POST", rota + "/conferencia", json.dumps({
        "confirmar": True, "alertas": [alerta], "decisao": conferencia["decisao"],
        "resposta": "Justificativa da revisão atual",
    }).encode())
    salva = requisicao("GET", rota)
    assert salva["decisoes_alertas"][alerta] == conferencia["decisao"]
    assert salva["respostas_conferencia"][alerta] == "Justificativa da revisão atual"


@pytest.fixture
def conexao(tmp_path: Path) -> Iterator[HTTPConnection]:
    banco = tmp_path / "teste.sqlite3"
    base_legal = BaseLegal(banco)
    base_legal.importar(RAIZ / "exemplo-base-legal.json")
    handler = partial(PainelHTTP, historico=Historico(banco), base_legal=base_legal, demonstracao=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=3)
        try:
            yield cliente
        finally:
            cliente.close()
            servidor.shutdown()
            thread.join()


def test_painel_entrega_pagina_e_assets(conexao: HTTPConnection) -> None:
    for rota, tipo in [("/", "text/html"), ("/estilo.css", "text/css"), ("/painel.js", "text/javascript")]:
        conexao.request("GET", rota)
        resposta = conexao.getresponse()
        assert resposta.status == 200
        assert resposta.headers["Content-Type"].startswith(tipo)
        assert resposta.read()


def test_exemplo_e_upload_usam_mesma_revisao(conexao: HTTPConnection) -> None:
    conexao.request("POST", "/api/exemplo" + PARAMETROS, b"", XML)
    resposta = conexao.getresponse()
    assert resposta.status == 200
    exemplo = json.loads(resposta.read())
    assert len(exemplo["erros"]) == 2
    assert exemplo["fontes_legais"][0]["itens"] == [1, 2]

    conexao.request("POST", "/api/revisar" + PARAMETROS, (RAIZ / "exemplo.xml").read_bytes(), XML)
    resposta = conexao.getresponse()
    assert resposta.status == 200
    salva = json.loads(resposta.read())
    assert salva.pop("casos_semelhantes") == []
    assert len(salva.pop("hash_xml")) == 64
    assert salva == {**exemplo, "id_historico": 1}

    conexao.request("GET", "/api/historico")
    resposta = conexao.getresponse()
    assert resposta.status == 200
    registros = json.loads(resposta.read())["revisoes"]
    assert [registro["id"] for registro in registros] == [1]
    assert registros[0]["uf_emitente"] == "SP"

    conexao.request("GET", "/api/historico/1")
    resposta = conexao.getresponse()
    assert resposta.status == 200
    reaberta = json.loads(resposta.read())
    assert reaberta["hash_xml"]
    assert reaberta.pop("casos_semelhantes") == []
    reaberta.pop("hash_xml")
    assert reaberta == salva

    conexao.request("GET", "/api/historico/2")
    resposta = conexao.getresponse()
    assert resposta.status == 404
    resposta.read()

    xml = (RAIZ / "exemplo.xml").read_bytes()
    conexao.request("POST", "/api/revisar" + PARAMETROS, xml + b"\n", XML)
    resposta = conexao.getresponse()
    assert resposta.status == 200
    casos = json.loads(resposta.read())["casos_semelhantes"]
    assert [(caso["item"], caso["revisao_id"]) for caso in casos] == [(1, 1), (2, 1)]

    conexao.request("POST", "/api/revisar" + PARAMETROS, xml, XML)
    resposta = conexao.getresponse()
    assert resposta.status == 200
    assert {caso["revisao_id"] for caso in json.loads(resposta.read())["casos_semelhantes"]} == {2}


def test_historico_reabre_banco(tmp_path: Path) -> None:
    caminho = tmp_path / "revisoes.sqlite3"
    # Registros antigos não têm achados; a reabertura deve preservar o JSON original.
    dados = {"parecer": "Parecer", "tabela_cbenef": {"versao": "20260901"}}
    identificador = Historico(caminho).salvar(dados, "2026-11-27", "SP")
    reaberta = Historico(caminho).obter(identificador)
    assert reaberta == {**dados, "id_historico": identificador}
    assert "achados" not in reaberta


def test_configuracao_gemini_e_recuperacao(conexao, monkeypatch) -> None:
    configuracao = ConfiguracaoIA()
    inicializador = PainelHTTP.__init__

    def configurar(self, *args, **kwargs):
        inicializador(self, *args, **kwargs, configuracao=configuracao)

    chamadas = 0

    def gerar(self, dados):
        nonlocal chamadas
        chamadas += 1
        if chamadas == 1:
            raise ParecerIndisponivel("Tempo de espera excedido.")
        return "Parecer recuperado.", [dados["fontes_legais"][0]["codigo"]]

    monkeypatch.setattr(PainelHTTP, "__init__", configurar)
    monkeypatch.setattr(AnalisadorGemini, "gerar_contextual", gerar)
    corpo = json.dumps({"provedor": "gemini", "chave": ' $env:GEMINI_API_KEY = "chave-de-teste" '})
    conexao.request("POST", "/api/configuracao-ia", corpo, {
        "Content-Type": "application/json", "Origin": "https://externo.example",
    })
    resposta = conexao.getresponse()
    assert resposta.status == 403
    resposta.read()

    conexao.request("POST", "/api/configuracao-ia", corpo, {"Content-Type": "application/json"})
    resposta = conexao.getresponse()
    assert resposta.status == 200
    assert b"chave-de-teste" not in resposta.read()
    conexao.request("GET", "/api/configuracao-ia")
    assert json.loads(conexao.getresponse().read())["provedor"] == "gemini"

    conexao.request("POST", "/api/revisar" + PARAMETROS, (RAIZ / "exemplo.xml").read_bytes(), XML)
    inicial = json.loads(conexao.getresponse().read())
    assert inicial["origem_parecer"] == "simulado"
    assert inicial["id_historico"] == 1
    assert inicial["aviso_parecer"]
    assert inicial["progresso_parecer"]["itens_concluidos"] == []
    for _ in range(2):
        conexao.request("POST", "/api/historico/1/parecer")
        resposta = conexao.getresponse()
        assert resposta.status == 200
        recuperada = json.loads(resposta.read())
        assert recuperada["origem_parecer"] == "gemini"
        assert "aviso_parecer" not in recuperada
        assert recuperada["itens"] == inicial["itens"]
        assert recuperada["progresso_parecer"]["itens_concluidos"] == [i["numero"] for i in inicial["itens"]]
    assert chamadas == 2
    conexao.request("GET", "/api/historico/1")
    assert json.loads(conexao.getresponse().read()) == recuperada


def test_busca_semantica_e_contingencia_pelo_painel(conexao, monkeypatch) -> None:
    modelo = EmbeddingsOllama("teste")
    inicializador = PainelHTTP.__init__

    def configurar(self, *args, **kwargs):
        inicializador(self, *args, **kwargs, vetorizador=modelo)

    monkeypatch.setattr(PainelHTTP, "__init__", configurar)
    monkeypatch.setattr(modelo, "gerar", lambda textos: [[1, 0] for _ in textos])
    xml = (RAIZ / "exemplo.xml").read_bytes()
    for sufixo in (b"", b"\n"):
        conexao.request("POST", "/api/revisar" + PARAMETROS, xml + sufixo, XML)
        resposta = conexao.getresponse()
        assert resposta.status == 200
        dados = json.loads(resposta.read())
    assert dados["modelo_embeddings"] == "teste"
    assert {caso["metodo"] for caso in dados["casos_semelhantes"]} == {"semantico"}

    def indisponivel(textos):
        raise EmbeddingsIndisponiveis("Fora do ar.")

    monkeypatch.setattr(modelo, "gerar", indisponivel)
    conexao.request("POST", "/api/revisar" + PARAMETROS, xml + b"\n\n", XML)
    resposta = conexao.getresponse()
    assert resposta.status == 200
    dados = json.loads(resposta.read())
    assert "Busca lexical utilizada" in dados["aviso_similaridade"]
    assert {caso["metodo"] for caso in dados["casos_semelhantes"]} == {"lexical"}


@pytest.mark.parametrize("falha", [False, True])
def test_parecer_e_sua_origem_sao_persistidos(conexao, monkeypatch, falha) -> None:
    def gerar(self, dados):
        if falha:
            raise ParecerIndisponivel("Modelo de teste indisponível.")
        return "Parecer de teste.", [dados["fontes_legais"][0]["codigo"]]

    monkeypatch.setattr(AnalisadorOllama, "gerar_contextual", gerar)
    inicializador = PainelHTTP.__init__

    def configurar(self, *args, **kwargs):
        inicializador(self, *args, **kwargs, analisador=AnalisadorOllama("teste"))

    monkeypatch.setattr(PainelHTTP, "__init__", configurar)
    conexao.request("POST", "/api/revisar" + PARAMETROS, (RAIZ / "exemplo.xml").read_bytes(), XML)
    resposta = conexao.getresponse()
    assert resposta.status == 200
    dados = json.loads(resposta.read())
    assert dados["origem_parecer"] == ("simulado" if falha else "ollama")
    assert ("aviso_parecer" in dados) is falha
    conexao.request("GET", "/api/historico/1")
    assert json.loads(conexao.getresponse().read()) == dados


@pytest.mark.parametrize(("rota", "corpo", "status"), [
    ("/api/revisar" + PARAMETROS, b"<NFe>", 400),
    ("/api/exemplo", b"", 400),
])
def test_falha_de_entrada(conexao: HTTPConnection, rota: str, corpo: bytes, status: int) -> None:
    conexao.request("POST", rota, corpo, XML)
    resposta = conexao.getresponse()
    assert resposta.status == status
    assert json.loads(resposta.read())["mensagem"]


def test_limite_rejeitado_antes_de_ler_corpo(conexao: HTTPConnection) -> None:
    conexao.request("POST", "/api/revisar" + PARAMETROS, b"", {
        **XML, "Content-Length": str(LIMITE_XML + 1),
    })
    resposta = conexao.getresponse()
    assert resposta.status == 413
    assert "5 MiB" in json.loads(resposta.read())["mensagem"]

@pytest.mark.parametrize("falha,status,trecho", [
    (404, 404, "não encontrado"), (429, 429, "Limite"), (503, 502, "indisponível"),
    ("timeout", 504, "esgotado"), ("json", 502, "inválida"),
])
def test_revisar_apos_falha_cadastral(conexao, monkeypatch, falha, status, trecho):
    from io import BytesIO
    from urllib.error import HTTPError, URLError

    def consultar(url, timeout):
        if falha == "timeout":
            raise URLError(TimeoutError())
        if falha == "json":
            return BytesIO(b"{}")
        raise HTTPError(url, falha, "erro", {}, BytesIO())

    monkeypatch.setattr("revisor_fiscal.cadastro.urlopen", consultar)
    conexao.request("GET", "/api/cnpj/00000000000001")
    resposta = conexao.getresponse()
    assert resposta.status == status
    assert trecho in json.loads(resposta.read())["mensagem"]
    conexao.request("POST", "/api/revisar" + PARAMETROS + "&cnae=4633801",
                    (RAIZ / "exemplo.xml").read_bytes(), XML)
    resposta = conexao.getresponse()
    assert resposta.status == 200
    assert json.loads(resposta.read())["contexto_declarado"]["cnae"] == "4633801"

def test_confirmar_e_reabrir_alerta(conexao):
    conexao.request("POST", "/api/revisar" + PARAMETROS, (RAIZ / "exemplo.xml").read_bytes().replace(b"16010000", b"99999999"), XML)
    dados = json.loads(conexao.getresponse().read())
    rota = "/api/historico/" + str(dados["id_historico"])
    alerta = dados["alertas"][0]
    for decisao in ("correto", "divergente", "pendente"):
        confirmar = decisao != "pendente"
        conexao.request("POST", rota + "/conferencia", json.dumps({"confirmar": confirmar, "decisao": decisao if confirmar else "anterior", "alertas": [alerta]}),
                        {"Content-Type": "application/json"})
        resposta = conexao.getresponse()
        assert resposta.status == 200
        resposta.read()
        conexao.request("GET", rota)
        atual = json.loads(conexao.getresponse().read())
        assert atual.get("alertas_confirmados", []) == ([alerta] if confirmar else [])
        assert atual.get("decisoes_alertas", {}) == ({alerta: decisao} if confirmar else {})
        assert atual["alertas"] == dados["alertas"]

def test_consulta_alternativa_retorna_cnae(conexao, monkeypatch):
    from io import BytesIO

    cnpj = "00000000000001"
    def consultar(url, timeout):
        assert url == "https://publica.cnpj.ws/cnpj/" + cnpj
        cadastro = {"estabelecimento": {"cnpj": cnpj, "atividade_principal": {"id": "4633801", "descricao": "Atacado"},
                    "atividades_secundarias": [{"descricao": "Varejo"}]}}
        return BytesIO(json.dumps(cadastro).encode())
    monkeypatch.setattr("revisor_fiscal.cadastro.urlopen", consultar)
    conexao.request("GET", "/api/cnpj/" + cnpj + "/alternativa")
    resposta = conexao.getresponse()
    assert resposta.status == 200
    assert json.loads(resposta.read()) == {"codigo": "4633801", "descricao": "Atacado",
                                           "secundarios": ["Varejo"], "fonte": "CNPJ.ws"}

@pytest.mark.parametrize("crt,esperado", [("1","simples_nacional"), ("2","simples_nacional"),
                                          ("3","regime_normal"), ("4","mei")])
def test_emitente_automatico(conexao, crt, esperado):
    xml = (RAIZ / "exemplo.xml").read_bytes().replace(b"<CRT>3</CRT>", f"<CRT>{crt}</CRT>".encode())
    conexao.request("POST", "/api/revisar?destinatario=regime_normal", xml, XML)
    resposta = conexao.getresponse()
    assert resposta.status == 200
    assert json.loads(resposta.read())["regime_emitente"] == esperado

def test_regime_destinatario_pendente_preserva_revisao(conexao):
    xml = (RAIZ / "exemplo.xml").read_bytes()
    conexao.request("POST", "/api/revisar?destinatario=a_confirmar", xml, XML)
    resposta = conexao.getresponse()
    assert resposta.status == 200
    resultado = json.loads(resposta.read())
    assert resultado["regime_destinatario"] == "a_confirmar"
    assert resultado["status"] == "revisada" and resultado["itens"]
    assert any("Regime do destinatário pendente" in alerta for alerta in resultado["alertas"])

def test_fora_de_sp_dispensa_regimes(conexao):
    xml = (RAIZ / "exemplo.xml").read_bytes().replace(b"<UF>SP</UF>", b"<UF>MG</UF>")
    conexao.request("POST", "/api/revisar", xml, XML)
    resposta = conexao.getresponse()
    assert resposta.status == 200
    assert json.loads(resposta.read())["status"] == "ignorada"

def test_teste_de_modelo_exige_configuracao(conexao):
    conexao.request("POST", "/api/testar-ia")
    resposta = conexao.getresponse()
    assert resposta.status == 400
    assert "Aplique" in json.load(resposta)["mensagem"]


def test_freellm_le_env_do_projeto(tmp_path, monkeypatch):
    import painel

    monkeypatch.setattr(painel, "RAIZ", tmp_path)
    monkeypatch.setenv("FREELLM_API_KEY", "teste-terminal")
    assert painel._chave_freellm() == "teste-terminal"
    (tmp_path / ".env").write_text('FREELLM_API_KEY="teste-projeto"', encoding="utf-8-sig")
    assert painel._chave_freellm() == "teste-projeto"
