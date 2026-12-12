// Easter egg privado: escolhe e roda pelo EmulatorJS (núcleo FBNeo) as ROMs do usuário na pasta jogo/.
// Nenhuma ROM, BIOS ou núcleo é distribuído pelo projeto; tudo vem de jogo/ no computador do usuário.
(async () => {
  const estado = document.getElementById("jogo-estado");
  const lista = document.getElementById("jogo-lista");
  const tela = document.getElementById("jogo");
  const base = "/jogo/arquivos/";
  let pastaDados = "";
  const dados = await fetch("/api/jogo").then(r => r.json()).catch(() => ({faltando: ["painel"], jogos: []}));
  if (dados.drive?.situacao === "baixando") {
    estado.textContent = dados.drive.mensagem;
    setTimeout(() => location.reload(), 3000);
    return;
  }
  if (dados.faltando.length) {
    const drive = dados.drive?.situacao === "erro" ? dados.drive.mensagem + " " : "";
    estado.textContent = drive + "Faltam arquivos em jogo/: " + dados.faltando.join(", ");
    return;
  }
  estado.textContent = "Escolha o jogo";
  // Emulador do CDN oficial (URL absoluta) ou da pasta data/ do pacote (caminho relativo).
  pastaDados = /^https:/.test(dados.dados) ? dados.dados : base + dados.dados;

  let iniciado = false;
  function iniciar(jogo) {
    if (iniciado) return;  // o EmulatorJS só suporta uma instância por página
    iniciado = true;
    lista.hidden = true;
    tela.hidden = false;
    estado.textContent = jogo.titulo;
    Object.assign(window, {
      EJS_player: "#jogo", EJS_core: "fbneo", EJS_gameName: jogo.id,
      EJS_gameUrl: base + encodeURIComponent(jogo.arquivo) + "?v=" + jogo.versao,
      EJS_pathtodata: pastaDados, EJS_startOnLoaded: true, EJS_language: "pt-BR",
    });
    if (jogo.bios) window.EJS_biosUrl = base + jogo.bios + "?v=" + jogo.versao_bios;
    const script = document.createElement("script");
    script.src = pastaDados + "loader.js";
    script.onerror = () => { estado.textContent = "Não foi possível carregar o EmulatorJS."; };
    document.body.append(script);
  }

  for (const jogo of dados.jogos) {
    const item = document.createElement("li");
    const botao = document.createElement("button");
    botao.type = "button";
    botao.textContent = jogo.titulo;
    if (jogo.faltando.length) {
      botao.disabled = true;
      const nota = document.createElement("small");
      nota.textContent = "Falta " + jogo.faltando.join(", ");
      botao.append(nota);
    }
    botao.addEventListener("click", () => iniciar(jogo));
    item.append(botao);
    lista.append(item);
  }
  lista.querySelector("button:not(:disabled)")?.focus();
})();
