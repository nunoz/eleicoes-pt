// What stays in view while the page scrolls: a line under the header that says
// which page and which part of it is being read, and the headings of the tables.

import { el } from "./base.js";
import { trilho } from "./logica.js";

// The headings of a table that fits are fixed by the style sheet. A wider table scrolls sideways in
// a box, and nothing inside such a box can be fixed to the page: a copy of its headings, which
// follows the box sideways, stays in view for it.
const copias = new WeakMap();

function copiar(caixa, tabela) {
  const originais = [...tabela.tHead.querySelectorAll("th")];
  const cabeca = tabela.tHead.cloneNode(true);
  cabeca.querySelectorAll("th").forEach((th, i) => {
    th.style.width = `${originais[i].getBoundingClientRect().width}px`;
    const botao = th.querySelector("button");
    if (!botao) return;
    botao.tabIndex = -1; // the keyboard has the one in the table
    botao.addEventListener("click", () => originais[i].querySelector("button").click());
  });
  const folha = el("table", {}, cabeca);
  folha.style.width = `${tabela.getBoundingClientRect().width}px`;
  const copia = copias.get(caixa);
  copia.replaceChildren(folha);
  copia.style.marginBottom = `${-copia.offsetHeight}px`;
  copia.scrollLeft = caixa.scrollLeft;
}

/** Look again at a table whose headings or widths changed. */
export function medir(caixa) {
  const tabela = caixa.querySelector("table");
  const copia = copias.get(caixa);
  const largura = caixa.getBoundingClientRect().width;
  if (!tabela?.tHead || !copia || !largura) return; // not in view yet: it is measured when it opens
  const cabe = tabela.getBoundingClientRect().width <= largura + 1;
  caixa.toggleAttribute("data-cabe", cabe);
  copia.hidden = cabe;
  if (cabe) copia.replaceChildren();
  else copiar(caixa, tabela);
}

const porMedir = new Set();
const medidas = new ResizeObserver((entradas) => {
  // in the next frame: what is changed here would ask for another round of the observer
  if (!porMedir.size) {
    requestAnimationFrame(() => {
      const caixas = [...porMedir];
      porMedir.clear();
      caixas.forEach(medir);
    });
  }
  for (const entrada of entradas) porMedir.add(entrada.target.closest(".rolar"));
});

/** Keep the headings of the table of this box, already in its place, in view. */
export function fixarCabecalho(caixa) {
  const tabela = caixa.querySelector("table");
  if (!tabela?.tHead) return;
  const copia = el("div", { class: "cabecalho-preso", "aria-hidden": "true", hidden: true });
  const moldura = el("div", { class: "moldura" });
  caixa.replaceWith(moldura); // the copy goes no further than the end of its table
  moldura.append(copia, caixa);
  copias.set(caixa, copia);
  caixa.addEventListener("scroll", () => (copia.scrollLeft = caixa.scrollLeft), { passive: true });
  medidas.observe(caixa);
  medidas.observe(tabela);
}

// a heading may end with a remark in small type, which is not part of its name
const nome = (titulo) =>
  [...titulo.childNodes]
    .filter((no) => !no.classList?.contains("menor"))
    .map((no) => no.textContent)
    .join("")
    .trim();

// a heading this close under what is fixed, in pixels, is the one an address has just led to
const CHEGADA = 64;

/** Show, once the title of the page is out of view, where the reader is. */
export function iniciarContexto() {
  const topo = document.querySelector(".topo");
  const principal = document.querySelector("main");
  const titulo = principal?.querySelector("h1");
  if (!topo || !titulo || titulo.closest(".abertura")) return; // the first page has one screen
  const linha = el("div", { class: "contexto-dentro" });
  // it repeats headings of the page, which whoever hears it already has
  const barra = el("div", { class: "contexto", "aria-hidden": "true", hidden: true }, linha);
  topo.after(barra);
  document.documentElement.dataset.contexto = "sim";
  const seccoes = principal.querySelector(".seccoes");
  let escrito = "";

  function atualizar() {
    const limite = Math.max(0, topo.getBoundingClientRect().bottom);
    barra.hidden = titulo.getBoundingClientRect().bottom > limite;
    if (barra.hidden) return;
    let fundo = barra.getBoundingClientRect().bottom;
    const abas = seccoes?.getBoundingClientRect();
    if (abas && abas.top <= fundo + 1) fundo = Math.max(fundo, abas.bottom);
    const passados = [...principal.querySelectorAll("h2, h3")]
      .filter((no) => (no.checkVisibility?.() ?? true) && no.getBoundingClientRect().top <= fundo + CHEGADA)
      .map((no) => [Number(no.tagName[1]), no.dataset.contexto ?? nome(no)]);
    const partes = [nome(titulo), ...trilho(passados)];
    const chave = JSON.stringify(partes);
    if (chave === escrito) return;
    escrito = chave;
    linha.replaceChildren(...partes.map((texto) => el("span", { text: texto })));
  }

  let pedido = 0;
  const pedir = () => {
    pedido ||= requestAnimationFrame(() => {
      pedido = 0;
      atualizar();
    });
  };
  addEventListener("scroll", pedir, { passive: true });
  addEventListener("resize", pedir);
  new ResizeObserver(pedir).observe(principal); // a view that is drawn again moves the headings
  atualizar();
}
