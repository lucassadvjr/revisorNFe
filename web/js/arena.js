// Arena 55: minijogo de luta original em pixel art, desenhado com fillRect no canvas.
// Personagens, golpes e cenário são criação própria do painel; nada aqui reproduz jogo existente.
// Isolado do app fiscal: tudo dentro desta IIFE, teclado só ouvido no <dialog> aberto e laço pausado ao fechar.
(() => {
  "use strict";
  const arena = document.getElementById("arena");
  const tela = document.getElementById("arena-tela");
  if (!arena || !tela) return;
  const pincel = tela.getContext("2d");
  const $ = id => document.getElementById(id);
  const inicio = $("arena-iniciar");
  const trocar = $("arena-trocar");
  const estado = $("arena-estado");
  const logo = $("abrir-arena");
  const circuito = $("circuito");
  const abrirCircuito = $("abrir-circuito");
  const grade = $("arena-selecao");
  const ficha = $("arena-ficha");
  const blocoSelecao = $("arena-selecao-bloco");
  const hud = $("arena-hud");
  const painelComandos = $("arena-comandos");
  const relogioTexto = $("arena-tempo");
  const barras = {
    vidaJogador: $("arena-vida-jogador"), vidaRival: $("arena-vida-rival"),
    superJogador: $("arena-super-jogador"), superRival: $("arena-super-rival"),
    nomeJogador: $("arena-nome-jogador"), nomeRival: $("arena-nome-rival"),
  };
  const comandos = [...arena.querySelectorAll("[data-arena]")];
  const movimentoReduzido = matchMedia("(prefers-reduced-motion: reduce)");
  const reduzido = () => movimentoReduzido.matches;
  const agora = () => performance.now();

  const L = 320, A = 180, CHAO = 160, ESC = 2, DURACAO = 60;
  const COR = {
    fundo: "#0B101B", sup: "#151D2B", sup2: "#202E40", ciano: "#73E8DC", ouro: "#FFCE69",
    perigo: "#FF91A3", ok: "#8CE4B2", info: "#BDB3FF", texto: "#EDF3FC", texto2: "#A8B7CA",
  };
  const FONTE = '"Cascadia Mono","SFMono-Regular",Consolas,"Liberation Mono",monospace';

  // Elenco original. vel/forca/defesa vão de 1 a 5; alcance em pixels da tela lógica (320×180), sprites em escala 2.
  const LUTADORES = [
    {
      id: "lume", nome: "Lume", genero: "a", titulo: "Mensageira de neon",
      descricao: "Corre pelos telhados entregando recados luminosos. Muito rápida, bate leve e aguenta pouco.",
      especial: "Prisma", especialTexto: "um losango de luz veloz",
      vel: 5, forca: 2, defesa: 2, alcance: 58,
      corpo: {larg: 5, perna: 14, tronco: 12, cab: 9, punho: 4},
      pal: {pele: "#F0C29A", roupa: "#73E8DC", sombra: "#3AA197", calca: "#2E4660", sapato: "#FFCE69",
        luva: "#FFCE69", luva2: "#C99A3E", cinto: "#FFCE69", olho: "#0B101B", cabelo: "#EDF3FC", acento: "#FFCE69"},
    },
    {
      id: "basalto", nome: "Basalto", genero: "o", titulo: "Muralha vulcânica",
      descricao: "Pedreiro de rocha com veios de lava. Lento para andar, mas cada soco racha o piso.",
      especial: "Abalo", especialTexto: "uma onda de pedra pelo chão",
      vel: 1, forca: 5, defesa: 4, alcance: 62,
      corpo: {larg: 9, perna: 12, tronco: 15, cab: 9, punho: 6},
      pal: {pele: "#97A2B5", roupa: "#76829A", sombra: "#4F5A6E", calca: "#5A3E4A", sapato: "#3A4658",
        luva: "#97A2B5", luva2: "#76829A", cinto: "#FF9A4D", olho: "#FFCE69", lava: "#FF9A4D", cabelo: "#4F5A6E"},
    },
    {
      id: "garoa", nome: "Garoa", genero: "a", titulo: "Guardiã do guarda-chuva",
      descricao: "Paciente como tarde nublada. Cutuca de longe com o guarda-chuva e o abre como escudo.",
      especial: "Chuvisco", especialTexto: "uma nuvem que despeja gotas",
      vel: 4, forca: 2, defesa: 4, alcance: 74,
      corpo: {larg: 6, perna: 14, tronco: 12, cab: 9, punho: 4},
      pal: {pele: "#D9A27E", roupa: "#BDB3FF", sombra: "#8478D6", calca: "#2E4660", sapato: "#73E8DC",
        luva: "#D9A27E", luva2: "#B07F60", cinto: "#8478D6", olho: "#0B101B", guarda: "#FFCE69", guarda2: "#FF91A3", cabo: "#EDF3FC"},
    },
    {
      id: "carimbo", nome: "Carimbo", genero: "o", titulo: "Autômato da repartição",
      descricao: "Robô de cartório que bate selos com força total. Bom de mão, mas a lataria amassa fácil.",
      especial: "Deferido", especialTexto: "um selo voador",
      vel: 3, forca: 4, defesa: 2, alcance: 60,
      corpo: {larg: 7, perna: 12, tronco: 12, cab: 11, punho: 5},
      pal: {pele: "#EDF3FC", roupa: "#A8B7CA", sombra: "#6F7F94", calca: "#3A4C66", sapato: "#FF91A3",
        luva: "#EDF3FC", luva2: "#A8B7CA", cinto: "#3A4C66", olho: "#73E8DC", carimbo: "#FF91A3", carimbo2: "#C96478",
        madeira: "#C98A55", gravata: "#FFCE69"},
    },
  ];

  // ---------- Pixel art procedural ----------
  // Cada sprite vira uma lista de retângulos [x, y, largura, altura, cor] olhando para a direita, pés em y = 0.
  function sprite(def, pose, q) {
    const r = [];
    const R = (x, y, w, h, c) => r.push([x, y, w, h, c]);
    const p = def.corpo;
    if (pose === "ko") {
      R(-22, -5, 3, 5, "sapato");
      R(-19, -4, 12, 4, "calca");
      R(-7, -7, 15, 7, "roupa");
      R(-5, -3, 10, 2, "cinto");
      R(8, -8, 9, 8, "pele");
      extras[def.id](R, {p, pose, q, dx: 0, dy: 0, ko: true});
      return r;
    }
    const mexe = !reduzido();
    let dy = 0, dx = 0;
    if ((pose === "parado" || pose === "selecao") && mexe && q % 2) dy = 1;
    if (pose === "defesa") dy = 2;
    if (pose === "atingido") dx = -2;
    if (pose === "preparo") dx = -1;
    const yQuadril = -p.perna + dy, yOmbro = yQuadril - p.tronco, yCab = yOmbro - p.cab;
    let perna1 = -p.larg + 1, perna2 = p.larg - 4;
    if (pose === "andando") { const s = q % 2 ? 2 : -2; perna1 -= s; perna2 += s; }
    if (pose === "golpe" || pose === "especial") { perna1 -= 2; perna2 += 3; }
    if (pose === "defesa") { perna1 -= 1; perna2 += 1; }
    const sx = p.larg - 2 + dx, sy = yOmbro + 1, pu = p.punho;
    // braço de trás (fica atrás do tronco)
    if (pose === "golpe" || pose === "especial") R(-p.larg - 1 + dx, sy + 1, 4, 3, "sombra");
    else if (pose === "atingido") R(-p.larg - 4 + dx, sy - 3, 4, 7, "sombra");
    else R(-p.larg - 1 + dx, sy + 1, 3, 8, "sombra");
    // pernas
    R(perna1, yQuadril, 4, -yQuadril - 2, "calca"); R(perna1 - 1, -2, 6, 2, "sapato");
    R(perna2, yQuadril, 4, -yQuadril - 2, "calca"); R(perna2, -2, 6, 2, "sapato");
    // tronco e cabeça
    R(-p.larg + dx, yOmbro, p.larg * 2, p.tronco, "roupa");
    R(-p.larg + dx, yOmbro + p.tronco - 3, p.larg * 2, 2, "cinto");
    R(-3 + dx, yCab, 8, p.cab, "pele");
    R(dx + 3, yCab + 3, 2, 2, "olho");
    // braço da frente
    if (pose === "golpe") {
      R(sx, sy + 1, 14, 3, "roupa"); R(sx + 14, sy, pu + 1, pu, "luva");
    } else if (pose === "preparo") {
      R(-p.larg - 2 + dx, sy + 1, 7, 3, "roupa"); R(-p.larg - 3 - pu + dx, sy, pu, pu, "luva");
    } else if (pose === "defesa") {
      R(sx, sy + 2, 4, 3, "roupa"); R(sx + 3, yCab + 2, 3, sy - yCab + 2, "roupa");
      R(sx + 2, yCab, pu, pu, "luva"); R(sx - 1, yCab + 4, 3, 6, "sombra");
    } else if (pose === "especial") {
      R(sx, sy, 10, 3, "roupa"); R(sx, sy + 4, 10, 3, "sombra"); R(sx + 10, sy - 1, 3, 9, "luva");
    } else if (pose === "atingido") {
      R(sx - 1, sy - 4, 3, 6, "roupa"); R(sx - 1, sy - 4 - pu, pu, pu, "luva");
    } else if (pose === "vitoria") {
      R(sx, yCab - 3, 3, sy - yCab + 5, "roupa"); R(sx - 1, yCab - 3 - pu, pu + 1, pu, "luva");
    } else {
      R(sx, sy + 1, 3, 5, "roupa"); R(sx + 1, sy + 4, 5, 3, "roupa"); R(sx + 4, sy - 1, pu, pu, "luva");
      R(dx + 1, sy + 4, pu - 1, pu - 1, "luva2");
    }
    extras[def.id](R, {p, pose, q, dx, dy, yQuadril, yOmbro, yCab, sx, sy, pu, mexe});
    return r;
  }

  const extras = {
    lume(R, k) {
      if (k.ko) { R(16, -9, 3, 6, "cabelo"); R(19, -6, 4, 2, "cabelo"); R(10, -6, 6, 2, "acento"); return; }
      const {dx, yCab, yOmbro, p, q, mexe} = k;
      R(dx - 4, yCab - 2, 10, 3, "cabelo"); R(dx - 5, yCab, 3, 4, "cabelo");
      const onda = mexe && q % 2 ? 1 : 0;
      R(dx - 9, yCab + 1 + onda, 5, 2, "cabelo"); R(dx - 13, yCab + 2 - onda, 4, 2, "cabelo");
      R(dx + 1, yCab + 3, 4, 2, "acento"); R(dx + 2, yCab + 6, 2, 1, "sombra");
      R(dx - 1, yOmbro + 1, 2, p.tronco - 4, "acento");
      R(dx - 7, yOmbro, 7, 2, "acento"); R(dx - 10, yOmbro + 1 - onda, 4, 2, "acento");
    },
    basalto(R, k) {
      if (k.ko) { R(-3, -6, 1, 4, "lava"); R(2, -6, 4, 1, "lava"); R(9, -8, 8, 2, "sombra"); return; }
      const {dx, yCab, yOmbro, p, pose, sx, sy} = k;
      R(-p.larg - 2 + dx, yOmbro - 2, 6, 5, "pele"); R(p.larg - 4 + dx, yOmbro - 2, 6, 5, "pele");
      R(dx - 4, yCab + 1, 10, p.cab - 1, "pele"); R(dx - 4, yCab, 10, 2, "sombra"); R(dx + 2, yCab + 3, 2, 2, "olho");
      R(dx - 1, yCab + p.cab - 3, 6, 1, "sombra");
      R(dx - 4, yOmbro + 4, 1, 5, "lava"); R(dx - 3, yOmbro + 8, 4, 1, "lava");
      R(dx + 3, yOmbro + 3, 1, 4, "lava"); R(dx + 4, yOmbro + 6, 2, 1, "lava");
      if (pose === "golpe") R(sx + 15, sy + 2, 4, 1, "lava");
    },
    garoa(R, k) {
      if (k.ko) { R(8, -10, 9, 3, "roupa"); R(-24, -2, 18, 2, "guarda"); return; }
      const {dx, yCab, yOmbro, yQuadril, p, pose, sx, sy} = k;
      R(dx - 4, yCab - 2, 10, 3, "roupa"); R(dx - 5, yCab, 3, p.cab + 1, "roupa");
      R(-p.larg - 1 + dx, yQuadril, p.larg * 2 + 2, 4, "roupa");
      R(dx, yOmbro + 2, 1, p.tronco - 5, "sombra");
      if (pose === "golpe") {
        R(sx + 12, sy + 1, 22, 2, "guarda"); R(sx + 12, sy, 6, 1, "guarda2"); R(sx + 34, sy + 1, 2, 2, "cabo");
      } else if (pose === "defesa") {
        const x = sx + 7, topo = yCab - 6;
        R(x, topo, 3, 28, "guarda"); R(x + 3, topo + 2, 2, 24, "guarda2"); R(x + 5, topo + 5, 2, 18, "guarda");
        R(x - 1, topo + 12, 2, 2, "cabo");
      } else if (pose === "especial" || pose === "vitoria") {
        const y = yCab - 12;
        R(dx - 9, y + 2, 20, 3, "guarda"); R(dx - 6, y, 14, 2, "guarda2"); R(dx - 1, y - 1, 4, 1, "cabo");
        R(dx + 1, y + 5, 1, 6, "cabo");
      } else if (pose !== "atingido") {
        R(sx + 6, sy - 10, 2, 20, "guarda"); R(sx + 5, sy + 9, 2, 2, "cabo"); R(sx + 6, sy - 11, 1, 1, "cabo");
      }
    },
    carimbo(R, k) {
      if (k.ko) { R(8, -10, 10, 10, "carimbo"); R(18, -7, 3, 4, "madeira"); R(21, -8, 3, 6, "madeira"); return; }
      const {dx, yCab, yOmbro, p, pose, sx, sy, pu} = k;
      R(dx - 5, yCab + 2, 13, p.cab - 2, "carimbo"); R(dx - 5, yCab + p.cab - 1, 13, 1, "carimbo2");
      R(dx, yCab - 1, 3, 3, "madeira"); R(dx - 2, yCab - 4, 7, 3, "madeira");
      R(dx + 3, yCab + 4, 2, 2, "olho"); R(dx + 6, yCab + 4, 1, 2, "olho");
      R(dx, yOmbro + 1, 2, 7, "gravata");
      if (pose === "golpe") { R(sx + 15 + pu, sy - 1, 3, pu + 2, "carimbo"); R(sx + 15 + pu + 3, sy + 1, 2, 2, "madeira"); }
    },
  };

  function desenharSprite(ctx, def, pose, q, x, y, dir, escala, branco) {
    const lista = sprite(def, pose, q);
    const cor = c => branco ? COR.texto : (def.pal[c] || c);
    const s = escala;
    ctx.fillStyle = "#05080F";
    for (const [rx, ry, w, h] of lista) {
      const px = dir > 0 ? rx : -(rx + w);
      ctx.fillRect(Math.round(x + (px - 1) * s), Math.round(y + (ry - 1) * s), (w + 2) * s, (h + 2) * s);
    }
    for (const [rx, ry, w, h, c] of lista) {
      const px = dir > 0 ? rx : -(rx + w);
      ctx.fillStyle = cor(c);
      ctx.fillRect(Math.round(x + px * s), Math.round(y + ry * s), w * s, h * s);
    }
  }

  // ---------- Cenário: telhado noturno com letreiro "55" (estático em canvas fora da tela) ----------
  const cenario = document.createElement("canvas");
  cenario.width = L; cenario.height = A;
  (function pintarCenario() {
    const c = cenario.getContext("2d");
    const ret = (cor, x, y, w, h) => { c.fillStyle = cor; c.fillRect(x, y, w, h); };
    ret(COR.sup2, 0, 0, L, A);
    const faixas = [COR.fundo, "#0F1624", COR.sup, "#1A2536", COR.sup2];
    faixas.forEach((cor, i) => ret(cor, 0, i * 24, L, 24));
    for (let i = 1; i < faixas.length; i++) {
      for (let x = (i % 2) * 2; x < L; x += 4) ret(faixas[i], x, i * 24 - 2, 2, 2);
    }
    let semente = 55;
    const sorte = () => (semente = (semente * 16807) % 2147483647) / 2147483647;
    for (let i = 0; i < 46; i++) ret(i % 5 ? "#4A5A70" : COR.texto2, Math.floor(sorte() * L), Math.floor(sorte() * 70), 1, 1);
    // lua quadrada com crateras (pixel art)
    ret("#E9C46A", 262, 18, 18, 18); ret("#E9C46A", 260, 21, 22, 12); ret("#E9C46A", 265, 16, 12, 22);
    ret(COR.ouro, 264, 18, 12, 6); ret("#C9A24E", 268, 26, 4, 3); ret("#C9A24E", 274, 30, 3, 2);
    // prédios distantes
    let x = 0;
    while (x < L) {
      const w = 18 + Math.floor(sorte() * 20), topo = 66 + Math.floor(sorte() * 34);
      ret("#131B29", x, topo, w - 2, 140 - topo);
      for (let jy = topo + 5; jy < 132; jy += 7) {
        for (let jx = x + 3; jx < x + w - 5; jx += 5) {
          const s = sorte();
          if (s > 0.78) ret(s > 0.93 ? "#4FA9A2" : "#B8924A", jx, jy, 2, 3);
        }
      }
      x += w;
    }
    // prédio do letreiro e prédio próximo
    ret("#1A2433", 196, 58, 64, 90); ret("#243248", 196, 58, 64, 3);
    ret("#1A2433", 20, 84, 46, 64);
    for (let jy = 92; jy < 140; jy += 8) for (let jx = 26; jx < 60; jx += 8) ret((jx + jy) % 3 ? "#2A3A52" : "#9C7D44", jx, jy, 3, 4);
    // caixa d'água e grade do telhado
    ret("#3A4C66", 34, 108, 26, 22); ret("#4B5F7D", 34, 108, 26, 3); ret("#2A3A52", 36, 130, 3, 14); ret("#2A3A52", 55, 130, 3, 14);
    ret("#2A3A52", 0, 134, L, 2);
    for (let px = 4; px < L; px += 14) ret("#2A3A52", px, 134, 2, CHAO - 134);
    ret("#2A3A52", 0, 144, L, 1);
    // piso
    ret(COR.sup2, 0, CHAO, L, A - CHAO);
    ret("#2E4660", 0, CHAO, L, 2);
    ret(COR.ciano, 0, CHAO, L, 1);
    for (let py = CHAO + 6, n = 0; py < A; py += 7, n++) {
      ret("#18222F", 0, py, L, 1);
      for (let px = (n % 2) * 12; px < L; px += 24) ret("#18222F", px, py - 6, 1, 6);
    }
  })();

  function letreiro(ctx, aceso) {
    const cor = aceso ? COR.perigo : "#5A3A48";
    const ret = (x, y, w, h) => ctx.fillRect(x, y, w, h);
    ctx.fillStyle = "#0B101B"; ret(206, 66, 44, 26);
    ctx.fillStyle = cor;
    for (const ox of [210, 230]) {
      ret(ox, 69, 12, 3); ret(ox, 69, 3, 9); ret(ox, 77, 12, 3); ret(ox + 9, 77, 3, 9); ret(ox, 85, 12, 3);
    }
    ctx.fillStyle = aceso ? COR.ciano : "#2A4A4A"; ret(206, 66, 44, 1); ret(206, 91, 44, 1);
  }

  // ---------- Estado do jogo ----------
  let fase = "selecao";           // selecao | luta | fim
  let escolhido = 0;               // índice em LUTADORES
  let jogador = null, rival = null;
  let projeteis = [], faiscas = [];
  let tempoRestante = DURACAO, segundoAnunciado = DURACAO;
  let tremorAte = 0, introAte = 0, nocauteEm = 0, fimEm = 0, iaPronta = 0, proximoPensamento = 0;
  let resultado = null;             // {vencedor, perdedor, tipo: "vitoria"|"derrota"|"empate"}
  let anim = 0;                     // contador de quadros de animação (troca a cada ~180 ms)
  let animAcumulado = 0;
  const segurando = {esquerda: false, direita: false};
  let segurandoDesde = 0, proximoPasso = 0;
  const avisos = new Set();

  const rivalDe = i => (i + 1) % LUTADORES.length;
  const novoLutador = (def, x, dir) => ({def, x, dir, vida: 100, energia: 0, estado: "parado", ate: Infinity, andar: 0, andouAte: 0, brancoAte: 0});
  const oponente = l => l === jogador ? rival : jogador;
  const livre = l => l.estado === "parado" || l.estado === "andando";
  const velocidade = l => 60 + l.def.vel * 20;
  const passoDe = l => 10 + l.def.vel * 3;
  const folga = (a, b) => (a.def.corpo.larg + b.def.corpo.larg) * ESC + 14;
  const artigo = def => def.genero === "a" ? "a" : "o";

  function anunciar(texto) { estado.textContent = texto; }

  function expirar(l, t) {
    if (l.ate > t) return;
    const era = l.estado;
    l.estado = "parado"; l.ate = Infinity;
    if (era === "preparo" && fase === "luta") resolverGolpe(l, t);
  }

  function por(l, novo, ms, t = agora()) { l.estado = novo; l.ate = ms === Infinity ? Infinity : t + ms; }

  function mover(l, dx) {
    const o = oponente(l);
    const lado = Math.sign(o.x - l.x) || 1;
    let nx = Math.max(14, Math.min(L - 14, l.x + dx));
    const gap = folga(l, o);
    if (Math.sign(dx) === lado && (Math.abs(o.x - nx) < gap || Math.sign(o.x - nx) !== lado)) nx = o.x - lado * gap;
    const andou = nx - l.x;
    l.x = nx;
    return andou;
  }

  function empurrar(alvo, atacante, forca) {
    const dir = Math.sign(alvo.x - atacante.x) || 1;
    const andou = Math.abs(mover(alvo, dir * forca));
    if (andou < forca) mover(atacante, -dir * (forca - andou));
  }

  function faisca(x, y, cor, bloqueio) {
    if (reduzido()) { faiscas.push({x, y, vx: 0, vy: 0, vida: 0.22, cor, estatica: true, bloqueio}); return; }
    const n = bloqueio ? 6 : 10;
    for (let i = 0; i < n; i++) {
      const ang = (i / n) * Math.PI * 2 + Math.random() * 0.4;
      const v = 50 + Math.random() * 70;
      faiscas.push({x, y, vx: Math.cos(ang) * v, vy: Math.sin(ang) * v - 20, vida: 0.25 + Math.random() * 0.2, cor});
    }
    faiscas.push({x, y, vx: 0, vy: 0, vida: 0.12, cor: COR.texto, estatica: true, bloqueio});
  }

  function aplicarDano(atacante, alvo, base, especial, t) {
    if (alvo.estado === "ko" || fase !== "luta") return;
    const contatoX = (atacante.x + alvo.x) / 2 + Math.sign(alvo.x - atacante.x) * 6;
    const contatoY = CHAO - (alvo.def.corpo.perna + alvo.def.corpo.tronco) * ESC + 6;
    if (alvo.estado === "defesa") {
      const lasca = Math.max(1, Math.round(base * (especial ? 0.3 : 0.15)));
      alvo.vida = Math.max(0, alvo.vida - lasca);
      alvo.energia = Math.min(100, alvo.energia + 9);
      atacante.energia = Math.min(100, atacante.energia + 4);
      empurrar(alvo, atacante, 4);
      faisca(contatoX, contatoY, COR.ciano, true);
    } else {
      const real = Math.max(1, Math.round(base * (1.15 - alvo.def.defesa * 0.08)));
      alvo.vida = Math.max(0, alvo.vida - real);
      atacante.energia = Math.min(100, atacante.energia + (especial ? 0 : 13));
      alvo.energia = Math.min(100, alvo.energia + 5);
      por(alvo, "atingido", 240, t);
      alvo.andar = 0;
      if (!reduzido()) { alvo.brancoAte = t + 80; tremorAte = t + (especial ? 260 : 140); }
      empurrar(alvo, atacante, especial ? 16 : 8);
      faisca(contatoX, contatoY, especial ? COR.perigo : COR.ouro, false);
    }
    sincronizarHud();
    avisarMarcos();
    if (alvo.vida <= 0) nocaute(alvo, t);
  }

  function resolverGolpe(l, t) {
    const o = oponente(l);
    por(l, "golpe", 400 - l.def.vel * 30, t);
    if (Math.abs(o.x - l.x) <= l.def.alcance) aplicarDano(l, o, 5 + l.def.forca * 2, false, t);
  }

  function especial(l, t) {
    if (l.energia < 100 || !livre(l)) return false;
    l.energia = 0;
    l.andar = 0;
    por(l, "especial", 420, t);
    const dir = Math.sign(oponente(l).x - l.x) || 1;
    const altura = l.def.id === "basalto" ? CHAO : CHAO - (l.def.corpo.perna + l.def.corpo.tronco) * ESC + 8;
    const vel = {lume: 300, basalto: 170, garoa: 200, carimbo: 240}[l.def.id];
    projeteis.push({dono: l, tipo: l.def.id, x: l.x + dir * 30, y: altura, vx: dir * vel, dano: 16 + l.def.forca * 3, vida: 0});
    sincronizarHud();
    return true;
  }

  function nocaute(alvo, t) {
    const vencedor = oponente(alvo);
    por(alvo, "ko", Infinity, t);
    alvo.andar = 0;
    vencedor.andar = 0;
    nocauteEm = t;
    fimEm = t + (reduzido() ? 700 : 1300);
    concluir(vencedor, alvo, vencedor === jogador ? "vitoria" : "derrota", "nocaute");
  }

  function concluir(vencedor, perdedor, tipo, como) {
    fase = "encerrando";
    resultado = {vencedor, perdedor, tipo};
    segurando.esquerda = segurando.direita = false;
    for (const b of comandos) b.disabled = true;
    const segundos = DURACAO - Math.ceil(tempoRestante);
    if (tipo === "empate") {
      anunciar(`Empate por tempo: ${jogador.def.nome} e ${rival.def.nome} terminaram com ${jogador.vida}% de vida.`);
    } else if (tipo === "vitoria") {
      anunciar(`Vitória! ${vencedor.def.nome} venceu ${perdedor.def.nome} por ${como} em ${segundos} s, com ${vencedor.vida}% de vida.`);
    } else {
      anunciar(`Derrota. ${vencedor.def.nome} venceu ${perdedor.def.nome} por ${como} em ${segundos} s. Tente de novo.`);
    }
  }

  function mostrarFim() {
    fase = "fim";
    arena.dataset.fase = "fim";
    inicio.textContent = "Lutar de novo";
    trocar.hidden = false;
  }

  function avisarMarcos() {
    for (const l of [jogador, rival]) {
      for (const marco of [50, 25]) {
        const chave = `${l.def.id}-${l === jogador ? "j" : "r"}-${marco}`;
        if (l.vida > 0 && l.vida <= marco && !avisos.has(chave)) {
          avisos.add(chave);
          anunciar(`${l === jogador ? "Você" : l.def.nome}: ${l.vida}% de vida.`);
        }
      }
    }
    if (jogador.energia >= 100 && !avisos.has("especial")) {
      avisos.add("especial");
      anunciar(`Especial pronto: aperte C para ${jogador.def.especial}.`);
    }
    if (jogador.energia < 100) avisos.delete("especial");
  }

  function sincronizarHud() {
    if (!jogador) return;
    barras.vidaJogador.value = jogador.vida;
    barras.vidaRival.value = rival.vida;
    barras.superJogador.value = Math.floor(jogador.energia);
    barras.superRival.value = Math.floor(rival.energia);
    barras.superJogador.classList.toggle("a55-cheio", jogador.energia >= 100);
    barras.superRival.classList.toggle("a55-cheio", rival.energia >= 100);
    relogioTexto.textContent = String(Math.max(0, Math.ceil(tempoRestante)));
  }

  // ---------- Fluxo de telas ----------
  function iniciarLuta() {
    const t = agora();
    const defJ = LUTADORES[escolhido], defR = LUTADORES[rivalDe(escolhido)];
    jogador = novoLutador(defJ, 70, 1);
    rival = novoLutador(defR, 250, -1);
    projeteis = []; faiscas = [];
    tempoRestante = DURACAO; segundoAnunciado = DURACAO;
    resultado = null; avisos.clear();
    introAte = t + (reduzido() ? 600 : 900);
    iaPronta = t + 1600;
    proximoPensamento = t + 200;
    segurando.esquerda = segurando.direita = false;
    const focoSaindo = blocoSelecao.contains(document.activeElement) || trocar === document.activeElement;
    fase = "luta";
    arena.dataset.fase = "luta";
    blocoSelecao.hidden = true;
    hud.hidden = false;
    painelComandos.hidden = false;
    trocar.hidden = true;
    for (const b of comandos) b.disabled = false;
    barras.nomeJogador.textContent = defJ.nome;
    barras.nomeRival.textContent = defR.nome;
    inicio.textContent = "Reiniciar luta";
    if (focoSaindo) inicio.focus();
    sincronizarHud();
    anunciar(`Luta iniciada: ${defJ.nome} contra ${defR.nome}. ${DURACAO} segundos no relógio.`);
    ligarLaco();
  }

  function voltarSelecao(anuncio = true) {
    fase = "selecao";
    arena.dataset.fase = "selecao";
    jogador = rival = null;
    projeteis = []; faiscas = [];
    blocoSelecao.hidden = false;
    hud.hidden = true;
    painelComandos.hidden = true;
    trocar.hidden = true;
    for (const b of comandos) b.disabled = true;
    inicio.textContent = "Iniciar luta";
    atualizarSelecao(false);
    if (anuncio) anunciarEscolha();
  }

  function anunciarEscolha() {
    const d = LUTADORES[escolhido];
    anunciar(`${d.nome} selecionad${artigo(d)}: velocidade ${d.vel}, força ${d.forca}, defesa ${d.defesa}. Rival: ${LUTADORES[rivalDe(escolhido)].nome}.`);
  }

  function escolher(i, focar) {
    escolhido = (i + LUTADORES.length) % LUTADORES.length;
    atualizarSelecao(focar);
    anunciarEscolha();
  }

  // ---------- Seleção: grade 2×2 acessível ----------
  const botoesSelecao = LUTADORES.map((def, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "a55-carta";
    b.setAttribute("role", "radio");
    b.dataset.lutador = def.id;
    const retrato = document.createElement("canvas");
    retrato.width = 32; retrato.height = 32;
    retrato.setAttribute("aria-hidden", "true");
    const ctx = retrato.getContext("2d");
    ctx.fillStyle = COR.sup2; ctx.fillRect(0, 0, 32, 32);
    desenharSprite(ctx, def, "parado", 0, 14, 26 + (def.corpo.perna + def.corpo.tronco) * 2 - def.corpo.cab, 1, 2, false);
    const nome = document.createElement("span");
    nome.className = "a55-carta-nome";
    nome.textContent = def.nome;
    const titulo = document.createElement("span");
    titulo.className = "a55-carta-titulo";
    titulo.textContent = def.titulo;
    b.append(retrato, nome, titulo);
    b.addEventListener("click", () => escolher(i, false));
    grade.append(b);
    return b;
  });

  function atualizarSelecao(focar) {
    botoesSelecao.forEach((b, i) => {
      b.setAttribute("aria-checked", String(i === escolhido));
      b.tabIndex = i === escolhido ? 0 : -1;
    });
    if (focar) botoesSelecao[escolhido].focus();
    const d = LUTADORES[escolhido];
    ficha.replaceChildren();
    const h = document.createElement("h3");
    h.textContent = `${d.nome} · ${d.titulo}`;
    const p = document.createElement("p");
    p.textContent = d.descricao;
    const esp = document.createElement("p");
    esp.className = "a55-especial";
    esp.textContent = `Especial (C): ${d.especial} — ${d.especialTexto}.`;
    const dl = document.createElement("dl");
    for (const [rotulo, valor] of [["Velocidade", d.vel], ["Força", d.forca], ["Defesa", d.defesa]]) {
      const dt = document.createElement("dt"); dt.textContent = rotulo;
      const dd = document.createElement("dd");
      const blocos = document.createElement("span");
      blocos.className = "a55-blocos";
      blocos.setAttribute("aria-hidden", "true");
      for (let n = 1; n <= 5; n++) {
        const s = document.createElement("span");
        if (n <= valor) s.className = "a55-on";
        blocos.append(s);
      }
      const txt = document.createElement("span");
      txt.className = "a55-valor";
      txt.textContent = `${valor}/5`;
      dd.append(blocos, txt);
      dl.append(dt, dd);
    }
    ficha.append(h, p, esp, dl);
  }

  // ---------- IA do rival ----------
  function pensar(t) {
    const ia = rival, j = jogador;
    if (!livre(ia) || ia.estado === "ko") return;
    const d = Math.abs(j.x - ia.x);
    const sentido = Math.sign(j.x - ia.x) || -1;
    const reflexo = 0.3 + ia.def.defesa * 0.08;
    const ameaca = projeteis.find(p => p.dono === j && Math.abs(p.x - ia.x) < 80);
    if (ameaca && Math.random() < reflexo + 0.15) { ia.andar = 0; por(ia, "defesa", 450, t); proximoPensamento = t + 380; return; }
    if ((j.estado === "golpe" || j.estado === "preparo") && d < j.def.alcance + 8 && Math.random() < reflexo) {
      ia.andar = 0; por(ia, "defesa", 380, t); proximoPensamento = t + 320; return;
    }
    if (t < iaPronta) { ia.andar = d > ia.def.alcance - 6 ? sentido : 0; proximoPensamento = t + 180; return; }
    if (ia.energia >= 100 && (d > 70 || Math.random() < 0.35)) { especial(ia, t); proximoPensamento = t + 650; return; }
    if (d > ia.def.alcance - 2) {
      ia.andar = Math.random() < 0.85 ? sentido : 0;
      proximoPensamento = t + 160 + Math.random() * 220;
      return;
    }
    ia.andar = 0;
    const r = Math.random();
    if (r < 0.55) por(ia, "preparo", 170, t);
    else if (r < 0.75) por(ia, "defesa", 360, t);
    else ia.andar = -sentido;
    proximoPensamento = t + 420 + Math.random() * 420 - ia.def.vel * 25;
  }

  // ---------- Simulação ----------
  function atualizar(dt, t) {
    animAcumulado += dt;
    if (animAcumulado >= 0.18) { animAcumulado = 0; anim++; }
    if (fase === "luta" || fase === "encerrando") {
      expirar(jogador, t); expirar(rival, t);
    }
    if (fase === "luta") {
      tempoRestante = Math.max(0, tempoRestante - dt);
      const s = Math.ceil(tempoRestante);
      if (s !== segundoAnunciado) {
        segundoAnunciado = s;
        relogioTexto.textContent = String(s);
        if (s === 10) anunciar("Faltam 10 segundos.");
      }
      // jogador: andar contínuo depois de segurar a tecla um instante
      const dir = (segurando.direita ? 1 : 0) - (segurando.esquerda ? 1 : 0);
      jogador.andar = dir && t - segurandoDesde > 140 ? dir : 0;
      if (t >= proximoPensamento) pensar(t);
      for (const l of [jogador, rival]) {
        if (l.andar && livre(l)) {
          const andou = mover(l, l.andar * velocidade(l) * dt);
          l.estado = andou ? "andando" : "parado";
        } else if (l.estado === "andando") l.estado = "parado";
        if (l.estado === "andando") l.andouAte = t + 60;
      }
      for (const p of projeteis) {
        p.x += p.vx * dt; p.vida += dt;
        const alvo = oponente(p.dono);
        if (!p.fim && Math.abs(p.x - alvo.x) < alvo.def.corpo.larg * ESC + 4) { p.fim = true; aplicarDano(p.dono, alvo, p.dano, true, t); }
        if (p.x < -20 || p.x > L + 20) p.fim = true;
      }
      for (const a of projeteis) for (const b of projeteis) {
        if (a !== b && a.dono !== b.dono && !a.fim && !b.fim && Math.abs(a.x - b.x) < 16) {
          a.fim = b.fim = true; faisca((a.x + b.x) / 2, a.y, COR.info, true);
        }
      }
      projeteis = projeteis.filter(p => !p.fim);
      if (fase === "luta") {
        if (tempoRestante <= 0) {
          fimEm = t + 900;
          nocauteEm = t;
          if (jogador.vida === rival.vida) concluir(jogador, rival, "empate", "tempo");
          else if (jogador.vida > rival.vida) { por(rival, "ko", Infinity, t); concluir(jogador, rival, "vitoria", "tempo"); }
          else { por(jogador, "ko", Infinity, t); concluir(rival, jogador, "derrota", "tempo"); }
        }
      }
    }
    if (fase === "encerrando") {
      projeteis = [];
      if (resultado.tipo !== "empate" && t > nocauteEm + 500 && resultado.vencedor.estado !== "vitoria") por(resultado.vencedor, "vitoria", Infinity, t);
      if (t >= fimEm) mostrarFim();
    }
    for (const f of faiscas) {
      f.vida -= dt;
      if (!f.estatica) { f.x += f.vx * dt; f.y += f.vy * dt; f.vy += 260 * dt; }
    }
    faiscas = faiscas.filter(f => f.vida > 0);
  }

  // ---------- Desenho ----------
  function texto(str, x, y, tamanho, cor, alinhamento = "center") {
    pincel.font = `bold ${tamanho}px ${FONTE}`;
    pincel.textAlign = alinhamento;
    pincel.textBaseline = "middle";
    pincel.fillStyle = "#05080F";
    pincel.fillText(str, x + 2, y + 2);
    pincel.fillStyle = cor;
    pincel.fillText(str, x, y);
  }

  function poseDe(l, t) {
    if (l.estado === "andando" || (l.estado === "parado" && t < l.andouAte)) return "andando";
    return l.estado;
  }

  function desenharProjetil(p) {
    const ctx = pincel, x = Math.round(p.x), y = Math.round(p.y), d = Math.sign(p.vx);
    const q = reduzido() ? 0 : anim % 2;
    const r = (cor, rx, ry, w, h) => { ctx.fillStyle = cor; ctx.fillRect(x + (d > 0 ? rx : -rx - w) * ESC, y + ry * ESC, w * ESC, h * ESC); };
    if (p.tipo === "lume") {
      r(COR.ciano, -14, -1, 8, 2); r("#3AA197", -20, -1, 5, 2);
      r(COR.ciano, -4, -6, 8, 12); r(COR.ciano, -7, -3, 14, 6); r(COR.texto, -2, -3, 4, 6); r(COR.ouro, 4 + q, -1, 4, 2);
    } else if (p.tipo === "basalto") {
      for (let i = 0; i < 4; i++) { const h = 4 + ((i + q) % 3) * 3; r(i % 2 ? "#76829A" : "#97A2B5", -i * 7, -h, 6, h); }
      r("#FF9A4D", -24, -1, 30, 1); r(COR.ouro, 2, -10 - q, 2, 2);
    } else if (p.tipo === "garoa") {
      r(COR.info, -9, -10, 18, 6); r(COR.info, -6, -13, 10, 3); r("#8478D6", -9, -5, 18, 1);
      for (let i = 0; i < 4; i++) r(COR.ciano, -7 + i * 5, -2 + ((i + q) % 2) * 3, 1, 3);
    } else {
      r(COR.perigo, -7, -7, 14, 14); r("#05080F", -5, -5, 10, 10); r(COR.perigo, -4, -4, 8, 8);
      r("#05080F", -2, -2, 1, 4); r("#05080F", 1, -2, 1, 4); r("#05080F", -2, -2, 4, 1); r("#05080F", -2, 1, 4, 1);
      r(COR.ouro, -12 - q * 2, -1, 4, 2);
    }
  }

  function desenharFaiscas() {
    for (const f of faiscas) {
      pincel.fillStyle = f.cor;
      if (f.estatica) {
        const s = f.bloqueio ? 4 : 6;
        pincel.fillRect(f.x - s, f.y - 1, s * 2, 2);
        pincel.fillRect(f.x - 1, f.y - s, 2, s * 2);
        if (!f.bloqueio) { pincel.fillRect(f.x - 3, f.y - 3, 2, 2); pincel.fillRect(f.x + 1, f.y + 1, 2, 2); pincel.fillRect(f.x + 1, f.y - 3, 2, 2); pincel.fillRect(f.x - 3, f.y + 1, 2, 2); }
      } else {
        pincel.fillRect(Math.round(f.x), Math.round(f.y), 2, 2);
      }
    }
  }

  function desenharLutador(l, t) {
    const pose = poseDe(l, t);
    pincel.fillStyle = "#121A27";
    const w = (l.def.corpo.larg * 2 + 10) * ESC;
    pincel.fillRect(Math.round(l.x - w / 2), CHAO + 1, w, 4);
    desenharSprite(pincel, l.def, pose, anim, Math.round(l.x), CHAO, Math.sign(oponente(l).x - l.x) || l.dir, ESC, t < l.brancoAte);
    if (pose === "golpe" && !reduzido() && t < l.ate - 200) {
      const d = Math.sign(oponente(l).x - l.x) || 1;
      pincel.fillStyle = COR.texto;
      const y = CHAO - (l.def.corpo.perna + l.def.corpo.tronco) * ESC;
      pincel.fillRect(Math.round(l.x + d * (l.def.corpo.larg * ESC + 10)) - (d < 0 ? 20 : 0), y + 14, 20, 2);
      pincel.fillRect(Math.round(l.x + d * (l.def.corpo.larg * ESC + 14)) - (d < 0 ? 14 : 0), y + 20, 14, 2);
    }
  }

  function desenharSelecao(t) {
    pincel.drawImage(cenario, 0, 0);
    pincel.fillStyle = "rgba(11,16,27,.7)";
    pincel.fillRect(0, 0, L, A);
    const dj = LUTADORES[escolhido], dr = LUTADORES[rivalDe(escolhido)];
    texto("ESCOLHA SEU LUTADOR", L / 2, 16, 12, COR.ouro);
    pincel.fillStyle = COR.sup2; pincel.fillRect(24, 152, 120, 6); pincel.fillRect(176, 152, 120, 6);
    pincel.fillStyle = COR.ciano; pincel.fillRect(24, 152, 120, 1);
    pincel.fillStyle = COR.perigo; pincel.fillRect(176, 152, 120, 1);
    desenharSprite(pincel, dj, "selecao", anim, 84, 152, 1, 3, false);
    desenharSprite(pincel, dr, "parado", anim + 1, 236, 152, -1, 3, false);
    texto("VS", L / 2, 96, 22, COR.ouro);
    texto(dj.nome.toUpperCase(), 84, 168, 11, COR.ciano);
    texto(`${dr.nome.toUpperCase()} · CPU`, 236, 168, 11, COR.perigo);
  }

  function desenharLuta(t) {
    pincel.save();
    if (!reduzido() && t < tremorAte) pincel.translate(Math.round(Math.random() * 4 - 2), Math.round(Math.random() * 2 - 1));
    pincel.drawImage(cenario, 0, 0);
    letreiro(pincel, reduzido() || Math.floor(t / 700) % 7 !== 0);
    const ordem = rival.estado === "golpe" || rival.estado === "especial" ? [jogador, rival] : [rival, jogador];
    for (const l of ordem) desenharLutador(l, t);
    for (const p of projeteis) desenharProjetil(p);
    desenharFaiscas();
    pincel.restore();
    // energia cheia: brilho no chão do lutador
    for (const l of [jogador, rival]) {
      if (l.energia >= 100 && l.estado !== "ko") {
        pincel.fillStyle = l === jogador ? COR.ciano : COR.perigo;
        const piscar = reduzido() || anim % 2;
        if (piscar) pincel.fillRect(Math.round(l.x) - 16, CHAO + 7, 32, 2);
      }
    }
    if (fase === "luta" && t < introAte) {
      pincel.fillStyle = "rgba(11,16,27,.6)"; pincel.fillRect(0, 18, L, 40);
      texto(t < introAte - 400 ? `${jogador.def.nome.toUpperCase()} × ${rival.def.nome.toUpperCase()}` : "LUTE!", L / 2, 38, t < introAte - 400 ? 14 : 24, COR.ouro);
    }
    if (fase === "encerrando" && resultado) {
      pincel.fillStyle = "rgba(11,16,27,.6)"; pincel.fillRect(0, 18, L, 40);
      const rotulo = resultado.tipo === "empate" ? "TEMPO!" : tempoRestante <= 0 ? "TEMPO!" : "NOCAUTE!";
      texto(rotulo, L / 2, 38, 24, resultado.tipo === "derrota" ? COR.perigo : COR.ouro);
    }
  }

  function desenharFim(t) {
    pincel.drawImage(cenario, 0, 0);
    letreiro(pincel, true);
    const {vencedor, perdedor, tipo} = resultado;
    // Quadro final centralizado: vencedor de pé à esquerda, perdedor à direita.
    const xs = [vencedor.x, perdedor.x];
    vencedor.x = 120; perdedor.x = 214;
    for (const l of [perdedor, vencedor]) desenharLutador(l, t);
    [vencedor.x, perdedor.x] = xs;
    pincel.fillStyle = "rgba(11,16,27,.78)";
    pincel.fillRect(0, 14, L, 60);
    const cor = tipo === "vitoria" ? COR.ouro : tipo === "derrota" ? COR.perigo : COR.info;
    pincel.fillStyle = cor;
    pincel.fillRect(0, 14, L, 2); pincel.fillRect(0, 72, L, 2);
    if (tipo === "vitoria" && !reduzido()) {
      for (let i = 0; i < 18; i++) {
        pincel.fillStyle = [COR.ciano, COR.ouro, COR.perigo, COR.ok][i % 4];
        pincel.fillRect((i * 53 + anim * 7) % L, 18 + ((i * 29 + anim * 5) % 52), 2, 2);
      }
    }
    const titulo = tipo === "vitoria" ? "VITÓRIA!" : tipo === "derrota" ? "DERROTA" : "EMPATE";
    texto(titulo, L / 2, 34, 26, cor);
    const sub = tipo === "empate" ? "NINGUÉM CEDEU NO TELHADO" : `${vencedor.def.nome.toUpperCase()} VENCE ${perdedor.def.nome.toUpperCase()}`;
    texto(sub, L / 2, 54, 10, COR.texto);
    texto(tipo === "derrota" ? "ENTER: LUTAR DE NOVO" : "ENTER: NOVA LUTA", L / 2, 65, 8, COR.texto2);
  }

  function desenhar() {
    const t = agora();
    pincel.imageSmoothingEnabled = false;
    if (fase === "selecao") desenharSelecao(t);
    else if (fase === "fim") desenharFim(t);
    else desenharLuta(t);
  }

  // ---------- Laço (só roda com o diálogo aberto e a aba visível) ----------
  let quadroId = 0, anterior = 0;
  function quadro() {
    quadroId = 0;
    if (!arena.open || document.hidden) return;
    const t = agora();
    const dt = anterior ? Math.min((t - anterior) / 1000, 0.05) : 0;
    anterior = t;
    atualizar(dt, t);
    desenhar();
    quadroId = requestAnimationFrame(quadro);
  }
  function ligarLaco() {
    if (quadroId || !arena.open || document.hidden) return;
    anterior = 0;
    quadroId = requestAnimationFrame(quadro);
  }
  function desligarLaco() {
    if (quadroId) cancelAnimationFrame(quadroId);
    quadroId = 0;
  }

  // ---------- Ações do jogador ----------
  function passo(sentido, t) {
    if (fase !== "luta") return;
    expirar(jogador, t);
    if (!livre(jogador) || t < proximoPasso) return;
    proximoPasso = t + 80;
    mover(jogador, sentido * passoDe(jogador));
    jogador.andouAte = t + 160;
  }

  function agir(acao, t = agora()) {
    if (fase !== "luta" || !jogador) return;
    expirar(jogador, t);
    expirar(rival, t);
    if (acao === "golpe") {
      if (livre(jogador)) { jogador.andar = 0; resolverGolpe(jogador, t); }
    } else if (acao === "especial") {
      if (!especial(jogador, t) && jogador.energia < 100) anunciar(`Energia em ${Math.floor(jogador.energia)}%: acerte ou defenda golpes para encher.`);
    } else if (acao === "defesa") {
      if (livre(jogador)) { jogador.andar = 0; por(jogador, "defesa", Infinity, t); }
    } else if (acao === "esquerda" || acao === "direita") {
      passo(acao === "esquerda" ? -1 : 1, t);
    }
    desenhar();
  }

  function soltarDefesa() {
    if (jogador && jogador.estado === "defesa") { jogador.estado = "parado"; jogador.ate = Infinity; }
  }

  const TECLAS = {ArrowLeft: "esquerda", ArrowRight: "direita", z: "golpe", x: "defesa", c: "especial"};

  arena.addEventListener("keydown", evento => {
    if (evento.altKey || evento.ctrlKey || evento.metaKey) return;
    const tecla = evento.key.length === 1 ? evento.key.toLowerCase() : evento.key;
    if (fase === "selecao") {
      const mapa = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -2, ArrowDown: 2};
      if (Object.hasOwn(mapa, tecla)) {
        evento.preventDefault(); evento.stopPropagation();
        const focarGrade = grade.contains(document.activeElement);
        let i = escolhido + mapa[tecla];
        if (Math.abs(mapa[tecla]) === 1 && Math.floor(i / 2) !== Math.floor(escolhido / 2)) i = escolhido - mapa[tecla];
        if (i < 0 || i >= LUTADORES.length) i = (i + LUTADORES.length) % LUTADORES.length;
        escolher(i, focarGrade);
        return;
      }
      if (tecla === "Enter" && (grade.contains(evento.target) || evento.target === arena || evento.target === tela)) {
        evento.preventDefault(); evento.stopPropagation();
        iniciarLuta();
      }
      return;
    }
    if (fase === "fim" && tecla === "Enter" && !(evento.target instanceof HTMLButtonElement)) {
      evento.preventDefault(); iniciarLuta(); return;
    }
    if (!Object.hasOwn(TECLAS, tecla)) return;
    evento.preventDefault(); evento.stopPropagation();
    const acao = TECLAS[tecla];
    if (acao === "esquerda" || acao === "direita") {
      if (!segurando[acao]) { segurando[acao] = true; segurandoDesde = agora(); }
      if (!evento.repeat) agir(acao);
      return;
    }
    if (evento.repeat) return;
    agir(acao);
  });

  arena.addEventListener("keyup", evento => {
    const tecla = evento.key.length === 1 ? evento.key.toLowerCase() : evento.key;
    if (!Object.hasOwn(TECLAS, tecla)) return;
    evento.stopPropagation();
    const acao = TECLAS[tecla];
    if (acao === "esquerda" || acao === "direita") segurando[acao] = false;
    if (acao === "defesa") soltarDefesa();
  });

  // Botões de toque: setas e defesa valem enquanto pressionados; o clique por teclado dá um toque só.
  for (const botao of comandos) {
    botao.disabled = true;
    const acao = botao.dataset.arena;
    const continuo = acao === "esquerda" || acao === "direita" || acao === "defesa";
    if (continuo) {
      botao.addEventListener("pointerdown", e => {
        if (botao.disabled) return;
        botao.setPointerCapture?.(e.pointerId);
        if (acao === "defesa") agir("defesa");
        else { segurando[acao] = true; segurandoDesde = agora(); agir(acao); }
      });
      const soltar = () => { if (acao === "defesa") soltarDefesa(); else segurando[acao] = false; };
      for (const tipo of ["pointerup", "pointercancel", "lostpointercapture"]) botao.addEventListener(tipo, soltar);
      botao.addEventListener("click", e => {
        if (e.detail !== 0) return;
        agir(acao);
        if (acao === "defesa") setTimeout(soltarDefesa, 450);
      });
    } else {
      botao.addEventListener("click", () => agir(acao));
    }
    botao.addEventListener("contextmenu", e => e.preventDefault());
  }

  inicio.addEventListener("click", iniciarLuta);
  trocar.addEventListener("click", () => { voltarSelecao(); botoesSelecao[escolhido].focus(); });

  // ---------- Abertura, CSS sob demanda e convivência com o restante do painel ----------
  // A folha entra uma única vez; até carregar, o diálogo fica transparente (mas já focável) para não piscar sem estilo.
  let folha = null, folhaPronta = false;
  function carregarEstilo() {
    if (folha) return folha;
    folha = new Promise(resolver => {
      const link = document.createElement("link");
      link.rel = "stylesheet";
      link.href = "/arena.css";
      const pronto = () => { folhaPronta = true; arena.style.removeProperty("opacity"); resolver(); };
      link.addEventListener("load", pronto, {once: true});
      link.addEventListener("error", pronto, {once: true});
      setTimeout(pronto, 1500);
      document.head.append(link);
    });
    return folha;
  }

  function abrir() {
    carregarEstilo();
    if (!folhaPronta) arena.style.opacity = "0";
    if (!arena.open) arena.showModal();
    if (fase !== "selecao") voltarSelecao(false);
    anunciarEscolha();
    desenhar();
    ligarLaco();
  }

  // Easter egg privado: com os arquivos do emulador em jogo/, o RF abre /jogo; sem eles, a Arena 55.
  logo.addEventListener("click", async () => {
    carregarEstilo();
    const jogo = await fetch("/api/jogo").then(r => r.json()).catch(() => null);
    // Com o Drive configurado, abre /jogo mesmo durante o download ou com erro, para mostrar o motivo.
    if (jogo?.disponivel || jogo?.drive) location.href = "/jogo";
    else abrir();
  });
  // Botão do cabeçalho #abrir-kof: abre o endereço posto em data-link (web/index.html). Vazio, avisa onde configurar.
  const linkExterno = $("abrir-kof");
  linkExterno?.addEventListener("click", () => {
    const link = linkExterno.dataset.link?.trim();
    if (link) window.open(link, "_blank", "noopener");
    else alert("Link não configurado: preencha data-link do botão #abrir-kof em web/index.html.");
  });
  abrirCircuito.addEventListener("click", () => arena.close(), {capture: true});
  circuito?.addEventListener("close", () => { abrir(); abrirCircuito.focus(); });
  arena.addEventListener("close", () => {
    desligarLaco();
    segurando.esquerda = segurando.direita = false;
    soltarDefesa();
    if (fase !== "selecao") voltarSelecao(false);
    if (!circuito?.open) logo.focus();
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) {
      desligarLaco();
      segurando.esquerda = segurando.direita = false;
      if (fase === "luta") anunciar("Luta pausada enquanto a aba está oculta.");
    } else if (arena.open) {
      if (fase === "luta") anunciar("Luta retomada.");
      ligarLaco();
    }
  });
  window.addEventListener("blur", () => { segurando.esquerda = segurando.direita = false; soltarDefesa(); });

  voltarSelecao(false);
  desenhar();
})();
