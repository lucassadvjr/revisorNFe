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

    pagina.click("#parametros-parecer > summary")
    pagina.fill("#instrucoes-revisor", "Comente o crédito do pedido.")
    pagina.check("#pesquisa-web")
    pagina.click("#form-parametros button[type=submit]")
    playwright_api.expect(pagina.locator("#status-parametros")).to_contain_text("Parâmetros salvos")
    assert pagina.inner_text("#contador-instrucoes") == "28"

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
    assert pagina.locator("#historico-lista button").count() == 2

    pagina.set_viewport_size({"width": 390, "height": 800})
    assert pagina.evaluate("document.documentElement.scrollWidth") <= 390
    assert erros == [] and externas == []
