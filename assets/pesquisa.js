// Search of the whole site: elections, territories and parties, from the box
// of the first page or from any page (Ctrl K, or ⌘K). What is typed stays in
// the page and never goes to the address. The names of candidates are not
// searched here: a link leads to the page that has them (docs/adr/0024).

import { NIVEIS, NOME_SEGURO, carregar, el, por, raiz } from "./base.js";
import { nomeCurto, ordemDoNivel, pesquisar } from "./logica.js";

let indice = null;

/** What is searched, read once: groups of [text, more words to match, order, address, detail]. */
function lerIndice() {
  indice ??= Promise.all([carregar("atos.json"), carregar("territorios.json"), carregar("partidos.json")]).then(
    ([resumo, territorios, partidos]) => {
      const nomeDoTipo = new Map(resumo.tipos);
      const atos = Object.entries(resumo.atos)
        .filter(([ato]) => NOME_SEGURO.test(ato))
        .sort((a, b) => b[1][1].localeCompare(a[1][1]));
      const listas = partidos.listas.map((lista) => ({ ...lista, siglas: new Set(), vezes: 0 }));
      for (const [, , sigla, , , , posicao] of partidos.linhas) {
        listas[posicao].siglas.add(sigla);
        listas[posicao].vezes += 1;
      }
      return [
        [
          "Eleições",
          atos.map(([ato, [nome, data, tipo]], i) => [
            nomeCurto(tipo, data, nome),
            nome,
            i,
            `${raiz}atos/${ato}.html`,
            `${nomeDoTipo.get(tipo) ?? ""}, ${data.split("-").reverse().join("/")}`,
          ]),
        ],
        [
          "Territórios",
          territorios.map(([tid, nome, nivel, pai, ato, unidade, historia]) => [
            nome,
            pai ?? "",
            ordemDoNivel(nivel),
            historia
              ? `${raiz}territorios.html#t=${encodeURIComponent(historia)}`
              : `${raiz}consulta.html?${new URLSearchParams({ ato, u: unidade ?? "", t: tid })}`,
            `${NIVEIS[nivel] ?? nivel}${pai ? `, ${pai}` : ""}`,
          ]),
        ],
        [
          "Partidos e listas",
          listas.filter(({ nome }) => nome).map(({ id, nome, denominacao, siglas, vezes }) => [
            nome,
            [denominacao ?? "", ...siglas].join(" "),
            -vezes,
            `${raiz}partidos.html#s=${encodeURIComponent(id)}`,
            `${vezes} ${vezes === 1 ? "resultado" : "resultados"}`,
            [...siglas],
          ]),
        ],
      ];
    },
  );
  indice.catch(() => {
    indice = null; // a failed read may be tried again
  });
  return indice;
}

/** Tie a search box to a list of results; `aoEscolher` runs when one is followed. */
function ligar(campo, achados, prefixo, aoEscolher = () => {}) {
  let opcoes = [];
  let ativa = -1;
  achados.id = `${prefixo}-achados`;
  const aviso = el("p", { class: "oculto", role: "status" });
  achados.after(aviso);
  for (const [nome, valor] of Object.entries({
    role: "combobox",
    "aria-expanded": "false",
    "aria-controls": achados.id,
    "aria-autocomplete": "list",
  })) {
    campo.setAttribute(nome, valor);
  }

  function marcar(i) {
    opcoes[ativa]?.setAttribute("aria-selected", "false");
    ativa = i;
    const opcao = opcoes[i];
    if (!opcao) {
      campo.removeAttribute("aria-activedescendant");
      return;
    }
    opcao.setAttribute("aria-selected", "true");
    campo.setAttribute("aria-activedescendant", opcao.id);
    opcao.scrollIntoView({ block: "nearest" });
  }

  function fechar() {
    opcoes = [];
    marcar(-1);
    por(achados);
    aviso.textContent = "";
    campo.setAttribute("aria-expanded", "false");
  }

  function dizer(texto) {
    fechar();
    por(achados, el("p", { class: "menor", text: texto }));
    aviso.textContent = texto;
  }

  async function procurar() {
    const texto = campo.value;
    if (!texto.trim()) {
      fechar();
      return;
    }
    let grupos;
    try {
      grupos = await lerIndice();
    } catch {
      if (campo.value === texto) dizer("Não foi possível ler os dados.");
      return;
    }
    if (campo.value !== texto) return; // a newer search is under way
    const resultados = pesquisar(texto, grupos);
    if (!resultados.length) {
      dizer("Sem resultados.");
      return;
    }
    opcoes = [];
    const lista = resultados.map(([titulo, itens], g) =>
      el(
        "div",
        { role: "group", "aria-labelledby": `${prefixo}-grupo-${g}` },
        el("div", { class: "grupo-titulo", id: `${prefixo}-grupo-${g}`, text: titulo }),
        itens.map(([nome, , , destino, detalhe]) => {
          const opcao = el(
            "a",
            { class: "achado", role: "option", tabindex: -1, id: `${prefixo}-opcao-${opcoes.length}`, "aria-selected": "false", href: destino },
            el("span", { text: nome }),
            el("span", { class: "menor", text: detalhe }),
          );
          opcao.addEventListener("click", () => {
            fechar();
            aoEscolher();
          });
          opcoes.push(opcao);
          return opcao;
        }),
      ),
    );
    por(achados, el("div", { role: "listbox", id: `${prefixo}-lista`, "aria-label": "Resultados" }, lista));
    campo.setAttribute("aria-controls", `${prefixo}-lista`);
    campo.setAttribute("aria-expanded", "true");
    aviso.textContent = `${opcoes.length} ${opcoes.length === 1 ? "resultado" : "resultados"}.`;
    marcar(0);
  }

  campo.addEventListener("input", procurar);
  campo.addEventListener("keydown", (evento) => {
    const passo = { ArrowDown: 1, ArrowUp: -1 }[evento.key];
    if (passo && opcoes.length) {
      evento.preventDefault();
      marcar((ativa + passo + opcoes.length) % opcoes.length);
    } else if (evento.key === "Escape" && achados.childNodes.length) {
      // the first Esc closes the results and keeps what was typed; the next is the browser's
      evento.preventDefault();
      fechar();
    }
  });
  campo.form.addEventListener("submit", (evento) => {
    evento.preventDefault();
    if (opcoes[ativa]) opcoes[ativa].click();
    else procurar();
  });
  return { fechar, procurar };
}

function criarDialogo() {
  const campo = el("input", {
    type: "search",
    autocomplete: "off",
    "aria-label": "Procurar uma eleição, um território ou um partido",
    placeholder: "Concelho, freguesia, partido ou eleição",
  });
  const fecho = el("button", { type: "button", text: "Fechar" });
  const achados = el("div", { class: "achados" });
  const candidatos = el("a", { href: `${raiz}pessoas.html`, text: "Procurar candidatos por nome" });
  const dialogo = el(
    "dialog",
    { class: "pesquisa", "aria-label": "Procurar no sítio" },
    el("form", { class: "procura grande", role: "search" }, campo, fecho),
    achados,
    el("p", { class: "pesquisa-pe" }, "Setas para percorrer, Enter para abrir. ", candidatos, "."),
  );
  document.body.append(dialogo);
  const { fechar } = ligar(campo, achados, "pesquisa", () => dialogo.close());
  fecho.addEventListener("click", () => dialogo.close());
  dialogo.addEventListener("click", (evento) => {
    if (evento.target === dialogo) dialogo.close(); // outside the box
  });
  dialogo.addEventListener("close", () => {
    campo.value = "";
    fechar();
  });
  return dialogo;
}

/** Start the search that every page has, and the box of the first page. */
export function iniciarPesquisa() {
  const botao = document.getElementById("abrir-pesquisa");
  let dialogo = null;
  const abrir = () => {
    dialogo ??= criarDialogo();
    if (dialogo.open) return;
    dialogo.showModal();
    lerIndice().catch(() => {}); // read ahead; a failure is told when something is typed
  };
  botao?.addEventListener("click", abrir);
  if (/Mac|iPhone|iPad/.test(navigator.platform)) {
    const tecla = botao?.querySelector("kbd");
    if (tecla) tecla.textContent = "⌘K";
  }
  document.addEventListener("keydown", (evento) => {
    if (evento.key.toLowerCase() !== "k" || !(evento.metaKey || evento.ctrlKey) || evento.altKey || evento.shiftKey) return;
    evento.preventDefault();
    abrir();
  });

  const inicial = document.getElementById("procura-inicial");
  if (!inicial) return;
  const achados = el("div", { class: "achados" });
  inicial.append(achados);
  const { fechar, procurar } = ligar(inicial.elements.q, achados, "inicio");
  inicial.addEventListener("focusout", (evento) => {
    if (!inicial.contains(evento.relatedTarget)) fechar();
  });
  // what the reader typed before the script was ready
  if (inicial.elements.q.value && inicial.contains(document.activeElement)) procurar();
}
