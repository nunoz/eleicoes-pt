// The result of a territory act by act: one bar for each act, from 0 to 100 %
// of the voters, with the sigla each source prints written on it
// (docs/adr/0036). A list picked stands out in every act; nothing is added up.

import { el, escolha, numero, por, porCento } from "./base.js";
import { barrasDoAto, corHabitual } from "./logica.js";

const LARGURA_COM_RETICENCIAS = 38; // below this a name that does not fit is left out, not cut
const nomeDe = (segmento) => segmento.sigla || "(sem sigla)";

/** What the bars show and what they leave out, to write under them. */
export const notaDasBarras = (comListas) =>
  comListas
    ? "Cada barra é um ato, em percentagem dos votantes, com a sigla que a fonte escreve. Listas abaixo de 4 % aparecem juntas em «outras», só para leitura. A parte vazia são os votos brancos, os nulos e o que a fonte não discrimina. Destacar um partido destaca também as coligações em que entrou, cada uma com o seu valor: nada é somado."
    : "Cada barra é um ato, em percentagem dos votantes. A parte vazia são os votos brancos, os nulos e o que a fonte não discrimina.";

function contagens(segmento) {
  const partes = [`${numero(segmento.votos)} votos`];
  if (Number.isInteger(segmento.mandatos)) partes.push(`${numero(segmento.mandatos)} ${segmento.mandatos === 1 ? "mandato" : "mandatos"}`);
  return partes.join(", ");
}

const descrever = (segmento) => `${nomeDe(segmento)}: ${porCento(segmento.parte)}, ${contagens(segmento)}`;

// The name of a segment starts with the very text written on it, so that it can be asked for by voice.
const nomeAcessivel = (segmento) => `${nomeDe(segmento)} ${porCento(segmento.parte, 1)}, ${contagens(segmento)}`;

/**
 * `atos` are { rotulo, nome, endereco, linha, abstencao }, in the order shown,
 * where `linha` is a row of the history and `listas` its [key, name] pairs.
 * `opcoes` are the [key, name] pairs that can be picked; without them (people
 * and answers, which are others in each act) the bars only read. `aoDestacar`
 * hears the key picked, or "".
 */
export function barras({ atos, listas, opcoes = [], destacada = "", aoDestacar = () => {}, descricao }) {
  const comDestaque = opcoes.length > 0;
  let atual = opcoes.some(([chave]) => chave === destacada) ? destacada : "";
  let filas = []; // the segments of each act, to move among them with the arrows
  const corpo = el("ol", { class: "atos-em-barras", "aria-label": descricao });
  const cabeca = el("div", { class: "ato-barra ato-cabeca", "aria-hidden": "true" });
  const leitura = el("p", { class: "menor barras-leitura", "aria-hidden": "true" });
  const seletor = comDestaque ? escolha("Destacar lista", [["", "Nenhuma"], ...opcoes], atual, destacar) : null;
  const convite = comDestaque
    ? "Aponte uma lista para ler os valores; escolha-a para a destacar em todos os atos."
    : "Aponte uma parte da barra para ler os valores.";

  function ler(ato, texto) {
    leitura.textContent = ato ? `${ato.rotulo} · ${texto}` : convite;
  }

  function destacar(chave, foco = null) {
    atual = chave;
    if (seletor) seletor.querySelector("select").value = chave;
    desenhar();
    if (foco) {
      const fila = filas[foco.fila] ?? [];
      focar(fila.find(({ segmento }) => segmento.chave === foco.chave) ?? fila[0]);
    }
    aoDestacar(chave);
  }

  // One stop of the Tab key for the whole chart; the arrows move inside it.
  function focar(parte) {
    if (!parte) return;
    for (const { no } of filas.flat()) no.tabIndex = -1;
    parte.no.tabIndex = 0;
    parte.no.focus();
  }

  function fazerSegmento(ato, fila, segmento) {
    const texto = descrever(segmento);
    const cor = comDestaque ? corHabitual(segmento.chave) : 0;
    const classe = ["segmento", cor ? `s${cor}` : "", atual && !segmento.destacada ? "esbatido" : ""].filter(Boolean).join(" ");
    const no = el(
      comDestaque ? "button" : "span",
      {
        class: classe,
        type: comDestaque ? "button" : null,
        role: comDestaque ? null : "img",
        "aria-pressed": comDestaque ? String(segmento.destacada) : null,
        "aria-label": nomeAcessivel(segmento),
        tabindex: -1,
      },
      el("span", { class: "segmento-nome", text: nomeDe(segmento) }),
      " ", // no room on the page, but the two are not one word when read
      el("span", { class: "segmento-valor", text: porCento(segmento.parte, 1) }),
    );
    no.style.width = `${segmento.parte}%`;
    no.addEventListener("pointerenter", () => ler(ato, texto));
    no.addEventListener("focus", () => ler(ato, texto));
    if (comDestaque) {
      no.addEventListener("click", () =>
        destacar(segmento.chave === atual ? "" : segmento.chave, { fila, chave: segmento.chave }),
      );
    }
    return no;
  }

  function fazerAto(ato, i) {
    const dados = barrasDoAto(ato.linha, listas, { destacada: atual });
    filas[i] = (dados?.segmentos ?? []).map((segmento) => ({ segmento, no: fazerSegmento(ato, i, segmento) }));
    let outras = null;
    if (dados?.outras.n) {
      const texto = `outras ${dados.outras.n} listas, juntas: ${porCento(dados.outras.parte)}`;
      outras = el("span", { class: `segmento outras${atual ? " esbatido" : ""}`, role: "img", "aria-label": texto }, el("span", { class: "segmento-nome", text: "outras" }));
      outras.style.width = `${dados.outras.parte}%`;
      outras.addEventListener("pointerenter", () => ler(ato, texto));
    }
    const escolhidos = (dados?.segmentos ?? []).filter((segmento) => segmento.destacada);
    return el(
      "li",
      { class: "ato-barra" },
      el("a", { class: "ato-data", href: ato.endereco, title: ato.nome }, ato.rotulo, el("span", { class: "oculto", text: ` — ${ato.nome}` })),
      dados
        ? el("div", { class: "ato-segmentos" }, filas[i].map(({ no }) => no), outras)
        : el("p", { class: "menor ato-segmentos", text: "A fonte não dá os votantes: sem percentagens." }),
      atual
        ? el(
            "div",
            { class: "ato-destaque" },
            escolhidos.length
              ? escolhidos.map((segmento) => el("div", {}, el("strong", { text: porCento(segmento.parte, 1) }), " ", el("span", { class: "menor", text: nomeDe(segmento) })))
              : "—",
          )
        : null,
      el("div", { class: "ato-abstencao" }, el("span", { class: "ato-legenda", text: "Abstenção " }), porCento(ato.abstencao, 1)),
    );
  }

  function acertarNomes() {
    const nos = [...corpo.querySelectorAll(".segmento > span")];
    for (const no of nos) no.hidden = false;
    // every width is read before any is changed, so the page is laid out once
    const fora = nos.filter((no) => no.scrollWidth > no.clientWidth && (no.className === "segmento-valor" || no.clientWidth < LARGURA_COM_RETICENCIAS));
    for (const no of fora) {
      no.hidden = true;
      // a figure without the name it is of says nothing
      if (no.className === "segmento-nome" && no.nextElementSibling) no.nextElementSibling.hidden = true;
    }
  }

  function desenhar() {
    filas = [];
    caixa.classList.toggle("com-destaque", Boolean(atual));
    por(cabeca, el("span", { text: "Ato" }), el("span", { text: "Votantes, de 0 a 100 %" }), atual ? el("span", { text: "Destacada" }) : null, el("span", { text: "Abstenção" }));
    por(corpo, atos.map(fazerAto));
    const primeiro = filas.flat()[0];
    if (primeiro) primeiro.no.tabIndex = 0;
    ler(null);
    acertarNomes();
  }

  corpo.addEventListener("pointerleave", () => ler(null));
  corpo.addEventListener("keydown", (evento) => {
    const fila = filas.findIndex((partes) => partes.some(({ no }) => no === evento.target));
    if (fila < 0) return;
    const coluna = filas[fila].findIndex(({ no }) => no === evento.target);
    const vizinha = (passo) => {
      for (let i = fila + passo; filas[i]; i += passo) if (filas[i].length) return filas[i][Math.min(coluna, filas[i].length - 1)];
      return null;
    };
    if (evento.key === "ArrowRight") focar(filas[fila][coluna + 1]);
    else if (evento.key === "ArrowLeft") focar(filas[fila][coluna - 1]);
    else if (evento.key === "ArrowDown") focar(vizinha(1));
    else if (evento.key === "ArrowUp") focar(vizinha(-1));
    else if (evento.key === "Home") focar(filas[fila][0]);
    else if (evento.key === "End") focar(filas[fila].at(-1));
    else if (evento.key === "Escape" && atual) destacar("", { fila, chave: filas[fila][coluna].segmento.chave });
    else return;
    evento.preventDefault();
  });

  const caixa = el("div", { class: "barras" }, seletor, leitura, cabeca, corpo);
  desenhar();
  new ResizeObserver(acertarNomes).observe(corpo);
  return caixa;
}
