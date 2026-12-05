"""Fluxo real no navegador: painel.py em processo, Chromium via Playwright, com a CSP do painel ativa.

Pulado quando o Playwright ou o navegador não estão disponíveis. Para rodar localmente com outro
Chromium: REVISOR_CHROMIUM=/caminho/do/chrome pytest tests/test_navegador.py
"""
import os
import re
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

    _revisar(pagina, FIXTURE, destinatario="lucro_real", finalidade="revenda", atividade="atacadista")
    assert "aguardam decisão" in pagina.inner_text("#conclusao-nota")
    # Um lugar só por item: dados do XML, análise e entrada no Bluesoft no mesmo cartão.
    assert pagina.locator("#itens .item-analise-linha .cfop-entrada").first.inner_text() == "CFOP 1.102"
    assert pagina.locator("#entrada-grupos").count() == 0
    primeira = pagina.locator("#itens tr[data-numeros]").first
    assert "item-analise-linha" in primeira.evaluate("l => l.nextElementSibling.className")
    assert "divergem" in pagina.inner_text("#memoria-resumo")

    with pagina.expect_download() as baixado:
        pagina.click("#baixar-entrada")
    planilha = Path(baixado.value.path()).read_text(encoding="utf-8-sig").splitlines()
    assert planilha[0].startswith("Item;Descrição;NCM;CFOP fornecedor") and len(planilha) == 4
    colunas = planilha[1].split(";")
    assert colunas[14] == "1.102" and colunas[12] == "7,00" and colunas[16] == "PC-1001"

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
    assert pagina.locator("#historico-lista button").count() == 2
    # Atalho para rever, de uma vez, as decisões idênticas de nota anterior (nada é gravado sem confirmar).
    atalho = pagina.locator("#acoes-memoria button").first
    assert "decisão" in atalho.inner_text() and "XML correto" in atalho.inner_text()
    pendentes_antes = pagina.inner_text("#total-alertas")
    atalho.click()
    assert pagina.eval_on_selector("#decisao", "s => s.value") == "correto"
    assert pagina.locator("#opcoes-alerta input:checked").count() >= 1
    assert pagina.inner_text("#total-alertas") == pendentes_antes
    pagina.keyboard.press("Escape")

    pagina.set_viewport_size({"width": 390, "height": 800})
    assert pagina.evaluate("document.documentElement.scrollWidth") <= 390
    assert erros == [] and externas == []


def test_danfe_dialogo_nativo_e_tabelas_acessiveis(painel_real, navegador):
    """Fase 4: DANFE em <dialog> modal (Esc fecha, foco volta) e papéis ARIA nas tabelas em blocos."""
    erros, externas = [], []
    pagina = navegador.new_page(viewport={"width": 390, "height": 800})
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.on("request", lambda r: externas.append(r.url) if not r.url.startswith(painel_real) else None)
    pagina.goto(painel_real)
    _revisar(pagina, FIXTURE, destinatario="lucro_real", finalidade="revenda", atividade="atacadista")

    # Tabelas que viram blocos mantêm tabela, linhas e células para os leitores de tela.
    for seletor in ("#itens",):
        papeis = pagina.eval_on_selector(seletor, """corpo => ({
            tabela: corpo.closest('table').getAttribute('role'),
            corpo: corpo.getAttribute('role'),
            linha: corpo.querySelector('tr')?.getAttribute('role'),
            celula: corpo.querySelector('td')?.getAttribute('role')})""")
        assert papeis == {"tabela": "table", "corpo": "rowgroup", "linha": "row", "celula": "cell"}, seletor
    assert pagina.eval_on_selector("#itens", "c => c.closest('table').tHead.rows[0].cells[0].getAttribute('role')") == "columnheader"
    assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    # Filtro por pendência esconde o cartão inteiro, inclusive a análise.
    pagina.fill("#busca-itens", "nada-com-isso")
    assert pagina.locator("#itens .item-analise-linha:visible").count() == 0
    pagina.fill("#busca-itens", "")

    # DANFE: <dialog> nativo, modal, Esc fecha e devolve o foco ao botão de origem.
    botao = pagina.locator(".abre-danfe:visible").first
    botao.focus()
    botao.click()
    playwright_api.expect(pagina.locator("#danfe-visualizador")).to_have_attribute("open", "")
    assert pagina.eval_on_selector("#danfe-visualizador", "d => d.tagName === 'DIALOG' && d.open && d.matches(':modal')")
    assert pagina.evaluate("document.activeElement.id") == "danfe-imprimir"
    # O fundo fica inerte: o Tab nunca alcança controles da página (pode sair para a interface do navegador).
    for _ in range(4):
        pagina.keyboard.press("Tab")
        assert pagina.eval_on_selector("#danfe-visualizador",
                                       "d => d.contains(document.activeElement) || document.activeElement === document.body")
    pagina.focus("#danfe-fechar")
    pagina.keyboard.press("Escape")
    assert not pagina.eval_on_selector("#danfe-visualizador", "d => d.open")
    playwright_api.expect(pagina.locator("body")).not_to_have_class(re.compile("danfe-aberto"))  # o evento close é assíncrono
    assert pagina.evaluate("document.activeElement.classList.contains('abre-danfe')")
    assert erros == [] and externas == []


def test_dialogo_mostra_trecho_do_xml_do_item(painel_real, navegador):
    erros = []
    pagina = navegador.new_page(viewport={"width": 1280, "height": 900})
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.goto(painel_real)
    _revisar(pagina, FIXTURE, destinatario="lucro_real", finalidade="revenda", atividade="atacadista")
    pagina.locator("#alertas > li", has_text="pRedBC 38.89%").first.get_by_role("button", name="Conferir").click()
    pagina.click("#ver-trecho-xml")
    playwright_api.expect(pagina.locator("#trecho-xml-codigo")).to_contain_text("<det nItem=")
    codigo = pagina.inner_text("#trecho-xml-codigo")
    assert "<prod>" in codigo and "<NCM>" in codigo and "<ICMS>" in codigo
    assert pagina.get_attribute("#ver-trecho-xml", "aria-expanded") == "true"
    pagina.click("#ver-trecho-xml")
    assert pagina.eval_on_selector("#trecho-xml", "e => e.hidden")
    pagina.keyboard.press("Escape")
    assert erros == []


def test_blueajuda_abre_tema_sem_ia_e_sem_requisicao_externa(painel_real, navegador):
    pagina = navegador.new_page(viewport={"width": 390, "height": 800})
    externas, erros = [], []
    pagina.on("request", lambda r: externas.append(r.url) if not r.url.startswith(painel_real) else None)
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.goto(painel_real + "blueajuda")
    primeiro = pagina.locator("#lista-temas button").first
    primeiro.click()
    expect = playwright_api.expect
    expect(pagina.locator("#tema")).to_be_visible()
    expect(pagina.locator("#tema-passos li").first).to_be_visible()
    expect(pagina.locator("#tema-passos .confianca[data-grau='a_confirmar']").first).to_be_visible()
    expect(pagina.locator("#estado-tutorial")).to_contain_text("Configure a IA")
    pagina.fill("#pergunta", "Qual a alíquota?")
    pagina.click("#form-pergunta button")
    expect(pagina.locator("#estado-pergunta")).to_contain_text("Configure a IA")
    assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert not externas and not erros


def test_pesquisar_pendencias_com_ia_move_alertas_e_marca_origem(tmp_path, monkeypatch, navegador):
    import json as _json

    class IAFalsa:
        provedor, modelo = "ollama", "falso"

        def completar(self, sistema, usuario, esquema):
            n = len(_json.loads(usuario)["alertas"])
            return _json.dumps({"decisoes": [{"indice": i, "decisao": "divergente", "justificativa": "O CST declarado contraria o CFOP.",
                                              "evidencias": ["xml", "motor"], "dado_faltante": ""} for i in range(n)]})

    monkeypatch.setattr(painel, "consultar_cadastro", lambda cnpj, fonte="BrasilAPI": (_ for _ in ()).throw(URLError("off")))
    configuracao = painel.ConfiguracaoIA(analisador=IAFalsa())
    handler = partial(PainelHTTP, historico=Historico(tmp_path / "h.sqlite3"), configuracao=configuracao, demonstracao=False)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as servidor:
        Thread(target=servidor.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        pagina = navegador.new_page(viewport={"width": 1280, "height": 900})
        erros = []
        pagina.on("pageerror", lambda e: erros.append(str(e)))
        pagina.goto(f"http://127.0.0.1:{servidor.server_port}/")
        _revisar(pagina, FIXTURE, destinatario="lucro_real", finalidade="revenda", atividade="atacadista")
        antes = pagina.locator("#alertas > li").count()
        pagina.click("#pesquisar-ia")
        playwright_api.expect(pagina.locator("#estado-pesquisa")).to_contain_text("resolvida(s) pela IA")
        assert pagina.locator("#alertas > li").count() < antes
        pagina.locator("#conferidos > summary").click()
        playwright_api.expect(pagina.locator(".marca-ia").first).to_contain_text("decidido pela IA")
        assert erros == []
        servidor.shutdown()


def test_parametros_do_parecer_gravam_e_voltam_apos_recarregar(painel_real, navegador):
    pagina = navegador.new_page(viewport={"width": 390, "height": 800})
    erros = []
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.goto(painel_real)
    pagina.click("#configuracao-parametros > summary")
    playwright_api.expect(pagina.locator("#parametros-leis")).to_have_value(re.compile("RICMS/SP"))
    pagina.fill("#parametros-instrucoes", "Se faltar o tributo, pesquise o artigo do RICMS/SP.")
    pagina.check("#parametros-web")
    pagina.click("#salvar-parametros")
    playwright_api.expect(pagina.locator("#estado-parametros")).to_contain_text("gravados")
    playwright_api.expect(pagina.locator("#selo-parametros")).to_contain_text("personalizados")
    playwright_api.expect(pagina.locator("#dica-busca-web")).to_contain_text("não faz busca")
    pagina.reload()
    pagina.click("#configuracao-parametros > summary")
    playwright_api.expect(pagina.locator("#parametros-instrucoes")).to_have_value("Se faltar o tributo, pesquise o artigo do RICMS/SP.")
    assert pagina.is_checked("#parametros-web")
    assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    pagina.click("#restaurar-parametros")
    playwright_api.expect(pagina.locator("#selo-parametros")).to_contain_text("padrão")
    assert erros == []


def test_analise_do_parecer_fica_no_cartao_do_item(painel_real, navegador):
    pagina = navegador.new_page(viewport={"width": 390, "height": 900})
    erros = []
    pagina.on("pageerror", lambda e: erros.append(str(e)))
    pagina.goto(painel_real)
    pagina.evaluate("""async () => {
      const {exibirResultado} = await import("/js/itens.js");
      const base = "Item 1 · Base do ICMS (divergente) · dados do motor.\\nEvidência: vBC 100.\\nInterpretação: A redução não alcança este produto.\\nConclusão: Divergência na base.\\nCerteza: Interpretação sem fonte citada\\nPara concluir: Ficha técnica do produto.";
      exibirResultado({
        status: "revisada", modo_analise: "real", origem_parecer: "gemini", modelo_parecer: "x",
        estado_validacao_parecer: "consistente", erros: [], alertas: [], alertas_confirmados: [],
        itens: [{numero: 1, descricao: "Produto 1"}, {numero: 2, descricao: "Produto 2"}],
        orientacao_entrada: {rotulo_finalidade: "Revenda", regime_destinatario: "lucro_real", operacao: "interna",
          itens: [{numero: 1, descricao: "Produto 1", fornecedor: "CFOP 5102", cfop_entrada: "1.102", motivo: "Revenda.",
                   credito: "Crédito R$ 1,00.", conferir: ["Quantidade 1 UN"]}]},
        parecer: ["Resumo geral da nota.", base,
          "Item 2 · cBenef (verificado) · dados do motor.\\nConclusão: Compatível."].join("\\n"),
      }, "fixture.xml");
    }""")
    item1 = pagina.locator('#itens tr[data-numeros="1"] + tr.item-analise-linha')
    playwright_api.expect(item1.locator(".parecer-fundamento")).to_have_count(1)
    playwright_api.expect(item1.locator(".cfop-entrada")).to_have_text("CFOP 1.102")
    playwright_api.expect(item1.locator(".item-veredito")).to_have_attribute("data-tom", "erro")
    playwright_api.expect(item1.locator(".parecer-certeza")).to_have_attribute("data-certeza", "interpretacao")
    playwright_api.expect(item1.locator(".parecer-falta")).to_contain_text("Para concluir, falta: Ficha técnica do produto.")
    playwright_api.expect(item1.locator(".parecer-interpretacao")).to_contain_text("Como a regra se aplica")
    assert "Certeza:" not in item1.inner_text()
    item2 = pagina.locator('#itens tr[data-numeros="2"] + tr.item-analise-linha')
    playwright_api.expect(item2.locator("[data-item-parecer='2']")).to_have_count(1)
    playwright_api.expect(item2.locator(".item-veredito")).to_have_attribute("data-tom", "ok")
    assert item2.locator(".item-entrada").count() == 0
    # O parecer guarda só o que é da nota inteira.
    assert pagina.locator("#parecer [data-item-parecer]").count() == 0
    playwright_api.expect(pagina.locator("#parecer")).to_contain_text("Resumo geral da nota.")
    playwright_api.expect(pagina.locator("#parecer .parecer-por-item")).to_be_visible()
    # Interpretação com fonte fica visível e não libera o item como "conferido".
    pagina.evaluate("""async () => {
      const {exibirResultado} = await import("/js/itens.js");
      exibirResultado({status: "revisada", modo_analise: "real", origem_parecer: "gemini", modelo_parecer: "x",
        estado_validacao_parecer: "consistente", erros: [], alertas: [], alertas_confirmados: [],
        itens: [{numero: 1, descricao: "Produto 1"}],
        parecer: "Item 1 · CEST (referências candidatas) · dados do motor.\\nConclusão: CEST compatível.\\nCerteza: Interpretação com fonte\\nPara concluir: Ficha técnica."}, "f.xml");
    }""")
    interpretado = pagina.locator('#itens tr[data-numeros="1"] + tr.item-analise-linha')
    playwright_api.expect(interpretado.locator(".item-veredito")).to_contain_text("se concordar com a interpretação")
    playwright_api.expect(interpretado.locator('.parecer-fundamento[data-situacao="interpretado"]')).to_be_visible()
    assert interpretado.locator(".parecer-outras-conferencias").count() == 0
    assert pagina.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert erros == []
