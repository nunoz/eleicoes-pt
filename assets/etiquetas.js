// The choice of the lists a chart shows: one tag for each list in it, a box
// that searches the others, and shortcuts (docs/adr/0035, docs/adr/0036). The nodes stay in
// place while the chart is drawn again, so the focus is never lost.

import { campo, el, por, porCento } from "./base.js";
import { chave } from "./grafico.js";
import { LISTAS_DE_INICIO, MAXIMO_DE_SERIES, contem, listasDeInicio } from "./logica.js";

const OPCOES_A_VISTA = 50;
let escolhas = 0;

/**
 * `serie` is what `evolucao` gives and `marcadas` the choice kept for this
 * chart, { siglas, cores, abstencao }, changed in place. `aoMudar` draws the
 * chart again and gives each list its colour, before the tags are written.
 */
export function escolhaDeListas({ serie, marcadas, aoMudar }) {
  escolhas += 1;
  const prefixo = `listas-${escolhas}`;
  const etiquetas = el("ul", { class: "etiquetas", "aria-label": "Listas no gráfico" });
  // the note is beside the listbox and not in it: a listbox holds options only
  const lista = el("div", { role: "listbox", id: `${prefixo}-opcoes`, "aria-label": "Listas a acrescentar" });
  const nota = el("p", { class: "menor" });
  const painel = el("div", { class: "opcoes", hidden: true }, lista, nota);
  const caixa = el("input", {
    type: "search",
    autocomplete: "off",
    role: "combobox",
    "aria-expanded": "false",
    "aria-controls": lista.id,
    "aria-autocomplete": "list",
  });
  const limite = el("p", { class: "menor" });
  const dito = el("p", { class: "oculto", role: "status" });
  let opcoes = [];
  let ativa = -1;

  const cheio = () => marcadas.siglas.size >= MAXIMO_DE_SERIES;

  function marcar(i) {
    opcoes[ativa]?.no.setAttribute("aria-selected", "false");
    ativa = opcoes[i] ? i : -1;
    if (ativa < 0) {
      caixa.removeAttribute("aria-activedescendant");
      return;
    }
    const { no } = opcoes[ativa];
    no.setAttribute("aria-selected", "true");
    caixa.setAttribute("aria-activedescendant", no.id);
    no.scrollIntoView({ block: "nearest" });
  }

  function fechar() {
    marcar(-1);
    opcoes = [];
    por(lista);
    painel.hidden = true;
    caixa.setAttribute("aria-expanded", "false");
  }

  function abrir(posicao = -1) {
    fechar();
    if (cheio()) return;
    const achadas = serie.siglas.filter((sigla) => !marcadas.siglas.has(sigla) && contem(serie.nomes.get(sigla), caixa.value));
    opcoes = achadas.slice(0, OPCOES_A_VISTA).map((sigla, i) => {
      const no = el(
        "div",
        { role: "option", id: `${prefixo}-opcao-${i}`, "aria-selected": "false" },
        el("span", { text: serie.nomes.get(sigla) }),
        el("span", { class: "menor", text: `até ${porCento(serie.pico.get(sigla), 1)}${serie.eleitas.has(sigla) ? ", com eleitos" : ""}` }),
      );
      no.addEventListener("click", () => acrescentar(sigla));
      return { sigla, no };
    });
    const resto = achadas.length - opcoes.length;
    const vazia = !opcoes.length;
    nota.textContent = vazia ? "Nenhuma lista a acrescentar." : resto ? `Mais ${resto}: escreva para procurar.` : "";
    nota.hidden = !nota.textContent;
    if (vazia) dito.textContent = nota.textContent;
    por(lista, opcoes.map(({ no }) => no));
    lista.hidden = vazia;
    painel.hidden = false;
    caixa.setAttribute("aria-expanded", String(!vazia));
    marcar(Math.min(posicao, opcoes.length - 1));
  }

  function renovar() {
    const presentes = serie.siglas.filter((sigla) => marcadas.siglas.has(sigla));
    por(
      etiquetas,
      presentes.map((sigla, i) => {
        const nome = serie.nomes.get(sigla);
        const botao = el(
          "button",
          { type: "button", "aria-label": `Retirar ${nome} do gráfico` },
          chave({ cor: marcadas.cores.get(sigla) }),
          el("span", { text: nome }),
          el("span", { "aria-hidden": "true", text: "×" }),
        );
        botao.addEventListener("click", () => {
          marcadas.siglas.delete(sigla);
          mudou(`${nome} retirada do gráfico.`);
          const botoes = etiquetas.querySelectorAll("button");
          (botoes[Math.min(i, botoes.length - 1)] ?? limpar).focus();
        });
        return el("li", {}, botao);
      }),
    );
    etiquetas.hidden = !presentes.length;
    // read only and not disabled: a disabled box would drop the focus of who has just filled the chart
    caixa.readOnly = cheio();
    caixa.setAttribute("aria-disabled", String(cheio()));
    caixa.placeholder = cheio() ? "Retire uma lista primeiro" : "Sigla ou nome";
    const deFora = serie.siglas.filter((sigla) => serie.eleitas.has(sigla) && !marcadas.siglas.has(sigla)).length;
    limite.hidden = !cheio();
    limite.textContent = `O gráfico mostra no máximo ${MAXIMO_DE_SERIES} listas; retire uma para escolher outra.${
      deFora ? ` ${deFora === 1 ? "Fica de fora uma lista" : `Ficam de fora ${deFora} listas`} com eleitos.` : ""
    }`;
    abstencao.setAttribute("aria-pressed", String(marcadas.abstencao));
  }

  function mudou(texto) {
    aoMudar();
    renovar();
    dito.textContent = `${texto} ${marcadas.siglas.size} ${marcadas.siglas.size === 1 ? "lista" : "listas"} no gráfico.`;
  }

  function acrescentar(sigla) {
    // with nothing typed the next list takes the place of the one picked
    const posicao = caixa.value ? -1 : ativa;
    marcadas.siglas.add(sigla);
    caixa.value = "";
    mudou(`${serie.nomes.get(sigla)} no gráfico.`);
    abrir(posicao);
  }

  function atalho(texto, siglas) {
    const botao = el("button", { type: "button", text: texto });
    botao.addEventListener("click", () => {
      marcadas.siglas = new Set(siglas);
      mudou(`${texto}.`);
    });
    return botao;
  }

  const comEleitos = serie.siglas.filter((sigla) => serie.eleitas.has(sigla)).slice(0, MAXIMO_DE_SERIES);
  const limpar = atalho("Limpar", []);
  const abstencao = el("button", { type: "button", text: "Abstenção" });
  abstencao.addEventListener("click", () => {
    marcadas.abstencao = !marcadas.abstencao;
    mudou(marcadas.abstencao ? "Abstenção no gráfico." : "Abstenção retirada do gráfico.");
  });

  caixa.addEventListener("focus", () => abrir());
  caixa.addEventListener("click", () => {
    if (painel.hidden) abrir();
  });
  caixa.addEventListener("blur", fechar);
  caixa.addEventListener("input", () => abrir(caixa.value.trim() ? 0 : -1));
  painel.addEventListener("pointerdown", (evento) => evento.preventDefault()); // the focus stays in the box
  painel.addEventListener("mousedown", (evento) => evento.preventDefault());
  caixa.addEventListener("keydown", (evento) => {
    if (evento.key === "ArrowDown" || evento.key === "ArrowUp") {
      evento.preventDefault();
      const desce = evento.key === "ArrowDown";
      if (painel.hidden) abrir(0);
      else if (ativa < 0) marcar(desce ? 0 : opcoes.length - 1);
      else marcar((ativa + (desce ? 1 : -1) + opcoes.length) % opcoes.length);
    } else if (evento.key === "Enter" && opcoes[ativa]) {
      evento.preventDefault();
      acrescentar(opcoes[ativa].sigla);
    } else if (evento.key === "Escape" && !painel.hidden) {
      evento.preventDefault(); // the first Esc closes the list and keeps what was typed
      fechar();
    }
  });

  const comRotulo = campo("Acrescentar lista", caixa);
  comRotulo.append(painel);
  renovar();
  return el(
    "div",
    { class: "escolha-listas" },
    etiquetas,
    el(
      "div",
      { class: "acrescentar" },
      comRotulo,
      el(
        "div",
        { class: "escolhas-rapidas", role: "group", "aria-label": "Escolhas rápidas" },
        comEleitos.length ? atalho("Com eleitos", comEleitos) : null,
        atalho(`${LISTAS_DE_INICIO} maiores do último ato`, listasDeInicio(serie)),
        limpar,
        abstencao,
      ),
    ),
    limite,
    dito,
  );
}
