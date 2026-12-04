import {arquivo, el} from "./base.js";
import {campoXmlColado, xmlSelecionado} from "./formulario.js";

// Painel do Revisor Fiscal · danfe.js — DANFE de conferência gerado no navegador a partir do XML.
// Módulo ES: exporta o que os outros usam; o código de inicialização está em iniciar(), chamado por main.js.
// Fonte do leiaute: Manual de Orientação do Contribuinte (MOC) da NF-e 7.0, Anexo II (DANFE retrato), e
// NT 2013.005 (código de barras Code 128-C da chave de acesso). Limites desta versão, em vez de promessas:
//   - é uma representação para conferência, não o DANFE autorizado: não consulta a SEFAZ nem valida a assinatura;
//   - cobre NF-e modelo 55 em retrato com ICMS, IPI, transporte, duplicatas e dados adicionais;
//   - itens longos quebram de página pelo navegador; o quadro de ISSQN e o QR Code de contingência não existem aqui.
// Todo dado do XML entra no documento por textContent, nunca por innerHTML.

// Padrões do Code 128 (larguras barra/espaço alternadas; soma 11 módulos). 103–105: inícios A, B, C; 106: parada.
export const PADROES_CODE128 = ["212222", "222122", "222221", "121223", "121322", "131222", "122213", "122312", "132212",
  "221213", "221312", "231212", "112232", "122132", "122231", "113222", "123122", "123221", "223211", "221132",
  "221231", "213212", "223112", "312131", "311222", "321122", "321221", "312212", "322112", "322211", "212123",
  "212321", "232121", "111323", "131123", "131321", "112313", "132113", "132311", "211313", "231113", "231311",
  "112133", "112331", "132131", "113123", "113321", "133121", "313121", "211331", "231131", "213113", "213311",
  "213131", "311123", "311321", "331121", "312113", "312311", "332111", "314111", "221411", "431111", "111224",
  "111422", "121124", "121421", "141122", "141221", "112214", "112412", "122114", "122411", "142112", "142211",
  "241211", "221114", "413111", "241112", "134111", "111242", "121142", "121241", "114212", "124112", "124211",
  "411212", "421112", "421211", "212141", "214121", "412121", "111143", "111341", "131141", "114113", "114311",
  "411113", "411311", "113141", "114131", "311141", "411131", "211412", "211214", "211232", "2331112"];

/** Sequência de larguras (em módulos) do Code 128-C para uma string de dígitos de tamanho par. */
export function larguraCode128C(digitos) {
  if (!/^\d+$/.test(digitos) || digitos.length % 2) throw new Error("Code 128-C exige dígitos em número par.");
  const valores = [105];
  for (let i = 0; i < digitos.length; i += 2) valores.push(Number(digitos.slice(i, i + 2)));
  const verificador = valores.reduce((soma, valor, posicao) => soma + valor * (posicao || 1), 0) % 103;
  valores.push(verificador, 106);
  return valores.map(valor => PADROES_CODE128[valor]).join("");
}

/** SVG do código de barras da chave de acesso (44 dígitos). */
export function codigoBarrasChave(chave) {
  const ns = "http://www.w3.org/2000/svg";
  const larguras = larguraCode128C(chave);
  const modulos = [...larguras].reduce((soma, n) => soma + Number(n), 0);
  const margem = 10;
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", `0 0 ${modulos + margem * 2} 40`);
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Código de barras da chave de acesso");
  svg.classList.add("danfe-barras");
  let x = margem;
  [...larguras].forEach((n, indice) => {
    const largura = Number(n);
    if (indice % 2 === 0) {
      const barra = document.createElementNS(ns, "rect");
      barra.setAttribute("x", x);
      barra.setAttribute("y", 0);
      barra.setAttribute("width", largura);
      barra.setAttribute("height", 40);
      svg.append(barra);
    }
    x += largura;
  });
  return svg;
}

// ---- Leitura do XML ----------------------------------------------------------------------------------------
export const filho = (pai, nome) => (pai ? [...pai.children].find(no => no.localName === nome) ?? null : null);
export const texto = (pai, caminho) => {
  let atual = pai;
  for (const nome of caminho.split("/")) atual = filho(atual, nome);
  return atual ? atual.textContent.trim() : "";
};

export function lerXmlDanfe(conteudo) {
  const abrir = (texto) => new DOMParser().parseFromString(texto, "application/xml");
  let doc = abrir(conteudo);
  // Mesmo reparo do servidor: "&" solto em texto livre (ex.: "P&G") quebra o XML sem mudar o documento.
  if (doc.getElementsByTagName("parsererror").length) {
    doc = abrir(conteudo.replace(/&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)/g, "&amp;"));
  }
  if (doc.getElementsByTagName("parsererror").length) throw new Error("O XML não pôde ser lido.");
  const nfe = doc.getElementsByTagNameNS("*", "NFe")[0];
  const inf = filho(nfe, "infNFe");
  if (!inf) throw new Error("O arquivo não tem uma NF-e (infNFe).");
  const proc = doc.documentElement.localName === "nfeProc" ? doc.documentElement : null;
  const protocolo = filho(filho(proc, "protNFe"), "infProt");
  const chave = texto(protocolo, "chNFe") || (inf.getAttribute("Id") ?? "").replace(/^NFe/, "");
  return {inf, chave, protocolo, ide: filho(inf, "ide"), emit: filho(inf, "emit"), dest: filho(inf, "dest"),
    total: filho(filho(inf, "total"), "ICMSTot"), transp: filho(inf, "transp"), cobr: filho(inf, "cobr"),
    adicional: filho(inf, "infAdic"), itens: [...inf.children].filter(no => no.localName === "det")};
}

// ---- Formatação ---------------------------------------------------------------------------------------------
export const apenasDigitos = (valor) => (valor ?? "").replace(/\D/g, "");
export function formatarDocumento(valor) {
  const d = apenasDigitos(valor);
  if (d.length === 14) return d.replace(/(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})/, "$1.$2.$3/$4-$5");
  if (d.length === 11) return d.replace(/(\d{3})(\d{3})(\d{3})(\d{2})/, "$1.$2.$3-$4");
  return valor ?? "";
}
export const formatarCep = (valor) => apenasDigitos(valor).replace(/^(\d{5})(\d{3})$/, "$1-$2") || (valor ?? "");
export function formatarDinheiro(valor, casas = 2) {
  if (valor === "" || valor == null || Number.isNaN(Number(valor))) return "";
  return Number(valor).toLocaleString("pt-BR", {minimumFractionDigits: casas, maximumFractionDigits: casas});
}
export const formatarQuantidade = (valor) => (valor === "" || Number.isNaN(Number(valor))) ? "" :
  Number(valor).toLocaleString("pt-BR", {minimumFractionDigits: 2, maximumFractionDigits: 4});
export function formatarData(valor) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(valor ?? "");
  return m ? `${m[3]}/${m[2]}/${m[1]}` : (valor ?? "");
}
export const formatarHora = (valor) => /T(\d{2}:\d{2}:\d{2})/.exec(valor ?? "")?.[1] ?? "";
export const agruparChave = (chave) => chave.replace(/(\d{4})(?=\d)/g, "$1 ");
export function enderecoDe(no) {
  if (!no) return {};
  return {
    logradouro: [texto(no, "xLgr"), texto(no, "nro")].filter(Boolean).join(", ") + (texto(no, "xCpl") ? " - " + texto(no, "xCpl") : ""),
    bairro: texto(no, "xBairro"), cep: formatarCep(texto(no, "CEP")), municipio: texto(no, "xMun"),
    uf: texto(no, "UF"), fone: texto(no, "fone"),
  };
}

// ---- Montagem do documento ---------------------------------------------------------------------------------
export function no(tag, classe, conteudo) {
  const elemento = document.createElement(tag);
  if (classe) elemento.className = classe;
  if (conteudo !== undefined) elemento.textContent = conteudo;
  return elemento;
}
export function campo(rotulo, valor, classe = "") {
  const caixa = no("div", "dc " + classe);
  caixa.append(no("span", "dc-r", rotulo), no("span", "dc-v", valor ?? ""));
  return caixa;
}
export function bloco(titulo, ...linhas) {
  const secao = no("section", "db");
  if (titulo) secao.append(no("h3", "db-t", titulo));
  for (const linha of linhas) secao.append(linha);
  return secao;
}
export function linha(colunas, ...campos) {
  const caixa = no("div", "dl");
  caixa.style.gridTemplateColumns = colunas;
  caixa.append(...campos);
  return caixa;
}

export function icmsDoItem(det) {
  const sub = filho(filho(det, "imposto"), "ICMS")?.children[0] ?? null;
  return {
    origem: texto(sub, "orig"), situacao: texto(sub, "CST") || texto(sub, "CSOSN"),
    base: texto(sub, "vBC"), aliquota: texto(sub, "pICMS"), valor: texto(sub, "vICMS"),
  };
}

export function montarDanfe(xmlTexto) {
  const nota = lerXmlDanfe(xmlTexto);
  const {ide, emit, dest, total, transp, cobr, adicional, protocolo, chave} = nota;
  const emitEnd = enderecoDe(filho(emit, "enderEmit"));
  const destEnd = enderecoDe(filho(dest, "enderDest"));
  const homologacao = texto(ide, "tpAmb") === "2";
  const emissao = texto(ide, "dhEmi") || texto(ide, "dEmi");
  const saida = texto(ide, "dhSaiEnt") || texto(ide, "dSaiEnt");
  const numero = texto(ide, "nNF").padStart(9, "0").replace(/(\d{3})(?=\d)/g, "$1.");
  const papel = no("article", "danfe");
  papel.dataset.homologacao = String(homologacao);

  // Canhoto
  const canhoto = no("div", "danfe-canhoto");
  const textoCanhoto = no("div", "dc canhoto-texto");
  textoCanhoto.append(no("span", "dc-v", `RECEBEMOS DE ${texto(emit, "xNome")} OS PRODUTOS E/OU SERVIÇOS CONSTANTES DA NOTA FISCAL ELETRÔNICA INDICADA AO LADO`));
  const recebimento = no("div", "canhoto-linha");
  recebimento.append(campo("Data de recebimento", ""), campo("Identificação e assinatura do recebedor", ""));
  const identificacao = no("div", "dc canhoto-nf");
  identificacao.append(no("span", "dc-v dc-forte", "NF-e"), no("span", "dc-v", `Nº ${numero}`), no("span", "dc-v", `Série ${texto(ide, "serie")}`));
  canhoto.append(no("div", "canhoto-coluna"), identificacao);
  canhoto.firstChild.append(textoCanhoto, recebimento);
  papel.append(canhoto);

  // Cabeçalho: emitente | DANFE | chave
  const cabecalho = no("div", "danfe-topo");
  const emitente = no("div", "dc topo-emitente");
  emitente.append(no("span", "dc-r", "Identificação do emitente"), no("strong", "emit-nome", texto(emit, "xNome")));
  if (texto(emit, "xFant")) emitente.append(no("span", "dc-v", texto(emit, "xFant")));
  emitente.append(no("span", "dc-v", emitEnd.logradouro ?? ""),
    no("span", "dc-v", [emitEnd.bairro, emitEnd.cep && "CEP " + emitEnd.cep].filter(Boolean).join(" - ")),
    no("span", "dc-v", [emitEnd.municipio, emitEnd.uf].filter(Boolean).join(" - ") + (emitEnd.fone ? " · Fone " + emitEnd.fone : "")));
  const documento = no("div", "dc topo-danfe");
  const tpNF = texto(ide, "tpNF");
  const entradaSaida = no("div", "es");
  entradaSaida.append(no("span", "", "0 - ENTRADA"), no("span", "", "1 - SAÍDA"), no("b", "es-caixa", tpNF));
  documento.append(no("strong", "danfe-titulo", "DANFE"),
    no("span", "dc-v", "Documento Auxiliar da Nota Fiscal Eletrônica"), entradaSaida,
    no("strong", "dc-v", `Nº ${numero}`), no("strong", "dc-v", `Série ${texto(ide, "serie")}`), no("span", "dc-v", "Folha 1/1"));
  const chaveCaixa = no("div", "topo-chave");
  const barras = no("div", "dc barras");
  try { barras.append(codigoBarrasChave(chave)); } catch { barras.append(no("span", "dc-v", "Chave de acesso inválida para o código de barras.")); }
  chaveCaixa.append(barras, campo("Chave de acesso", agruparChave(chave), "chave"),
    no("p", "consulta", "Consulta de autenticidade no portal nacional da NF-e (www.nfe.fazenda.gov.br/portal) ou no site da SEFAZ autorizadora."));
  cabecalho.append(emitente, documento, chaveCaixa);
  papel.append(cabecalho);

  // Natureza, protocolo e inscrições
  papel.append(
    linha("1fr 1fr", campo("Natureza da operação", texto(ide, "natOp")),
      campo("Protocolo de autorização de uso", protocolo ? `${texto(protocolo, "nProt")} - ${formatarData(texto(protocolo, "dhRecbto"))} ${formatarHora(texto(protocolo, "dhRecbto"))}` : "SEM PROTOCOLO: XML sem autorização anexada")),
    linha("1fr 1fr 1fr", campo("Inscrição estadual", texto(emit, "IE")), campo("Inscrição estadual do subst. trib.", texto(emit, "IEST")),
      campo("CNPJ / CPF", formatarDocumento(texto(emit, "CNPJ") || texto(emit, "CPF")))));

  // Destinatário
  papel.append(bloco("Destinatário / Remetente",
    linha("3fr 1.2fr 1fr", campo("Nome / Razão social", texto(dest, "xNome")), campo("CNPJ / CPF", formatarDocumento(texto(dest, "CNPJ") || texto(dest, "CPF"))), campo("Data da emissão", formatarData(emissao))),
    linha("3fr 1.4fr .8fr 1fr", campo("Endereço", destEnd.logradouro), campo("Bairro / Distrito", destEnd.bairro), campo("CEP", destEnd.cep), campo("Data da saída/entrada", formatarData(saida))),
    linha("2fr 1.2fr .4fr 1.2fr 1fr", campo("Município", destEnd.municipio), campo("Fone / Fax", destEnd.fone), campo("UF", destEnd.uf), campo("Inscrição estadual", texto(dest, "IE")), campo("Hora da saída", formatarHora(saida)))));

  // Fatura
  const duplicatas = cobr ? [...cobr.children].filter(n => n.localName === "dup") : [];
  if (duplicatas.length) {
    const grade = no("div", "dup-grade");
    for (const dup of duplicatas) grade.append(campo(`Nº ${texto(dup, "nDup")} · venc. ${formatarData(texto(dup, "dVenc"))}`, formatarDinheiro(texto(dup, "vDup"))));
    papel.append(bloco("Fatura / Duplicatas", grade));
  }

  // Cálculo do imposto
  papel.append(bloco("Cálculo do imposto",
    linha("repeat(5, 1fr)", campo("Base de cálculo do ICMS", formatarDinheiro(texto(total, "vBC")), "num"), campo("Valor do ICMS", formatarDinheiro(texto(total, "vICMS")), "num"),
      campo("Base de cálc. ICMS ST", formatarDinheiro(texto(total, "vBCST")), "num"), campo("Valor do ICMS ST", formatarDinheiro(texto(total, "vST")), "num"),
      campo("Valor total dos produtos", formatarDinheiro(texto(total, "vProd")), "num")),
    linha("repeat(6, 1fr)", campo("Valor do frete", formatarDinheiro(texto(total, "vFrete")), "num"), campo("Valor do seguro", formatarDinheiro(texto(total, "vSeg")), "num"),
      campo("Desconto", formatarDinheiro(texto(total, "vDesc")), "num"), campo("Outras despesas", formatarDinheiro(texto(total, "vOutro")), "num"),
      campo("Valor do IPI", formatarDinheiro(texto(total, "vIPI")), "num"), campo("Valor total da nota", formatarDinheiro(texto(total, "vNF")), "num destaque"))));

  // Transporte
  const modalidades = {"0": "0 - Emitente (CIF)", "1": "1 - Destinatário (FOB)", "2": "2 - Terceiros", "3": "3 - Próprio, remetente", "4": "4 - Próprio, destinatário", "9": "9 - Sem frete"};
  const transportadora = filho(transp, "transporta");
  const veiculo = filho(transp, "veicTransp");
  const volume = filho(transp, "vol");
  papel.append(bloco("Transportador / Volumes transportados",
    linha("3fr 1.4fr 1fr 1.2fr 1.2fr", campo("Nome / Razão social", texto(transportadora, "xNome")), campo("Frete", modalidades[texto(transp, "modFrete")] ?? texto(transp, "modFrete")),
      campo("Placa", texto(veiculo, "placa")), campo("UF", texto(veiculo, "UF")), campo("CNPJ / CPF", formatarDocumento(texto(transportadora, "CNPJ") || texto(transportadora, "CPF")))),
    linha("3fr 1.4fr .4fr 1.2fr", campo("Endereço", texto(transportadora, "xEnder")), campo("Município", texto(transportadora, "xMun")), campo("UF", texto(transportadora, "UF")), campo("Inscrição estadual", texto(transportadora, "IE"))),
    linha("1fr 1.4fr 1.4fr 1fr 1.2fr 1.2fr", campo("Quantidade", texto(volume, "qVol")), campo("Espécie", texto(volume, "esp")), campo("Marca", texto(volume, "marca")),
      campo("Numeração", texto(volume, "nVol")), campo("Peso bruto", formatarDinheiro(texto(volume, "pesoB"), 3), "num"), campo("Peso líquido", formatarDinheiro(texto(volume, "pesoL"), 3), "num"))));

  // Itens
  const tabela = no("table", "danfe-itens");
  const cabecas = ["Código", "Descrição do produto / serviço", "NCM/SH", "O/CST", "CFOP", "UN", "Quant.", "V. unit.", "V. total", "V. desc.", "BC ICMS", "V. ICMS", "V. IPI", "Alíq. ICMS", "Alíq. IPI"];
  const thead = no("thead");
  const trCab = no("tr");
  for (const rotulo of cabecas) trCab.append(Object.assign(no("th", "", rotulo), {scope: "col"}));
  thead.append(trCab);
  const corpo = no("tbody");
  for (const det of nota.itens) {
    const prod = filho(det, "prod");
    const icms = icmsDoItem(det);
    const ipi = filho(filho(filho(det, "imposto"), "IPI"), "IPITrib");
    const celulas = [texto(prod, "cProd"), texto(prod, "xProd") + (texto(prod, "CEST") ? ` · CEST ${texto(prod, "CEST")}` : "") + (texto(prod, "cBenef") ? ` · cBenef ${texto(prod, "cBenef")}` : ""),
      texto(prod, "NCM"), icms.origem + icms.situacao, texto(prod, "CFOP"), texto(prod, "uCom"), formatarQuantidade(texto(prod, "qCom")),
      formatarDinheiro(texto(prod, "vUnCom"), 4), formatarDinheiro(texto(prod, "vProd")), formatarDinheiro(texto(prod, "vDesc")),
      formatarDinheiro(icms.base), formatarDinheiro(icms.valor), formatarDinheiro(texto(ipi, "vIPI")), formatarDinheiro(icms.aliquota), formatarDinheiro(texto(ipi, "pIPI"))];
    const tr = no("tr");
    celulas.forEach((valor, indice) => tr.append(no("td", indice === 1 ? "desc" : indice >= 6 ? "num" : "", valor)));
    corpo.append(tr);
  }
  tabela.append(thead, corpo);
  papel.append(bloco("Dados dos produtos / serviços", tabela));

  // Dados adicionais
  papel.append(bloco("Dados adicionais",
    linha("2fr 1fr", campo("Informações complementares", [texto(adicional, "infCpl"), texto(total, "vTotTrib") && `Valor aproximado dos tributos: R$ ${formatarDinheiro(texto(total, "vTotTrib"))}`].filter(Boolean).join(" · "), "adicional"),
      campo("Reservado ao fisco", texto(adicional, "infAdFisco"), "adicional"))));

  papel.append(no("p", "danfe-aviso",
    "Representação para conferência gerada pelo Revisor Fiscal a partir do XML informado. Não substitui o DANFE do documento autorizado, não consulta a SEFAZ e não valida a assinatura digital."));
  if (homologacao) papel.append(no("div", "danfe-marca", "SEM VALOR FISCAL"));
  else if (!protocolo) papel.append(no("div", "danfe-marca", "SEM PROTOCOLO"));
  return {papel, numero, chave};
}

// ---- Visualizador, impressão e PDF -------------------------------------------------------------------------
export const visualizadorDanfe = el("danfe-visualizador");
export const papelDanfe = el("danfe-papel");
export const abrirDanfe = document.querySelectorAll(".abre-danfe");
export let origemFocoDanfe = null;

export function ajustarEscalaDanfe() {
  // 794 px ≈ 210 mm a 96 dpi. Em tela estreita o papel encolhe; na impressão a escala volta a 1 (ver danfe.css).
  papelDanfe.style.setProperty("--escala", String(Math.min(1, (visualizadorDanfe.clientWidth - 24) / 794)));
}

export function atualizarBotoesDanfe() {
  const existe = Boolean(xmlSelecionado());
  for (const botao of abrirDanfe) botao.disabled = !existe;
}

export async function mostrarDanfe() {
  const xml = xmlSelecionado();
  if (!xml) return;
  origemFocoDanfe = document.activeElement;
  el("danfe-estado").textContent = "";
  try {
    const {papel, numero} = montarDanfe(await xml.text());
    papelDanfe.replaceChildren(papel);
    el("danfe-titulo-viewer").textContent = "DANFE de conferência · NF-e " + numero;
    document.title = "DANFE " + numero + " — Revisor Fiscal";
  } catch (falha) {
    papelDanfe.replaceChildren(no("p", "danfe-erro", falha.message));
    el("danfe-estado").textContent = falha.message;
  }
  el("espelho").replaceChildren(); // evita que a impressão da conferência esconda o DANFE
  visualizadorDanfe.hidden = false;
  document.body.classList.add("danfe-aberto");
  ajustarEscalaDanfe();
  el("danfe-imprimir").focus();
}

export function fecharDanfe() {
  visualizadorDanfe.hidden = true;
  document.body.classList.remove("danfe-aberto");
  document.title = "Revisor Fiscal — São Paulo";
  origemFocoDanfe?.focus?.();
}

/* (movido para iniciar) */
/* (movido para iniciar) */
/* (movido para iniciar) */
/* (movido para iniciar) */
/* (movido para iniciar) */
/* (movido para iniciar) */
/* (movido para iniciar) */
/* (movido para iniciar) */


export function iniciar() {
  for (const botao of abrirDanfe) botao.addEventListener("click", mostrarDanfe);
  el("danfe-fechar").addEventListener("click", fecharDanfe);
  el("danfe-imprimir").addEventListener("click", () => window.print());
  window.addEventListener("resize", () => { if (!visualizadorDanfe.hidden) ajustarEscalaDanfe(); });
  visualizadorDanfe.addEventListener("keydown", (evento) => {
    if (evento.key === "Escape") { evento.preventDefault(); fecharDanfe(); return; }
    if (evento.key !== "Tab") return;
    const alvos = [el("danfe-imprimir"), el("danfe-fechar"), el("danfe-rolagem")];
    const indice = alvos.indexOf(document.activeElement);
    const proximo = evento.shiftKey ? alvos[(indice <= 0 ? alvos.length : indice) - 1] : alvos[(indice + 1) % alvos.length];
    evento.preventDefault();
    proximo.focus();
  });
  arquivo.addEventListener("change", atualizarBotoesDanfe);
  campoXmlColado.addEventListener("input", atualizarBotoesDanfe);
  atualizarBotoesDanfe();
}
