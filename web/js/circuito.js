(() => {
  const painel = document.getElementById("circuito");
  const tela = document.getElementById("nave-tela");
  if (!tela) return;
  const ctx = tela.getContext("2d");
  const acao = document.getElementById("nave-acao");
  const estado = document.getElementById("circuito-estado");
  const centro = pista => 50 + pista * 100;
  let pista = 1, pontos = 0, rochas = [], tempo = 0, anterior = 0, quadro = 0;
  let modo = "pronto";

  function desenhar() {
    ctx.fillStyle = "#081924";
    ctx.fillRect(0, 0, 300, 280);
    for (let i = 0; i < 45; i++) {
      ctx.fillStyle = i % 3 ? "#507a90" : "#a4e4df";
      ctx.fillRect((i * 137) % 300, (i * 79 + tempo * (18 + i % 17)) % 280, 2, 2);
    }
    ctx.strokeStyle = "#21404e";
    ctx.setLineDash([3, 9]);
    for (const x of [100, 200]) {
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, 280); ctx.stroke();
    }
    ctx.setLineDash([]);
    for (const rocha of rochas) {
      ctx.save(); ctx.translate(centro(rocha.pista), rocha.y); ctx.rotate(tempo * .6);
      ctx.fillStyle = "#c08165"; ctx.strokeStyle = "#ffcca0";
      ctx.beginPath();
      for (let i = 0; i < 8; i++) {
        const angulo = i * Math.PI / 4;
        const raio = i % 2 ? 12 : 16;
        ctx.lineTo(Math.cos(angulo) * raio, Math.sin(angulo) * raio);
      }
      ctx.closePath(); ctx.fill(); ctx.stroke();
      ctx.fillStyle = "#815448"; ctx.fillRect(-6, -4, 6, 5); ctx.restore();
    }
    ctx.save(); ctx.translate(centro(pista), 240);
    ctx.fillStyle = "#ffbe73"; ctx.fillRect(-3, 9, 6, 10);
    ctx.fillStyle = "#80e8db"; ctx.beginPath();
    ctx.moveTo(0,-14); ctx.lineTo(14,12); ctx.lineTo(0,6); ctx.lineTo(-14,12);
    ctx.closePath(); ctx.fill(); ctx.fillStyle = "#123b53"; ctx.fillRect(-2,-3,4,8); ctx.restore();
  }

  function atualizarInterface() {
    const nomes = {pronto:"Pronto para decolar", voo:"Em voo", pausa:"Pausado", fim:"Fim de jogo"};
    const acoes = {pronto:"Decolar", voo:"Pausar", pausa:"Continuar", fim:"Jogar novamente"};
    estado.textContent = nomes[modo] + " · Desvios: " + pontos;
    acao.textContent = acoes[modo];
  }

  function animar(agora) {
    if (modo !== "voo") return;
    const dt = anterior ? Math.min((agora - anterior) / 1000, .05) : 0;
    anterior = agora; tempo += dt;
    if (!rochas.length || rochas[rochas.length - 1].y > 115) {
      rochas.push({pista: Math.floor(Math.random() * 3), y: -18});
    }
    for (const rocha of rochas) {
      rocha.y += dt * Math.min(220, 95 + pontos * 5);
      if (rocha.pista === pista && Math.abs(rocha.y - 240) < 23) modo = "fim";
    }
    if (rochas[0].y > 297) { rochas.shift(); pontos++; atualizarInterface(); }
    desenhar();
    if (modo === "voo") quadro = requestAnimationFrame(animar);
    else atualizarInterface();
  }

  function pausar() {
    if (modo !== "voo") return;
    cancelAnimationFrame(quadro); modo = "pausa"; atualizarInterface();
  }

  function mover(delta) {
    if (modo !== "voo") return;
    pista = Math.max(0, Math.min(2, pista + delta)); desenhar();
  }

  acao.addEventListener("click", () => {
    if (modo === "voo") return pausar();
    if (modo !== "pausa") { pontos = 0; pista = 1; rochas = []; tempo = 0; }
    modo = "voo"; anterior = 0; atualizarInterface(); quadro = requestAnimationFrame(animar);
  });
  painel.addEventListener("keydown", e => {
    if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
    e.preventDefault(); if (!e.repeat) mover(e.key === "ArrowLeft" ? -1 : 1);
  });
  document.getElementById("nave-esquerda").onclick = () => mover(-1);
  document.getElementById("nave-direita").onclick = () => mover(1);
  painel.addEventListener("close", pausar);
  document.addEventListener("visibilitychange", () => { if (document.hidden) pausar(); });
  document.getElementById("abrir-circuito").onclick = () => painel.showModal();
  atualizarInterface(); desenhar();
})();

(() => {
  const grade = document.getElementById("circuito-grade");
  if (!grade) return;
  const painel = document.getElementById("circuito");
  const gatilho = document.getElementById("abrir-circuito");
  const acao = document.getElementById("circuito-reiniciar");
  const estado = document.getElementById("circuito-estado");
  const fases = [[1, 5], [2, 4, 9], [1, 3, 6, 8]];
  const ligados = Array(9).fill(false);
  let fase = 0;
  let jogadas = 0;

  function inverter(indice) {
    const linha = Math.floor(indice / 3);
    const coluna = indice % 3;
    for (let vizinho = 0; vizinho < ligados.length; vizinho++) {
      const distancia = Math.abs(linha - Math.floor(vizinho / 3)) + Math.abs(coluna - vizinho % 3);
      if (distancia <= 1) ligados[vizinho] = !ligados[vizinho];
    }
  }

  const concluida = () => !ligados.some(Boolean);

  function atualizar() {
    const resolvida = concluida();
    for (const [indice, botao] of Array.from(grade.children).entries()) {
      botao.setAttribute("aria-pressed", String(ligados[indice]));
      botao.setAttribute("aria-disabled", String(resolvida));
    }
    estado.textContent = `Fase ${fase + 1}/${fases.length} · Jogadas: ${jogadas}${resolvida ? " · Circuito apagado" : ""}`;
    acao.textContent = !resolvida ? "Reiniciar fase" : fase + 1 < fases.length ? "Próxima fase" : "Jogar novamente";
  }

  function reiniciar() {
    ligados.fill(false);
    for (const no of fases[fase]) inverter(no - 1);
    jogadas = 0;
    atualizar();
  }

  for (let indice = 0; indice < ligados.length; indice++) {
    const botao = document.createElement("button");
    botao.type = "button";
    botao.textContent = String(indice + 1);
    botao.setAttribute("aria-label", `Nó ${indice + 1}`);
    botao.addEventListener("click", () => {
      if (concluida()) return;
      inverter(indice);
      jogadas++;
      atualizar();
    });
    grade.append(botao);
  }

  acao.addEventListener("click", () => {
    if (concluida()) fase = (fase + 1) % fases.length;
    reiniciar();
  });
  gatilho.addEventListener("click", () => painel.showModal());
  reiniciar();
})();
