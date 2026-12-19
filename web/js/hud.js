// Painel do Revisor Fiscal · hud.js — Arcade 55: HUD, etapas e painel por tributo.
// Somente leitura do resultado do motor: nada aqui recalcula, reclassifica ou altera conclusões.
// Scripts clássicos carregados em ordem (defer) e compartilhando o escopo global; ver index.html.

const ETAPAS_REVISAO = [
  ["importacao", "Importação"],
  ["identificacao", "Identificação"],
  ["estrutura", "Validação estrutural"],
  ["motor", "Motor tributário"],
  ["legislacao", "Pesquisa legislativa"],
  ["ia", "Parecer IA"],
  ["consolidacao", "Consolidação"],
];
const ROTULO_ETAPA = {feito: "concluída", atual: "em andamento", pendente: "pendente", falha: "interrompida"};
const ORIGENS_IA_PENDENTES = new Set(["pendente", "simulado", "", undefined, null]);

/** Monta (uma vez) a lista de etapas e devolve o elemento. */
function listaEtapas() {
  const lista = el("etapas-revisao");
  if (!lista.childElementCount) {
    for (const [id, nome] of ETAPAS_REVISAO) {
      const item = document.createElement("li");
      item.dataset.etapa = id;
      const marca = document.createElement("span");
      marca.className = "etapa-marca";
      marca.setAttribute("aria-hidden", "true");
      const texto = document.createElement("span");
      texto.className = "etapa-nome";
      texto.textContent = nome;
      const situacao = document.createElement("span");
      situacao.className = "etapa-situacao";
      const detalhe = document.createElement("small");
      detalhe.className = "etapa-detalhe";
      item.append(marca, texto, situacao, detalhe);
      lista.append(item);
    }
  }
  return lista;
}

/** Atualiza uma etapa com estado (feito|atual|pendente|falha) e detalhe textual. */
function marcarEtapa(id, estadoEtapa, detalhe = "") {
  const item = listaEtapas().querySelector(`[data-etapa="${id}"]`);
  item.dataset.estado = estadoEtapa;
  item.querySelector(".etapa-situacao").textContent = ROTULO_ETAPA[estadoEtapa];
  item.querySelector(".etapa-detalhe").textContent = detalhe;
  if (estadoEtapa !== "atual") item.removeAttribute("aria-current");
}

/**
 * Início do processamento. O servidor responde de uma vez (sem progresso parcial):
 * a importação é marcada como concluída no envio e as demais ficam "em andamento" juntas,
 * sem simular avanço etapa a etapa.
 */
function iniciarEtapasRevisao() {
  el("painel-etapas").hidden = false;
  document.body.classList.add("analise-ativa");
  estadoPainel.inicioRevisao = performance.now();
  estadoPainel.tempoRevisao = null;
  marcarEtapa("importacao", "feito", "XML enviado ao servidor");
  for (const [id] of ETAPAS_REVISAO.slice(1)) marcarEtapa(id, "atual", "");
  // aria-current somente na primeira etapa em andamento; o texto "em andamento" já informa as demais.
  for (const item of listaEtapas().querySelectorAll("[aria-current]")) item.removeAttribute("aria-current");
  listaEtapas().querySelector('[data-estado="atual"]')?.setAttribute("aria-current", "step");
  el("etapas-progresso").textContent = "Processando no servidor: as etapas são confirmadas quando a resposta chega.";
}

/** Falha de rede ou resposta inválida: as etapas não concluídas ficam como interrompidas. */
function interromperEtapasRevisao(motivo) {
  estadoPainel.inicioRevisao = null;
  for (const item of listaEtapas().children) {
    if (item.dataset.estado === "atual") marcarEtapa(item.dataset.etapa, "falha", "");
  }
  el("etapas-progresso").textContent = motivo || "Revisão interrompida.";
  document.body.classList.remove("analise-ativa");
}

/** Marca as etapas com base nos campos efetivamente devolvidos pelo motor. */
function concluirEtapasRevisao(resultado) {
  if (estadoPainel.inicioRevisao != null) {
    estadoPainel.tempoRevisao = performance.now() - estadoPainel.inicioRevisao;
    estadoPainel.inicioRevisao = null;
  } else if (estadoPainel.resultadoMedido !== resultado) {
    estadoPainel.tempoRevisao = null;
  }
  estadoPainel.resultadoMedido = resultado;
  el("painel-etapas").hidden = false;
  document.body.classList.remove("analise-ativa");
  const revisada = resultado.status === "revisada";
  const achados = resultado.achados ?? [];
  const estruturais = resultado.consolidacao?.por_classe?.["divergência estrutural"] ?? 0;
  const fontes = resultado.fontes_legais?.length ?? 0;
  marcarEtapa("importacao", "feito", estadoPainel.nome ?? "XML recebido");
  if (!revisada) {
    for (const [id] of ETAPAS_REVISAO.slice(1)) marcarEtapa(id, "falha", "");
    el("etapas-progresso").textContent = resultado.mensagem || "Revisão não concluída.";
    return;
  }
  const doc = resultado.documento ?? {};
  marcarEtapa("identificacao", "feito", [
    doc.numero && "NF " + doc.numero, resultado.emissao && "emissão " + resultado.emissao,
    resultado.uf_emitente && resultado.uf_destinatario && resultado.uf_emitente + " → " + resultado.uf_destinatario,
  ].filter(Boolean).join(" · "));
  marcarEtapa("estrutura", "feito", estruturais ? `${estruturais} divergência(s) estrutural(is)` : "sem divergência estrutural");
  marcarEtapa("motor", "feito", `${resultado.erros.length} divergência(s) · ${resultado.alertas.length} alerta(s)`);
  marcarEtapa("legislacao", fontes ? "feito" : "pendente", fontes ? `${fontes} dispositivo(s) citado(s)` : "nenhum dispositivo retornado");
  const origem = resultado.origem_parecer;
  marcarEtapa("ia", ORIGENS_IA_PENDENTES.has(origem) ? "pendente" : "feito",
    origem === "simulado" ? "parecer simulado (sem chave de IA)" :
    ORIGENS_IA_PENDENTES.has(origem) ? "parecer ainda não gerado" : (rotulosOrigemParecer[origem] ?? origem));
  marcarEtapa("consolidacao", resultado.consolidacao ? "feito" : "pendente",
    resultado.consolidacao ? `${resultado.consolidacao.causas_distintas} causa(s) distinta(s)` : "sem consolidação no resultado");
  const feitas = listaEtapas().querySelectorAll('[data-estado="feito"]').length;
  el("etapas-progresso").textContent = `${feitas} de ${ETAPAS_REVISAO.length} etapas concluídas` +
    (estadoPainel.tempoRevisao != null ? ` · ${formatarTempo(estadoPainel.tempoRevisao)}` : "");
}

function formatarTempo(ms) {
  return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toLocaleString("pt-BR", {maximumFractionDigits: 1})} s`;
}

function moedaBR(valor) {
  return Number(valor).toLocaleString("pt-BR", {style: "currency", currency: "BRL"});
}

/** "R$ 1.234,56" → 1234.56 (valores formatados pela memória de cálculo). */
function valorMemoria(texto) {
  if (typeof texto !== "string") return NaN;
  return Number(texto.replace(/[^\d,-]/g, "").replace(",", "."));
}

/** Medidor com rótulo textual ao lado; a barra é decorativa e o número sempre aparece em texto. */
function medidor(valor, maximo, tom) {
  const barra = document.createElement("span");
  barra.className = "hud-barra";
  barra.dataset.tom = tom;
  barra.setAttribute("aria-hidden", "true");
  const preenchimento = document.createElement("i");
  const fracao = maximo > 0 ? Math.min(1, Math.max(0, valor / maximo)) : 0;
  preenchimento.style.setProperty("--nivel", String(fracao));
  barra.append(preenchimento);
  return barra;
}

/** HUD da revisão: somente números presentes no resultado ou medidos no navegador. */
function exibirHud(resultado) {
  const destino = el("hud-extra");
  destino.replaceChildren();
  const memoria = resultado.memoria_calculo?.resumo ?? {};
  const contas = (memoria.confere ?? 0) + (memoria.diverge ?? 0) + (memoria.inconclusivo ?? 0);
  const consolidacao = resultado.consolidacao ?? {};
  const fontes = resultado.fontes_legais?.length ?? 0;
  const limites = (resultado.achados ?? []).filter(a => a.severidade === "cobertura").length;
  const etapasFeitas = listaEtapas().querySelectorAll('[data-estado="feito"]').length;
  const blocos = [
    ["Contas conferidas", contas ? `${memoria.confere ?? 0}/${contas}` : "—",
      contas ? "contas da memória de cálculo que conferem" : "o motor não montou memória de cálculo", "ok",
      memoria.confere ?? 0, contas || null],
    ["Cobertura legislativa", String(fontes), `dispositivo(s) citado(s) · ${limites} limite(s) de cobertura`, "info"],
    ["Impacto confirmado", consolidacao.impacto_confirmado != null ? moedaBR(consolidacao.impacto_confirmado) : "—",
      consolidacao.impacto_potencial != null ? "potencial " + moedaBR(consolidacao.impacto_potencial) : "diferença comprovada pelo motor", "ouro"],
    ["Tempo de processamento", estadoPainel.tempoRevisao != null ? formatarTempo(estadoPainel.tempoRevisao) : "—",
      estadoPainel.tempoRevisao != null ? "medido neste navegador" : "não medido (revisão aberta do histórico)", "info"],
    ["Progresso das análises", `${etapasFeitas}/${ETAPAS_REVISAO.length}`, "etapas concluídas", "marca",
      etapasFeitas, ETAPAS_REVISAO.length],
  ];
  for (const [titulo, valor, legenda, tom, atual, maximo] of blocos) {
    const bloco = document.createElement("div");
    bloco.dataset.tom = tom;
    const dt = document.createElement("dt");
    dt.textContent = titulo;
    const dd = document.createElement("dd");
    dd.textContent = valor;
    const nota = document.createElement("dd");
    nota.className = "hud-legenda";
    nota.textContent = legenda;
    bloco.append(dt, dd);
    if (maximo) bloco.append(medidor(atual, maximo, tom));
    bloco.append(nota);
    destino.append(bloco);
  }
}

// Agrupamento por tributo: apenas organiza achados, memória de cálculo e campos do XML.
const TRIBUTOS = [
  {id: "icms", nome: "ICMS", regras: ["ICMS_PESCADO", "GRUPO_ICMS", "ICMS_PROPRIO", "DIFERIMENTO", "BASE_ICMS", "CARGA_EFETIVA",
    "ALIQUOTA_INTERESTADUAL", "GO_ALIQUOTA_INTERNA", "MG_ALIMENTOS_ALIQUOTA", "MG_ARROZ_ALIQUOTA", "DESONERACAO",
    "CREDITO_SIMPLES", "REGIME", "CESTA_ART3", "ART39"],
    passo: /^(Base de cálculo do ICMS|ICMS próprio|ICMS diferido|Alíquota|Carga tributária|Crédito do Simples)/,
    declarado: i => [i.cst && "CST " + i.cst, i.csosn && "CSOSN " + i.csosn, i.aliquota && i.aliquota + "%",
      i.valor_icms && "ICMS R$ " + i.valor_icms]},
  {id: "icms-st", nome: "ICMS-ST", regras: ["ICMS_ST", "ST_ENTRADA", "ST_SIMPLES", "ST_RETIDO", "ST_EXCLUIDA_SP", "MG_ST_ENTRADA",
    "ACORDO_ST", "COMPLEMENTAR_ST", "PMPF", "GO_PMPF", "GO_MVA_REFERENCIA", "GO_BASE_MVA", "BASE_MVA_MG", "BASE_MVA", "IVA_REFERENCIA"],
    passo: /^(ICMS-ST|Base da ST|MVA)/,
    declarado: i => [i.base_icms_st && "BC-ST R$ " + i.base_icms_st, i.mva_st && "MVA " + i.mva_st + "%",
      i.icms_st && "ST R$ " + i.icms_st, i.icms_st_retido && "retido R$ " + i.icms_st_retido]},
  {id: "fcp", nome: "FCP", regras: ["FCP"], passo: /^FCP/,
    declarado: i => Object.entries(i.fcp ?? {}).filter(([c]) => c.startsWith("v")).map(([c, v]) => c + " R$ " + v)},
  {id: "pis", nome: "PIS", regras: ["PIS_COFINS", "PIS_COFINS_NCM"], comum: "PIS e COFINS", passo: /^PIS/,
    declarado: i => [i.pis?.CST && "CST " + i.pis.CST, i.pis?.aliquota && i.pis.aliquota + "%", i.pis?.valor && "R$ " + i.pis.valor]},
  {id: "cofins", nome: "COFINS", regras: ["PIS_COFINS", "PIS_COFINS_NCM"], comum: "PIS e COFINS", passo: /^COFINS/,
    declarado: i => [i.cofins?.CST && "CST " + i.cofins.CST, i.cofins?.aliquota && i.cofins.aliquota + "%", i.cofins?.valor && "R$ " + i.cofins.valor]},
  {id: "ipi", nome: "IPI", regras: ["IPI"], passo: /^IPI/,
    declarado: i => [i.ipi?.CST && "CST " + i.ipi.CST, i.ipi?.pIPI && i.ipi.pIPI + "%", i.ipi?.vIPI && "R$ " + i.ipi.vIPI]},
  {id: "ibs", nome: "IBS", regras: ["IBSCBS", "IBSCBS_ALIQUOTA", "IBSCBS_ENQUADRAMENTO"], comum: "IBS e CBS", passo: /^IBS/,
    declarado: i => [i.ibscbs?.CST && "CST " + i.ibscbs.CST, i.ibscbs?.cClassTrib && "cClassTrib " + i.ibscbs.cClassTrib,
      i.ibscbs?.vIBS && "vIBS R$ " + i.ibscbs.vIBS]},
  {id: "cbs", nome: "CBS", regras: ["IBSCBS", "IBSCBS_ALIQUOTA", "IBSCBS_ENQUADRAMENTO"], comum: "IBS e CBS", passo: /^CBS/,
    declarado: i => [i.ibscbs?.CST && "CST " + i.ibscbs.CST, i.ibscbs?.pCBS && i.ibscbs.pCBS + "%", i.ibscbs?.vCBS && "vCBS R$ " + i.ibscbs.vCBS]},
  {id: "cest", nome: "CEST", regras: ["NCM_CEST"], passo: null,
    declarado: i => [i.ncm && "NCM " + i.ncm, i.cest ? "CEST " + i.cest : "sem CEST"]},
  {id: "cbenef", nome: "cBenef", regras: ["CBENEF", "BENEF_NAO_DECLARADO"], passo: null,
    declarado: i => [i.cbenef ? "cBenef " + i.cbenef : "sem cBenef"]},
  {id: "cfop", nome: "CFOP", regras: ["CFOP", "CFOP_CST"], passo: null, declarado: i => [i.cfop && "CFOP " + i.cfop]},
];
const REGRAS_TRIBUTADAS = new Set(TRIBUTOS.flatMap(t => t.regras));
TRIBUTOS.push({id: "documento", nome: "Documento", regras: null, passo: /^Total/, declarado: () => [],
  observacao: "Apontamentos que não pertencem a um tributo específico (chave, protocolo, totais, vigência, cadastro)."});

/** Agrupa, sem alterar, os dados do motor para um tributo. */
function dadosTributo(tributo, resultado) {
  const achados = (resultado.achados ?? []).filter(a => tributo.regras
    ? tributo.regras.includes(a.regra) : !REGRAS_TRIBUTADAS.has(a.regra));
  const passos = [];
  if (tributo.passo) {
    for (const grupo of resultado.memoria_calculo?.itens ?? []) {
      for (const passo of grupo.passos) if (tributo.passo.test(passo.titulo)) passos.push({numero: grupo.numero, ...passo});
    }
    if (tributo.id === "documento") {
      for (const passo of resultado.memoria_calculo?.nota ?? []) passos.push({numero: null, ...passo});
    }
  }
  const divergencias = achados.filter(a => a.severidade === "erro");
  const pendencias = achados.filter(a => a.severidade === "alerta");
  const limites = achados.filter(a => a.severidade === "cobertura");
  const impacto = passos.filter(p => p.estado === "diverge").reduce((soma, p) => {
    const valor = Math.abs(valorMemoria(p.diferenca));
    return Number.isFinite(valor) ? soma + valor : soma;
  }, 0);
  return {achados, passos, divergencias, pendencias, limites, impacto};
}

function situacaoTributo(dados) {
  if (dados.divergencias.length || dados.passos.some(p => p.estado === "diverge")) return ["erro", "Divergência"];
  if (dados.pendencias.length || dados.passos.some(p => p.estado === "inconclusivo")) return ["aviso", "Pendência"];
  if (dados.passos.length) return ["ok", "Conferido"];
  if (dados.limites.length) return ["info", "Limite"];
  return ["neutro", "Sem apontamento"];
}

function blocoCampo(titulo, conteudo) {
  const bloco = document.createElement("section");
  bloco.className = "campo-tributo";
  const cabeca = document.createElement("h4");
  cabeca.textContent = titulo;
  bloco.append(cabeca);
  if (typeof conteudo === "string") {
    const p = document.createElement("p");
    p.textContent = conteudo;
    bloco.append(p);
  } else bloco.append(conteudo);
  return bloco;
}

function listaTextos(textos, vazio) {
  if (!textos.length) {
    const p = document.createElement("p");
    p.className = "hint";
    p.textContent = vazio;
    return p;
  }
  const lista = document.createElement("ul");
  for (const texto of textos) {
    const li = document.createElement("li");
    li.append(texto);
    lista.append(li);
  }
  return lista;
}

const LIMITE_LINHAS_TRIBUTO = 40;
const ROTULO_CONTA = {confere: ["Confere", "ok"], diverge: ["Diverge", "erro"], inconclusivo: ["Inconclusivo", "aviso"]};

/** Tabela declarado (XML) × esperado (memória de cálculo do motor), divergências primeiro. */
function tabelaDeclarado(tributo, resultado, dados) {
  const porItem = new Map();
  for (const p of dados.passos) {
    if (!porItem.has(p.numero)) porItem.set(p.numero, []);
    porItem.get(p.numero).push(p);
  }
  const linhas = [];
  for (const item of tributo.id === "documento" ? [] : resultado.itens) {
    const declarado = tributo.declarado(item).filter(Boolean).join(" · ");
    const contas = porItem.get(item.numero) ?? [];
    if (!declarado && !contas.length) continue;
    const estadoConta = ["diverge", "inconclusivo", "confere"].find(e => contas.some(p => p.estado === e)) ?? null;
    linhas.push([String(item.numero), declarado || "—",
      contas.length ? contas.map(p => `${p.titulo}: ${p.calculado ?? "—"}`).join(" · ") : "não calculado pelo motor", estadoConta]);
  }
  for (const p of porItem.get(null) ?? []) linhas.push(["Nota", p.xml ?? "—", `${p.titulo}: ${p.calculado ?? "—"}`, p.estado]);
  const ordem = {diverge: 0, inconclusivo: 1, confere: 2};
  linhas.sort((a, b) => (ordem[a[3]] ?? 3) - (ordem[b[3]] ?? 3));
  const caixa = document.createElement("div");
  if (!linhas.length) {
    caixa.append(listaTextos([], "O XML não traz campos deste tributo e o motor não montou contas para ele."));
    return caixa;
  }
  const titulos = ["Item", "Declarado (XML)", "Esperado (motor)", "Conta"];
  const tabela = document.createElement("table");
  tabela.className = "tabela-tributo";
  const cabecalho = tabela.createTHead().insertRow();
  for (const titulo of titulos) {
    const th = document.createElement("th");
    th.scope = "col";
    th.textContent = titulo;
    cabecalho.append(th);
  }
  const corpo = tabela.createTBody();
  function preencher(limite) {
    corpo.replaceChildren();
    for (const [item, declarado, esperado, estadoConta] of linhas.slice(0, limite)) {
      const tr = corpo.insertRow();
      [item, declarado, esperado].forEach((valor, indice) => {
        const celula = tr.insertCell();
        celula.dataset.rotulo = titulos[indice];
        celula.textContent = valor;
      });
      const celula = tr.insertCell();
      celula.dataset.rotulo = titulos[3];
      const [rotulo, tom] = ROTULO_CONTA[estadoConta] ?? ["Sem conta", "neutro"];
      celula.append(selo(rotulo, tom));
    }
  }
  preencher(LIMITE_LINHAS_TRIBUTO);
  const quadro = document.createElement("div");
  quadro.className = "table-wrap";
  quadro.tabIndex = 0;
  quadro.setAttribute("role", "region");
  quadro.setAttribute("aria-label", `Declarado e esperado · ${tributo.nome}`);
  quadro.append(tabela);
  caixa.append(quadro);
  if (linhas.length > LIMITE_LINHAS_TRIBUTO) {
    const mais = document.createElement("button");
    mais.type = "button";
    mais.className = "subtle";
    mais.textContent = `Mostrar todas as ${linhas.length} linhas`;
    mais.addEventListener("click", () => { preencher(linhas.length); mais.remove(); });
    caixa.append(mais);
  }
  return caixa;
}

/** Conteúdo do painel de um tributo (renderizado só quando a aba é escolhida). */
function renderizarTributo(tributo, resultado, destino) {
  const dados = dadosTributo(tributo, resultado);
  destino.replaceChildren();
  for (const texto of [tributo.comum && `Os apontamentos do motor para ${tributo.comum} são comuns aos dois tributos; ` +
      "os valores declarados e calculados são próprios deste.", tributo.observacao].filter(Boolean)) {
    const aviso = document.createElement("p");
    aviso.className = "hint";
    aviso.textContent = texto;
    destino.append(aviso);
  }
  const fontes = new Map();
  for (const a of dados.achados) if (a.fonte && !fontes.get(a.fonte)) fontes.set(a.fonte, a.vigencia || "");
  for (const p of dados.passos) if (p.fonte && !fontes.has(p.fonte)) fontes.set(p.fonte, "");
  const fundamentos = [...fontes].map(([url, vigencia]) => {
    const fragmento = document.createDocumentFragment();
    if (url.startsWith("https://")) {
      const link = document.createElement("a");
      link.href = url;
      link.target = "_blank";
      link.rel = "noopener noreferrer";
      link.textContent = new URL(url).hostname + " (abre em nova aba)";
      fragmento.append(link);
    } else fragmento.append(url);
    if (vigencia) fragmento.append(" · " + vigencia);
    return fragmento;
  });
  const alcances = new Set();
  for (const item of resultado.itens) {
    if (tributo.id === "ibs" || tributo.id === "cbs") item.enquadramento_ibscbs?.alcance && alcances.add(item.enquadramento_ibscbs.alcance);
    if (tributo.id === "ipi") item.conferencia_ipi?.limite_juridico && alcances.add(item.conferencia_ipi.limite_juridico);
  }
  const providencias = new Set(dados.divergencias.concat(dados.pendencias).map(a => a.orientacao?.pergunta).filter(Boolean));
  const grade = document.createElement("div");
  grade.className = "grade-tributo";
  grade.append(
    blocoCampo("Declarado × esperado", tabelaDeclarado(tributo, resultado, dados)),
    blocoCampo("Divergências", listaTextos(dados.divergencias.map(a => a.mensagem), "Nenhuma divergência apontada pelo motor.")),
    blocoCampo("Pendências", listaTextos(dados.pendencias.map(a => a.mensagem), "Nenhuma pendência apontada.")),
    blocoCampo("Impacto", dados.impacto > 0
      ? `${moedaBR(dados.impacto)} em diferenças apuradas pela memória de cálculo.`
      : "Sem diferença de valor apurada pelo motor para este tributo."),
    blocoCampo("Fundamentação", listaTextos(fundamentos, "Nenhuma fonte associada nos apontamentos.")),
    blocoCampo("Limites", listaTextos(dados.limites.map(a => a.mensagem).concat([...alcances]), "Sem limite de cobertura registrado.")),
    blocoCampo("Providências", listaTextos([...providencias], "Nenhuma providência indicada pelo motor.")),
  );
  destino.append(grade);
}

/** Abas de tributos com navegação por setas (padrão WAI-ARIA tabs, ativação automática pelas setas). */
function exibirPaineisTributos(resultado) {
  const secao = el("paineis-tributos");
  const abas = el("abas-tributos");
  const painel = el("painel-tributo");
  abas.replaceChildren();
  painel.replaceChildren();
  secao.hidden = !resultado.itens.length;
  if (secao.hidden) return;
  const disponiveis = TRIBUTOS.map(tributo => ({tributo, dados: dadosTributo(tributo, resultado)}))
    .filter(({tributo, dados}) => tributo.id !== "documento" || dados.achados.length || dados.passos.length);
  const botoes = disponiveis.map(({tributo, dados}, indice) => {
    const [tom, rotulo] = situacaoTributo(dados);
    const aba = document.createElement("button");
    aba.type = "button";
    aba.setAttribute("role", "tab");
    aba.id = "aba-tributo-" + tributo.id;
    aba.setAttribute("aria-controls", "painel-tributo");
    aba.dataset.tom = tom;
    const nome = document.createElement("span");
    nome.className = "aba-nome";
    nome.textContent = tributo.nome;
    const estadoAba = document.createElement("span");
    estadoAba.className = "aba-estado";
    estadoAba.textContent = rotulo;
    aba.append(nome, estadoAba);
    aba.addEventListener("click", () => selecionar(indice, false));
    return aba;
  });
  abas.append(...botoes);
  function selecionar(indice, focar) {
    botoes.forEach((botao, i) => {
      botao.setAttribute("aria-selected", String(i === indice));
      botao.tabIndex = i === indice ? 0 : -1;
    });
    painel.setAttribute("aria-labelledby", botoes[indice].id);
    renderizarTributo(disponiveis[indice].tributo, resultado, painel);
    if (focar) botoes[indice].focus();
  }
  abas.onkeydown = evento => {
    if (evento.altKey || evento.ctrlKey || evento.metaKey) return;
    const atual = botoes.indexOf(document.activeElement);
    if (atual < 0) return;
    const alvo = {ArrowRight: atual + 1, ArrowLeft: atual - 1, Home: 0, End: botoes.length - 1}[evento.key];
    if (alvo === undefined) return;
    evento.preventDefault();
    selecionar((alvo + botoes.length) % botoes.length, true);
  };
  const primeiraDivergente = disponiveis.findIndex(({dados}) => situacaoTributo(dados)[0] === "erro");
  selecionar(Math.max(0, primeiraDivergente), false);
}

/** Ponto único chamado por exibirResultado (itens.js). */
function exibirArcade(resultado) {
  concluirEtapasRevisao(resultado);
  if (resultado.status !== "revisada") return;
  exibirHud(resultado);
  exibirPaineisTributos(resultado);
}

// Varredura discreta na caixa do arquivo ao importar um XML (efeito puramente visual).
el("arquivo").addEventListener("change", () => {
  const caixa = document.querySelector(".file-box");
  caixa.classList.remove("varrendo");
  void caixa.offsetWidth;
  caixa.classList.add("varrendo");
});
document.querySelector(".file-box").addEventListener("animationend", evento => evento.currentTarget.classList.remove("varrendo"));
