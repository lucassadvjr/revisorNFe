// Painel do Revisor Fiscal · efeitos.js — Selo do veredito: a inclinação segue o ponteiro.
// Só reage a uma ação da pessoa (mover o ponteiro sobre o veredito) e não roda com movimento reduzido.
/* (movido para iniciar) */


export function iniciar() {
  (() => {
    const reduzido = window.matchMedia("(prefers-reduced-motion: reduce)");
    let quadro = 0;
    const limpar = (alvo) => {
      for (const nome of ["--mx", "--my", "--tx", "--ty", "--giro"]) alvo.style.removeProperty(nome);
    };
    document.addEventListener("pointermove", (evento) => {
      const alvo = evento.target instanceof Element ? evento.target.closest(".conclusao") : null;
      if (!alvo || reduzido.matches || evento.pointerType === "touch") return;
      cancelAnimationFrame(quadro);
      quadro = requestAnimationFrame(() => {
        const caixa = alvo.getBoundingClientRect();
        const x = Math.min(1, Math.max(0, (evento.clientX - caixa.left) / caixa.width));
        const y = Math.min(1, Math.max(0, (evento.clientY - caixa.top) / caixa.height));
        alvo.style.setProperty("--mx", (x * 100).toFixed(1) + "%");
        alvo.style.setProperty("--my", (y * 100).toFixed(1) + "%");
        alvo.style.setProperty("--tx", ((x - 0.5) * 22).toFixed(1) + "deg");
        alvo.style.setProperty("--ty", ((0.5 - y) * 16).toFixed(1) + "deg");
        alvo.style.setProperty("--giro", Math.round(x * 360) + "deg");
      });
    });
    document.addEventListener("pointerout", (evento) => {
      const alvo = evento.target instanceof Element ? evento.target.closest(".conclusao") : null;
      if (alvo && !alvo.contains(evento.relatedTarget)) limpar(alvo);
    });
  })();
}
