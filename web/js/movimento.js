(() => {
  const cabecalho = document.querySelector(".intro");
  if (!cabecalho) return;
  const movimentoReduzido = matchMedia("(prefers-reduced-motion: reduce)");
  const ponteiroPreciso = matchMedia("(hover: hover) and (pointer: fine)");
  let x = 0;
  let y = 0;
  let quadro = null;

  function desenhar() {
    quadro = null;
    if (movimentoReduzido.matches || !ponteiroPreciso.matches || !cabecalho.getClientRects().length) return;
    cabecalho.style.setProperty("--luz-x", x * 18 + "px");
    cabecalho.style.setProperty("--luz-y", y * 14 + "px");
    cabecalho.style.setProperty("--grade-x", x * -9 + "px");
    cabecalho.style.setProperty("--grade-y", y * -7 + "px");
  }

  function agendar() {
    if (!movimentoReduzido.matches && ponteiroPreciso.matches && quadro === null) {
      quadro = requestAnimationFrame(desenhar);
    }
  }

  cabecalho.addEventListener("pointermove", evento => {
    if (evento.pointerType !== "mouse" || movimentoReduzido.matches || !ponteiroPreciso.matches) return;
    const caixa = cabecalho.getBoundingClientRect();
    x = (evento.clientX - caixa.left) / caixa.width - .5;
    y = (evento.clientY - caixa.top) / caixa.height - .5;
    agendar();
  });
  cabecalho.addEventListener("pointerleave", () => {
    x = y = 0;
    agendar();
  });
  function limparMovimento() {
    if (quadro !== null) cancelAnimationFrame(quadro);
    quadro = null;
    x = y = 0;
    for (const propriedade of ["--luz-x", "--luz-y", "--grade-x", "--grade-y"]) {
      cabecalho.style.removeProperty(propriedade);
    }
  }
  movimentoReduzido.addEventListener("change", limparMovimento);
  ponteiroPreciso.addEventListener("change", limparMovimento);
})();
