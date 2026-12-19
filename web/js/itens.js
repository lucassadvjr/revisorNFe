// Painel do Revisor Fiscal · itens.js — Pesquisa de pauta/PMPF, base por MVA e montagem do resultado.
// Scripts clássicos carregados em ordem (defer) e compartilhando o escopo global; ver index.html.
function resumoCbenef(item, incompatibilidadeCst) {
  const cobertura = item.cobertura?.["Correspondência cBenef na edição"];
  if (!item.cbenef) {
    return cobertura?.startsWith("ausente, exigido") ? [cobertura] : [];
  }
  const entradaMg = cobertura === "aplicação na entrada em MG não conferida";
  const localizado = item.dispositivo_cbenef || cobertura === "localizado" || entradaMg;
  const tabela = localizado ? "Localizado na tabela cBenef"
    : cobertura === "ausente na edição" ? "Código fora da edição consultada" : cobertura;
  return [incompatibilidadeCst ? "CST do XML incompatível com o código na tabela" : null,
    entradaMg ? "Aplicação na entrada em MG não conferida"
      : localizado ? "Enquadramento pendente: conferir produto e operação" : null,
    tabela, item.comparacao_art39,
  ].filter(Boolean);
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
    ? "PMPF · " + (pmpf.fora_recorte ? "Fora da tabela local" : situacoes[pmpf.estado])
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

const rotulosOrigemParecer = {
  ollama: "Ollama local", gemini: "Google Gemini", freellm: "FreeLLMAPI",
  eazydata: "DeepSeek via EazyData", openrouter: "OpenRouter", nvidia: "NVIDIA", motor: "Motor determinístico",
  misto: "Múltiplas origens", nao_registrada: "Origem da resposta não registrada",
};

function exibirResultado(resultado, nome) {
  if (estadoPainel.resultado !== resultado && (!resultado.id_historico ||
      estadoPainel.resultado?.id_historico !== resultado.id_historico)) {
    estadoPainel.filtroAlertas = [];
    el("filtro-parecer").querySelector('[value="todos"]').checked = true;
    el("retorno-conferencia").hidden = true;
    el("alertas").replaceChildren();
  }
  estadoPainel.resultado = resultado;
  estadoPainel.nome = nome;
  tentarParecer.disabled = false;
  tentarParecer.hidden = !resultado.id_historico || Object.hasOwn(rotulosOrigemParecer, resultado.origem_parecer);
  el("tentativa-estado").textContent = "";
  baixar.hidden = false;
  const revisada = resultado.status === "revisada";
  const rotuloRevisao = {
    real: "Revisão real",
    conferencia_documental: "Conferência parcial do XML",
  }[resultado.modo_analise] ?? "Revisão de demonstração ou anterior";
  estado.textContent = revisada ? rotuloRevisao + " · " + nome : resultado.mensagem;
  el("imprimir").hidden = !revisada;
  el("relatorio").hidden = !revisada;
  exibirArcade(resultado);
  if (!revisada) return;
  exibirEntrada(resultado);
  exibirConclusao(resultado);
  exibirCobertura(resultado);
  exibirObservacoes(resultado);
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
  el("total-itens").replaceChildren(resultado.itens.length
    ? atalhoRevisao(resultado.itens.length, () => focarTrecho(el("titulo-itens")), "Ver itens da NF-e") : "0");
  el("total-erros").replaceChildren(resultado.erros.length
    ? atalhoRevisao(resultado.erros.length, () => abrirDivergencias(), "Ver divergências apontadas pelo motor") : "0");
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
  const cbenefIncompativeis = new Set((resultado.achados ?? [])
    .filter(achado => achado.codigo === "CBENEF_INCOMPATIVEL_CST").map(achado => Number(achado.item)));
  const fontesPorItem = new Map();
  for (const fonte of resultado.fontes_legais ?? []) {
    for (const numero of new Set(fonte.itens ?? [])) {
      if (!fontesPorItem.has(numero)) fontesPorItem.set(numero, []);
      fontesPorItem.get(numero).push(fonte);
    }
  }
  const memoriaPorItem = new Map((resultado.memoria_calculo?.itens ?? []).map(m => [m.numero, m]));
  function criarLinhaItem(item, numeros) {
    const linha = document.createElement("tr");
    linha.id = "item-nfe-" + item.numero;
    linha.tabIndex = -1;
    const detalhesItem = document.createDocumentFragment();
    for (const [indice, campo] of camposItem.entries()) {
      const celula = linha.insertCell();
      celula.dataset.rotulo = titulosItem[indice];
      celula.textContent = item[campo] ?? "—";
      if (campo === "cst") {
        if (item.cst && item.csosn) {
          celula.textContent = `${item.cst} / ${item.csosn}`;
        } else if (item.csosn) {
          celula.dataset.rotulo = "CSOSN";
          celula.textContent = item.csosn;
        } else if (item.cst) {
          celula.dataset.rotulo = "CST";
        }
      }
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
        if (pauta) detalhesItem.append(pauta);
        const mva = conferenciaMvaSt(item);
        if (mva) detalhesItem.append(mva);
        const detalhes = document.createElement("details");
        const titulo = document.createElement("summary");
        titulo.textContent = "Detalhes das referências do item";
        detalhes.append(titulo);
        const referencias = (fontesPorItem.get(item.numero) ?? [])
          .map(fonte => [fonte.dispositivo, fonte.url, fonte.resumo]);
        if (item.dispositivo_cbenef) referencias.push([
          item.dispositivo_cbenef, resultado.tabela_cbenef?.fonte, item.descricao_cbenef,
        ]);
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
        detalhesItem.append(detalhes);
      }
      if (campo === "descricao" && item.cobertura) {
        const detalhes = document.createElement("details");
        const titulo = document.createElement("summary");
        titulo.textContent = "Conferências e evidências";
        detalhes.append(titulo);
        if (memoriaPorItem.has(item.numero)) {
          const contas = document.createElement("a");
          contas.href = "#memoria-item-" + item.numero;
          contas.textContent = "Ver as contas deste item";
          contas.onclick = evento => {
            if (evento.ctrlKey || evento.metaKey || evento.altKey || evento.shiftKey) return;
            const alvo = el("memoria-item-" + item.numero);
            if (!alvo) return;
            evento.preventDefault();
            if (alvo.hidden) {
              el("memoria-so-divergencias").checked = false;
              aplicarFiltroMemoria();
            }
            alvo.open = true;
            focarTrecho(alvo.querySelector("summary"));
          };
          detalhes.append(contas);
        }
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
          p.textContent = interestadual.motivo
            ? "Alíquota interestadual inconclusiva. " + interestadual.motivo + "."
            : "Alíquota interestadual: origem " + interestadual.origem + " · XML " + interestadual.pICMS +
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
        detalhesItem.append(detalhes);
      }
      if (campo === "cbenef" && item.dispositivo_cbenef) {
        const referencia = document.createElement("span");
        referencia.className = "referencia-cbenef";
        const codigo = document.createElement("strong");
        codigo.textContent = item.cbenef;
        const fonte = resultado.tabela_cbenef?.fonte;
        const dispositivo = document.createElement(/^https?:\/\//i.test(fonte ?? "") ? "a" : "span");
        dispositivo.className = "dispositivo";
        dispositivo.textContent = item.dispositivo_cbenef.replace(/\bArtigo 0*(\d+)\b/i, "Art. $1");
        if (dispositivo.tagName === "A") {
          dispositivo.href = fonte;
          dispositivo.target = "_blank";
          dispositivo.rel = "noopener noreferrer";
        }
        referencia.append(codigo, dispositivo);
        if (item.descricao_cbenef) {
          const objeto = document.createElement("span");
          objeto.className = "dispositivo objeto-cbenef";
          objeto.textContent = item.descricao_cbenef;
          referencia.append(objeto);
        }
        celula.replaceChildren(referencia);
      }
      if (campo === "cbenef") {
        const linhas = resumoCbenef(item, numeros.some(numero => cbenefIncompativeis.has(numero)));
        if (linhas.length) {
          const resumo = document.createElement("ul");
          resumo.className = "conferencia-cbenef";
          for (const texto of linhas) {
            const linha = document.createElement("li");
            linha.textContent = texto;
            resumo.append(linha);
          }
          celula.append(resumo);
        }
      }
    }
    const evidencias = (memoriaPorItem.get(item.numero)?.passos ?? []).filter(passo => passo.estado === "diverge");
    if (evidencias.length) {
      const bloco = document.createElement("details");
      bloco.className = "evidencia-item";
      const resumo = document.createElement("summary");
      resumo.textContent = "Evidência das divergências de cálculo · item " + item.numero;
      bloco.append(resumo);
      function mostrarEvidencias() {
        if (!bloco.open) return;
        bloco.append(tabelaPassos(evidencias));
        bloco.removeEventListener("toggle", mostrarEvidencias);
      }
      bloco.addEventListener("toggle", mostrarEvidencias);
      detalhesItem.prepend(bloco);
    }
    linha.insertCell().append(detalhesItem);
    const identificadores = document.createElement("span");
    const pendencias = document.createElement("button");
    pendencias.type = "button";
    pendencias.className = "pendencias-item";
    pendencias.hidden = true;
    linha.cells[0].replaceChildren(identificadores, pendencias);
    return {linha, identificadores, pendencias};
  }

  const camposBusca = [...camposItem.slice(1), "csosn", "dispositivo_cbenef", "descricao_cbenef"];
  for (const {item, numeros} of produtos.values()) {
    const texto = camposBusca.map(campo => normalizarBusca(item[campo])).join(" ");
    const grupo = {texto, numeros, id: "item-nfe-" + item.numero, criarLinha: () => criarLinhaItem(item, numeros)};
    for (const numero of numeros) linhasItens.set(numero, grupo);
  }
  paginaItens = 0;
  filtrarItens();
  preencherLista("erros", resultado.erros);
  el("secao-erros").hidden = !resultado.erros.length;
  exibirAchados(resultado);
  mostrarAlertas(resultado);
  el("secao-itens").hidden = !resultado.itens.length;
  exibirMemoria(resultado);
  exibirDiagnosticoTributario(resultado);
  exibirParecer(resultado);
  const rotulo = rotulosOrigemParecer[resultado.origem_parecer];
  if (rotulo) {
    const respostas = resultado.respostas_ia_parecer;
    if (respostas?.length) {
      const rotulos = respostas.map(({provedor, modelo, via_reserva, revisao_reutilizada}) => [
        provedor ? (rotulosOrigemParecer[provedor] ?? provedor) : "Origem não registrada",
        modelo, via_reserva ? "reserva" : null, revisao_reutilizada ? "reutilizado" : null,
      ].filter(Boolean).join(" · "));
      el("parecer-origem").textContent = [...new Set(rotulos)].join(" / ");
    } else if (resultado.origem_parecer === "motor") {
      el("parecer-origem").textContent = rotulo + " · " + resultado.modelo_parecer;
    } else {
      el("parecer-origem").textContent = "Origem da resposta não registrada. Configuração anterior: " +
        [rotulo, resultado.modelo_parecer].filter(Boolean).join(" · ");
    }
  } else if (resultado.origem_parecer === "pendente") {
    el("parecer-origem").textContent = resultado.aviso_parecer ?? "Parecer pendente.";
  } else {
    el("parecer-origem").textContent = ["Parecer simulado.", resultado.aviso_parecer].filter(Boolean).join(" ");
  }
  const progresso = resultado.progresso_parecer;
  if (progresso && !rotulo) {
    const feitos = new Set(progresso.itens_concluidos);
    const avaliados = new Set(progresso.itens_interpretativos ?? resultado.itens.map(i => i.numero));
    const faltantes = [...avaliados].filter(numero => !feitos.has(numero));
    el("parecer-origem").textContent += " " + feitos.size + " de " + progresso.total +
      " itens concluídos. Pendentes: " + faltantes.join(", ") + ".";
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
