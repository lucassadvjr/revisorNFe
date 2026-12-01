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
      const horario = new Date(registro.criada_em).toLocaleString("pt-BR", {dateStyle: "short", timeStyle: "short"});
      const titulo = document.createElement("strong");
      titulo.textContent = (registro.numero ? "NF " + registro.numero : "Revisão " + registro.id) +
        (registro.emitente ? " · " + registro.emitente : "");
      const detalhe = document.createElement("span");
      detalhe.className = "hint";
      detalhe.textContent = `Revisão ${registro.id} · ${horario} · emitente ${registro.uf_emitente}`;
      const selos = document.createElement("span");
      selos.className = "selos";
      if (registro.erros) selos.append(selo(registro.erros + " divergência(s)", "erro"));
      if (registro.pendentes) selos.append(selo(registro.pendentes + " pendente(s)", "aviso"));
      if (registro.erros === 0 && registro.pendentes === 0) selos.append(selo("Sem pendências", "ok"));
      botao.append(titulo, detalhe, selos);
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
function descreverPerfil(perfil) {
  const data = perfil?.atualizado_em ? new Date(perfil.atualizado_em).toLocaleDateString("pt-BR") : "";
  return [perfil?.revisao_origem && "revisão #" + perfil.revisao_origem, data].filter(Boolean).join(", ");
}

async function carregarPerfis(xml, emitenteCnpj, destinatarioCnpj) {
  for (const id of ["perfil-destinatario", "perfil-fornecedor"]) el(id).hidden = true;
  if (!/^[0-9]{14}$/.test(emitenteCnpj) || !/^[0-9]{14}$/.test(destinatarioCnpj)) return;
  try {
    const resposta = await fetch(`/api/perfis/${emitenteCnpj}/${destinatarioCnpj}`);
    if (!resposta.ok || xmlSelecionado() !== xml) return;
    const {destinatario, fornecedor} = await resposta.json();
    const rotulos = {regime: el("destinatario"), finalidade: el("finalidade")};
    const usados = [];
    for (const [campo, controle] of Object.entries(rotulos)) {
      if (destinatario?.[campo] && [...controle.options].some(o => o.value === destinatario[campo])) {
        controle.value = destinatario[campo];
        usados.push(controle.selectedOptions[0].textContent.split(" (")[0].split(" —")[0]);
      }
    }
    if (usados.length) {
      el("perfil-destinatario").textContent = "Preenchido com o último registro desta loja (" +
        descreverPerfil(destinatario) + "): " + usados.join(" · ") + ". Altere se mudou.";
      el("perfil-destinatario").hidden = false;
    }
    const fornecedorUsado = [];
    if (fornecedor?.atividade) { el("atividade").value = fornecedor.atividade; fornecedorUsado.push(el("atividade").selectedOptions[0].textContent); }
    if (fornecedor?.cnae && !el("cnae").value) { el("cnae").value = fornecedor.cnae; fornecedorUsado.push("CNAE " + fornecedor.cnae); }
    if (fornecedorUsado.length) {
      el("perfil-fornecedor").textContent = "Declarado em revisão anterior deste fornecedor (" +
        descreverPerfil(fornecedor) + "): " + fornecedorUsado.join(" · ") + ".";
      el("perfil-fornecedor").hidden = false;
    }
  } catch { /* O formulário segue utilizável sem perfis. */ }
}

async function prepararArquivo() {
  cnpjSelecionado = "";
  el("finalidade").value = "";
  for (const id of ["perfil-destinatario", "perfil-fornecedor"]) el(id).hidden = true;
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
    await carregarPerfis(xml, cnpjSelecionado, inf.querySelector("dest > CNPJ")?.textContent.trim() || "");
    if (xmlSelecionado() !== xml) return;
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

// Mantém o texto do achado e troca URLs longas por links curtos para a fonte oficial.
function textoComFontes(texto) {
  const span = document.createElement("span");
  span.className = "texto-apontamento";
  const partes = texto.split(/(https?:\/\/\S+)/);
  const fontes = [];
  for (const parte of partes) {
    if (/^https?:\/\//.test(parte)) fontes.push(parte.replace(/[.,;)]+$/, ""));
    else if (parte.trim()) span.append(parte.trim() + " ");
  }
  for (const url of fontes) {
    const link = document.createElement("a");
    link.className = "fonte";
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const nome = decodeURIComponent(url.split("/").pop() || url).replace(/\.aspx$/i, "").replace(/[_-]/g, " ");
    link.textContent = "Fonte: " + (/an2art0*(\d+)/i.exec(url) ? "art. " + /an2art0*(\d+)/i.exec(url)[1] + " do Anexo II" : nome);
    link.title = url;
    span.append(link, " ");
  }
  return span;
}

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
    item.append(textoComFontes(grupo.texto));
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
        const decisao = sugestao.decisao === "correto" ? "XML considerado correto" : "divergência confirmada";
        const motivo = sugestao.resposta ? ` — “${sugestao.resposta}”` : "";
        memoria.textContent = `Mesmo produto deste fornecedor: ${decisao} na revisão #${sugestao.origem.revisao}, item ${sugestao.origem.item} (${data})${motivo}. Confira e registre.`;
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
  exibirEntrada(resultado);
  el("total-conferidos").textContent = feitos.size;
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

// O código estável do achado (regras.py) decide a pergunta; o texto só é usado em revisões antigas.
function codigoAlerta(texto) {
  const achados = resultadoAtual?.achados ?? [];
  return achados.find(a => a.mensagem === texto || a.mensagem?.endsWith(": " + texto))?.codigo ?? null;
}

function categoriaAlerta(texto) {
  const codigo = codigoAlerta(texto);
  if (codigo) {
    if (codigo === "ART39_HIPOTESE") return "art39";
    if (codigo === "PREDBC_INVERTIDO") return "predbc";
    if (codigo === "ALIQUOTA_INTERESTADUAL_DIVERGE") return "origem";
    if (codigo === "ST_ENTRADA_SEM_RETENCAO") return "st_entrada";
    if (codigo.startsWith("CEST")) return "cest";
    if (codigo.startsWith("CBENEF") || codigo.startsWith("CESTA")) return "cbenef";
    if (codigo.startsWith("REGIME") || codigo === "ART39_DESTINATARIO_PENDENTE") return "regime";
    if (["ART39_DADOS_INSUFICIENTES", "CARGA_DADOS_INSUFICIENTES"].includes(codigo)) return "carga";
    return "geral";
  }
  if (/Hipótese SP020390/i.test(texto)) return "art39";
  if (/CEST/i.test(texto)) return "cest";
  if (/cBenef|benefício/i.test(texto)) return "cbenef";
  if (/regime|Simples/i.test(texto)) return "regime";
  if (/comparar a carga/i.test(texto)) return "carga";
  return "geral";
}

function orientarConferencia(texto) {
  const inciso = texto.match(/inciso ([IVX]+)/i)?.[1];
  switch (categoriaAlerta(texto)) {
    case "art39": return {
      pergunta: "A descrição da ficha técnica corresponde à mercadoria prevista no inciso " + (inciso ?? "indicado") + "?",
      motivo: "O art. 39 trata de saídas internas de produtos alimentícios especificados. O NCM e a carga de 12% são indícios para essa verificação.",
      fonte: "https://legislacao.fazenda.sp.gov.br/Paginas/an2art039.aspx"
    };
    case "predbc": return {pergunta: "A carga efetiva corresponde ao benefício que o fornecedor declarou?",
      motivo: "O ICMS destacado confere com vBC × pICMS, mas o pRedBC traz a base aplicada. A decisão é sobre a carga, não sobre o campo."};
    case "origem": return {pergunta: "A origem declarada confere com a mercadoria e a FCI?",
      motivo: "A alíquota interestadual de 4% depende da origem (importado ou conteúdo de importação acima de 40%)."};
    case "st_entrada": return {pergunta: "A mercadoria está sujeita à ST em SP na data da entrada?",
      motivo: "O item tem CEST e veio de outra UF sem retenção. Se houver ST em SP, o recolhimento pode caber à loja."};
    case "cest": return {pergunta: "Qual descrição do catálogo de CEST corresponde à mercadoria?",
      motivo: "O Revisor compara o NCM e o CEST do XML. A descrição e o segmento distinguem os candidatos."};
    case "cbenef": return {pergunta: "Qual dispositivo sustenta o código de benefício para este produto e esta operação?",
      motivo: "Localizar o código na tabela é uma etapa. A descrição do produto e as condições da operação decidem a aplicação."};
    case "regime": return {pergunta: "Qual era o regime do estabelecimento na data de emissão?",
      motivo: "O regime usado na revisão pode alterar o resultado desta conferência."};
    default: return {pergunta: "Qual dado permite esclarecer este apontamento?", motivo: texto.split(/https?:/)[0].trim()};
  }
}

function opcoesConferencia(texto, item) {
  const pendente = "Ainda não tenho documentação suficiente.";
  switch (categoriaAlerta(texto)) {
    case "art39": return ["A ficha confirma a descrição prevista no inciso.",
      "A descrição da ficha difere da prevista no inciso.", "Há outro benefício fiscal a verificar para esta operação.", pendente];
    case "predbc": return ["A carga efetiva corresponde ao benefício declarado; só o pRedBC está preenchido errado.",
      "A carga efetiva não corresponde ao benefício declarado.", "Solicitei ao fornecedor a correção ou a carta de correção.", pendente];
    case "origem": return ["A FCI ou o cadastro confirma a origem declarada.", "A origem declarada não confere com a mercadoria.", pendente];
    case "st_entrada": return ["A mercadoria não está sujeita à ST em SP nesta data.",
      "A mercadoria está sujeita à ST; o recolhimento na entrada foi providenciado.", pendente];
    case "cest": {
      const candidatos = [...new Set([...(item.referencias_cest ?? []), ...(item.candidatos_cest ?? [])])];
      return [...candidatos.map(c => "Correspondência indicada no catálogo: " + c),
        "Nenhuma das referências consultadas corresponde à mercadoria.", pendente];
    }
    case "cbenef": return ["O documento consultado sustenta o benefício declarado.",
      "O documento consultado indica tratamento diferente do declarado.", pendente];
    case "regime": return ["Optante pelo Simples Nacional na emissão.", "MEI na emissão.", "Regime normal na emissão.", pendente];
    case "carga": return ["O XML contém a alíquota e a redução. Solicito revisão da leitura.",
      "O XML não traz os dois percentuais necessários.", pendente];
    default: return ["Conferi a documentação e ela confirma o dado do XML.", "A documentação consultada diverge do XML.", pendente];
  }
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

function pendenciasPorItem(resultado) {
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

function selo(texto, tom) {
  const marca = document.createElement("span");
  marca.className = "selo";
  marca.dataset.tom = tom;
  marca.textContent = texto;
  return marca;
}

function exibirEntrada(resultado) {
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
  const pendencias = pendenciasPorItem(resultado);
  const grupos = new Map();
  for (const item of orientacao.itens) {
    const chave = JSON.stringify([item.fornecedor, item.cfop_entrada, item.motivo, item.credito,
      item.conferir.filter(c => !c.startsWith("Quantidade"))]);
    if (!grupos.has(chave)) grupos.set(chave, {item, numeros: []});
    grupos.get(chave).numeros.push(item.numero);
  }
  const corpo = document.createDocumentFragment();
  for (const {item, numeros} of grupos.values()) {
    const linha = document.createElement("tr");
    const celulaItens = document.createElement("td");
    const rotulo = document.createElement("strong");
    rotulo.textContent = numeros.length > 1 ? "Itens " + numeros.join(", ") : "Item " + numeros[0];
    celulaItens.append(rotulo);
    if (numeros.length === 1) {
      const descricao = document.createElement("span");
      descricao.className = "descricao-curta";
      descricao.textContent = item.descricao;
      celulaItens.append(descricao);
    }
    const soma = numeros.map(n => pendencias.get(n)).filter(Boolean)
      .reduce((a, b) => ({erros: a.erros + b.erros, pendentes: a.pendentes + b.pendentes, divergentes: a.divergentes + b.divergentes}),
        {erros: 0, pendentes: 0, divergentes: 0});
    const situacao = document.createElement("span");
    situacao.className = "selos";
    if (soma.erros || soma.divergentes) situacao.append(selo((soma.erros + soma.divergentes) + " divergência(s)", "erro"));
    if (soma.pendentes) situacao.append(selo(soma.pendentes + " pendente(s)", "aviso"));
    if (!soma.erros && !soma.divergentes && !soma.pendentes) situacao.append(selo("Sem pendências", "ok"));
    celulaItens.append(situacao);
    const declarado = document.createElement("td");
    declarado.className = "codigo";
    declarado.textContent = item.fornecedor;
    const entrada = document.createElement("td");
    const cfop = document.createElement("strong");
    cfop.className = "cfop-entrada";
    cfop.textContent = item.cfop_entrada ? "CFOP " + item.cfop_entrada : "CFOP a definir";
    const motivo = document.createElement("p");
    motivo.textContent = item.motivo;
    const credito = document.createElement("p");
    credito.className = "credito";
    credito.textContent = item.credito;
    entrada.append(cfop, motivo, credito);
    const conferir = document.createElement("td");
    const lista = document.createElement("ul");
    for (const texto of item.conferir) {
      if (numeros.length > 1 && texto.startsWith("Quantidade")) continue;
      const li = document.createElement("li");
      li.textContent = texto;
      lista.append(li);
    }
    conferir.append(lista);
    for (const [celula, titulo] of [[celulaItens, "Itens"], [declarado, "Fornecedor declarou"],
      [entrada, "Entrada na loja"], [conferir, "Conferir no pedido"]]) celula.dataset.rotulo = titulo;
    linha.append(celulaItens, declarado, entrada, conferir);
    corpo.append(linha);
  }
  el("entrada-grupos").replaceChildren(corpo);
}

function exibirCobertura(resultado) {
  const avisos = resultado.avisos_cobertura ?? [];
  el("secao-cobertura").hidden = !avisos.length;
  el("qtd-cobertura").textContent = avisos.length;
  el("lista-cobertura").replaceChildren(...avisos.map(texto => {
    const li = document.createElement("li");
    li.textContent = texto;
    return li;
  }));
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
  exibirCobertura(resultado);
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
  el("total-erros").toggleAttribute("data-zero", !resultado.erros.length);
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
            "% × (1 − " + (item.reducao ?? 0) + "/100) = " + item.carga_nominal_xml + "%.";
          detalhes.append(memoria);
        }
        const carga = item.conferencia_carga;
        if (carga) {
          const efetiva = document.createElement("p");
          efetiva.dataset.situacao = carga.estado === "coerente" ? "verificado" : "divergente";
          efetiva.textContent = "Carga efetiva: vICMS R$ " + item.valor_icms + " ÷ base integral R$ " + carga.base_integral +
            " = " + carga.carga_efetiva + "%" + (carga.estado === "coerente" ? " (coincide com a declarada)."
              : carga.estado === "predbc_invertido" ? ". A base aplicada é " + carga.base_aplicada_percentual +
                "% da integral: o pRedBC coerente seria " + carga.predbc_esperado + "%." : " (diverge da declarada).");
          detalhes.append(efetiva);
        }
        const interestadual = item.conferencia_aliquota_interestadual;
        if (interestadual) {
          const p = document.createElement("p");
          p.textContent = "Alíquota interestadual: origem " + interestadual.origem + " · XML " + interestadual.pICMS +
            "% · esperada " + interestadual.esperada + "%.";
          detalhes.append(p);
        }
        if (item.pedido) {
          const p = document.createElement("p");
          p.textContent = "Pedido de compra (xPed) " + item.pedido + (item.item_pedido ? " · item " + item.item_pedido : "");
          detalhes.append(p);
        }
        if (item.ibscbs && Object.keys(item.ibscbs).length) {
          const p = document.createElement("p");
          p.textContent = "IBS/CBS (informativo) · " + Object.entries(item.ibscbs).map(([k, v]) => k + " " + v).join(" · ");
          detalhes.append(p);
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
  if (!exemplo) parametros.set("finalidade", el("finalidade").value);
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
    if (item.carga_efetiva_xml != null) escrever("p", "Carga efetiva (vICMS ÷ base integral) · " + item.carga_efetiva_xml + "%");
    const entrada = r.orientacao_entrada?.itens?.find(e => e.numero === item.numero);
    if (entrada) escrever("p", "Entrada · " + (entrada.cfop_entrada ? "CFOP " + entrada.cfop_entrada : "CFOP a definir") + " · " + entrada.credito);
    if (!r.parecer && item.conferencia_pmpf) {
      const pmpf = pesquisaPrecoSt(item, r.emissao);
      if (pmpf) folha.append(pmpf);
    }
    if (!r.parecer && item.conferencia_base_mva) folha.append(conferenciaMvaSt(item));
    for (const obs of observacoes.get(String(item.numero)) ?? []) escrever("p", obs);
  }
  if (observacoes.has("")) escrever("h2", "Observações gerais e compartilhadas");
  for (const obs of observacoes.get("") ?? []) escrever("p", obs);
  if (r.avisos_cobertura?.length) {
    escrever("h2", "Limites desta revisão");
    for (const aviso of r.avisos_cobertura) escrever("p", aviso);
  }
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
