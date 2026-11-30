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

async function abrirRevisao(registro) {
  if (el("revisar").disabled) return;
  const atual = ++operacao;
  historicoEstado.textContent = "Abrindo revisão…";
  try {
    const resposta = await fetch("/api/historico/" + registro.id);
    if (!resposta.ok) throw new Error();
    const dados = await resposta.json();
    if (atual !== operacao) return;
    historicoEstado.textContent = "";
    erro.hidden = true;
    el("vazio").hidden = true;
    exibirResultado(dados, "Revisão " + registro.id);
    estado.scrollIntoView({block: "center"});
  } catch {
    if (atual === operacao) historicoEstado.textContent = "Não foi possível abrir a revisão.";
  }
}

async function carregarHistorico() {
  try {
    const resposta = await fetch("/api/historico");
    if (!resposta.ok) throw new Error();
    const {revisoes} = await resposta.json();
    historicoLista.replaceChildren();
    historicoEstado.textContent = revisoes.length ? "" : "Nenhuma revisão salva.";
    for (const registro of revisoes) {
      const item = document.createElement("li");
      const botao = document.createElement("button");
      botao.type = "button";
      botao.className = "subtle";
      const horario = new Date(registro.criada_em).toLocaleString("pt-BR");
      botao.textContent = `Revisão ${registro.id} · ${horario} · Emitente ${registro.uf_emitente}`;
      botao.addEventListener("click", () => abrirRevisao(registro));
      item.append(botao);
      historicoLista.append(item);
    }
  } catch {
    historicoEstado.textContent = "Histórico indisponível.";
  }
}

const camposCadastro = ["cnae", "atividade"];
let consultaAtual = Promise.resolve();
let cnpjSelecionado = "";
async function consultarEmitente(xml, cnpj, alternativa = false) {
  const status = el("cadastro-status");
  const valorAnterior = el("cnae").value;
  try {
    if (!/^[0-9]{14}$/.test(cnpj ?? "")) throw new Error("CNPJ numérico do emitente ausente no XML.");
    if (xmlSelecionado() !== xml) return;
    status.textContent = "Consultando cadastro…";
    el("alternativa-cnpj").hidden = true;
    el("consulta-cnpj").disabled = true;
    const resposta = await fetch("/api/cnpj/" + cnpj + (alternativa ? "/alternativa" : ""));
    const dados = await resposta.json();
    if (xmlSelecionado() !== xml) return;
    if (!resposta.ok) throw new Error(dados.mensagem);
    if (el("cnae").value === valorAnterior) el("cnae").value = dados.codigo;
    const codigo = String(dados.codigo);
    const link = document.createElement("a");
    link.href = "https://concla.ibge.gov.br/busca-online-cnae.html?view=subclasse&subclasse=" + encodeURIComponent(codigo);
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = codigo.replace(/^(\d{4})(\d)(\d{2})$/, "$1-$2/$3");
    link.title = "Consultar a descrição completa do CNAE no IBGE (nova aba)";
    const descricao = dados.descricao ?? "";
    const resumo = /atacadista|comércio por atacado/i.test(descricao) ? "Atacadista" : descricao;
    status.replaceChildren(dados.fonte + " · CNAE principal ", link, resumo ? " · " + resumo : "");
    if (dados.secundarios.length) {
      const detalhes = document.createElement("details");
      const titulo = document.createElement("summary");
      titulo.textContent = "Atividades secundárias (" + dados.secundarios.length + ")";
      detalhes.append(titulo, dados.secundarios.join(", "));
      status.append(detalhes);
    }
    status.append(" Confira a atividade na data da emissão.");
  } catch (e) {
    if (xmlSelecionado() === xml) {
      status.textContent = e instanceof TypeError
        ? "O navegador perdeu a conexão com o painel local. Reinicie painel.py na mesma porta e recarregue a página."
        : e.message;
      el("alternativa-cnpj").hidden = !/^[0-9]{14}$/.test(cnpj);
    }
  } finally {
    if (xmlSelecionado() === xml) el("consulta-cnpj").disabled = !cnpj;

  }
}
el("alternativa-cnpj").addEventListener("click", () => {
  consultaAtual = consultarEmitente(xmlSelecionado(), cnpjSelecionado, true);
});
el("consulta-cnpj").addEventListener("click", () => {
  consultaAtual = consultarEmitente(xmlSelecionado(), cnpjSelecionado);
});
const campoXmlColado = el("xml-colado");
let xmlColado = null;

function xmlSelecionado() {
  return xmlColado ?? arquivo.files[0];
}

campoXmlColado.addEventListener("input", () => {
  const texto = campoXmlColado.value.trim();
  arquivo.value = "";
  // O navegador codifica a string colada em UTF-8.
  const utf8 = texto.replace(/^(<\?xml\s+[^?]*?encoding\s*=\s*)(["'])[^"']*\2/i, '$1"UTF-8"');
  xmlColado = texto ? new File([utf8], "NF-e colada.xml", {type: "application/xml"}) : null;
  consultaAtual = prepararArquivo();
});

arquivo.addEventListener("change", () => {
  campoXmlColado.value = "";
  xmlColado = null;
  consultaAtual = prepararArquivo();
});
async function prepararArquivo() {
  cnpjSelecionado = "";
  el("emitente").value = "";
  el("emitente").disabled = false;
  el("destinatario").value = "a_confirmar";
  el("regime-xml").textContent = "";
  el("alternativa-cnpj").hidden = true;
  el("aprofundada").open = false;
  el("aprofundada").hidden = true;
  el("consulta-cnpj").disabled = true;
  const fichas = el("fichas");
  fichas.replaceChildren();
  for (const campo of camposCadastro) el(campo).value = "";
  el("cadastro-status").textContent = "";
  const xml = xmlSelecionado();
  nomeArquivo.textContent = xml?.name ?? "Selecionar XML";
  if (!xml || xml.size > 5 * 1024 * 1024) return;
  try {
    const doc = new DOMParser().parseFromString(await xml.text(), "application/xml");
    if (xmlSelecionado() !== xml) return;
    const inf = doc.querySelector("NFe > infNFe");
    if (!inf || inf.querySelector("ide > mod")?.textContent.trim() !== "55" ||
        inf.querySelector("dest > enderDest > UF")?.textContent.trim() !== "SP" ||
        !inf.querySelector("dest > CNPJ")) {
      el("cadastro-status").textContent = "Consulta disponível para NF-e modelo 55 destinada a empresa em SP. Confira o XML selecionado.";
      return;
    }
    const crt = inf.querySelector("emit > CRT")?.textContent.trim();
    const regimes = {"1": "simples_nacional", "2": "simples_nacional", "3": "regime_normal", "4": "mei"};
    if (Object.hasOwn(regimes, crt)) {
      el("emitente").value = regimes[crt];
      el("emitente").disabled = true;
      const detalhe = crt === "2" ? " · excesso de sublimite" : "";
      el("regime-xml").textContent = "Emitente identificado pelo XML: CRT " + crt + detalhe + ". Informe o regime do destinatário se conhecido.";
    } else {
      el("regime-xml").textContent = "O XML não identifica o regime do emitente. Informe o regime do emitente. O do destinatário pode ficar a confirmar.";
    }
    cnpjSelecionado = inf.querySelector("emit > CNPJ")?.textContent.trim() || "";
    for (const det of doc.querySelectorAll("infNFe > det")) {
      const ncm = det.querySelector("prod > NCM")?.textContent.trim();
      if (!["07122000", "07032090"].includes(ncm)) continue;
      const numero = det.getAttribute("nItem");
      const label = document.createElement("label");
      label.textContent = "Ficha técnica · item " + numero + " · " + (det.querySelector("prod > xProd")?.textContent || "");
      const select = document.createElement("select");
      select.dataset.item = numero;
      select.add(new Option("A confirmar", ""));
      const escolhas = ncm === "07122000" ? ["Secagem natural", "Secagem mecânica", "Fresca"] : ["Somente alho", "Com ingredientes adicionados"];
      for (const escolha of escolhas) select.add(new Option(escolha, escolha));
      label.append(select);
      fichas.append(label);
    }
    el("aprofundada").hidden = !fichas.childElementCount;
    await consultarEmitente(xml, cnpjSelecionado);
    if (xmlSelecionado() === xml) el("consulta-cnpj").disabled = false;
  } catch { if (xmlSelecionado() === xml) fichas.replaceChildren(); }
}

function normalizarBusca(valor) {
  return String(valor ?? "").normalize("NFD").replace(/\p{Mark}/gu, "").toLowerCase();
}

function filtrarItens() {
  const termos = normalizarBusca(buscaItens.value).trim().split(/\s+/).filter(Boolean);
  let visiveis = 0;
  const pendentes = new Set();
  if (el("somente-pendentes").checked && resultadoAtual) {
    const confirmados = new Set(resultadoAtual.alertas_confirmados);
    for (const alerta of resultadoAtual.alertas) {
      const item = /^Item (\d+):/.exec(alerta);
      if (item && !confirmados.has(alerta)) pendentes.add(Number(item[1]));
    }
  }
  for (const grupo of new Set(linhasItens.values())) {
    const numeros = grupo.numeros.filter(n => !el("somente-pendentes").checked || pendentes.has(n));
    grupo.linha.hidden = !numeros.length || !termos.every(t => (grupo.texto + " " + numeros.join(" ")).includes(t));
    grupo.linha.cells[0].textContent = numeros.join(", ");
    if (!grupo.linha.hidden) visiveis += numeros.length;
  }
  el("contagem-itens").textContent = visiveis
    ? `${visiveis} de ${linhasItens.size} itens`
    : "Nenhum item corresponde à busca.";
}

function agruparMensagens(valores) {
  const grupos = new Map();
  for (const valor of new Set(valores)) {
    const partes = /^Item (\d+): (.+)$/s.exec(valor);
    const texto = partes?.[2] ?? valor;
    const chave = JSON.stringify([Boolean(partes), texto]);
    if (!grupos.has(chave)) grupos.set(chave, {texto, ocorrencias: []});
    grupos.get(chave).ocorrencias.push({valor, numero: partes?.[1]});
  }
  return grupos.values();
}

const dialogo = el("conferencia");
el("cancelar-conferencia").onclick = () => dialogo.close();
function conferirGrupo(grupo, confirmar) {
  const resultado = resultadoAtual;
  const opcoes = el("opcoes-alerta");
  opcoes.replaceChildren();
  el("escolha-decisao").hidden = !confirmar;
  el("decisao").value = "";
  el("pergunta").textContent = confirmar ? "Qual foi a conclusão sobre este apontamento?" : "Devolver este alerta à lista de pendências?";
  el("alerta-texto").textContent = grupo.texto;
  el("status-conferencia").textContent = resultado.id_historico ? "" : "Conferência válida nesta revisão aberta.";
  for (const {valor, numero} of grupo.ocorrencias) {
    const label = document.createElement("label");
    const check = document.createElement("input");
    check.type = "checkbox";
    check.checked = true;
    check.value = valor;
    const produto = resultado.itens.find(i => String(i.numero) === numero);
    label.append(check, grupo.lote ? valor : numero ? " Item " + numero + " · " + (produto?.descricao ?? "") : " Nota inteira");
    opcoes.append(label);
  }
  const sugestoesMemoria = grupo.ocorrencias.map(o => resultado.sugestoes_memoria?.find(s => s.alerta === o.valor));
  const completas = sugestoesMemoria.length && sugestoesMemoria.every(Boolean);
  if (confirmar && completas && sugestoesMemoria.every(s => s.decisao === sugestoesMemoria[0].decisao)) {
    el("decisao").value = sugestoesMemoria[0].decisao;
  }
  const detalhesMemoria = sugestoesMemoria.filter(Boolean).map(s => {
    const data = s.criada_em ? new Date(s.criada_em).toLocaleDateString("pt-BR") : "data não informada";
    return `Sugestão anterior: ${s.decisao === "correto" ? "considerado correto" : "divergência confirmada"}; ` +
      `revisão #${s.origem.revisao}, item ${s.origem.item}, em ${data}. Confira a nota atual e confirme ou altere a decisão.`;
  });
  if (detalhesMemoria.length) el("status-conferencia").textContent = detalhesMemoria.join(" ");
  const fundamento = el("resposta-conferencia");
  el("escolha-resposta").hidden = !confirmar;
  function atualizarFundamentos() {
    const selecionados = Array.from(opcoes.querySelectorAll("input:checked"), c => c.value);
    const listas = grupo.ocorrencias.filter(o => selecionados.includes(o.valor)).map(o =>
      opcoesConferencia(o.texto ?? grupo.texto, resultado.itens.find(i => String(i.numero) === o.numero) ?? {}));
    const anterior = fundamento.value;
    fundamento.replaceChildren(new Option("Somente registrar a decisão", ""));
    for (const valor of listas[0] ?? []) {
      if (listas.every(lista => lista.includes(valor))) fundamento.add(new Option(valor, valor));
    }
    if ([...fundamento.options].some(o => o.value === anterior)) fundamento.value = anterior;
  }
  fundamento.replaceChildren();
  atualizarFundamentos();
  const anteriores = grupo.ocorrencias.map(o => resultado.respostas_conferencia?.[o.valor] || resultado.informacoes_usuario?.[o.valor]);
  if (anteriores[0] && anteriores.every(v => v === anteriores[0]) &&
      [...fundamento.options].some(o => o.value === anteriores[0])) fundamento.value = anteriores[0];
  opcoes.onchange = atualizarFundamentos;
  if (confirmar) el("pergunta").textContent = grupo.lote ? "Qual decisão se aplica aos alertas selecionados?" : orientarConferencia(grupo.texto).pergunta;
  const salvar = el("salvar-conferencia");
  salvar.textContent = confirmar ? "Registrar decisão" : "Reabrir";
  salvar.onclick = async () => {
    const alertas = Array.from(opcoes.querySelectorAll("input:checked"), c => c.value);
    if (!alertas.length) { el("status-conferencia").textContent = "Selecione ao menos uma ocorrência."; return; }
    const decisao = el("decisao").value;
    if (confirmar && !decisao) { el("status-conferencia").textContent = "Escolha o resultado da conferência."; return; }
    salvar.disabled = true;
    try {
      if (resultado.id_historico) {
        const resposta = await fetch("/api/historico/" + resultado.id_historico + "/conferencia", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({confirmar, alertas, resposta: confirmar ? fundamento.value : "", decisao: confirmar ? decisao : undefined})
        });
        if (!resposta.ok) throw new Error();
      }
      const feitos = new Set(resultado.alertas_confirmados);
      for (const a of alertas) { if (confirmar) feitos.add(a); else feitos.delete(a); }
      resultado.decisoes_alertas ??= {};
      for (const a of alertas) {
        if (confirmar) resultado.decisoes_alertas[a] = decisao;
        else delete resultado.decisoes_alertas[a];
      }
      resultado.alertas_confirmados = [...feitos];
      if (confirmar) resultado.sugestoes_memoria = (resultado.sugestoes_memoria ?? []).filter(s => !alertas.includes(s.alerta));
      if (resultado.parecer) resultado.estado_validacao_parecer = "desatualizado";
      if (resultadoAtual === resultado) {
        mostrarAlertas(resultado);
        if (resultado.parecer) exibirParecer(resultado);
      }
      dialogo.close();
    } catch { el("status-conferencia").textContent = "Falha ao salvar. Tente novamente."; }
    finally { salvar.disabled = false; }
  };
  dialogo.showModal();
}

el("parecer-conferencias").onclick = async function () {
  const resultado = resultadoAtual;
  this.disabled = true;
  const estado = el("estado-conferencias");
  estado.textContent = "";
  try {
    const r = await fetch("/api/historico/" + resultado.id_historico + "/parecer", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"
    });
    const dados = await r.json();
    if (resultado !== resultadoAtual) return;
    if (!r.ok) throw new Error(dados.mensagem);
    exibirResultado(dados, nomeRevisao);
  } catch (erro) { if (resultado === resultadoAtual) estado.textContent = erro.message; }
  finally { this.disabled = false; }
};

function atualizarSelecaoAlertas() {
  const caixas = [...el("alertas").querySelectorAll("input[type=checkbox]")];
  const quantidade = caixas.filter(c => c.checked).length;
  el("acoes-lote").hidden = !caixas.length;
  el("todos-alertas").checked = caixas.length > 0 && quantidade === caixas.length;
  el("todos-alertas").indeterminate = quantidade > 0 && quantidade < caixas.length;
  el("conferir-lote").disabled = !quantidade;
  el("conferir-lote").textContent = quantidade ? "Conferir selecionados (" + quantidade + ")" : "Conferir selecionados";
}
el("todos-alertas").onchange = function () {
  for (const caixa of el("alertas").querySelectorAll("input[type=checkbox]")) caixa.checked = this.checked;
  atualizarSelecaoAlertas();
};
el("conferir-lote").onclick = () => {
  const ocorrencias = [...el("alertas").querySelectorAll("input:checked")].flatMap(c => c.grupo.ocorrencias.map(o => ({...o, texto: c.grupo.texto})));
  if (ocorrencias.length) conferirGrupo({texto: "Conferência em lote", ocorrencias, lote: true}, true);
};

function preencherLista(id, valores, resultado = resultadoAtual) {
  const selecionados = id === "alertas"
    ? new Set([...el(id).querySelectorAll("input:checked")]
        .flatMap(caixa => caixa.grupo.ocorrencias.map(o => o.valor)))
    : new Set();
  const lista = document.createDocumentFragment();
  for (const grupo of agruparMensagens(valores)) {
    const item = document.createElement("li");
    if (id === "alertas") {
      const caixa = document.createElement("input");
      caixa.type = "checkbox";
      caixa.grupo = grupo;
      caixa.checked = grupo.ocorrencias.every(o => selecionados.has(o.valor));
      caixa.setAttribute("aria-label", "Selecionar: " + grupo.texto);
      caixa.onchange = atualizarSelecaoAlertas;
      item.append(caixa, " ");
    }
    item.append(grupo.texto + " ");
    for (const {numero} of grupo.ocorrencias) {
      if (!numero) continue;
      const linha = linhasItens.get(Number(numero))?.linha;
      if (!linha) continue;
      const link = document.createElement("a");
      link.href = "#" + linha.id;
      link.textContent = "Item " + numero;
      link.onclick = () => { if (linha.hidden || el("somente-pendentes").checked) { buscaItens.value = ""; el("somente-pendentes").checked = false; filtrarItens(); } };
      item.append(link, " ");
    }
    if (id === "alertas") {
      const sugestoes = grupo.ocorrencias.map(o => resultado?.sugestoes_memoria?.find(s => s.alerta === o.valor)).filter(Boolean);
      for (const sugestao of sugestoes) {
        const memoria = document.createElement("small");
        const data = sugestao.criada_em ? new Date(sugestao.criada_em).toLocaleDateString("pt-BR") : "data desconhecida";
        memoria.textContent = `Sugestão anterior: ${sugestao.decisao} na revisão #${sugestao.origem.revisao}, item ${sugestao.origem.item} (${data}). Confirme manualmente.`;
        item.append(memoria, " ");
      }
    }
    if (id !== "erros") {
      const botao = document.createElement("button");
      botao.type = "button";
      botao.className = "subtle";
      botao.textContent = id === "alertas" ? "Conferir" : "Reabrir";
      botao.onclick = () => conferirGrupo(grupo, id === "alertas");
      item.append(botao);
    }
    lista.append(item);
  }
  el(id).replaceChildren(lista);
}

function mostrarAlertas(resultado) {
  const feitos = new Set(resultado.alertas_confirmados);
  el("abrir-gabarito").hidden = resultado.modo_analise !== "real" || !resultado.hash_xml ||
    !alertasParaGabarito(resultado).length;
  const pendentes = [...new Set(resultado.alertas)].filter(a => !feitos.has(a));
  preencherLista("alertas", pendentes, resultado);
  atualizarSelecaoAlertas();
  const decisoes = resultado.decisoes_alertas ?? {};
  for (const [id, tipo] of [["lista-confirmados", "correto"], ["lista-divergentes", "divergente"], ["lista-anteriores", "anterior"]]) {
    const valores = [...feitos].filter(a => (decisoes[a] ?? "anterior") === tipo);
    preencherLista(id, valores);
    el(id).previousElementSibling.hidden = !valores.length;
  }
  exibirConclusao(resultado);
  el("parecer-conferencias").hidden = !feitos.size || !resultado.id_historico || resultado.modo_analise !== "real"
    || ["pendente", "executando", "aguardando"].includes(resultado.fila_ia?.estado);
  filtrarItens();
  el("total-alertas").textContent = pendentes.length;
  el("qtd-confirmados").textContent = feitos.size;
  el("conferidos").hidden = !feitos.size;
  el("secao-alertas").hidden = !resultado.alertas.length;
}

function exibirAchados(resultado) {
  const achados = resultado.achados ?? [];
  const lista = el("lista-achados");
  lista.replaceChildren();
  for (const achado of achados) {
    const linha = document.createElement("li");
    const titulo = document.createElement("strong");
    titulo.textContent = [achado.codigo, achado.regra, achado.item ? `Item ${achado.item}` : "Nota", achado.severidade]
      .join(" · ");
    const mensagem = document.createElement("p");
    mensagem.textContent = achado.mensagem;
    const fonte = document.createElement("small");
    fonte.textContent = `Fonte: ${achado.fonte} · Vigência: ${achado.vigencia}`;
    linha.append(titulo, mensagem, fonte);
    lista.append(linha);
  }
  el("secao-achados").hidden = achados.length === 0;
}

function exibirFontesLegais(resultado) {
  const fontes = resultado.fontes_legais ?? [];
  const lista = el("fontes-legais");
  lista.replaceChildren();
  el("secao-fontes-legais").hidden = !resultado.fontes_legais && !resultado.aviso_base_legal;
  el("fontes-legais-estado").textContent = resultado.aviso_base_legal ??
    (fontes.length ? "Confira as condições de cada dispositivo antes de aplicá-lo." :
      "Nenhuma referência encontrada na base local para esta nota.");
  for (const fonte of fontes) {
    const item = document.createElement("li");
    const link = document.createElement("a");
    link.href = fonte.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = fonte.dispositivo;
    const citada = resultado.fontes_citadas?.includes(fonte.codigo) ? " · Citada no parecer" : "";
    item.append(link, citada, ` · Itens ${fonte.itens.join(", ")}. ${fonte.resumo}`);
    lista.append(item);
  }
}

let consultaFila;
function acompanharFila(resultado, nome) {
  clearTimeout(consultaFila);
  const fila = resultado.fila_ia;
  if (!fila || !["pendente", "executando", "aguardando"].includes(fila.estado)) return;
  tentarParecer.hidden = true;
  const feitos = resultado.progresso_parecer?.itens_concluidos?.length ?? 0;
  el("tentativa-estado").textContent = "Fila de IA · " + fila.estado + " · " + feitos + " de " +
    resultado.itens.length + " itens · " + fila.provedor + " / " + fila.modelo +
    (fila.estado === "aguardando" ? " · Próxima tentativa a partir de " + new Date(fila.disponivel * 1000).toLocaleTimeString() : "");
  if (resultado.aviso_configuracao_fila) {
    el("tentativa-estado").textContent += " " + resultado.aviso_configuracao_fila;
  }
  const atual = operacao;
  consultaFila = setTimeout(async () => {
    if (atual !== operacao || resultadoAtual?.id_historico !== resultado.id_historico) return;
    try {
      const resposta = await fetch("/api/historico/" + resultado.id_historico);
      if (!resposta.ok) throw new Error();
      const dados = await resposta.json();
      if (atual !== operacao) return;
      if (["pendente", "executando", "aguardando"].includes(dados.fila_ia?.estado)) acompanharFila(dados, nome);
      else {
        const aberto = resultadoAtual;
        // O painel pode terminar o parecer enquanto o diálogo edita esta revisão.
        for (const campo of ["alertas_confirmados", "decisoes_alertas", "respostas_conferencia"]) {
          if (campo in aberto) dados[campo] = aberto[campo];
        }
        exibirResultado(Object.assign(aberto, dados), nome);
      }
    } catch {
      if (atual === operacao) acompanharFila(resultado, nome);
    }
  }, 3000);
}

function orientarConferencia(texto) {
  const inciso = texto.match(/inciso ([IVX]+)/i)?.[1];
  if (/Hipótese SP020390/i.test(texto)) return {
    pergunta: "A descrição da ficha técnica corresponde à mercadoria prevista no inciso?",
    motivo: "O art. 39 trata de saídas internas de produtos alimentícios especificados. O inciso "
      + (inciso ?? "indicado") + " é a hipótese examinada. O NCM e a carga de 12% são indícios para essa verificação.",
    exemplo: "Informe o produto, sua composição, o uso na operação e a ficha ou dispositivo consultado.",
    fonte: "https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx"
  };
  if (/CEST/i.test(texto)) return {
    pergunta: "Qual descrição do catálogo de CEST corresponde à mercadoria?",
    motivo: "O Revisor compara o NCM e o CEST do XML. A descrição e o segmento ajudam a distinguir os candidatos.",
    exemplo: "Informe o código, o segmento e a descrição correspondente, ou explique a diferença encontrada."
  };
  if (/cBenef|benefício/i.test(texto)) return {
    pergunta: "Qual dispositivo sustenta o código de benefício para este produto e esta operação?",
    motivo: "A localização do código na tabela é uma etapa. A descrição do produto e as condições da operação permitem avaliar sua aplicação.",
    exemplo: "Informe o artigo ou inciso consultado e o fato que confirma ou afasta sua aplicação."
  };
  if (/regime|Simples/i.test(texto)) return {
    pergunta: "Qual era o regime do estabelecimento na data de emissão?",
    motivo: "O regime usado na revisão pode alterar o resultado desta conferência.",
    exemplo: "Informe o regime, a data de referência e a origem da informação."
  };
  return {
    pergunta: "Qual dado permite esclarecer este apontamento?",
    motivo: texto.split(/https?:/)[0].trim(),
    exemplo: "Informe o campo conferido, o valor encontrado e onde você o verificou."
  };
}

function opcoesConferencia(texto, item) {
  const pendente = "Ainda não tenho documentação suficiente.";
  if (/Hipótese SP020390/i.test(texto)) return [
    "A ficha confirma a descrição prevista no inciso.",
    "A descrição da ficha difere da prevista no inciso.",
    "Há outro benefício fiscal a verificar para esta operação.", pendente
  ];
  if (/CEST/i.test(texto)) {
    const candidatos = [...new Set([...(item.referencias_cest ?? []), ...(item.candidatos_cest ?? [])])];
    return [...candidatos.map(c => "Correspondência indicada no catálogo: " + c),
      "Nenhuma das referências consultadas corresponde à mercadoria.", pendente];
  }
  if (/cBenef|benefício/i.test(texto)) return [
    "O documento consultado sustenta o benefício declarado.",
    "O documento consultado indica tratamento diferente do declarado.", pendente];
  if (/regime|Simples/i.test(texto)) return [
    "Optante pelo Simples Nacional na emissão.", "MEI na emissão.",
    "Regime normal na emissão.", pendente];
  if (/comparar a carga/i.test(texto)) return [
    "O XML contém a alíquota e a redução. Solicito revisão da leitura.",
    "O XML não traz os dois percentuais necessários.", pendente];
  return ["Conferi a documentação e ela confirma o dado do XML.",
    "A documentação consultada diverge do XML.", pendente];
}

function estadoRevisao(resultado) {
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
    return {tipo: "divergente", mensagem: "Revisar antes da entrada. O motor apontou "
      + erros.length + " erro(s) e a conferência registrou " + divergentes.length
      + " alerta(s) divergente(s)."};
  }
  if (pendentes.length || anteriores.length) {
    return {tipo: "pendente", mensagem: "Conclusão pendente de comprovação. Alertas pendentes: "
      + pendentes.length + ". Conferências antigas sem decisão: " + anteriores.length + "."};
  }
  return {tipo: "sem-divergencias", mensagem: "Sem divergências nas verificações executadas."};
}

function exibirEntrada(resultado) {
  const real = resultado.modo_analise === "real";
  el("orientacao-entrada").hidden = !real;
  if (!real) return;
  const lista = el("entrada-grupos");
  lista.replaceChildren();
  const estado = estadoRevisao(resultado);
  el("entrada-acao").textContent = estado.tipo === "divergente"
    ? "Resolva as divergências registradas antes de fechar a entrada."
    : estado.tipo === "pendente"
      ? "Conclua as conferências pendentes antes de fechar a entrada."
      : "Confirme a finalidade da compra no pedido. As indicações abaixo consideram compra para revenda.";
  const grupos = new Map();
  for (const item of resultado.itens ?? []) {
    // Recorte de revenda interna. Demais finalidades e o direito a crédito exigem a regra do destinatário.
    const interna = resultado.uf_emitente === "SP" && resultado.uf_destinatario === "SP" && resultado.ind_final === "0";
    let texto = "Verifique a natureza da operação e a regra de entrada no pedido. CFOP de entrada a definir.";
    if (interna && item.cfop === "5405" && item.cst === "60") {
      texto = "Se a compra é para revenda e a ST se aplica na data da operação, confira o CFOP de entrada 1.403. O fornecedor declarou ICMS cobrado anteriormente por ST.";
    } else if (interna && ["5101", "5102"].includes(item.cfop) && ["00","20","40","41"].includes(item.cst)) {
      texto = "Se a compra é para revenda em operação comum, confira o CFOP de entrada 1.102. ";
      texto += ["40","41"].includes(item.cst)
        ? "O XML indica isenção ou não tributação. Confira o benefício cadastrado para o produto."
        : "Confronte base, alíquota e ICMS do XML com a regra do pedido. A apropriação de crédito depende da situação da loja.";
    }
    if (!grupos.has(texto)) grupos.set(texto, []);
    grupos.get(texto).push(item.numero);
  }
  for (const [texto, numeros] of grupos) {
    const linha = document.createElement("li");
    linha.textContent = "Itens " + numeros.join(", ") + " — " + texto;
    lista.append(linha);
  }
}

function exibirConclusao(resultado) {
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
  const presumidos = (resultado.itens ?? []).filter(item => item.premissa_art39).map(item => item.numero);
  if (presumidos.length) adicionar("Fornecedor declarado atacadista. Art. 39 adotado como tratamento esperado na triagem dos itens " + presumidos.join(", ") + ".");
  if (resultado.itens_art39_compativeis?.length) {
    adicionar("Art. 39 — triagem compatível com o benefício declarado e carga de 12% nos itens "
      + resultado.itens_art39_compativeis.join(", ") + ".");
  }
  const estado = estadoRevisao(resultado);
  const escopo = resultado.modo_analise === "demonstracao" ? "Demonstração. " : "";
  el("conclusao-nota").textContent = escopo + estado.mensagem;
  el("conclusao-nota").classList.remove("conclusao-divergente", "conclusao-pendente", "conclusao-ok");
  el("conclusao-nota").classList.add({
    divergente: "conclusao-divergente",
    pendente: "conclusao-pendente",
    "sem-divergencias": "conclusao-ok"
  }[estado.tipo] || "conclusao-pendente");
}

function separarParecer(texto) {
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

function estadoFundamento({regra, linhas}) {
  const normalizar = texto => texto.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
  const titulo = normalizar(regra);
  const conclusao = normalizar(linhas.find(linha => linha.startsWith("Conclusão:")) ?? "")
    .replace(/^conclusao:\s*/, "");
  if (/^erros-\d+$|\((?:divergent[ea]|erro)\)$/.test(titulo) ||
      /^(?:divergencia\b|divergente\b|o motor identificou divergencia\b|decisao registrada pelo revisor: divergente\b)/.test(conclusao)) {
    return "divergente";
  }
  if (/\((?:fora do recorte|fora de cobertura|fora do escopo[^()]*|nao aplicavel)\)$/.test(titulo)) return "fora";
  if (/\((?:inconclusiv[oa]|pendente[^()]*|alerta|sem correspondencia no recorte)\)$/.test(titulo) ||
      /^(?:inconclusiv[oa]\b|pendente\b|alerta registrado\b|[^.!?]*fiscal inconclusiv[oa]\b|nao (?:foi|e) possivel (?:concluir|confirmar|determinar)\b|nao ha elementos\b|a conferencia nao permite conclusao\b|dados insuficientes\b)/.test(conclusao) ||
      /^(?:alertas-\d+)$/.test(titulo) && !/^decisao registrada pelo revisor: correto\b/.test(conclusao)) {
    return "inconclusivo";
  }
  return "normal";
}

function renderizarFundamento(fundamento, estado) {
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
  for (const linha of fundamento.linhas) {
    const p = document.createElement("p");
    const campo = /^(Evidência|Critério|Conclusão): (.*)$/.exec(linha);
    if (campo) {
      const rotulo = document.createElement("strong");
      rotulo.textContent = campo[1] + ": ";
      if (campo[1] === "Conclusão") p.className = "parecer-conclusao";
      p.append(rotulo, campo[2]);
    } else p.textContent = linha;
    bloco.append(p);
  }
  return bloco;
}

function exibirParecer(resultado) {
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
    const prioridade = {divergente: 0, inconclusivo: 1, normal: 2, fora: 3};
    classificados.sort((a, b) => prioridade[a.estado] - prioridade[b.estado]);
    for (const {bloco, estado} of classificados) {
      const elemento = renderizarFundamento(bloco, estado);
      if (estado === "divergente" || estado === "inconclusivo") secao.append(elemento);
      else {
        outras.append(elemento);
        restantes++;
      }
    }
    if (restantes) {
      resumo.textContent = "Outras conferências (" + restantes + ")";
      outras.open = restantes === classificados.length;
      secao.append(outras);
    }
    relatorio.append(secao);
  }
}

function conferenciaMvaSt(item) {
  const mva = item.conferencia_base_mva;
  if (!mva) return null;
  const bloco = document.createElement("div");
  bloco.className = "pesquisa-pauta-st";
  const rotulos = {verificado: "Conferido", divergente: "Divergência", inconclusivo: "Inconclusivo"};
  const moeda = valor => "R$ " + valor.replace(".", ",");
  function adicionar(tag, texto) {
    const elemento = document.createElement(tag);
    elemento.textContent = texto;
    bloco.append(elemento);
    return elemento;
  }
  bloco.dataset.situacao = mva.estado;
  adicionar("strong", "Base pela MVA declarada · " + rotulos[mva.estado]);
  if (mva.estado === "inconclusivo") {
    adicionar("p", mva.motivo);
  } else {
    adicionar("p", moeda(mva.base_operacao) + " × (1 + " + mva.pMVAST + "%) × (1 − " +
      mva.pRedBCST + "%) = " + moeda(mva.calculado));
    adicionar("p", "vBCST no XML: " + moeda(mva.vBCST) + " · Diferença (XML − cálculo): " + moeda(mva.diferenca));
  }
  const iva = item.conferencia_iva;
  if (!iva) {
    adicionar("p", "Percentual de referência fora do recorte local.");
    return bloco;
  }
  adicionar("p", "IVA-ST de referência · " + rotulos[iva.estado] + " · " +
    (iva.motivo || ("XML " + iva.margem_xml + "% · Referência " + iva.margem_referencia + "%"))).dataset.situacao = iva.estado;
  if (iva.ato_iva) {
    const fonte = document.createElement("a");
    fonte.href = iva.fonte;
    fonte.target = "_blank";
    fonte.rel = "noopener noreferrer";
    fonte.textContent = iva.ato_iva;
    bloco.append(fonte);
  }
  return bloco;
}

function pesquisaPrecoSt(item, emissao) {
  const modalidades = {"0": "Preço tabelado ou máximo sugerido", "5": "Pauta"};
  if (!Object.hasOwn(modalidades, item.modalidade_base_st)) return null;

  const bloco = document.createElement("div");
  bloco.className = "pesquisa-pauta-st";
  const pmpf = item.conferencia_pmpf;
  const situacoes = {
    verificado: "Coincide com a referência",
    divergente: "Divergência frente à referência",
    inconclusivo: "Inconclusivo",
  };
  const titulo = document.createElement("strong");
  titulo.textContent = pmpf
    ? "PMPF · " + situacoes[pmpf.estado]
    : modalidades[item.modalidade_base_st] + " · Conferência documental pendente";
  if (pmpf) bloco.dataset.situacao = pmpf.estado;
  const contexto = document.createElement("p");
  contexto.textContent = [
    "modBCST " + item.modalidade_base_st,
    item.base_icms_st != null ? "vBCST do XML: R$ " + String(item.base_icms_st).replace(".", ",") : "vBCST ausente no XML",
    emissao ? "Emissão: " + emissao.split("T")[0].split("-").reverse().join("/") : null,
  ].filter(Boolean).join(" · ");
  const orientacao = document.createElement("p");
  orientacao.textContent = pmpf?.motivo ||
    "Na fonte oficial, confira a vigência na emissão, a descrição do produto, a marca, a embalagem e a unidade do preço.";
  const fonte = document.createElement("a");
  fonte.target = "_blank";
  fonte.rel = "noopener noreferrer";
  bloco.append(titulo, contexto);
  if (pmpf?.fonte) {
    const moeda = valor => "R$ " + valor.replace(".", ",");
    const preco = document.createElement("p");
    preco.textContent = moeda(pmpf.preco) + " por pack de " + pmpf.unidades_por_pack + " unidades";
    const quantidade = document.createElement("p");
    quantidade.textContent = [pmpf.q_com && "qCom " + pmpf.q_com + " " + pmpf.u_com,
      pmpf.q_trib && "qTrib " + pmpf.q_trib + " " + pmpf.u_trib].filter(Boolean).join(" · ");
    bloco.append(preco, quantidade);
    if (pmpf.base_referencia != null) {
      const calculo = document.createElement("p");
      calculo.textContent = pmpf.quantidade_packs + " packs × " + moeda(pmpf.preco) +
        " = " + moeda(pmpf.base_referencia) + " · Diferença (XML − referência) " +
        moeda(pmpf.diferenca) + " · Tolerância " + moeda(pmpf.tolerancia);
      bloco.append(calculo);
    }
    const vigencia = document.createElement("p");
    const data = valor => valor.split("-").reverse().join("/");
    vigencia.textContent = "Vigência de " + data(pmpf.vigencia_inicio) + " a " + data(pmpf.vigencia_fim) +
      " · Edição consultada em " + data(pmpf.consulta_em);
    fonte.href = pmpf.fonte;
    fonte.textContent = pmpf.ato + ", item " + pmpf.linha;
    bloco.append(vigencia, fonte, orientacao);
    return bloco;
  }
  const consulta = new URL("https://www.google.com/search");
  const codigos = [];
  if (/^[0-9]{8}$/.test(item.ncm)) {
    codigos.push(item.ncm, item.ncm.replace(/^(\d{4})(\d{2})(\d{2})$/, "$1.$2.$3"));
  }
  if (/^[0-9]{7}$/.test(item.cest)) {
    codigos.push(item.cest, item.cest.replace(/^(\d{2})(\d{3})(\d{2})$/, "$1.$2.$3"));
  }
  const termos = codigos.length ? " (" + codigos.map(codigo => '"' + codigo + '"').join(" OR ") + ")" : "";
  consulta.searchParams.set("q", 'site:legislacao.fazenda.sp.gov.br ("preço final" OR PMPF OR pauta)' + termos);
  fonte.href = consulta.href;
  fonte.textContent = "Pesquisar preço de referência na legislação de SP";
  bloco.append(orientacao, fonte);
  return bloco;
}

function exibirResultado(resultado, nome) {
  if (resultadoAtual !== resultado && (!resultado.id_historico ||
      resultadoAtual?.id_historico !== resultado.id_historico)) {
    el("alertas").replaceChildren();
  }
  resultadoAtual = resultado;
  nomeRevisao = nome;
  tentarParecer.disabled = false;
  tentarParecer.hidden = !resultado.id_historico || ["gemini", "ollama", "freellm", "motor"].includes(resultado.origem_parecer);
  el("tentativa-estado").textContent = "";
  baixar.hidden = false;
  const revisada = resultado.status === "revisada";
  estado.textContent = revisada
    ? (resultado.modo_analise === "real" ? "Revisão real · " : "Revisão de demonstração ou anterior · ") + nome
    : resultado.mensagem;
  el("imprimir").hidden = !revisada;
  el("relatorio").hidden = !revisada;
  if (!revisada) return;
  exibirEntrada(resultado);
  exibirConclusao(resultado);
  exibirFontesLegais(resultado);
  const casos = resultado.casos_semelhantes ?? [];
  el("secao-semelhantes").hidden = !resultado.casos_semelhantes && !resultado.aviso_similaridade;
  el("semelhantes-estado").textContent = resultado.aviso_similaridade ??
    (casos.length ? "Compare os dados e a data antes de usar os casos como referência." : "Nenhum caso semelhante encontrado.");
  const lista = el("semelhantes");
  lista.replaceChildren();
  for (const caso of casos) {
    const linha = document.createElement("li");
    const abrir = document.createElement("button");
    abrir.type = "button";
    abrir.className = "subtle";
    abrir.textContent = `Revisão ${caso.revisao_id}, item ${caso.item_historico}`;
    abrir.addEventListener("click", () => abrirRevisao({id: caso.revisao_id}));
    const metodo = caso.metodo === "semantico" ? " · Semântico" : " · Lexical";
    linha.append(`Item ${caso.item} · `, abrir, ` · Emissão ${caso.emissao}`, metodo);
    if (caso.correspondencia) linha.append(" · " + caso.correspondencia + " · NCM " + caso.ncm_historico);
    for (const [campo, valores] of Object.entries(caso.diferencas_xml ?? {})) {
      const detalhe = document.createElement("p");
      detalhe.textContent = campo + " · Atual " + (valores.atual ?? "ausente") + " · Anterior " + (valores.anterior ?? "ausente");
      linha.append(detalhe);
    }
    for (const registro of caso.conferencias ?? []) {
      const p = document.createElement("p");
      p.textContent = (registro.decisao === "divergente" ? "Divergência constatada" : "Considerado correto") + " na revisão anterior · " + registro.alerta;
      linha.append(p);
    }
    lista.append(linha);
  }
  const tabela = el("tabela-cbenef");
  tabela.hidden = !resultado.tabela_cbenef;
  tabela.textContent = resultado.tabela_cbenef ? "Tabela cBenef SP · " + resultado.tabela_cbenef.versao : "";
  el("total-itens").textContent = resultado.itens.length;
  el("total-erros").textContent = resultado.erros.length;
  el("total-alertas").textContent = resultado.alertas.length;
  buscaItens.value = "";
  linhasItens.clear();
  el("somente-pendentes").checked = false;
  el("itens").replaceChildren();
  const produtos = new Map();
  for (const item of resultado.itens) {
    const {numero, ...campos} = item;
    const chave = JSON.stringify(campos);
    if (!produtos.has(chave)) produtos.set(chave, {item, numeros: []});
    produtos.get(chave).numeros.push(numero);
  }
  const titulosItem = Array.from(el("itens").closest("table").tHead.rows[0].cells, th => th.textContent);
  for (const {item, numeros} of produtos.values()) {
    const linha = el("itens").insertRow();
    linha.id = "item-nfe-" + item.numero;
    linha.tabIndex = -1;
    for (const [indice, campo] of camposItem.entries()) {
      const celula = linha.insertCell();
      celula.dataset.rotulo = titulosItem[indice];
      celula.textContent = item[campo] ?? "—";
      if (campo === "ncm" && /^[0-9]{8}$/.test(item.ncm)) {
        const consulta = new URL("https://www.google.com/search");
        const ncm = item.ncm.replace(/^(\d{4})(\d{2})(\d{2})$/, "$1.$2.$3");
        const termos = [`("${item.ncm}" OR "${ncm}")`];
        if (/^[0-9]{7}$/.test(item.cest)) {
          const cest = item.cest.replace(/^(\d{2})(\d{3})(\d{2})$/, "$1.$2.$3");
          termos.push(`("${item.cest}" OR "${cest}")`);
        }
        termos.push("(site:legislacao.fazenda.sp.gov.br OR site:confaz.fazenda.gov.br)");
        consulta.searchParams.set("q", termos.join(" "));
        const pesquisa = document.createElement("a");
        pesquisa.className = "dispositivo";
        pesquisa.href = consulta.href;
        pesquisa.target = "_blank";
        pesquisa.rel = "noopener noreferrer";
        pesquisa.textContent = "Pesquisar base legal";
        pesquisa.title = "Abrir busca no Google restrita à legislação paulista e ao CONFAZ";
        celula.append(pesquisa);
      }
      if (campo === "cest" && item.referencias_cest?.length) {
        const referencia = document.createElement("a");
        referencia.className = "dispositivo";
        referencia.href = resultado.tabela_cest.fonte;
        referencia.target = "_blank";
        referencia.rel = "noopener noreferrer";
        referencia.textContent = item.referencias_cest.join(" · ");
        celula.append(referencia);
      }
      if (campo === "cest" && item.pesquisa_cest) {
        const detalhes = document.createElement("details");
        const titulo = document.createElement("summary");
        titulo.textContent = "Pesquisa por NCM";
        detalhes.append(titulo, document.createTextNode(item.pesquisa_cest));
        for (const candidato of (item.cest ? [] : item.candidatos_cest || [])) {
          const linha = document.createElement("div");
          linha.textContent = candidato;
          detalhes.append(linha);
        }
        const fonte = document.createElement("a");
        fonte.href = resultado.tabela_cest.fonte;
        fonte.target = "_blank";
        fonte.rel = "noopener noreferrer";
        fonte.textContent = "Consultar publicação do CONFAZ";
        detalhes.append(fonte);
        celula.append(detalhes);
      }
      if (campo === "descricao") {
        const pauta = pesquisaPrecoSt(item, resultado.emissao);
        if (pauta) celula.append(pauta);
        const mva = conferenciaMvaSt(item);
        if (mva) celula.append(mva);
        const detalhes = document.createElement("details");
        const titulo = document.createElement("summary");
        titulo.textContent = "Detalhes das referências do item";
        detalhes.append(titulo);
        const referencias = (resultado.fontes_legais ?? [])
          .filter(fonte => fonte.itens?.includes(item.numero))
          .map(fonte => [fonte.dispositivo, fonte.url, fonte.resumo]);
        if (item.dispositivo_cbenef) referencias.push([item.dispositivo_cbenef, resultado.tabela_cbenef?.fonte]);
        for (const ref of item.referencias_cest ?? []) referencias.push([ref, resultado.tabela_cest?.fonte]);
        if (item.conferencia_icms?.fonte) referencias.push(["Conferência do ICMS", item.conferencia_icms.fonte]);
        for (const [nome, url, resumo] of referencias) {
          const linha = document.createElement("p");
          const rotulo = document.createElement(/^https?:\/\//i.test(url ?? "") ? "a" : "span");
          rotulo.textContent = nome;
          if (rotulo.tagName === "A") {
            rotulo.href = url;
            rotulo.target = "_blank";
            rotulo.rel = "noopener noreferrer";
          }
          linha.append(rotulo);
          if (resumo) linha.append(" — " + resumo);
          detalhes.append(linha);
        }
        if (!referencias.length) detalhes.append("Nenhuma referência vinculada a este item.");
        celula.append(detalhes);
      }
      if (campo === "descricao" && item.cobertura) {
        const detalhes = document.createElement("details");
        const titulo = document.createElement("summary");
        titulo.textContent = "Conferências e evidências";
        detalhes.append(titulo);
        for (const [regra, estado] of Object.entries(item.cobertura)) {
          const p = document.createElement("p");
          p.textContent = regra + " · " + estado;
          detalhes.append(p);
        }
        for (const [campo, rotulo] of [["grupo_icms","Grupo XML"], ["percentual_credito","Crédito do Simples (%)"],
          ["credito_simples","Crédito do Simples (R$)"], ["icms_st","ICMS-ST (R$)"], ["icms_st_retido","ST retido anteriormente (R$)"]]) {
          if (item[campo] == null) continue;
          const p = document.createElement("p");
          p.textContent = rotulo + " · " + item[campo];
          detalhes.append(p);
        }
        if (item.carga_nominal_xml != null) {
          const memoria = document.createElement("p");
          memoria.textContent = "Carga nominal pelos campos do XML: " + item.aliquota +
            "% × (1 − " + item.reducao + "/100) = " + item.carga_nominal_xml + "%.";
          detalhes.append(memoria);
        }
        const icms = item.conferencia_icms;
        if (icms) {
          const p = document.createElement("p");
          p.textContent = icms.motivo ?? ("vBC R$ " + icms.vBC + " × " + icms.pICMS + "% = R$ " +
            icms.calculado + ". XML R$ " + icms.vICMS + ". Diferença R$ " + icms.diferenca + ".");
          const link = document.createElement("a");
          link.href = icms.fonte;
          link.textContent = icms.regra;
          link.target = "_blank";
          link.rel = "noopener";
          detalhes.append(p, link);
        }
        celula.append(detalhes);
      }
      if (campo === "cbenef" && item.dispositivo_cbenef) {
        const dispositivo = document.createElement("small");
        dispositivo.className = "dispositivo";
        dispositivo.textContent = item.dispositivo_cbenef;
        celula.append(dispositivo);
      }
    }
    const texto = camposItem.filter(campo => campo !== "numero").map((campo) => normalizarBusca(item[campo])).join(" ");
    const grupo = {linha, texto, numeros};
    for (const numero of numeros) linhasItens.set(numero, grupo);
  }
  filtrarItens();
  preencherLista("erros", resultado.erros);
  el("secao-erros").hidden = !resultado.erros.length;
  exibirAchados(resultado);
  mostrarAlertas(resultado);
  el("secao-itens").hidden = !resultado.itens.length;
  exibirParecer(resultado);
  const rotulo = {ollama: "Ollama local", gemini: "Google Gemini", freellm: "FreeLLMAPI", motor: "Motor determinístico"}[resultado.origem_parecer];
  if (rotulo) {
    el("parecer-origem").textContent = rotulo + " · " + resultado.modelo_parecer;
  } else if (resultado.origem_parecer === "pendente") {
    el("parecer-origem").textContent = resultado.aviso_parecer ?? "Parecer pendente.";
  } else {
    el("parecer-origem").textContent = ["Parecer simulado.", resultado.aviso_parecer].filter(Boolean).join(" ");
  }
  const progresso = resultado.progresso_parecer;
  if (progresso && !["gemini", "ollama", "freellm", "motor"].includes(resultado.origem_parecer)) {
    const feitos = new Set(progresso.itens_concluidos);
    const avaliados = new Set(progresso.itens_interpretativos ?? resultado.itens.map(i => i.numero));
    const faltantes = [...avaliados].filter(numero => !feitos.has(numero));
    el("parecer-origem").textContent += " " + feitos.size + " de " + progresso.total +
      " itens concluídos com " + progresso.modelo + ". Pendentes: " + faltantes.join(", ") + ".";
    for (const grupo of progresso.grupos_com_falha ?? []) {
      el("parecer-origem").textContent += " Falha nos itens " + grupo.itens.join(", ") + ": " + grupo.motivo;
    }
    tentarParecer.textContent = feitos.size ? "Retomar parecer dos itens pendentes" : "Tentar parecer novamente";
  } else {
    tentarParecer.textContent = "Tentar parecer novamente";
  }
  if (resultado.aviso_configuracao_fila) el("tentativa-estado").textContent = resultado.aviso_configuracao_fila;
  acompanharFila(resultado, nome);
  el("secao-parecer").hidden = !resultado.parecer && resultado.origem_parecer !== "pendente"
    && !resultado.fila_ia && !resultado.aviso_parecer;
}

async function revisar(exemplo) {
  erro.hidden = true;
  const xml = xmlSelecionado();
  if (!exemplo && (!xml || xml.size > 5 * 1024 * 1024)) {
    erro.textContent = xml ? "O XML excede 5 MiB." : "Selecione um arquivo XML ou cole o conteúdo para revisar.";
    erro.hidden = false;
    (xmlColado ? campoXmlColado : arquivo).focus();
    return;
  }
  if (!exemplo) {
    await consultaAtual;
    if (xmlSelecionado() !== xml) return;
  }
  const parametros = new URLSearchParams({
    emitente: exemplo ? "lucro_presumido" : (el("emitente").disabled ? "auto" : el("emitente").value || "auto"),
    destinatario: exemplo ? "simples_nacional" : el("destinatario").value,
  });
  if (!exemplo) parametros.set("parecer", "posterior");
  if (!exemplo) for (const campo of camposCadastro) parametros.set(campo, el(campo).value);
  const origem = exemplo ? "exemplo" : "revisar";
  ++operacao;
  historicoEstado.textContent = "";
  estado.textContent = "Revisando documento…";
  el("vazio").hidden = true;
  el("relatorio").hidden = true;
  baixar.hidden = true;
  el("imprimir").hidden = true;
  resultadoAtual = null;
  el("revisar").disabled = el("exemplo").disabled = true;
  try {
    const resposta = await fetch("/api/" + origem + "?" + parametros, {
      method: "POST",
      headers: {"Content-Type": "application/xml", "X-Fichas": exemplo || !el("aprofundada").open ? "{}" : encodeURIComponent(JSON.stringify(
        Object.fromEntries(Array.from(el("fichas").querySelectorAll("select")).filter(s => s.value).map(s => [s.dataset.item, s.value]))
      ))},
      body: exemplo ? "" : xml,
    });
    const dados = await resposta.json();
    if (resposta.status === 409 && dados.revisao_existente) {
      estado.textContent = "Revisão já registrada";
      const abrir = document.createElement("button");
      abrir.type = "button";
      abrir.textContent = "Abrir revisão anterior";
      abrir.onclick = () => abrirRevisao({id: dados.revisao_existente});
      erro.replaceChildren(dados.mensagem + " ", abrir);
      erro.hidden = false;
      abrir.focus();
      return;
    }
    if (!resposta.ok) throw new Error(dados.mensagem ?? "Falha na revisão.");
    exibirResultado(dados, exemplo ? "exemplo.xml" : xml.name);
    if (dados.gerar_parecer_apos_revisao) tentarParecer.click();
    if (dados.id_historico) carregarHistorico();
    if (dados.aviso_historico) {
      erro.textContent = dados.aviso_historico;
      erro.hidden = false;
    }
  } catch (falha) {
    estado.textContent = "Revisão interrompida";
    erro.textContent = falha instanceof TypeError ? "Sem conexão com o revisor. Abra Iniciar-Revisor.cmd na pasta do projeto, mantenha a janela aberta e tente novamente." : falha.message;
    erro.hidden = false;
  } finally {
    el("revisar").disabled = el("exemplo").disabled = false;
  }
}

el("form").addEventListener("submit", (evento) => {
  evento.preventDefault();
  revisar(false);
});
el("exemplo").addEventListener("click", () => revisar(true));
carregarHistorico();
el("somente-pendentes").addEventListener("change", filtrarItens);
buscaItens.addEventListener("input", filtrarItens);
baixar.addEventListener("click", () => {
  if (!resultadoAtual) return;
  baixarJSON(resultadoAtual, "revisao-nfe.json");
});

function baixarJSON(dados, nome) {
  const blob = new Blob([JSON.stringify(dados, null, 2)], {type: "application/json"});
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = nome;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function alertasParaGabarito(resultado) {
  const criterios = [];
  for (const alerta of new Set(resultado.alertas_confirmados ?? [])) {
    const decisao = resultado.decisoes_alertas?.[alerta];
    const partes = /^Item (\d+): (.+)$/s.exec(alerta);
    if (partes && ["correto", "divergente"].includes(decisao)) {
      criterios.push({item: Number(partes[1]), trecho: partes[2], decisao});
    }
  }
  return criterios;
}

el("gabarito-cancelar").onclick = () => el("gabarito-dialogo").close();
el("abrir-gabarito").onclick = () => {
  const revisao = resultadoAtual;
  const area = el("gabarito-criterios");
  area.replaceChildren();
  el("gabarito-estado").textContent = "";
  const escolhas = alertasParaGabarito(revisao).map(criterio => {
    const label = document.createElement("label");
    const decisao = criterio.decisao === "correto" ? "XML correto" : "Divergência confirmada";
    label.textContent = "Item " + criterio.item + " · " + decisao + " · " + criterio.trecho;
    const select = document.createElement("select");
    select.add(new Option("Omitir do gabarito", ""));
    select.add(new Option("O motor deve emitir este alerta", "sim"));
    select.add(new Option("O motor deve deixar de emitir este alerta", "nao"));
    label.append(select);
    area.append(label);
    return {criterio, select};
  });
  el("gabarito-baixar").onclick = () => {
    const criterios = escolhas.filter(e => e.select.value).map(({criterio, select}) => ({
      item: criterio.item, campo: "alerta", trecho: criterio.trecho,
      decisao_conferencia: criterio.decisao, esperado: select.value === "sim"
    }));
    if (!criterios.length) {
      el("gabarito-estado").textContent = "Selecione a expectativa para pelo menos um alerta.";
      return;
    }
    const parametros = {
      regime_emitente: revisao.regime_emitente,
      regime_destinatario: revisao.regime_destinatario,
      contexto: revisao.contexto_declarado ?? {},
      fichas: Object.fromEntries(revisao.itens.filter(i => i.ficha_declarada).map(i => [i.numero, i.ficha_declarada]))
    };
    baixarJSON({sha256_xml: revisao.hash_xml, parametros, criterios}, "gabarito-revisao-" + revisao.id_historico + ".json");
    el("gabarito-dialogo").close();
  };
  el("gabarito-dialogo").showModal();
};

function prepararEspelho() {
  const folha = el("espelho");
  folha.replaceChildren();
  const r = resultadoAtual;
  if (r?.status !== "revisada") return;
  function escrever(tag, texto) {
    const linha = document.createElement(tag);
    linha.textContent = texto;
    folha.append(linha);
  }
  const doc = r.documento ?? {};
  escrever("h1", "Espelho de conferência fiscal");
  escrever("p", [doc.numero && "NF-e " + doc.numero, doc.serie && "Série " + doc.serie,
    r.emissao, r.id_historico && "Revisão " + r.id_historico, nomeRevisao].filter(Boolean).join(" · "));
  if (doc.chave) escrever("p", "Chave de acesso · " + doc.chave);
  escrever("p", r.modo_analise === "real" ? "Uso interno · Análise real" : "Uso interno · Demonstração ou revisão anterior");
  const observacoes = new Map();
  function observar(numero, texto) {
    if (!observacoes.has(numero)) observacoes.set(numero, []);
    observacoes.get(numero).push(texto);
  }
  for (const [tipo, mensagens] of [["Erro", r.erros], ["Alerta", r.alertas]]) {
    for (const grupo of agruparMensagens(mensagens ?? [])) {
      const estados = new Map();
      for (const {numero, valor} of grupo.ocorrencias) {
        const decisao = r.decisoes_alertas?.[valor];
        const estado = tipo === "Erro" ? tipo : ({
          correto: "XML confirmado pelo revisor", divergente: "Divergência confirmada"
        }[decisao] ?? (r.alertas_confirmados?.includes(valor) ? "Conferido anteriormente" : "Alerta pendente"));
        if (!estados.has(estado)) estados.set(estado, []);
        if (numero) estados.get(estado).push(numero);
      }
      for (const [estado, numeros] of estados) {
        const alcance = numeros.length > 1 ? "Itens " + numeros.join(", ") + " · " : "";
        observar(numeros.length === 1 ? numeros[0] : "", alcance + estado + " · " + grupo.texto);
      }
    }
  }
  for (const item of r.itens) {
    escrever("h2", "Item " + item.numero + " · " + item.descricao);
    const campos = [["ncm","NCM"],["cest","CEST"],["cfop","CFOP"],["cst","CST"],["csosn","CSOSN"],
      ["cbenef","cBenef"],["base_icms","Base ICMS (R$)"],["aliquota","Alíquota (%)"],
      ["reducao","Redução (%)"],["valor_icms","ICMS (R$)"],["icms_st","ICMS-ST (R$)"],
      ["credito_simples","Crédito do Simples (R$)"]];
    escrever("p", campos.filter(([k]) => item[k] != null).map(([k,label]) => label + " " + item[k]).join(" · "));
    if (item.carga_nominal_xml != null) escrever("p", "Carga nominal calculada pelos percentuais do XML · " + item.carga_nominal_xml + "%");
    if (!r.parecer && item.conferencia_pmpf) {
      const pmpf = pesquisaPrecoSt(item, r.emissao);
      if (pmpf) folha.append(pmpf);
    }
    if (!r.parecer && item.conferencia_base_mva) folha.append(conferenciaMvaSt(item));
    for (const obs of observacoes.get(String(item.numero)) ?? []) escrever("p", obs);
  }
  if (observacoes.has("")) escrever("h2", "Observações gerais e compartilhadas");
  for (const obs of observacoes.get("") ?? []) escrever("p", obs);
  if (r.parecer) {
    escrever("h2", "Parecer · " + (r.origem_parecer ?? "origem não registrada"));
    const parecer = el("parecer").cloneNode(true);
    parecer.removeAttribute("id");
    for (const grupo of parecer.querySelectorAll("details")) grupo.open = true;
    folha.append(parecer);
  }
}

window.addEventListener("beforeprint", prepararEspelho);
el("imprimir").onclick = () => {
  prepararEspelho();
  window.print();
};

const temaPainel = document.getElementById("tema-painel");
function aplicarTema(tema) {
  if (tema === "dark" || tema === "light") document.documentElement.dataset.theme = tema;
  else delete document.documentElement.dataset.theme;
}
try {
  const salvo = localStorage.getItem("revisor.tema");
  if (salvo === "light" || salvo === "dark") temaPainel.value = salvo;
} catch { /* O painel funciona sem armazenamento. */ }
aplicarTema(temaPainel.value);
temaPainel.addEventListener("change", () => {
  aplicarTema(temaPainel.value);
  try { localStorage.setItem("revisor.tema", temaPainel.value); }
  catch { /* Mantém a escolha durante a sessão da página. */ }
});
