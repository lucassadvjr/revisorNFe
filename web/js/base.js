import {exibirResultado} from "./itens.js";

// Painel do Revisor Fiscal · base.js — Utilidades, configuração de IA e nova tentativa do parecer.
// Módulo ES: cada arquivo exporta o que os outros usam e o código de inicialização fica em iniciar(); ver main.js.
export function el(id) { return document.getElementById(id); }

// Em telas estreitas as tabelas viram blocos (display: block). Alguns leitores de tela
// descartam a semântica nesse caso; papéis explícitos mantêm tabela, linhas e células.
const PAPEL_TABELA = {TABLE: "table", THEAD: "rowgroup", TBODY: "rowgroup", TFOOT: "rowgroup", TR: "row", TH: "columnheader", TD: "cell"};
export function manterPapeisTabela(tabela) {
  for (const no of [tabela, ...tabela.querySelectorAll("table, thead, tbody, tfoot, tr, th, td")]) {
    let papel = PAPEL_TABELA[no.tagName];
    if (no.tagName === "TH" && no.getAttribute("scope") === "row") papel = "rowheader";
    if (papel && !no.hasAttribute("role")) no.setAttribute("role", papel);
  }
}
/** Liga ou desliga um scanner (documento sendo lido). fracao em 0–1; null = progresso indeterminado. */
export function mostrarScanner(id, ligado, mensagem = "", fracao = null) {
  const caixa = el(id);
  caixa.hidden = !ligado;
  if (!ligado) return;
  caixa.querySelector(".scanner-texto").textContent = mensagem;
  const barra = caixa.querySelector(".scanner-progresso");
  barra.classList.toggle("indeterminado", fracao === null);
  if (fracao === null) barra.style.removeProperty("--p");
  else barra.style.setProperty("--p", Math.round(Math.min(1, Math.max(0, fracao)) * 100) + "%");
}
// Estado único do painel, compartilhado pelos scripts de web/js (carregados em ordem).
// operacao: contador que invalida respostas de requisições superadas por uma ação mais nova.
export const estadoPainel = {
  resultado: null, operacao: 0, nome: "", geminiPadrao: "",
  consultaCadastro: Promise.resolve(), cnpjEmitente: "", xmlColado: null, temporizadorFila: undefined,
};
export const ampliarRelatorio = el("ampliar-relatorio");
/* (movido para iniciar) */
export const arquivo = el("arquivo");
export const nomeArquivo = el("nome-arquivo");
export const estado = el("estado");
export const erro = el("erro");
export const baixar = el("baixar");
export const buscaItens = el("busca-itens");
export const camposItem = ["numero", "descricao", "ncm", "cest", "cst", "csosn", "cbenef", "cfop"];
export const linhasItens = new Map();
export const tentarParecer = el("tentar-parecer");
export const provedorIA = el("provedor-ia");
export const modeloIA = el("modelo-ia");
export const chaveIA = el("chave-ia");
export const portaIA = el("porta-ia");
export const estadoIA = el("estado-ia");

export function camposIA() {
  el("campo-lembrar").hidden = provedorIA.value !== "gemini";
  el("campo-modelo-ia").hidden = provedorIA.value === "simulado";
  const comChave = provedorIA.value === "gemini" || provedorIA.value === "freellm";
  el("campo-chave-ia").hidden = !comChave;
  el("rotulo-chave-ia").textContent = provedorIA.value === "freellm" ? "Chave do FreeLLMAPI" : "Chave da API Gemini";
  el("dica-chave-ia").textContent = provedorIA.value === "freellm"
    ? "Fica só na memória do painel até você fechá-lo (não é gravada em arquivo). Deixe em branco para usar FREELLM_API_KEY. A chave é gerada no seu FreeLLMAPI; se perdeu, crie outra lá."
    : "O Gemini recebe as descrições dos produtos e os dados fiscais usados no parecer.";
  el("campo-porta-ia").hidden = provedorIA.value !== "ollama";
  portaIA.disabled = provedorIA.value !== "ollama";
  modeloIA.placeholder = provedorIA.value === "gemini" ? estadoPainel.geminiPadrao : provedorIA.value === "freellm" ? "auto" : "Ex.: qwen3.5:4b";
}

export function mostrarConfiguracao(config) {
  provedorIA.value = config.provedor;
  modeloIA.value = config.modelo;
  portaIA.value = config.porta;
  estadoPainel.geminiPadrao = config.gemini_padrao;
  camposIA();
}

/* (movido para iniciar) */

/* (movido para iniciar) */

/* (movido para iniciar) */

export async function carregarConfiguracao() {
  try {
    const resposta = await fetch("/api/configuracao-ia");
    if (!resposta.ok) throw new Error();
    mostrarConfiguracao(await resposta.json());
  } catch {
    estadoIA.textContent = "Não foi possível consultar a configuração atual.";
  }
}

/* (movido para iniciar) */

/* (movido para iniciar) */
export const historicoEstado = el("historico-estado");
export const historicoLista = el("historico-lista");


export function iniciar() {
  ampliarRelatorio.addEventListener("click", () => {
    const ampliado = document.querySelector(".workbench").classList.toggle("leitura-ampliada");
    ampliarRelatorio.setAttribute("aria-pressed", String(ampliado));
    ampliarRelatorio.textContent = ampliado ? "Mostrar formulário" : "Ampliar relatório";
    ampliarRelatorio.scrollIntoView({block: "nearest"});
  });
  provedorIA.addEventListener("change", () => {
    modeloIA.value = "";
    chaveIA.value = "";
    camposIA();
  });
  el("form-ia").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const botao = el("salvar-ia");
    botao.disabled = true;
    try {
      const resposta = await fetch("/api/configuracao-ia", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({
          provedor: provedorIA.value, modelo: modeloIA.value,
          chave: chaveIA.value, lembrar: el("lembrar-chave").checked, porta: Number(portaIA.value),
        }),
      });
      const dados = await resposta.json();
      if (!resposta.ok) throw new Error(dados.mensagem);
      el("lembrar-chave").checked = false;
      chaveIA.value = "";
      mostrarConfiguracao(dados);
      estadoIA.textContent = dados.provedor === "gemini"
        ? "Configuração aplicada. A autenticação será verificada ao gerar o parecer."
        : "Configuração aplicada.";
    } catch (falha) {
      estadoIA.textContent = falha instanceof TypeError ? "Painel indisponível." : falha.message;
    } finally {
      botao.disabled = false;
    }
  });
  el("testar-ia").addEventListener("click", async () => {
    const botao = el("testar-ia");
    botao.disabled = true;
    estadoIA.textContent = "Aguardando a resposta do modelo aplicado…";
    try {
      const resposta = await fetch("/api/testar-ia", {method: "POST"});
      const dados = await resposta.json();
      estadoIA.textContent = dados.mensagem;
    } catch {
      estadoIA.textContent = "Falha de comunicação com o painel durante o teste.";
    } finally {
      botao.disabled = false;
    }
  });
  tentarParecer.addEventListener("click", async () => {
    const id = estadoPainel.resultado?.id_historico;
    if (!id) return;
    const atual = estadoPainel.operacao;
    const nome = estadoPainel.nome;
    tentarParecer.disabled = true;
    el("tentativa-estado").textContent = "Gerando parecer…";
    mostrarScanner("parecer-scanner", true, "Gerando o parecer com a IA configurada…");
    try {
      const resposta = await fetch("/api/historico/" + id + "/parecer", {method: "POST"});
      const dados = await resposta.json();
      if (atual !== estadoPainel.operacao) return;
      if (!resposta.ok) throw new Error(dados.mensagem);
      exibirResultado(dados, nome);
      if (!["pendente", "executando", "aguardando"].includes(dados.fila_ia?.estado)) mostrarScanner("parecer-scanner", false);
      if (!dados.fila_ia && !dados.aviso_parecer) el("tentativa-estado").textContent = "Parecer atualizado no histórico.";
    } catch (falha) {
      mostrarScanner("parecer-scanner", false);
      if (atual === estadoPainel.operacao) el("tentativa-estado").textContent = falha.message;
    } finally {
      if (atual === estadoPainel.operacao) tentarParecer.disabled = false;
    }
  });
  carregarConfiguracao();
}
