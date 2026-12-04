import {el} from "./base.js";
import {campo, texto} from "./danfe.js";

// Tolerâncias aritméticas: leitura, edição e aviso de limites personalizados na revisão.
export const ROTULOS_TOLERANCIA = {
  valor_reais: "ICMS próprio e ICMS-ST",
  base_relativa_pct: "Base do ICMS: parcela proporcional à base",
  totais_reais: "Totais da nota (ICMSTot e vNF)",
  produto_reais: "Produto: qCom × vUnCom",
  carga_pontos_pct: "Carga efetiva × nominal",
};
export const estadoTolerancias = el("estado-tolerancias");
export let limitesTolerancia = {};

export function virgula(valor) {
  return String(valor).replace(".", ",");
}

export function comUnidade(campo, valor) {
  const unidade = limitesTolerancia[campo]?.unidade ?? "";
  return unidade === "R$" ? "R$ " + virgula(valor) : virgula(valor) + (unidade ? " " + unidade : "");
}

export function descreverTolerancias(t) {
  return Object.entries(ROTULOS_TOLERANCIA)
    .filter(([campo]) => campo in t)
    .map(([campo, rotulo]) => rotulo + ": " + comUnidade(campo, t[campo]))
    .join("; ");
}

// A API nomeia o campo técnico (valor_reais); a tela mostra o rótulo que o usuário vê.
export function mensagemAmigavel(texto) {
  const campo = Object.keys(ROTULOS_TOLERANCIA).find(c => texto.startsWith(c + ":"));
  return campo ? ROTULOS_TOLERANCIA[campo] + texto.slice(campo.length) : texto;
}

// Avisos do quadro "Limites desta revisão": os do motor mais, quando houver, os limites personalizados.
export function avisosDaRevisao(resultado) {
  const avisos = [...(resultado.avisos_cobertura ?? [])];
  const t = resultado.tolerancias;
  if (t?.personalizada) {
    avisos.unshift("Tolerâncias personalizadas nesta revisão (o padrão é R$ 0,01 nas contas em reais). "
      + descreverTolerancias(t) + ". Conveniência de triagem, sem alcance legal; valide com o contador.");
  }
  return avisos;
}

export function mostrarTolerancias(dados) {
  limitesTolerancia = dados.limites;
  const campos = el("campos-tolerancias");
  campos.replaceChildren();
  for (const [campo, rotulo] of Object.entries(ROTULOS_TOLERANCIA)) {
    const limite = dados.limites[campo];
    if (!limite) continue;
    const rotuloEl = document.createElement("label");
    rotuloEl.className = "field";
    rotuloEl.textContent = rotulo + " (" + limite.unidade + ")";
    const entrada = document.createElement("input");
    entrada.name = campo;
    entrada.inputMode = "decimal";
    entrada.autocomplete = "off";
    entrada.value = virgula(dados.valores[campo]);
    entrada.disabled = !dados.editavel;
    entrada.setAttribute("aria-describedby", "dica-" + campo);
    const dica = document.createElement("span");
    dica.className = "hint";
    dica.id = "dica-" + campo;
    dica.textContent = "Padrão " + virgula(dados.padrao[campo]) + " · máximo " + virgula(limite.maximo);
    rotuloEl.append(entrada, dica);
    campos.append(rotuloEl);
  }
  el("salvar-tolerancias").disabled = !dados.editavel;
  el("restaurar-tolerancias").disabled = !dados.editavel || !dados.personalizada;
  el("selo-tolerancias").textContent = dados.personalizada ? "· personalizadas" : "· padrão";
  if (!dados.editavel) estadoTolerancias.textContent = "Fixadas ao iniciar o painel (--tolerancias-json); altere o arquivo e reinicie.";
}

export async function enviarTolerancias(corpo, sucesso) {
  const botoes = [el("salvar-tolerancias"), el("restaurar-tolerancias")];
  botoes.forEach(b => { b.disabled = true; });
  try {
    const resposta = await fetch("/api/configuracao-tolerancias", {
      method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(corpo),
    });
    const dados = await resposta.json();
    if (!resposta.ok) throw new Error(dados.mensagem);
    mostrarTolerancias(dados);
    estadoTolerancias.textContent = sucesso;
  } catch (falha) {
    estadoTolerancias.textContent = falha instanceof TypeError ? "Painel indisponível." : mensagemAmigavel(falha.message);
    el("salvar-tolerancias").disabled = false;
    el("restaurar-tolerancias").disabled = false;
  }
}

/* (movido para iniciar) */

/* (movido para iniciar) */

export async function carregarTolerancias() {
  try {
    const resposta = await fetch("/api/configuracao-tolerancias");
    if (!resposta.ok) throw new Error();
    mostrarTolerancias(await resposta.json());
  } catch {
    estadoTolerancias.textContent = "Não foi possível consultar as tolerâncias atuais.";
  }
}

/* (movido para iniciar) */


export function iniciar() {
  el("form-tolerancias").addEventListener("submit", (evento) => {
    evento.preventDefault();
    const corpo = {};
    for (const entrada of el("campos-tolerancias").querySelectorAll("input")) corpo[entrada.name] = entrada.value.trim();
    enviarTolerancias(corpo, "Tolerâncias salvas. Valem a partir da próxima revisão.");
  });
  el("restaurar-tolerancias").addEventListener("click", () => {
    enviarTolerancias({restaurar: true}, "Padrão restaurado.");
  });
  carregarTolerancias();
}
