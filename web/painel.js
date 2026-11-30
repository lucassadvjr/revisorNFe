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
const estadosSugestao = new Map();
let casosPorItemAtual = new Map();
let sugestoesPorItemAtual = new Map();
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
let xmlColado;
function xmlSelecionado() {
  return xmlColado || arquivo.files[0];
}
el("xml-colado").addEventListener("input", (evento) => {
  const texto = evento.target.value.trim();
  arquivo.value = "";
  const utf8 = texto.replace(/^(<\?xml\s+[^?]*?encoding\s*=\s*)(["'])[^"']*\2/i, '$1"UTF-8"');
  xmlColado = texto ? new File([utf8], "NF-e colada.xml", {type: "application/xml"}) : null;
  consultaAtual = prepararArquivo();
});
arquivo.addEventListener("change", () => {
  xmlColado = null;
  el("xml-colado").value = "";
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
    const numeros = grupo.numeros.filter(n =>
      (!el("somente-pendentes").checked || pendentes.has(n)) &&
      (!el("somente-sugestao").checked || sugestoesPorItemAtual.has(Number(n))));
    grupo.linha.hidden = !numeros.length || !termos.every(t => (grupo.texto + " " + numeros.join(" ")).includes(t));
    grupo.linha.cells[0].textContent = numeros.join(", ");
    if (grupo.indicadorHistorico) {
      const indicador = grupo.indicadorHistorico;
      const casos = Number(indicador.dataset.casos);
      const sugestoes = numeros.reduce((total, n) => total + (sugestoesPorItemAtual.get(Number(n)) ?? 0), 0);
      const resumo = `${casos} ${casos === 1 ? "caso" : "casos"} · ${sugestoes} ${sugestoes === 1 ? "sugestão" : "sugestões"} · ${indicador.dataset.nivel}`;
      indicador.textContent = resumo;
      indicador.setAttribute("aria-label", resumo + ". Abrir comparação do item.");
      grupo.linha.cells[0].append(indicador);
    }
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
dialogo.addEventListener("cancel", evento => {
  if (el("salvar-conferencia").disabled) evento.preventDefault();
});
function chaveSugestao(sugestao) {
  return JSON.stringify([sugestao.alerta, sugestao.decisao, sugestao.resposta ?? "",
    sugestao.origem?.revisao ?? sugestao.revisao_id ?? "", sugestao.origem?.item ?? sugestao.item_historico ?? ""]);
}

function indexarSugestoes(resultado) {
  const indice = new Map();
  const origensExplicitas = new Set();
  const chaveOrigem = (alerta, revisao, item, decisao) =>
    JSON.stringify([alerta, String(revisao ?? ""), String(item ?? ""), decisao]);
  const adicionar = (sugestao) => {
    if (!sugestao?.alerta || !["correto", "divergente"].includes(sugestao.decisao)) return;
    const lista = indice.get(sugestao.alerta) ?? [];
    lista.push(sugestao);
    indice.set(sugestao.alerta, lista);
  };
  for (const sugestao of resultado.sugestoes_memoria ?? []) {
    adicionar({...sugestao, nivel: sugestao.nivel ?? "fiscal_igual"});
    origensExplicitas.add(chaveOrigem(sugestao.alerta, sugestao.origem?.revisao,
      sugestao.origem?.item, sugestao.decisao));
  }
  // Compatibilidade com revisões salvas antes do contrato de sugestões_memoria.
  for (const caso of resultado.casos_semelhantes ?? []) {
    if (caso.nivel && caso.nivel !== "fiscal_igual") continue;
    if (caso.metodo !== "impressao" || caso.decisao_pendente_de_confirmacao !== true) continue;
    for (const conferencia of caso.conferencias ?? []) {
      if (!["correto", "divergente"].includes(conferencia.decisao)) continue;
      const alerta = `Item ${caso.item}: ${conferencia.alerta}`;
      if (origensExplicitas.has(chaveOrigem(alerta, caso.revisao_id, caso.item_historico, conferencia.decisao))) continue;
      adicionar({alerta, codigo: conferencia.codigo, decisao: conferencia.decisao,
        resposta: conferencia.resposta ?? "", criada_em: caso.emissao,
        regra_atual_versao: conferencia.regra_atual_versao ?? caso.regra_atual_versao,
        versao_decisao: conferencia.versao_decisao ?? conferencia.versao_regra ?? caso.versao_decisao,
        dados_versao: conferencia.dados_versao ?? caso.dados_versao,
        diferencas: caso.diferencas, diferencas_xml: caso.diferencas_xml,
        impressao: caso.impressao, item_historico_dados: caso.item_historico_dados,
        origem: {revisao: caso.revisao_id, item: caso.item_historico}, nivel: "fiscal_igual"});
    }
  }
  return indice;
}

function serializarEstavel(valor) {
  if (Array.isArray(valor)) return `[${valor.map(serializarEstavel).join(",")}]`;
  if (valor && typeof valor === "object") return `{${Object.keys(valor).sort().map(chave =>
    `${JSON.stringify(chave)}:${serializarEstavel(valor[chave])}`).join(",")}}`;
  return JSON.stringify(valor);
}

function compararVersoesSugestao(sugestao) {
  const usada = sugestao.versao_decisao ?? sugestao.versao_regra;
  const atual = sugestao.regra_atual_versao;
  const regraMudou = usada != null && atual != null && serializarEstavel(usada) !== serializarEstavel(atual);
  const usadaDados = sugestao.dados_versao?.usada ?? sugestao.dados_versao?.decisao ?? sugestao.dados_versao;
  const atualDados = sugestao.dados_versao?.atual ?? resultadoAtual?.dados_versao ?? resultadoAtual?.versoes_dados;
  const dadosMudaram = usadaDados != null && atualDados != null &&
    serializarEstavel(usadaDados) !== serializarEstavel(atualDados);
  return {regraMudou, dadosMudaram, mudou: regraMudou || dadosMudaram, usada, atual, usadaDados, atualDados};
}

function montarLinhasEvidencia(sugestao, grupo) {
  const diferencas = new Map();
  for (const diferenca of sugestao.diferencas ?? []) {
    if (diferenca?.campo) diferencas.set(String(diferenca.campo), diferenca);
  }
  for (const [campo, valores] of Object.entries(sugestao.diferencas_xml ?? {})) {
    diferencas.set(campo, {campo, atual: valores?.atual, anterior: valores?.anterior});
  }
  const campos = new Set(diferencas.keys());
  const impressao = sugestao.impressao;
  if (Array.isArray(impressao)) {
    for (const campo of impressao) campos.add(typeof campo === "string" ? campo : campo?.campo);
  } else if (impressao && typeof impressao === "object") {
    for (const campo of Object.keys(impressao)) campos.add(campo);
  }
  campos.delete(undefined);
  const numero = /^Item (\d+):/.exec(sugestao.alerta)?.[1] ?? grupo.ocorrencias.find(o => o.numero)?.numero;
  const itemAtual = resultadoAtual?.itens?.find(item => String(item.numero) === numero) ?? {};
  const itemAnterior = sugestao.item_historico_dados ?? sugestao.anterior ?? {};
  const aliases = {"CST/CSOSN": ["cst", "csosn"], "CNPJ do emitente": ["cnpj_emitente"],
    "pICMS": ["aliquota", "pICMS"], "pRedBC": ["reducao", "pRedBC"]};
  const obter = (origem, campo, tipo) => {
    const diff = diferencas.get(campo);
    if (diff && tipo in diff) return diff[tipo];
    const chave = aliases[campo] ?? [campo];
    for (const nome of chave) if (origem?.[nome] != null) return origem[nome];
    const nomes = {ncm: "NCM", cest: "CEST", cfop: "CFOP", cst: "CST", csosn: "CSOSN", cbenef: "cBenef"};
    const canonico = Object.entries(nomes).find(([, rotulo]) => rotulo.toLowerCase() === String(campo).toLowerCase())?.[0];
    return canonico && origem?.[canonico] != null ? origem[canonico] : undefined;
  };
  return [...campos].filter(Boolean).map(campo => {
    const atual = obter(itemAtual, campo, "atual") ?? obter(sugestao.atual, campo, "atual");
    const anterior = obter(itemAnterior, campo, "anterior") ?? obter(sugestao.anterior, campo, "anterior");
    const correspondeu = Array.isArray(impressao) ? impressao.some(v => (typeof v === "string" ? v : v?.campo) === campo)
      : Boolean(impressao && Object.hasOwn(impressao, campo));
    const diferente = diferencas.has(campo) || (atual != null && anterior != null && String(atual) !== String(anterior));
    return {campo, atual, anterior, estado: diferente ? "Diferente" : correspondeu ? "✓ Igual" : "Sem comparação"};
  });
}

function formatarVersao(valor) {
  if (valor == null) return "não informada";
  return typeof valor === "string" ? valor : serializarEstavel(valor);
}

function sugestoesDoGrupo(grupo) {
  const ocorrencias = new Set(grupo.ocorrencias.map(o => o.valor));
  const sugestoes = [];
  for (const alerta of ocorrencias) for (const sugestao of resultadoAtual?.indiceSugestoes?.get(alerta) ?? []) {
    if (!sugestoes.some(s => chaveSugestao(s) === chaveSugestao(sugestao))) sugestoes.push(sugestao);
  }
  return sugestoes;
}

function conferirGrupo(grupo, confirmar, sugestao = null) {
  const resultado = resultadoAtual;
  const sugestoesPorAlerta = new Map(sugestao?.registros?.map(registro => [registro.alerta, registro]));
  const opcoes = el("opcoes-alerta");
  opcoes.replaceChildren();
  el("escolha-decisao").hidden = !confirmar || Boolean(sugestao);
  const textoMemoria = el("resposta-memoria");
  const rotuloMemoria = el("resposta-memoria-label");
  rotuloMemoria.hidden = !sugestao;
  textoMemoria.value = sugestao?.resposta ?? "";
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
  if (sugestao) {
    el("decisao").value = sugestao.decisao;
    for (const check of opcoes.querySelectorAll("input[type=checkbox]")) {
      check.disabled = !sugestoesPorAlerta.has(check.value);
      check.checked = !check.disabled;
    }
    const fora = sugestao.fora ?? 0;
    el("status-conferencia").textContent = fora
      ? `${fora} ${fora === 1 ? "alerta ficou" : "alertas ficaram"} de fora porque não têm esta mesma sugestão.`
      : "Confira os itens selecionados e confirme para gravar.";
  }
  const fundamento = el("resposta-conferencia");
  el("escolha-resposta").hidden = !confirmar || Boolean(sugestao);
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
  if (!sugestao) atualizarFundamentos();
  const anteriores = grupo.ocorrencias.map(o => resultado.respostas_conferencia?.[o.valor] || resultado.informacoes_usuario?.[o.valor]);
  if (anteriores[0] && anteriores.every(v => v === anteriores[0]) &&
      [...fundamento.options].some(o => o.value === anteriores[0])) fundamento.value = anteriores[0];
  opcoes.onchange = sugestao ? null : atualizarFundamentos;
  if (confirmar) el("pergunta").textContent = grupo.lote ? "Qual decisão se aplica aos alertas selecionados?" : orientarConferencia(grupo.texto).pergunta;
  const salvar = el("salvar-conferencia");
  salvar.textContent = sugestao ? "Confirmar e gravar sugestão" : confirmar ? "Registrar decisão" : "Reabrir";
  salvar.onclick = async () => {
    const alertas = Array.from(opcoes.querySelectorAll("input:checked:not(:disabled)"), c => c.value);
    if (!alertas.length) { el("status-conferencia").textContent = "Selecione ao menos uma ocorrência."; return; }
    const decisao = sugestao?.decisao ?? el("decisao").value;
    if (confirmar && !decisao) { el("status-conferencia").textContent = "Escolha o resultado da conferência."; return; }
    salvar.disabled = true;
    el("cancelar-conferencia").disabled = true;
    const respostaSalva = confirmar ? (sugestao ? textoMemoria.value.trim() : fundamento.value) : "";
    const confirmadosAntes = new Set(resultado.alertas_confirmados ?? []);
    const anterior = {
      alertas: new Map(alertas.map(alerta => [alerta, {
        confirmado: confirmadosAntes.has(alerta),
        tinhaDecisao: Object.hasOwn(resultado.decisoes_alertas ?? {}, alerta),
        decisao: resultado.decisoes_alertas?.[alerta],
        tinhaResposta: Object.hasOwn(resultado.respostas_conferencia ?? {}, alerta),
        resposta: resultado.respostas_conferencia?.[alerta]
      }])),
      estadoParecer: resultado.estado_validacao_parecer,
      estadosSugestao: new Map()
    };
    const registrarLocalmente = () => {
      const feitos = new Set(resultado.alertas_confirmados);
      for (const alerta of alertas) { if (confirmar) feitos.add(alerta); else feitos.delete(alerta); }
      resultado.alertas_confirmados = [...feitos];
      resultado.decisoes_alertas ??= {};
      resultado.respostas_conferencia ??= {};
      for (const alerta of alertas) {
        if (confirmar) {
          resultado.decisoes_alertas[alerta] = decisao;
          resultado.respostas_conferencia[alerta] = respostaSalva;
        } else {
          delete resultado.decisoes_alertas[alerta];
          delete resultado.respostas_conferencia[alerta];
        }
      }
      for (const alerta of alertas) {
        const registros = sugestao ? [sugestoesPorAlerta.get(alerta)] :
          resultado.indiceSugestoes?.get(alerta) ?? [];
        for (const registro of registros) {
          const chave = chaveSugestao(registro);
          const estado = estadosSugestao.get(chave);
          if (!sugestao && estado !== "Aceita") continue;
          anterior.estadosSugestao.set(chave, estado);
          if (sugestao) estadosSugestao.set(chave, "Aceita");
          else estadosSugestao.delete(chave);
        }
      }
      if (resultado.parecer) resultado.estado_validacao_parecer = "desatualizado";
    };
    try {
      registrarLocalmente();
      if (resultadoAtual === resultado) {
        mostrarAlertas(resultado);
        if (resultado.parecer) exibirParecer(resultado);
        el("status-conferencia").textContent = "Salvando a conferência…";
      }
      if (resultado.id_historico) {
        const resposta = await fetch("/api/historico/" + resultado.id_historico + "/conferencia", {
          method: "POST", headers: {"Content-Type": "application/json"},
          body: JSON.stringify({confirmar, alertas, resposta: respostaSalva, decisao: confirmar ? decisao : undefined})
        });
        if (!resposta.ok) throw new Error();
      }
      if (resultadoAtual === resultado) {
        mostrarAlertas(resultado);
        if (resultado.parecer) exibirParecer(resultado);
      }
      if (confirmar) {
        const itens = new Set(alertas.map(alerta => /^Item (\d+):/.exec(alerta)?.[1]).filter(Boolean));
        const quantidade = itens.size || alertas.length;
        const resultadoTexto = decisao === "correto" ? "corretos" : "divergentes";
        el("estado-conferencias").textContent = `${quantidade} ${quantidade === 1 ? "item marcado" : "itens marcados"} como ${resultadoTexto}.`;
      } else {
        el("estado-conferencias").textContent = `${alertas.length} ${alertas.length === 1 ? "conferência reaberta" : "conferências reabertas"}.`;
      }
      dialogo.close();
    } catch {
      const feitos = new Set(resultado.alertas_confirmados ?? []);
      resultado.decisoes_alertas ??= {};
      resultado.respostas_conferencia ??= {};
      for (const [alerta, estado] of anterior.alertas) {
        if (estado.confirmado) feitos.add(alerta); else feitos.delete(alerta);
        if (estado.tinhaDecisao) resultado.decisoes_alertas[alerta] = estado.decisao;
        else delete resultado.decisoes_alertas[alerta];
        if (estado.tinhaResposta) resultado.respostas_conferencia[alerta] = estado.resposta;
        else delete resultado.respostas_conferencia[alerta];
      }
      resultado.alertas_confirmados = [...feitos];
      resultado.estado_validacao_parecer = anterior.estadoParecer;
      for (const [chave, estado] of anterior.estadosSugestao) {
        if (estado) estadosSugestao.set(chave, estado);
        else estadosSugestao.delete(chave);
      }
      if (resultadoAtual === resultado) {
        mostrarAlertas(resultado);
        if (resultado.parecer) exibirParecer(resultado);
      }
      el("status-conferencia").textContent = "Falha ao salvar. A conferência foi desfeita; tente novamente.";
    }
    finally {
      salvar.disabled = false;
      el("cancelar-conferencia").disabled = false;
    }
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

function preencherLista(id, valores) {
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
    if (id !== "erros") {
      if (["alertas", "lista-confirmados", "lista-divergentes"].includes(id)) {
        const sugestoes = sugestoesDoGrupo(grupo);
        const gruposSugestao = new Map();
        for (const sugestao of sugestoes) {
          const estadoLocal = estadosSugestao.get(chaveSugestao(sugestao));
          if (id !== "alertas" && estadoLocal !== "Aceita") continue;
          const versoes = compararVersoesSugestao(sugestao);
          const estado = versoes.mudou ? "Desatualizada" : estadoLocal ?? "Pendente";
          const chave = JSON.stringify([sugestao.decisao, sugestao.resposta ?? "",
            sugestao.nivel, estado, versoes.usada, versoes.atual, versoes.usadaDados, versoes.atualDados]);
          const subgrupo = gruposSugestao.get(chave) ?? {sugestao, estado, versoes, registros: new Map()};
          if (!subgrupo.registros.has(sugestao.alerta)) subgrupo.registros.set(sugestao.alerta, sugestao);
          gruposSugestao.set(chave, subgrupo);
        }
        const cartoes = document.createElement("div");
        cartoes.className = "cartoes-sugestao";
        for (const {sugestao, estado, versoes, registros} of gruposSugestao.values()) {
          const alertas = [...registros.keys()];
          const cartao = document.createElement("section");
          cartao.className = "cartao-sugestao";
          cartao.setAttribute("aria-label", "Sugestão de decisão anterior");
          const nivel = sugestao.nivel ?? "fiscal_igual";
          const podeAplicar = nivel === "fiscal_igual" && !versoes.mudou;
          const titulo = document.createElement("strong");
          const rotuloNivel = nivel === "fiscal_igual" ? "✓ Mesmos fatos fiscais" :
            nivel === "produto_igual_fiscal_diferente" ? "↔ Mesmo produto, fiscal diferente" : "• Apenas parecido";
          titulo.textContent = `${rotuloNivel} · Decisão anterior: ${sugestao.decisao === "correto" ? "correto" : "divergente"}`;
          const estadoEl = document.createElement("span");
          estadoEl.className = "estado-sugestao";
          estadoEl.textContent = estado;
          const origem = document.createElement("p");
          const rev = sugestao.origem?.revisao ?? sugestao.revisao_id;
          const numero = sugestao.origem?.item ?? sugestao.item_historico;
          origem.append(`Veio da revisão #${rev ?? "?"}${numero ? `, item ${numero}` : ""}${sugestao.criada_em ? ` · ${sugestao.criada_em}` : ""} `);
          if (rev) {
            const link = document.createElement("button");
            link.type = "button"; link.className = "subtle"; link.textContent = "Abrir origem";
            link.onclick = () => abrirRevisao({id: rev});
            origem.append(link);
          }
          if (versoes.mudou) {
            const aviso = document.createElement("p");
            aviso.className = "aviso-sugestao-desatualizada";
            aviso.setAttribute("role", "note");
            const data = sugestao.criada_em ? ` de ${sugestao.criada_em}` : " anterior";
            aviso.textContent = versoes.regraMudou && versoes.dadosMudaram
              ? `A regra e os dados de referência mudaram desde a decisão${data}. Confira antes de reaproveitar.`
              : versoes.regraMudou
              ? `A regra mudou desde a decisão${data}. Confira antes de reaproveitar.`
              : `Os dados de referência mudaram desde a decisão${data}. Confira antes de reaproveitar.`;
            cartao.append(aviso);
          }
          const resposta = document.createElement("p");
          const textoResposta = sugestao.resposta;
          resposta.textContent = textoResposta ? `Justificativa anterior: ${textoResposta}` : "Sem justificativa registrada anteriormente.";
          const evidencia = document.createElement("details");
          evidencia.className = "evidencia-sugestao";
          const resumoEvidencia = document.createElement("summary");
          resumoEvidencia.textContent = "Por que posso reaproveitar";
          evidencia.append(resumoEvidencia);
          const linhasEvidencia = montarLinhasEvidencia(sugestao, grupo);
          if (linhasEvidencia.length) {
            const tabela = document.createElement("table");
            tabela.className = "tabela-evidencia-sugestao";
            const thead = document.createElement("thead");
            const cabecalho = document.createElement("tr");
            for (const tituloColuna of ["Campo", "Atual", "Anterior", "Conferência"]) {
              const celula = document.createElement("th");
              celula.textContent = tituloColuna;
              cabecalho.append(celula);
            }
            thead.append(cabecalho);
            const tbody = document.createElement("tbody");
            for (const linhaEvidencia of linhasEvidencia) {
              const tr = document.createElement("tr");
              for (const valor of [linhaEvidencia.campo, linhaEvidencia.atual, linhaEvidencia.anterior, linhaEvidencia.estado]) {
                const celula = document.createElement("td");
                celula.textContent = valor == null || valor === "" ? "Não informado" : String(valor);
                tr.append(celula);
              }
              if (linhaEvidencia.estado === "Diferente") tr.className = "evidencia-diferente";
              tbody.append(tr);
            }
            tabela.append(thead, tbody);
            evidencia.append(tabela);
          } else {
            const semEvidencia = document.createElement("p");
            semEvidencia.textContent = "O histórico não trouxe valores campo a campo para esta sugestão.";
            evidencia.append(semEvidencia);
          }
          const versao = document.createElement("p");
          versao.className = "versoes-sugestao";
          versao.textContent = `Versão da regra: usada ${formatarVersao(versoes.usada)} · atual ${formatarVersao(versoes.atual)}.`;
          evidencia.append(versao);
          if (sugestao.dados_versao != null) {
            const dados = document.createElement("p");
            dados.className = "versoes-sugestao";
            dados.textContent = `Versão dos dados: usada ${formatarVersao(versoes.usadaDados)} · atual ${formatarVersao(versoes.atualDados)}.`;
            evidencia.append(dados);
          }
          const acoes = document.createElement("div");
          acoes.className = "acoes-sugestao";
          const aplicar = document.createElement("button");
          aplicar.type = "button"; aplicar.className = "primary";
          aplicar.textContent = `Aplicar sugestão a ${alertas.length} ${alertas.length === 1 ? "item" : "itens"}`;
          aplicar.disabled = !podeAplicar || estado !== "Pendente";
          aplicar.onclick = () => conferirGrupo(grupo, true,
            {...sugestao, registros: [...registros.values()], fora: grupo.ocorrencias.length - alertas.length});
          const manual = document.createElement("button");
          manual.type = "button"; manual.className = "subtle"; manual.textContent = "Decidir manualmente";
          manual.onclick = () => conferirGrupo(grupo, true);
          const rejeitar = document.createElement("button");
          rejeitar.type = "button"; rejeitar.className = "subtle";
          rejeitar.textContent = estado === "Rejeitada" ? "Sugestão rejeitada" : "Rejeitar sugestão";
          rejeitar.disabled = estado === "Rejeitada";
          rejeitar.onclick = () => {
            for (const registro of registros.values()) estadosSugestao.set(chaveSugestao(registro), "Rejeitada");
            mostrarAlertas(resultadoAtual);
          };
          if (id === "alertas") acoes.append(aplicar, manual, rejeitar);
          cartao.append(titulo, estadoEl, origem, resposta, evidencia);
          if (id === "alertas") cartao.append(acoes);
          cartoes.append(cartao);
        }
        if (gruposSugestao.size) item.append(cartoes);
      }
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
  resultado.indiceSugestoes = indexarSugestoes(resultado);
  const feitos = new Set(resultado.alertas_confirmados);
  el("abrir-gabarito").hidden = resultado.modo_analise !== "real" || !resultado.hash_xml ||
    !alertasParaGabarito(resultado).length;
  const pendentes = [...new Set(resultado.alertas)].filter(a => !feitos.has(a));
  atualizarContadorSugestoes(resultado, pendentes);
  preencherLista("alertas", pendentes);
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

function exibirParecer(resultado) {
  const parametros = resultado.parametros_parecer;
  el("premissas-parecer").hidden = !parametros?.conteudo;
  el("versao-premissas").textContent = parametros?.sha256 ? "Versão SHA-256: " + parametros.sha256 : "";
  el("conteudo-premissas").textContent = parametros?.conteudo ?? "";
  const relatorio = el("parecer");
  relatorio.replaceChildren();
  relatorio.classList.remove("parecer-consistente", "parecer-inconsistente", "parecer-desatualizado");
  const provedorConhecido = ["gemini", "ollama", "freellm"].includes(resultado.origem_parecer);
  const desatualizado = resultado.estado_validacao_parecer === "desatualizado";
  const valido = Boolean(resultado.parecer) &&
    (resultado.estado_validacao_parecer === "consistente" ||
      (!resultado.estado_validacao_parecer && provedorConhecido));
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
        : resultado.aviso_parecer || "Parecer ainda não gerado e validado.";
  relatorio.append(estadoParecer);
  const itens = new Map((resultado.itens ?? []).map(item => [String(item.numero), item]));
  let secao = relatorio;
  let ultimo = "";
  for (const linha of (resultado.parecer ?? "").split(/\r?\n/).filter(Boolean)) {
    const cabecalho = /^Item (\d+) · ([^·]+) · (.+)$/.exec(linha);
    if (cabecalho) {
      const [, numero, regra, detalhe] = cabecalho;
      if (numero !== ultimo) {
        secao = document.createElement("section");
        const titulo = document.createElement("h4");
        titulo.textContent = ["Item " + numero, itens.get(numero)?.descricao].filter(Boolean).join(" — ");
        secao.append(titulo);
        relatorio.append(secao);
        ultimo = numero;
      }
      const subtitulo = document.createElement("strong");
      subtitulo.textContent = regra.trim();
      const referencia = document.createElement("p");
      referencia.textContent = detalhe;
      secao.append(subtitulo, referencia);
    } else {
      if (linha.startsWith("Modelo de reserva (")) { secao = relatorio; ultimo = ""; }
      const p = document.createElement("p");
      const campo = /^(Evidência|Critério|Conclusão): (.*)$/.exec(linha);
      if (campo) {
        const rotulo = document.createElement("strong");
        rotulo.textContent = campo[1] + ": ";
        p.append(rotulo, campo[2]);
      } else p.textContent = linha;
      secao.append(p);
    }
  }
}

function nivelDeCaso(caso) {
  if (["fiscal_igual", "produto_igual_fiscal_diferente", "parecido"].includes(caso.nivel)) return caso.nivel;
  if (/impress[aã]o fiscal igual/i.test(caso.correspondencia ?? "")) return "fiscal_igual";
  if (/mesmo produto/i.test(caso.correspondencia ?? "") || /mostrar diferen[cç]as/i.test(caso.tipo_reaproveitamento ?? "")) {
    return "produto_igual_fiscal_diferente";
  }
  return "parecido";
}

function rotuloNivelCaso(nivel) {
  if (nivel === "fiscal_igual") return "✓ Mesmos fatos fiscais";
  if (nivel === "produto_igual_fiscal_diferente") return "! Mesmo produto, fiscal diferente";
  return "• Apenas parecido";
}

function faixaSimilaridadeCaso(similaridade) {
  const nota = Number(similaridade);
  if (!Number.isFinite(nota)) return null;
  return {rotulo: nota >= .8 ? "Alta" : nota >= .55 ? "Média" : "Baixa", nota};
}

function decisoesDoCaso(caso) {
  return (caso.conferencias ?? []).filter(c => ["correto", "divergente"].includes(c.decisao));
}

function valorComparado(item, campo, contexto = {}) {
  const aliases = {"CNPJ do emitente": ["cnpj_emitente"], "NCM": ["ncm"], "CEST": ["cest"],
    "CFOP": ["cfop"], "Origem": ["origem", "orig"], "CST": ["cst"], "CSOSN": ["csosn"],
    "cBenef": ["cbenef"], "pICMS": ["aliquota", "pICMS"], "pRedBC": ["reducao", "pRedBC"],
    "UF emitente": ["uf_emitente"], "Regime do emitente": ["regime_emitente"],
    "Regime do destinatário": ["regime_destinatario"]};
  for (const chave of aliases[campo] ?? [campo]) {
    if (item?.[chave] != null) return item[chave];
    if (contexto?.[chave] != null) return contexto[chave];
  }
  return undefined;
}

function montarCamposComparacao(caso, resultado) {
  const atual = resultado.itens?.find(item => String(item.numero) === String(caso.item)) ?? {};
  const anterior = caso.item_historico_dados ?? caso.item_anterior ?? {};
  const diferencas = new Map();
  for (const diferenca of caso.diferencas ?? []) if (diferenca?.campo) diferencas.set(diferenca.campo, diferenca);
  for (const [campo, valores] of Object.entries(caso.diferencas_xml ?? {})) diferencas.set(campo, valores);
  const campos = ["CNPJ do emitente", "NCM", "CEST", "CFOP", "Origem", "CST", "CSOSN", "cBenef", "pICMS", "pRedBC", "UF emitente", "Regime do emitente", "Regime do destinatário"];
  for (const campo of diferencas.keys()) if (!campos.includes(campo)) campos.push(campo);
  const impressao = new Set(Array.isArray(caso.impressao) ? caso.impressao.map(v => typeof v === "string" ? v : v?.campo) : Object.keys(caso.impressao ?? {}));
  const fiscalIgual = nivelDeCaso(caso) === "fiscal_igual";
  const camposDaImpressaoFiscal = new Set(["NCM", "CEST", "CFOP", "Origem", "CST", "CSOSN", "cBenef", "pICMS", "pRedBC", "UF emitente", "Regime do emitente", "Regime do destinatário"]);
  const contextoAtual = {cnpj_emitente: resultado.cnpj_emitente, uf_emitente: resultado.uf_emitente,
    uf_destinatario: resultado.uf_destinatario, regime_emitente: resultado.regime_emitente,
    regime_destinatario: resultado.regime_destinatario};
  const contextoAnterior = {cnpj_emitente: caso.cnpj_emitente_historico, uf_emitente: caso.uf_emitente_historico,
    uf_destinatario: caso.uf_destinatario_historico, regime_emitente: caso.regime_emitente_historico,
    regime_destinatario: caso.regime_destinatario_historico};
  const nomes = {origem: "Origem", aliquota: "pICMS", reducao: "pRedBC", cbenef: "cBenef", ncm: "NCM", cest: "CEST", cfop: "CFOP", cst: "CST", csosn: "CSOSN"};
  return campos.map(campo => {
    const nomeXml = Object.entries(nomes).find(([chave]) => chave.toLowerCase() === campo.toLowerCase())?.[0];
    const diff = diferencas.get(campo) ?? diferencas.get(nomeXml);
    const valorAtual = diff?.atual ?? valorComparado(atual, campo, contextoAtual);
    let valorAnterior = diff?.anterior ?? valorComparado(anterior, campo, contextoAnterior);
    const comprovado = impressao.has(campo) || impressao.has(nomeXml) || (fiscalIgual && camposDaImpressaoFiscal.has(campo));
    if (valorAnterior == null && comprovado) valorAnterior = valorAtual;
    const estado = diff ? "Diferente" : valorAtual != null && valorAnterior != null
      ? (String(valorAtual) === String(valorAnterior) ? (fiscalIgual ? "Igual pela impressão" : "Igual") : "Diferente")
      : comprovado ? "Igual pela impressão" : "Sem comparação";
    return {campo, atual: valorAtual, anterior: valorAnterior, estado};
  }).filter(linha => linha.atual != null || linha.anterior != null || linha.estado !== "Sem comparação");
}

const dialogoComparacao = el("comparacao-caso");
el("voltar-comparacao").onclick = () => dialogoComparacao.close();
function abrirComparacaoCaso(caso, resultado) {
  const tabela = el("tabela-comparacao");
  tabela.replaceChildren();
  const cabecalho = document.createElement("thead");
  const linhaCabecalho = document.createElement("tr");
  for (const titulo of ["Campo", "Item atual", "Item do histórico", "Comparação"]) {
    const th = document.createElement("th"); th.textContent = titulo; linhaCabecalho.append(th);
  }
  cabecalho.append(linhaCabecalho);
  const corpo = document.createElement("tbody");
  for (const linha of montarCamposComparacao(caso, resultado)) {
    const tr = document.createElement("tr");
    if (linha.estado === "Diferente") tr.className = "evidencia-diferente";
    for (const valor of [linha.campo, linha.atual, linha.anterior, linha.estado]) {
      const td = document.createElement("td"); td.textContent = valor == null || valor === "" ? "Não informado" : String(valor); tr.append(td);
    }
    corpo.append(tr);
  }
  tabela.append(cabecalho, corpo);
  el("titulo-comparacao").textContent = `Item ${caso.item} × item ${caso.item_historico} da revisão ${caso.revisao_id}`;
  el("resumo-comparacao").textContent = `${rotuloNivelCaso(nivelDeCaso(caso))} · emissão anterior ${caso.emissao ?? "sem data"}`;
  const decisoes = decisoesDoCaso(caso);
  el("decisoes-comparacao").textContent = decisoes.length
    ? "Decisões anteriores: " + decisoes.map(d => `${d.decisao === "divergente" ? "Divergente" : "Considerado correto"} — ${d.alerta}`).join(" · ")
    : "Este caso não tem decisão anterior registrada.";
  el("abrir-revisao-comparacao").onclick = () => {
    dialogoComparacao.close();
    abrirRevisao({id: caso.revisao_id});
  };
  dialogoComparacao.showModal();
}

function criarCartaoCaso(caso, resultado, indiceCaso) {
  const cartao = document.createElement("article");
  cartao.className = "cartao-caso-historico";
  cartao.setAttribute("aria-label", `Caso anterior para o item ${caso.item}`);
  const nivel = document.createElement("strong");
  nivel.className = `nivel-caso nivel-${nivelDeCaso(caso)}`;
  nivel.textContent = rotuloNivelCaso(nivelDeCaso(caso));
  const origem = document.createElement("p");
  origem.textContent = `Revisão #${caso.revisao_id}, item ${caso.item_historico} · emissão ${caso.emissao ?? "sem data"}`;
  const diferencas = caso.diferencas_xml ?? {};
  const diffArray = caso.diferencas ?? [];
  const listaDiferencas = document.createElement("ul");
  listaDiferencas.className = "diferencas-caso";
  const registrosDiff = [...Object.entries(diferencas).map(([campo, valores]) => ({campo, ...valores})), ...diffArray];
  if (registrosDiff.length) {
    for (const diff of registrosDiff) {
      const li = document.createElement("li");
      li.className = "diferenca-caso";
      li.textContent = `${diff.campo}: atual ${diff.atual ?? "não informado"} · anterior ${diff.anterior ?? "não informado"}`;
      listaDiferencas.append(li);
    }
  } else {
    const li = document.createElement("li");
    li.textContent = nivelDeCaso(caso) === "fiscal_igual"
      ? "A impressão fiscal coincide; não há diferenças fiscais informadas."
      : "O histórico não trouxe diferenças campo a campo.";
    listaDiferencas.append(li);
  }
  const decisoes = decisoesDoCaso(caso);
  const listaDecisoes = document.createElement("ul");
  listaDecisoes.className = "decisoes-caso";
  if (decisoes.length) for (const decisao of decisoes) {
    const li = document.createElement("li");
    li.textContent = `${decisao.decisao === "divergente" ? "Divergente" : "Considerado correto"} · ${decisao.alerta}`;
    listaDecisoes.append(li);
  } else {
    const li = document.createElement("li");
    li.textContent = "Sem decisão anterior registrada.";
    listaDecisoes.append(li);
  }
  const metodo = document.createElement("details");
  const resumoMetodo = document.createElement("summary");
  resumoMetodo.textContent = "Como este caso foi encontrado";
  const descricaoMetodo = document.createElement("p");
  descricaoMetodo.textContent = caso.metodo === "semantico" ? "Busca semântica pela descrição."
    : caso.metodo === "impressao" ? "Impressão indexada dos dados do produto e do contexto fiscal."
      : "Busca por texto e atributos fiscais.";
  metodo.append(resumoMetodo, descricaoMetodo);
  const faixa = faixaSimilaridadeCaso(caso.similaridade);
  if (faixa) {
    const detalheNota = document.createElement("details");
    const resumoNota = document.createElement("summary");
    resumoNota.textContent = `Faixa de semelhança: ${faixa.rotulo.toLowerCase()}`;
    const nota = document.createElement("p");
    nota.textContent = `Pontuação técnica: ${faixa.nota.toFixed(3)}.`;
    detalheNota.append(resumoNota, nota);
    metodo.append(detalheNota);
  }
  const acoes = document.createElement("div");
  acoes.className = "acoes-caso-historico";
  const comparar = document.createElement("button");
  comparar.type = "button";
  comparar.className = "subtle";
  comparar.dataset.acaoCaso = "comparar";
  comparar.dataset.indiceCaso = String(indiceCaso);
  comparar.textContent = "Comparar itens";
  const abrir = document.createElement("button");
  abrir.type = "button";
  abrir.className = "subtle";
  abrir.dataset.acaoCaso = "abrir-revisao";
  abrir.dataset.indiceCaso = String(indiceCaso);
  abrir.textContent = "Abrir revisão original";
  acoes.append(comparar, abrir);
  cartao.append(nivel, origem, metodo, listaDiferencas, listaDecisoes, acoes);
  return cartao;
}

let casosRenderizados = [];
const listaCasosHistorico = el("semelhantes");
listaCasosHistorico.addEventListener("click", evento => {
  const botao = evento.target.closest("button[data-acao-caso]");
  if (!botao) return;
  const caso = casosRenderizados[Number(botao.dataset.indiceCaso)];
  if (!caso) return;
  if (botao.dataset.acaoCaso === "comparar") abrirComparacaoCaso(caso, resultadoAtual);
  if (botao.dataset.acaoCaso === "abrir-revisao") abrirRevisao({id: caso.revisao_id});
});
listaCasosHistorico.addEventListener("toggle", evento => {
  const grupo = evento.target;
  if (!(grupo instanceof HTMLDetailsElement) || !grupo.matches("details.grupo-casos-item") || !grupo.open || grupo.dataset.renderizado) return;
  const indices = JSON.parse(grupo.dataset.indicesCasos ?? "[]");
  const fragmento = document.createDocumentFragment();
  for (const indice of indices) {
    const caso = casosRenderizados[indice];
    if (caso) fragmento.append(criarCartaoCaso(caso, resultadoAtual, indice));
  }
  grupo.querySelector(".lista-cartoes-casos").append(fragmento);
  grupo.dataset.renderizado = "true";
}, true);

document.addEventListener("keydown", evento => {
  if (!el("atalhos-historico").checked || evento.defaultPrevented || evento.altKey || evento.ctrlKey || evento.metaKey ||
      dialogoComparacao.open || el("conferencia").open) return;
  const ativo = document.activeElement;
  if (ativo.matches("input, textarea, select, [contenteditable=true]")) return;
  const tecla = evento.key.toLowerCase();
  let botao;
  if (tecla === "a" || tecla === "r") {
    const cartao = ativo.closest(".cartao-sugestao");
    if (!cartao) return;
    botao = tecla === "a" ? cartao.querySelector(".acoes-sugestao .primary:not(:disabled)")
      : cartao.querySelector(".acoes-sugestao button:last-child:not(:disabled)");
  } else if (tecla === "c") {
    const grupo = ativo.closest(".grupo-casos-item");
    const linha = ativo.closest("#itens tr");
    botao = grupo?.querySelector('button[data-acao-caso="comparar"]') ?? linha?.querySelector(".indicador-historico");
  } else return;
  if (botao && !botao.disabled) {
    evento.preventDefault();
    botao.click();
  }
});

function renderizarCasosSemelhantes(resultado) {
  const casos = resultado.casos_semelhantes ?? [];
  const secao = el("secao-semelhantes");
  secao.hidden = !resultado.casos_semelhantes && !resultado.aviso_similaridade;
  const filtros = el("filtros-semelhantes");
  filtros.hidden = casos.length === 0;
  const selecionados = new Set([...filtros.querySelectorAll("input:checked")].map(input => input.dataset.filtroCaso));
  const prioridade = {fiscal_igual: 0, produto_igual_fiscal_diferente: 1, parecido: 2};
  const porItem = new Map();
  for (const caso of casos) {
    const nivel = nivelDeCaso(caso);
    const decisoes = decisoesDoCaso(caso);
    if (selecionados.has("fiscal_igual") && nivel !== "fiscal_igual") continue;
    if (selecionados.has("decisao") && !decisoes.length) continue;
    if (selecionados.has("divergente") && !decisoes.some(d => d.decisao === "divergente")) continue;
    const numero = caso.item ?? "?";
    const grupo = porItem.get(String(numero)) ?? [];
    grupo.push(caso);
    porItem.set(String(numero), grupo);
  }
  casosRenderizados = [];
  const fragmento = document.createDocumentFragment();
  const itensOrdenados = [...porItem.entries()].sort((a, b) => Number(a[0]) - Number(b[0]));
  for (const [numero, itens] of itensOrdenados) {
    itens.sort((a, b) => prioridade[nivelDeCaso(a)] - prioridade[nivelDeCaso(b)] ||
      (Date.parse(b.emissao ?? "") || 0) - (Date.parse(a.emissao ?? "") || 0));
    const indices = itens.map(caso => {
      const indice = casosRenderizados.length;
      casosRenderizados.push(caso);
      return indice;
    });
    const liGrupo = document.createElement("li");
    const detalheGrupo = document.createElement("details");
    detalheGrupo.className = "grupo-casos-item";
    detalheGrupo.dataset.indicesCasos = JSON.stringify(indices);
    const resumoGrupo = document.createElement("summary");
    const itemAtual = resultado.itens?.find(item => String(item.numero) === numero);
    resumoGrupo.textContent = `Item ${numero}${itemAtual?.descricao ? ` · ${itemAtual.descricao}` : ""} · ${itens.length} ${itens.length === 1 ? "caso" : "casos"}`;
    const cartoes = document.createElement("div");
    cartoes.className = "lista-cartoes-casos";
    detalheGrupo.append(resumoGrupo, cartoes);
    liGrupo.append(detalheGrupo);
    fragmento.append(liGrupo);
  }
  listaCasosHistorico.replaceChildren(fragmento);
  const primeiroGrupo = listaCasosHistorico.querySelector("details.grupo-casos-item");
  if (primeiroGrupo) primeiroGrupo.open = true;
  el("semelhantes-estado").textContent = resultado.aviso_similaridade ??
    (casos.length ? (porItem.size ? "Compare os dados e a data antes de usar os casos como referência." : "Nenhum caso corresponde a estes filtros.")
      : "Nenhum caso encontrado para este fornecedor; as decisões ficarão disponíveis após a primeira revisão confirmada.");
}

el("filtros-semelhantes").addEventListener("change", () => {
  if (resultadoAtual) renderizarCasosSemelhantes(resultadoAtual);
});

function atualizarContadorSugestoes(resultado, pendentes) {
  const porItem = new Map();
  let total = 0;
  for (const alerta of pendentes) {
    const aplicaveis = (resultado.indiceSugestoes.get(alerta) ?? []).filter(sugestao =>
      sugestao.nivel === "fiscal_igual" && !compararVersoesSugestao(sugestao).mudou &&
      !estadosSugestao.has(chaveSugestao(sugestao)));
    if (!aplicaveis.length) continue;
    total++;
    const numero = /^Item (\d+):/.exec(alerta)?.[1];
    if (numero) porItem.set(Number(numero), (porItem.get(Number(numero)) ?? 0) + 1);
  }
  sugestoesPorItemAtual = porItem;
  const contador = el("contador-sugestoes");
  contador.textContent = `${total} ${total === 1 ? "decisão sugerida" : "decisões sugeridas"}`;
  contador.hidden = total === 0;
}

function nivelMaisAltoDosCasos(casos) {
  const prioridade = {fiscal_igual: 0, produto_igual_fiscal_diferente: 1, parecido: 2};
  return [...casos].sort((a, b) => prioridade[nivelDeCaso(a)] - prioridade[nivelDeCaso(b)] ||
    (Date.parse(b.emissao ?? "") || 0) - (Date.parse(a.emissao ?? "") || 0))[0];
}

el("contador-sugestoes").addEventListener("click", () => {
  const alvo = document.querySelector("#alertas .cartao-sugestao .primary:not(:disabled)");
  alvo?.focus({preventScroll: true});
  alvo?.scrollIntoView({behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start"});
});
el("ver-casos-historico").addEventListener("click", () => el("secao-semelhantes").scrollIntoView({
  behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start"
}));
el("somente-sugestao").addEventListener("change", filtrarItens);

function exibirResultado(resultado, nome) {
  if (resultadoAtual !== resultado && (!resultado.id_historico ||
      resultadoAtual?.id_historico !== resultado.id_historico)) {
    el("alertas").replaceChildren();
  }
  resultadoAtual = resultado;
  nomeRevisao = nome;
  tentarParecer.disabled = false;
  tentarParecer.hidden = !resultado.id_historico || ["gemini", "ollama", "freellm"].includes(resultado.origem_parecer);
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
  casosPorItemAtual = new Map();
  for (const caso of resultado.casos_semelhantes ?? []) {
    const numero = Number(caso.item);
    if (!Number.isFinite(numero)) continue;
    const casos = casosPorItemAtual.get(numero) ?? [];
    casos.push(caso);
    casosPorItemAtual.set(numero, casos);
  }
  renderizarCasosSemelhantes(resultado);
  const verCasos = el("ver-casos-historico");
  verCasos.hidden = !(resultado.casos_semelhantes?.length);
  const tabela = el("tabela-cbenef");
  tabela.hidden = !resultado.tabela_cbenef;
  tabela.textContent = resultado.tabela_cbenef ? "Tabela cBenef SP · " + resultado.tabela_cbenef.versao : "";
  el("total-itens").textContent = resultado.itens.length;
  el("total-erros").textContent = resultado.erros.length;
  el("total-alertas").textContent = resultado.alertas.length;
  buscaItens.value = "";
  linhasItens.clear();
  el("somente-pendentes").checked = false;
  el("somente-sugestao").checked = false;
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
    const numerosDaLinha = numeros.map(Number);
    const casosDaLinha = numerosDaLinha.flatMap(numero => casosPorItemAtual.get(numero) ?? []);
    let indicadorHistorico = null;
    if (casosDaLinha.length) {
      const primeiroCaso = nivelMaisAltoDosCasos(casosDaLinha);
      indicadorHistorico = document.createElement("button");
      indicadorHistorico.type = "button";
      indicadorHistorico.className = "indicador-historico subtle";
      indicadorHistorico.dataset.casos = casosDaLinha.length;
      indicadorHistorico.dataset.nivel = rotuloNivelCaso(nivelDeCaso(primeiroCaso));
      indicadorHistorico.onclick = () => abrirComparacaoCaso(nivelMaisAltoDosCasos(casosPorItemAtual.get(Number(item.numero)) ?? casosDaLinha), resultado);
      linha.cells[0].append(indicadorHistorico);
    }
    const texto = camposItem.filter(campo => campo !== "numero").map((campo) => normalizarBusca(item[campo])).join(" ");
    const grupo = {linha, texto, numeros, indicadorHistorico};
    for (const numero of numeros) linhasItens.set(numero, grupo);
  }
  filtrarItens();
  preencherLista("erros", resultado.erros);
  el("secao-erros").hidden = !resultado.erros.length;
  exibirAchados(resultado);
  mostrarAlertas(resultado);
  el("secao-itens").hidden = !resultado.itens.length;
  exibirParecer(resultado);
  const rotulo = {ollama: "Ollama local", gemini: "Google Gemini"}[resultado.origem_parecer];
  if (rotulo) {
    el("parecer-origem").textContent = rotulo + " · " + resultado.modelo_parecer;
  } else if (resultado.origem_parecer === "pendente") {
    el("parecer-origem").textContent = resultado.aviso_parecer ?? "Parecer pendente.";
  } else {
    el("parecer-origem").textContent = ["Parecer simulado.", resultado.aviso_parecer].filter(Boolean).join(" ");
  }
  const progresso = resultado.progresso_parecer;
  if (progresso && !["gemini", "ollama", "freellm"].includes(resultado.origem_parecer)) {
    const feitos = new Set(progresso.itens_concluidos);
    const faltantes = resultado.itens.filter(i => !feitos.has(i.numero)).map(i => i.numero);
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
  el("secao-parecer").hidden = !resultado.parecer && resultado.origem_parecer !== "pendente";
}

async function revisar(exemplo) {
  erro.hidden = true;
  const xml = xmlSelecionado();
  if (!exemplo && (!xml || xml.size > 5 * 1024 * 1024)) {
    erro.textContent = xml ? "O XML excede 5 MiB." : "Selecione um XML para revisar.";
    erro.hidden = false;
    arquivo.focus();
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
    for (const obs of observacoes.get(String(item.numero)) ?? []) escrever("p", obs);
  }
  if (observacoes.has("")) escrever("h2", "Observações gerais e compartilhadas");
  for (const obs of observacoes.get("") ?? []) escrever("p", obs);
  if (r.parecer) {
    escrever("h2", "Parecer · " + (r.origem_parecer ?? "origem não registrada"));
    escrever("p", r.parecer);
  }
}

window.addEventListener("beforeprint", prepararEspelho);
el("imprimir").onclick = () => {
  prepararEspelho();
  window.print();
};
