// Lists and elected of a territory: the names a source gives in each list.
// Shown only on the page that asks search engines not to index it. What is
// typed or picked here stays in the page: nothing of it goes to the address.

import { NIVEIS, NIVEIS_PLURAL, NOME_SEGURO, caixaDeTexto, carregar, el, escolha, fonte, numero, por, raiz, visto } from "./base.js";
import { C, T, abaixo, cargoPublicado, cargosDerivados, contagemDeNomes, contem, marcaDaTranscricao, nomeCorresponde, ordenarNomes, semAcentos } from "./logica.js";
import { tabela } from "./tabela.js";

const TODAS = "";
const TOPO = "topo";
const TOTAL = "TOTAL"; // everything voted in the country and abroad
const PESSOA = /^p-[0-9a-f]{16}$/;
// An entry of the index of territories with names.
const I = { ID: 0, NOME: 1, NIVEL: 2, PAI: 3, DOC: 4, LISTAS: 5, NOMES: 6, ELEITOS: 7, CARGO: 8 };

const plural = (niveis) => niveis.map((nivel) => (NIVEIS_PLURAL[nivel] ?? NIVEIS[nivel] ?? nivel).toLowerCase()).join(", ");

/** The acts of the same kind that have names, as links, for an act and organ that have none. */
function outrosAtos(resumo, estado) {
  const comNomes = Object.keys(resumo.atos)
    .filter((ato) => resumo.atos[ato][2] === estado.tipo && Object.keys(resumo.atos[ato][5] ?? {}).length)
    .sort((a, b) => resumo.atos[b][1].localeCompare(resumo.atos[a][1]));
  if (!comNomes.length) return null;
  return el(
    "p",
    { class: "menor" },
    "Há listas ou eleitos nestes atos: ",
    comNomes.flatMap((ato, i) => [
      i ? ", " : null,
      el("a", { href: `${raiz}listas.html?ato=${encodeURIComponent(ato)}`, text: resumo.atos[ato][1].split("-").reverse().join("/") }),
    ]),
    ".",
  );
}

// The offices the project derives, with the article of Lei n.º 169/99 that gives each.
const CARGOS = {
  "presidente-da-camara": ["Presidente da câmara", "57.º"],
  "presidente-da-junta": ["Presidente da junta", "24.º"],
};

/** What the project derives for a territory, said apart from what the source says. */
function notasDosCargos(derivados, linhas) {
  return cargosDerivados(derivados, linhas)
    .filter(([cargo]) => Object.hasOwn(CARGOS, cargo))
    .map(([cargo, linha]) => {
      const [titulo, artigo] = CARGOS[cargo];
      return el(
        "p",
        { class: "nota" },
        el("strong", { text: `${titulo} (campo derivado pelo projeto): ` }),
        `${linha[C.NOME]}, o primeiro eleito de ${linha[C.SIGLA]}, a lista mais votada. ` +
          `Não é um dado da fonte: é o que resulta do artigo ${artigo} da Lei n.º 169/99 e dos votos e eleitos que o mapa oficial dá. ` +
          "Não diz quem tomou posse nem quem exerceu o cargo depois.",
      );
    });
}

/** The list a published office is of: the sigla and, where the source gives it, the name of the list. */
const listaDoCargo = (cargo) => (cargo.denominacao ? `${cargo.sigla} (${cargo.denominacao})` : cargo.sigla);

// The offices a source prints, by organ: what is chosen, and what the lists view says of them.
const PUBLICADOS = {
  CM: {
    titulo: "Presidente da câmara",
    por: (cargo) => `pela lista ${listaDoCargo(cargo)}`,
    so: "Deste ato só se conhece, por concelho, quem foi eleito presidente da câmara: as fontes carregadas não dão as listas de candidatos nem os restantes eleitos.",
  },
  PR: {
    titulo: "Candidato eleito Presidente da República",
    // the candidate is the list, by the name the provisional count uses
    por: () => null,
    so: "Os candidatos deste ato são as opções de voto, no resultado. Aqui mostra-se só quem o mapa oficial dá como eleito.",
  },
};

/** The one elected whom a source prints for a territory, with the source. */
function notaDoPublicado({ resumo, estado, cargo }) {
  const publicado = Object.hasOwn(PUBLICADOS, estado.org) ? PUBLICADOS[estado.org] : null;
  if (!cargo || !publicado) return null;
  return el(
    "p",
    { class: "nota" },
    el("strong", { text: `${publicado.titulo}: ` }),
    `${[cargo.nome, publicado.por(cargo)].filter(Boolean).join(", ")}, como a CNE o publica, com as maiúsculas normalizadas. ` +
      "A fonte diz quem foi eleito, e não quem exerceu o cargo depois. Fonte: ",
    fonte(resumo, estado.ato, cargo.fonte),
    ".",
  );
}

/** A row for the national total of an act that has names for it and no results. */
function linhaDoTotal(entrada) {
  const linha = [];
  linha[T.ID] = entrada[I.ID];
  linha[T.NOME] = entrada[I.NOME];
  linha[T.NIVEL] = entrada[I.NIVEL];
  linha[T.VOTOS] = [];
  return linha;
}

/** The names of one territory: filters, table and sources. */
function nomesDoTerritorio({ resumo, estado, documento, linhas, transcritas, votos }) {
  const marcas = new Map(linhas.map((linha, i) => [linha, marcaDaTranscricao(transcritas[i])]));
  const comMarca = [...marcas.values()].some(Boolean);
  const ordenadas = ordenarNomes(linhas, votos);
  const siglas = [...new Set(ordenadas.map((linha) => linha[C.SIGLA]))];
  const fontes = [...new Set(ordenadas.map((linha) => documento.fontes[linha[C.FONTE]]))];
  const total = contagemDeNomes(ordenadas);
  const comLugar = ordenadas.some((linha) => linha[C.EFETIVO] !== null);
  let lista = TODAS;
  let soEleitos = false;
  let texto = "";
  const zona = el("div");
  const conta = el("p", { class: "menor", role: "status" });

  function desenhar() {
    const palavras = semAcentos(texto).split(/\s+/).filter(Boolean);
    const visiveis = ordenadas.filter(
      (linha) =>
        (lista === TODAS || linha[C.SIGLA] === siglas[Number(lista)]) &&
        (!soEleitos || linha[C.ELEITO] === true) &&
        (!palavras.length || nomeCorresponde(linha[C.NOME], palavras)),
    );
    const colunas = [
      { titulo: "Lista", valor: (linha) => linha[C.SIGLA] || "(sem sigla)" },
      ...(comLugar
        ? [{ titulo: "Lugar", valor: (linha) => (linha[C.EFETIVO] === null ? null : linha[C.EFETIVO] ? "efetivo" : "suplente") }]
        : []),
      { titulo: "N.º", n: true, valor: (linha) => linha[C.ORDEM] },
      {
        titulo: "Nome",
        cabecalho: true,
        valor: (linha) => linha[C.NOME],
        celula: (linha) =>
          PESSOA.test(linha[C.PESSOA] ?? "")
            ? el("a", { href: `${raiz}pessoas.html#p=${linha[C.PESSOA]}`, text: linha[C.NOME] })
            : linha[C.NOME],
      },
      // empty where the source does not say who was elected
      { titulo: "Eleito", valor: (linha) => (linha[C.ELEITO] === true ? "sim" : linha[C.ELEITO] === false ? "não" : null) },
      ...(comMarca ? [{ titulo: "Origem do nome", valor: (linha) => marcas.get(linha) }] : []),
      ...(fontes.length > 1
        ? [{ titulo: "Fonte", celula: (linha) => fonte(resumo, estado.ato, documento.fontes[linha[C.FONTE]]) }]
        : []),
    ];
    const aVista = contagemDeNomes(visiveis);
    // With two sources a person may be in two rows: they are rows, not people.
    const que = fontes.length > 1 ? "linhas" : "nomes";
    const eleitos =
      total.semDizer === total.nomes ? "" : `; ${numero(aVista.eleitos)} ${fontes.length > 1 ? "com eleição" : aVista.eleitos === 1 ? "eleito" : "eleitos"}`;
    conta.textContent = `${numero(aVista.nomes)} de ${numero(total.nomes)} ${que}, em ${numero(aVista.listas)} ${aVista.listas === 1 ? "lista" : "listas"}${eleitos}.`;
    por(zona, tabela({ legenda: "Nomes das listas", colunas, linhas: visiveis, vazio: "Nenhum nome com estes filtros." }).no);
  }

  const controlos = [
    siglas.length > 1
      ? // a list is picked by its place: a source may name none, and that is not "all"
        escolha("Lista", [[TODAS, "Todas as listas"], ...siglas.map((sigla, i) => [String(i), sigla || "(sem sigla)"])], lista, (escolhida) => {
          lista = escolhida;
          desenhar();
        })
      : null,
    total.eleitos && total.eleitos < total.nomes
      ? visto("Só quem a fonte dá como eleito", soEleitos, (ligado) => {
          soEleitos = ligado;
          desenhar();
        })
      : null,
    caixaDeTexto("Nome contém", texto, (valor) => {
      texto = valor;
      desenhar();
    }),
  ];
  desenhar();
  const avisos = [
    comMarca
      ? "O mapa oficial é uma imagem: estes nomes são uma transcrição feita pelo projeto, com a página do mapa, e estão escritos como ele os imprime, salvo as maiúsculas e os marcados como retificados. Um nome que ficou em dúvida ou foi retirado a pedido não aparece."
      : null,
    total.semDizer === total.nomes ? "A fonte deste ato não diz quem foi eleito." : null,
    total.semDizer && total.semDizer < total.nomes
      ? `Para ${numero(total.semDizer)} ${total.semDizer === 1 ? "nome" : "nomes"} a fonte não diz se foram eleitos.`
      : null,
    comMarca ? null : "Os nomes estão como a fonte os escreve, com as maiúsculas normalizadas.",
    fontes.length > 1 ? "Há uma linha por nome e por fonte: quem é dado por duas fontes aparece e conta duas vezes, porque nada é fundido." : null,
  ].filter(Boolean);
  return [
    el("div", { class: "filtros", role: "group", "aria-label": "Filtros das listas" }, controlos),
    conta,
    zona,
    avisos.length ? el("p", { class: "menor", text: avisos.join(" ") }) : null,
    el(
      "p",
      { class: "fonte" },
      fontes.length > 1 ? "Fontes: " : "Fonte: ",
      fontes.flatMap((id, i) => [i ? "; " : null, fonte(resumo, estado.ato, id)]),
    ),
  ];
}

/** The sources of the offices shown in a table of territories. */
function fontesDosCargos({ resumo, estado, cargos }) {
  const ids = [...new Set([...cargos.values()].filter(Boolean).map((cargo) => cargo.fonte))];
  return el(
    "p",
    { class: "fonte" },
    ids.length > 1 ? "Fontes dos presidentes: " : "Fonte dos presidentes: ",
    ids.flatMap((id, i) => [i ? "; " : null, fonte(resumo, estado.ato, id)]),
  );
}

/** The territories under the one chosen that have names, to pick one. */
function territoriosComNomes({ resumo, estado, entradas, niveis, linha, ir }) {
  let texto = "";
  const zona = el("div");
  const conta = el("p", { class: "menor", role: "status" });
  const cargos = new Map(entradas.map((entrada) => [entrada, cargoPublicado(entrada[I.CARGO])]));
  const comCargo = [...cargos.values()].some(Boolean);
  const comLinhas = entradas.some((entrada) => entrada[I.NOMES]);
  const variosNiveis = new Set(entradas.map((entrada) => entrada[I.NIVEL])).size > 1;

  function desenhar() {
    const visiveis = entradas.filter((entrada) => contem(entrada[I.NOME], texto) || contem(cargos.get(entrada)?.nome ?? "", texto));
    const colunas = [
      {
        titulo: "Território",
        cabecalho: true,
        valor: (entrada) => entrada[I.NOME],
        celula: (entrada) => {
          const botao = el("button", { type: "button", class: "ligacao", text: entrada[I.NOME] });
          botao.addEventListener("click", () => ir({ u: entrada[I.DOC] === TOPO ? "" : entrada[I.DOC], t: entrada[I.ID] }));
          return botao;
        },
      },
      { titulo: "Em", valor: (entrada) => entrada[I.PAI] },
      ...(variosNiveis ? [{ titulo: "Nível", valor: (entrada) => NIVEIS[entrada[I.NIVEL]] ?? entrada[I.NIVEL] }] : []),
      ...(comCargo
        ? [
            { titulo: "Presidente da câmara", valor: (entrada) => cargos.get(entrada)?.nome ?? null },
            { titulo: "Eleito pela lista", valor: (entrada) => (cargos.get(entrada) ? listaDoCargo(cargos.get(entrada)) : null) },
          ]
        : []),
      ...(comLinhas
        ? [
            { titulo: "Listas", n: true, valor: (entrada) => entrada[I.LISTAS] },
            { titulo: "Linhas", n: true, valor: (entrada) => entrada[I.NOMES] },
            // empty where no source of the territory says who was elected
            { titulo: "Com eleição", n: true, valor: (entrada) => entrada[I.ELEITOS] },
          ]
        : []),
    ];
    conta.textContent = `${numero(visiveis.length)} de ${numero(entradas.length)} territórios com nomes.`;
    por(
      zona,
      tabela({
        justa: true,
        legenda: `Territórios com listas em ${linha[T.NOME]}`,
        colunas,
        linhas: visiveis,
        ordem: { coluna: 0, sentido: 1 },
        vazio: "Nenhum território com este nome.",
      }).no,
    );
  }

  desenhar();
  return [
    el("p", {
      class: "nota",
      text: comLinhas
        ? `Neste ato e órgão as fontes dão nomes por ${plural(niveis)}. Escolha um território, aqui ou nos filtros. As linhas contam um nome por fonte.`
        : PUBLICADOS[estado.org]?.so,
    }),
    el(
      "div",
      { class: "filtros", role: "group", "aria-label": "Filtro dos territórios" },
      caixaDeTexto(comCargo ? "Território ou presidente contém" : "Nome contém", texto, (valor) => {
        texto = valor;
        desenhar();
      }),
    ),
    conta,
    zona,
    ...(comCargo ? [fontesDosCargos({ resumo, estado, cargos })] : []),
  ];
}

/**
 * Fill the panel with the lists of the territory chosen. Where the names are
 * given at a wider territory (a constituency), its lists are shown; where
 * they are given below, the territories that have them are offered.
 * `atual` says whether the view asked for is still the one on the page.
 */
export async function listas({ resumo, estado, arvore, painel, ir, atual }) {
  const niveis = resumo.atos[estado.ato][5]?.[estado.org];
  if (!niveis?.length) {
    por(
      painel,
      el("p", { class: "nota", text: "As fontes carregadas não dão listas de candidatos nem eleitos para este ato e órgão." }),
      outrosAtos(resumo, estado),
    );
    return;
  }
  por(painel, el("p", { class: "menor", text: "A carregar…" }));
  const indice = await carregar(`pessoas/listas/${estado.ato}/${estado.org}/indice.json`);
  if (!atual()) return;
  const porId = new Map(indice.map((entrada) => [entrada[I.ID], entrada]));
  const { caminho, linha, doc, topo, u } = arvore;

  // The territory chosen, or the nearest one above it, that has names: the national
  // total is above every other, whether or not the act has results for it.
  const no =
    [...caminho].reverse().find((outro) => porId.has(outro[T.ID])) ??
    topo.linhas.find((outro) => outro[T.ID] === TOTAL && porId.has(TOTAL)) ??
    (porId.has(TOTAL) ? linhaDoTotal(porId.get(TOTAL)) : null);
  if (no) {
    const entrada = porId.get(no[T.ID]);
    const nome = entrada[I.DOC];
    const publicado = notaDoPublicado({ resumo, estado, cargo: cargoPublicado(entrada[I.CARGO]) });
    const acima =
      no === linha
        ? null
        : el("p", {
            class: "nota",
            text:
              no[T.ID] === TOTAL
                ? "Neste ato há um só círculo, com todo o país e o voto no estrangeiro: mostra-se quem foi eleito por ele."
                : `Neste ato e órgão as fontes dão nomes por ${plural(niveis)}: mostram-se os de ${no[T.NOME]}.`,
          });
    if (!entrada[I.NOMES]) {
      const falta = estado.org === "PR" ? PUBLICADOS.PR.so : "As fontes carregadas não dão, para este ato e órgão, as listas de candidatos nem os restantes eleitos.";
      por(painel, acima, publicado, el("p", { class: "menor", text: falta }), outrosAtos(resumo, estado));
      return;
    }
    if (nome !== TOPO && !NOME_SEGURO.test(nome)) throw new Error("ficheiro ilegível");
    const documento = await carregar(`pessoas/listas/${estado.ato}/${estado.org}/${nome}.json`);
    if (!atual()) return;
    const linhas = Object.hasOwn(documento.territorios, no[T.ID]) ? documento.territorios[no[T.ID]] : [];
    const derivados = Object.hasOwn(documento.derivados ?? {}, no[T.ID]) ? documento.derivados[no[T.ID]] : [];
    const transcritas = Object.hasOwn(documento.transcritas ?? {}, no[T.ID]) ? documento.transcritas[no[T.ID]] : [];
    // the votes of the lists there, to show the most voted first
    const origem = doc.linhas.includes(no) ? doc : topo;
    const votos = new Map(no[T.VOTOS].map((voto) => [origem.opcoes[voto[0]]?.[0], voto[1]]));
    por(
      painel,
      acima,
      publicado,
      ...notasDosCargos(derivados, linhas),
      ...nomesDoTerritorio({ resumo, estado, documento, linhas, transcritas, votos }),
    );
    return;
  }

  // Nothing here or above: the territories under it that have names.
  let entradas;
  if (u) {
    const sob = new Set(abaixo(doc.linhas, linha[T.ID]).map((outra) => outra[T.ID]));
    entradas = indice.filter((entrada) => sob.has(entrada[I.ID]));
  } else {
    const sob = new Set(abaixo(topo.linhas, linha[T.ID]).map((outra) => outra[T.ID]));
    // under a total with nothing below it, every territory of the act
    const tudo = !sob.size && linha[T.NIVEL] === "total";
    entradas = tudo ? indice : indice.filter((entrada) => sob.has(entrada[I.DOC]) || sob.has(entrada[I.ID]));
  }
  if (!entradas.length) {
    por(painel, el("p", { class: "nota", text: `Neste ato e órgão as fontes dão nomes por ${plural(niveis)}, e não há nenhum abaixo deste território.` }));
    return;
  }
  por(painel, ...territoriosComNomes({ resumo, estado, entradas, niveis, linha, ir }));
}
