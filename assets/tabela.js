// A table whose columns order the rows and that shows a long list in parts.

import { el, numero } from "./base.js";
import { fixarCabecalho, medir } from "./fixos.js";
import { ordenar } from "./logica.js";

const PASSO = 100;
// figures go to the right, and a column of marks only where there is room for it
const classe = (coluna) => (coluna.n ? "n" : coluna.oculto ? "so-largo" : null);

function conteudo(coluna, linha) {
  const valor = (coluna.celula ?? coluna.valor)(linha);
  if (valor instanceof Node || Array.isArray(valor)) return valor;
  if (valor === null || valor === undefined || valor === "") return "—";
  return typeof valor === "number" ? numero(valor) : String(valor);
}

/**
 * Build a table. A column is { titulo, valor, celula, n, cabecalho }: `valor`
 * gives what the rows are ordered by (a column without it does not order),
 * `celula` what is shown where that differs, `n` aligns figures to the right
 * and `cabecalho` marks the cell that names the row.
 * `ordem` is { coluna, sentido } with the position of a column and 1 or -1.
 * `justa` makes a table of few short columns as wide as what it holds, not as the page.
 * Returns the node and a function that gives the rows in the order shown.
 */
export function tabela({ colunas, linhas, legenda, ordem = null, vazio = "Sem resultados.", justa = false }) {
  let atual = ordem;
  let mostradas = PASSO;
  const corpo = el("tbody");
  const pe = el("div", { class: "pe-da-tabela" });

  const ordenadas = () =>
    atual && colunas[atual.coluna]?.valor ? ordenar(linhas, colunas[atual.coluna].valor, atual.sentido) : linhas;

  const cabecas = colunas.map((coluna, i) => {
    const th = el("th", { scope: "col", class: classe(coluna) });
    if (!coluna.valor) {
      // a column of marks has its name for whoever does not see it
      if (coluna.oculto) th.append(el("span", { class: "oculto", text: coluna.titulo }));
      else th.textContent = coluna.titulo;
      return th;
    }
    const botao = el("button", { type: "button", class: "ordenar", text: coluna.titulo });
    botao.addEventListener("click", () => {
      // figures start with the largest, names with the first
      const primeiro = coluna.n ? -1 : 1;
      atual = { coluna: i, sentido: atual?.coluna === i ? -atual.sentido : primeiro };
      mostradas = PASSO;
      desenhar();
    });
    th.append(botao);
    return th;
  });

  function desenhar() {
    cabecas.forEach((th, i) => {
      if (!colunas[i].valor) return;
      th.setAttribute("aria-sort", atual?.coluna === i ? (atual.sentido > 0 ? "ascending" : "descending") : "none");
    });
    const todas = ordenadas();
    corpo.replaceChildren(
      ...todas.slice(0, mostradas).map((linha) =>
        el(
          "tr",
          {},
          colunas.map((coluna) =>
            coluna.cabecalho
              ? el("th", { scope: "row" }, conteudo(coluna, linha))
              : el("td", { class: classe(coluna) }, conteudo(coluna, linha)),
          ),
        ),
      ),
    );
    if (!todas.length) {
      pe.replaceChildren(el("p", { class: "menor", text: vazio }));
    } else if (todas.length > mostradas) {
      const mais = el("button", { type: "button", text: `Mostrar mais ${Math.min(PASSO, todas.length - mostradas)}` });
      mais.addEventListener("click", () => {
        mostradas += PASSO;
        desenhar();
      });
      pe.replaceChildren(
        el("p", { class: "menor", text: `A mostrar ${numero(mostradas)} de ${numero(todas.length)}.` }),
        mais,
      );
    } else {
      pe.replaceChildren();
    }
    medir(caixa); // the copy of the headings says the order too
  }

  const caixa = el(
    "div",
    { class: justa ? "rolar justa" : "rolar", tabindex: 0, role: "group", "aria-label": legenda ?? "Tabela" },
    el(
      "table",
      {},
      legenda ? el("caption", { class: "oculto", text: legenda }) : null,
      el("thead", {}, el("tr", {}, cabecas)),
      corpo,
    ),
  );
  desenhar();
  const no = el("div", {}, caixa, pe);
  fixarCabecalho(caixa);
  return { no, linhas: ordenadas };
}
