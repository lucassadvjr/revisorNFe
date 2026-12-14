// Painel do Revisor Fiscal · conclusao.js — Estado da revisão, entrada no Bluesoft, limites e parecer.
// Scripts clássicos carregados em ordem (defer) e compartilhando o escopo global; ver index.html.
// A conclusão vem calculada pelo backend (revisor_fiscal/conclusao.py), a mesma usada no histórico e na exportação.
function estadoRevisao(resultado) {
  if (resultado.conclusao?.tipo) return resultado.conclusao;
  return {tipo: "pendente", mensagem: "Conclusão indisponível nesta resposta. Abra a revisão de novo pelo histórico."};
}

function pendenciasPorItem(resultado) {
  const feitos = new Set(resultado.alertas_confirmados ?? []);
  const decisoes = resultado.decisoes_alertas ?? {};
  const porItem = new Map();
  const achadosErros = indexarAchados(resultado, "erro");
  const achadosAlertas = indexarAchados(resultado, "alerta");
  const marcar = (numero, tipo) => {
    if (!porItem.has(numero)) porItem.set(numero, {erros: 0, pendentes: 0, divergentes: 0});
    porItem.get(numero)[tipo]++;
  };
  for (const erro of resultado.erros ?? []) {
    const n = numeroDoApontamento(erro, achadosErros);
    if (n != null) marcar(n, "erros");
  }
  for (const alerta of new Set(resultado.alertas ?? [])) {
    const n = numeroDoApontamento(alerta, achadosAlertas);
    if (n == null) continue;
    if (!feitos.has(alerta)) marcar(n, "pendentes");
    else if (decisoes[alerta] === "divergente") marcar(n, "divergentes");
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
  if (typeof exibirBluesoft === "function") exibirBluesoft(resultado);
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
    const chave = JSON.stringify([item.fornecedor, item.cfop_entrada, item.motivo, item.credito, item.credito_pis_cofins?.texto,
      item.conferir]);
    if (!grupos.has(chave)) grupos.set(chave, {item, numeros: [], detalhes: []});
    grupos.get(chave).numeros.push(item.numero);
    grupos.get(chave).detalhes.push([item.numero, item.detalhes ?? []]);
  }
  const corpo = document.createDocumentFragment();
  for (const {item, numeros, detalhes} of grupos.values()) {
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
    if (soma.erros || soma.divergentes) {
      const botao = atalhoRevisao((soma.erros + soma.divergentes) + " divergência(s)",
        () => abrirDivergencias(numeros), "Ver divergências dos itens " + numeros.join(", "));
      botao.classList.add("selo");
      botao.dataset.tom = "erro";
      situacao.append(botao);
    }
    if (soma.pendentes) {
      const botao = atalhoRevisao(soma.pendentes + " pendente(s)",
        () => abrirPendencias(numeros), "Conferir pendências dos itens " + numeros.join(", "));
      botao.classList.add("selo");
      botao.dataset.tom = "aviso";
      situacao.append(botao);
    }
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
    credito.textContent = "ICMS: " + item.credito;
    entrada.append(cfop, motivo, credito);
    if (item.credito_pis_cofins?.texto) {
      const contribuicoes = document.createElement("p");
      contribuicoes.className = "credito";
      contribuicoes.textContent = "PIS/COFINS: " + item.credito_pis_cofins.texto;
      entrada.append(contribuicoes);
    }
    const conferir = document.createElement("td");
    const lista = document.createElement("ul");
    for (const texto of item.conferir) {
      const li = document.createElement("li");
      li.textContent = texto;
      lista.append(li);
    }
    conferir.append(lista);
    for (const [numeroItem, linhas] of detalhes) {
      if (!linhas.length) continue;
      const bloco = document.createElement("ul");
      bloco.className = "detalhes-item";
      if (numeros.length > 1) bloco.dataset.item = "Item " + numeroItem;
      for (const texto of linhas) {
        const li = document.createElement("li");
        li.textContent = texto;
        bloco.append(li);
      }
      conferir.append(bloco);
    }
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

const ESTADOS_OBSERVACAO = {
  confirmado: ["Confirmado", "ok"], divergente: ["Divergente", "erro"],
  a_verificar: ["A verificar", "aviso"], informado: ["Informado", "neutro"],
};

function exibirObservacoes(resultado) {
  const conferencia = resultado.observacoes_nota;
  const declaracoes = conferencia?.declaracoes ?? [];
  el("secao-observacoes").hidden = !conferencia;
  el("qtd-observacoes").textContent = declaracoes.length;
  if (!conferencia) return;
  el("secao-observacoes").open = declaracoes.some(d => d.estado === "divergente");
  el("lista-observacoes").replaceChildren(...declaracoes.map(dec => {
    const li = document.createElement("li");
    const [rotulo, tom] = ESTADOS_OBSERVACAO[dec.estado] ?? [dec.estado, "neutro"];
    const selo = document.createElement("span");
    selo.className = "selo";
    selo.dataset.tom = tom;
    selo.textContent = rotulo;
    const titulo = document.createElement("strong");
    titulo.textContent = " " + dec.descricao + " ";
    const detalhe = document.createElement("span");
    detalhe.textContent = "· " + dec.origem + " · XML: " + dec.encontrado
      + (dec.esperado && dec.esperado !== "—" ? " (esperado: " + dec.esperado + ")" : "");
    const trecho = document.createElement("q");
    trecho.textContent = dec.trecho;
    li.append(selo, titulo, detalhe, document.createElement("br"), trecho);
    return li;
  }));
  if (!declaracoes.length) {
    const li = document.createElement("li");
    li.textContent = "Nenhuma declaração reconhecida no texto. Leia o texto integral.";
    el("lista-observacoes").append(li);
  }
  const referencias = conferencia.referencias_legais ?? [];
  el("limites-observacoes").textContent = (referencias.length ? "Atos citados: " + referencias.join("; ") + ". " : "")
    + (conferencia.limites ?? "");
  el("texto-observacoes").replaceChildren(...(conferencia.textos ?? []).map(registro => {
    const p = document.createElement("p");
    const origem = document.createElement("strong");
    origem.textContent = registro.origem + ": ";
    p.append(origem, registro.texto);
    return p;
  }));
}

const ESTADOS_DIAGNOSTICO = {
  confere: ["Conferido", "ok"], validado: ["Validado", "ok"], dispensado: ["Dispensado", "neutro"],
  verificado: ["Verificado", "ok"], "sem cobertura": ["Cobertura insuficiente", "aviso"],
  diverge: ["Divergência", "erro"], divergente: ["Divergência", "erro"],
  obrigatorio_ausente: ["Obrigatório e ausente", "erro"], revogada: ["Referência revogada", "aviso"],
  inconclusivo: ["Pendente de comprovação", "aviso"], a_verificar: ["A verificar", "aviso"],
  cobertura_insuficiente: ["Cobertura insuficiente", "aviso"],
  "sem dados": ["Sem dados para a conta", "neutro"],
  aplicavel: ["Aplicável no recorte", "ok"], nao_aplicavel: ["Fora da hipótese", "neutro"],
};

function exibirDiagnosticoTributario(resultado) {
  const itens = resultado.itens.filter(item => item.cobertura || item.referencias_declaradas?.length);
  el("diagnostico-tributario").hidden = !itens.length;
  if (!itens.length) return;
  const seletor = el("diagnostico-item");
  const destino = el("diagnostico-conteudo");
  const anterior = seletor.value;
  const id = String(resultado.id_historico ?? "");
  const mesmoDocumento = id && seletor.dataset.revisao === id;
  seletor.dataset.revisao = id;
  seletor.replaceChildren(...itens.map((item, indice) => new Option(
    `Item ${item.numero} · ${item.descricao ?? ""}`, String(indice)
  )));
  if (mesmoDocumento && Number(anterior) < itens.length) seletor.value = anterior;

  function exibirItem() {
    const item = itens[Number(seletor.value)];
    destino.replaceChildren();
    const tabela = document.createElement("ul");
    tabela.className = "matriz-tributaria";
    function linha(titulo, estado, detalhe, fonte) {
      const registro = document.createElement("li");
      const nome = document.createElement("strong");
      nome.textContent = titulo;
      const [rotulo, tom] = ESTADOS_DIAGNOSTICO[estado] ?? [String(estado ?? "A verificar").replaceAll("_", " "), "neutro"];
      registro.append(nome, selo(rotulo, tom));
      if (detalhe) {
        const texto = document.createElement("p");
        texto.textContent = detalhe;
        registro.append(texto);
      }
      if (typeof fonte === "string" && fonte.startsWith("https://")) {
        const link = document.createElement("a");
        link.href = fonte;
        link.target = "_blank";
        link.rel = "noopener noreferrer";
        link.textContent = "Consultar fundamento";
        registro.append(link);
      }
      tabela.append(registro);
    }

    const icms = item.diagnostico_icms_pescado;
    if (icms) {
      const declarado = icms.declarado ?? {};
      const identidade = [
        declarado.cst && `CST ${declarado.cst}`,
        declarado.csosn && `CSOSN ${declarado.csosn}`,
        declarado.cbenef && `cBenef ${declarado.cbenef}`,
        declarado.valor_icms != null && `ICMS no XML R$ ${String(declarado.valor_icms).replace(".", ",")}`,
      ].filter(Boolean);
      linha("ICMS · enquadramento jurídico", icms.estado,
        [identidade.length ? "Declarado: " + identidade.join(" · ") + "." : "", icms.resumo]
          .filter(Boolean).join(" "), icms.fonte);
      if (icms.alternativas?.length) {
        const arvore = document.createElement("details");
        const titulo = document.createElement("summary");
        titulo.textContent = "Condições e tratamentos alternativos de ICMS";
        const condicoes = document.createElement("ul");
        for (const opcao of icms.alternativas) {
          const condicao = document.createElement("li");
          condicao.textContent = [opcao.rotulo, opcao.motivo].filter(Boolean).join(" · ");
          condicoes.append(condicao);
        }
        arvore.append(titulo, condicoes);
        tabela.lastElementChild.append(arvore);
      }
    }
    const cest = item.diagnostico_cest;
    if (cest) {
      linha("CEST · obrigação documental", cest.estado, cest.resumo, cest.fonte);
      linha("ICMS-ST · incidência", cest.estado_icms_st, cest.indicio_st_xml
        ? "O XML contém indício de ST. Confirme a legislação da operação."
        : "Confirme a incidência pela legislação da operação.", cest.fonte);
    }
    const reforma = item.enquadramento_ibscbs;
    if (reforma) linha("IBS/CBS · CST, classificação e redução", reforma.estado,
      [...(reforma.divergencias ?? []), ...(reforma.pendencias ?? [])].join(" "), reforma.fonte);
    const ipi = item.conferencia_ipi;
    if (ipi?.enquadramento_juridico) linha("IPI · enquadramento jurídico", "cobertura_insuficiente",
      [ipi.tratamento_declarado, ipi.limite_juridico].filter(Boolean).join(" · "));
    const contribuicoes = item.conferencia_pis_cofins?.cst_ncm;
    if (contribuicoes?.estado) {
      linha("PIS/COFINS · CST e NCM", contribuicoes.estado,
        [contribuicoes.motivo, contribuicoes.condicao, contribuicoes.norma].filter(Boolean).join(" · "),
        contribuicoes.fonte);
    }
    for (const [titulo, estado] of Object.entries(item.cobertura ?? {})) {
      if ((cest && titulo === "CEST") || (icms && titulo === "ICMS do pescado (enquadramento jurídico)")
          || (contribuicoes && titulo === "PIS/COFINS (CST × NCM)")) continue;
      linha(titulo, estado);
    }
    for (const ref of item.referencias_declaradas ?? []) {
      linha(`${ref.referencia} · ${ref.origem}`, ref.estado, ref.motivo, ref.fonte);
    }
    const memoria = (resultado.memoria_calculo?.itens ?? []).find(m => m.numero === item.numero);
    const divergencias = memoria?.passos.filter(passo => passo.estado === "diverge") ?? [];
    if (divergencias.length) {
      const detalhes = document.createElement("details");
      const resumo = document.createElement("summary");
      resumo.textContent = "Diferenças calculadas · XML × referência de cálculo";
      detalhes.append(resumo);
      const montar = () => {
        if (!detalhes.open) return;
        detalhes.append(tabelaPassos(divergencias));
        detalhes.removeEventListener("toggle", montar);
      };
      detalhes.addEventListener("toggle", montar);
      destino.append(detalhes);
    }
    destino.prepend(tabela);
  }
  seletor.onchange = exibirItem;
  exibirItem();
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
  const escopo = {
    demonstracao: "Demonstração. ",
    conferencia_documental: "Conferência parcial do XML para Minas Gerais. ",
  }[resultado.modo_analise] ?? "";
  el("escopo-conclusao").textContent = {
    real: "Revisão fiscal para SP",
    conferencia_documental: "Minas Gerais · conferência documental parcial",
    demonstracao: "Demonstração · dados de exemplo",
  }[resultado.modo_analise] ?? "Revisão anterior · escopo original";
  const conclusao = el("conclusao-nota");
  conclusao.textContent = escopo + estado.mensagem;
  if (pendenciasDosItens(resultado).length) {
    conclusao.append(" ", atalhoRevisao("Conferir pendências", () => abrirPendencias()));
  } else if (estado.tipo === "pendente" && resultado.alertas_confirmados?.length) {
    conclusao.append(" ", atalhoRevisao("Ver conferências registradas", abrirConferidos));
  }
  if (estado.tipo === "divergente") {
    conclusao.append(" ", atalhoRevisao("Ver divergências", () => abrirDivergencias()));
  }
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
      /^(?:divergencia\b|divergente\b|incompativel\b|o motor identificou divergencia\b|decisao registrada pelo revisor: divergente\b)/.test(conclusao)) {
    return "divergente";
  }
  if (/\((?:fora do recorte|fora de cobertura|fora do escopo[^()]*|nao aplicavel)\)$/.test(titulo)) return "fora";
  if (/\((?:inconclusiv[oa]|pendente[^()]*|alerta|sem correspondencia no recorte)\)$/.test(titulo) ||
      /^(?:inconclusiv[oa]\b|pendente\b|alerta registrado\b|[^.!?]*fiscal inconclusiv[oa]\b|nao (?:foi|e) possivel (?:concluir|confirmar|determinar)\b|nao ha elementos\b|a conferencia nao permite conclusao\b|dados insuficientes\b|informacao insuficiente\b)/.test(conclusao) ||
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
    situacao.textContent = estado === "divergente" ? "Divergência" : "Pendência";
    bloco.append(situacao, " ");
  }
  if (fundamento.regra) {
    const regra = document.createElement("strong");
    regra.textContent = fundamento.regra.replace(/\s*\([^()]+\)$/, "");
    bloco.append(regra);
  }
  if (fundamento.numeros.length) {
    const itens = document.createElement("small");
    itens.textContent = `${fundamento.numeros.length === 1 ? "Item" : "Itens"} ${fundamento.numeros.join(", ")}`;
    bloco.append(" · ", itens);
  }
  const linhas = fundamento.linhas;
  const valor = rotulo => linhas.find(linha => linha.startsWith(rotulo + ": "))?.slice(rotulo.length + 2);
  const conclusao = valor("Conclusão");
  const acao = valor("Para concluir");
  const justificativa = valor("Evidência");
  const conclusaoGenerica = /^(?:pendente de comprovação|enquadramento fiscal inconclusivo|divergência (?:registrada|identificada)|alerta registrado|informação insuficiente)\.?$/i;
  const motivo = conclusao && !conclusaoGenerica.test(conclusao) ? conclusao
    : (estado === "inconclusivo" ? acao : justificativa) || justificativa || conclusao || linhas[0];
  for (const texto of new Set([motivo, acao])) {
    if (!texto) continue;
    const p = document.createElement("p");
    if (texto === motivo) p.className = "parecer-conclusao";
    p.textContent = texto === acao && texto !== motivo ? "Conferir: " + texto : texto;
    bloco.append(p);
  }
  const tecnicas = linhas.filter(linha => !["Conclusão", "Para concluir", "Evidência"].some(rotulo =>
    linha === `${rotulo}: ${motivo}` || linha === `${rotulo}: ${acao}`) && linha !== motivo);
  if (tecnicas.length) {
    const detalhes = document.createElement("details");
    detalhes.className = "parecer-detalhes";
    const resumo = document.createElement("summary");
    resumo.textContent = "Evidências e critérios";
    detalhes.append(resumo);
    for (const texto of tecnicas) {
      const p = document.createElement("p");
      p.textContent = texto;
      detalhes.append(p);
    }
    bloco.append(detalhes);
  }
  return bloco;
}

function agruparParecerPorProduto(parecer, itens) {
  const grupos = new Map();
  for (const {numero, descricao, blocos} of parecer.itens.values()) {
    const item = itens.get(numero);
    const nome = item?.descricao || descricao;
    const chave = nome && item && (item.codigo_produto || item.gtin || item.ncm)
      ? JSON.stringify([item.codigo_produto || "", item.gtin || "", normalizarBusca(nome).trim(), item.ncm || ""])
      : numero;
    if (!grupos.has(chave)) grupos.set(chave, {nome, numeros: [], conferencias: new Map()});
    const grupo = grupos.get(chave);
    if (numero !== null) grupo.numeros.push(numero);
    for (const bloco of blocos) {
      const chaveBloco = JSON.stringify(bloco);
      if (!grupo.conferencias.has(chaveBloco)) grupo.conferencias.set(chaveBloco, {...bloco, numeros: []});
      if (numero !== null) grupo.conferencias.get(chaveBloco).numeros.push(numero);
    }
  }
  return grupos.values();
}

function filtrarParecer() {
  const filtro = el("filtro-parecer").querySelector(":checked").value;
  const todos = filtro === "todos";
  let visiveis = 0;
  for (const secao of el("parecer").querySelectorAll(":scope > section")) {
    let corresponde = false;
    for (const apontamento of secao.querySelectorAll(".parecer-fundamento")) {
      apontamento.hidden = !todos && apontamento.dataset.situacao !== filtro;
      if (!apontamento.hidden) {
        corresponde = true;
        visiveis++;
      }
    }
    secao.hidden = !todos && !corresponde;
    const outras = secao.querySelector(".parecer-outras-conferencias");
    if (outras) outras.hidden = !todos;
  }
  el("contagem-filtro-parecer").textContent = visiveis === 0 ? "Nenhum apontamento neste filtro."
    : visiveis === 1 ? "1 apontamento" : `${visiveis} apontamentos`;
}

el("filtro-parecer").addEventListener("change", filtrarParecer);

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
        ? [resultado.aviso_parecer || "A resposta da IA não passou na validação.",
          resultado.origem_parecer === "pendente" && resultado.parecer
            ? "As conferências do motor estão disponíveis abaixo." : ""].filter(Boolean).join(" ")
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
  for (const {nome, numeros, conferencias} of agruparParecerPorProduto(parecer, itens)) {
    const secao = document.createElement("section");
    const titulo = document.createElement("h4");
    const identificacao = `${numeros.length === 1 ? "Item" : "Itens"} ${numeros.join(", ")}`;
    if (!numeros.length) titulo.textContent = "Conferências da nota";
    else {
      secao.dataset.itemParecer = numeros.join(" ");
      titulo.textContent = [nome, identificacao].filter(Boolean).join(" · ");
    }
    const cabecalho = document.createElement("header");
    cabecalho.className = "parecer-produto-cabecalho";
    if (nome && numeros.length) {
      titulo.textContent = nome;
      const itensXml = document.createElement("span");
      itensXml.className = "parecer-itens-xml";
      itensXml.textContent = identificacao;
      cabecalho.append(titulo, itensXml);
    } else cabecalho.append(titulo);
    secao.append(cabecalho);
    const outras = document.createElement("details");
    outras.className = "parecer-outras-conferencias";
    const resumo = document.createElement("summary");
    outras.append(resumo);
    let restantes = 0;
    const classificados = [...conferencias.values()].map(bloco => ({bloco, estado: estadoFundamento(bloco)}));
    const prioridade = {divergente: 0, inconclusivo: 1, normal: 2, fora: 3};
    classificados.sort((a, b) => prioridade[a.estado] - prioridade[b.estado]);
    const contagem = ["divergente", "inconclusivo"].flatMap(estado => {
      const total = classificados.filter(conferencia => conferencia.estado === estado).length;
      if (!total) return [];
      return [total + (estado === "divergente"
        ? (total === 1 ? " divergência" : " divergências")
        : (total === 1 ? " pendência" : " pendências"))];
    });
    if (contagem.length) {
      const situacao = document.createElement("p");
      situacao.className = "hint";
      situacao.textContent = "Total no cartão: " + contagem.join(" · ");
      if (numeros.length && pendenciasDosItens(resultado, numeros).length) {
        situacao.append(" · ", atalhoRevisao("Conferir pendências", () => abrirPendencias(numeros),
          "Conferir pendências: " + identificacao));
      }
      secao.append(situacao);
    }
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
      secao.append(outras);
    }
    relatorio.append(secao);
  }
  el("filtros-parecer").hidden = !relatorio.querySelector(".parecer-fundamento");
  for (const filtro of ["todos", "divergente", "inconclusivo"]) {
    const seletor = filtro === "todos" ? ".parecer-fundamento" : `.parecer-fundamento[data-situacao="${filtro}"]`;
    el(`total-parecer-${filtro}`).textContent = relatorio.querySelectorAll(seletor).length;
  }
  filtrarParecer();
}

// Memória de cálculo montada pelo motor (revisor_fiscal/memoria_calculo.py).
const TOM_ESTADO = {confere: "ok", diverge: "erro", inconclusivo: "aviso"};

function tabelaPassos(passos) {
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
      if (campo === "diferenca" && passo.tolerancia) celula.title = "Tolerância " + passo.tolerancia;
    }
    linha.insertCell().append(selo(passo.estado, TOM_ESTADO[passo.estado] ?? "aviso"));
    const rotulos = ["Conta", "Cálculo", "XML", "Calculado", "Diferença", "Resultado"];
    [...linha.cells].forEach((celula, i) => { celula.dataset.rotulo = rotulos[i]; });
  }
  tabela.append(corpo);
  return tabela;
}

function blocoMemoria(id, titulo, passos) {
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
  bloco.dataset.temPendencias = String(passos.some(p => p.estado !== "confere"));
  bloco.dataset.temPassos = String(passos.length > 0);
  bloco.append(resumo);
  bloco.open = id === "memoria-nota" && bloco.dataset.temPendencias === "true";
  function montarTabela() {
    if (!bloco.open) return;
    const tabela = tabelaPassos(passos);
    filtrarLinhasMemoria(tabela, el("memoria-so-divergencias").checked);
    bloco.append(tabela);
    bloco.removeEventListener("toggle", montarTabela);
  }
  bloco.addEventListener("toggle", montarTabela);
  montarTabela();
  return bloco;
}

function exibirMemoria(resultado) {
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

function filtrarLinhasMemoria(tabela, somente) {
  for (const linha of tabela.querySelectorAll("tbody tr")) {
    linha.hidden = somente && linha.dataset.estado === "confere";
  }
}

function aplicarFiltroMemoria() {
  const somente = el("memoria-so-divergencias").checked;
  let visiveis = 0;
  for (const bloco of el("memoria-conteudo").querySelectorAll(".memoria-bloco")) {
    bloco.hidden = (somente ? bloco.dataset.temPendencias : bloco.dataset.temPassos) !== "true";
    if (!bloco.hidden) visiveis++;
    const tabela = bloco.querySelector("table");
    if (tabela) filtrarLinhasMemoria(tabela, somente);
  }
  const estado = el("memoria-filtro-estado");
  estado.hidden = !somente && visiveis > 0;
  estado.textContent = visiveis ? `${visiveis} seções com divergências ou cálculos inconclusivos.`
    : somente ? "Nenhum cálculo divergente ou inconclusivo." : "Nenhum cálculo disponível.";
}
el("memoria-so-divergencias").addEventListener("change", aplicarFiltroMemoria);

// Planilha da entrada: uma linha por item, para conferir o pedido no ERP (Excel pt-BR: ";" e vírgula decimal).
function csvEntrada(resultado) {
  const orientacao = resultado.orientacao_entrada;
  const pendencias = pendenciasPorItem(resultado);
  const numero = valor => valor == null || valor === "" ? "" : String(valor).replace(".", ",");
  const cabecalho = ["Item", "Descrição", "NCM", "CFOP fornecedor", "CST/CSOSN", "cBenef", "Quantidade", "Unidade",
    "Valor produto", "Base ICMS", "Alíquota ICMS", "ICMS", "Carga efetiva %", "ICMS-ST", "CFOP entrada",
    "Crédito", "CST PIS/COFINS", "PIS XML", "COFINS XML", "Crédito PIS estimado", "Crédito COFINS estimado",
    "Crédito PIS/COFINS", "GTIN", "GTIN tributável", "Unidade tributável", "Quantidade tributável", "Unidades por embalagem",
    "Origem do fator", "Custo pela nota", "Custo por unidade comercial", "Custo por unidade", "IPI XML",
    "DIFAL estimado", "ST na entrada: VA", "ST na entrada: IC", "Pedido", "Item pedido", "Divergências", "Alertas pendentes", "Conclusão da revisão"];
  const linhas = resultado.itens.map(item => {
    const entrada = orientacao?.itens.find(e => e.numero === item.numero) ?? {};
    const p = pendencias.get(item.numero) ?? {erros: 0, pendentes: 0, divergentes: 0};
    return [item.numero, item.descricao, item.ncm, item.cfop, item.cst ?? item.csosn, item.cbenef, numero(item.q_com),
      item.u_com, numero(item.v_prod), numero(item.base_icms), numero(item.aliquota), numero(item.valor_icms),
      numero(item.carga_efetiva_xml ?? item.carga_nominal_xml), numero(item.icms_st), entrada.cfop_entrada ?? "a definir",
      entrada.credito ?? "", item.pis?.CST ?? "", numero(item.pis?.valor), numero(item.cofins?.valor),
      numero(entrada.credito_pis_cofins?.pis), numero(entrada.credito_pis_cofins?.cofins), entrada.credito_pis_cofins?.texto ?? "",
      item.gtin, item.gtin_trib, item.u_trib, numero(item.q_trib), numero(entrada.embalagem?.fator),
      entrada.embalagem?.origem_fator ?? "", numero(entrada.embalagem?.custo_total),
      numero(entrada.embalagem?.custo_comercial), numero(entrada.embalagem?.custo_unidade),
      numero(item.ipi?.vIPI), numero(entrada.difal?.difal), numero(entrada.st_entrada?.va), numero(entrada.st_entrada?.ic),
      item.pedido, item.item_pedido, p.erros + p.divergentes, p.pendentes, estadoRevisao(resultado).tipo];
  });
  const celula = valor => {
    const texto = String(valor ?? "");
    return /[";\n\r]|^[=+\-@]/.test(texto) ? '"' + texto.replace(/^([=+\-@])/, "'$1").replace(/"/g, '""') + '"' : texto;
  };
  return "\ufeff" + [cabecalho, ...linhas].map(l => l.map(celula).join(";")).join("\r\n") + "\r\n";
}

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
