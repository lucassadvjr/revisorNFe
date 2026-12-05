import {buscaItens, el, erro, estado, estadoPainel, linhasItens, mostrarScanner, tentarParecer} from "./base.js";
import {prepararTrecho} from "./trecho.js";
import {campo, linha, texto} from "./danfe.js";
import {exibirConclusao, exibirEntrada, exibirParecer} from "./conclusao.js";
import {exibirResultado} from "./itens.js";
import {alertasParaGabarito} from "./acoes.js";

// Painel do Revisor Fiscal · alertas.js — Busca de itens, conferência de alertas, listas e categorias por código.
// Módulo ES: exporta o que os outros usam; o código de inicialização está em iniciar(), chamado por main.js.
export function normalizarBusca(valor) {
  return String(valor ?? "").normalize("NFD").replace(/\p{Mark}/gu, "").toLowerCase();
}

export function filtrarItens() {
  const termos = normalizarBusca(buscaItens.value).trim().split(/\s+/).filter(Boolean);
  let visiveis = 0;
  const pendentes = new Set();
  if (el("somente-pendentes").checked && estadoPainel.resultado) {
    const confirmados = new Set(estadoPainel.resultado.alertas_confirmados);
    for (const alerta of estadoPainel.resultado.alertas) {
      const item = /^Item (\d+):/.exec(alerta);
      if (item && !confirmados.has(alerta)) pendentes.add(Number(item[1]));
    }
  }
  for (const grupo of new Set(linhasItens.values())) {
    const numeros = grupo.numeros.filter(n => !el("somente-pendentes").checked || pendentes.has(n));
    grupo.linha.hidden = !numeros.length || !termos.every(t => (grupo.texto + " " + numeros.join(" ")).includes(t));
    grupo.linha.cells[0].textContent = numeros.join(", ");
    const extra = grupo.linha.nextElementSibling;
    if (extra?.classList.contains("item-analise-linha")) extra.hidden = grupo.linha.hidden;
    if (!grupo.linha.hidden) visiveis += numeros.length;
  }
  el("contagem-itens").textContent = visiveis
    ? `${visiveis} de ${linhasItens.size} itens`
    : "Nenhum item corresponde à busca.";
}

export function agruparMensagens(valores) {
  const grupos = new Map();
  for (const valor of new Set(valores)) {
    const partes = /^Item (\d+): (.+)$/s.exec(valor);
    let texto = partes?.[2] ?? valor;
    let detalhe;
    // A mesma hipótese do art. 39 muda só o inciso entre itens: uma decisão, um grupo.
    const inciso = /^(Hipótese SP020390, art\. 39, )inciso ([IVXL]+)/.exec(texto);
    if (partes && inciso) {
      detalhe = "inciso " + inciso[2];
      texto = texto.replace(inciso[0], inciso[1] + "inciso indicado por item");
    }
    const chave = JSON.stringify([Boolean(partes), texto]);
    if (!grupos.has(chave)) grupos.set(chave, {texto, ocorrencias: []});
    grupos.get(chave).ocorrencias.push({valor, numero: partes?.[1], detalhe});
  }
  return grupos.values();
}

export const dialogo = el("conferencia");
/* (movido para iniciar) */
export function conferirGrupo(grupo, confirmar) {
  const resultado = estadoPainel.resultado;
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
  prepararTrecho(grupo);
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
      if (estadoPainel.resultado === resultado) {
        mostrarAlertas(resultado);
        if (resultado.parecer) exibirParecer(resultado);
      }
      dialogo.close();
      // A lista é recriada: sem isto o foco cai no <body> e o leitor de tela não anuncia nada.
      el("estado-conferencias").textContent = confirmar
        ? "Decisão registrada para " + alertas.length + (alertas.length === 1 ? " alerta." : " alertas.")
        : "Alerta reaberto.";
      el("titulo-alertas").focus();
    } catch { el("status-conferencia").textContent = "Falha ao salvar. Tente novamente."; }
    finally { salvar.disabled = false; }
  };
  dialogo.showModal();
}

/* (movido para iniciar) */

export function atualizarSelecaoAlertas() {
  const caixas = [...el("alertas").querySelectorAll("input[type=checkbox]")];
  const quantidade = caixas.filter(c => c.checked).length;
  el("acoes-lote").hidden = !caixas.length;
  el("todos-alertas").checked = caixas.length > 0 && quantidade === caixas.length;
  el("todos-alertas").indeterminate = quantidade > 0 && quantidade < caixas.length;
  el("conferir-lote").disabled = !quantidade;
  el("conferir-lote").textContent = quantidade ? "Conferir selecionados (" + quantidade + ")" : "Conferir selecionados";
}
/* (movido para iniciar) */
/* (movido para iniciar) */

// Mantém o texto do achado e troca URLs longas por links curtos para a fonte oficial.
export function textoComFontes(texto) {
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

export function preencherLista(id, valores, resultado = estadoPainel.resultado) {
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
    if (id !== "alertas" && grupo.ocorrencias.some(o => resultado.alertas_decididos_pela_ia?.includes(o.valor))) {
      const marca = document.createElement("small");
      marca.className = "marca-ia";
      marca.textContent = " · decidido pela IA (reabra para decidir você)";
      item.append(marca);
    }
    for (const {numero, detalhe} of grupo.ocorrencias) {
      if (!numero) continue;
      const linha = linhasItens.get(Number(numero))?.linha;
      if (!linha) continue;
      const link = document.createElement("a");
      link.href = "#" + linha.id;
      link.textContent = "Item " + numero + (detalhe ? " · " + detalhe : "");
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
      const assunto = String(grupo.texto ?? "").replace(/\s+/g, " ").slice(0, 80);
      botao.setAttribute("aria-label", `${botao.textContent}: ${assunto}`);
      botao.onclick = () => conferirGrupo(grupo, id === "alertas");
      item.append(botao);
    }
    lista.append(item);
  }
  el(id).replaceChildren(lista);
}

// Decisões de notas anteriores idênticas (mesmo fornecedor, produto e regra): um atalho por tipo de decisão.
// Nada é gravado aqui: o botão só abre o diálogo de conferência já com as ocorrências marcadas.
function atualizarAcoesMemoria(resultado) {
  const area = el("acoes-memoria");
  const sugestoes = new Map((resultado.sugestoes_memoria ?? []).map(s => [s.alerta, s]));
  const porDecisao = {correto: [], divergente: []};
  for (const caixa of el("alertas").querySelectorAll("input[type=checkbox]")) {
    for (const o of caixa.grupo?.ocorrencias ?? []) {
      const sugestao = sugestoes.get(o.valor);
      if (sugestao && porDecisao[sugestao.decisao]) porDecisao[sugestao.decisao].push({...o, texto: caixa.grupo.texto});
    }
  }
  const rotulos = {correto: "XML correto", divergente: "divergência confirmada"};
  const botoes = Object.entries(porDecisao).filter(([, lista]) => lista.length).map(([decisao, ocorrencias]) => {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "subtle";
    botao.textContent = `Rever ${ocorrencias.length} decisão(ões) anterior(es): ${rotulos[decisao]}`;
    botao.onclick = () => conferirGrupo({texto: "Decisões de notas anteriores idênticas", ocorrencias, lote: true}, true);
    return botao;
  });
  area.replaceChildren(...botoes);
  area.hidden = !botoes.length;
}

export function mostrarAlertas(resultado) {
  const feitos = new Set(resultado.alertas_confirmados);
  el("abrir-gabarito").hidden = resultado.modo_analise !== "real" || !resultado.hash_xml ||
    !alertasParaGabarito(resultado).length;
  const pendentes = [...new Set(resultado.alertas)].filter(a => !feitos.has(a));
  preencherLista("alertas", pendentes, resultado);
  atualizarAcoesMemoria(resultado);
  atualizarSelecaoAlertas();
  const decisoes = resultado.decisoes_alertas ?? {};
  for (const [id, tipo] of [["lista-confirmados", "correto"], ["lista-divergentes", "divergente"], ["lista-anteriores", "anterior"]]) {
    const valores = [...feitos].filter(a => (decisoes[a] ?? "anterior") === tipo);
    preencherLista(id, valores);
    el(id).previousElementSibling.hidden = !valores.length;
  }
  const analise = resultado.analise_ia;
  el("pesquisa-ia").hidden = !resultado.id_historico || resultado.modo_analise !== "real" || (!pendentes.length && !analise && !resultado.aviso_analise_ia);
  el("pesquisar-ia").textContent = analise ? "Pesquisar de novo com IA" : "Pesquisar pendências com IA";
  if (resultado.aviso_analise_ia) el("estado-pesquisa").textContent = resultado.aviso_analise_ia;
  else if (analise) {
    el("estado-pesquisa").textContent = "Análise da IA (" + analise.provedor + ", " +
      (analise.usou_busca_web ? "com busca em páginas oficiais" : "sem busca na web") + "): " +
      analise.resolvidas.length + " decidida(s), " + analise.conflitos.length + " conflito(s) com o motor, " +
      (analise.inconclusivas.length - analise.conflitos.length) + " sem base suficiente, " +
      analise.com_o_revisor.length + " dependem de você.";
    const lista = el("inconclusivas-pesquisa");
    lista.replaceChildren(...analise.inconclusivas.filter(i => pendentes.includes(i.alerta)).map(i => {
      const li = document.createElement("li");
      li.textContent = i.alerta + " → " + (i.conflito ? "" : "falta: ") + i.dado_faltante;
      return li;
    }));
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

export function exibirAchados(resultado) {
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

export function exibirFontesLegais(resultado) {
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

export function acompanharFila(resultado, nome) {
  clearTimeout(estadoPainel.temporizadorFila);
  const fila = resultado.fila_ia;
  if (!fila || !["pendente", "executando", "aguardando"].includes(fila.estado)) {
    mostrarScanner("parecer-scanner", false);
    return;
  }
  tentarParecer.hidden = true;
  const feitos = resultado.progresso_parecer?.itens_concluidos?.length ?? 0;
  mostrarScanner("parecer-scanner", true,
    fila.estado === "aguardando" ? "Aguardando a próxima tentativa do provedor de IA…" : "Escrevendo o parecer: " + feitos + " de " + resultado.itens.length + " itens",
    resultado.itens.length ? feitos / resultado.itens.length : null);
  el("tentativa-estado").textContent = "Fila de IA · " + fila.estado + " · " + feitos + " de " +
    resultado.itens.length + " itens · " + fila.provedor + " / " + fila.modelo +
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
      const dados = await resposta.json();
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
      if (atual === estadoPainel.operacao) acompanharFila(resultado, nome);
    }
  }, 3000);
}

// O código estável do achado (regras.py) decide a pergunta; o texto só é usado em revisões antigas.
export function codigoAlerta(texto) {
  const achados = estadoPainel.resultado?.achados ?? [];
  return achados.find(a => a.mensagem === texto || a.mensagem?.endsWith(": " + texto))?.codigo ?? null;
}

export function categoriaAlerta(texto) {
  // Contrato: o motor envia a categoria em cada achado; o código e o texto só valem para revisões antigas.
  const achado = (estadoPainel.resultado?.achados ?? []).find(a => a.mensagem === texto || a.mensagem?.endsWith(": " + texto));
  if (achado?.categoria) return achado.categoria;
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

export // Contrato: pergunta, motivo e opções vêm do motor em achado.orientacao. As funções abaixo (orientarConferencia
// e opcoesConferencia, no ramo final) só atendem a revisões gravadas antes desse campo existir.
function orientacaoDoAlerta(texto) {
  const achado = (estadoPainel.resultado?.achados ?? []).find(a => a.mensagem === texto || a.mensagem?.endsWith(": " + texto));
  return achado?.orientacao?.pergunta ? achado.orientacao : null;
}

function orientarConferencia(texto) {
  const doMotor = orientacaoDoAlerta(texto);
  if (doMotor) return {pergunta: doMotor.pergunta, motivo: doMotor.motivo, fonte: doMotor.fonte};
  const inciso = texto.match(/inciso ([IVXL]+)\b/)?.[1];
  switch (categoriaAlerta(texto)) {
    case "art39": return {
      pergunta: "A descrição da ficha técnica corresponde à mercadoria prevista " +
        (inciso ? "no inciso " + inciso : "no inciso indicado em cada item") + "?",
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

export function opcoesConferencia(texto, item) {
  const doMotor = orientacaoDoAlerta(texto);
  if (doMotor?.opcoes) {
    if (!doMotor.incluir_candidatos_cest) return doMotor.opcoes;
    const candidatos = [...new Set([...(item.referencias_cest ?? []), ...(item.candidatos_cest ?? [])])];
    return [...candidatos.map(c => "Correspondência indicada no catálogo: " + c), ...doMotor.opcoes];
  }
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


export function iniciar() {
  el("cancelar-conferencia").onclick = () => dialogo.close();
  el("pesquisar-ia").onclick = async function () {
    const resultado = estadoPainel.resultado;
    const estado = el("estado-pesquisa");
    const lista = el("inconclusivas-pesquisa");
    this.disabled = true;
    this.setAttribute("aria-busy", "true");
    lista.replaceChildren();
    estado.textContent = "Pesquisando as pendências…";
    try {
      const resposta = await fetch("/api/historico/" + resultado.id_historico + "/pesquisar-pendencias", {method: "POST"});
      const dados = await resposta.json().catch(() => ({}));
      if (!resposta.ok) throw new Error(dados.mensagem || "Falha na pesquisa.");
      const atual = await fetch("/api/historico/" + resultado.id_historico);
      if (!atual.ok) throw new Error("Não foi possível recarregar a revisão.");
      exibirResultado(await atual.json(), estadoPainel.nome);
      lista.replaceChildren();
      estado.textContent = dados.resolvidas.length + " pendência(s) resolvida(s) pela IA (" + dados.provedor + ")" +
        (dados.conflitos.length ? ", " + dados.conflitos.length + " conflito(s) com o motor" : "") +
        (dados.usou_busca_web ? " com busca em páginas oficiais" : " sem busca na web") + ". " +
        dados.inconclusivas.length + " sem conclusão; " + dados.com_o_revisor.length + " dependem de você.";
      for (const i of dados.inconclusivas) {
        const li = document.createElement("li");
        li.textContent = i.alerta + " → falta: " + i.dado_faltante;
        lista.append(li);
      }
    } catch (erro) {
      estado.textContent = erro.message;
    } finally {
      this.disabled = false;
      this.removeAttribute("aria-busy");
    }
  };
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
  el("todos-alertas").onchange = function () {
    for (const caixa of el("alertas").querySelectorAll("input[type=checkbox]")) caixa.checked = this.checked;
    atualizarSelecaoAlertas();
  };
  el("conferir-lote").onclick = () => {
    const ocorrencias = [...el("alertas").querySelectorAll("input:checked")].flatMap(c => c.grupo.ocorrencias.map(o => ({...o, texto: c.grupo.texto})));
    if (ocorrencias.length) conferirGrupo({texto: "Conferência em lote", ocorrencias, lote: true}, true);
  };
}
