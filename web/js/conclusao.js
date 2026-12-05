import {el, erro, estado, estadoPainel, manterPapeisTabela} from "./base.js";
import {bloco, campo, linha, texto} from "./danfe.js";
import {exibirBluesoft} from "./bluesoft.js";
import {avisosDaRevisao} from "./tolerancias.js";
import {descreverPerfil} from "./formulario.js";

// Painel do Revisor Fiscal · conclusao.js — Estado da revisão, entrada no Bluesoft, limites e parecer.
// Módulo ES: exporta o que os outros usam; o código de inicialização está em iniciar(), chamado por main.js.
export function estadoRevisao(resultado) {
  const erros = resultado.erros ?? [];
  const alertas = [...new Set(resultado.alertas ?? [])];
  const feitos = new Set(resultado.alertas_confirmados ?? []);
  const decisoes = resultado.decisoes_alertas ?? {};
  const divergentes = alertas.filter(a => feitos.has(a) && decisoes[a] === "divergente");
  const pendentes = alertas.filter(a => !feitos.has(a));
  const anteriores = alertas.filter(a => feitos.has(a) &&
    (!decisoes[a] || decisoes[a] === "anterior"));
  if (resultado.status && resultado.status !== "revisada") {
    return {tipo: "fora-escopo", mensagem: resultado.mensagem || "Nota fora do escopo da revisão."};
  }
  if (erros.length || divergentes.length) {
    const partes = [erros.length && erros.length + " divergência(s) do motor",
      divergentes.length && divergentes.length + " divergência(s) confirmada(s) na conferência"].filter(Boolean);
    return {tipo: "divergente", mensagem: "Revisar antes da entrada: " + partes.join(" e ") + "."};
  }
  if (pendentes.length || anteriores.length) {
    return {tipo: "pendente", mensagem: "Conclusão pendente de comprovação: " + pendentes.length
      + (pendentes.length === 1 ? " alerta aguarda" : " alertas aguardam") + " decisão"
      + (anteriores.length ? " e " + anteriores.length + " conferência(s) antiga(s) estão sem decisão explícita." : ".")};
  }
  return {tipo: "sem-divergencias", mensagem: "Sem divergências nas verificações executadas."};
}

export function pendenciasPorItem(resultado) {
  const feitos = new Set(resultado.alertas_confirmados ?? []);
  const decisoes = resultado.decisoes_alertas ?? {};
  const porItem = new Map();
  const marcar = (numero, tipo) => {
    if (!porItem.has(numero)) porItem.set(numero, {erros: 0, pendentes: 0, divergentes: 0});
    porItem.get(numero)[tipo]++;
  };
  for (const erro of resultado.erros ?? []) {
    const n = /^Item (\d+):/.exec(erro)?.[1];
    if (n) marcar(Number(n), "erros");
  }
  for (const alerta of new Set(resultado.alertas ?? [])) {
    const n = /^Item (\d+):/.exec(alerta)?.[1];
    if (!n) continue;
    if (!feitos.has(alerta)) marcar(Number(n), "pendentes");
    else if (decisoes[alerta] === "divergente") marcar(Number(n), "divergentes");
  }
  return porItem;
}

export function selo(texto, tom) {
  const marca = document.createElement("span");
  marca.className = "selo";
  marca.dataset.tom = tom;
  marca.textContent = texto;
  return marca;
}

export function exibirEntrada(resultado) {
  exibirBluesoft(resultado);
  const orientacao = resultado.orientacao_entrada;
  el("orientacao-entrada").hidden = !orientacao;
  if (!orientacao) return;
  const estado = estadoRevisao(resultado);
  el("entrada-acao").textContent = estado.tipo === "divergente"
    ? "Resolva as divergências marcadas antes de concluir o recebimento."
    : estado.tipo === "pendente"
      ? "Os itens com alertas pendentes precisam de decisão antes de concluir o recebimento."
      : "Sem pendências nas verificações executadas. Confronte cada item com o pedido.";
  el("entrada-acao").dataset.tom = {divergente: "erro", pendente: "aviso"}[estado.tipo] ?? "ok";
  const regimes = {lucro_real: "Lucro Real", lucro_presumido: "Lucro Presumido", regime_normal: "Regime normal",
    simples_nacional: "Simples Nacional", mei: "MEI", a_confirmar: "regime a confirmar"};
  el("entrada-contexto").textContent = ["Finalidade: " + orientacao.rotulo_finalidade,
    "Loja: " + (regimes[orientacao.regime_destinatario] ?? "regime a confirmar"),
    "Operação " + orientacao.operacao].join(" · ");
  el("entrada-limites").textContent = orientacao.limites ?? "";
  unificarPorItem(resultado);
}

/** Bloco "Entrada no Bluesoft" de um item: CFOP de entrada, motivo, crédito e o que conferir no pedido. */
function blocoEntrada(orientacoes) {
  const bloco = document.createElement("section");
  bloco.className = "item-bloco item-entrada";
  const titulo = document.createElement("h4");
  titulo.textContent = "Entrada no Bluesoft";
  bloco.append(titulo);
  const vistos = new Set();
  for (const item of orientacoes) {
    const chave = JSON.stringify([item.cfop_entrada, item.motivo, item.credito, item.conferir]);
    if (vistos.has(chave)) continue;
    vistos.add(chave);
    const cfop = document.createElement("strong");
    cfop.className = "cfop-entrada";
    cfop.textContent = item.cfop_entrada ? "CFOP " + item.cfop_entrada : "CFOP a definir";
    const motivo = document.createElement("p");
    motivo.textContent = item.motivo;
    const credito = document.createElement("p");
    credito.className = "credito";
    credito.textContent = item.credito;
    const lista = document.createElement("ul");
    for (const texto of item.conferir) {
      const li = document.createElement("li");
      li.textContent = texto;
      lista.append(li);
    }
    const rotulo = document.createElement("p");
    rotulo.className = "hint";
    rotulo.textContent = "Conferir no pedido:";
    bloco.append(cfop, motivo, credito, rotulo, lista);
  }
  return bloco;
}

/**
 * Um lugar só por item: abaixo dos dados do XML em "Itens da NF-e" ficam a análise (fundamentos do parecer)
 * e a entrada no Bluesoft daquele item. O parecer e a seção de entrada guardam só o que vale para a nota inteira.
 * Idempotente: pode ser chamada de novo quando o parecer ou a orientação mudam.
 */
export function unificarPorItem(resultado) {
  const corpo = el("itens");
  for (const extra of corpo.querySelectorAll("tr.item-analise-linha")) extra.remove();
  const orientacao = new Map((resultado.orientacao_entrada?.itens ?? []).map(i => [String(i.numero), i]));
  const colunas = corpo.closest("table").tHead.rows[0].cells.length;
  let movidos = 0;
  for (const linha of [...corpo.rows]) {
    const numeros = (linha.dataset.numeros ?? "").split(" ").filter(Boolean);
    if (!numeros.length) continue;
    const analise = document.createElement("section");
    analise.className = "item-bloco item-parecer";
    const titulo = document.createElement("h4");
    titulo.textContent = "Análise";
    analise.append(titulo);
    for (const numero of numeros) {
      const secao = el("parecer").querySelector(`[data-item-parecer="${numero}"]`);
      if (!secao) continue;
      if (numeros.length === 1) secao.querySelector("h4")?.remove();
      analise.append(secao);
      movidos++;
    }
    const piores = [...analise.querySelectorAll("[data-pior]")].map(s => s.dataset.pior);
    if (piores.length) {
      const veredito = document.createElement("p");
      veredito.className = "item-veredito";
      const tom = piores.includes("divergente") ? "erro" : piores.includes("inconclusivo") ? "aviso"
        : piores.includes("interpretado") ? "interpretado" : "ok";
      veredito.dataset.tom = tom === "interpretado" ? "aviso" : tom;
      veredito.textContent = {erro: "Não lance até resolver a divergência abaixo.",
        aviso: "Lance só depois de conferir os pontos abaixo.",
        interpretado: "Pode lançar se concordar com a interpretação abaixo, conferindo com o pedido.",
        ok: "Pode lançar, conferindo com o pedido."}[tom];
      titulo.after(veredito);
    }
    if (analise.children.length === 1) {
      const vazio = document.createElement("p");
      vazio.className = "hint";
      vazio.textContent = resultado.parecer ? "O parecer não trouxe fundamentos para este item."
        : "A análise deste item aparece aqui quando o parecer ficar pronto.";
      analise.append(vazio);
    }
    const conteudo = document.createElement("div");
    conteudo.className = "item-analise";
    conteudo.append(analise);
    const entradas = numeros.map(n => orientacao.get(n)).filter(Boolean);
    if (entradas.length) conteudo.append(blocoEntrada(entradas));
    const extra = document.createElement("tr");
    extra.className = "item-analise-linha";
    extra.hidden = linha.hidden;
    const celula = document.createElement("td");
    celula.colSpan = colunas;
    celula.append(conteudo);
    extra.append(celula);
    linha.after(extra);
  }
  if (movidos) {
    const aviso = document.createElement("p");
    aviso.className = "hint parecer-por-item";
    aviso.textContent = "A análise de cada item está em “Itens da NF-e”, junto dos dados do XML e da entrada no Bluesoft.";
    el("parecer").append(aviso);
  }
  manterPapeisTabela(corpo.closest("table"));
}

export function exibirCobertura(resultado) {
  const avisos = avisosDaRevisao(resultado);
  el("secao-cobertura").hidden = !avisos.length;
  el("qtd-cobertura").textContent = avisos.length;
  el("lista-cobertura").replaceChildren(...avisos.map(texto => {
    const li = document.createElement("li");
    li.textContent = texto;
    return li;
  }));
}

export function exibirConclusao(resultado) {
  const lista = el("conclusao-itens");
  lista.replaceChildren();
  const erros = resultado.erros ?? [];
  const alertas = resultado.alertas ?? [];
  let pendentes = 0;
  function adicionar(texto) {
    const linha = document.createElement("li");
    linha.textContent = texto;
    lista.append(linha);
  }
  if (resultado.modo_analise === "real" || resultado.premissa_alimentacao_humana) adicionar("Premissa da revisão: os produtos alimentícios destinam-se à alimentação humana.");
  const aplicados = resultado.perfis_aplicados ?? {};
  const nomes = {regime: "regime da loja", finalidade: "finalidade da compra", cnae: "CNAE do fornecedor", atividade: "atividade do fornecedor"};
  for (const [papel, perfil] of Object.entries(aplicados)) {
    const campos = Object.keys(perfil).filter(c => c in nomes).map(c => nomes[c] + " (" + perfil[c] + ")");
    if (campos.length) adicionar("Reaproveitado da " + descreverPerfil(perfil) + ": " + campos.join(", ") + ". Confirme se continua válido.");
  }
  const presumidos = (resultado.itens ?? []).filter(item => item.premissa_art39).map(item => item.numero);
  if (presumidos.length) adicionar("Fornecedor declarado atacadista. Art. 39 adotado como tratamento esperado na triagem dos itens " + presumidos.join(", ") + ".");
  if (resultado.itens_art39_compativeis?.length) {
    adicionar("Art. 39 — triagem compatível com o benefício declarado e carga de 12% nos itens "
      + resultado.itens_art39_compativeis.join(", ") + ".");
  }
  const estado = estadoRevisao(resultado);
  const escopo = resultado.modo_analise === "demonstracao" ? "Demonstração. " : "";
  const rotuloSelo = {divergente: "Divergente", pendente: "Pendente", "sem-divergencias": "Conferido"}[estado.tipo] || "Pendente";
  const nota = el("conclusao-nota");
  nota.textContent = "";
  // O selo desenhado em CSS não é lido por leitor de tela; o estado também vai no texto.
  const aviso = document.createElement("span");
  aviso.className = "visually-hidden";
  aviso.textContent = "Veredito: " + rotuloSelo + ". ";
  nota.append(aviso, escopo + estado.mensagem);
  el("conclusao-nota").classList.remove("conclusao-divergente", "conclusao-pendente", "conclusao-ok");
  el("conclusao-nota").classList.add({
    divergente: "conclusao-divergente",
    pendente: "conclusao-pendente",
    "sem-divergencias": "conclusao-ok"
  }[estado.tipo] || "conclusao-pendente");
}

export function separarParecer(texto) {
  const itens = new Map();
  const gerais = [];
  let item = null;
  let bloco = null;
  for (const linha of texto.split(/\r?\n/).map(linha => linha.trim()).filter(Boolean)) {
    const cabecalho = /^(?:Item (\d+)|Nota)\s+[·—–]\s+(.+)$/.exec(linha);
    if (cabecalho) {
      const numero = cabecalho[1] == null ? null : String(Number(cabecalho[1]));
      if (!itens.has(numero)) itens.set(numero, {numero, descricao: "", blocos: []});
      item = itens.get(numero);
      const partes = cabecalho[2].split(/\s+[·—–]\s+/);
      if (partes.length > 1 && (/\([^()]+\)$/.test(partes[0]) || /^(erros|alertas)-\d+$/.test(partes[0]))) {
        bloco = {regra: partes.shift(), linhas: [partes.join(" · ")]};
        item.blocos.push(bloco);
      } else {
        item.descricao ||= cabecalho[2];
        bloco = null;
      }
      continue;
    }
    if (/^(Modelo de reserva \(|Reutilizado da revisão)/.test(linha)) {
      gerais.push(linha);
      item = null;
      bloco = null;
      continue;
    }
    if (!item) {
      gerais.push(linha);
      continue;
    }
    if (/\((?:verificado|divergente|inconclusivo|pendente[^()]*|fora do recorte|não aplicável|localizado|sem correspondência no recorte)\)$/i.test(linha)) {
      bloco = {regra: linha, linhas: []};
      item.blocos.push(bloco);
    } else {
      if (!bloco) {
        bloco = {regra: "", linhas: []};
        item.blocos.push(bloco);
      }
      bloco.linhas.push(linha);
    }
  }
  for (const grupo of itens.values()) {
    grupo.blocos = [...new Map(grupo.blocos.map(entrada => [JSON.stringify(entrada), entrada])).values()];
  }
  return {itens, gerais: [...new Set(gerais)]};
}

export function estadoFundamento({regra, linhas}) {
  const normalizar = texto => texto.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const titulo = normalizar(regra);
  const conclusao = normalizar(linhas.find(linha => linha.startsWith("Conclusão:")) ?? "")
    .replace(/^conclusao:\s*/, "");
  const certeza = linhas.find(linha => linha.startsWith("Certeza: "))?.slice(9);
  if (/^erros-\d+$|\((?:divergent[ea]|erro)\)$/.test(titulo) ||
      /^(?:divergencia\b|divergente\b|o motor identificou divergencia\b|decisao registrada pelo revisor: divergente\b)/.test(conclusao)) {
    return "divergente";
  }
  if (/\((?:fora do recorte|fora de cobertura|fora do escopo[^()]*|nao aplicavel)\)$/.test(titulo)) return "fora";
  // Interpretação sem fonte ou sem o dado que decide não é ponto conferido.
  if (certeza === "Interpretação sem fonte citada" || certeza === "Falta dado para concluir") return "inconclusivo";
  if (certeza === "Interpretação com fonte") return "interpretado";
  if (/\((?:inconclusiv[oa]|pendente[^()]*|alerta|sem correspondencia no recorte)\)$/.test(titulo) ||
      /^(?:inconclusiv[oa]\b|pendente\b|alerta registrado\b|[^.!?]*fiscal inconclusiv[oa]\b|nao (?:foi|e) possivel (?:concluir|confirmar|determinar)\b|nao ha elementos\b|a conferencia nao permite conclusao\b|dados insuficientes\b)/.test(conclusao) ||
      /^(?:alertas-\d+)$/.test(titulo) && !/^decisao registrada pelo revisor: correto\b/.test(conclusao)) {
    return "inconclusivo";
  }
  return "normal";
}

export function renderizarFundamento(fundamento, estado) {
  const bloco = document.createElement("div");
  bloco.className = "parecer-fundamento";
  bloco.dataset.situacao = estado;
  if (estado === "divergente" || estado === "inconclusivo") {
    const situacao = document.createElement("span");
    situacao.className = "parecer-situacao";
    situacao.textContent = estado === "divergente" ? "Divergência" : "Inconclusivo";
    bloco.append(situacao, " ");
  }
  if (fundamento.regra) {
    const regra = document.createElement("strong");
    regra.textContent = fundamento.regra;
    bloco.append(regra);
  }
  // Ordem de um parecer técnico: fato, regra, interpretação, conclusão e o que falta. A certeza vira selo.
  const ROTULOS = {"Evidência": "O que a nota mostra", "Critério": "Regra aplicada", "Interpretação": "Como a regra se aplica",
    "Conclusão": "Conclusão", "Para concluir": "Para concluir, falta"};
  for (const linha of fundamento.linhas) {
    const certeza = /^Certeza: (.*)$/.exec(linha);
    if (certeza) {
      const marca = document.createElement("span");
      marca.className = "parecer-certeza";
      marca.dataset.certeza = {"Comprovado pela nota": "comprovado", "Interpretação com fonte": "fundamentado",
        "Interpretação sem fonte citada": "interpretacao", "Falta dado para concluir": "falta_dado"}[certeza[1]] ?? "";
      marca.textContent = certeza[1];
      const regra = bloco.querySelector(":scope > strong");
      if (regra) regra.after(" ", marca);
      else bloco.prepend(marca);
      continue;
    }
    const p = document.createElement("p");
    const campo = /^(Evidência|Critério|Interpretação|Conclusão|Para concluir): (.*)$/.exec(linha);
    if (!campo) p.className = "parecer-origem-fonte";
    if (campo) {
      const rotulo = document.createElement("strong");
      rotulo.textContent = ROTULOS[campo[1]] + ": ";
      p.className = {"Conclusão": "parecer-conclusao", "Para concluir": "parecer-falta", "Interpretação": "parecer-interpretacao"}[campo[1]] ?? "";
      p.append(rotulo, campo[2]);
    } else p.textContent = "Fonte: " + linha.replace(/\.$/, "");
    bloco.append(p);
  }
  return bloco;
}

export function exibirParecer(resultado) {
  const parametros = resultado.parametros_parecer;
  el("premissas-parecer").hidden = !parametros?.conteudo;
  el("versao-premissas").textContent = parametros?.sha256 ? "Versão SHA-256: " + parametros.sha256 : "";
  el("conteudo-premissas").textContent = parametros?.conteudo ?? "";
  const relatorio = el("parecer");
  relatorio.replaceChildren();
  relatorio.classList.remove("parecer-consistente", "parecer-inconsistente", "parecer-desatualizado");
  const desatualizado = resultado.estado_validacao_parecer === "desatualizado";
  const valido = Boolean(resultado.parecer) && resultado.estado_validacao_parecer === "consistente";
  relatorio.classList.add(desatualizado ? "parecer-desatualizado"
    : valido ? "parecer-consistente" : "parecer-inconsistente");
  const estadoParecer = document.createElement("p");
  estadoParecer.className = "estado-validacao-parecer";
  estadoParecer.setAttribute("role", "status");
  estadoParecer.textContent = desatualizado
    ? "As conferências mudaram depois deste parecer. Gere novamente para atualizar a análise."
    : valido
      ? "Parecer validado quanto à consistência dos dados e referências."
      : resultado.estado_validacao_parecer === "inconsistente"
        ? "Parecer inconsistente. Confira os apontamentos antes de usar esta análise."
        : resultado.aviso_parecer || (resultado.parecer
          ? "Estado de validação deste parecer indisponível."
          : "Parecer ainda não gerado e validado.");
  relatorio.append(estadoParecer);
  const itens = new Map((resultado.itens ?? []).map(item => [String(item.numero), item]));
  const parecer = separarParecer(resultado.parecer ?? "");
  for (const linha of parecer.gerais) {
    if (linha === estadoParecer.textContent) continue;
    const p = document.createElement("p");
    p.textContent = linha;
    relatorio.append(p);
  }
  for (const {numero, descricao, blocos} of parecer.itens.values()) {
    const secao = document.createElement("section");
    const titulo = document.createElement("h4");
    if (numero === null) titulo.textContent = "Conferências da nota";
    else {
      secao.dataset.itemParecer = numero;
      titulo.textContent = ["Item " + numero, itens.get(numero)?.descricao || descricao].filter(Boolean).join(" — ");
    }
    secao.append(titulo);
    const outras = document.createElement("details");
    outras.className = "parecer-outras-conferencias";
    const resumo = document.createElement("summary");
    outras.append(resumo);
    let restantes = 0;
    const classificados = blocos.map(bloco => ({bloco, estado: estadoFundamento(bloco)}));
    const prioridade = {divergente: 0, inconclusivo: 1, interpretado: 2, normal: 3, fora: 4};
    classificados.sort((a, b) => prioridade[a.estado] - prioridade[b.estado]);
    secao.dataset.pior = classificados[0]?.estado ?? "normal";
    for (const {bloco, estado} of classificados) {
      const elemento = renderizarFundamento(bloco, estado);
      if (estado === "divergente" || estado === "inconclusivo" || estado === "interpretado") secao.append(elemento);
      else {
        outras.append(elemento);
        restantes++;
      }
    }
    if (restantes) {
      resumo.textContent = "Conferido sem pendência (" + restantes + ")";
      outras.open = restantes === classificados.length;
      secao.append(outras);
    }
    relatorio.append(secao);
  }
  unificarPorItem(resultado);
}

// Memória de cálculo montada pelo motor (revisor_fiscal/memoria_calculo.py).
export const TOM_ESTADO = {confere: "ok", diverge: "erro", inconclusivo: "aviso"};

export function tabelaPassos(passos) {
  const tabela = document.createElement("table");
  tabela.className = "memoria";
  tabela.innerHTML = "<thead><tr><th scope='col'>Conta</th><th scope='col'>Cálculo com os valores do XML</th>" +
    "<th scope='col'>XML</th><th scope='col'>Calculado</th><th scope='col'>Diferença</th><th scope='col'>Resultado</th></tr></thead>";
  const corpo = document.createElement("tbody");
  for (const passo of passos) {
    const linha = corpo.insertRow();
    linha.dataset.estado = passo.estado;
    const titulo = linha.insertCell();
    const fonte = document.createElement("a");
    fonte.href = passo.fonte;
    fonte.target = "_blank";
    fonte.rel = "noopener noreferrer";
    fonte.textContent = passo.titulo;
    titulo.append(fonte);
    const formula = linha.insertCell();
    formula.className = "formula";
    formula.textContent = passo.formula;
    if (passo.observacao) {
      const obs = document.createElement("small");
      obs.textContent = passo.observacao;
      formula.append(obs);
    }
    for (const campo of ["xml", "calculado", "diferenca"]) {
      const celula = linha.insertCell();
      celula.className = "valor";
      celula.textContent = passo[campo] ?? "—";
      if (campo === "diferenca" && passo.tolerancia) {
        // Visível (não só no title): o limite explica por que a diferença conferiu ou divergiu.
        const limite = document.createElement("small");
        limite.textContent = "limite " + passo.tolerancia;
        celula.append(limite);
      }
    }
    linha.insertCell().append(selo(passo.estado, TOM_ESTADO[passo.estado] ?? "aviso"));
    const rotulos = ["Conta", "Cálculo", "XML", "Calculado", "Diferença", "Resultado"];
    [...linha.cells].forEach((celula, i) => { celula.dataset.rotulo = rotulos[i]; });
  }
  tabela.append(corpo);
  manterPapeisTabela(tabela);
  return tabela;
}

export function blocoMemoria(id, titulo, passos) {
  const bloco = document.createElement("details");
  bloco.className = "memoria-bloco";
  bloco.id = id;
  const resumo = document.createElement("summary");
  const nome = document.createElement("strong");
  nome.textContent = titulo;
  const selos = document.createElement("span");
  selos.className = "selos";
  for (const estado of ["diverge", "inconclusivo", "confere"]) {
    const total = passos.filter(p => p.estado === estado).length;
    const plural = {confere: "conferem", diverge: "divergem", inconclusivo: "inconclusivas"}[estado];
    if (total) selos.append(selo(total + " " + (total > 1 ? plural : estado), TOM_ESTADO[estado]));
  }
  resumo.append(nome, selos);
  bloco.open = passos.some(p => p.estado !== "confere");
  bloco.append(resumo, tabelaPassos(passos));
  return bloco;
}

export function exibirMemoria(resultado) {
  const memoria = resultado.memoria_calculo;
  el("secao-memoria").hidden = !memoria;
  if (!memoria) return;
  const resumo = memoria.resumo ?? {};
  el("memoria-resumo").textContent = ["confere", "diverge", "inconclusivo"].filter(e => resumo[e])
    .map(e => resumo[e] + " " + (e === "confere" ? "conferem" : e === "diverge" ? "divergem" : "inconclusivas")).join(" · ");
  const conteudo = document.createDocumentFragment();
  if (memoria.nota?.length) conteudo.append(blocoMemoria("memoria-nota", "Totais da nota", memoria.nota));
  for (const item of memoria.itens ?? []) {
    conteudo.append(blocoMemoria("memoria-item-" + item.numero, "Item " + item.numero + " · " + (item.descricao ?? ""), item.passos));
  }
  el("memoria-conteudo").replaceChildren(conteudo);
  aplicarFiltroMemoria();
}

export function aplicarFiltroMemoria() {
  const somente = el("memoria-so-divergencias").checked;
  for (const bloco of el("memoria-conteudo").querySelectorAll(".memoria-bloco")) {
    let visiveis = 0;
    for (const linha of bloco.querySelectorAll("tbody tr")) {
      linha.hidden = somente && linha.dataset.estado === "confere";
      if (!linha.hidden) visiveis++;
    }
    bloco.hidden = !visiveis;
    if (somente && visiveis) bloco.open = true;
  }
}
/* (movido para iniciar) */

// Planilha da entrada: uma linha por item, para conferir o pedido no ERP (Excel pt-BR: ";" e vírgula decimal).
export function csvEntrada(resultado) {
  const orientacao = resultado.orientacao_entrada;
  const pendencias = pendenciasPorItem(resultado);
  const numero = valor => valor == null || valor === "" ? "" : String(valor).replace(".", ",");
  const cabecalho = ["Item", "Descrição", "NCM", "CFOP fornecedor", "CST/CSOSN", "cBenef", "Quantidade", "Unidade",
    "Valor produto", "Base ICMS", "Alíquota ICMS", "ICMS", "Carga efetiva %", "ICMS-ST", "CFOP entrada",
    "Crédito", "Pedido", "Item pedido", "Divergências", "Alertas pendentes"];
  const linhas = resultado.itens.map(item => {
    const entrada = orientacao?.itens.find(e => e.numero === item.numero) ?? {};
    const p = pendencias.get(item.numero) ?? {erros: 0, pendentes: 0, divergentes: 0};
    return [item.numero, item.descricao, item.ncm, item.cfop, item.cst ?? item.csosn, item.cbenef, numero(item.q_com),
      item.u_com, numero(item.v_prod), numero(item.base_icms), numero(item.aliquota), numero(item.valor_icms),
      numero(item.carga_efetiva_xml ?? item.carga_nominal_xml), numero(item.icms_st), entrada.cfop_entrada ?? "a definir",
      entrada.credito ?? "", item.pedido, item.item_pedido, p.erros + p.divergentes, p.pendentes];
  });
  const celula = valor => {
    const texto = String(valor ?? "");
    return /[";\n\r]|^[\t=+\-@]/.test(texto) ? '"' + texto.replace(/^([\t=+\-@])/, "'$1").replace(/"/g, '""') + '"' : texto;
  };
  return "\ufeff" + [cabecalho, ...linhas].map(l => l.map(celula).join(";")).join("\r\n") + "\r\n";
}

/* (movido para iniciar) */


export function iniciar() {
  el("memoria-so-divergencias").addEventListener("change", aplicarFiltroMemoria);
  el("baixar-entrada").addEventListener("click", () => {
    const resultado = estadoPainel.resultado;
    if (!resultado?.itens) return;
    const blob = new Blob([csvEntrada(resultado)], {type: "text/csv;charset=utf-8"});
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "entrada-nf-" + (resultado.documento?.numero ?? resultado.id_historico ?? "revisao") + ".csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
}
