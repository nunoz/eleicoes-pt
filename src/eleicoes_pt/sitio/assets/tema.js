// The theme of the page. A plain script, read before the page is drawn, so
// that a theme picked before does not flash. The choice is the only thing the
// site keeps in the browser (docs/adr/0024); nothing of it is ever sent.

(() => {
  const CHAVE = "tema";
  const TEMAS = ["", "claro", "escuro"]; // the first is that of the system
  const NOMES = ["do sistema", "claro", "escuro"];
  const raiz = document.documentElement;
  raiz.dataset.script = "sim";

  function ler() {
    try {
      return Math.max(0, TEMAS.indexOf(localStorage.getItem(CHAVE) ?? ""));
    } catch {
      return 0; // a browser that keeps nothing uses the theme of the system
    }
  }

  function guardar(i) {
    try {
      if (TEMAS[i]) localStorage.setItem(CHAVE, TEMAS[i]);
      else localStorage.removeItem(CHAVE);
    } catch {
      // the theme still changes on this page
    }
  }

  let atual = ler();

  function aplicar() {
    if (TEMAS[atual]) raiz.dataset.tema = TEMAS[atual];
    else delete raiz.dataset.tema;
    document
      .getElementById("mudar-tema")
      ?.setAttribute("aria-label", `Tema ${NOMES[atual]}; mudar para o tema ${NOMES[(atual + 1) % TEMAS.length]}`);
  }

  aplicar();
  document.addEventListener("DOMContentLoaded", () => {
    aplicar();
    document.getElementById("mudar-tema")?.addEventListener("click", () => {
      atual = (atual + 1) % TEMAS.length;
      guardar(atual);
      aplicar();
    });
  });
})();
