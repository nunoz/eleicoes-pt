// Charts drawn as SVG, with no library. Colours come from the style sheet by
// class, so that the light and the dark page each have their own steps.
// Every value of a chart is also in the table next to it.

import { el, porCento, svg } from "./base.js";
import { graduacao } from "./logica.js";

const LARGURA = 720;
const ALTURA = 320;
const ROTULO_FINAL = 5; // series named at the end of their line, at most
const ENTRE_ROTULOS = 14;
const MAXIMO_DE_ROTULOS = 14;

/** A thin bar for a share, read beside its figure in a table row. */
export function barra(fracao) {
  const valor = el("span", { class: "barra-valor" });
  valor.style.width = `${Math.max(0, Math.min(1, fracao)) * 100}%`;
  return el("span", { class: "barra", "aria-hidden": "true" }, valor);
}

const classe = (serie) => (serie.tracejada ? "s-ref" : `s${serie.cor}`);

/** The sample of a series: its line and its marker, as the chart draws them. */
export function chave(serie) {
  return svg(
    "svg",
    { class: "chave", viewBox: "0 0 18 8", width: 18, height: 8, "aria-hidden": "true" },
    svg("line", { class: `serie ${classe(serie)}`, x1: 1, y1: 4, x2: 17, y2: 4 }),
    serie.tracejada ? null : svg("circle", { class: `ponto ${classe(serie)}`, cx: 9, cy: 4, r: 3 }),
  );
}

const curto = (texto, maximo = 30) => (texto.length > maximo ? `${texto.slice(0, maximo - 1)}…` : texto);

/**
 * A line chart of shares across acts. `series` are { nome, cor, valores,
 * tracejada }: `cor` is the position atribuirCores gives (0 for none), `valores` has
 * one share or null per act, and a `tracejada` series is drawn as a reference
 * line; `final` is a shorter name for the end of the line. `rotulos` name the acts on the axis and `detalhes` in the readout.
 */
export function linhas({ rotulos, detalhes = rotulos, series, descricao }) {
  const n = rotulos.length;
  const comFinais = series.length > 1 && series.length <= ROTULO_FINAL;
  const margem = { cima: 16, baixo: 30, esquerda: 44, direita: comFinais ? 130 : 18 };
  const largura = LARGURA - margem.esquerda - margem.direita;
  const altura = ALTURA - margem.cima - margem.baixo;
  const maior = Math.max(0, ...series.flatMap((serie) => serie.valores.filter((valor) => valor !== null)));
  const marcas = graduacao(maior);
  const topo = marcas[marcas.length - 1];
  const x = (i) => margem.esquerda + (n === 1 ? largura / 2 : (i * largura) / (n - 1));
  const y = (valor) => margem.cima + altura * (1 - valor / topo);

  const grelha = marcas.map((marca) =>
    svg(
      "g",
      {},
      svg("line", { class: marca === 0 ? "eixo" : "grelha", x1: margem.esquerda, x2: margem.esquerda + largura, y1: y(marca), y2: y(marca) }),
      svg("text", { class: "marca", x: margem.esquerda - 8, y: y(marca) + 4, "text-anchor": "end", text: marca === topo ? `${marca} %` : String(marca) }),
    ),
  );
  const passo = Math.ceil(n / MAXIMO_DE_ROTULOS);
  const datas = rotulos.map((rotulo, i) =>
    i % passo === 0 || i === n - 1
      ? svg("text", { class: "marca", x: x(i), y: ALTURA - 10, "text-anchor": "middle", text: rotulo })
      : null,
  );
  // the last label may sit on the one before it
  if (n > 1 && (n - 1) % passo !== 0 && datas[n - 1 - ((n - 1) % passo)]) datas[n - 1 - ((n - 1) % passo)] = null;

  const tracos = series.map((serie) => {
    const partes = [];
    let aberto = false;
    serie.valores.forEach((valor, i) => {
      if (valor === null) {
        aberto = false;
        return;
      }
      partes.push(`${aberto ? "L" : "M"}${x(i).toFixed(1)} ${y(valor).toFixed(1)}`);
      aberto = true;
    });
    return svg(
      "g",
      {},
      svg("path", { class: `serie ${classe(serie)}`, d: partes.join(" ") }),
      serie.tracejada
        ? null
        : serie.valores.map((valor, i) =>
            valor === null ? null : svg("circle", { class: `ponto ${classe(serie)}`, cx: x(i), cy: y(valor), r: 4 }),
          ),
    );
  });

  // Name a few series at the end of their lines; names that would touch are moved apart.
  let finais = [];
  if (comFinais) {
    const pontas = series
      .filter((serie) => serie.valores[n - 1] !== null)
      .map((serie) => ({ serie, y: y(serie.valores[n - 1]) }))
      .sort((a, b) => a.y - b.y);
    pontas.forEach((ponta, i) => {
      if (i) ponta.y = Math.max(ponta.y, pontas[i - 1].y + ENTRE_ROTULOS);
    });
    // the last one may have gone past the axis: the names go back up from there
    let limite = margem.cima + altura;
    for (const ponta of [...pontas].reverse()) {
      ponta.y = Math.min(ponta.y, limite);
      limite = ponta.y - ENTRE_ROTULOS;
    }
    finais = pontas.map(({ serie, y: onde }) =>
      svg("text", { class: "rotulo-final", x: x(n - 1) + 10, y: onde + 4, text: curto(serie.final ?? serie.nome, 18) }),
    );
  }

  const fio = svg("line", { class: "fio", y1: margem.cima, y2: margem.cima + altura, visibility: "hidden" });
  const leitura = svg("g", { class: "leitura", visibility: "hidden" });
  const alvo = svg("rect", { class: "alvo", x: margem.esquerda - 10, y: margem.cima, width: largura + 20, height: altura });
  const desenho = svg(
    "svg",
    { class: "linhas", viewBox: `0 0 ${LARGURA} ${ALTURA}`, role: "img", "aria-label": descricao, tabindex: 0 },
    grelha,
    datas,
    tracos,
    finais,
    fio,
    leitura,
    alvo,
  );

  let atual = -1;
  function mostrar(i) {
    atual = i;
    if (i < 0) {
      fio.setAttribute("visibility", "hidden");
      leitura.setAttribute("visibility", "hidden");
      return;
    }
    const presentes = series
      .filter((serie) => serie.valores[i] !== null)
      .sort((a, b) => b.valores[i] - a.valores[i]);
    const largo = 96 + 6.4 * Math.max(8, ...presentes.map((serie) => curto(serie.nome).length));
    // the rows of a full chart come closer, so that the readout stays inside it
    const passo = Math.min(18, (ALTURA - margem.cima - 32) / Math.max(1, presentes.length));
    const alto = 30 + passo * Math.max(1, presentes.length);
    const esquerda = x(i) > LARGURA / 2 ? x(i) - largo - 10 : x(i) + 10;
    fio.setAttribute("x1", x(i));
    fio.setAttribute("x2", x(i));
    fio.setAttribute("visibility", "visible");
    leitura.replaceChildren(
      svg("rect", { class: "leitura-fundo", x: esquerda, y: margem.cima, width: largo, height: alto, rx: 4 }),
      svg("text", { class: "leitura-titulo", x: esquerda + 10, y: margem.cima + 18, text: curto(detalhes[i], 40) }),
      ...(presentes.length
        ? presentes.flatMap((serie, linha) => {
            const base = margem.cima + 36 + passo * linha;
            return [
              svg("line", { class: `serie ${classe(serie)}`, x1: esquerda + 10, x2: esquerda + 26, y1: base - 4, y2: base - 4 }),
              serie.tracejada ? null : svg("circle", { class: `ponto ${classe(serie)}`, cx: esquerda + 18, cy: base - 4, r: 3 }),
              svg("text", { class: "leitura-valor", x: esquerda + 84, y: base, "text-anchor": "end", text: porCento(serie.valores[i], 1) }),
              svg("text", { class: "leitura-nome", x: esquerda + 92, y: base, text: curto(serie.nome) }),
            ];
          })
        : [svg("text", { class: "leitura-nome", x: esquerda + 10, y: margem.cima + 36, text: "sem valores" })]),
    );
    leitura.setAttribute("visibility", "visible");
  }

  const maisPerto = (evento) => {
    const caixa = desenho.getBoundingClientRect();
    const onde = ((evento.clientX - caixa.left) / caixa.width) * LARGURA;
    const i = n === 1 ? 0 : Math.round(((onde - margem.esquerda) / largura) * (n - 1));
    return Math.max(0, Math.min(n - 1, i));
  };
  alvo.addEventListener("pointermove", (evento) => mostrar(maisPerto(evento)));
  alvo.addEventListener("pointerdown", (evento) => mostrar(maisPerto(evento)));
  alvo.addEventListener("pointerleave", () => mostrar(-1));
  desenho.addEventListener("blur", () => mostrar(-1));
  desenho.addEventListener("keydown", (evento) => {
    const passos = { ArrowLeft: -1, ArrowRight: 1 };
    if (evento.key === "Escape") mostrar(-1);
    else if (evento.key === "Home") mostrar(0);
    else if (evento.key === "End") mostrar(n - 1);
    else if (evento.key in passos) mostrar(Math.max(0, Math.min(n - 1, (atual < 0 ? n - 1 : atual) + passos[evento.key])));
    else return;
    evento.preventDefault();
  });

  const legenda =
    series.length > 1
      ? el("ul", { class: "legenda" }, series.map((serie) => el("li", {}, chave(serie), serie.nome)))
      : null;
  return el("figure", { class: "grafico" }, desenho, legenda);
}
