"""Fluxo real no navegador: painel.py em processo, Chromium via Playwright, com a CSP do painel ativa.

Pulado quando o Playwright ou o navegador não estão disponíveis. Para rodar localmente com outro
Chromium: REVISOR_CHROMIUM=/caminho/do/chrome pytest tests/test_navegador.py
"""
import os
import time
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


@pytest.fixture
def navegador():
    with playwright_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch(executable_path=os.environ.get("REVISOR_CHROMIUM") or None,
                                        args=["--no-sandbox"])
        except Exception as exc:  # navegador ausente: o teste não se aplica neste ambiente
            pytest.skip(f"Chromium indisponível: {exc}")
        yield browser
        browser.close()


def _revisar(pagina, xml: Path, **campos):
    pagina.set_input_files("#arquivo", str(xml))
    playwright_api.expect(pagina.locator("#nome-arquivo")).to_have_text(xml.name)
    time.sleep(0.3)  # consulta de perfis e cadastro em andamento
    for campo, valor in campos.items():
        pagina.select_option(f"#{campo}", valor)
    pagina.click("#revisar")
    pagina.wait_for_selector("#relatorio:not([hidden])")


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


def test_atalho_de_pendencia_abre_dialogo_ou_filtra_a_lista(painel_real, navegador):
    pagina = navegador.new_page()
    pagina.goto(painel_real)
    _revisar(pagina, FIXTURE, destinatario="lucro_real")
    painel = pagina.locator("#total-alertas button")
    total = int(painel.inner_text())
    assert total > 1
    painel.click()
    playwright_api.expect(pagina.get_by_role("heading", name="Alertas pendentes", exact=True)).to_be_focused()

    pagina.evaluate("""() => {
      const item = estadoPainel.resultado.itens[0].numero;
      const outro = item + 100;
      estadoPainel.resultado.alertas = [
        'Item ' + item + ': Teste da pendência exata.',
        'Item ' + outro + ': Teste de outro item.'
      ];
      estadoPainel.resultado.alertas_confirmados = [];
      mostrarAlertas(estadoPainel.resultado);
      abrirPendencias([item]);
    }""")
    playwright_api.expect(pagina.locator("#conferencia")).to_be_visible()
    playwright_api.expect(pagina.locator("#alerta-texto")).to_have_text("Teste da pendência exata.")
    playwright_api.expect(pagina.locator("#opcoes-alerta input")).to_have_count(1)
    pagina.click("#cancelar-conferencia")
    playwright_api.expect(pagina.locator("#alertas > li")).to_have_count(1)
    pagina.click("#limpar-filtro-alertas")
    playwright_api.expect(pagina.locator("#alertas > li")).to_have_count(2)
    pagina.close()
