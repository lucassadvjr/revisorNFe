// Ferramentas portadas da linha 'desenvolvimento': trecho do XML no diálogo de conferência, pesquisa da IA nas
// pendências e tolerâncias aritméticas. Script clássico: usa el(), estadoPainel, xmlSelecionado() e exibirResultado().

// --- Trecho do XML -------------------------------------------------------------------------------------------
// O XML bruto não vai para o histórico: o trecho só aparece quando o arquivo selecionado é o mesmo da revisão,
// conferido pelo SHA-256 que o servidor calculou.
async function sha256Arquivo(blob) {
  const bytes = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  return Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, "0")).join("");
}

function formatarElemento(no, nivel = 0) {
  const recuo = "  ".repeat(nivel);
  const atributos = Array.from(no.attributes, a => ` ${a.name}="${a.value}"`).join("");
  const filhos = Array.from(no.children);
  if (!filhos.length) {
    const texto = no.textContent.trim();
    return texto ? `${recuo}<${no.tagName}${atributos}>${texto}</${no.tagName}>` : `${recuo}<${no.tagName}${atributos}/>`;
  }
  return [`${recuo}<${no.tagName}${atributos}>`, ...filhos.map(f => formatarElemento(f, nivel + 1)), `${recuo}</${no.tagName}>`].join("\n");
}

function extrairTrechos(texto, numeros) {
  const doc = new DOMParser().parseFromString(texto, "application/xml");
  if (doc.querySelector("parsererror")) throw new Error("XML ilegível.");
  if (numeros.length) {
    return numeros.map(numero => {
      const det = Array.from(doc.getElementsByTagName("det")).find(d => d.getAttribute("nItem") === String(numero));
      return det ? formatarElemento(det) : `<!-- item ${numero} não encontrado no XML selecionado -->`;
    });
  }
  return ["ide", "emit", "dest", "ICMSTot"].map(c => doc.getElementsByTagName(c)[0]).filter(Boolean).map(n => formatarElemento(n));
}

function prepararTrecho(grupo) {
  const area = el("trecho-xml");
  const botao = el("ver-trecho-xml");
  area.hidden = true;
  el("trecho-xml-codigo").textContent = "";
  el("trecho-xml-estado").textContent = "";
  botao.setAttribute("aria-expanded", "false");
  botao.onclick = async () => {
    if (!area.hidden) { area.hidden = true; botao.setAttribute("aria-expanded", "false"); return; }
    const estado = el("trecho-xml-estado");
    area.hidden = false;
    botao.setAttribute("aria-expanded", "true");
    const xml = xmlSelecionado();
    const hash = estadoPainel.resultado?.hash_xml;
    if (!xml) { estado.textContent = "O XML desta nota não está aberto. Selecione o arquivo da nota para ver o trecho."; return; }
    try {
      if (hash && await sha256Arquivo(xml) !== hash) {
        estado.textContent = "O arquivo selecionado não é o XML desta revisão. Selecione o arquivo original da nota.";
        return;
      }
      const marcados = new Set(Array.from(el("opcoes-alerta").querySelectorAll("input:checked"), c => c.value));
      const numeros = [...new Set(grupo.ocorrencias.filter(o => marcados.has(o.valor) && o.numero).map(o => o.numero))];
      el("trecho-xml-codigo").textContent = extrairTrechos(await xml.text(), numeros).join("\n\n");
      estado.textContent = numeros.length ? "Trecho do XML dos itens marcados." : "Dados da nota (ide, emit, dest e totais do ICMS).";
    } catch {
      estado.textContent = "Não foi possível ler o XML selecionado.";
    }
  };
}

// --- Pesquisa da IA nas pendências ---------------------------------------------------------------------------
// Ação explícita do revisor: a IA decide o que conseguir provar; as decisões ficam marcadas e podem ser reabertas.
function exibirPesquisaPendencias(resultado) {
  const botao = el("pesquisar-pendencias");
  botao.hidden = !resultado.id_historico || resultado.modo_analise !== "real" || !resultado.alertas?.length;
  const estado = el("estado-pesquisa-pendencias");
  const lista = el("lista-pesquisa-pendencias");
  const dados = resultado.analise_ia;
  lista.replaceChildren();
  estado.textContent = resultado.aviso_analise_ia || "";
  if (!dados) return;
  const feitos = new Set(resultado.alertas_confirmados);
  const pendentes = dados.inconclusivas.filter(i => !feitos.has(i.alerta));
  const resumo = dados.resolvidas.length + " pendência(s) resolvida(s) pela IA (" + dados.provedor + ")"
    + (dados.usou_busca_web ? " com busca em páginas oficiais" : " sem fontes oficiais da busca") + ". "
    + pendentes.length + " sem conclusão; " + dados.com_o_revisor.filter(a => !feitos.has(a)).length + " dependem de você.";
  estado.textContent = [dados.aviso_busca_web, resumo].filter(Boolean).join(" ");
  for (const i of pendentes) {
    const li = document.createElement("li");
    li.textContent = i.alerta + " → " + i.dado_faltante;
    if (resultado.alertas.includes(i.alerta)) {
      const [grupo] = agruparMensagens([i.alerta], resultado);
      li.append(" ", atalhoRevisao("Conferir este alerta", () => conferirGrupo(grupo, true),
        "Conferir este alerta: " + i.alerta));
    }
    lista.append(li);
  }
}

el("pesquisar-pendencias").addEventListener("click", async function () {
  const resultado = estadoPainel.resultado;
  const estado = el("estado-pesquisa-pendencias");
  const lista = el("lista-pesquisa-pendencias");
  this.disabled = true;
  this.setAttribute("aria-busy", "true");
  lista.replaceChildren();
  estado.textContent = "Pesquisando as pendências…";
  try {
    const resposta = await fetch("/api/historico/" + resultado.id_historico + "/pesquisar-pendencias", {method: "POST"});
    const dados = await resposta.json().catch(() => ({}));
    if (!resposta.ok) throw new Error(dados.mensagem || "Falha na pesquisa.");
    const atual = await fetch("/api/historico/" + resultado.id_historico);
    if (!atual.ok) throw new Error("Não foi possível recarregar a revisão.");
    const revisao = await atual.json();
    if (estadoPainel.resultado === resultado) {
      exibirResultado({...revisao, analise_ia: dados}, estadoPainel.nome);
    }
  } catch (erro) {
    if (estadoPainel.resultado === resultado) estado.textContent = erro.message;
  } finally {
    this.disabled = false;
    this.removeAttribute("aria-busy");
  }
});

// --- Tolerâncias aritméticas ---------------------------------------------------------------------------------
const ROTULOS_TOLERANCIA = {
  valor_reais: "ICMS próprio e ICMS-ST",
  base_relativa_pct: "Base do ICMS: parcela proporcional à base",
  totais_reais: "Totais da nota (ICMSTot e vNF)",
  produto_reais: "Produto: qCom × vUnCom",
  carga_pontos_pct: "Carga efetiva × nominal",
};
const virgula = valor => String(valor).replace(".", ",");

function mostrarTolerancias(dados) {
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
    const dica = document.createElement("span");
    dica.className = "hint";
    dica.textContent = "Padrão " + virgula(dados.padrao[campo]) + " · máximo " + virgula(limite.maximo);
    rotuloEl.append(entrada, dica);
    campos.append(rotuloEl);
  }
  el("salvar-tolerancias").disabled = !dados.editavel;
  el("restaurar-tolerancias").disabled = !dados.editavel || !dados.personalizada;
  el("selo-tolerancias").textContent = dados.personalizada ? "· personalizadas" : "· padrão (R$ 0,01)";
  if (!dados.editavel) el("estado-tolerancias").textContent = "Fixadas ao iniciar o painel (--tolerancias-json); altere o arquivo e reinicie.";
}

async function enviarTolerancias(corpo, sucesso) {
  const estado = el("estado-tolerancias");
  try {
    const resposta = await fetch("/api/configuracao-tolerancias", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(corpo)});
    const dados = await resposta.json();
    if (!resposta.ok) throw new Error(dados.mensagem);
    mostrarTolerancias(dados);
    estado.textContent = sucesso;
  } catch (falha) {
    const texto = falha instanceof TypeError ? "Painel indisponível." : falha.message;
    const campo = Object.keys(ROTULOS_TOLERANCIA).find(c => texto.startsWith(c + ":"));
    estado.textContent = campo ? ROTULOS_TOLERANCIA[campo] + texto.slice(campo.length) : texto;
  }
}

el("form-tolerancias").addEventListener("submit", evento => {
  evento.preventDefault();
  const corpo = {};
  for (const entrada of el("campos-tolerancias").querySelectorAll("input")) corpo[entrada.name] = entrada.value.trim();
  enviarTolerancias(corpo, "Tolerâncias salvas. Valem a partir da próxima revisão.");
});
el("restaurar-tolerancias").addEventListener("click", () => enviarTolerancias({restaurar: true}, "Padrão restaurado."));
(async () => {
  try {
    const resposta = await fetch("/api/configuracao-tolerancias");
    if (!resposta.ok) throw new Error();
    mostrarTolerancias(await resposta.json());
  } catch { el("estado-tolerancias").textContent = "Não foi possível consultar as tolerâncias atuais."; }
})();
