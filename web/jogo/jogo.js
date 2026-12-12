// Easter egg privado: roda o KOF '98 do usuário pelo EmulatorJS (núcleo FBNeo) com arquivos locais da pasta jogo/.
// Nenhuma ROM, BIOS ou núcleo é distribuído pelo projeto; tudo vem de jogo/ no computador do usuário.
(async () => {
  const estado = document.getElementById("jogo-estado");
  const dados = await fetch("/api/jogo").then(r => r.json()).catch(() => ({disponivel: false, faltando: ["painel"]}));
  if (!dados.disponivel) {
    estado.textContent = "Faltam arquivos em jogo/: " + dados.faltando.join(", ");
    return;
  }
  const base = "/jogo/arquivos/";
  Object.assign(window, {
    EJS_player: "#jogo", EJS_core: "fbneo", EJS_gameName: "kof98",
    EJS_gameUrl: base + "kof98.zip", EJS_biosUrl: base + "neogeo.zip",
    EJS_pathtodata: base + dados.dados, EJS_startOnLoaded: true, EJS_language: "pt",
  });
  const script = document.createElement("script");
  script.src = base + dados.dados + "loader.js";
  script.onload = () => { estado.textContent = "KOF '98"; };
  script.onerror = () => { estado.textContent = "Não foi possível carregar o EmulatorJS."; };
  document.body.append(script);
})();
