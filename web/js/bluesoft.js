// Espelho do Bluesoft: importação das referências e bloco "No Bluesoft" por item. Só leitura; nada é lançado no ERP.
const ESTADOS_BLUESOFT = {compativel: "ok", encontrada: "ok", divergente: "erro", inexistente: "erro", nao_encontrado: "aviso",
  nao_se_aplica: "aviso", ambiguo: "aviso", reducao_diferente: "aviso", reducao_so_na_base_propria: "aviso", sem_gtin_valido: "aviso"};

function criar(tag, texto, classe) {
  const no = document.createElement(tag);
  if (texto !== undefined) no.textContent = texto;
  if (classe) no.className = classe;
  return no;
}

function linhaBluesoft(titulo, estado, resumo, detalhes = []) {
  const linha = criar("li");
  linha.append(criar("strong", titulo + " "));
  const tom = ESTADOS_BLUESOFT[estado];
  if (tom) linha.append(selo(estado.replaceAll("_", " "), tom));
  linha.append(" ", resumo ?? "");
  for (const d of detalhes.filter(Boolean)) linha.append(criar("span", String(d), "hint bloco-detalhe"));
  return linha;
}

function exibirBluesoft(resultado) {
  const bloco = resultado.bluesoft;
  const secao = el("bluesoft-espelho");
  secao.hidden = !bloco;
  el("aviso-bluesoft").textContent = resultado.aviso_bluesoft ?? "";
  if (!bloco) return;
  const itens = new Map((resultado.itens ?? []).map(i => [i.numero, i]));
  const lista = el("bluesoft-itens");
  lista.replaceChildren();
  const pendencias = new Set();
  for (const b of bloco.itens) {
    const cartao = criar("li", undefined, "bluesoft-item");
    cartao.append(criar("strong", "Item " + b.numero + (itens.get(b.numero)?.descricao ? " · " + itens.get(b.numero).descricao : "")));
    const partes = criar("ul");
    if (b.produto) partes.append(linhaBluesoft("Produto", b.produto.estado, b.produto.resumo,
      [b.produto.produto && "Código no ERP: " + b.produto.produto,
       b.produto.ncm && !b.produto.ncm.igual && "NCM: XML " + b.produto.ncm.xml + " × ERP " + b.produto.ncm.erp,
       b.produto.cest && !b.produto.cest.igual && "CEST: XML " + (b.produto.cest.xml || "vazio") + " × ERP " + (b.produto.cest.erp || "vazio"),
       ...(b.produto.observacoes ?? [])]));
    if (b.figura) partes.append(linhaBluesoft("Figura", b.figura.estado, b.figura.resumo,
      (b.figura.figuras ?? []).map(f => f.nome)));
    for (const p of b.figura?.pendencias ?? []) pendencias.add(p);
    for (const r of b.regras ?? []) {
      partes.append(linhaBluesoft("Regra · " + r.figura, r.estado, r.resumo, [
        r.esperado_pelo_erp && "ERP esperaria: " + JSON.stringify(r.esperado_pelo_erp),
        r.declarado_no_xml && "XML declara: " + JSON.stringify(r.declarado_no_xml),
        ...(r.pendencias ?? [])]));
    }
    cartao.append(partes);
    lista.append(cartao);
  }
  // As mesmas ressalvas valem para todos os itens: aparecem uma vez só.
  el("bluesoft-pendencias").replaceChildren(...[...pendencias].map(p => criar("li", p)));
}

const estadoReferencias = el("estado-referencias");

function resumirReferencias(r) {
  const p = [];
  p.push(r.catalogo ? r.catalogo.produtos + " produtos" : "sem catálogo");
  p.push(r.figuras ? r.figuras.total + " figuras" : "sem figuras");
  p.push(r.regras.length + " figura(s) com regras");
  el("ramo-loja").value = r.ramo_loja ?? "";
  el("selo-referencias").textContent = "· " + p.join(", ");
}

async function carregarReferencias() {
  try {
    const resposta = await fetch("/api/bluesoft/referencias");
    if (resposta.ok) resumirReferencias(await resposta.json());
  } catch { /* painel funciona sem as referências */ }
}

el("form-referencias").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  const tipo = el("tipo-referencia").value;
  const corpo = {tipo, texto: el("texto-referencia").value, figura: el("figura-referencia").value};
  estadoReferencias.textContent = "Importando…";
  try {
    const resposta = await fetch("/api/bluesoft/importar", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(corpo)});
    const dados = await resposta.json();
    if (!resposta.ok) throw new Error(dados.mensagem ?? "Falha na importação.");
    resumirReferencias(dados.resumo);
    const avisos = dados.avisos?.length ? " " + dados.avisos.length + " nome(s) com anomalia: " + dados.avisos.slice(0, 3).join("; ") : "";
    estadoReferencias.textContent = "Importado. Vale para as próximas consultas." + avisos;
    el("texto-referencia").value = "";
  } catch (erro) {
    estadoReferencias.textContent = erro.message;
  }
});

el("ramo-loja").addEventListener("change", async () => {
  try {
    const resposta = await fetch("/api/bluesoft/importar", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({tipo: "ramo_loja", texto: el("ramo-loja").value})});
    const dados = await resposta.json();
    if (!resposta.ok) throw new Error(dados.mensagem ?? "Falha ao salvar o ramo.");
    resumirReferencias(dados.resumo);
    estadoReferencias.textContent = "Ramo da loja salvo. Vale para as próximas consultas.";
  } catch (erro) {
    estadoReferencias.textContent = erro.message;
  }
});

el("tipo-referencia").addEventListener("change", () => {
  el("campo-figura").hidden = el("tipo-referencia").value !== "regras";
});
el("arquivo-referencia").addEventListener("change", async (evento) => {
  const arquivo = evento.target.files[0];
  if (!arquivo) return;
  if (arquivo.size > 12 * 1024 * 1024) { estadoReferencias.textContent = "Arquivo acima de 12 MB."; return; }
  el("texto-referencia").value = await arquivo.text();
  estadoReferencias.textContent = arquivo.name + " carregado. Confira o tipo e clique em Importar.";
});
carregarReferencias();
