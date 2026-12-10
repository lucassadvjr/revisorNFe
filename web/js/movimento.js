(() => {
  const cabecalho = document.querySelector(".intro");
  if (!cabecalho) return;
  const movimentoReduzido = matchMedia("(prefers-reduced-motion: reduce)");
  let x = 0;
  let y = 0;
  let quadro = null;

  function desenhar() {
    quadro = null;
    if (movimentoReduzido.matches || !cabecalho.getClientRects().length) return;
    const rolagem = Math.min(190, Math.max(0, window.scrollY));
    cabecalho.style.setProperty("--luz-x", x * 18 + "px");
    cabecalho.style.setProperty("--luz-y", y * 14 + rolagem * .15 + "px");
    cabecalho.style.setProperty("--grade-x", x * -9 + "px");
    cabecalho.style.setProperty("--grade-y", y * -7 + rolagem * .06 + "px");
    cabecalho.style.setProperty("--cursor-x", 72 + x * 60 + "%");
    cabecalho.style.setProperty("--cursor-y", 44 + y * 66 + "%");
  }

  function agendar() {
    if (!movimentoReduzido.matches && quadro === null) quadro = requestAnimationFrame(desenhar);
  }

  cabecalho.addEventListener("pointermove", evento => {
    if (evento.pointerType !== "mouse" || movimentoReduzido.matches) return;
    const caixa = cabecalho.getBoundingClientRect();
    x = (evento.clientX - caixa.left) / caixa.width - .5;
    y = (evento.clientY - caixa.top) / caixa.height - .5;
    agendar();
  });
  cabecalho.addEventListener("pointerleave", () => {
    x = y = 0;
    agendar();
  });
  window.addEventListener("scroll", agendar, {passive: true});
  movimentoReduzido.addEventListener("change", () => {
    if (!movimentoReduzido.matches) {
      agendar();
      return;
    }
    if (quadro !== null) cancelAnimationFrame(quadro);
    quadro = null;
    x = y = 0;
    for (const propriedade of ["--luz-x", "--luz-y", "--grade-x", "--grade-y", "--cursor-x", "--cursor-y"]) {
      cabecalho.style.removeProperty(propriedade);
    }
  });
  agendar();
})();
