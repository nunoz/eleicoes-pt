// What every page of the site shares: building nodes, reading the data files
// and keeping what was chosen in the address.
// No dependencies and no requests to other hosts. Everything shown comes from
// the JSON documents under dados/, and is written to the page as text, never
// as markup.

import { fraseDeCodigos, frasesDeLigacoes } from "./logica.js";

export const raiz = document.body.dataset.raiz ?? "";
export const NOME_SEGURO = /^[A-Za-z0-9][A-Za-z0-9_-]*$/;
export const NIVEIS = {
  total: "Total",
  pais: "País",
  estrangeiro: "Estrangeiro",
  continente: "Continente",
  "pais-estrangeiro": "País",
  consulado: "Consulado",
  regiao: "Região autónoma",
  distrito: "Distrito",
  ilha: "Ilha",
  circulo: "Círculo",
  concelho: "Concelho",
  freguesia: "Freguesia",
};
export const NIVEIS_PLURAL = {
  continente: "Continentes",
  "pais-estrangeiro": "Países",
  consulado: "Consulados",
  regiao: "Regiões autónomas",
  distrito: "Distritos",
  ilha: "Ilhas",
  circulo: "Círculos",
  concelho: "Concelhos",
  freguesia: "Freguesias",
};
export const APURAMENTO = { provisorio: "provisório", definitivo: "definitivo" };
// Acts whose options are people or answers, not lists.
export const OPCAO = { PR: "Candidato", REF: "Resposta" };
const SVG = "http://www.w3.org/2000/svg";

function vestir(node, props, filhos) {
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "text") node.textContent = value;
    else if (key === "class") node.setAttribute("class", value);
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const filho of filhos.flat(Infinity)) {
    if (filho !== null && filho !== undefined && filho !== false) node.append(filho);
  }
  return node;
}

export function el(tag, props = {}, ...filhos) {
  return vestir(document.createElement(tag), props, filhos);
}

export function svg(tag, props = {}, ...filhos) {
  return vestir(document.createElementNS(SVG, tag), props, filhos);
}

export function numero(valor) {
  if (!Number.isInteger(valor)) return "—";
  return String(valor).replace(/\B(?=(\d{3})+(?!\d))/g, "\u202f");
}

/** The name of an act in a table: its date, with the whole name for whoever does not see the page. */
export function atoNaTabela(resumo, ato, href) {
  const [nome, data] = resumo.atos[ato];
  return el("a", { href, title: nome }, el("span", { class: "inteiro", text: data.split("-").reverse().join("/") }), el("span", { class: "oculto", text: ` — ${nome}` }));
}

/** A share already in percent, as pt-PT writes it. */
export function porCento(valor, casas = 2) {
  if (typeof valor !== "number" || !Number.isFinite(valor)) return "—";
  return `${valor.toFixed(casas).replace(".", ",")}\u202f%`;
}

// An address someone typed may not be a valid encoding.
export function descodificar(texto) {
  try {
    return decodeURIComponent(texto);
  } catch {
    return "";
  }
}

const documentos = new Map();

export function carregar(caminho) {
  if (!documentos.has(caminho)) {
    // An error says only the status: never the path asked for nor a piece of the file read.
    const pedido = fetch(`${raiz}dados/${caminho}`)
      .catch(() => {
        throw new Error("sem ligação");
      })
      .then((resposta) => {
        if (!resposta.ok) throw new Error(`erro ${resposta.status}`);
        return resposta.json().catch(() => {
          throw new Error("ficheiro ilegível");
        });
      });
    pedido.catch(() => documentos.delete(caminho)); // a failed request may be tried again
    documentos.set(caminho, pedido);
  }
  return documentos.get(caminho);
}

let gavetas = 0;

/**
 * A button and the side panel it opens, for a text too long for its place.
 * The panel is a popover, as the ones the pages bring: it needs no listener.
 * Returns [button, panel]; the button may go inside a paragraph, the panel may not.
 */
export function gaveta(rotulo, titulo, ...corpo) {
  gavetas += 1;
  const id = `gaveta-${gavetas}`;
  const fechar = svg("svg", { class: "icone", viewBox: "0 0 24 24", width: 18, height: 18, "aria-hidden": "true" }, svg("path", { d: "M6 6l12 12M18 6L6 18" }));
  return [
    el("button", { type: "button", class: "ligacao abre-gaveta", popovertarget: id, text: rotulo }),
    el(
      "div",
      { id, class: "gaveta", popover: true, role: "dialog", "aria-labelledby": `${id}-titulo` },
      el(
        "div",
        { class: "gaveta-topo" },
        el("p", { id: `${id}-titulo`, class: "gaveta-titulo", text: titulo }),
        el("button", { type: "button", class: "so-icone", popovertarget: id, popovertargetaction: "hide", "aria-label": "Fechar" }, fechar),
      ),
      el("div", { class: "gaveta-corpo" }, corpo),
    ),
  ];
}

// A note of a source longer than this is cut to two lines; the pages have the same measure.
const NOTA_CURTA = 220;

/** The note of a source: a long one is cut, with the whole of it a click away. */
export function notaDaFonte(texto) {
  if (texto.length <= NOTA_CURTA) return el("p", { class: "nota", text: texto });
  const [botao, painel] = gaveta("Ler a nota completa", "Nota da fonte", el("p", { text: texto }));
  return [el("div", { class: "nota longa" }, el("p", { class: "nota-corte", text: texto }), botao), painel];
}

/** Put nodes in a box in place of what it had; absent ones are left out. */
export function por(caixa, ...filhos) {
  caixa.replaceChildren(...filhos.flat(Infinity).filter((filho) => filho !== null && filho !== undefined && filho !== false));
}

const ERROS = /^(sem ligação|erro \d{3}|ficheiro ilegível)$/;

/** Say that the data could not be read, with a reason only where it is one of ours. */
export function falha(caixa, erro) {
  const motivo = ERROS.test(erro?.message ?? "") ? ` (${erro.message})` : "";
  caixa.replaceChildren(el("p", { class: "nota", text: `Não foi possível ler os dados${motivo}.` }));
}

/** What the address holds after the question mark. */
export function procura() {
  return new URLSearchParams(location.search);
}

/** Write choices to the address without loading the page again; empty ones are left out. */
export function escreverProcura(escolhas, { substituir = false, ancora = "" } = {}) {
  const params = new URLSearchParams();
  for (const [chave, valor] of Object.entries(escolhas)) {
    if (valor !== null && valor !== undefined && valor !== "") params.set(chave, valor);
  }
  const texto = params.toString();
  const destino = `${location.pathname.replace(/^\/+/, "/")}${texto ? `?${texto}` : ""}${ancora}`;
  if (substituir) history.replaceState(null, "", destino);
  else history.pushState(null, "", destino);
}

let campos = 0;

/** A labelled control; the label names it for everyone. */
export function campo(rotulo, controlo) {
  campos += 1;
  const id = controlo.id || `campo-${campos}`;
  controlo.id = id;
  return el("div", { class: "campo" }, el("label", { for: id, text: rotulo }), controlo);
}

/** A labelled choice among [value, text] pairs. */
export function escolha(rotulo, opcoes, valor, aoMudar) {
  const controlo = el(
    "select",
    {},
    opcoes.map(([codigo, texto]) => el("option", { value: codigo, selected: codigo === valor, text: texto })),
  );
  controlo.addEventListener("change", () => aoMudar(controlo.value));
  return campo(rotulo, controlo);
}

/** A labelled text box that filters as one types. */
export function caixaDeTexto(rotulo, valor, aoMudar) {
  const controlo = el("input", { type: "search", autocomplete: "off", value: valor });
  controlo.addEventListener("input", () => aoMudar(controlo.value));
  return campo(rotulo, controlo);
}

/** A labelled tick box. */
export function visto(rotulo, ligado, aoMudar) {
  const controlo = el("input", { type: "checkbox", checked: ligado });
  controlo.addEventListener("change", () => aoMudar(controlo.checked));
  campos += 1;
  controlo.id = `campo-${campos}`;
  return el("div", { class: "campo visto" }, controlo, el("label", { for: controlo.id, text: rotulo }));
}

/** Hand a text to the reader as a file; nothing leaves the page. */
export function descarregar(nome, texto) {
  const endereco = URL.createObjectURL(new Blob(["\ufeff", texto], { type: "text/csv;charset=utf-8" }));
  const ligacao = el("a", { href: endereco, download: nome });
  document.body.append(ligacao);
  ligacao.click();
  ligacao.remove();
  setTimeout(() => URL.revokeObjectURL(endereco), 1000);
}

/** How a source of an act is named next to a result, with its seal where it is not official. */
// What a history says of its territory beyond the acts: the codes it had and the territories
// it is tied to. `endereco` gives the address of the history of another territory.
export function notasDoHistorico(dados, endereco) {
  const codigos = fraseDeCodigos(dados.codigos);
  return [
    codigos ? el("p", { class: "menor", text: codigos }) : null,
    ...frasesDeLigacoes(dados.ligacoes).map((partes) =>
      el(
        "p",
        { class: "menor" },
        partes.map((parte) => {
          if (typeof parte === "string") return parte;
          const [nome, chave] = parte;
          return chave && NOME_SEGURO.test(chave) ? el("a", { href: endereco(chave), text: nome }) : nome;
        }),
      ),
    ),
  ].filter(Boolean);
}

export function fonte(resumo, ato, fonteId, pagina = `${raiz}atos/${ato}.html`) {
  const [titulo, oficial] = resumo.atos[ato]?.[4]?.[fonteId] ?? [fonteId, true];
  return [
    el("a", { href: `${pagina}#f-${String(fonteId).split("/").pop()}`, text: titulo }),
    oficial ? null : el("strong", { class: "selo", text: "fonte não oficial" }),
  ];
}
