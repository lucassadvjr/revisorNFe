"""Testes HTTP do painel local com o motor fiscal real."""
import json
from collections.abc import Iterator
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from threading import Thread
from pathlib import Path

import pytest

from painel import LIMITE_XML, RAIZ, ConfiguracaoIA, PainelHTTP
from revisor_fiscal.llm_analyzer import AnalisadorGemini
from revisor_fiscal.embeddings import EmbeddingsIndisponiveis, EmbeddingsOllama
from revisor_fiscal.llm_analyzer import AnalisadorOllama, ParecerIndisponivel
from revisor_fiscal.historico import Historico
from revisor_fiscal.base_legal import BaseLegal
from revisor_fiscal.cbenef import carregar_edicoes

PARAMETROS = "?emitente=lucro_presumido&destinatario=simples_nacional"
XML = {"Content-Type": "application/xml"}


@pytest.fixture
def conexao(tmp_path: Path) -> Iterator[HTTPConnection]:
    banco = tmp_path / "teste.sqlite3"
    base_legal = BaseLegal(banco)
    base_legal.importar(RAIZ / "exemplo-base-legal.json")
    handler = partial(PainelHTTP, historico=Historico(banco), base_legal=base_legal, demonstracao=True)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=15)
        try:
            yield cliente
        finally:
            cliente.close()
            servidor.shutdown()
            thread.join()


def test_painel_entrega_pagina_e_assets(conexao: HTTPConnection) -> None:
    scripts = [(f"/js/{nome}.js", "text/javascript") for nome in ("base", "formulario", "alertas", "conclusao", "itens", "acoes")]
    scripts += [("/blueajuda", "text/html"), ("/blueajuda/blueajuda.js", "text/javascript")]
    for rota, tipo in [("/", "text/html"), ("/estilo.css", "text/css"), ("/favicon.svg", "image/svg+xml"), *scripts]:
        conexao.request("GET", rota)
        resposta = conexao.getresponse()
        assert resposta.status == 200
        assert resposta.headers["Content-Type"].startswith(tipo)
        assert resposta.read()


def test_revalidacao_apenas_para_assets(conexao: HTTPConnection) -> None:
    """Um asset inalterado não retransmite o corpo; HTML e API não ficam no cache."""
    conexao.request("GET", "/estilo.css")
    resposta = conexao.getresponse()
    etag = resposta.headers["ETag"]
    assert etag and resposta.read()
    conexao.request("GET", "/estilo.css", headers={"If-None-Match": "W/" + etag})
    resposta = conexao.getresponse()
    assert resposta.status == 304 and resposta.headers["ETag"] == etag
    assert not resposta.read()
    for rota in ("/", "/api/historico"):
        conexao.request("GET", rota, headers={"If-None-Match": "*"})
        resposta = conexao.getresponse()
        assert resposta.status == 200 and resposta.headers["Cache-Control"] == "no-store"
        assert resposta.read()


@pytest.mark.parametrize("identificador", ["0", "-1", "01", "1234567890123456789", "abc"])
def test_rotas_do_historico_rejeitam_identificadores_invalidos(conexao, identificador):
    caminho = f"/api/historico/{identificador}"
    for metodo, sufixo in (("GET", ""), ("POST", "/parecer"),
                           ("POST", "/conferencia"), ("POST", "/pesquisar-pendencias")):
        conexao.request(metodo, caminho + sufixo)
        resposta = conexao.getresponse()
        assert resposta.status == 404, (metodo, caminho + sufixo)
        assert json.loads(resposta.read()) == {
            "mensagem": "Revisão não encontrada." if metodo == "GET" else "Rota inexistente.",
        }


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
    assert reaberta.pop("conclusao")["tipo"] in {"pendente", "sem-divergencias"}  # derivada, não gravada
    assert reaberta == {**dados, "id_historico": identificador}
    assert "achados" not in reaberta


def test_historico_completa_descricao_da_mesma_referencia_cbenef(conexao, monkeypatch, tmp_path: Path) -> None:
    edicoes = carregar_edicoes(RAIZ / "cbenef-sp-20260901.json")
    edicao = edicoes[0]
    referencia = edicao.codigos["SP020390"]
    inicializador = PainelHTTP.__init__

    def configurar(self, *args, **kwargs):
        inicializador(self, *args, edicoes_cbenef=edicoes, **kwargs)

    monkeypatch.setattr(PainelHTTP, "__init__", configurar)
    tabela = {"versao": edicao.versao, "fonte": edicao.fonte, "inicio": edicao.inicio.isoformat()}
    itens = [
        {"numero": 1, "cbenef": "SP020390", "dispositivo_cbenef": referencia.dispositivo},
        {"numero": 2, "cbenef": "SP020390", "dispositivo_cbenef": "Outro dispositivo"},
    ]
    identificador = Historico(tmp_path / "teste.sqlite3").salvar(
        {"tabela_cbenef": tabela, "itens": itens}, "2026-11-27", "SP",
    )
    conexao.request("GET", f"/api/historico/{identificador}")
    resposta = conexao.getresponse()
    assert resposta.status == 200
    primeiro, segundo = json.loads(resposta.read())["itens"]
    assert primeiro["descricao_cbenef"] == referencia.descricao_abreviada
    assert "descricao_cbenef" not in segundo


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
    corpo = json.dumps({"provedor": "gemini", "chave": ' $env:GEMINI_API_KEY = "chave-de-teste" ',
                        "autorizar_envio_externo": True})
    conexao.request("POST", "/api/configuracao-ia", b"", {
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


@pytest.mark.parametrize("origem", ["ollama", "simulado", "gemini"])
def test_parecer_e_sua_origem_sao_persistidos(conexao, monkeypatch, origem) -> None:
    from revisor_fiscal.llm_analyzer import AnalisadorComReserva, FalhaTemporaria

    def gerar(self, dados):
        if origem == "simulado":
            raise ParecerIndisponivel("Modelo de teste indisponível.")
        if origem == "gemini" and isinstance(self, AnalisadorOllama):
            raise FalhaTemporaria("Principal ocupado", 1)
        return "Parecer de teste.", [dados["fontes_legais"][0]["codigo"]]

    monkeypatch.setattr(AnalisadorOllama, "gerar_contextual", gerar)
    monkeypatch.setattr(AnalisadorGemini, "gerar_contextual", gerar)
    inicializador = PainelHTTP.__init__

    def configurar(self, *args, **kwargs):
        principal = AnalisadorOllama("teste")
        analisador = AnalisadorComReserva(principal, AnalisadorGemini("chave-ficticia", "reserva")) if origem == "gemini" else principal
        inicializador(self, *args, **kwargs, analisador=analisador)

    monkeypatch.setattr(PainelHTTP, "__init__", configurar)
    conexao.request("POST", "/api/revisar" + PARAMETROS, (RAIZ / "exemplo.xml").read_bytes(), XML)
    resposta = conexao.getresponse()
    assert resposta.status == 200
    dados = json.loads(resposta.read())
    assert dados["origem_parecer"] == origem
    assert ("aviso_parecer" in dados) == (origem == "simulado")
    if origem != "simulado":
        modelo = "reserva" if origem == "gemini" else "teste"
        assert dados["modelo_parecer"] == modelo
        assert all(r["provedor"] == origem and r["modelo"] == modelo and r["via_reserva"] == (origem == "gemini")
                   for r in dados["respostas_ia_parecer"])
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
    xml = (RAIZ / "exemplo.xml").read_bytes().replace(b"<UF>SP</UF>", b"<UF>RJ</UF>")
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

@pytest.mark.parametrize("metodo,rota,cabecalho", [
    ("GET", "/api/historico", "Host"),
    ("GET", "/estilo.css", "Host"),
    ("GET", "/", "Origin"),
    ("POST", "/api/exemplo", "Origin"),
    ("POST", "/api/parametros-analista", "Origin"),
    ("GET", "/api/parametros-analista", "Host"),
    ("OPTIONS", "/", "Host"),
])
def test_painel_rejeita_origem_externa(conexao, metodo, rota, cabecalho):
    host = f"evil.example:{conexao.port}"
    valor = host if cabecalho == "Host" else f"http://{host}"
    conexao.request(metodo, rota, headers={cabecalho: valor})
    resposta = conexao.getresponse()
    resposta.read()
    assert resposta.status == 403

def test_cadastro_cache_e_log_privado(conexao, monkeypatch, capsys):
    chamadas = []
    def consultar(cnpj, fonte):
        chamadas.append((cnpj, fonte))
        return {"cnae_fiscal": 4633801}
    monkeypatch.setattr("painel.consultar_cadastro", consultar)
    for sufixo in ("", "", "/alternativa"):
        conexao.request("GET", "/api/cnpj/12345678000195" + sufixo)
        resposta = conexao.getresponse()
        assert resposta.status == 200
        assert json.loads(resposta.read())["cnae_fiscal"] == 4633801
    assert len(chamadas) == 2
    assert "12345678000195" not in capsys.readouterr().err


def test_configuracao_nao_expoe_chave(conexao, capsys):
    segredo = "segredo-sintetico-para-teste"
    conexao.request("POST", "/api/configuracao-ia",
                    json.dumps({"provedor": "gemini", "chave": segredo, "autorizar_envio_externo": True}),
                    {"Content-Type": "application/json"})
    resposta = conexao.getresponse()
    assert resposta.status == 200
    assert segredo.encode() not in resposta.read()
    conexao.request("GET", "/api/configuracao-ia")
    assert segredo.encode() not in conexao.getresponse().read()
    assert segredo not in capsys.readouterr().err

def test_importacao_com_mesma_chave_oferece_revisao_anterior(conexao):
    chave = "35261112345678000195550010000000011000000010"
    xml = (RAIZ / "exemplo.xml").read_bytes().replace(
        b'<infNFe versao=', f'<infNFe Id="NFe{chave}" versao='.encode(), 1)
    for status in (200, 409):
        conexao.request("POST", "/api/revisar" + PARAMETROS, xml, XML)
        resposta = conexao.getresponse()
        assert resposta.status == status
        dados = json.loads(resposta.read())
        if status == 200:
            anterior = dados["id_historico"]
        else:
            assert dados["revisao_existente"] == anterior


@pytest.fixture
def conexao_real(tmp_path: Path) -> Iterator[HTTPConnection]:
    handler = partial(PainelHTTP, historico=Historico(tmp_path / "real.sqlite3"), demonstracao=False)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=5)
        try:
            yield cliente
        finally:
            cliente.close()
            servidor.shutdown()
            thread.join()


def _revisar_fixture(conexao: HTTPConnection, consulta: str, numero: str) -> dict:
    xml = (Path(__file__).parent / "fixtures" / "predbc_invertido.xml").read_text(encoding="utf-8")
    conexao.request("POST", "/api/revisar?" + consulta,
                    xml.replace("<nNF>8973</nNF>", f"<nNF>{numero}</nNF>").encode(), XML)
    resposta = conexao.getresponse()
    corpo = json.loads(resposta.read())
    assert resposta.status == 200, corpo
    return corpo


def test_perfis_reaproveitam_regime_finalidade_e_atividade(conexao_real: HTTPConnection) -> None:
    primeira = _revisar_fixture(conexao_real, "emitente=auto&destinatario=lucro_real&finalidade=revenda"
                                "&atividade=atacadista&cnae=4639701", "1")
    assert "perfis_aplicados" not in primeira
    assert primeira["finalidade_compra"] == "revenda"

    segunda = _revisar_fixture(conexao_real, "emitente=auto&destinatario=a_confirmar", "2")
    assert segunda["regime_destinatario"] == "lucro_real"
    assert segunda["finalidade_compra"] == "revenda"
    assert segunda["contexto_declarado"] == {"cnae": "4639701", "atividade": "atacadista"}
    assert segunda["perfis_aplicados"]["destinatario"]["revisao_origem"] == primeira["id_historico"]
    assert not any("Regime do destinatário pendente" in a for a in segunda["alertas"])

    conexao_real.request("GET", "/api/perfis/11222333000181/11444777000161")
    perfis = json.loads(conexao_real.getresponse().read())
    assert perfis["destinatario"]["regime"] == "lucro_real"
    assert perfis["fornecedor"]["atividade"] == "atacadista"


def test_formulario_prevalece_sobre_perfil(conexao_real: HTTPConnection) -> None:
    _revisar_fixture(conexao_real, "emitente=auto&destinatario=lucro_real", "1")
    segunda = _revisar_fixture(conexao_real, "emitente=auto&destinatario=simples_nacional", "2")
    assert segunda["regime_destinatario"] == "simples_nacional"
    assert "destinatario" not in segunda.get("perfis_aplicados", {})


def test_finalidade_invalida_recusada(conexao_real: HTTPConnection) -> None:
    xml = (Path(__file__).parent / "fixtures" / "predbc_invertido.xml").read_bytes()
    conexao_real.request("POST", "/api/revisar?destinatario=lucro_real&finalidade=doacao", xml, XML)
    resposta = conexao_real.getresponse()
    assert resposta.status == 400
    resposta.read()


def test_painel_aceita_localhost_e_query_string(conexao):
    porta = conexao.port
    conexao.request("GET", "/?origem=atalho", headers={"Host": f"localhost:{porta}"})
    resposta = conexao.getresponse()
    assert resposta.status == 200 and b"Revisor Fiscal" in resposta.read()
    conexao.request("GET", "/api/historico?x=1", headers={"Host": f"LOCALHOST:{porta}", "Origin": f"http://localhost:{porta}"})
    resposta = conexao.getresponse()
    resposta.read()
    assert resposta.status == 200
    conexao.request("GET", "/", headers={"Host": f"localhost:{porta}", "Origin": f"http://127.0.0.1:{porta}"})
    resposta = conexao.getresponse()
    resposta.read()
    assert resposta.status == 403


ENTRADAS_INVALIDAS = [
    ("POST", "/api/revisar?destinatario=lucro_real", b"nao e xml", {"Content-Type": "application/xml"}),
    ("POST", "/api/revisar?destinatario=lucro_real", b"<NFe><infNFe>", {"Content-Type": "application/xml"}),
    ("POST", "/api/revisar?destinatario=lucro_real",
     b'<?xml version="1.0"?><!DOCTYPE a [<!ENTITY b "c">]><nfeProc/>', {"Content-Type": "application/xml"}),
    ("POST", "/api/revisar?destinatario=lucro_real", b"", {"Content-Type": "application/xml", "Content-Length": "abc"}),
    ("POST", "/api/revisar?destinatario=lucro_real", "FIXTURE", {"Content-Type": "application/xml", "X-Fichas": "%7Bquebrado"}),
    ("POST", "/api/revisar?destinatario=lucro_real", "FIXTURE", {"Content-Type": "application/xml", "X-Fichas": "%5B1%2C2%5D"}),
    ("POST", "/api/revisar?destinatario=lucro_real", "FIXTURE", {"Content-Type": "application/xml", "X-Fichas": "%7B%2299%22%3A%22x%22%7D"}),
    ("POST", "/api/revisar?destinatario=lucro_real&emitente=rei", "FIXTURE", {"Content-Type": "application/xml"}),
    ("POST", "/api/revisar?destinatario=lucro_real&cnae=12", "FIXTURE", {"Content-Type": "application/xml"}),
    ("POST", "/api/revisar?destinatario=lucro_real&atividade=pirata", "FIXTURE", {"Content-Type": "application/xml"}),
    ("POST", "/api/revisar?destinatario=imperio", "FIXTURE", {"Content-Type": "application/xml"}),
    ("POST", "/api/revisar", "FIXTURE", {"Content-Type": "text/plain"}),
    ("POST", "/api/historico/999/conferencia", b'{"confirmar": true, "alertas": ["x"]}', {"Content-Type": "application/json"}),
    ("POST", "/api/historico/1/conferencia", b"{nao json", {"Content-Type": "application/json"}),
    ("POST", "/api/historico/1/conferencia", b'{"confirmar": "sim", "alertas": []}', {"Content-Type": "application/json"}),
    ("POST", "/api/historico/999/parecer", b"", {}),
    ("POST", "/api/configuracao-ia", b"[]", {"Content-Type": "application/json"}),
    ("POST", "/api/configuracao-ia", b'{"provedor": "ollama", "porta": "x"}', {"Content-Type": "application/json"}),
    ("POST", "/api/configuracao-ia", b'{"provedor": "ollama", "modelo": "m", "porta": 22}', {"Content-Type": "application/json"}),
    ("POST", "/api/configuracao-ia", b"x" * 5000, {"Content-Type": "application/json"}),
    ("GET", "/api/historico/999", None, {}),
    ("GET", "/api/historico/abc", None, {}),
    ("GET", "/api/perfis/123/456", None, {}),
    ("GET", "/../painel.py", None, {}),
    ("DELETE", "/api/historico/1", None, {}),
]


@pytest.mark.parametrize("metodo,rota,corpo,cabecalhos", ENTRADAS_INVALIDAS)
def test_entradas_invalidas_respondem_4xx(conexao_real, metodo, rota, corpo, cabecalhos):
    if corpo == "FIXTURE":
        corpo = (Path(__file__).parent / "fixtures" / "predbc_invertido.xml").read_bytes()
    conexao_real.request(metodo, rota, corpo, cabecalhos)
    resposta = conexao_real.getresponse()
    conteudo = resposta.read()
    assert 400 <= resposta.status < 500, (resposta.status, conteudo[:200])
    assert b"Traceback" not in conteudo
    conexao_real.request("GET", "/api/historico")
    seguinte = conexao_real.getresponse()
    seguinte.read()
    assert seguinte.status == 200


def test_falha_inesperada_vira_500_em_json(conexao_real, monkeypatch, capsys):
    import painel
    def quebrar(*args, **kwargs):
        raise RuntimeError("segredo interno")
    monkeypatch.setattr(painel, "revisar", quebrar)
    xml = (Path(__file__).parent / "fixtures" / "predbc_invertido.xml").read_bytes()
    conexao_real.request("POST", "/api/revisar?destinatario=lucro_real", xml, XML)
    resposta = conexao_real.getresponse()
    corpo = resposta.read()
    assert resposta.status == 500 and b"segredo" not in corpo
    assert json.loads(corpo)["mensagem"].startswith("Falha interna")


def test_parametros_do_parecer_pelo_painel(conexao_real, tmp_path, monkeypatch):
    from revisor_fiscal import parametros
    monkeypatch.setattr(parametros, "caminho", tmp_path / "parametros-parecer.json")
    conexao_real.request("GET", "/api/parametros-parecer")
    inicial = json.loads(conexao_real.getresponse().read())
    assert inicial["pesquisa_web"] is False and inicial["pesquisa_disponivel"] is False
    corpo = json.dumps({"instrucoes": "Cite o pedido.", "pesquisa_web": True, "dominios_oficiais": ["fazenda.sp.gov.br"]})
    conexao_real.request("POST", "/api/parametros-parecer", corpo.encode(), {"Content-Type": "application/json"})
    resposta = conexao_real.getresponse()
    salvo = json.loads(resposta.read())
    assert resposta.status == 200 and salvo["instrucoes"] == "Cite o pedido." and salvo["atualizado_em"]
    conexao_real.request("POST", "/api/parametros-parecer", b'{"instrucoes": 1}', {"Content-Type": "application/json"})
    resposta = conexao_real.getresponse()
    assert resposta.status == 400 and "instruções" in json.loads(resposta.read())["mensagem"]
def test_freellm_aceita_chave_digitada_sem_expo_la(conexao, capsys):
    corpo = json.dumps({"provedor": "freellm", "modelo": "", "chave": "export FREELLM_API_KEY='sk-digitada-123'",
                        "autorizar_envio_externo": True}).encode()
    conexao.request("POST", "/api/configuracao-ia", corpo, {"Content-Type": "application/json"})
    resposta = conexao.getresponse()
    texto = resposta.read().decode()
    assert resposta.status == 200 and "sk-digitada-123" not in texto
    conexao.request("GET", "/api/configuracao-ia")
    assert "sk-digitada-123" not in conexao.getresponse().read().decode()
    assert "sk-digitada-123" not in capsys.readouterr().err


@pytest.mark.parametrize("provedor", ["gemini", "freellm", "openrouter", "eazydata", "nvidia"])
def test_provedor_externo_exige_autorizacao_explicita(conexao_real, provedor, monkeypatch):
    import painel

    def chave_indisponivel(*args):
        pytest.fail("A configuração sem consentimento não deve procurar credenciais.")

    monkeypatch.setattr(painel, "_chave_configurada", chave_indisponivel)
    for consentimento in ({}, {"autorizar_envio_externo": "true"}, {"autorizar_envio_externo": 1}):
        conexao_real.request("POST", "/api/configuracao-ia",
                             json.dumps({"provedor": provedor, **consentimento}),
                             {"Content-Type": "application/json"})
        resposta = conexao_real.getresponse()
        assert resposta.status == 400 and "Autorize" in json.loads(resposta.read())["mensagem"]
    conexao_real.request("POST", "/api/revisar" + PARAMETROS + "&parecer=posterior",
                         (RAIZ / "exemplo.xml").read_bytes(), XML)
    resultado = json.loads(conexao_real.getresponse().read())
    assert resultado["status"] == "revisada"
    assert "fila_ia" not in resultado


@pytest.mark.parametrize(("opcoes", "esperado", "reserva"), [
    ([], [], None),
    (["--autorizar-ia-externa", "gemini"], ["gemini"], None),
    (["--autorizar-ia-externa", "gemini", "--reserva-ia-externa", "freellm"],
     ["gemini", "freellm"], "freellm"),
])
def test_inicializacao_ativa_apenas_os_provedores_autorizados(tmp_path, monkeypatch, opcoes, esperado, reserva):
    import sys
    import painel

    carregados = []
    configuracoes = []

    def carregar(provedor, modelo=None):
        carregados.append(provedor)
        analisador = AnalisadorGemini("credencial-ficticia")
        analisador.provedor = provedor
        return analisador

    class InicializacaoVerificada(Exception):
        pass

    def servidor(endereco, handler):
        configuracoes.append(handler.keywords["configuracao"].publica())
        raise InicializacaoVerificada

    monkeypatch.delenv("RENDER_EXTERNAL_HOSTNAME", raising=False)
    monkeypatch.setattr(sys, "argv", ["painel.py", "--banco", str(tmp_path / "banco.db"), *opcoes])
    monkeypatch.setattr(painel, "_analisador_externo", carregar)
    monkeypatch.setattr(painel, "ThreadingHTTPServer", servidor)
    monkeypatch.setattr(painel.parametros, "caminho", tmp_path / "parametros-parecer.json")
    monkeypatch.setattr(painel.tabela_loja, "caminho", tmp_path / "tabela-fiscal-loja.json")
    with pytest.raises(InicializacaoVerificada):
        painel.main()
    assert carregados == esperado
    assert configuracoes[0]["provedor"] == (esperado[0] if esperado else "simulado")
    assert configuracoes[0]["provedor_reserva"] == reserva


def test_autorizacao_gemini_reutiliza_credencial_salva_sem_ativar_reserva(conexao_real, monkeypatch):
    import painel

    monkeypatch.setattr(painel, "_chave_gemini", lambda: "")
    monkeypatch.setattr(painel, "_chave_freellm", lambda: "chave-de-reserva-ficticia")
    monkeypatch.setattr(painel.credenciais, "carregar", lambda: ("credencial-ficticia", "gemini-salvo"))
    conexao_real.request("POST", "/api/configuracao-ia",
                         json.dumps({"provedor": "gemini", "autorizar_envio_externo": True}),
                         {"Content-Type": "application/json"})
    resposta = conexao_real.getresponse()
    assert resposta.status == 200
    dados = json.loads(resposta.read())
    assert dados["modelo"] == "gemini-salvo" and dados["provedor_reserva"] is None


@pytest.mark.parametrize("finalidade", ["revenda", "uso_consumo", "ativo", "industrializacao"])
@pytest.mark.parametrize("rota", [
    ("SP", "SP"), ("RJ", "SP"), ("MG", "MG"), ("SP", "MG"), ("RJ", "MG"), ("SP", "RJ"),
])
def test_cli_painel_e_historico_respeitam_a_fronteira_fiscal(conexao_real, rota, finalidade, tmp_path, capsys):
    from main import main

    origem, destino = rota
    if rota == ("SP", "MG"):
        arquivo = RAIZ / "tests" / "fixtures" / "xml_sinteticos" / "rota_sp_mg.xml"
        xml = arquivo.read_bytes()
    else:
        xml = (RAIZ / "exemplo.xml").read_bytes()
        xml = xml.replace(b"<UF>SP</UF>", f"<UF>{origem}</UF>".encode(), 1)
        # O segundo elemento UF pertence ao destinatário.
        inicio_destino = xml.index(b"<dest>")
        xml = xml[:inicio_destino] + xml[inicio_destino:].replace(b"<UF>SP</UF>", f"<UF>{destino}</UF>".encode(), 1)
        arquivo = tmp_path / "rota.xml"
        arquivo.write_bytes(xml)
    assert main(["--real", "--xml", str(arquivo), "--regime-destinatario", "lucro_real",
                 "--finalidade", finalidade]) == 0
    cli = json.loads(capsys.readouterr().out)

    conexao_real.request("POST", f"/api/revisar?destinatario=lucro_real&finalidade={finalidade}", xml, XML)
    resposta = conexao_real.getresponse()
    assert resposta.status == 200
    api = json.loads(resposta.read())
    esperado = {
        ("SP", "SP"): "real", ("RJ", "SP"): "real",
        ("MG", "MG"): "conferencia_documental", ("SP", "MG"): "conferencia_documental",
        ("RJ", "MG"): "fora_escopo", ("SP", "RJ"): "fora_escopo",
    }[rota]
    assert cli["modo_analise"] == api["modo_analise"] == esperado
    if esperado == "fora_escopo":
        assert cli["status"] == api["status"] == "ignorada"
        assert cli["mensagem"] == api["mensagem"]
        assert ("RJ→MG fora do escopo" if destino == "MG" else "Destinatário em RJ") in api["mensagem"]
        assert "id_historico" not in api and "orientacao_entrada" not in api
        conexao_real.request("GET", "/api/historico")
        assert json.loads(conexao_real.getresponse().read())["revisoes"] == []
    else:
        assert cli["status"] == api["status"] == "revisada"
        assert cli["finalidade_compra"] == api["finalidade_compra"] == finalidade
        assert (cli["orientacao_entrada"] is None) == (esperado == "conferencia_documental")
        assert (api["orientacao_entrada"] is None) == (esperado == "conferencia_documental")
        avisos_mg = [aviso for aviso in cli["avisos_cobertura"] if aviso.startswith("MG:")]
        assert bool(avisos_mg) == (esperado == "conferencia_documental")
        assert avisos_mg == [aviso for aviso in api["avisos_cobertura"] if aviso.startswith("MG:")]
        conexao_real.request("GET", f"/api/historico/{api['id_historico']}")
        resposta = conexao_real.getresponse()
        assert resposta.status == 200
        persistido = json.loads(resposta.read())
        for campo in ("status", "modo_analise", "uf_destinatario", "avisos_cobertura", "achados", "orientacao_entrada"):
            assert persistido[campo] == api[campo], campo


def test_log_correlaciona_revisao_e_parecer_sem_dados_do_xml(conexao_real, capsys, monkeypatch):
    import hashlib

    inicializador = PainelHTTP.__init__

    def configurar(self, *args, **kwargs):
        inicializador(self, *args, **kwargs, analisador=AnalisadorOllama("teste"))

    monkeypatch.setattr(PainelHTTP, "__init__", configurar)
    monkeypatch.setattr(AnalisadorOllama, "gerar_contextual", lambda *_: ("Texto privado do parecer", []))

    xml = (RAIZ / "exemplo.xml").read_bytes()
    inicio = xml.index(b"<xProd>") + len(b"<xProd>")
    fim = xml.index(b"</xProd>", inicio)
    xml = xml[:inicio] + b"Descricao privada para teste" + xml[fim:]
    conexao_real.request("POST", "/api/revisar?destinatario=lucro_real&finalidade=revenda", xml, XML)
    resposta = conexao_real.getresponse()
    dados = json.loads(resposta.read())
    assert resposta.status == 200

    saida = capsys.readouterr().err
    evento, parecer = [json.loads(linha) for linha in saida.splitlines() if linha.startswith("{")]
    assert evento["evento"] == "revisao_processada" and evento["historico"] == "salva"
    assert evento["revisao_id"] == dados["id_historico"]
    assert evento["xml_hash"] == hashlib.sha256(xml).hexdigest()
    assert evento["modo_analise"] == "real" and evento["status"] == "revisada"
    assert evento["regras"] and set(evento["regras"]) <= {a["regra"] for a in dados["achados"]}
    assert evento["erros"] == len(dados["erros"]) and evento["motor_segundos"] >= 0
    assert parecer["evento"] == "parecer_processado" and parecer["estado"] == "concluido"
    assert parecer["revisao_id"] == evento["revisao_id"] and parecer["xml_hash"] == evento["xml_hash"]
    assert parecer["origens"] == [{"provedor": "ollama", "modelo": "teste", "via_reserva": False, "reutilizada": False}]
    assert "Descricao privada para teste" not in saida and "12345678000195" not in saida
    assert "Texto privado do parecer" not in saida


def test_parecer_de_revisao_documental_mg_pode_ser_solicitado(conexao_real, monkeypatch):
    def gerar(_self, dados):
        assert dados["modo_analise"] == "conferencia_documental"
        assert dados["uf_destinatario"] == "MG"
        dados["parecer"] = "Conferência documental de teste."

    monkeypatch.setattr(PainelHTTP, "_gerar_parecer", gerar)
    xml = (RAIZ / "exemplo.xml").read_bytes()
    inicio, destino = xml.split(b"<dest>", 1)
    xml_mg = inicio + b"<dest>" + destino.replace(b"<UF>SP</UF>", b"<UF>MG</UF>", 1)
    conexao_real.request("POST", "/api/revisar?destinatario=lucro_real", xml_mg, XML)
    resposta = conexao_real.getresponse()
    dados = json.loads(resposta.read())
    assert resposta.status == 200 and dados["modo_analise"] == "conferencia_documental"

    conexao_real.request("POST", f"/api/historico/{dados['id_historico']}/parecer")
    resposta = conexao_real.getresponse()
    assert resposta.status == 200 and "documental de teste" in json.loads(resposta.read())["parecer"]


def test_xml_malformado_separa_instrucao_e_detalhe(conexao_real):
    conexao_real.request("POST", "/api/revisar?destinatario=lucro_real", b"<NFe>", XML)
    resposta = conexao_real.getresponse()
    dados = json.loads(resposta.read())
    assert resposta.status == 400
    assert "XML original completo" in dados["mensagem"]
    assert "Falha na leitura" in dados["detalhe"]


def test_render_restringe_painel_e_informa_versao(monkeypatch):
    from base64 import b64encode
    from painel import _TentativasRender

    monkeypatch.setattr(PainelHTTP, "tentativas_render", _TentativasRender())
    monkeypatch.setattr("painel.monotonic", lambda: 100.0)
    monkeypatch.setenv("RENDER_GIT_COMMIT", "commit-de-teste")
    handler = partial(PainelHTTP, host_render="revisor.onrender.com", senha_render="senha-teste")
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=3)
        try:
            cliente.request("GET", "/healthz")
            resposta = cliente.getresponse()
            assert resposta.status == 200
            assert json.loads(resposta.read()) == {"status": "ok", "commit": "commit-de-teste"}

            headers = {"Host": "revisor.onrender.com"}
            cliente.request("GET", "/historico", headers=headers)
            resposta = cliente.getresponse()
            assert resposta.status == 200 and resposta.getheader("WWW-Authenticate") is None
            assert resposta.getheader("Cache-Control") == "no-store"
            assert resposta.headers.get_all("Referrer-Policy") == ["same-origin"]
            formulario = resposta.read().decode()
            assert 'action="/login"' in formulario and 'value="/historico"' in formulario
            assert "senha-teste" not in formulario

            cliente.request("GET", "/login.css", headers=headers)
            resposta = cliente.getresponse()
            assert resposta.status == 200 and "text/css" in resposta.getheader("Content-Type")
            resposta.read()

            cliente.request("GET", "/api/historico", headers=headers)
            resposta = cliente.getresponse()
            assert resposta.status == 401
            assert resposta.headers.get_all("Referrer-Policy") == ["no-referrer"]
            resposta.read()

            operacoes = (
                ("GET", "/api/historico/1"),
                ("POST", "/api/historico/1/conferencia"),
                ("POST", "/api/historico/1/parecer"),
                ("POST", "/api/tabela-loja"),
                ("POST", "/api/configuracao-ia"),
            )
            for metodo, rota in operacoes:
                cliente.request(metodo, rota, headers=headers)
                resposta = cliente.getresponse()
                assert resposta.status == 401, (metodo, rota)
                resposta.read()

            post = {**headers, "Content-Type": "application/x-www-form-urlencoded", "Origin": "https://revisor.onrender.com"}
            cliente.request("POST", "/login", "senha=errada&destino=%2Fhistorico", headers=post)
            resposta = cliente.getresponse()
            assert resposta.status == 401 and resposta.getheader("Set-Cookie") is None
            assert resposta.headers.get_all("Referrer-Policy") == ["same-origin"]
            assert "Senha incorreta" in resposta.read().decode()

            for origem in ("https://outro.example", "null"):
                cliente.request("POST", "/login", "senha=senha-teste", headers={**post, "Origin": origem})
                resposta = cliente.getresponse()
                assert resposta.status == 403
                resposta.read()

            cliente.request("POST", "/login", "senha=senha-teste&destino=%2Fhistorico", headers=post)
            resposta = cliente.getresponse()
            assert resposta.status == 303 and resposta.getheader("Location") == "/historico"
            cookie = resposta.getheader("Set-Cookie")
            assert "; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=28800" in cookie
            resposta.read()

            sessao = cookie.split(";", 1)[0]
            cliente.request("GET", "/api/historico", headers={**headers, "Cookie": sessao})
            resposta = cliente.getresponse()
            assert resposta.status == 200
            assert json.loads(resposta.read()) == {"revisoes": []}

            for metodo, rota in operacoes:
                if metodo == "POST":
                    cliente.request(metodo, rota, headers={
                        **headers, "Cookie": sessao, "Origin": "https://outro.example",
                    })
                    resposta = cliente.getresponse()
                    assert resposta.status == 403, rota
                    resposta.read()

            sessao_alterada = sessao[:-1] + ("1" if sessao[-1] == "0" else "0")
            cliente.request("GET", "/api/historico", headers={**headers, "Cookie": sessao_alterada})
            resposta = cliente.getresponse()
            assert resposta.status == 401
            resposta.read()

            cliente.request("POST", "/login", "senha=senha-teste&destino=https%3A%2F%2Foutro.example", headers=post)
            resposta = cliente.getresponse()
            assert resposta.status == 303 and resposta.getheader("Location") == "/"
            resposta.read()

            expiracao = int(sessao.split("=", 1)[1].split(".", 1)[0])
            monkeypatch.setattr("painel.time", lambda: expiracao)
            cliente.request("GET", "/api/historico", headers={**headers, "Cookie": sessao})
            resposta = cliente.getresponse()
            assert resposta.status == 401
            resposta.read()

            headers["Authorization"] = "Basic " + b64encode(b"revisor:senha-teste").decode("ascii")
            cliente.request("GET", "/", headers={**headers, "Origin": "https://outro.example"})
            resposta = cliente.getresponse()
            assert resposta.status == 403
            resposta.read()

            cliente.request("GET", "/", headers=headers)
            resposta = cliente.getresponse()
            assert resposta.status == 200
            assert resposta.read()

            # Uma falha no formulário acima e nove no Basic compartilham a janela.
            for _ in range(9):
                cliente.request("GET", "/api/historico", headers={**headers, "Authorization": "Basic incorreta"})
                resposta = cliente.getresponse()
                assert resposta.status == 401
                resposta.read()
            cliente.request("POST", "/login", "senha=senha-teste", headers=post)
            resposta = cliente.getresponse()
            assert resposta.status == 429 and resposta.getheader("Retry-After") == "60"
            resposta.read()
            monkeypatch.setattr("painel.time", lambda: expiracao - 1)
            cliente.request("GET", "/api/historico", headers={**headers, "Cookie": sessao})
            resposta = cliente.getresponse()
            assert resposta.status == 200
            resposta.read()
            monkeypatch.setattr("painel.monotonic", lambda: 160.0)
            cliente.request("GET", "/", headers=headers)
            resposta = cliente.getresponse()
            assert resposta.status == 200
            resposta.read()
        finally:
            cliente.close()
            servidor.shutdown()
            thread.join()


def test_inicializacao_sem_opcoes_reabre_gemini_salvo(tmp_path, monkeypatch):
    """Quem salvou a chave no perfil Windows não precisa reconfigurar a IA a cada abertura do painel."""
    import sys
    import painel

    class Verificado(Exception):
        pass

    configuracoes = []

    def servidor(endereco, handler):
        configuracoes.append(handler.keywords["configuracao"].publica())
        raise Verificado

    monkeypatch.delenv("RENDER_EXTERNAL_HOSTNAME", raising=False)
    monkeypatch.setattr(sys, "argv", ["painel.py", "--banco", str(tmp_path / "banco.db")])
    monkeypatch.setattr(painel.credenciais, "carregar", lambda: ("credencial-ficticia", "gemini-salvo"))
    monkeypatch.setattr(painel, "ThreadingHTTPServer", servidor)
    monkeypatch.setattr(painel.parametros, "caminho", tmp_path / "parametros-parecer.json")
    monkeypatch.setattr(painel.tabela_loja, "caminho", tmp_path / "tabela-fiscal-loja.json")
    with pytest.raises(Verificado):
        painel.main()
    assert configuracoes[0]["provedor"] == "gemini" and configuracoes[0]["modelo"] == "gemini-salvo"


def test_inicializacao_com_chave_salva_ilegivel_segue_sem_ia(monkeypatch, capsys):
    import painel

    def falha():
        raise OSError("DPAPI recusou")

    monkeypatch.setattr(painel.credenciais, "carregar", falha)
    assert painel._gemini_salvo() is None
    assert "Configure a IA no painel" in capsys.readouterr().out


def test_salvar_chave_sem_redigitar_usa_a_chave_ativa(tmp_path, monkeypatch):
    import painel

    salvas = []
    monkeypatch.setattr(painel.credenciais, "salvar", lambda chave, modelo: salvas.append((chave, modelo)))
    handler = partial(PainelHTTP, historico=Historico(tmp_path / "h.sqlite3"), configuracao=painel.ConfiguracaoIA())
    base = {"provedor": "gemini", "autorizar_envio_externo": True}
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01})
        thread.start()
        cliente = HTTPConnection("127.0.0.1", servidor.server_port, timeout=5)
        try:
            for corpo in ({**base, "chave": "credencial-ficticia"}, {**base, "lembrar": True}):
                cliente.request("POST", "/api/configuracao-ia", json.dumps(corpo), {"Content-Type": "application/json"})
                resposta = cliente.getresponse()
                assert resposta.status == 200 and "credencial-ficticia" not in resposta.read().decode()
        finally:
            cliente.close()
            servidor.shutdown()
            thread.join()
    assert salvas == [("credencial-ficticia", painel.MODELO_GEMINI_PADRAO)]


def test_falha_ao_salvar_chave_explica_o_motivo(conexao_real, monkeypatch):
    import painel

    def falha(chave, modelo):
        raise OSError("Salvar a chave neste computador requer Windows.")

    monkeypatch.setattr(painel.credenciais, "salvar", falha)
    conexao_real.request("POST", "/api/configuracao-ia", json.dumps(
        {"provedor": "gemini", "autorizar_envio_externo": True, "chave": "credencial-ficticia", "lembrar": True}),
        {"Content-Type": "application/json"})
    resposta = conexao_real.getresponse()
    assert resposta.status == 400 and "requer Windows" in json.loads(resposta.read())["mensagem"]


def test_credenciais_gravam_e_recuperam_sem_powershell(tmp_path, monkeypatch):
    """O formato do arquivo e o consentimento registrado, com o DPAPI simulado fora do Windows."""
    import os
    import types
    from revisor_fiscal import credenciais

    monkeypatch.setattr(credenciais, "os", types.SimpleNamespace(name="nt", environ={"LOCALAPPDATA": str(tmp_path)},
                                                                 replace=os.replace))
    monkeypatch.setattr(credenciais, "_dpapi", lambda dados, proteger: dados[::-1])
    credenciais.salvar("credencial-ficticia", "gemini-salvo")
    gravado = json.loads((tmp_path / "RevisorFiscalSP" / "gemini.json").read_text(encoding="utf8"))
    assert "credencial-ficticia" not in json.dumps(gravado) and gravado["envio_externo_autorizado"] is True
    assert credenciais.carregar() == ("credencial-ficticia", "gemini-salvo")
