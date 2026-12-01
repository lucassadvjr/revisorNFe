// Painel do Revisor Fiscal · base.js — Utilidades, configuração de IA e nova tentativa do parecer.
// Scripts clássicos carregados em ordem (defer) e compartilhando o escopo global; ver index.html.
const el = (id) => document.getElementById(id);
const ampliarRelatorio = el("ampliar-relatorio");
ampliarRelatorio.addEventListener("click", () => {
  const ampliado = document.querySelector(".workbench").classList.toggle("leitura-ampliada");
  ampliarRelatorio.setAttribute("aria-pressed", String(ampliado));
  ampliarRelatorio.textContent = ampliado ? "Mostrar formulário" : "Ampliar relatório";
  ampliarRelatorio.scrollIntoView({block: "nearest"});
});
const arquivo = el("arquivo");
const nomeArquivo = el("nome-arquivo");
const estado = el("estado");
const erro = el("erro");
const baixar = el("baixar");
const buscaItens = el("busca-itens");
const camposItem = ["numero", "descricao", "ncm", "cest", "cst", "csosn", "cbenef", "cfop"];
const linhasItens = new Map();
let resultadoAtual = null;
let operacao = 0;
let nomeRevisao = "";
const tentarParecer = el("tentar-parecer");
const provedorIA = el("provedor-ia");
const modeloIA = el("modelo-ia");
const chaveIA = el("chave-ia");
const portaIA = el("porta-ia");
const estadoIA = el("estado-ia");
let geminiPadrao = "";

function camposIA() {
  el("campo-lembrar").hidden = provedorIA.value !== "gemini";
  el("campo-modelo-ia").hidden = provedorIA.value === "simulado";
  el("campo-chave-ia").hidden = provedorIA.value !== "gemini";
  el("campo-porta-ia").hidden = provedorIA.value !== "ollama";
  portaIA.disabled = provedorIA.value !== "ollama";
  modeloIA.placeholder = provedorIA.value === "gemini" ? geminiPadrao : provedorIA.value === "freellm" ? "auto" : "Ex.: qwen3.5:4b";
}

function mostrarConfiguracao(config) {
  provedorIA.value = config.provedor;
  modeloIA.value = config.modelo;
  portaIA.value = config.porta;
  geminiPadrao = config.gemini_padrao;
  camposIA();
}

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

async function carregarConfiguracao() {
  try {
    const resposta = await fetch("/api/configuracao-ia");
    if (!resposta.ok) throw new Error();
    mostrarConfiguracao(await resposta.json());
  } catch {
    estadoIA.textContent = "Não foi possível consultar a configuração atual.";
  }
}

tentarParecer.addEventListener("click", async () => {
  const id = resultadoAtual?.id_historico;
  if (!id) return;
  const atual = operacao;
  const nome = nomeRevisao;
  tentarParecer.disabled = true;
  el("tentativa-estado").textContent = "Gerando parecer…";
  try {
    const resposta = await fetch("/api/historico/" + id + "/parecer", {method: "POST"});
    const dados = await resposta.json();
    if (atual !== operacao) return;
    if (!resposta.ok) throw new Error(dados.mensagem);
    exibirResultado(dados, nome);
    if (!dados.fila_ia && !dados.aviso_parecer) el("tentativa-estado").textContent = "Parecer atualizado no histórico.";
  } catch (falha) {
    if (atual === operacao) el("tentativa-estado").textContent = falha.message;
  } finally {
    if (atual === operacao) tentarParecer.disabled = false;
  }
});

carregarConfiguracao();
const historicoEstado = el("historico-estado");
const historicoLista = el("historico-lista");
