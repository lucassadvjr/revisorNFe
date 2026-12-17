// Fila de confirmação por produto: o contador decide uma vez e a decisão vale para todas as notas do produto.
const TEMAS_FILA = {
  cest: "CEST", ibscbs_anexo: "IBS/CBS (LC 214)", pis_cofins_ncm: "PIS/COFINS por NCM",
  art3: "Art. 3º (cesta)", art39: "Art. 39 (cBenef SP020390)",
};
let consultaFila = 0;

async function carregarFila() {
  const consulta = ++consultaFila;
  const lista = el("fila-lista");
  const estadoFila = el("fila-estado");
  lista.replaceChildren();
  estadoFila.textContent = "Carregando a fila.";
  try {
    const resposta = await fetch("/api/fila-produtos");
    if (!resposta.ok) throw new Error();
    const dados = await resposta.json();
    if (consulta !== consultaFila) return;
    estadoFila.textContent = dados.fila.length
      ? `${dados.total} presunção(ões) a confirmar · ${dados.decididos} já decidida(s). Mostrando as mais frequentes.`
      : `Nada a confirmar · ${dados.decididos} decisão(ões) gravada(s).`;
    for (const grupo of dados.fila) lista.append(linhaFila(grupo));
  } catch {
    if (consulta === consultaFila) estadoFila.textContent = "Não foi possível carregar a fila.";
  }
}

function linhaFila(grupo) {
  const item = document.createElement("li");
  const titulo = document.createElement("strong");
  titulo.textContent = grupo.descricao || grupo.chave;
  const detalhe = document.createElement("span");
  detalhe.className = "hint";
  detalhe.textContent = `${TEMAS_FILA[grupo.tema] ?? grupo.tema} · ${grupo.grau} · ${grupo.ocorrencias} ocorrência(s) · ${grupo.chave}`;
  const base = document.createElement("p");
  base.className = "hint";
  base.textContent = "Motor: " + grupo.base;
  const acoes = document.createElement("span");
  acoes.className = "selos";
  for (const [decisao, rotulo] of [["confirmado", "Confirmar"], ["rejeitado", "Rejeitar"]]) {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = decisao === "confirmado" ? "" : "subtle";
    botao.textContent = rotulo;
    botao.addEventListener("click", () => decidirFila(grupo, decisao, item));
    acoes.append(botao);
  }
  item.append(titulo, detalhe, base, acoes);
  return item;
}

async function decidirFila(grupo, decisao, item) {
  for (const botao of item.querySelectorAll("button")) botao.disabled = true;
  try {
    const resposta = await fetch("/api/fila-produtos", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({chave: grupo.chave, tema: grupo.tema, decisao, descricao: grupo.descricao}),
    });
    if (!resposta.ok) throw new Error();
    item.remove();
    el("fila-estado").textContent = `Decisão gravada (${decisao}). Vale para as próximas revisões deste produto.`;
  } catch {
    for (const botao of item.querySelectorAll("button")) botao.disabled = false;
    el("fila-estado").textContent = "Não foi possível gravar a decisão.";
  }
}
