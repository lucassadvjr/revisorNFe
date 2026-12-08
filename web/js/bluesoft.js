// Espelho do Bluesoft (portado da linha 'desenvolvimento'): importação das referências do ERP, diagnóstico do
// cadastro e bloco "No Bluesoft" por item na entrada. Só leitura; nada é lançado no ERP.
// Script clássico: usa el() (base.js) e selo() (conclusao.js) do escopo global.

const ESTADOS_BLUESOFT = {compativel: "ok", encontrada: "ok", divergente: "erro", inexistente: "erro", nao_encontrado: "aviso",
  nao_se_aplica: "aviso", ambiguo: "aviso", reducao_diferente: "aviso", reducao_so_na_base_propria: "aviso", sem_gtin_valido: "aviso"};

function noBluesoft(tag, texto, classe) {
  const no = document.createElement(tag);
  if (texto !== undefined) no.textContent = texto;
  if (classe) no.className = classe;
  return no;
}

function linhaBluesoft(titulo, estado, resumo, detalhes = []) {
  const linha = noBluesoft("li");
  linha.append(noBluesoft("strong", titulo + " "));
  const tom = ESTADOS_BLUESOFT[estado];
  if (tom) linha.append(selo(estado.replaceAll("_", " "), tom));
  linha.append(" ", resumo ?? "");
  for (const d of detalhes.filter(Boolean)) linha.append(noBluesoft("span", String(d), "hint bloco-detalhe"));
  return linha;
}

function evidenciaCest(produto) {
  return ["xml", "erp"].filter(l => produto.evidencia_cest?.[l]?.cest).map(l => {
    const e = produto.evidencia_cest[l];
    const combina = e.combina === true ? " combinam no Convênio 142/18" : e.combina === false
      ? " NÃO combinam no Convênio 142/18" : " (CEST fora do recorte)";
    return (l === "xml" ? "XML" : "ERP") + ": NCM " + e.ncm + " + CEST " + e.cest + combina + ". " + (e.descricao ?? "");
  });
}

function exibirBluesoft(resultado) {
  const bloco = resultado.bluesoft;
  el("bluesoft-espelho").hidden = !bloco && !resultado.aviso_bluesoft;
  el("aviso-bluesoft").textContent = resultado.aviso_bluesoft ?? "";
  const lista = el("bluesoft-itens");
  lista.replaceChildren();
  el("bluesoft-pendencias").replaceChildren();
  if (!bloco) return;
  const itens = new Map((resultado.itens ?? []).map(i => [i.numero, i]));
  const pendencias = new Set();
  for (const b of bloco.itens) {
    const cartao = noBluesoft("li", undefined, "bluesoft-item");
    cartao.append(noBluesoft("strong", "Item " + b.numero + (itens.get(b.numero)?.descricao ? " · " + itens.get(b.numero).descricao : "")));
    const partes = noBluesoft("ul");
    if (b.produto) partes.append(linhaBluesoft("Produto", b.produto.estado, b.produto.resumo, [
      b.produto.produto && "Código no ERP: " + b.produto.produto,
      b.produto.ncm && !b.produto.ncm.igual && "NCM: XML " + b.produto.ncm.xml + " × ERP " + b.produto.ncm.erp,
      b.produto.cest && !b.produto.cest.igual && "CEST: XML " + (b.produto.cest.xml || "vazio") + " × ERP " + (b.produto.cest.erp || "vazio"),
      ...(b.produto.observacoes ?? []), ...evidenciaCest(b.produto)]));
    if (b.figura) partes.append(linhaBluesoft("Figura", b.figura.estado, b.figura.resumo, (b.figura.figuras ?? []).map(f => f.nome)));
    for (const p of b.figura?.pendencias ?? []) pendencias.add(p);
    const ficha = b.cadastro_sugerido;
    if (ficha) {
      const dados = noBluesoft("li");
      dados.append(noBluesoft("strong", "Cadastrar no ERP "), selo("rascunho", "aviso"), " Dados do XML para conferir antes de cadastrar.");
      for (const texto of [
        "Nome: " + ficha.nome, "GTIN: " + (ficha.gtin ?? "sem GTIN válido"), "NCM: " + ficha.ncm + " · CEST: " + (ficha.cest ?? "não informado"),
        "Unidade: " + (ficha.unidade ?? "?") + " · Código do fornecedor: " + (ficha.codigo_no_fornecedor ?? "?"),
        (ficha.figuras_sugeridas ?? []).length ? "Figura sugerida: " + ficha.figuras_sugeridas.join(" | ") : "",
        ...(ficha.cest_candidatos ?? []).map(c => "CEST possível: " + c.cest + (c.descricao ? " — " + c.descricao : "")),
        ...(ficha.parecidos ?? []).map(p => "Já existe parecido (" + Math.round(p.similaridade * 100) + "%): " + p.codigo + " · " + p.nome + " · NCM " + p.ncm),
        ...(ficha.avisos ?? [])]) if (texto) dados.append(noBluesoft("span", texto, "hint bloco-detalhe"));
      partes.append(dados);
    }
    for (const r of b.regras ?? []) {
      partes.append(linhaBluesoft("Regra · " + r.figura, r.estado, r.resumo, [
        r.esperado_pelo_erp && "ERP esperaria: " + JSON.stringify(r.esperado_pelo_erp),
        r.declarado_no_xml && "XML declara: " + JSON.stringify(r.declarado_no_xml), ...(r.pendencias ?? [])]));
    }
    cartao.append(partes);
    lista.append(cartao);
  }
  // As mesmas ressalvas valem para todos os itens: aparecem uma vez só.
  el("bluesoft-pendencias").replaceChildren(...[...pendencias].map(p => noBluesoft("li", p)));
}

function resumirReferencias(r) {
  const partes = [r.catalogo ? r.catalogo.produtos + " produtos" : "sem catálogo", r.figuras ? r.figuras.total + " figuras" : "sem figuras",
    (r.regras ?? []).length + " figura(s) com regras"];
  el("ramo-loja").value = r.ramo_loja ?? "";
  el("selo-referencias").textContent = "· " + partes.join(", ");
}

async function enviarBluesoft(corpo) {
  const resposta = await fetch("/api/bluesoft/importar", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify(corpo)});
  const dados = await resposta.json();
  if (!resposta.ok) throw new Error(dados.mensagem ?? "Falha na importação.");
  return dados;
}

// "Manter": o fiscal confirma que o valor do cadastro está certo. Fica gravado enquanto o valor não mudar; dá para desfazer.
function botaoManter(item, dominio, codigo, valor, rotulo) {
  const conteudo = [...item.childNodes];
  const botao = noBluesoft("button", "Manter: está correto", "subtle");
  botao.type = "button";
  botao.addEventListener("click", async () => {
    botao.disabled = true;
    try {
      await enviarBluesoft({tipo: "decisao", dominio, codigo, valor, decisao: "mantido"});
      const desfazer = noBluesoft("button", "Desfazer", "subtle");
      desfazer.type = "button";
      desfazer.addEventListener("click", async () => {
        desfazer.disabled = true;
        try {
          await enviarBluesoft({tipo: "decisao", dominio, codigo, valor, decisao: "desfazer"});
          item.replaceChildren(...conteudo, botao);
          botao.disabled = false;
        } catch (erro) { el("estado-diagnostico").textContent = erro.message; desfazer.disabled = false; }
      });
      item.replaceChildren(noBluesoft("span", rotulo + " marcado como correto. Some das próximas listas enquanto o valor não mudar. "), desfazer);
    } catch (erro) { el("estado-diagnostico").textContent = erro.message; botao.disabled = false; }
  });
  return botao;
}

async function diagnosticar(rota, montar) {
  const estado = el("estado-diagnostico");
  estado.textContent = "Analisando…";
  el("resultado-diagnostico").replaceChildren();
  try {
    const resposta = await fetch(rota);
    const dados = await resposta.json();
    if (!resposta.ok) throw new Error(dados.mensagem ?? "Falha no diagnóstico.");
    montar(dados, estado, el("resultado-diagnostico"));
  } catch (erro) { estado.textContent = erro.message; }
}

function diagnosticoNcm(d, estado, saida) {
  const r = d.resumo;
  estado.textContent = r.produtos + " produtos. " + r.suspeitos + " para revisar de NCM (" + r.capitulo_diferente
    + " com capítulo diferente do sugerido; " + r.pelo_cest + " com NCM sugerido pelo CEST), " + r.sem_gtin_valido
    + " sem GTIN válido, " + r.gtin_duplicados + " GTIN repetido(s).";
  el("baixar-diagnostico").hidden = false;
  for (const c of d.concentrados ?? []) {
    const p = noBluesoft("p");
    p.append(noBluesoft("strong", "NCM " + c.ncm + " concentra " + Math.round(c.fracao * 100) + "% do cadastro (" + c.produtos + " produtos). "),
      "Provável valor padrão. Exemplos: " + c.exemplos.join("; ") + ".");
    saida.append(p);
  }
  const lista = noBluesoft("ul", undefined, "bluesoft-lista");
  for (const s of d.suspeitos ?? []) {
    const item = noBluesoft("li", undefined, "bluesoft-item");
    item.append(noBluesoft("strong", s.codigo + " · " + s.nome),
      noBluesoft("span", "NCM atual " + s.ncm_atual + " → sugerido " + s.ncm_sugerido + " (" + s.confianca + ")", "hint bloco-detalhe"),
      noBluesoft("span", s.evidencia?.length ? s.evidencia.map(e => e.palavra + ": " + e.no_ncm_sugerido + " de " + e.apoio
        + " produtos").join("; ") : s.motivo, "hint bloco-detalhe"));
    item.append(botaoManter(item, "ncm", s.codigo, s.ncm_atual, "NCM " + s.ncm_atual + " do produto " + s.codigo));
    lista.append(item);
  }
  if (lista.children.length) saida.append(noBluesoft("p", "Primeiros " + lista.children.length + " para revisar:"), lista);
}

function diagnosticoCest(d, estado, saida) {
  const r = d.resumo;
  estado.textContent = r.sem_cest_que_pode_exigir + " produtos sem CEST em " + r.ncms_sem_cest + " NCMs que constam no Convênio 142/18; "
    + r.cest_incompativel_com_ncm + " com CEST que não combina com o NCM; " + r.cest_inexistente_no_snapshot + " com CEST ausente do recorte.";
  el("baixar-diagnostico-cest").hidden = false;
  saida.append(noBluesoft("p", d.limites, "hint"));
  const lista = noBluesoft("ul", undefined, "bluesoft-lista");
  for (const p of d.cest_incompativel ?? []) {
    const item = noBluesoft("li", undefined, "bluesoft-item");
    item.append(noBluesoft("strong", p.codigo + " · " + p.nome), noBluesoft("span", "NCM " + p.ncm + " com CEST " + p.cest
      + (p.ncm_do_cest?.length ? "; o Convênio associa esse CEST a " + p.ncm_do_cest.join(", ") : ""), "hint bloco-detalhe"));
    item.append(botaoManter(item, "cest", p.codigo, p.cest, "CEST " + p.cest + " do produto " + p.codigo));
    lista.append(item);
  }
  for (const g of d.sem_cest ?? []) {
    const item = noBluesoft("li", undefined, "bluesoft-item");
    item.append(noBluesoft("strong", "NCM " + g.ncm + " · " + g.produtos + " produto(s) sem CEST"),
      noBluesoft("span", "Ex.: " + g.exemplos.join("; "), "hint bloco-detalhe"),
      noBluesoft("span", "Candidatos: " + g.candidatos.map(c => c.cest + (c.descricao ? " — " + c.descricao : "")).join(" | "), "hint bloco-detalhe"));
    item.append(botaoManter(item, "sem_cest", g.ncm, "", "NCM " + g.ncm + " sem CEST"));
    lista.append(item);
  }
  saida.append(lista);
}

el("form-referencias").addEventListener("submit", async evento => {
  evento.preventDefault();
  const estado = el("estado-referencias");
  estado.textContent = "Importando…";
  try {
    const dados = await enviarBluesoft({tipo: el("tipo-referencia").value, texto: el("texto-referencia").value,
      figura: el("figura-referencia").value});
    resumirReferencias(dados.resumo);
    const avisos = dados.avisos?.length ? " " + dados.avisos.length + " nome(s) com anomalia: " + dados.avisos.slice(0, 3).join("; ") : "";
    estado.textContent = "Importado. Vale para as próximas revisões." + avisos;
    el("texto-referencia").value = "";
  } catch (erro) { estado.textContent = erro.message; }
});
el("ramo-loja").addEventListener("change", async () => {
  try {
    resumirReferencias((await enviarBluesoft({tipo: "ramo_loja", texto: el("ramo-loja").value})).resumo);
    el("estado-referencias").textContent = "Ramo da loja salvo. Vale para as próximas revisões.";
  } catch (erro) { el("estado-referencias").textContent = erro.message; }
});
el("tipo-referencia").addEventListener("change", () => { el("campo-figura").hidden = el("tipo-referencia").value !== "regras"; });
el("arquivo-referencia").addEventListener("change", async evento => {
  const arquivo = evento.target.files[0];
  if (!arquivo) return;
  if (arquivo.size > 12 * 1024 * 1024) { el("estado-referencias").textContent = "Arquivo acima de 12 MB."; return; }
  el("texto-referencia").value = await arquivo.text();
  el("estado-referencias").textContent = arquivo.name + " carregado. Confira o tipo e clique em Importar.";
});
el("diagnosticar-cadastro").addEventListener("click", () => diagnosticar("/api/bluesoft/diagnostico-ncm", diagnosticoNcm));
el("diagnosticar-cest").addEventListener("click", () => diagnosticar("/api/bluesoft/diagnostico-cest", diagnosticoCest));
(async () => {
  try {
    const resposta = await fetch("/api/bluesoft/referencias");
    if (resposta.ok) resumirReferencias(await resposta.json());
  } catch { /* o painel funciona sem as referências */ }
})();
