(() => {
  const arena = document.getElementById("arena");
  const tela = document.getElementById("arena-tela");
  const pincel = tela.getContext("2d");
  const inicio = document.getElementById("arena-iniciar");
  const estado = document.getElementById("arena-estado");
  const logo = document.getElementById("abrir-arena");
  const circuito = document.getElementById("circuito");
  const abrirCircuito = document.getElementById("abrir-circuito");
  const vidaJogador = document.getElementById("arena-vida-jogador");
  const vidaRival = document.getElementById("arena-vida-rival");
  const comandos = [...document.querySelectorAll("[data-arena]")];
  const teclas = {ArrowLeft: "esquerda", ArrowRight: "direita", z: "golpe", x: "defesa"};
  const jogador = {x: 130, cor: "#6bf0c4", pele: "#ffd59f", vida: 100, pose: ""};
  const rival = {x: 350, cor: "#ff834f", pele: "#bb7553", vida: 100, pose: ""};
  let turno = null;
  let proximaAcao = 0;

  function retangulo(cor, x, y, largura, altura) {
    pincel.fillStyle = cor;
    pincel.fillRect(x, y, largura, altura);
  }

  function lutador({x, cor, pele, pose}, direcao) {
    pincel.save();
    pincel.translate(x, 0);
    pincel.scale(direcao, 1);
    retangulo("#101724", -24, 184, 48, 6);
    retangulo("#243752", -16, 150, 13, 33);
    retangulo("#243752", 4, 150, 13, 33);
    retangulo(cor, -16, 118, 33, 37);
    retangulo(pele, -11, 94, 22, 25);
    retangulo("#161c32", -14, 89, 28, 9);
    retangulo("#161c32", 4, 102, 7, 4);
    retangulo(cor, 13, pose === "defesa" ? 101 : 124, pose === "golpe" ? 38 : 17, 10);
    retangulo(pele, pose === "golpe" ? 47 : 24, pose === "defesa" ? 99 : 122, 10, 13);
    pincel.restore();
  }

  function desenhar() {
    if (!pincel) return;
    retangulo("#171836", 0, 0, 480, 220);
    retangulo("#68345a", 0, 101, 480, 77);
    for (let i = 0; i < 12; i++) {
      const topo = 77 + (i * 17) % 46;
      retangulo("#222743", i * 42, topo, 29, 177 - topo);
      retangulo("#f8be6a", i * 42 + 7, topo + 12, 4, 6);
    }
    retangulo("#33405e", 0, 177, 480, 43);
    retangulo("#d4866f", 0, 177, 480, 3);
    lutador(jogador, Math.sign(rival.x - jogador.x));
    lutador(rival, Math.sign(jogador.x - rival.x));
    vidaJogador.value = jogador.vida;
    vidaRival.value = rival.vida;
  }

  function parar(texto) {
    clearInterval(turno);
    turno = null;
    for (const botao of comandos) botao.disabled = true;
    inicio.textContent = "Nova luta";
    estado.textContent = texto;
  }

  function mover(pessoa, alvo, passo) {
    const destino = Math.max(34, Math.min(446, pessoa.x + passo));
    if (Math.sign(destino - alvo.x) === Math.sign(pessoa.x - alvo.x) && Math.abs(destino - alvo.x) >= 39) {
      pessoa.x = destino;
    }
  }

  function golpear(atacante, alvo, dano) {
    atacante.pose = "golpe";
    if (Math.abs(atacante.x - alvo.x) > 72) return;
    alvo.vida = Math.max(0, alvo.vida - (alvo.pose === "defesa" ? 2 : dano));
    if (!alvo.vida) parar(alvo === rival ? "Você venceu a luta!" : "Basalto venceu a luta.");
  }

  function agir(acao) {
    if (turno === null || performance.now() < proximaAcao) return;
    proximaAcao = performance.now() + 220;
    jogador.pose = "";
    if (acao === "golpe") golpear(jogador, rival, 17);
    else if (acao === "defesa") jogador.pose = "defesa";
    else mover(jogador, rival, acao === "esquerda" ? -28 : 28);
    desenhar();
  }

  function responder() {
    rival.pose = "";
    const distancia = jogador.x - rival.x;
    if (Math.abs(distancia) > 72) mover(rival, jogador, Math.sign(distancia) * 24);
    else if (jogador.pose === "golpe") rival.pose = "defesa";
    else golpear(rival, jogador, 12);
    jogador.pose = "";
    desenhar();
  }

  inicio.addEventListener("click", () => {
    clearInterval(turno);
    Object.assign(jogador, {x: 130, vida: 100, pose: ""});
    Object.assign(rival, {x: 350, vida: 100, pose: ""});
    proximaAcao = 0;
    estado.textContent = "Luta em andamento.";
    inicio.textContent = "Reiniciar luta";
    for (const botao of comandos) botao.disabled = false;
    turno = setInterval(responder, 680);
    desenhar();
  });
  for (const botao of comandos) {
    botao.disabled = true;
    botao.addEventListener("click", () => agir(botao.dataset.arena));
  }
  arena.addEventListener("keydown", evento => {
    const tecla = evento.key.length === 1 ? evento.key.toLowerCase() : evento.key;
    if (!Object.hasOwn(teclas, tecla) || evento.altKey || evento.ctrlKey || evento.metaKey) return;
    evento.preventDefault();
    agir(teclas[tecla]);
  });
  const abrir = () => { arena.showModal(); desenhar(); };
  // Easter egg privado: com os arquivos do KOF '98 em jogo/, o RF abre o emulador; sem eles, a Arena 55.
  logo.addEventListener("click", async () => {
    const jogo = await fetch("/api/jogo").then(r => r.json()).catch(() => null);
    // Com o Drive configurado, abre /jogo mesmo durante o download ou com erro, para mostrar o motivo.
    if (jogo?.disponivel || jogo?.drive) location.href = "/jogo";
    else abrir();
  });
  // Botão KOF: abre o endereço posto em data-link do #abrir-kof (web/index.html). Vazio, avisa onde configurar.
  const kof = document.getElementById("abrir-kof");
  kof?.addEventListener("click", () => {
    const link = kof.dataset.link?.trim();
    if (link) window.open(link, "_blank", "noopener");
    else alert("Link do KOF não configurado: preencha data-link do botão #abrir-kof em web/index.html.");
  });
  abrirCircuito.addEventListener("click", () => arena.close(), {capture: true});
  circuito.addEventListener("close", () => { abrir(); abrirCircuito.focus(); });
  arena.addEventListener("close", () => {
    if (turno !== null) parar("Luta encerrada. Inicie uma nova rodada.");
    if (!circuito.open) logo.focus();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden && turno !== null) parar("Luta encerrada ao sair da aba.");
  });
})();
