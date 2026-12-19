// Painel do Revisor Fiscal · acoes.js — Envio da revisão, JSON, gabarito, espelho de impressão e tema.
// Scripts clássicos carregados em ordem (defer) e compartilhando o escopo global; ver index.html.
async function revisar(exemplo) {
  erro.hidden = true;
  const xml = xmlSelecionado();
  if (!exemplo && (!xml || xml.size > 5 * 1024 * 1024)) {
    erro.textContent = xml
      ? "O arquivo ultrapassa o limite de 5 MiB. Selecione o XML individual da NF-e."
      : "Selecione o arquivo XML da NF-e ou cole seu conteúdo para iniciar a revisão.";
    erro.hidden = false;
    (estadoPainel.xmlColado ? campoXmlColado : arquivo).focus();
    return;
  }
  if (!exemplo) {
    await estadoPainel.consultaCadastro;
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
  const acionador = el(exemplo ? "exemplo" : "revisar");
  const focoNoAcionador = document.activeElement === acionador;
  const podeMoverFoco = () => focoNoAcionador && !el("pagina-revisao").hidden
    && (document.activeElement === document.body || document.activeElement === acionador);
  const atual = ++estadoPainel.operacao;
  historicoEstado.textContent = "";
  estado.textContent = "Revisando documento…";
  iniciarEtapasRevisao();
  el("vazio").hidden = true;
  el("relatorio").hidden = true;
  baixar.hidden = true;
  el("imprimir").hidden = true;
  estadoPainel.resultado = null;
  el("revisar").disabled = el("exemplo").disabled = true;
  try {
    const resposta = await fetch("/api/" + origem + "?" + parametros, {
      method: "POST",
      headers: {"Content-Type": "application/xml", "X-Fichas": exemplo || !el("aprofundada").open ? "{}" : encodeURIComponent(JSON.stringify(
        Object.fromEntries(Array.from(el("fichas").querySelectorAll("select")).filter(s => s.value).map(s => [s.dataset.item, s.value]))
      ))},
      body: exemplo ? "" : xml,
    });
    const dados = await lerRespostaPainel(resposta);
    if (atual !== estadoPainel.operacao) return;
    if (resposta.status === 409 && dados.revisao_existente) {
      estado.textContent = "Revisão já registrada";
      interromperEtapasRevisao("Revisão já registrada no histórico.");
      const abrir = document.createElement("button");
      abrir.type = "button";
      abrir.textContent = "Abrir revisão anterior";
      abrir.onclick = () => abrirRevisao({id: dados.revisao_existente});
      erro.replaceChildren(dados.mensagem + " ", abrir);
      erro.hidden = false;
      abrir.focus();
      return;
    }
    if (!resposta.ok) {
      erro.textContent = dados.mensagem || "Não foi possível revisar este XML.";
      if (typeof dados.detalhe === "string" && dados.detalhe) {
        const detalhes = document.createElement("details");
        const resumo = document.createElement("summary");
        resumo.textContent = "Ver detalhe do arquivo";
        detalhes.append(resumo, dados.detalhe);
        erro.append(detalhes);
      }
      erro.hidden = false;
      estado.textContent = "Não foi possível concluir a revisão";
      interromperEtapasRevisao(erro.textContent);
      return;
    }
    exibirResultado(dados, exemplo ? "exemplo.xml" : xml.name);
    if (podeMoverFoco()) el("resultado").focus();
    if (dados.gerar_parecer_apos_revisao) tentarParecer.click();
    if (dados.aviso_historico) {
      erro.textContent = dados.aviso_historico;
      erro.hidden = false;
    }
  } catch (falha) {
    if (atual !== estadoPainel.operacao) return;
    estado.textContent = "Não foi possível concluir a revisão";
    erro.textContent = mensagemFalhaPainel(falha);
    interromperEtapasRevisao(erro.textContent);
    if (falha instanceof TypeError && (exemplo || xmlSelecionado() === xml)) {
      const repetir = document.createElement("button");
      repetir.type = "button";
      repetir.textContent = "Tentar novamente";
      repetir.onclick = () => revisar(exemplo);
      erro.append(" ", repetir);
    }
    erro.hidden = false;
  } finally {
    el("revisar").disabled = el("exemplo").disabled = false;
    if (atual === estadoPainel.operacao && erro.hidden === false && podeMoverFoco()) acionador.focus();
  }
}

el("form").addEventListener("submit", (evento) => {
  evento.preventDefault();
  revisar(false);
});
el("exemplo").addEventListener("click", () => revisar(true));
for (const [controle, evento] of [[el("somente-pendentes"), "change"], [buscaItens, "input"]]) {
  controle.addEventListener(evento, () => {
    paginaItens = 0;
    filtrarItens();
  });
}
baixar.addEventListener("click", () => {
  if (!estadoPainel.resultado) return;
  baixarJSON(estadoPainel.resultado, "revisao-nfe.json");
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
  const revisao = estadoPainel.resultado;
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
  const r = estadoPainel.resultado;
  if (r?.status !== "revisada") return;
  function escrever(tag, texto) {
    const linha = document.createElement(tag);
    linha.textContent = texto;
    folha.append(linha);
  }
  const doc = r.documento ?? {};
  escrever("h1", "Espelho de conferência fiscal");
  escrever("p", [doc.numero && "NF-e " + doc.numero, doc.serie && "Série " + doc.serie,
    r.emissao, r.id_historico && "Revisão " + r.id_historico, estadoPainel.nome].filter(Boolean).join(" · "));
  if (doc.chave) escrever("p", "Chave de acesso · " + doc.chave);
  const rotuloRevisao = {
    real: "Análise real",
    conferencia_documental: "Conferência parcial do XML",
  }[r.modo_analise] ?? "Demonstração ou revisão anterior";
  escrever("p", "Uso interno · " + rotuloRevisao);
  const observacoes = new Map();
  function observar(numero, texto) {
    if (!observacoes.has(numero)) observacoes.set(numero, []);
    observacoes.get(numero).push(texto);
  }
  for (const [tipo, mensagens] of [["Erro", r.erros], ["Alerta", r.alertas]]) {
    for (const grupo of agruparMensagens(mensagens ?? [], r, tipo === "Erro" ? "erro" : "alerta")) {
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
    if (entrada?.credito_pis_cofins) escrever("p", "PIS/COFINS na entrada · " + entrada.credito_pis_cofins.texto);
    if (!r.parecer && item.conferencia_pmpf) {
      const pmpf = pesquisaPrecoSt(item, r.emissao);
      if (pmpf) folha.append(pmpf);
    }
    if (!r.parecer && item.conferencia_base_mva) folha.append(conferenciaMvaSt(item));
    const modalidade = item.conferencia_modalidade_st;
    if (modalidade) escrever("p", "Modalidade ST · operação R$ " + modalidade.valor_operacao + " ÷ base declarada R$ "
      + modalidade.referencia_implicita + " = " + modalidade.proporcao + "% (limite " + modalidade.limite + "%) · " + modalidade.estado);
    const st = item.conferencia_icms_st;
    if (st?.resultado_negativo) escrever("p", "ICMS-ST · presumido R$ " + st.icms_presumido + " − próprio R$ "
      + st.icms_proprio_deduzido + " = R$ " + st.st_bruto + " → devido R$ 0,00");
    const contas = r.memoria_calculo?.itens?.find(m => m.numero === item.numero)?.passos ?? [];
    for (const passo of contas) {
      escrever("p", passo.titulo + " · " + passo.formula + (passo.xml ? " · XML " + passo.xml : "") + " · " + passo.estado);
    }
    for (const obs of observacoes.get(String(item.numero)) ?? []) escrever("p", obs);
  }
  if (observacoes.has("")) escrever("h2", "Observações gerais e compartilhadas");
  for (const obs of observacoes.get("") ?? []) escrever("p", obs);
  const declaracoes = r.observacoes_nota?.declaracoes ?? [];
  if (declaracoes.length) {
    escrever("h2", "Observações da nota conferidas com o XML");
    for (const dec of declaracoes) {
      escrever("p", (ESTADOS_OBSERVACAO[dec.estado]?.[0] ?? dec.estado) + " · " + dec.descricao + " · " + dec.origem
        + " · XML: " + dec.encontrado + " · \u201c" + dec.trecho + "\u201d");
    }
  }
  if (r.memoria_calculo?.nota?.length) {
    escrever("h2", "Totais da nota");
    for (const passo of r.memoria_calculo.nota) escrever("p", passo.titulo + " · " + passo.formula + " · XML " + (passo.xml ?? "—") + " · " + passo.estado);
  }
  const consolidacao = r.consolidacao;
  if (consolidacao?.causas?.length) {
    escrever("h2", "Causas consolidadas");
    escrever("p", consolidacao.ocorrencias + " ocorrência(s) · " + consolidacao.causas_distintas + " causa(s) distinta(s) · "
      + consolidacao.irregularidades_comprovadas + " irregularidade(s) comprovada(s) · " + consolidacao.itens_inconclusivos
      + " item(ns) inconclusivo(s) · impacto confirmado R$ " + consolidacao.impacto_confirmado);
    for (const causa of consolidacao.causas) {
      escrever("p", causa.classe + " · " + causa.codigo + " · " + causa.ocorrencias + "×"
        + (causa.itens.length ? " · itens " + causa.itens.join(", ") : ""));
    }
  }
  if (r.avisos_cobertura?.length) {
    escrever("h2", "Limites desta revisão");
    for (const aviso of r.avisos_cobertura) escrever("p", aviso);
  }
  if (r.parecer) {
    escrever("h2", "Parecer");
    escrever("p", el("parecer-origem").textContent);
    const parecer = el("parecer").cloneNode(true);
    parecer.removeAttribute("id");
    for (const filtrado of parecer.querySelectorAll("section[hidden], .parecer-fundamento[hidden], .parecer-outras-conferencias[hidden]")) {
      filtrado.hidden = false;
    }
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
  // Arcade 55: escuro por padrão; "auto" segue o sistema operacional.
  document.documentElement.dataset.theme = tema === "light" || tema === "auto" ? tema : "dark";
}
try {
  const salvo = localStorage.getItem("revisor.tema");
  if (salvo === "light" || salvo === "dark" || salvo === "auto") temaPainel.value = salvo;
} catch { /* O painel funciona sem armazenamento. */ }
aplicarTema(temaPainel.value);
temaPainel.addEventListener("change", () => {
  aplicarTema(temaPainel.value);
  try { localStorage.setItem("revisor.tema", temaPainel.value); }
  catch { /* Mantém a escolha durante a sessão da página. */ }
});
