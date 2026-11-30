// Execute com node tests/ui_reaproveitamento.cjs <diretório das capturas>.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {chromium} = require(process.env.REVISOR_PLAYWRIGHT || "playwright");

const raiz = path.resolve(__dirname, "..");
const saida = path.resolve(process.argv[2] || "tests/saida/capturas-ui");
const origem = "http://revisor.test";
const alertas = [1, 2, 3].map(n => `Item ${n}: Confira o cBenef.`);
const registros = ["correto", "divergente", "correto"].map((decisao, i) => ({
  alerta: alertas[i], decisao, resposta: "Justificativa registrada", origem: {revisao: 10+i, item: 1},
  criada_em: "2026-11-01", impressao: ["NCM"], versao_decisao: 1, regra_atual_versao: i === 2 ? 2 : 1,
}));
const itens = [1, 2, 3].map(numero => ({numero, descricao: `Produto sintético ${numero}`,
  ncm: "10063021", cst: "20", cfop: "5102", cbenef: "SP020030"}));
const casos = [
  {item: 1, revisao_id: 10, item_historico: 1, nivel: "fiscal_igual", metodo: "impressao", emissao: "2026-11-01"},
  {item: 2, revisao_id: 20, item_historico: 1, nivel: "produto_igual_fiscal_diferente",
    diferencas: [{campo: "cBenef", atual: "SP020030", anterior: "SP020060"}]},
  {item: 3, revisao_id: 30, item_historico: 1, metodo: "lexical", similaridade: 0.74},
  {item: 3, revisao_id: 12, item_historico: 1, metodo: "impressao",
    correspondencia: "impressão fiscal igual", decisao_pendente_de_confirmacao: true,
    conferencias: [{alerta: "Confira o cBenef.", decisao: "correto"}]},
];

async function verificar(browser, width, colorScheme) {
  const page = await browser.newPage({viewport: {width, height: 940}, colorScheme, reducedMotion: "reduce"});
  const externos = [];
  const erros = [];
  const gravacoes = [];
  let falhar = true;
  page.on("request", req => { if (new URL(req.url()).origin !== origem) externos.push(req.url()); });
  page.on("pageerror", erro => erros.push(erro.message));
  await page.route("**/*", async route => {
    const url = new URL(route.request().url());
    if (url.origin !== origem) return route.abort();
    const arquivos = {"/": ["index.html", "text/html"], "/painel.js": ["painel.js", "text/javascript"],
      "/estilo.css": ["estilo.css", "text/css"]};
    const arquivo = arquivos[url.pathname];
    if (arquivo) return route.fulfill({path: path.join(raiz, "web", arquivo[0]), contentType: arquivo[1]});
    if (url.pathname.endsWith("/conferencia")) {
      gravacoes.push(route.request().postDataJSON());
      return route.fulfill({status: falhar ? 500 : 200, json: {}});
    }
    return route.fulfill({json: {revisoes: []}});
  });
  try {
    await page.goto(origem);
    const resultado = {status: "revisada", modo_analise: "real", id_historico: 99, itens, alertas,
      erros: [], casos_semelhantes: casos, sugestoes_memoria: registros, alertas_confirmados: []};
    await page.evaluate(dados => exibirResultado(dados, "fixture.xml"), resultado);
    const prefixo = path.join(saida, `${width}-${colorScheme}`);
    const cartoes = page.locator("#alertas .cartao-sugestao");
    assert.equal(await cartoes.count(), 3);
    assert.match(await page.locator("#contador-sugestoes").textContent(), /^2 /);
    assert.equal(await cartoes.filter({hasText: "Desatualizada"}).getByRole("button", {name: /Aplicar/}).isDisabled(), true);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await cartoes.first().screenshot({path: prefixo + "-sugestao.png"});
    await page.locator("#secao-itens").screenshot({path: prefixo + "-itens.png"});
    const indicador = page.locator("#item-nfe-2 .indicador-historico");
    await indicador.click();
    const comparacao = page.locator("#comparacao-caso");
    assert.match(await comparacao.innerText(), /SP020060/);
    await comparacao.screenshot({path: prefixo + "-comparacao.png"});
    await page.keyboard.press("Escape");
    assert.equal(await indicador.evaluate(el => el === document.activeElement), true);

    const aplicar = cartoes.filter({hasText: "Decisão anterior: correto"}).getByRole("button", {name: /Aplicar/}).first();
    await aplicar.click();
    const dialogo = page.locator("#conferencia");
    assert.equal(await dialogo.locator("input[type=checkbox]:disabled").count(), 2);
    assert.equal(gravacoes.length, 0);
    await dialogo.locator("#resposta-memoria").fill("Justificativa da revisão atual");
    await dialogo.locator("#salvar-conferencia").click();
    await dialogo.getByText(/Falha ao salvar/).waitFor();
    assert.equal(await page.locator("#total-alertas").textContent(), "3");
    falhar = false;
    await dialogo.locator("#salvar-conferencia").click();
    await dialogo.waitFor({state: "hidden"});
    assert.deepEqual(gravacoes[1], {confirmar: true, alertas: [alertas[0]],
      resposta: "Justificativa da revisão atual", decisao: "correto"});
    assert.equal(await page.locator("#total-alertas").textContent(), "2");
    assert.match(await page.locator("#contador-sugestoes").textContent(), /^1 /);
    assert.match(await page.locator("#lista-confirmados .cartao-sugestao").textContent(), /Justificativa registrada/);
    await cartoes.filter({hasText: "Decisão anterior: divergente"}).getByRole("button", {name: "Rejeitar sugestão"}).click();
    assert.equal(await cartoes.filter({hasText: "Rejeitada"}).getByRole("button", {name: /Aplicar/}).isDisabled(), true);
    assert.equal(gravacoes.length, 2);
    assert.equal(await page.locator("#contador-sugestoes").isHidden(), true);
    await page.emulateMedia({media: "print"});
    assert.equal(await cartoes.first().isHidden(), true);
    await page.emulateMedia({media: "screen"});
    await page.evaluate(dados => exibirResultado(dados, "vazio.xml"),
      {...resultado, id_historico: 100, casos_semelhantes: [], sugestoes_memoria: []});
    assert.match(await page.locator("#semelhantes-estado").textContent(), /Nenhum caso encontrado/);
    assert.deepEqual(externos, []);
    assert.deepEqual(erros, []);
    console.log(`${width}px ${colorScheme}: fluxo aprovado, zero requisições externas`);
  } finally {
    await page.close();
  }
}

async function main() {
  fs.mkdirSync(saida, {recursive: true});
  const browser = await chromium.launch({executablePath: process.env.REVISOR_CHROMIUM});
  try {
    for (const largura of [1440, 1024, 390]) {
      for (const tema of ["light", "dark"]) await verificar(browser, largura, tema);
    }
  } finally {
    await browser.close();
  }
}

main().catch(erro => { console.error(erro); process.exitCode = 1; });
