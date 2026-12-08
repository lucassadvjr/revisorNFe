// Ajuda do Bluesoft: módulo independente da página principal. Todo texto entra por textContent.
const $ = id => document.getElementById(id);
const estado = {confianca: {}, fontes: {}, temaAtual: null, ia: false};

function criar(tag, texto, classe) {
  const no = document.createElement(tag);
  if (texto !== undefined) no.textContent = texto;
  if (classe) no.className = classe;
  return no;
}

function selo(grau) {
  const no = criar("span", rotuloGrau(grau), "confianca");
  no.dataset.grau = grau;
  return no;
}

const ROTULOS = {confirmado: "Confirmado", observado_usuario: "Visto no sistema", inferido: "Inferido", a_confirmar: "Conferir na tela"};
function rotuloGrau(grau) { return ROTULOS[grau] ?? grau; }

async function api(caminho, opcoes) {
  const resposta = await fetch(caminho, opcoes);
  const dados = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw new Error(dados.mensagem || "Falha na requisição.");
  return dados;
}

function listaFontes(ids) {
  return ids.map(id => estado.fontes[id]).filter(Boolean);
}

function legenda() {
  const alvo = $("legenda-confianca");
  alvo.replaceChildren(...Object.entries(estado.confianca).map(([grau, texto]) => {
    const bloco = criar("div");
    const termo = criar("dt");
    termo.append(selo(grau));
    bloco.append(termo, criar("dd", texto));
    return bloco;
  }));
}

function renderPassos(lista, passos, comFontes) {
  lista.replaceChildren(...passos.map(p => {
    const item = criar("li");
    item.append(selo(p.confianca), document.createTextNode(p.texto));
    const fontes = comFontes ? listaFontes(p.fontes ?? []) : [];
    if (fontes.length) item.append(criar("span", "Fontes: " + fontes.map(f => f.titulo).join("; "), "fonte-passo"));
    if (!comFontes && p.trechos?.length) item.append(criar("span", "Baseado em: " + p.trechos.join(", "), "trechos"));
    return item;
  }));
}

function preencherLista(id, itens) {
  const alvo = $(id);
  alvo.replaceChildren(...itens.map(t => criar("li", t)));
  alvo.previousElementSibling.hidden = !itens.length;
  alvo.hidden = !itens.length;
}

function mostrarTutorial(tutorial, origem) {
  $("tutorial-ia").hidden = false;
  $("tutorial-resumo").textContent = tutorial.resumo;
  renderPassos($("tutorial-passos"), tutorial.passos, false);
  const quando = tutorial.gerado_em ? ` em ${tutorial.gerado_em.replace("T", " ").replace("+00:00", " UTC")}` : "";
  $("tutorial-origem").textContent = `Gerado por ${tutorial.provedor ?? origem?.provedor} · ${tutorial.modelo ?? origem?.modelo}${quando}. Cada passo herda o grau do passo menos confiável que ele cita.`;
}

async function abrirTema(id) {
  estado.temaAtual = id;
  for (const botao of $("lista-temas").querySelectorAll("button")) botao.setAttribute("aria-current", String(botao.dataset.id === id));
  const dados = await api(`/api/blueajuda/temas/${encodeURIComponent(id)}`);
  const tema = dados.tema;
  estado.ia = dados.ia;
  $("tema").hidden = false;
  $("tema-titulo").textContent = tema.titulo;
  $("tema-objetivo").textContent = tema.objetivo;
  preencherLista("tema-prerequisitos", tema.prerequisitos ?? []);
  renderPassos($("tema-passos"), tema.passos, true);
  preencherLista("tema-atencao", tema.atencao_fiscal ?? []);
  preencherLista("tema-xml", tema.conferir_no_xml ?? []);
  const usadas = [...new Set(tema.passos.flatMap(p => p.fontes))];
  $("tema-fontes").replaceChildren(...usadas.map(id => {
    const fonte = estado.fontes[id];
    const item = criar("li");
    if (fonte.url) {
      const link = criar("a", fonte.titulo);
      link.href = fonte.url; link.target = "_blank"; link.rel = "noopener noreferrer";
      item.append(link);
    } else item.append(fonte.titulo);
    item.append(document.createTextNode(` (${fonte.data})`));
    return item;
  }));
  $("tutorial-ia").hidden = !dados.tutorial;
  if (dados.tutorial) mostrarTutorial(dados.tutorial);
  $("estado-tutorial").textContent = dados.ia ? "" : "Configure a IA no painel principal para simplificar. O conteúdo acima funciona sem ela.";
  $("resposta").hidden = true;
  $("estado-pergunta").textContent = "";
  $("pergunta").value = "";
  $("tema-titulo").focus();
}

async function gerar() {
  const botao = $("gerar-tutorial");
  botao.disabled = true; botao.setAttribute("aria-busy", "true");
  $("estado-tutorial").textContent = "Gerando a versão simplificada…";
  try {
    const tutorial = await api(`/api/blueajuda/temas/${encodeURIComponent(estado.temaAtual)}/tutorial`,
                               {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"});
    mostrarTutorial(tutorial);
    $("estado-tutorial").textContent = "Versão simplificada pronta.";
  } catch (erro) {
    $("estado-tutorial").textContent = erro.message;
  } finally {
    botao.disabled = false; botao.removeAttribute("aria-busy");
  }
}

async function perguntar(evento) {
  evento.preventDefault();
  const botao = evento.submitter;
  if (botao) botao.disabled = true;
  $("estado-pergunta").textContent = "Consultando o material…";
  try {
    const dados = await api(`/api/blueajuda/temas/${encodeURIComponent(estado.temaAtual)}/pergunta`,
                            {method: "POST", headers: {"Content-Type": "application/json"},
                             body: JSON.stringify({pergunta: $("pergunta").value})});
    $("resposta").hidden = false;
    $("resposta-texto").textContent = dados.resposta;
    $("resposta-trechos").textContent = dados.consta_no_material
      ? `Baseado em: ${dados.trechos.join(", ")} · grau: ${rotuloGrau(dados.confianca)}`
      : "A resposta acima é fixa: o modelo não encontrou base no material.";
    $("estado-pergunta").textContent = "";
  } catch (erro) {
    $("estado-pergunta").textContent = erro.message;
  } finally {
    if (botao) botao.disabled = false;
  }
}

async function iniciar() {
  try {
    const dados = await api("/api/blueajuda/temas");
    Object.assign(estado, {confianca: dados.confianca, fontes: dados.fontes, ia: dados.ia});
    $("aviso-ajuda").textContent = dados.aviso;
    legenda();
    $("lista-temas").replaceChildren(...dados.temas.map(t => {
      const item = criar("li");
      const botao = criar("button", t.titulo);
      botao.type = "button";
      botao.dataset.id = t.id;
      botao.append(criar("small", t.a_confirmar ? `${t.passos} passos · ${t.a_confirmar} a conferir na tela` : `${t.passos} passos`));
      botao.onclick = () => abrirTema(t.id).catch(e => { $("aviso-ajuda").textContent = e.message; });
      item.append(botao);
      return item;
    }));
  } catch (erro) {
    $("aviso-ajuda").textContent = erro.message;
  }
  $("gerar-tutorial").onclick = gerar;
  $("form-pergunta").onsubmit = perguntar;
  try {
    const salvo = localStorage.getItem("revisor.tema");
    if (salvo === "light" || salvo === "dark") document.documentElement.dataset.theme = salvo;
  } catch { /* sem armazenamento: segue o tema do sistema */ }
}

iniciar();
