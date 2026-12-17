// The shared shell keeps the imported XML and the open review in memory.
const telasPainel = {
  "/revisao": {painel: "pagina-revisao", titulo: "titulo", nome: "Revisão de NF-e"},
  "/historico": {painel: "pagina-historico", titulo: "historico-titulo", nome: "Histórico"},
  "/guia-entrada": {painel: "pagina-guia-entrada", titulo: "titulo-guia-entrada", nome: "Guia de entrada"},
  "/fila-produtos": {painel: "pagina-fila", titulo: "fila-titulo", nome: "Fila de produtos"},
  "/configuracoes": {painel: "configuracoes", titulo: "titulo-config", nome: "Configurações"},
};

function mostrarTelaPainel(moverFoco = false) {
  const caminho = Object.hasOwn(telasPainel, location.pathname) ? location.pathname : "/revisao";
  const tela = telasPainel[caminho];
  for (const [rota, item] of Object.entries(telasPainel)) {
    el(item.painel).hidden = rota !== caminho;
  }
  for (const link of document.querySelectorAll(".atalhos [data-rota]")) {
    if (link.pathname === caminho) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  document.querySelector(".pular-resultado").hidden = caminho !== "/revisao";
  document.title = tela.nome + " | Revisor Fiscal";
  if (caminho === "/historico") carregarHistorico();
  if (caminho === "/fila-produtos") carregarFila();
  if (moverFoco) {
    window.scrollTo(0, 0);
    el(tela.titulo).focus({preventScroll: true});
  }
}

document.addEventListener("click", evento => {
  const link = evento.target.closest("a[data-rota]");
  if (!link || evento.defaultPrevented || evento.button !== 0 ||
      evento.ctrlKey || evento.metaKey || evento.shiftKey || evento.altKey) return;
  evento.preventDefault();
  if (location.pathname !== link.pathname || location.search || location.hash) {
    history.pushState(null, "", link.pathname);
  }
  mostrarTelaPainel(true);
});
window.addEventListener("popstate", () => mostrarTelaPainel(true));

const rotasLegadas = {"#historico-titulo": "/historico", "#configuracoes": "/configuracoes"};
if (location.pathname === "/" && Object.hasOwn(rotasLegadas, location.hash)) {
  history.replaceState(null, "", rotasLegadas[location.hash]);
}
mostrarTelaPainel();
const revisaoSolicitada = new URLSearchParams(location.search).get("id");
if (location.pathname === "/revisao" && /^[1-9][0-9]{0,17}$/.test(revisaoSolicitada ?? "")) {
  abrirRevisao({id: revisaoSolicitada});
}
