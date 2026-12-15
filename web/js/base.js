// Painel do Revisor Fiscal · base.js — Utilidades, configuração de IA e nova tentativa do parecer.
// Scripts clássicos carregados em ordem (defer) e compartilhando o escopo global; ver index.html.
const el = (id) => document.getElementById(id);
// Estado único do painel, compartilhado pelos scripts de web/js (carregados em ordem).
// operacao: contador que invalida respostas de requisições superadas por uma ação mais nova.
const estadoPainel = {
  resultado: null, operacao: 0, nome: "", geminiPadrao: "",
  consultaCadastro: Promise.resolve(), cnpjEmitente: "", xmlColado: null, temporizadorFila: undefined,
};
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
const camposItem = ["numero", "descricao", "ncm", "cest", "cst", "cfop", "cbenef"];
const linhasItens = new Map();
const tentarParecer = el("tentar-parecer");
const provedorIA = el("provedor-ia");
const modeloIA = el("modelo-ia");
const chaveIA = el("chave-ia");
const portaIA = el("porta-ia");
const estadoIA = el("estado-ia");
const autorizarEnvioExterno = el("autorizar-envio-externo");

async function lerRespostaPainel(resposta) {
  try {
    const dados = await resposta.json();
    if (dados && typeof dados === "object" && !Array.isArray(dados)) return dados;
  } catch {
    // Proxies e servidores indisponíveis podem devolver HTML ou uma resposta vazia.
  }
  const mensagem = resposta.status === 502 || resposta.status === 503 || resposta.status === 504
    ? "O serviço está temporariamente indisponível. Aguarde alguns instantes e tente novamente."
    : "O painel recebeu uma resposta inesperada. Atualize a página e tente novamente.";
  throw new Error(mensagem);
}

function mensagemFalhaPainel(falha) {
  if (falha instanceof TypeError) {
    return "Não foi possível conectar ao revisor. Verifique sua conexão. Se estiver usando a versão local, mantenha o servidor aberto e tente novamente.";
  }
  return falha.message || "Ocorreu uma falha inesperada. Tente novamente em instantes.";
}

function camposIA() {
  const externo = !["simulado", "ollama"].includes(provedorIA.value);
  el("campo-envio-externo").hidden = !externo;
  autorizarEnvioExterno.disabled = !externo;
  autorizarEnvioExterno.required = externo;
  el("campo-lembrar").hidden = provedorIA.value !== "gemini";
  el("campo-modelo-ia").hidden = provedorIA.value === "simulado";
  el("campo-chave-ia").hidden = !["gemini", "eazydata", "openrouter", "nvidia"].includes(provedorIA.value);
  el("rotulo-chave-ia").textContent = provedorIA.value === "eazydata" ? "Chave da EazyData" : provedorIA.value === "openrouter" ? "Chave da API OpenRouter" : provedorIA.value === "nvidia" ? "Chave da API NVIDIA (nvapi-…)" : "Chave da API Gemini";
  el("campo-porta-ia").hidden = provedorIA.value !== "ollama";
  portaIA.disabled = provedorIA.value !== "ollama";
  modeloIA.placeholder = provedorIA.value === "gemini" ? estadoPainel.geminiPadrao : provedorIA.value === "eazydata" ? "deepseek-v4-1-flash" : provedorIA.value === "openrouter" ? "deepseek/deepseek-chat-v3-0324" : provedorIA.value === "nvidia" ? "qwen/qwen4-35b-a3b" : provedorIA.value === "freellm" ? "auto" : "Ex.: qwen3.5:4b";
}

function mostrarConfiguracao(config) {
  // Aviso fixo no topo enquanto não houver provedor real: sem chave, o parecer é só demonstração.
  el("aviso-chave-ia").hidden = Boolean(config.provedor) && config.provedor !== "simulado";
  provedorIA.value = config.provedor;
  modeloIA.value = config.modelo;
  portaIA.value = config.porta;
  estadoPainel.geminiPadrao = config.gemini_padrao;
  autorizarEnvioExterno.checked = false;
  const reserva = el("estado-ia-reserva");
  reserva.hidden = !config.provedor_reserva;
  reserva.textContent = config.provedor_reserva ? "Provedor de reserva ativo: " + config.provedor_reserva : "";
  camposIA();
}

provedorIA.addEventListener("change", () => {
  modeloIA.value = "";
  chaveIA.value = "";
  autorizarEnvioExterno.checked = false;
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
        autorizar_envio_externo: autorizarEnvioExterno.checked,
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

function mostrarQdrant(dados) {
  const origem = {ambiente: "variáveis de ambiente", perfil: "perfil Windows"}[dados.origem];
  const copia = dados.versao_local
    ? `Cópia local: ${dados.versao_local}, ${dados.trechos_locais} trechos.`
    : "Sem cópia local ainda.";
  el("estado-qdrant").textContent = dados.configurado
    ? `Configurado (${origem}): ${dados.url}. ${copia}`
    : "Não configurado: o parecer usa só a base legal local.";
  if (dados.url) el("url-qdrant").value = dados.url;
}

async function carregarQdrant() {
  try {
    const resposta = await fetch("/api/configuracao-qdrant");
    if (!resposta.ok) throw new Error();
    mostrarQdrant(await resposta.json());
  } catch {
    el("estado-qdrant").textContent = "Não foi possível consultar a base de legislação.";
  }
}

el("form-qdrant").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const botao = el("salvar-qdrant");
  botao.disabled = true;
  el("estado-qdrant").textContent = "Testando a conexão com o Qdrant…";
  try {
    const resposta = await fetch("/api/configuracao-qdrant", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({url: el("url-qdrant").value, chave: el("chave-qdrant").value}),
    });
    const dados = await resposta.json();
    if (!resposta.ok) throw new Error(dados.mensagem);
    el("chave-qdrant").value = "";
    mostrarQdrant(dados);
    el("estado-qdrant").textContent += ` Versão publicada: ${dados.versao_remota}; a cópia local é atualizada em segundo plano.`;
  } catch (falha) {
    el("estado-qdrant").textContent = falha instanceof TypeError ? "Painel indisponível." : falha.message;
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
  const id = estadoPainel.resultado?.id_historico;
  if (!id) return;
  const atual = estadoPainel.operacao;
  const nome = estadoPainel.nome;
  tentarParecer.disabled = true;
  el("tentativa-estado").textContent = "Gerando parecer…";
  try {
    const resposta = await fetch("/api/historico/" + id + "/parecer", {method: "POST"});
    const dados = await lerRespostaPainel(resposta);
    if (atual !== estadoPainel.operacao) return;
    if (!resposta.ok) throw new Error(dados.mensagem || "Não foi possível gerar o parecer.");
    exibirResultado(dados, nome);
    if (!dados.fila_ia && !dados.aviso_parecer) el("tentativa-estado").textContent = "Parecer atualizado no histórico.";
  } catch (falha) {
    if (atual === estadoPainel.operacao) {
      el("tentativa-estado").textContent = mensagemFalhaPainel(falha) +
        " A revisão do XML continua disponível.";
    }
  } finally {
    if (atual === estadoPainel.operacao) tentarParecer.disabled = false;
  }
});

carregarConfiguracao();
carregarQdrant();
const historicoEstado = el("historico-estado");
const historicoLista = el("historico-lista");

// Parâmetros do parecer: instruções do revisor, pesquisa web e domínios oficiais.
let leisPadrao = [];
el("restaurar-leis").addEventListener("click", () => { el("leis-fundamentacao").value = leisPadrao.join("\n"); });

async function carregarParametros() {
  try {
    const resposta = await fetch("/api/parametros-parecer");
    if (!resposta.ok) return;
    preencherParametros(await resposta.json());
  } catch { /* o painel funciona sem os parâmetros */ }
}

function preencherParametros(dados) {
  el("instrucoes-revisor").value = dados.instrucoes ?? "";
  el("contador-instrucoes").textContent = el("instrucoes-revisor").value.length;
  el("pesquisa-web").checked = Boolean(dados.pesquisa_web);
  el("ia-decide-pendencias").checked = Boolean(dados.ia_decide_pendencias);
  el("leis-fundamentacao").value = (dados.leis ?? []).join("\n");
  leisPadrao = dados.padrao_leis ?? leisPadrao;
  el("dominios-oficiais").value = (dados.dominios_oficiais ?? dados.padrao_dominios ?? []).join("\n");
  el("pesquisa-disponibilidade").textContent = dados.pesquisa_disponivel
    ? "Disponível com o Gemini configurado. Até 4 pesquisas por parecer; o resumo da busca é marcado como gerado por IA."
    : "Requer o Gemini configurado (FreeLLMAPI e Ollama não fazem pesquisa web). A opção fica salva para quando ele estiver ativo.";
  if (dados.atualizado_em) el("status-parametros").textContent = "Última alteração: " + new Date(dados.atualizado_em).toLocaleString("pt-BR");
}

el("instrucoes-revisor").addEventListener("input", () => {
  el("contador-instrucoes").textContent = el("instrucoes-revisor").value.length;
});

el("form-parametros").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const corpo = {
    instrucoes: el("instrucoes-revisor").value,
    pesquisa_web: el("pesquisa-web").checked,
    ia_decide_pendencias: el("ia-decide-pendencias").checked,
    leis: el("leis-fundamentacao").value.split("\n").map(l => l.trim()).filter(Boolean),
    dominios_oficiais: el("dominios-oficiais").value.split(/\s+/).map(d => d.trim()).filter(Boolean),
  };
  el("status-parametros").textContent = "Salvando…";
  try {
    const resposta = await fetch("/api/parametros-parecer", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(corpo)});
    const dados = await resposta.json();
    if (!resposta.ok) throw new Error(dados.mensagem);
    preencherParametros(dados);
    el("status-parametros").textContent = dados.mensagem;
  } catch (falha) {
    el("status-parametros").textContent = falha.message || "Não foi possível salvar os parâmetros.";
  }
});

carregarParametros();

// Tabela fiscal da loja (revisor_fiscal/tabela_loja.py)
let modeloTabelaLoja = "";

function mostrarTabelaLoja(tabela) {
  el("resumo-tabela-loja").textContent = tabela
    ? `Em uso: ${tabela.linhas} linhas (${tabela.ncm} NCM, ${tabela.cest} CEST; ${tabela.com_st} na ST, ${tabela.com_iva} com IVA-ST). `
      + `Fonte: ${tabela.fonte}. Importada em ${tabela.importado_em.replace("T", " ")}. SHA-256 ${tabela.sha256.slice(0, 12)}…`
    : "Nenhuma tabela importada: o DIFAL e o art. 426-A usam a alíquota interna presumida de 18%.";
  el("remover-tabela-loja").hidden = !tabela;
}

async function carregarTabelaLoja() {
  try {
    const resposta = await fetch("/api/tabela-loja");
    const dados = await resposta.json();
    modeloTabelaLoja = dados.modelo;
    mostrarTabelaLoja(dados.tabela);
  } catch { el("resumo-tabela-loja").textContent = "Não foi possível consultar a tabela da loja."; }
}

async function enviarTabelaLoja(corpo) {
  const status = el("status-tabela-loja");
  status.textContent = "Enviando…";
  try {
    const resposta = await fetch("/api/tabela-loja", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(corpo)});
    const dados = await resposta.json();
    status.textContent = dados.mensagem;
    if (resposta.ok) mostrarTabelaLoja(dados.tabela);
  } catch { status.textContent = "Falha ao enviar a tabela."; }
}

el("form-tabela-loja").addEventListener("submit", async evento => {
  evento.preventDefault();
  const arquivo = el("arquivo-tabela-loja").files[0];
  if (!arquivo) { el("status-tabela-loja").textContent = "Selecione o CSV."; return; }
  enviarTabelaLoja({fonte: el("fonte-tabela-loja").value, csv: await arquivo.text()});
});
el("remover-tabela-loja").addEventListener("click", () => enviarTabelaLoja({remover: true}));
el("modelo-tabela-loja").addEventListener("click", () => {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([modeloTabelaLoja], {type: "text/csv;charset=utf-8"}));
  link.download = "modelo-tabela-fiscal-loja.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
});
carregarTabelaLoja();

el("ir-configuracao-ia").addEventListener("click", () => { el("configuracao-ia").open = true; });
