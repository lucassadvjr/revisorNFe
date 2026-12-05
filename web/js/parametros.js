import {el} from "./base.js";

// Parâmetros do analista para o parecer: instruções, leis de fundamentação geral e pesquisa na web.
let atuais = null;

function mostrar(dados) {
  atuais = dados;
  el("parametros-instrucoes").value = dados.valores.instrucoes;
  el("parametros-instrucoes").maxLength = dados.limites.instrucoes;
  el("parametros-leis").value = dados.valores.leis.join("\n");
  el("parametros-web").checked = dados.valores.pesquisar_web;
  el("dica-busca-web").textContent = dados.busca_web
    ? "O provedor atual tem busca na web. Só páginas .gov.br entram, como anotação de pesquisa e não como fonte legal."
    : "O provedor atual não faz busca na web (use Gemini). Com a opção ligada, o parecer segue só com os dados do projeto e avisa isso.";
  el("selo-parametros").textContent = dados.personalizados ? "· personalizados" : "· padrão";
  for (const id of ["parametros-instrucoes", "parametros-leis", "parametros-web", "salvar-parametros"]) el(id).disabled = !dados.editavel;
  el("restaurar-parametros").disabled = !dados.editavel || !dados.personalizados;
}

async function enviar(corpo, sucesso) {
  const botoes = [el("salvar-parametros"), el("restaurar-parametros")];
  botoes.forEach(b => { b.disabled = true; });
  el("estado-parametros").textContent = "Gravando…";
  try {
    const resposta = await fetch("/api/parametros-analista", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(corpo)});
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) throw new Error(dados.mensagem || "Não foi possível gravar os parâmetros.");
    mostrar(dados);
    el("estado-parametros").textContent = sucesso;
  } catch (erro) {
    el("estado-parametros").textContent = erro.message;
    if (atuais) mostrar(atuais);
  }
}

export function iniciar() {
  el("form-parametros").onsubmit = evento => {
    evento.preventDefault();
    enviar({
      instrucoes: el("parametros-instrucoes").value,
      leis: el("parametros-leis").value.split("\n").map(l => l.trim()).filter(Boolean),
      pesquisar_web: el("parametros-web").checked,
    }, "Parâmetros gravados. Valem para os próximos pareceres.");
  };
  el("restaurar-parametros").onclick = () => enviar({restaurar: true}, "Parâmetros restaurados ao padrão.");
  carregar();
}

async function carregar() {
  try {
    const resposta = await fetch("/api/parametros-analista");
    if (!resposta.ok) throw new Error();
    mostrar(await resposta.json());
  } catch {
    el("estado-parametros").textContent = "Não foi possível ler os parâmetros salvos.";
  }
}
