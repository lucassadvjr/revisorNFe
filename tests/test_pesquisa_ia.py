"""Pesquisa da IA nos alertas pendentes: travas de validação, gravação e rota."""
from contextlib import closing
import json
from collections.abc import Iterator
from functools import partial
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread

import pytest

from painel import RAIZ, ConfiguracaoIA, PainelHTTP
from revisor_fiscal import llm_analyzer, pesquisa_ia
from revisor_fiscal.historico import Historico
from revisor_fiscal.llm_analyzer import ParecerIndisponivel

XML = (RAIZ / "exemplo.xml").read_bytes()


def _resultado() -> dict:
    import subprocess, sys
    saida = subprocess.run([sys.executable, str(RAIZ / "main.py"), "--real", "--xml", str(RAIZ / "exemplo.xml")],
                           capture_output=True, text=True, check=True).stdout
    return json.loads(saida)


@pytest.fixture(scope="module")
def resultado() -> dict:
    return dict(_resultado(), emissao="2026-11-27")  # o painel acrescenta a emissão; o JSON do main.py não traz


# Página fictícia de legislação paulista: os dois itens do exemplo têm NCM 1601 (A03 exige o vínculo com o item).
PAGINA = "https://legislacao.fazenda.sp.gov.br/Paginas/conv-142-18-anexo-xvii.aspx"
CITACAO = {"url": PAGINA, "dispositivo": "Convênio ICMS 142/2018, Anexo XVII, item 2.0",
           "excerto": "Item 2.0 - Embutidos, salsichas e produtos semelhantes, de carne, da posição 1601 da NCM.",
           "vigencia": "2019-01-01"}


class IA:
    provedor, modelo = "ollama", "falso"

    def __init__(self, decisao="divergente", evidencias=("xml", "motor"), justificativa="Conflito entre CFOP e CST.",
                 citacoes=(CITACAO,)) -> None:
        self.args = (decisao, list(evidencias), justificativa, list(citacoes))
        self.chamadas = 0

    def completar(self, sistema: str, usuario: str, esquema: dict) -> str:
        self.chamadas += 1
        decisao, evidencias, justificativa, citacoes = self.args
        n = len(json.loads(usuario)["alertas"])
        return json.dumps({"decisoes": [{"indice": i, "decisao": decisao, "justificativa": justificativa,
                                         "evidencias": evidencias, "citacoes": citacoes,
                                         "dado_faltante": "Nota fiscal de compra"} for i in range(n)]})


class IAComBusca(IA):
    """Provedor com busca: devolve a página citada, a página inicial do site e um blog fora do .gov.br."""

    def __init__(self, decisao="correto", evidencias=("web", "xml"), justificativa="Tabela oficial confirma.", **kw) -> None:
        super().__init__(decisao, evidencias, justificativa, **kw)

    def pesquisar_estruturado(self, sistema, usuario, esquema):
        corpo = self.completar(sistema, usuario, esquema)
        return corpo, [{"url": PAGINA}, {"url": "https://legislacao.fazenda.sp.gov.br"}, {"url": "https://blog-qualquer.com.br"}]


def _pendentes(resultado: dict) -> list[str]:
    return list(dict.fromkeys(resultado["alertas"]))


def test_so_alertas_de_enquadramento_vao_para_a_ia(resultado) -> None:
    pacote, fora = pesquisa_ia.montar_pacote(resultado, _pendentes(resultado))
    codigos = {a["codigo"] for a in pacote}
    assert codigos and codigos <= {"CEST_AUSENTE_ST", "CFOP_ST_SUBSTITUIDO_CST", "ART39_HIPOTESE", "CBENEF_AUSENTE",
                                   "CEST_CATALOGO_PARCIAL", "CEST_SNAPSHOT_PENDENTE", "CESTA_SEM_CORRESPONDENCIA",
                                   "CEST_OBRIGATORIO_AUSENTE"}
    assert any("Regime do destinatário" in f for f in fora)  # só a pessoa sabe
    assert all({e["id"] for e in a["evidencias"]} >= {"motor"} for a in pacote)


def test_sem_busca_a_ia_nao_declara_correto(resultado) -> None:
    saida = pesquisa_ia.pesquisar(IA("correto", ["fonte", "xml"]), resultado, _pendentes(resultado))
    assert not saida["decididas"] and saida["inconclusivas"]
    assert all("busca oficial" in i["dado_faltante"] for i in saida["inconclusivas"])


def test_divergente_exige_evidencia_valida(resultado) -> None:
    ok = pesquisa_ia.pesquisar(IAComBusca("divergente", ["xml", "motor"]), resultado, _pendentes(resultado))
    assert ok["decididas"] and all(d["resposta"].startswith("Pesquisa da IA:") for d in ok["decididas"])
    # Sem busca não há página oficial para citar; sem o id "xml" a divergência não se apoia na nota.
    sem_busca = pesquisa_ia.pesquisar(IA("divergente", ["xml", "motor"]), resultado, _pendentes(resultado))
    assert not sem_busca["decididas"] and all("citação válida" in i["dado_faltante"] for i in sem_busca["inconclusivas"])
    sem_xml = pesquisa_ia.pesquisar(IAComBusca("divergente", ["motor", "site-x"]), resultado, _pendentes(resultado))
    assert not sem_xml["decididas"] and all("XML" in i["dado_faltante"] for i in sem_xml["inconclusivas"])


def test_com_busca_so_dominio_gov_br_vale_e_erro_do_motor_vira_conflito(resultado) -> None:
    saida = pesquisa_ia.pesquisar(IAComBusca(), resultado, _pendentes(resultado))
    assert saida["usou_busca_web"]
    severidade = {a["mensagem"]: a["severidade"] for a in resultado["achados"]}
    assert saida["decididas"]
    for d in saida["decididas"]:
        assert severidade[d["alerta"]] != "erro"
        assert d["fontes"] == [PAGINA]  # só a página citada e validada; a página inicial e o blog ficam de fora
    erros = [i for i in saida["inconclusivas"] if severidade[i["alerta"]] == "erro"]
    assert all(i.get("conflito") and "Conflito" in i["dado_faltante"] for i in erros)


def test_gemini_valida_url_final_e_nao_confia_no_titulo(resultado, monkeypatch) -> None:
    alerta = next(a for a in resultado["alertas"] if "CEST não informado" in a)
    intermediario = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/teste"
    oficial = "https://www.confaz.fazenda.gov.br/legislacao/convenios/2018/CV142_18"

    class ConexaoGemini:
        status = 200

        def __init__(self, host, timeout):
            assert host == "generativelanguage.googleapis.com"

        def request(self, metodo, rota, corpo, headers):
            assert json.loads(corpo)["tools"] == [{"google_search": {}}]

        def getresponse(self):
            return self

        def read(self, limite):
            bruto = json.dumps({"decisoes": [{"indice": 0, "decisao": "correto",
                                "justificativa": "Fonte encontrada.", "evidencias": ["web"],
                                "citacoes": [dict(CITACAO, url=oficial)]}]})
            return json.dumps({"candidates": [{
                "finishReason": "STOP", "content": {"parts": [{"text": bruto}]},
                "groundingMetadata": {"groundingChunks": [
                    {"web": {"uri": intermediario, "title": "Página do Convênio"}},
                    {"web": {"uri": "https://exemplo.com/documento", "title": "gov.br"}},
                    {"web": {"title": "legislacao.fazenda.sp.gov.br"}},
                ]},
            }]}).encode()

        def close(self):
            pass

    monkeypatch.setattr(llm_analyzer, "HTTPSConnection", ConexaoGemini)
    gemini = llm_analyzer.AnalisadorGemini("chave-ficticia")
    def resolver(url):
        assert url == intermediario
        return oficial
    monkeypatch.setattr(llm_analyzer, "url_final", resolver)
    saida = pesquisa_ia.pesquisar(gemini, resultado, [alerta])
    assert saida["usou_busca_web"]
    assert [d["fontes"] for d in saida["decididas"]] == [[oficial]]

    monkeypatch.setattr(llm_analyzer, "url_final", lambda url: "https://exemplo.com/documento")
    saida = pesquisa_ia.pesquisar(gemini, resultado, [alerta])
    assert saida["decididas"] == []
    assert [d["alerta"] for d in saida["inconclusivas"]] == [alerta]


def test_rota_429_do_google_search_tenta_mesmo_gemini_sem_busca(servidor, monkeypatch):
    from revisor_fiscal.cest import CatalogoCEST

    cliente, configuracao, historico = servidor
    catalogo = CatalogoCEST.carregar(RAIZ / "cest-confaz.json")
    inicializador = PainelHTTP.__init__

    def configurar(self, *args, **kwargs):
        inicializador(self, *args, **(kwargs | {"catalogo_cest": catalogo}))

    monkeypatch.setattr(PainelHTTP, "__init__", configurar)
    # Descrição compatível com a linha do anexo (hortícolas cozidos congelados) para gerar o alerta de CEST.
    xml = (RAIZ / "tests/fixtures/xml_sinteticos/cst_00.xml").read_bytes().replace(
        b"ITEM SINTETICO DE TESTE", b"HORTICOLAS COZIDOS CONGELADOS")
    cliente.request("POST", "/api/revisar?destinatario=lucro_real", xml, {"Content-Type": "application/xml"})
    resposta = cliente.getresponse()
    assert resposta.status == 200
    revisao = json.loads(resposta.read())
    numero = revisao["id_historico"]
    alerta, = [a for a in revisao["alertas"] if a.startswith("Item 1: CEST não informado.")]
    chamadas = []

    class ConexaoGemini:
        def __init__(self, host, timeout):
            assert host == "generativelanguage.googleapis.com"

        def request(self, metodo, rota, corpo, headers):
            pedido = json.loads(corpo)
            com_busca = "tools" in pedido
            chamadas.append((rota, com_busca))
            self.status = 429 if com_busca else 200

        def getresponse(self):
            return self

        def read(self, limite):
            bruto = json.dumps({"decisoes": [{"indice": 0, "decisao": "divergente",
                                "justificativa": "CEST em falta.", "evidencias": ["motor"]}]})
            return json.dumps({"candidates": [{
                "finishReason": "STOP", "content": {"parts": [{"text": bruto}]},
            }]}).encode()

        def close(self):
            pass

    monkeypatch.setattr(llm_analyzer, "HTTPSConnection", ConexaoGemini)
    configuracao.analisador = llm_analyzer.AnalisadorGemini("chave-ficticia")
    status, dados = _pesquisar(cliente, numero)
    assert status == 200
    assert len(chamadas) == 2 and chamadas[0][0] == chamadas[1][0]
    assert [busca for _, busca in chamadas] == [True, False]
    assert "HTTP 429" in dados["aviso_busca_web"]
    assert not dados["usou_busca_web"] and dados["resolvidas"] == []
    assert any(i["alerta"] == alerta and "página oficial" in i["dado_faltante"] for i in dados["inconclusivas"])
    assert alerta not in historico.obter(numero).get("decisoes_alertas", {})


def test_dominio_oficial() -> None:
    assert pesquisa_ia.dominio_oficial("https://www.confaz.fazenda.gov.br/x")
    for url in ("http://fazenda.gov.br", "https://gov.br.evil.com", "https://exemplo.com", "javascript:1",
                "https://usuario@gov.br/x", "https://gov.br:8443/x", "https://gov.br:abc/x"):
        assert not pesquisa_ia.dominio_oficial(url)


def test_saida_malformada_da_ia_levanta_erro(resultado) -> None:
    class Ruim(IA):
        def completar(self, *a):
            return "isso não é json"
    with pytest.raises(ValueError):
        pesquisa_ia.pesquisar(Ruim(), resultado, _pendentes(resultado))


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


def _revisar(cliente: HTTPConnection) -> dict:
    cliente.request("POST", "/api/revisar?emitente=lucro_presumido&destinatario=simples_nacional", XML,
                    {"Content-Type": "application/xml"})
    resposta = cliente.getresponse()
    assert resposta.status == 200
    return json.loads(resposta.read())


def _pesquisar(cliente: HTTPConnection, id_revisao: int) -> tuple[int, dict]:
    cliente.request("POST", f"/api/historico/{id_revisao}/pesquisar-pendencias", b"")
    resposta = cliente.getresponse()
    return resposta.status, json.loads(resposta.read())


def test_rota_grava_decisao_da_ia_sem_tocar_na_memoria_nem_em_decisao_humana(servidor) -> None:
    cliente, configuracao, historico = servidor
    revisao = _revisar(cliente)
    identificador = revisao["id_historico"]
    assert _pesquisar(cliente, identificador)[0] == 409  # sem IA configurada
    configuracao.analisador = IAComBusca("divergente", ["xml", "motor"])
    # Uma decisão humana prévia precisa sobreviver.
    humano = next(a for a in revisao["alertas"] if "CFOP 5405" in a)
    historico.conferir(identificador, [humano], True, "correto", "Conferi a nota.")
    status, dados = _pesquisar(cliente, identificador)
    assert status == 200 and dados["resolvidas"] and humano not in dados["resolvidas"]
    lida = historico.obter(identificador)
    assert set(dados["resolvidas"]) == set(lida["alertas_decididos_pela_ia"])
    assert lida["decisoes_alertas"][humano] == "correto" and humano not in lida["alertas_decididos_pela_ia"]
    assert lida["respostas_conferencia"][dados["resolvidas"][0]].startswith("Pesquisa da IA:")
    # A memória entre notas guarda só o que o revisor confirmou.
    import sqlite3
    with closing(sqlite3.connect(historico.caminho)) as banco, banco:
        origens = {r[0] for r in banco.execute("SELECT alerta_origem FROM memorias_decisoes")}
    assert origens <= {humano} and not origens & set(dados["resolvidas"])
    # Segunda rodada não repete nem regrava o que já foi decidido.
    assert _pesquisar(cliente, identificador)[1]["resolvidas"] == []
    # A pessoa pode reabrir uma decisão da IA.
    historico.conferir(identificador, [dados["resolvidas"][0]], False, "anterior", "")
    assert dados["resolvidas"][0] not in historico.obter(identificador).get("alertas_decididos_pela_ia", [])


def test_rota_com_falha_da_ia_nao_altera_nada(servidor) -> None:
    cliente, configuracao, historico = servidor
    identificador = _revisar(cliente)["id_historico"]

    class Cai(IA):
        def completar(self, *a):
            raise ParecerIndisponivel("Modelo fora do ar.")
    configuracao.analisador = Cai()
    status, dados = _pesquisar(cliente, identificador)
    assert status == 502 and "continuam como estavam" in dados["mensagem"]
    assert "alertas_decididos_pela_ia" not in historico.obter(identificador)
    assert configuracao.geracao.acquire(timeout=2)
    configuracao.geracao.release()
    cliente.request("POST", "/api/historico/9999/pesquisar-pendencias", b"")
    assert cliente.getresponse().status == 404


def test_parecer_distingue_decisao_da_ia(resultado) -> None:
    from revisor_fiscal.fundamentos_deterministicos import gerar_fundamentos as fundamentos
    alerta = next(a["mensagem"] for a in resultado["achados"] if a["regra"] == "PROTOCOLO")
    base = dict(resultado, decisoes_alertas={alerta: "correto"}, alertas_confirmados=[alerta])
    humano = str(fundamentos(base))
    ia = str(fundamentos(dict(base, alertas_decididos_pela_ia=[alerta])))
    assert "Decisão registrada pelo revisor" in humano and "pesquisa da IA (não do revisor)" in ia


def _ligar_decisao_da_ia(monkeypatch, ligada: bool) -> None:
    """A decisão automática da IA é opcional (Parâmetros do parecer); desligada por padrão."""
    import tempfile
    from revisor_fiscal import parametros
    monkeypatch.setattr(parametros, "caminho", Path(tempfile.mkdtemp()) / "parametros-parecer.json")
    parametros.salvar({"ia_decide_pendencias": ligada})


def test_sem_a_opcao_a_ia_nao_decide_pendencias(servidor, monkeypatch) -> None:
    import painel
    _ligar_decisao_da_ia(monkeypatch, False)
    cliente, configuracao, _ = servidor
    configuracao.analisador = IA("divergente", ["xml", "motor"])
    monkeypatch.setattr(painel, "gerar_por_grupos", lambda dados, a, s, **_: ("parecer", []))
    revisao = _revisar(cliente)
    assert "analise_ia" not in revisao and not revisao.get("alertas_decididos_pela_ia")
    assert not revisao.get("alertas_confirmados") and revisao["parecer"] == "parecer"


def test_revisar_com_ia_ja_decide_pendencias_antes_do_parecer(servidor, monkeypatch) -> None:
    import painel
    _ligar_decisao_da_ia(monkeypatch, True)
    cliente, configuracao, historico = servidor
    configuracao.analisador = IAComBusca("divergente", ["xml", "motor"])
    vistos = {}

    def parecer_falso(dados, analisador, salvar, **_):
        vistos.update(decididos=list(dados.get("alertas_decididos_pela_ia", [])),
                      respostas=dict(dados.get("respostas_conferencia", {})))
        return "parecer da IA", []
    monkeypatch.setattr(painel, "gerar_por_grupos", parecer_falso)
    revisao = _revisar(cliente)
    analise = revisao["analise_ia"]
    assert analise["resolvidas"] and analise["provedor"] == "ollama" and revisao["parecer"] == "parecer da IA"
    # O parecer já recebeu as decisões e a fundamentação da IA, sem passo manual.
    assert set(vistos["decididos"]) == set(analise["resolvidas"])
    assert all(vistos["respostas"][a].startswith("Pesquisa da IA:") for a in analise["resolvidas"])
    lida = historico.obter(revisao["id_historico"])
    assert set(lida["alertas_decididos_pela_ia"]) == set(analise["resolvidas"]) and lida["analise_ia"] == analise


def test_falha_da_ia_na_analise_nao_impede_o_parecer(servidor, monkeypatch) -> None:
    import painel
    _ligar_decisao_da_ia(monkeypatch, True)
    cliente, configuracao, _ = servidor

    class Cai(IA):
        def completar(self, *a):
            raise ParecerIndisponivel("Modelo fora do ar.")
    configuracao.analisador = Cai()
    monkeypatch.setattr(painel, "gerar_por_grupos", lambda dados, a, s, **_: ("parecer", []))
    revisao = _revisar(cliente)
    assert "não concluiu" in revisao["aviso_analise_ia"] and revisao["parecer"] == "parecer"
    assert "analise_ia" not in revisao


def test_correto_contra_erro_do_motor_vira_conflito_sem_gravar() -> None:
    pagina = "https://portal.fazenda.sp.gov.br/servicos/nfe/Paginas/cbenef.aspx"
    lote = [{"alerta": "Item 1: cBenef inválido", "severidade": "erro", "codigo": "CBENEF_INVALIDO", "regra": "CBENEF",
             "emissao": "2026-11-27", "ancoras": {"ncm": "1601", "cest": "", "cbenef": "SP020030"},
             "evidencias": [{"id": "motor", "texto": "x"}, {"id": "xml", "texto": "{}"}]}]
    citacao = {"url": pagina, "dispositivo": "Tabela cBenef SP, item SP020030",
               "excerto": "SP020030 - Redução de base de cálculo prevista no art. 3º do Anexo II do RICMS/SP.",
               "vigencia": "2019-04-01"}
    bruto = json.dumps({"decisoes": [{"indice": 0, "decisao": "correto", "justificativa": "Consta na tabela.",
                                      "evidencias": ["web"], "citacoes": [citacao], "dado_faltante": ""}]})
    [saida] = pesquisa_ia.validar(lote, bruto, [{"url": pagina}])
    assert saida["decisao"] == "inconclusivo" and saida["conflito"]
    assert "Consta na tabela." in saida["dado_faltante"] and "portal.fazenda.sp.gov.br" in saida["dado_faltante"]
