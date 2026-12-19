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
    "/js/hud.js": ["js/hud.js", "text/javascript"],
    "/arcade.css": ["arcade.css", "text/css"],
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
            erros: [], alertas: [], itens: [
              {numero: 1, descricao: "Produto 1", codigo_produto: "A"}, {numero: 2, descricao: "Produto 2"},
              {numero: 3, descricao: "Produto 1", codigo_produto: "A"},
            ],
            parecer: [
              base, "Item 2 · ICMS-ST (fora do recorte) · dados do motor.\nConclusão: Regra fora do recorte.",
              base, base.replace("Item 1", "Item 3"),
              "Item 1 · CEST (sem correspondência no recorte) · dados do motor.\nConclusão: Pendente de comprovação.\nPara concluir: Conferir o CEST na ficha técnica.",
              "Item 2 · cBenef (verificado) · dados do motor.\nConclusão: Não há elementos para afirmar o enquadramento.",
            ].join("\n"),
          }, "fixture.xml");
        });
        assert.equal(await page.locator("#parecer [data-item-parecer]").count(), 2);
        // Arcade 55: etapas e HUD só com dados do resultado; sem medição, o tempo fica em branco.
        assert.equal(await page.locator("#etapas-revisao > li").count(), 7);
        assert.equal(await page.locator('#etapas-revisao [data-etapa="ia"]').getAttribute("data-estado"), "feito");
        assert.match(await page.locator("#hud-extra").textContent(), /Tempo de processamento—não medido/);
        // Painel por tributo: abas com estado textual e navegação por setas.
        const abas = page.locator("#abas-tributos [role=tab]");
        assert.ok(await abas.count() >= 11);
        assert.equal(await abas.first().getAttribute("aria-selected"), "true");
        await abas.first().focus();
        await page.keyboard.press("ArrowRight");
        assert.equal(await abas.nth(1).getAttribute("aria-selected"), "true");
        assert.equal(await page.locator("#painel-tributo .campo-tributo h4").count(), 7);
        const produto = page.locator('#parecer [data-item-parecer="1 3"]');
        assert.equal(await produto.locator(".parecer-fundamento").count(), 2);
        assert.match(await produto.locator('[data-situacao="inconclusivo"] .parecer-conclusao').textContent(), /Conferir o CEST na ficha técnica/);
        assert.equal(await page.locator('#parecer [data-situacao="divergente"] .parecer-situacao').textContent(), "Divergência");
        assert.deepEqual(await page.locator('#parecer [data-situacao="inconclusivo"] .parecer-situacao').allTextContents(),
          ["Pendência", "Pendência"]);
        assert.match(await page.locator("#parecer .estado-validacao-parecer").textContent(), /indisponível/);
        await page.locator('#filtro-parecer input[value="divergente"]').check();
        assert.equal(await page.locator("#parecer [data-item-parecer]:visible").count(), 1);
        assert.equal(await page.locator("#parecer .parecer-fundamento:visible").count(), 1);
        assert.equal(await page.locator("#contagem-filtro-parecer").textContent(), "1 apontamento");
        await page.locator('#filtro-parecer input[value="inconclusivo"]').check();
        assert.equal(await page.locator("#parecer [data-item-parecer]:visible").count(), 2);
        assert.equal(await page.locator("#parecer .parecer-fundamento:visible").count(), 2);
        await page.evaluate(() => prepararEspelho());
        assert.equal(await page.locator("#espelho .parecer-situacao").count(), 3);
        assert.equal(await page.locator("#espelho .parecer-fundamento[hidden], #espelho section[hidden]").count(), 0);
        await page.locator('#filtro-parecer input[value="todos"]').check();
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
