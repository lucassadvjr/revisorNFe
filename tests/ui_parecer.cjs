// Execute com Node e Playwright. REVISOR_PLAYWRIGHT e REVISOR_CHROMIUM são opcionais.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {chromium} = require(process.env.REVISOR_PLAYWRIGHT || "playwright");

async function verificar() {
  const browser = await chromium.launch({executablePath: process.env.REVISOR_CHROMIUM || undefined});
  const origem = "http://revisor.test";
  const arquivos = {
    "/": ["index.html", "text/html"],
    "/js/base.js": ["js/base.js", "text/javascript"],
    "/js/formulario.js": ["js/formulario.js", "text/javascript"],
    "/js/alertas.js": ["js/alertas.js", "text/javascript"],
    "/js/conclusao.js": ["js/conclusao.js", "text/javascript"],
    "/js/itens.js": ["js/itens.js", "text/javascript"],
    "/js/acoes.js": ["js/acoes.js", "text/javascript"],
    "/estilo.css": ["estilo.css", "text/css"],
  };
  try {
    for (const width of [390, 1024, 1440]) {
      for (const colorScheme of ["light", "dark"]) {
        const page = await browser.newPage({viewport: {width, height: 900}, colorScheme});
        let xmlRecebido;
        await page.route("**/*", route => {
          const url = new URL(route.request().url());
          if (url.origin !== origem) return route.abort();
          if (url.pathname === "/api/revisar") {
            xmlRecebido = route.request().postData();
            return route.fulfill({json: {
              status: "revisada", modo_analise: "real", origem_parecer: "pendente",
              erros: [], alertas: [], emissao: "2026-11-29",
              itens: [
                {numero: 1, descricao: "Produto com pauta", ncm: "22021000", cest: "0301000", modalidade_base_st: "5", base_icms_st: "15.00"},
                {numero: 2, descricao: "Produto com MVA", modalidade_base_st: "4"},
              ],
            }});
          }
          const arquivo = arquivos[url.pathname];
          if (!arquivo) return route.fulfill({json: {revisoes: []}});
          return route.fulfill({
            path: path.join(__dirname, "..", "web", arquivo[0]), contentType: arquivo[1],
          });
        });
        await page.goto(origem);
        await page.evaluate(() => {
          const base = "Item 1 · Base do ICMS (divergente) · dados do motor.\nConclusão: Diferença na base.";
          exibirResultado({
            status: "revisada", modo_analise: "real", origem_parecer: "gemini",
            erros: [], alertas: [], itens: [{numero: 1, descricao: "Produto 1"}, {numero: 2, descricao: "Produto 2"}],
            parecer: [
              base, "Item 2 · ICMS-ST (fora do recorte) · dados do motor.\nConclusão: Regra fora do recorte.",
              base, "Item 1 · CEST (sem correspondência no recorte) · dados do motor.\nConclusão: Pendente de comprovação.",
              "Item 2 · cBenef (verificado) · dados do motor.\nConclusão: Não há elementos para afirmar o enquadramento.",
            ].join("\n"),
          }, "fixture.xml");
        });
        assert.equal(await page.locator("#parecer [data-item-parecer]").count(), 2);
        assert.equal(await page.locator('#parecer [data-item-parecer="1"] .parecer-fundamento').count(), 2);
        assert.equal(await page.locator('#parecer [data-situacao="divergente"] .parecer-situacao').textContent(), "Divergência");
        assert.deepEqual(await page.locator('#parecer [data-situacao="inconclusivo"] .parecer-situacao').allTextContents(),
          ["Inconclusivo", "Inconclusivo"]);
        assert.match(await page.locator("#parecer .estado-validacao-parecer").textContent(), /indisponível/);
        await page.evaluate(() => prepararEspelho());
        assert.equal(await page.locator("#espelho .parecer-situacao").count(), 3);
        assert.equal(await page.locator('#parecer [data-situacao="fora"] .parecer-situacao').count(), 0);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        const exemplo = path.join(__dirname, "..", "exemplo.xml");
        const xml = fs.readFileSync(exemplo, "utf8").replace("UTF-8", "ISO-8859-1");
        const campoXml = page.getByLabel("Ou cole o conteúdo do XML");
        assert.equal(await campoXml.isVisible(), true);
        await campoXml.fill(xml);
        await page.locator("#revisar").click();
        const pauta = page.locator(".pesquisa-pauta-st").first();
        await pauta.waitFor();
        assert.match(xmlRecebido, /encoding="UTF-8"/);
        assert.match(xmlRecebido, /Linguiça/);
        assert.equal(await page.locator(".pesquisa-pauta-st").count(), 1);
        assert.match(await pauta.textContent(), /Conferência documental pendente.*R\$ 15,00.*29\/11\/2026/);
        const pesquisa = new URL(await pauta.getByRole("link").getAttribute("href"));
        assert.match(pesquisa.searchParams.get("q"), /site:legislacao\.fazenda\.sp\.gov\.br.*22021000.*0301000/);
        assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
        await page.locator("#arquivo").setInputFiles(exemplo);
        assert.equal(await campoXml.inputValue(), "");
        await page.close();
        console.log(`${width}px ${colorScheme}: parecer, XML colado e pesquisa de pauta aprovados`);
      }
    }
  } finally {
    await browser.close();
  }
}

verificar().catch(erro => { console.error(erro); process.exitCode = 1; });
