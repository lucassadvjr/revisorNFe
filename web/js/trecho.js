import {el, estadoPainel} from "./base.js";
import {xmlSelecionado} from "./formulario.js";

// Mostra, dentro do diálogo de conferência, o trecho do XML que originou o alerta.
// O XML bruto não é guardado no histórico: o trecho só aparece quando o arquivo selecionado
// (ou colado) é o mesmo da revisão aberta, conferido pelo SHA-256 que o servidor calculou.

async function sha256(blob) {
  const bytes = await crypto.subtle.digest("SHA-256", await blob.arrayBuffer());
  return Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, "0")).join("");
}

// Indenta um elemento sem depender de formatação do arquivo original.
export function formatarElemento(no, nivel = 0) {
  const recuo = "  ".repeat(nivel);
  const atributos = Array.from(no.attributes, a => ` ${a.name}="${a.value}"`).join("");
  const filhos = Array.from(no.children);
  if (!filhos.length) {
    const texto = no.textContent.trim();
    return texto ? `${recuo}<${no.tagName}${atributos}>${texto}</${no.tagName}>` : `${recuo}<${no.tagName}${atributos}/>`;
  }
  return [`${recuo}<${no.tagName}${atributos}>`, ...filhos.map(f => formatarElemento(f, nivel + 1)), `${recuo}</${no.tagName}>`].join("\n");
}

// Itens pedidos (números) ou, sem item, os grupos que identificam a nota.
export function extrairTrechos(texto, numeros) {
  const doc = new DOMParser().parseFromString(texto, "application/xml");
  if (doc.querySelector("parsererror")) throw new Error("XML ilegível.");
  const trechos = [];
  if (numeros.length) {
    for (const numero of numeros) {
      const det = Array.from(doc.getElementsByTagName("det")).find(d => d.getAttribute("nItem") === String(numero));
      trechos.push(det ? formatarElemento(det) : `<!-- item ${numero} não encontrado no XML selecionado -->`);
    }
  } else {
    for (const caminho of ["ide", "emit", "dest", "ICMSTot"]) {
      const no = doc.getElementsByTagName(caminho)[0];
      if (no) trechos.push(formatarElemento(no));
    }
  }
  return trechos;
}

export function iniciar() {
  // Sem ligações no carregamento: o botão é configurado a cada abertura do diálogo.
}

export function prepararTrecho(grupo) {
  const area = el("trecho-xml");
  const botao = el("ver-trecho-xml");
  area.hidden = true;
  el("trecho-xml-codigo").textContent = "";
  el("trecho-xml-estado").textContent = "";
  botao.setAttribute("aria-expanded", "false");
  botao.onclick = async () => {
    if (!area.hidden) { area.hidden = true; botao.setAttribute("aria-expanded", "false"); return; }
    const estado = el("trecho-xml-estado");
    const codigo = el("trecho-xml-codigo");
    area.hidden = false;
    botao.setAttribute("aria-expanded", "true");
    codigo.textContent = "";
    const xml = xmlSelecionado();
    const hash = estadoPainel.resultado?.hash_xml;
    if (!xml) { estado.textContent = "O XML desta nota não está aberto. Selecione o arquivo da nota para ver o trecho."; return; }
    try {
      if (hash && await sha256(xml) !== hash) {
        estado.textContent = "O arquivo selecionado não é o XML desta revisão. Selecione o arquivo original da nota.";
        return;
      }
      const marcados = new Set(Array.from(el("opcoes-alerta").querySelectorAll("input:checked"), c => c.value));
      const numeros = [...new Set(grupo.ocorrencias.filter(o => marcados.has(o.valor) && o.numero).map(o => o.numero))];
      codigo.textContent = extrairTrechos(await xml.text(), numeros).join("\n\n");
      estado.textContent = numeros.length ? "Trecho do XML dos itens marcados." : "Dados da nota (ide, emit, dest e totais do ICMS).";
    } catch {
      estado.textContent = "Não foi possível ler o XML selecionado.";
    }
  };
}
