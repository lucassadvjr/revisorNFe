import {bloco, linha, no, texto} from "./danfe.js";
import {arquivo, el, erro, estado} from "./base.js";
import {selo} from "./conclusao.js";

// Espelho do Bluesoft: importação das referências e bloco "No Bluesoft" por item. Só leitura; nada é lançado no ERP.
export const ESTADOS_BLUESOFT = {compativel: "ok", encontrada: "ok", divergente: "erro", inexistente: "erro", nao_encontrado: "aviso",
  nao_se_aplica: "aviso", ambiguo: "aviso", reducao_diferente: "aviso", reducao_so_na_base_propria: "aviso", sem_gtin_valido: "aviso"};

export function criar(tag, texto, classe) {
  const no = document.createElement(tag);
  if (texto !== undefined) no.textContent = texto;
  if (classe) no.className = classe;
  return no;
}

export function linhaBluesoft(titulo, estado, resumo, detalhes = []) {
  const linha = criar("li");
  linha.append(criar("strong", titulo + " "));
  const tom = ESTADOS_BLUESOFT[estado];
  if (tom) linha.append(selo(estado.replaceAll("_", " "), tom));
  linha.append(" ", resumo ?? "");
  for (const d of detalhes.filter(Boolean)) linha.append(criar("span", String(d), "hint bloco-detalhe"));
  return linha;
}

export function exibirBluesoft(resultado) {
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
       ...(b.produto.observacoes ?? []),
       ...["xml", "erp"].filter(l => b.produto.evidencia_cest?.[l]?.cest).map(l => (l === "xml" ? "XML" : "ERP") + ": NCM "
         + b.produto.evidencia_cest[l].ncm + " + CEST " + b.produto.evidencia_cest[l].cest
         + (b.produto.evidencia_cest[l].combina === true ? " combinam no Convênio 142/18" : b.produto.evidencia_cest[l].combina === false
           ? " NÃO combinam no Convênio 142/18" : " (CEST fora do recorte)") + ". " + b.produto.evidencia_cest[l].descricao)]));
    if (b.figura) partes.append(linhaBluesoft("Figura", b.figura.estado, b.figura.resumo,
      (b.figura.figuras ?? []).map(f => f.nome)));
    for (const p of b.figura?.pendencias ?? []) pendencias.add(p);
    const ficha = b.cadastro_sugerido;
    if (ficha) {
      const dados = criar("li");
      dados.append(criar("strong", "Cadastrar no ERP "), selo("rascunho", "aviso"), " Dados do XML para conferir antes de cadastrar.");
      for (const linha of [
        "Nome: " + ficha.nome, "GTIN: " + (ficha.gtin ?? "sem GTIN válido"), "NCM: " + ficha.ncm + " · CEST: " + (ficha.cest ?? "não informado"),
        "Unidade: " + (ficha.unidade ?? "?") + " · Código do fornecedor: " + (ficha.codigo_no_fornecedor ?? "?"),
        ficha.figuras_sugeridas.length ? "Figura sugerida: " + ficha.figuras_sugeridas.join(" | ") : "",
        ...ficha.cest_candidatos.map(c => "CEST possível: " + c.cest + (c.descricao ? " — " + c.descricao : "")),
        ...ficha.parecidos.map(p => "Já existe parecido (" + Math.round(p.similaridade * 100) + "%): " + p.codigo + " · " + p.nome + " · NCM " + p.ncm),
        ...ficha.avisos]) if (linha) dados.append(criar("span", linha, "hint bloco-detalhe"));
      partes.append(dados);
    }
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

export const estadoReferencias = el("estado-referencias");

export function resumirReferencias(r) {
  const p = [];
  p.push(r.catalogo ? r.catalogo.produtos + " produtos" : "sem catálogo");
  p.push(r.figuras ? r.figuras.total + " figuras" : "sem figuras");
  p.push(r.regras.length + " figura(s) com regras");
  el("ramo-loja").value = r.ramo_loja ?? "";
  el("selo-referencias").textContent = "· " + p.join(", ");
}

export async function carregarReferencias() {
  try {
    const resposta = await fetch("/api/bluesoft/referencias");
    if (resposta.ok) resumirReferencias(await resposta.json());
  } catch { /* painel funciona sem as referências */ }
}

/* (movido para iniciar) */

/* (movido para iniciar) */

/* (movido para iniciar) */
/* (movido para iniciar) */
/* (movido para iniciar) */

// Diagnóstico do cadastro: resumo, NCMs concentrados e os suspeitos de capítulo diferente (a planilha traz todos).
/* (movido para iniciar) */

// CEST do cadastro contra o Convênio ICMS 142/18: sem CEST que pode exigir e CEST que não combina com o NCM.
/* (movido para iniciar) */

// "Manter": o fiscal confirma que o valor do cadastro está certo. Fica gravado enquanto o valor não mudar; dá para desfazer.
export async function decidirCadastro(dominio, codigo, valor, decisao) {
  const resposta = await fetch("/api/bluesoft/importar", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({tipo: "decisao", dominio, codigo, valor, decisao})});
  const dados = await resposta.json();
  if (!resposta.ok) throw new Error(dados.mensagem ?? "Não foi possível gravar a decisão.");
}

export function botaoManter(item, conteudo, dominio, codigo, valor, rotulo) {
  const botao = criar("button", "Manter: está correto", "subtle");
  botao.type = "button";
  botao.addEventListener("click", async () => {
    botao.disabled = true;
    try {
      await decidirCadastro(dominio, codigo, valor, "mantido");
      const desfazer = criar("button", "Desfazer", "subtle");
      desfazer.type = "button";
      desfazer.addEventListener("click", async () => {
        desfazer.disabled = true;
        try {
          await decidirCadastro(dominio, codigo, valor, "desfazer");
          item.replaceChildren(...conteudo);
        } catch (erro) {
          el("estado-diagnostico").textContent = erro.message;
          desfazer.disabled = false;
        }
      });
      item.replaceChildren(criar("span", rotulo + " marcado como correto. Some das próximas listas enquanto o valor não mudar. "), desfazer);
    } catch (erro) {
      el("estado-diagnostico").textContent = erro.message;
      botao.disabled = false;
    }
  });
  return botao;
}


export function iniciar() {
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
  el("diagnosticar-cadastro").addEventListener("click", async () => {
    const estado = el("estado-diagnostico");
    const saida = el("resultado-diagnostico");
    estado.textContent = "Analisando…";
    saida.replaceChildren();
    try {
      const resposta = await fetch("/api/bluesoft/diagnostico-ncm");
      const d = await resposta.json();
      if (!resposta.ok) throw new Error(d.mensagem ?? "Falha no diagnóstico.");
      const r = d.resumo;
      estado.textContent = r.produtos + " produtos. " + r.suspeitos + " para revisar de NCM (" + r.capitulo_diferente
        + " com capítulo diferente do sugerido; " + r.pelo_cest + " com NCM sugerido pelo CEST), " + r.sem_gtin_valido + " sem GTIN válido, " + r.gtin_duplicados + " GTIN repetido(s).";
      el("baixar-diagnostico").hidden = false;
      for (const c of d.concentrados) {
        const bloco = criar("p");
        bloco.append(criar("strong", "NCM " + c.ncm + " concentra " + Math.round(c.fracao * 100) + "% do cadastro (" + c.produtos + " produtos). "),
          "Provável valor padrão. Exemplos: " + c.exemplos.join("; ") + ".");
        saida.append(bloco);
      }
      const lista = criar("ul", undefined, "bluesoft-lista");
      for (const s of d.suspeitos) {
        const item = criar("li", undefined, "bluesoft-item");
        item.append(criar("strong", s.codigo + " · " + s.nome), criar("span", "NCM atual " + s.ncm_atual + " → sugerido " + s.ncm_sugerido
          + " (" + s.confianca + ")", "hint bloco-detalhe"), criar("span", s.evidencia.length ? s.evidencia.map(e => e.palavra + ": " + e.no_ncm_sugerido + " de "
          + e.apoio + " produtos").join("; ") : s.motivo, "hint bloco-detalhe"));
        item.append(botaoManter(item, [...item.childNodes], "ncm", s.codigo, s.ncm_atual, "NCM " + s.ncm_atual + " do produto " + s.codigo));
        lista.append(item);
      }
      if (d.suspeitos.length) saida.append(criar("p", "Primeiros " + d.suspeitos.length + " com capítulo do NCM diferente do sugerido:"), lista);
    } catch (erro) {
      estado.textContent = erro.message;
    }
  });
  el("diagnosticar-cest").addEventListener("click", async () => {
    const estado = el("estado-diagnostico");
    const saida = el("resultado-diagnostico");
    estado.textContent = "Conferindo o CEST…";
    saida.replaceChildren();
    try {
      const resposta = await fetch("/api/bluesoft/diagnostico-cest");
      const d = await resposta.json();
      if (!resposta.ok) throw new Error(d.mensagem ?? "Falha na conferência do CEST.");
      const r = d.resumo;
      estado.textContent = r.sem_cest_que_pode_exigir + " produtos sem CEST em " + r.ncms_sem_cest + " NCMs que constam no Convênio 142/18; "
        + r.cest_incompativel_com_ncm + " com CEST que não combina com o NCM; " + r.cest_inexistente_no_snapshot + " com CEST ausente do recorte.";
      el("baixar-diagnostico-cest").hidden = false;
      saida.append(criar("p", d.limites, "hint"));
      const lista = criar("ul", undefined, "bluesoft-lista");
      for (const p of d.cest_incompativel) {
        const item = criar("li", undefined, "bluesoft-item");
        item.append(criar("strong", p.codigo + " · " + p.nome),
          criar("span", "NCM " + p.ncm + " com CEST " + p.cest + (p.ncm_do_cest.length ? "; o Convênio associa esse CEST a " + p.ncm_do_cest.join(", ") : ""), "hint bloco-detalhe"));
        item.append(botaoManter(item, [...item.childNodes], "cest", p.codigo, p.cest, "CEST " + p.cest + " do produto " + p.codigo));
        lista.append(item);
      }
      for (const g of d.sem_cest) {
        const item = criar("li", undefined, "bluesoft-item");
        item.append(criar("strong", "NCM " + g.ncm + " · " + g.produtos + " produto(s) sem CEST"),
          criar("span", "Ex.: " + g.exemplos.join("; "), "hint bloco-detalhe"),
          criar("span", "Candidatos: " + g.candidatos.map(c => c.cest + (c.descricao ? " — " + c.descricao : "")).join(" | "), "hint bloco-detalhe"));
        item.append(botaoManter(item, [...item.childNodes], "sem_cest", g.ncm, "", "NCM " + g.ncm + " sem CEST"));
        lista.append(item);
      }
      saida.append(lista);
    } catch (erro) {
      estado.textContent = erro.message;
    }
  });
}
