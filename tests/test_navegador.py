"""Fluxo real no navegador: painel.py em processo, Chromium via Playwright, com a CSP do painel ativa.

Pulado quando o Playwright ou o navegador não estão disponíveis. Para rodar localmente com outro
Chromium: REVISOR_CHROMIUM=/caminho/do/chrome pytest tests/test_navegador.py
"""
import os
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.error import URLError

import pytest

playwright_api = pytest.importorskip("playwright.sync_api")

import painel  # noqa: E402
from painel import PainelHTTP  # noqa: E402
from revisor_fiscal.historico import Historico  # noqa: E402

FIXTURE = Path(__file__).parent / "fixtures" / "predbc_invertido.xml"


@pytest.fixture
def painel_real(tmp_path, monkeypatch):
    def sem_rede(cnpj, fonte="BrasilAPI"):
        raise URLError("rede desligada no teste")
    monkeypatch.setattr(painel, "consultar_cadastro", sem_rede)
    from revisor_fiscal import parametros
    monkeypatch.setattr(parametros, "caminho", tmp_path / "parametros-parecer.json")
    handler = partial(PainelHTTP, historico=Historico(tmp_path / "h.sqlite3"), demonstracao=False)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        thread = Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{servidor.server_port}/"
        finally:
            servidor.shutdown()


@pytest.fixture(scope="module")
def chromium():
    with playwright_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch(executable_path=os.environ.get("REVISOR_CHROMIUM") or None,
                                        args=["--no-sandbox"])
        except Exception as exc:  # navegador ausente: o teste não se aplica neste ambiente
            pytest.skip(f"Chromium indisponível: {exc}")
        try:
            yield browser
        finally:
            browser.close()


@pytest.fixture
def navegador(chromium):
    # Cada cenário abre seus próprios contextos. Feche também os que um teste
    # deixou abertos ao falhar, antes do cenário seguinte reutilizar o processo.
    try:
        yield chromium
    finally:
        for contexto in chromium.contexts:
            contexto.close()


def _revisar(pagina, xml: Path, **campos):
    pagina.set_input_files("#arquivo", str(xml))
    playwright_api.expect(pagina.locator("#nome-arquivo")).to_have_text(xml.name)
    pagina.evaluate("() => estadoPainel.consultaCadastro.then(() => null)")
    for campo, valor in campos.items():
        pagina.select_option(f"#{campo}", valor)
    pagina.click("#revisar")
    pagina.wait_for_selector("#relatorio:not([hidden])")


def test_circuito_oculto(painel_real, navegador):
    """Resolve as três fases, reinicia e volta ao painel pelo teclado."""
    pagina = navegador.new_page()
    pagina.goto(painel_real)
    pagina.locator("#abrir-arena").press("Enter")
    gatilho = pagina.locator("#abrir-circuito")
    gatilho.focus()
    gatilho.press("Enter")
    estado = pagina.locator("#circuito-estado")
    acao = pagina.locator("#circuito-reiniciar")
    for fase, solucao in enumerate(((1, 5), (2, 4, 9), (1, 3, 6, 8)), 1):
        for numero in solucao:
            pagina.get_by_role("button", name=f"Nó {numero}", exact=True).click()
        playwright_api.expect(estado).to_contain_text(f"Fase {fase}/3 · Jogadas: {len(solucao)}")
        playwright_api.expect(acao).to_have_text("Próxima fase" if fase < 3 else "Jogar novamente")
        acao.click()
    playwright_api.expect(estado).to_contain_text("Fase 1/3 · Jogadas: 0")
    pagina.keyboard.press("Escape")
    playwright_api.expect(gatilho).to_be_focused()
    pagina.close()


def test_arena_original_na_logo(painel_real, navegador) -> None:
    """Abre a luta original, aplica dano e devolve o foco à logo ao fechar."""
    pagina = navegador.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    pagina.clock.install()
    pagina.goto(painel_real)
    logo = pagina.locator("#abrir-arena")
    logo.click()
    arena = pagina.get_by_role("dialog", name="Arena 55")
    playwright_api.expect(arena).to_be_visible()
    pagina.get_by_role("button", name="Iniciar luta").click()
    for _ in range(5):
        pagina.keyboard.press("ArrowRight")
        pagina.clock.run_for(230)
    pagina.keyboard.press("z")
    assert int(pagina.locator("#arena-vida-rival").get_attribute("value")) < 100
    pagina.keyboard.press("Escape")
    playwright_api.expect(arena).to_be_hidden()
    playwright_api.expect(logo).to_be_focused()
    pagina.close()


def test_resultado_foca_e_pagina_mil_itens_distintos(painel_real, navegador) -> None:
    """Abrir por teclado e alcançar um item fora da primeira página por busca e atalho."""
    pagina = navegador.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    pagina.goto(painel_real)
    pagina.locator("#exemplo").focus()
    pagina.keyboard.press("Enter")
    playwright_api.expect(pagina.locator("#resultado")).to_be_focused()
    playwright_api.expect(pagina.locator("#escopo-conclusao")).to_contain_text("Demonstração")

    pagina.evaluate("""() => {
      const resultado = structuredClone(estadoPainel.resultado);
      const itemBase = resultado.itens[0];
      resultado.itens = Array.from({length: 1000}, (_, i) => ({
        ...itemBase, numero: i + 1, descricao: "Produto sintético qa-item-" + (i + 1)
      }));
      resultado.erros = ["Item 1000: divergência sintética."];
      resultado.achados = [];
      const passo = {titulo: "Base de teste", fonte: "https://example.org/", estado: "confere"};
      resultado.memoria_calculo = {
        itens: resultado.itens.map(item => ({
          numero: item.numero,
          descricao: item.descricao,
          passos: item.numero === 1000 ? [passo, {...passo, estado: "diverge"}] : [passo]
        }))
      };
      exibirResultado(resultado, "paginação.xml");
    }""")
    playwright_api.expect(pagina.locator("#itens > tr")).to_have_count(40)
    playwright_api.expect(pagina.locator("#itens-pagina")).to_have_text("Página 1 de 25")
    pagina.locator("#itens-proxima").click()
    playwright_api.expect(pagina.locator("#item-nfe-41")).to_be_visible()
    pagina.locator("#busca-itens").fill("qa-item-1000")
    playwright_api.expect(pagina.locator("#itens > tr")).to_have_count(1)
    playwright_api.expect(pagina.locator("#item-nfe-1000")).to_be_visible()
    pagina.locator("#erros").get_by_role("link", name="Item 1000").click()
    playwright_api.expect(pagina.locator("#itens-pagina")).to_have_text("Página 25 de 25")
    playwright_api.expect(pagina.locator("#item-nfe-1000")).to_be_focused()
    memoria = pagina.locator("#memoria-conteudo")
    playwright_api.expect(memoria.locator("table")).to_have_count(0)
    pagina.locator("#memoria-so-divergencias").check()
    playwright_api.expect(pagina.locator("#memoria-item-1")).to_be_hidden()
    playwright_api.expect(memoria.locator("table")).to_have_count(0)
    pagina.locator("#memoria-item-1000 > summary").click()
    playwright_api.expect(memoria.locator("table")).to_have_count(1)
    playwright_api.expect(memoria.locator("tbody tr:visible")).to_have_count(1)
    pagina.locator("#memoria-so-divergencias").uncheck()
    playwright_api.expect(memoria.locator("tbody tr:visible")).to_have_count(2)
    assert pagina.evaluate("document.documentElement.scrollWidth === innerWidth")
    pagina.close()


def test_matriz_exibe_alerta_juridico_e_referencia_revogada(painel_real, navegador, tmp_path) -> None:
    """A matriz móvel separa cálculo e fundamentos e mantém a incerteza do CEST."""
    from test_auditoria_pescado import XML

    arquivo = tmp_path / "pescado-sintetico.xml"
    arquivo.write_bytes(XML)
    pagina = navegador.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    pagina.goto(painel_real)
    _revisar(pagina, arquivo, destinatario="lucro_real", finalidade="revenda")
    matriz = pagina.locator("#diagnostico-tributario")
    for texto in ("ICMS · enquadramento jurídico", "CNAE principal", "CEST · obrigação documental",
                  "ICMS-ST · incidência", "Referência revogada"):
        playwright_api.expect(matriz).to_contain_text(texto)
    assert pagina.evaluate("document.documentElement.scrollWidth === innerWidth")
    pagina.close()


def test_guia_entrada_preserva_rascunho_e_abre_por_url(painel_real, navegador) -> None:
    """O guia funciona como rota direta e preserva o XML ao voltar à revisão."""
    pagina = navegador.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    pagina.goto(painel_real)
    campo = pagina.locator("#xml-colado")
    campo.fill("<NFe/>")
    pagina.get_by_role("link", name="Guia de entrada", exact=True).click()
    titulo = pagina.get_by_role("heading", name="Guia de entrada de NF-e")
    playwright_api.expect(titulo).to_be_focused()
    playwright_api.expect(pagina.locator("#pagina-guia-entrada")).to_contain_text("R$ 0,00")
    assert pagina.evaluate("document.documentElement.scrollWidth === innerWidth")
    pagina.get_by_role("link", name="Voltar à revisão").click()
    playwright_api.expect(campo).to_have_value("<NFe/>")
    pagina.goto(painel_real + "guia-entrada")
    playwright_api.expect(titulo).to_be_visible()
    pagina.close()


def test_historico_mantem_escopo_documental_mg(painel_real, navegador):
    xml = FIXTURE.parent / "xml_sinteticos" / "rota_sp_mg.xml"

    with navegador.new_context() as contexto:
        pagina = contexto.new_page()
        pagina.goto(painel_real)
        _revisar(pagina, xml, destinatario="lucro_real", finalidade="revenda")
        conclusao = pagina.locator("#conclusao-nota")
        playwright_api.expect(conclusao).to_contain_text("Conferência parcial do XML para Minas Gerais")
        playwright_api.expect(pagina.locator("#orientacao-entrada")).to_be_hidden()

        pagina.get_by_role("link", name="Histórico", exact=True).click()
        pagina.reload()
        revisao = pagina.locator("#historico-lista a")
        playwright_api.expect(revisao).to_have_count(1)
        with pagina.expect_response(f"{painel_real}api/historico/1") as resposta:
            revisao.click()
        assert resposta.value.json()["modo_analise"] == "conferencia_documental"
        playwright_api.expect(conclusao).to_be_visible()
        playwright_api.expect(conclusao).to_contain_text("Conferência parcial do XML para Minas Gerais")
        playwright_api.expect(pagina.locator("#orientacao-entrada")).to_be_hidden()


def test_configuracao_ia_exige_autorizacao_no_formulario(painel_real, navegador):
    with navegador.new_context() as contexto:
        pagina = contexto.new_page()
        pagina.goto(painel_real + "configuracoes")
        pagina.get_by_text("Configuração de IA", exact=True).click()
        provedor = pagina.locator("#provedor-ia")
        autorizacao = pagina.locator("#autorizar-envio-externo")
        provedor.select_option("gemini")
        pagina.locator("#chave-ia").fill("credencial-ficticia")
        pagina.locator("#salvar-ia").click()
        assert autorizacao.evaluate("(campo) => campo.validity.valueMissing")
        playwright_api.expect(autorizacao).to_be_focused()
        autorizacao.check()
        pagina.locator("#salvar-ia").click()
        playwright_api.expect(pagina.locator("#estado-ia")).to_contain_text("Configuração aplicada")
        playwright_api.expect(autorizacao).not_to_be_checked()
        provedor.select_option("simulado")
        playwright_api.expect(autorizacao).to_be_hidden()
        pagina.locator("#salvar-ia").click()
        playwright_api.expect(pagina.locator("#estado-ia")).to_have_text("Configuração aplicada.")


def test_fluxo_completo_no_navegador(painel_real, navegador, tmp_path):
    externas, erros = [], []
    pagina = navegador.new_page(viewport={"width": 1280, "height": 900})
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.on("request", lambda r: externas.append(r.url) if not r.url.startswith(painel_real) else None)
    pagina.goto(painel_real)
    pagina.click('.atalhos a[href="/configuracoes"]')
    playwright_api.expect(pagina.locator("#pagina-revisao")).to_be_hidden()

    pagina.click("#parametros-parecer > summary")
    pagina.fill("#instrucoes-revisor", "Comente o crédito do pedido.")
    pagina.check("#pesquisa-web")
    pagina.click("#form-parametros button[type=submit]")
    playwright_api.expect(pagina.locator("#status-parametros")).to_contain_text("Parâmetros salvos")
    assert pagina.inner_text("#contador-instrucoes") == "28"
    pagina.click('.atalhos a[href="/revisao"]')

    _revisar(pagina, FIXTURE, destinatario="lucro_real", finalidade="revenda", atividade="atacadista")
    assert "aguardam decisão" in pagina.inner_text("#conclusao-nota")
    assert pagina.locator("#entrada-grupos .cfop-entrada").first.inner_text() == "CFOP 1.102"
    assert "divergem" in pagina.inner_text("#memoria-resumo")

    with pagina.expect_download() as baixado:
        pagina.click("#baixar-entrada")
    import csv
    planilha = list(csv.DictReader(Path(baixado.value.path()).read_text(encoding="utf-8-sig").splitlines(), delimiter=";"))
    assert len(planilha) == 3
    linha = planilha[0]
    assert linha["CFOP entrada"] == "1.102" and linha["Carga efetiva %"] == "7,00" and linha["Pedido"] == "PC-1001"
    assert linha["Crédito PIS/COFINS"].startswith("XML sem grupo de PIS/COFINS")

    cartao = pagina.locator("#alertas > li", has_text="pRedBC 38.89%").first
    pendentes = int(pagina.inner_text("#total-alertas"))
    cartao.get_by_role("button", name="Conferir").click()
    assert pagina.inner_text("#pergunta").startswith("A carga efetiva corresponde")
    pagina.select_option("#decisao", "correto")
    pagina.select_option("#resposta-conferencia", index=1)
    pagina.click("#salvar-conferencia")
    playwright_api.expect(pagina.locator("#total-alertas")).to_have_text(str(pendentes - 1))
    assert pagina.inner_text("#total-conferidos") == "1"

    pagina.click('.atalhos a[href="/configuracoes"]')
    playwright_api.expect(pagina.locator("#titulo-config")).to_be_focused()
    playwright_api.expect(pagina.locator('.atalhos [aria-current="page"]')).to_have_attribute("href", "/configuracoes")
    pagina.go_back()
    playwright_api.expect(pagina.locator("#titulo")).to_be_focused()
    playwright_api.expect(pagina.locator('.atalhos [aria-current="page"]')).to_have_attribute("href", "/revisao")
    playwright_api.expect(pagina.locator("#relatorio")).to_be_visible()
    playwright_api.expect(pagina.locator("#nome-arquivo")).to_have_text(FIXTURE.name)
    playwright_api.expect(pagina.locator("#total-conferidos")).to_have_text("1")

    segunda = tmp_path / "segunda.xml"
    segunda.write_text(FIXTURE.read_text(encoding="utf-8").replace("<nNF>8973</nNF>", "<nNF>8974</nNF>"), encoding="utf-8")
    pagina.set_input_files("#arquivo", str(segunda))
    pagina.wait_for_selector("#perfil-destinatario:not([hidden])")
    assert pagina.eval_on_selector("#destinatario", "s => s.value") == "lucro_real"
    assert pagina.eval_on_selector("#finalidade", "s => s.value") == "revenda"
    pagina.click("#revisar")
    pagina.wait_for_selector("#relatorio:not([hidden])")
    playwright_api.expect(pagina.locator("#estado")).to_contain_text("segunda.xml")
    assert any("Mesmo produto deste fornecedor" in t for t in pagina.locator("#alertas small").all_inner_texts())
    pagina.click('.atalhos a[href="/historico"]')
    playwright_api.expect(pagina.locator("#historico-lista a")).to_have_count(2)
    pagina.fill("#historico-busca", "8974")
    playwright_api.expect(pagina.locator("#historico-lista li:visible")).to_have_count(1)
    pagina.fill("#historico-busca", "nota-ausente")
    playwright_api.expect(pagina.locator("#historico-lista li:visible")).to_have_count(0)
    pagina.click("#historico-limpar")
    playwright_api.expect(pagina.locator("#historico-lista li:visible")).to_have_count(2)
    playwright_api.expect(pagina.locator("#configuracoes")).to_be_hidden()
    pagina.locator("#historico-lista a").first.click()
    playwright_api.expect(pagina.locator("#relatorio")).to_be_visible()
    assert "/revisao?id=" in pagina.url
    pagina.go_back()
    playwright_api.expect(pagina.locator("#pagina-historico")).to_be_visible()

    pagina.set_viewport_size({"width": 390, "height": 800})
    assert pagina.evaluate("document.documentElement.scrollWidth") <= 390
    assert erros == [] and externas == []


@pytest.mark.parametrize("decisao", ["correto", "divergente"])
def test_busca_429_permite_conferir_e_solicitar_novo_parecer(
        painel_real, navegador, monkeypatch, tmp_path, decisao):
    import json
    from revisor_fiscal import fila_ia
    from revisor_fiscal.cest import CatalogoCEST
    from revisor_fiscal.llm_analyzer import FalhaTemporaria

    class Gemini:
        provedor, modelo = "gemini", "gemini-ficticio"
        dados_parecer = None

        def pesquisar_estruturado(self, *_):
            raise FalhaTemporaria("Falha na busca", status_http=429)

        def completar(self, sistema, usuario, esquema):
            alertas = json.loads(usuario)["alertas"]
            return json.dumps({"decisoes": [{"indice": a["indice"], "decisao": "inconclusivo",
                               "dado_faltante": "Confira a ficha técnica."} for a in alertas]})

        def gerar_contextual(self, dados):
            self.dados_parecer = dados
            return "Parecer reavaliado com a conferência.", []

    configuracao = painel.ConfiguracaoIA()
    catalogo = CatalogoCEST.carregar(painel.RAIZ / "cest-confaz.json")
    inicializador = PainelHTTP.__init__

    def configurar(self, *args, **kwargs):
        inicializador(self, *args, **(kwargs | {"configuracao": configuracao, "catalogo_cest": catalogo}))

    monkeypatch.setattr(PainelHTTP, "__init__", configurar)
    pagina = navegador.new_page()
    pagina.goto(painel_real)
    xml = FIXTURE.parent / "xml_sinteticos" / "cst_00.xml"
    _revisar(pagina, xml, destinatario="lucro_real", finalidade="revenda")
    gemini = Gemini()
    configuracao.analisador = gemini
    pagina.locator("#pesquisar-pendencias").click()
    playwright_api.expect(pagina.locator("#estado-pesquisa-pendencias")).to_contain_text("HTTP 429")
    cest = pagina.locator("#lista-pesquisa-pendencias li", has_text="CEST não informado")
    botao = cest.get_by_role("button", name="Conferir este alerta:", exact=False)
    playwright_api.expect(botao).to_be_visible()
    botao.click()
    alerta = pagina.locator("#opcoes-alerta input").get_attribute("value")
    assert alerta and "CEST não informado" in alerta
    playwright_api.expect(pagina.locator("#decisao")).to_have_value("")
    pagina.select_option("#decisao", decisao)
    pagina.locator("#salvar-conferencia").click()
    playwright_api.expect(pagina.locator("#retorno-conferencia-texto")).to_contain_text("Decisão registrada")
    playwright_api.expect(cest).to_have_count(0)

    with pagina.expect_response(lambda r: r.request.method == "POST" and r.url.endswith("/parecer")) as resposta:
        pagina.locator("#parecer-conferencias").click()
    assert resposta.value.ok
    revisao = resposta.value.json()
    assert revisao["fila_ia"]["estado"] == "pendente"
    assert revisao["decisoes_alertas"][alerta] == decisao
    caminho = tmp_path / "h.sqlite3"
    fila_ia.processar(caminho, *fila_ia.reservar(caminho, gemini), gemini)
    assert gemini.dados_parecer["decisoes_alertas"][alerta] == decisao
    assert "Parecer reavaliado" in Historico(caminho).obter(revisao["id_historico"])["parecer"]


def test_cenarios_da_ia_preenchem_o_dialogo_sem_gravar(painel_real, navegador):
    """A rota da IA é interceptada: o teste cobre a tela, não o provedor."""
    import json
    pedidos, gravacoes, erros = [], [], []
    pagina = navegador.new_page(viewport={"width": 1280, "height": 900})
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.on("request", lambda r: gravacoes.append(r.url) if r.method == "POST" and "/api/conferencias" in r.url else None)

    def responder(rota):
        corpo = json.loads(rota.request.post_data)
        pedidos.append(corpo)
        alerta = corpo["alertas"][0]
        cenario = {"premissa": "A ficha técnica confirma o produto", "decisao": "correto",
                   "fundamento": alerta["opcoes"][0] if alerta["opcoes"] else "", "conclusao": "O destaque confere.",
                   "entrada": "CFOP 1.102 com crédito.", "confirmar": "Ficha técnica.", "sustentacao": "hipótese sem evidência"}
        rota.fulfill(status=200, content_type="application/json", body=json.dumps({
            "origem": "teste · simulado", "aviso": "Sugestões da IA: nada é gravado até você confirmar.",
            "por_alerta": {alerta["texto"]: {"cenarios": [
                cenario, {**cenario, "premissa": "A ficha indica outro produto", "decisao": "divergente", "fundamento": ""},
                {**cenario, "premissa": "Não há ficha", "decisao": "pendente", "fundamento": ""}],
                "dados_faltantes": ["Ficha técnica"]}}}))
    pagina.route("**/api/cenarios", responder)
    pagina.goto(painel_real)
    _revisar(pagina, FIXTURE, destinatario="lucro_real", finalidade="revenda", atividade="atacadista")

    pendentes = pagina.inner_text("#total-alertas")
    cartao = pagina.locator("#alertas > li", has_text="pRedBC 38.89%").first
    cartao.get_by_role("button", name="Sugerir conclusões (IA)").click()
    playwright_api.expect(pagina.locator(".cenario")).to_have_count(3)
    assert pedidos and pedidos[0]["itens"] and pedidos[0]["alertas"][0]["itens"]
    assert pagina.locator(".cenario[data-decisao=pendente] button").count() == 0
    assert "Ficha técnica" in pagina.inner_text(".cenarios-faltantes")

    cartao.locator(".cenario[data-decisao=correto] button", has_text="Usar este cenário").click()
    assert pagina.eval_on_selector("#decisao", "s => s.value") == "correto"
    assert "Cenário sugerido pela IA" in pagina.inner_text("#status-conferencia")
    pagina.keyboard.press("Escape")
    assert pagina.inner_text("#total-alertas") == pendentes and gravacoes == [] and erros == []


def test_tabela_da_loja_pela_tela(painel_real, navegador, tmp_path, monkeypatch):
    from revisor_fiscal import tabela_loja
    monkeypatch.setattr(tabela_loja, "caminho", tmp_path / "tabela-fiscal-loja.json")
    csv = tmp_path / "tabela.csv"
    csv.write_text("tipo;chave;aliquota_interna;carga_efetiva;st\nNCM;0703;18;0;nao\nNCM;07122000;18;;nao\n", encoding="utf-8")
    pagina = navegador.new_page(viewport={"width": 1280, "height": 900})
    erros = []
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.goto(painel_real + "configuracoes")
    pagina.click("#parametros-parecer > summary")
    playwright_api.expect(pagina.locator("#resumo-tabela-loja")).to_contain_text("Nenhuma tabela")
    pagina.fill("#fonte-tabela-loja", "planilha de teste")
    pagina.set_input_files("#arquivo-tabela-loja", str(csv))
    pagina.click("#form-tabela-loja button[type=submit]")
    playwright_api.expect(pagina.locator("#status-tabela-loja")).to_contain_text("2 linhas")
    playwright_api.expect(pagina.locator("#resumo-tabela-loja")).to_contain_text("Fonte: planilha de teste")
    assert pagina.is_visible("#remover-tabela-loja")
    pagina.click("#parametros-parecer > summary")
    pagina.click('.atalhos a[href="/revisao"]')

    _revisar(pagina, FIXTURE, destinatario="lucro_real", finalidade="revenda", atividade="atacadista")
    detalhes = " ".join(pagina.locator(".detalhes-item li").all_inner_texts())
    assert "Tabela da loja (NCM 0703): alíquota interna 18,00%" in detalhes and "fora da ST em SP" in detalhes

    pagina.click('.atalhos a[href="/configuracoes"]')
    pagina.click("#parametros-parecer > summary")
    pagina.click("#remover-tabela-loja")
    playwright_api.expect(pagina.locator("#resumo-tabela-loja")).to_contain_text("Nenhuma tabela")
    assert not (tmp_path / "tabela-fiscal-loja.json").exists() and erros == []


def test_bluesoft_pela_tela(painel_real, navegador, tmp_path):
    """Referências do Bluesoft importadas pela tela, bloco 'No Bluesoft' na entrada e diagnóstico do cadastro."""
    pagina = navegador.new_page(viewport={"width": 1280, "height": 900})
    erros = []
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.goto(painel_real)
    pagina.get_by_role("link", name="Configurações", exact=True).click()
    pagina.click("#referencias-bluesoft > summary")
    pagina.select_option("#tipo-referencia", "catalogo")
    pagina.fill("#texto-referencia", "Código\tProduto\tGTIN\tNCM\n10\tCERVEJA ORIGINAL LATA 269ML\t7891991307048\t22030000\n"
                                     "11\tCERVEJA SKOL LATA 269ML\t7891149109043\t22021000\n")
    pagina.click("#form-referencias button[type=submit]")
    playwright_api.expect(pagina.locator("#estado-referencias")).to_contain_text("Importado")
    playwright_api.expect(pagina.locator("#selo-referencias")).to_contain_text("2 produtos")
    pagina.click("#diagnosticar-cadastro")
    playwright_api.expect(pagina.locator("#estado-diagnostico")).to_contain_text("2 produtos")
    assert pagina.is_visible("#baixar-diagnostico")
    pagina.click("#referencias-bluesoft > summary")
    pagina.get_by_role("link", name="Revisão", exact=True).click()

    _revisar(pagina, Path(__file__).parent / "fixtures" / "st_pauta_ibscbs.xml", destinatario="lucro_real", finalidade="revenda")
    playwright_api.expect(pagina.locator("#bluesoft-espelho")).to_be_visible()
    cartoes = pagina.locator("#bluesoft-itens > li")
    playwright_api.expect(cartoes).to_have_count(2)
    texto = cartoes.nth(1).inner_text()
    assert "Código no ERP: 11" in texto and "NCM: XML 22030000 × ERP 22021000" in texto
    assert "Código no ERP: 10" in cartoes.nth(0).inner_text()
    assert erros == []


def test_trecho_do_xml_e_tolerancias_pela_tela(painel_real, navegador):
    pagina = navegador.new_page(viewport={"width": 1280, "height": 900})
    erros = []
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.goto(painel_real + "configuracoes")
    pagina.click("#tolerancias > summary")
    playwright_api.expect(pagina.locator("#campos-tolerancias input")).to_have_count(5)
    playwright_api.expect(pagina.locator("#selo-tolerancias")).to_contain_text("padrão")
    pagina.fill("#campos-tolerancias input[name=valor_reais]", "0,05")
    pagina.click("#salvar-tolerancias")
    playwright_api.expect(pagina.locator("#estado-tolerancias")).to_contain_text("Tolerâncias salvas")
    playwright_api.expect(pagina.locator("#selo-tolerancias")).to_contain_text("personalizadas")
    pagina.click("#restaurar-tolerancias")
    playwright_api.expect(pagina.locator("#selo-tolerancias")).to_contain_text("padrão")
    pagina.click("#tolerancias > summary")
    pagina.click('.atalhos a[href="/revisao"]')

    _revisar(pagina, FIXTURE, destinatario="lucro_real", finalidade="revenda", atividade="atacadista")
    assert pagina.is_visible("#pesquisar-pendencias")
    cartao = pagina.locator("#alertas > li", has_text="pRedBC 38.89%").first
    cartao.get_by_role("button", name="Conferir").click()
    pagina.click("#ver-trecho-xml")
    playwright_api.expect(pagina.locator("#trecho-xml-estado")).to_contain_text("Trecho do XML dos itens marcados")
    assert '<det nItem="1">' in pagina.inner_text("#trecho-xml-codigo")
    assert pagina.get_attribute("#ver-trecho-xml", "aria-expanded") == "true"
    pagina.keyboard.press("Escape")
    assert erros == []


def test_danfe_de_conferencia(painel_real, navegador):
    pagina = navegador.new_page(viewport={"width": 1280, "height": 900})
    erros = []
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.goto(painel_real)
    assert pagina.is_disabled("#abrir-danfe-form")
    pagina.set_input_files("#arquivo", str(FIXTURE))
    playwright_api.expect(pagina.locator("#abrir-danfe-form")).to_be_enabled()
    pagina.click("#abrir-danfe-form")
    playwright_api.expect(pagina.locator("#danfe-visualizador")).to_have_attribute("open", "")
    assert pagina.eval_on_selector("#danfe-visualizador", "d => d.matches(':modal')")
    assert "000.008.973" in pagina.inner_text("#danfe-titulo-viewer")
    assert "ALHO" in pagina.inner_text("#danfe-papel")
    pagina.keyboard.press("Escape")
    assert not pagina.eval_on_selector("#danfe-visualizador", "d => d.open") and erros == []


@pytest.mark.parametrize("estruturado", [False, True])
def test_atalho_de_pendencia_abre_dialogo_ou_filtra_a_lista(painel_real, navegador, estruturado):
    pagina = navegador.new_page()
    pagina.goto(painel_real)
    _revisar(pagina, FIXTURE, destinatario="lucro_real")
    painel = pagina.locator("#total-alertas button")
    total = int(painel.inner_text())
    assert total > 1
    painel.click()
    playwright_api.expect(pagina.get_by_role("heading", name="Alertas pendentes", exact=True)).to_be_focused()

    pagina.evaluate("""(estruturado) => {
      const resultado = estadoPainel.resultado;
      const item = resultado.itens[0].numero;
      const outro = item + 100;
      const mensagem = 'Teste da pendência exata.';
      resultado.alertas = [
        estruturado ? mensagem : 'Item ' + item + ': ' + mensagem,
        'Item ' + outro + ': Teste de outro item.',
      ];
      resultado.achados = estruturado ? [
        {mensagem, item, severidade: 'alerta', codigo: 'CEST_AUSENTE_ST', categoria: 'cest',
          orientacao: {pergunta: 'Qual referência se aplica?', opcoes: ['Fundamento da API'],
            incluir_candidatos_cest: true}},
      ] : [];
      resultado.itens[0].referencias_cest = ['Catálogo de teste'];
      resultado.alertas_confirmados = [];
      mostrarAlertas(resultado);
      abrirPendencias([item]);
    }""", estruturado)
    playwright_api.expect(pagina.locator("#conferencia")).to_be_visible()
    playwright_api.expect(pagina.locator("#alerta-texto")).to_have_text("Teste da pendência exata.")
    playwright_api.expect(pagina.locator("#opcoes-alerta input")).to_have_count(1)
    if estruturado:
        playwright_api.expect(pagina.locator("#pergunta")).to_have_text("Qual referência se aplica?")
        assert pagina.locator("#resposta-conferencia option").all_text_contents() == [
            "Somente registrar a decisão", "Correspondência indicada no catálogo: Catálogo de teste",
            "Fundamento da API",
        ]
    else:
        playwright_api.expect(pagina.locator("#pergunta")).to_have_text("Qual dado permite esclarecer este apontamento?")
    pagina.click("#cancelar-conferencia")
    playwright_api.expect(pagina.locator("#alertas > li")).to_have_count(1)
    pagina.click("#limpar-filtro-alertas")
    playwright_api.expect(pagina.locator("#alertas > li")).to_have_count(2)
    pagina.close()


def test_colar_xml_com_aviso_do_navegador_le_so_as_tags(painel_real, navegador):
    from pathlib import Path
    xml = (Path(__file__).resolve().parents[1] / "tests/notas/ambev-bebidas-frias-2026-12.xml").read_text(encoding="utf-8")
    pagina = navegador.new_page()
    pagina.goto(painel_real)
    colado = "This XML file does not appear to have any style information associated with it.\n" + xml
    pagina.evaluate("t => { const c = document.getElementById('xml-colado'); c.value = t; c.dispatchEvent(new Event('input')); }", colado)
    texto = pagina.evaluate("async () => await estadoPainel.xmlColado.text()")
    assert texto.startswith("<nfeProc") and texto.endswith("</nfeProc>")
