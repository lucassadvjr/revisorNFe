// Painel do Revisor Fiscal · alertas.js — Busca de itens, conferência de alertas, listas e categorias por código.
// Scripts clássicos carregados em ordem (defer) e compartilhando o escopo global; ver index.html.
function normalizarBusca(valor) {
  return String(valor ?? "").normalize("NFD").replace(/\p{Mark}/gu, "").toLowerCase();
}

const GRUPOS_POR_PAGINA = 40;
let paginaItens = 0;
let gruposVisiveis = [];
let pendenciasTabela = new Map();

function filtrarItens() {
  const termos = normalizarBusca(buscaItens.value).trim().split(/\s+/).filter(Boolean)
    .map(termo => /^\d{4}\.\d{2}\.\d{2}$|^\d{2}\.\d{3}\.\d{2}$|^\d\.\d{3}$/.test(termo)
      ? termo.replaceAll(".", "") : termo);
  let visiveis = 0;
  const somentePendentes = el("somente-pendentes").checked;
  const pendentes = new Map();
  const resultado = estadoPainel.resultado;
  if (resultado) {
    const achados = indexarAchados(resultado, "alerta");
    for (const alerta of pendenciasDosItens(resultado)) {
      const numero = numeroDoApontamento(alerta, achados);
      if (numero == null) continue;
      pendentes.set(numero, (pendentes.get(numero) ?? 0) + 1);
    }
  }
  gruposVisiveis = [];
  pendenciasTabela = pendentes;
  for (const grupo of new Set(linhasItens.values())) {
    const numeros = somentePendentes ? grupo.numeros.filter(numero => pendentes.has(numero)) : grupo.numeros;
    const texto = grupo.texto + " " + numeros.join(" ");
    if (!numeros.length || !termos.every(termo => texto.includes(termo))) continue;
    gruposVisiveis.push({grupo, numeros});
    visiveis += numeros.length;
  }
  el("contagem-itens").textContent = visiveis
    ? `${visiveis} de ${linhasItens.size} itens`
    : somentePendentes && !termos.length ? "Nenhum item com alerta pendente." : "Nenhum item corresponde à busca.";
  paginaItens = Math.min(paginaItens, Math.max(0, Math.ceil(gruposVisiveis.length / GRUPOS_POR_PAGINA) - 1));
  mostrarPaginaItens();
}

function mostrarPaginaItens() {
  const inicio = paginaItens * GRUPOS_POR_PAGINA;
  const linhas = [];
  for (const {grupo, numeros} of gruposVisiveis.slice(inicio, inicio + GRUPOS_POR_PAGINA)) {
    grupo.elementos ??= grupo.criarLinha();
    const {linha, identificadores, pendencias} = grupo.elementos;
    const totalPendentes = numeros.reduce((total, numero) => total + (pendenciasTabela.get(numero) ?? 0), 0);
    identificadores.textContent = numeros.join(", ");
    pendencias.hidden = totalPendentes === 0;
    pendencias.textContent = totalPendentes === 1 ? "1 alerta pendente" : `${totalPendentes} alertas pendentes`;
    pendencias.setAttribute("aria-label", `Conferir ${pendencias.textContent} deste grupo de itens`);
    pendencias.onclick = () => abrirPendencias(numeros.filter(numero => pendenciasTabela.has(numero)));
    linhas.push(linha);
  }
  el("itens").replaceChildren(...linhas);
  const total = Math.ceil(gruposVisiveis.length / GRUPOS_POR_PAGINA);
  el("paginacao-itens").hidden = total <= 1;
  el("itens-pagina").textContent = total > 1 ? `Página ${paginaItens + 1} de ${total}` : "";
  el("itens-anterior").disabled = paginaItens === 0;
  el("itens-proxima").disabled = paginaItens + 1 >= total;
}

el("itens-anterior").onclick = () => { paginaItens--; mostrarPaginaItens(); };
el("itens-proxima").onclick = () => { paginaItens++; mostrarPaginaItens(); };

function indexarAchados(resultado, severidade) {
  return new Map((resultado?.achados ?? []).filter(achado => achado.severidade === severidade)
    .map(achado => [achado.mensagem, achado]));
}

function numeroDoApontamento(mensagem, achados) {
  const item = achados.get(mensagem)?.item;
  if (item === null || Number.isInteger(item)) return item;
  const legado = /^Item (\d+): /.exec(mensagem);
  return legado ? Number(legado[1]) : null;
}

function agruparMensagens(valores, resultado = estadoPainel.resultado, severidade = "alerta") {
  const grupos = new Map();
  const achados = indexarAchados(resultado, severidade);
  for (const valor of new Set(valores)) {
    const achado = achados.get(valor);
    const item = numeroDoApontamento(valor, achados);
    const numero = item == null ? undefined : String(item);
    let texto = numero ? valor.replace(/^Item \d+: /, "") : valor;
    let detalhe;
    // A mesma hipótese do art. 39 muda só o inciso entre itens: uma decisão, um grupo.
    const inciso = /^(Hipótese SP020390, art\. 39, )inciso ([IVXL]+)/.exec(texto);
    if (numero && inciso) {
      detalhe = "inciso " + inciso[2];
      texto = texto.replace(inciso[0], inciso[1] + "inciso indicado por item");
    }
    const chave = JSON.stringify([Boolean(numero), achado?.codigo, texto]);
    if (!grupos.has(chave)) grupos.set(chave, {texto, ocorrencias: []});
    grupos.get(chave).ocorrencias.push({valor, numero, detalhe, achado});
  }
  return grupos.values();
}

const dialogo = el("conferencia");
el("cancelar-conferencia").onclick = () => dialogo.close();
// Cenários de conclusão sugeridos pela IA (revisor_fiscal/cenarios.py): ficam só nesta sessão.
function chaveCenarios(grupo) {
  return JSON.stringify([grupo.texto, grupo.ocorrencias.map(o => o.valor)]);
}

async function sugerirCenarios(grupo, area, botao) {
  const resultado = estadoPainel.resultado;
  const numeros = [...new Set(grupo.ocorrencias.map(o => Number(o.numero)).filter(Boolean))];
  const opcoes = grupo.ocorrencias.map(o => opcoesConferencia(o.texto ?? grupo.texto,
    resultado.itens.find(i => String(i.numero) === o.numero) ?? {}, o.achado));
  const comuns = (opcoes[0] ?? []).filter(v => opcoes.every(lista => lista.includes(v)));
  const pedido = {
    alertas: [{texto: grupo.ocorrencias.length === 1 ? grupo.ocorrencias[0].valor : grupo.texto, opcoes: comuns, itens: numeros}],
    itens: resultado.itens.filter(i => numeros.includes(i.numero)),
    nota: {uf_emitente: resultado.uf_emitente, uf_destinatario: resultado.uf_destinatario,
      regime_emitente: resultado.regime_emitente, regime_destinatario: resultado.regime_destinatario,
      finalidade_compra: resultado.finalidade_compra, emissao: resultado.emissao,
      natureza_operacao: resultado.natureza_operacao, contexto_declarado: resultado.contexto_declarado},
    decisoes: resultado.decisoes_alertas ?? {},
  };
  botao.disabled = true;
  area.textContent = "Consultando a IA…";
  try {
    const resposta = await fetch("/api/cenarios", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(pedido)});
    const dados = await resposta.json();
    if (!resposta.ok) throw new Error(dados.mensagem || "Falha ao sugerir cenários.");
    const sugestao = {...Object.values(dados.por_alerta)[0], origem: dados.origem, aviso: dados.aviso};
    (estadoPainel.cenarios ??= new Map()).set(chaveCenarios(grupo), sugestao);
    mostrarCenarios(grupo, area, sugestao);
  } catch (erro) {
    area.textContent = erro.message;
  } finally { botao.disabled = false; }
}

const ROTULO_DECISAO = {correto: "XML correto", divergente: "Divergência", pendente: "Continua pendente"};

function mostrarCenarios(grupo, area, sugestao) {
  const titulo = document.createElement("p");
  titulo.className = "cenarios-origem";
  titulo.textContent = (sugestao.cenarios.length > 1 ? sugestao.cenarios.length + " conclusões possíveis" : "Conclusão sugerida")
    + " · " + sugestao.origem + ". " + sugestao.aviso;
  const lista = document.createElement("ol");
  sugestao.cenarios.forEach(cenario => {
    const li = document.createElement("li");
    li.className = "cenario";
    li.dataset.decisao = cenario.decisao;
    const cabecalho = document.createElement("strong");
    cabecalho.textContent = ROTULO_DECISAO[cenario.decisao] + " · " + cenario.sustentacao;
    li.append(cabecalho);
    for (const [rotulo, campo] of [["Se", "premissa"], ["Conclusão", "conclusao"], ["Na entrada", "entrada"], ["Para confirmar", "confirmar"]]) {
      if (!cenario[campo]) continue;
      const p = document.createElement("p");
      const r = document.createElement("b");
      r.textContent = rotulo + ": ";
      p.append(r, cenario[campo]);
      li.append(p);
    }
    if (cenario.decisao !== "pendente") {
      const usar = document.createElement("button");
      usar.type = "button";
      usar.className = "subtle";
      usar.textContent = "Usar este cenário";
      usar.onclick = () => conferirGrupo(grupo, true, cenario);
      li.append(usar);
    }
    lista.append(li);
  });
  area.replaceChildren(titulo, lista);
  if (sugestao.dados_faltantes?.length) {
    const faltam = document.createElement("p");
    faltam.className = "cenarios-faltantes";
    faltam.textContent = "Para decidir entre eles: " + sugestao.dados_faltantes.join("; ") + ".";
    area.append(faltam);
  }
}

function conferirGrupo(grupo, confirmar, cenario = null) {
  const resultado = estadoPainel.resultado;
  el("retorno-conferencia").hidden = true;
  if (typeof prepararTrecho === "function") prepararTrecho(grupo);
  const opcoes = el("opcoes-alerta");
  opcoes.replaceChildren();
  el("escolha-decisao").hidden = !confirmar;
  el("decisao").value = "";
  el("pergunta").textContent = confirmar ? "Qual foi a conclusão sobre este apontamento?" : "Devolver este alerta à lista de pendências?";
  el("alerta-texto").textContent = grupo.texto;
  el("status-conferencia").textContent = resultado.id_historico ? "" : "Conferência válida nesta revisão aberta.";
  for (const {valor, numero, detalhe} of grupo.ocorrencias) {
    const label = document.createElement("label");
    const check = document.createElement("input");
    check.type = "checkbox";
    check.checked = true;
    check.value = valor;
    const produto = resultado.itens.find(i => String(i.numero) === numero);
    label.append(check, grupo.lote ? valor : numero ? " Item " + numero + " · " + (produto?.descricao ?? "")
      + (detalhe ? " · " + detalhe : "") : " Nota inteira");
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
      opcoesConferencia(o.texto ?? grupo.texto, resultado.itens.find(i => String(i.numero) === o.numero) ?? {}, o.achado));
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
  if (cenario) {
    el("decisao").value = cenario.decisao;
    if (cenario.fundamento && [...fundamento.options].some(o => o.value === cenario.fundamento)) fundamento.value = cenario.fundamento;
    el("status-conferencia").textContent = "Cenário sugerido pela IA (" + cenario.sustentacao + "): " + cenario.premissa
      + ". Confira os itens e a justificativa antes de registrar.";
  }
  opcoes.onchange = atualizarFundamentos;
  if (confirmar) el("pergunta").textContent = grupo.lote
    ? "Qual decisão se aplica aos alertas selecionados?"
    : perguntaDoGrupo(grupo);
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
        const dados = await lerRespostaPainel(resposta);
        if (!resposta.ok) throw new Error(dados.mensagem || "Não foi possível salvar a conferência.");
        if (dados.conclusao) resultado.conclusao = dados.conclusao;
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
      if (estadoPainel.resultado === resultado) {
        mostrarAlertas(resultado);
        if (resultado.parecer) exibirParecer(resultado);
      }
      dialogo.close();
      if (estadoPainel.resultado === resultado) {
        const numeros = estadoPainel.filtroAlertas ?? [];
        const restantes = pendenciasDosItens(resultado, numeros).length;
        const retorno = el("retorno-conferencia");
        const texto = el("retorno-conferencia-texto");
        const proxima = el("proxima-pendencia");
        texto.textContent = (confirmar ? "Decisão registrada." : "Alerta reaberto.") +
          (restantes ? "" : " Todos os alertas foram conferidos.");
        proxima.hidden = !restantes;
        proxima.onclick = () => {
          const valores = pendenciasDosItens(resultado, numeros);
          if (!valores.length) return;
          const [grupo] = agruparMensagens(valores.slice(0, 1));
          conferirGrupo(grupo, true);
        };
        retorno.hidden = false;
        focarTrecho(restantes ? proxima : texto);
      }
    } catch (falha) {
      el("status-conferencia").textContent = mensagemFalhaPainel(falha);
    }
    finally { salvar.disabled = false; }
  };
  dialogo.showModal();
}

el("parecer-conferencias").onclick = async function () {
  const resultado = estadoPainel.resultado;
  this.disabled = true;
  const estado = el("estado-conferencias");
  estado.textContent = "";
  try {
    const r = await fetch("/api/historico/" + resultado.id_historico + "/parecer", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"
    });
    const dados = await r.json();
    if (resultado !== estadoPainel.resultado) return;
    if (!r.ok) throw new Error(dados.mensagem);
    exibirResultado(dados, estadoPainel.nome);
  } catch (erro) { if (resultado === estadoPainel.resultado) estado.textContent = erro.message; }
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

function preencherLista(id, valores, resultado = estadoPainel.resultado) {
  const selecionados = id === "alertas"
    ? new Set([...el(id).querySelectorAll("input:checked")]
        .flatMap(caixa => caixa.grupo.ocorrencias.map(o => o.valor)))
    : new Set();
  const lista = document.createDocumentFragment();
  for (const grupo of agruparMensagens(valores, resultado, id === "erros" ? "erro" : "alerta")) {
    const item = document.createElement("li");
    item.dataset.numeros = grupo.ocorrencias.map(o => o.numero).filter(Boolean).join(" ");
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
    for (const {numero, detalhe} of grupo.ocorrencias) {
      if (!numero) continue;
      const grupoItem = linhasItens.get(Number(numero));
      if (!grupoItem) continue;
      const link = document.createElement("a");
      link.href = "#" + grupoItem.id;
      link.textContent = "Item " + numero + (detalhe ? " · " + detalhe : "");
      link.onclick = evento => {
        if (evento.ctrlKey || evento.metaKey || evento.altKey || evento.shiftKey) return;
        evento.preventDefault();
        buscaItens.value = "";
        el("somente-pendentes").checked = false;
        filtrarItens();
        paginaItens = Math.floor(gruposVisiveis.findIndex(({grupo}) => grupo === grupoItem) / GRUPOS_POR_PAGINA);
        mostrarPaginaItens();
        focarTrecho(grupoItem.elementos.linha);
      };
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
    const pelaIa = new Set(resultado?.alertas_decididos_pela_ia ?? []);
    if (id !== "alertas" && grupo.ocorrencias.some(o => pelaIa.has(o.valor))) {
      const selo = document.createElement("small");
      selo.className = "decidido-ia";
      selo.textContent = "Decidido pela IA: reabra para revisar.";
      item.append(selo, " ");
    }
    if (id !== "erros") {
      const botao = document.createElement("button");
      botao.type = "button";
      botao.className = "subtle";
      botao.textContent = id === "alertas" ? "Conferir" : "Reabrir";
      botao.onclick = () => conferirGrupo(grupo, id === "alertas");
      item.append(botao);
    }
    if (id === "alertas") {
      const ia = document.createElement("button");
      ia.type = "button";
      ia.className = "subtle";
      ia.textContent = "Sugerir conclusões (IA)";
      ia.title = "A IA propõe até 3 conclusões possíveis; nada é gravado sem a sua confirmação.";
      const area = document.createElement("div");
      area.className = "cenarios-ia";
      area.setAttribute("aria-live", "polite");
      ia.onclick = () => sugerirCenarios(grupo, area, ia);
      item.append(" ", ia, area);
      const guardado = estadoPainel.cenarios?.get(chaveCenarios(grupo));
      if (guardado) mostrarCenarios(grupo, area, guardado);
    }
    lista.append(item);
  }
  el(id).replaceChildren(lista);
}

function focarTrecho(destino) {
  if (!destino) return;
  if (!destino.matches("summary, button, a")) destino.tabIndex = -1;
  destino.focus({preventScroll: true});
  destino.scrollIntoView({block: "start"});
}

function atalhoRevisao(texto, acao, rotulo = texto) {
  const botao = document.createElement("button");
  botao.type = "button";
  botao.className = "atalho-revisao";
  botao.textContent = texto;
  botao.setAttribute("aria-label", rotulo);
  botao.onclick = acao;
  return botao;
}

function pendenciasDosItens(resultado, numeros = []) {
  const confirmados = new Set(resultado.alertas_confirmados ?? []);
  const itens = new Set(numeros.map(Number));
  const achados = itens.size ? indexarAchados(resultado, "alerta") : null;
  return [...new Set(resultado.alertas ?? [])].filter(alerta =>
    !confirmados.has(alerta) && (!achados || itens.has(numeroDoApontamento(alerta, achados))));
}

function mostrarPendencias(resultado) {
  let numeros = estadoPainel.filtroAlertas ?? [];
  let pendencias = pendenciasDosItens(resultado, numeros);
  if (numeros.length && !pendencias.length) {
    estadoPainel.filtroAlertas = numeros = [];
    pendencias = pendenciasDosItens(resultado);
  }
  el("filtro-alertas").hidden = !numeros.length;
  el("filtro-alertas-texto").textContent = numeros.length
    ? (numeros.length === 1 ? "Alertas do item " : "Alertas dos itens ") + numeros.join(", ")
    : "";
  preencherLista("alertas", pendencias, resultado);
  atualizarSelecaoAlertas();
}

function abrirPendencias(numeros = []) {
  const resultado = estadoPainel.resultado;
  if (!resultado) return;
  const valores = pendenciasDosItens(resultado, numeros);
  if (!valores.length) return;
  estadoPainel.filtroAlertas = numeros;
  mostrarPendencias(resultado);
  if (valores.length === 1) {
    const [grupo] = agruparMensagens(valores);
    conferirGrupo(grupo, true);
  } else {
    focarTrecho(el("secao-alertas").querySelector("h3"));
  }
}

function abrirConferidos() {
  const conferidos = el("conferidos");
  conferidos.open = true;
  focarTrecho(conferidos.querySelector("summary"));
}

function abrirDivergencias(numeros = []) {
  const itens = numeros.map(String);
  const seleciona = lista => [...el(lista).children].find(linha => {
    const associados = linha.dataset.numeros.split(" ");
    return !itens.length || itens.some(numero => associados.includes(numero));
  });
  const erro = seleciona("erros");
  if (erro) {
    focarTrecho(erro);
    return;
  }
  const confirmada = seleciona("lista-divergentes");
  if (confirmada) {
    el("conferidos").open = true;
    focarTrecho(confirmada);
  }
}

el("limpar-filtro-alertas").onclick = () => {
  estadoPainel.filtroAlertas = [];
  mostrarPendencias(estadoPainel.resultado);
  focarTrecho(el("secao-alertas").querySelector("h3"));
};

function mostrarAlertas(resultado) {
  const feitos = new Set(resultado.alertas_confirmados);
  el("abrir-gabarito").hidden = resultado.modo_analise !== "real" || !resultado.hash_xml ||
    !alertasParaGabarito(resultado).length;
  const pendentes = pendenciasDosItens(resultado);
  mostrarPendencias(resultado);
  const decisoes = resultado.decisoes_alertas ?? {};
  for (const [id, tipo] of [["lista-confirmados", "correto"], ["lista-divergentes", "divergente"], ["lista-anteriores", "anterior"]]) {
    const valores = [...feitos].filter(a => (decisoes[a] ?? "anterior") === tipo);
    preencherLista(id, valores);
    el(id).previousElementSibling.hidden = !valores.length;
  }
  exibirConclusao(resultado);
  exibirEntrada(resultado);
  el("total-conferidos").replaceChildren(feitos.size
    ? atalhoRevisao(feitos.size, abrirConferidos, "Abrir conferências registradas") : "0");
  el("parecer-conferencias").hidden = !feitos.size || !resultado.id_historico || resultado.modo_analise !== "real"
    || ["pendente", "executando", "aguardando"].includes(resultado.fila_ia?.estado);
  filtrarItens();
  el("total-alertas").replaceChildren(pendentes.length
    ? atalhoRevisao(pendentes.length, () => abrirPendencias(), "Conferir alertas pendentes") : "0");
  el("qtd-confirmados").textContent = feitos.size;
  el("conferidos").hidden = !feitos.size;
  el("secao-alertas").hidden = !resultado.alertas.length;
  if (typeof exibirPesquisaPendencias === "function") exibirPesquisaPendencias(resultado);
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
  const statusPesquisa = {
    "provedor sem pesquisa web": "O provedor configurado não oferece busca web para o parecer.",
    "sem perguntas elegíveis": "Nenhuma pendência desta revisão gerou consulta web automática."
  }[resultado.estado_pesquisa_fiscal];
  el("secao-fontes-legais").hidden = !resultado.fontes_legais && !resultado.aviso_base_legal && !resultado.aviso_rag &&
    !resultado.pesquisa_web && !statusPesquisa;
  el("fontes-legais-estado").textContent = resultado.aviso_base_legal ??
    (fontes.length ? "Confira as condições de cada dispositivo antes de aplicá-lo." :
      "Nenhuma referência encontrada na base local para esta nota.");
  if (resultado.aviso_rag) el("fontes-legais-estado").textContent += " " + resultado.aviso_rag;
  for (const fonte of fontes) {
    const item = document.createElement("li");
    const link = document.createElement("a");
    link.href = fonte.url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = fonte.dispositivo;
    const citada = resultado.fontes_citadas?.includes(fonte.codigo) ? " · Citada no parecer" : "";
    item.append(link);
    if (fonte.origem === "pesquisa_web") item.append(" ", selo("Pesquisa web", "aviso"));
    if (fonte.origem === "rag") item.append(" ", selo("Trecho recuperado (Qdrant)", "aviso"));
    if (fonte.geral) item.append(" ", selo("Fundamentação geral", "ok"));
    item.append(citada, ` · Itens ${fonte.itens.join(", ")}. ${fonte.resumo}`);
    lista.append(item);
  }
  const pesquisa = resultado.pesquisa_web;
  if (statusPesquisa) {
    const estado = document.createElement("li");
    estado.className = "hint";
    estado.textContent = statusPesquisa;
    lista.append(estado);
  }
  if (pesquisa?.perguntas.length) {
    const oficiais = new Set(pesquisa.perguntas.flatMap(p => p.fontes_oficiais ?? [])).size;
    const falhas = pesquisa.perguntas.filter(p => p.erro).length;
    const resumo = document.createElement("li");
    resumo.className = "hint";
    resumo.textContent = `Pesquisa web em ${new Date(pesquisa.consultado_em + "T12:00").toLocaleDateString("pt-BR")}: ` +
      `${pesquisa.perguntas.length} pergunta(s), ${oficiais} página(s) oficial(is) aceita(s), ` +
      `${pesquisa.fontes_descartadas} fonte(s) de outros domínios descartada(s)` + (falhas ? `, ${falhas} sem resposta.` : ".");
    lista.append(resumo);
  }
}

function acompanharFila(resultado, nome, atraso = 3000) {
  clearTimeout(estadoPainel.temporizadorFila);
  const fila = resultado.fila_ia;
  if (!fila || !["pendente", "executando", "aguardando"].includes(fila.estado)) return;
  tentarParecer.hidden = true;
  const feitos = resultado.progresso_parecer?.itens_concluidos?.length ?? 0;
  const situacao = {
    pendente: "Aguardando processamento",
    executando: "Gerando parecer",
    aguardando: "Aguardando nova tentativa do provedor"
  }[fila.estado];
  const total = resultado.progresso_parecer?.total ?? resultado.itens.length;
  el("tentativa-estado").textContent = situacao + " · " + feitos + " de " + total + " itens processados" +
    (fila.estado === "aguardando" ? " · Próxima tentativa a partir de " + new Date(fila.disponivel * 1000).toLocaleTimeString() : "");
  if (resultado.aviso_configuracao_fila) {
    el("tentativa-estado").textContent += " " + resultado.aviso_configuracao_fila;
  }
  const atual = estadoPainel.operacao;
  estadoPainel.temporizadorFila = setTimeout(async () => {
    if (atual !== estadoPainel.operacao || estadoPainel.resultado?.id_historico !== resultado.id_historico) return;
    try {
      const resposta = await fetch("/api/historico/" + resultado.id_historico);
      if (!resposta.ok) throw new Error();
      const dados = await lerRespostaPainel(resposta);
      if (atual !== estadoPainel.operacao) return;
      if (["pendente", "executando", "aguardando"].includes(dados.fila_ia?.estado)) acompanharFila(dados, nome);
      else {
        const aberto = estadoPainel.resultado;
        // O painel pode terminar o parecer enquanto o diálogo edita esta revisão.
        for (const campo of ["alertas_confirmados", "decisoes_alertas", "respostas_conferencia"]) {
          if (campo in aberto) dados[campo] = aberto[campo];
        }
        exibirResultado(Object.assign(aberto, dados), nome);
      }
    } catch {
      if (atual !== estadoPainel.operacao) return;
      acompanharFila(resultado, nome, Math.min(30000, atraso * 2));
      el("tentativa-estado").textContent =
        "Não foi possível atualizar o andamento. A revisão continua disponível. O painel tentará consultar a fila novamente.";
    }
  }, atraso);
}

// Revisões anteriores podem ter código, categoria ou apenas a mensagem.
function categoriaAlerta(texto, achado) {
  if (achado?.categoria) return achado.categoria;
  const codigo = achado?.codigo;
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

function perguntaDoGrupo(grupo) {
  const perguntas = grupo.ocorrencias.map(o => o.achado?.orientacao?.pergunta).filter(Boolean);
  if (perguntas.length === grupo.ocorrencias.length && perguntas.every(p => p === perguntas[0])) return perguntas[0];
  return perguntaLegada(grupo.texto, grupo.ocorrencias[0]?.achado);
}

function perguntaLegada(texto, achado) {
  const inciso = texto.match(/inciso ([IVXL]+)\b/)?.[1];
  switch (categoriaAlerta(texto, achado)) {
    case "art39": return "A descrição da ficha técnica corresponde à mercadoria prevista " +
      (inciso ? "no inciso " + inciso : "no inciso indicado em cada item") + "?";
    case "predbc": return "A carga efetiva corresponde ao benefício que o fornecedor declarou?";
    case "origem": return "A origem declarada confere com a mercadoria e a FCI?";
    case "st_entrada": return "A mercadoria está sujeita à ST em SP na data da entrada?";
    case "cest": return "Qual descrição do catálogo de CEST corresponde à mercadoria?";
    case "cbenef": return "Qual dispositivo sustenta o código de benefício para este produto e esta operação?";
    case "regime": return "Qual era o regime do estabelecimento na data de emissão?";
    default: return "Qual dado permite esclarecer este apontamento?";
  }
}

function opcoesConferencia(texto, item, achado) {
  const orientacao = achado?.orientacao;
  const candidatos = () => [...new Set([...(item.referencias_cest ?? []), ...(item.candidatos_cest ?? [])])]
    .map(c => "Correspondência indicada no catálogo: " + c);
  if (Array.isArray(orientacao?.opcoes)) {
    return orientacao.incluir_candidatos_cest ? [...candidatos(), ...orientacao.opcoes] : orientacao.opcoes;
  }
  const pendente = "Ainda não tenho documentação suficiente.";
  switch (categoriaAlerta(texto, achado)) {
    case "art39": return ["A ficha confirma a descrição prevista no inciso.",
      "A descrição da ficha difere da prevista no inciso.", "Há outro benefício fiscal a verificar para esta operação.", pendente];
    case "predbc": return ["A carga efetiva corresponde ao benefício declarado; só o pRedBC está preenchido errado.",
      "A carga efetiva não corresponde ao benefício declarado.", "Solicitei ao fornecedor a correção ou a carta de correção.", pendente];
    case "origem": return ["A FCI ou o cadastro confirma a origem declarada.", "A origem declarada não confere com a mercadoria.", pendente];
    case "st_entrada": return ["A mercadoria não está sujeita à ST em SP nesta data.",
      "A mercadoria está sujeita à ST; o recolhimento na entrada foi providenciado.", pendente];
    case "cest": return [...candidatos(), "Nenhuma das referências consultadas corresponde à mercadoria.", pendente];
    case "cbenef": return ["O documento consultado sustenta o benefício declarado.",
      "O documento consultado indica tratamento diferente do declarado.", pendente];
    case "regime": return ["Optante pelo Simples Nacional na emissão.", "MEI na emissão.", "Regime normal na emissão.", pendente];
    case "carga": return ["O XML contém a alíquota e a redução. Solicito revisão da leitura.",
      "O XML não traz os dois percentuais necessários.", pendente];
    default: return ["Conferi a documentação e ela confirma o dado do XML.", "A documentação consultada diverge do XML.", pendente];
  }
}
