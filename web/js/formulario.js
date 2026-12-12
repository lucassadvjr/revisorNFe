// Painel do Revisor Fiscal · formulario.js — Histórico, seleção do XML, cadastro do emitente e perfis por CNPJ.
// Scripts clássicos carregados em ordem (defer) e compartilhando o escopo global; ver index.html.
async function abrirRevisao(registro) {
  if (el("revisar").disabled) return;
  const atual = ++estadoPainel.operacao;
  estado.textContent = "Abrindo revisão…";
  try {
    const resposta = await fetch("/api/historico/" + registro.id);
    if (!resposta.ok) throw new Error();
    const dados = await resposta.json();
    if (atual !== estadoPainel.operacao) return;
    erro.hidden = true;
    el("vazio").hidden = true;
    exibirResultado(dados, "Revisão " + registro.id);
    el("resultado").focus();
  } catch {
    if (atual === estadoPainel.operacao) estado.textContent = "Não foi possível abrir a revisão.";
  }
}

const buscaHistorico = el("historico-busca");
const situacaoHistorico = el("historico-situacao");
let consultaHistorico = 0;
let historicoCarregado = false;

function normalizarBuscaHistorico(texto) {
  return String(texto ?? "").normalize("NFD").replace(/\p{M}/gu, "").toLocaleLowerCase("pt-BR");
}

function filtrarHistorico() {
  if (!historicoCarregado) return;
  const termos = normalizarBuscaHistorico(buscaHistorico.value).trim().split(/\s+/).filter(Boolean);
  const filtro = situacaoHistorico.value;
  const registros = [...historicoLista.children];
  let encontrados = 0;
  for (const item of registros) {
    const corresponde = termos.every(termo => item.dataset.busca.includes(termo));
    const correspondeSituacao = !filtro || item.dataset[filtro] === "true";
    item.hidden = !(corresponde && correspondeSituacao);
    if (!item.hidden) encontrados++;
  }
  historicoEstado.textContent = !registros.length
    ? "Nenhuma revisão salva."
    : encontrados ? `${encontrados} de ${registros.length} revisões` : "Nenhuma revisão encontrada para estes filtros.";
}

buscaHistorico.addEventListener("input", filtrarHistorico);
situacaoHistorico.addEventListener("change", filtrarHistorico);
el("historico-limpar").addEventListener("click", () => {
  buscaHistorico.value = "";
  situacaoHistorico.value = "";
  filtrarHistorico();
  buscaHistorico.focus();
});

async function carregarHistorico() {
  const consulta = ++consultaHistorico;
  historicoCarregado = false;
  historicoLista.replaceChildren();
  historicoEstado.textContent = "Carregando histórico.";
  try {
    const resposta = await fetch("/api/historico");
    if (!resposta.ok) throw new Error();
    const {revisoes} = await resposta.json();
    if (consulta !== consultaHistorico) return;
    for (const registro of revisoes) {
      const item = document.createElement("li");
      item.dataset.busca = normalizarBuscaHistorico([registro.numero, registro.id, registro.emitente].join(" "));
      item.dataset.pendentes = String(registro.pendentes > 0);
      item.dataset.erros = String(registro.erros > 0);
      const tipo = registro.conclusao?.tipo;
      item.dataset.conferidas = String(tipo === "sem-divergencias");
      const linkRevisao = document.createElement("a");
      linkRevisao.href = "/revisao?id=" + encodeURIComponent(registro.id);
      linkRevisao.className = "historico-revisao";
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
      if (tipo === "sem-divergencias") selos.append(selo("Sem pendências", "ok"));
      else if (tipo === "pendente" && !registro.erros && !registro.pendentes) selos.append(selo("Lacuna de enquadramento", "aviso"));
      linkRevisao.append(titulo, detalhe, selos);
      item.append(linkRevisao);
      historicoLista.append(item);
    }
    historicoCarregado = true;
    filtrarHistorico();
  } catch {
    if (consulta !== consultaHistorico) return;
    historicoEstado.textContent = "Histórico indisponível.";
  }
}

const camposCadastro = ["cnae", "atividade"];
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
  estadoPainel.consultaCadastro = consultarEmitente(xmlSelecionado(), estadoPainel.cnpjEmitente, true);
});
el("consulta-cnpj").addEventListener("click", () => {
  estadoPainel.consultaCadastro = consultarEmitente(xmlSelecionado(), estadoPainel.cnpjEmitente);
});
const campoXmlColado = el("xml-colado");

function xmlSelecionado() {
  return estadoPainel.xmlColado ?? arquivo.files[0];
}

campoXmlColado.addEventListener("input", () => {
  // Só o conteúdo entre o primeiro "<" e o último ">": ignora o aviso que o navegador mostra ao copiar a página do XML.
  const bruto = campoXmlColado.value;
  const inicio = bruto.indexOf("<"), fim = bruto.lastIndexOf(">");
  const texto = inicio >= 0 && fim > inicio ? bruto.slice(inicio, fim + 1) : bruto.trim();
  arquivo.value = "";
  // O navegador codifica a string colada em UTF-8.
  const utf8 = texto.replace(/^(<\?xml\s+[^?]*?encoding\s*=\s*)(["'])[^"']*\2/i, '$1"UTF-8"');
  estadoPainel.xmlColado = texto ? new File([utf8], "NF-e colada.xml", {type: "application/xml"}) : null;
  estadoPainel.consultaCadastro = prepararArquivo();
});

arquivo.addEventListener("change", () => {
  campoXmlColado.value = "";
  estadoPainel.xmlColado = null;
  estadoPainel.consultaCadastro = prepararArquivo();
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
  estadoPainel.cnpjEmitente = "";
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
    estadoPainel.cnpjEmitente = inf.querySelector("emit > CNPJ")?.textContent.trim() || "";
    await carregarPerfis(xml, estadoPainel.cnpjEmitente, inf.querySelector("dest > CNPJ")?.textContent.trim() || "");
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
    await consultarEmitente(xml, estadoPainel.cnpjEmitente);
    if (xmlSelecionado() === xml) el("consulta-cnpj").disabled = false;
  } catch { if (xmlSelecionado() === xml) fichas.replaceChildren(); }
}
