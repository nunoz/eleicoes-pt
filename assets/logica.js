// Logic of the site that needs neither a page nor the network, so that it can
// be tested with `node --test`. Nothing here changes a figure of the data set:
// shares and abstention are worked out for reading only, from the figures of
// one row.

export const ORDEM_NIVEL = [
  "total",
  "pais",
  "estrangeiro",
  "continente",
  "pais-estrangeiro",
  "consulado",
  "regiao",
  "distrito",
  "ilha",
  "circulo",
  "concelho",
  "freguesia",
];

// The everyday name of each family of acts; the pages written by the package have the same ones.
const CURTOS = {
  AR: "Legislativas",
  AC: "Constituinte",
  PR: "Presidenciais",
  PE: "Europeias",
  AL: "Autárquicas",
  ALRAA: "Regionais dos Açores",
  ALRAM: "Regionais da Madeira",
  REF: "Referendo",
};

/** The everyday name of an act, with the round where there were two. */
export function nomeCurto(tipo, data, nome) {
  const volta = /\((primeira|segunda) volta\)/.exec(nome);
  return `${CURTOS[tipo] ?? tipo} de ${data.slice(0, 4)}${volta ? `, ${volta[1] === "primeira" ? "1.ª" : "2.ª"} volta` : ""}`;
}

// Positions in a row of a results document (see sitio/dados.py).
export const T = {
  ID: 0,
  NOME: 1,
  NIVEL: 2,
  PAI: 3,
  INSCRITOS: 4,
  VOTANTES: 5,
  BRANCOS: 6,
  NULOS: 7,
  MANDATOS: 8,
  FONTE: 9,
  MENSAGEM: 10,
  VOTOS: 11,
};

// The palette has eight hues, checked as a whole (docs/adr/0015, docs/adr/0036).
export const MAXIMO_DE_SERIES = 8;
export const LISTAS_DE_INICIO = 4;
// A list below this share of the voters is drawn together with the other small ones.
const MINIMO_NA_BARRA = 4;

export function semAcentos(texto) {
  return String(texto ?? "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

const vazio = (valor) => valor === null || valor === undefined || valor === "";

/** Order rows by a value; rows without it go last whatever the direction. */
export function ordenar(linhas, valor, sentido = 1) {
  return linhas
    .map((linha, i) => [linha, i, valor(linha)])
    .sort(([, i, a], [, j, b]) => {
      if (vazio(a) || vazio(b)) return vazio(a) - vazio(b) || i - j;
      const ordem =
        typeof a === "number" && typeof b === "number"
          ? a - b
          : String(a).localeCompare(String(b), "pt", { numeric: true, sensitivity: "base" });
      return sentido * ordem || i - j;
    })
    .map(([linha]) => linha);
}

/** Say whether a text has every word of a search, whatever the accents and the case. */
export function contem(texto, procura) {
  const onde = semAcentos(texto);
  return semAcentos(procura)
    .split(/\s+/)
    .filter(Boolean)
    .every((palavra) => onde.includes(palavra));
}

/**
 * Search groups of items at once. A group is [title, items] and an item
 * [text, more words to match, order, address, detail, other names]. An item answers when its text and
 * its other words have every word typed; the closer its text, or another of its
 * names, is to what was typed the sooner it comes, and the group with the closest item is first.
 */
export function pesquisar(procura, grupos, maximo = 6) {
  const alvo = semAcentos(procura).trim().replace(/\s+/g, " ");
  if (!alvo) return [];
  const distancia = (texto) => {
    const onde = semAcentos(texto);
    if (onde === alvo) return 0;
    if (onde.startsWith(alvo)) return 1;
    if (onde.split(/[^\p{L}\p{N}]+/u).some((palavra) => palavra.startsWith(alvo))) return 2;
    return contem(texto, procura) ? 3 : 4;
  };
  return grupos
    .map(([titulo, itens]) => {
      const achados = itens
        .filter((item) => contem(`${item[0]} ${item[1]}`, procura))
        .map((item) => [Math.min(...[item[0], ...(item[5] ?? [])].map(distancia)), item])
        .sort(([a, x], [b, y]) => a - b || x[2] - y[2] || x[0].localeCompare(y[0], "pt"));
      return { titulo, perto: achados[0]?.[0], itens: achados.slice(0, maximo).map(([, item]) => item) };
    })
    .filter((grupo) => grupo.itens.length)
    .sort((a, b) => a.perto - b.perto)
    .map((grupo) => [grupo.titulo, grupo.itens]);
}

/** A share in percent, or null where it cannot be taken. */
export function parte(quanto, todo) {
  if (!Number.isInteger(quanto) || !Number.isInteger(todo) || todo <= 0) return null;
  return (100 * quanto) / todo;
}

/** Electors who did not vote: only where both figures exist and agree. */
export function abstencao(inscritos, votantes) {
  if (!Number.isInteger(inscritos) || !Number.isInteger(votantes) || votantes > inscritos) return null;
  return inscritos - votantes;
}

/** The option with most votes of a row, and whether another has as many. */
export function maisVotada(linha) {
  const [primeira, segunda] = linha[T.VOTOS];
  if (!primeira || !Number.isInteger(primeira[1])) return null;
  return { opcao: primeira[0], votos: primeira[1], empate: Boolean(segunda) && segunda[1] === primeira[1] };
}

/** Every row under a territory, at any depth. */
export function abaixo(linhas, tid) {
  const porPai = new Map();
  for (const linha of linhas) {
    if (!porPai.has(linha[T.PAI])) porPai.set(linha[T.PAI], []);
    porPai.get(linha[T.PAI]).push(linha);
  }
  const achadas = [];
  const vistos = new Set([tid]);
  const fila = [tid];
  while (fila.length) {
    for (const linha of porPai.get(fila.shift()) ?? []) {
      if (vistos.has(linha[T.ID])) continue;
      vistos.add(linha[T.ID]);
      achadas.push(linha);
      fila.push(linha[T.ID]);
    }
  }
  return achadas;
}

/** Order levels from the widest to the narrowest; unknown ones last. */
// Levels whose territories keep their identifier from act to act.
const SEMPRE_COM_HISTORICO = new Set(["pais", "total", "estrangeiro", "regiao", "distrito", "ilha", "concelho"]);

// The key of the history of a territory of an act, or null where it has none. `guia` is the
// document of the lineages and `data` the date of the list of territories the act uses.
export function chaveDoHistorico(guia, data, nivel, id) {
  const chave = guia?.chaves?.[data]?.[id];
  if (chave) return chave;
  if (SEMPRE_COM_HISTORICO.has(nivel)) return id;
  if (!guia?.freguesias || (guia.sem?.[data] ?? []).includes(id)) return null;
  return id;
}

// Where a row of a history is read in its act: the territory and the unit it had there.
export function lugarNoAto(dados, linha) {
  return { t: linha[10] ?? dados.id ?? dados.territorio, u: linha[11] !== undefined ? linha[11] : (dados.unidade ?? null) };
}

// The codes a territory had in the lists of the INE, where it had more than one.
export function fraseDeCodigos(codigos = []) {
  if (codigos.length < 2) return "";
  const partes = codigos.map(([id, de, ate]) => `${id} (${de === ate ? de : `${de} a ${ate}`})`);
  return `Códigos nas listas do INE: ${partes.join(", ")}.`;
}

const INICIO_DA_LIGACAO = {
  "agregado_em|de": (ano) => `Em ${ano} foi agregada em `,
  "agregado_em|para": (ano) => `Formada em ${ano} pela agregação de `,
  "desagregado_em|de": (ano) => `Em ${ano} deu lugar a `,
  "desagregado_em|para": (ano) => `Em ${ano} foi separada de `,
};

// The sentences that say how a territory is tied to others. Each is a list of parts: a text,
// or [name, key of the history of the other territory or null]. A link is
// [year, relation, side, key, name, part only].
export function frasesDeLigacoes(ligacoes = []) {
  const grupos = new Map();
  for (const [ano, relacao, lado, chave, nome, parcial] of ligacoes) {
    const id = `${ano}|${relacao}|${lado}`;
    if (!grupos.has(id)) grupos.set(id, { ano, inicio: INICIO_DA_LIGACAO[`${relacao}|${lado}`], outros: [] });
    grupos.get(id).outros.push([nome, chave, parcial]);
  }
  return [...grupos.values()]
    .filter((grupo) => grupo.inicio)
    .sort((a, b) => a.ano - b.ano)
    .map(({ ano, inicio, outros }) => {
      const partes = [inicio(ano)];
      outros.forEach(([nome, chave, parcial], i) => {
        if (i) partes.push(i === outros.length - 1 ? " e " : ", ");
        partes.push([nome, chave ?? null]);
        if (parcial) partes.push(" (em parte)");
      });
      partes.push(".");
      return partes;
    });
}

export function ordemDoNivel(nivel) {
  const ordem = ORDEM_NIVEL.indexOf(nivel);
  return ordem < 0 ? ORDEM_NIVEL.length : ordem;
}

/**
 * What a view of the territories under one offers to show, as [value, name]:
 * first those just below it, under the name of their levels, then each whole
 * level. `diretos` are the levels of the first and how many it has of each,
 * `contagem` how many there are at each level at any depth, and `plural` gives
 * the name of a level. A level that is the same as the first is not repeated.
 */
export function opcoesDeNivel(diretos, contagem, plural) {
  const porOrdem = (niveis) => Object.keys(niveis).sort((a, b) => ordemDoNivel(a) - ordemDoNivel(b));
  const primeiros = porOrdem(diretos);
  if (!primeiros.length) return [];
  const nomes = primeiros.map((nivel, i) => (i ? plural(nivel).toLowerCase() : plural(nivel)));
  const primeira = nomes.length > 1 ? `${nomes.slice(0, -1).join(", ")} e ${nomes.at(-1)}` : nomes[0];
  const so = primeiros.length === 1 ? primeiros[0] : null;
  return [
    ["", primeira],
    ...porOrdem(contagem)
      .filter((nivel) => contagem[nivel] > 0 && !(nivel === so && contagem[nivel] === diretos[nivel]))
      .map((nivel) => [nivel, nivel === so ? `${plural(nivel)}, a todos os níveis` : plural(nivel)]),
  ];
}

/** Short labels for acts on an axis: the year, with the month where a year repeats. */
export function rotulosDeAtos(datas) {
  const porAno = new Map();
  for (const data of datas) porAno.set(data.slice(0, 4), (porAno.get(data.slice(0, 4)) ?? 0) + 1);
  return datas.map((data) => (porAno.get(data.slice(0, 4)) > 1 ? `${data.slice(5, 7)}/${data.slice(0, 4)}` : data.slice(0, 4)));
}

/**
 * The series of a territory across acts, from the rows of its history that
 * belong to one organ, oldest first. A row is [act, organ, electors, voters,
 * blank, null, seats, count, source, [[sigla, votes, seats, list], ...]],
 * where the list is a position in `listas`, the [key, name] of the history. A
 * series is one list by its key, whatever sigla each source prints; without a
 * list it goes by the sigla. `nomes` has the name of each series, the first it went by. Where a list
 * is twice in an act, its most voted row counts. `pico` has the best share of each series, and
 * `eleitas` the lists with a seat in some act: seats that are not published count as unknown.
 */
export function evolucao(linhas, listas = []) {
  const valores = new Map();
  const pico = new Map();
  const nomes = new Map();
  const eleitas = new Set();
  linhas.forEach((linha, i) => {
    for (const [impressa, votos, mandatos, posicao] of linha[9]) {
      const [sigla, nome] = listas[posicao] ?? [impressa, impressa];
      if (!nomes.has(sigla)) nomes.set(sigla, nome || "(sem sigla)");
      if (mandatos > 0) eleitas.add(sigla);
      const share = parte(votos, linha[3]);
      if (share === null) continue;
      if (!valores.has(sigla)) valores.set(sigla, new Array(linhas.length).fill(null));
      const serie = valores.get(sigla);
      if (serie[i] !== null) continue;
      serie[i] = share;
      pico.set(sigla, Math.max(pico.get(sigla) ?? 0, share));
    }
  });
  return {
    abstencao: linhas.map((linha) => parte(abstencao(linha[2], linha[3]), linha[2])),
    siglas: [...valores.keys()].sort((a, b) => pico.get(b) - pico.get(a) || a.localeCompare(b, "pt")),
    valores,
    nomes,
    pico,
    eleitas,
  };
}

/** The lists the chart of lines opens with: the most voted of the last act that has votes by list. */
export function listasDeInicio({ siglas, valores }, quantas = LISTAS_DE_INICIO) {
  const atos = Math.max(0, ...[...valores.values()].map((serie) => serie.length));
  for (let i = atos - 1; i >= 0; i -= 1) {
    const presentes = siglas.filter((sigla) => valores.get(sigla)[i] !== null);
    if (presentes.length) return presentes.sort((a, b) => valores.get(b)[i] - valores.get(a)[i]).slice(0, quantas);
  }
  return [];
}

/**
 * Whether a list stands out when another is picked: the same one, or a
 * coalition the party picked is in. A group and a sigla nothing explains are
 * only themselves (docs/adr/0033), and a party is not tied to the one it succeeded.
 */
export function mesmaFamilia(chave, destacada) {
  if (!destacada) return false;
  if (chave === destacada) return true;
  if (!destacada.startsWith("partido:") || !chave.startsWith("coligacao:")) return false;
  return chave.slice("coligacao:".length).split("+").includes(destacada.slice("partido:".length));
}

/**
 * What the bar of one act shows, from its row of the history: a segment for
 * each list, most voted first, and how many small ones are drawn together, for
 * reading only. A list that stands out is never among those. Null where the
 * voters are not known.
 */
export function barrasDoAto(linha, listas = [], { minimo = MINIMO_NA_BARRA, destacada = "" } = {}) {
  if (!Number.isInteger(linha[3]) || linha[3] <= 0) return null;
  const todos = linha[9]
    .map(([sigla, votos, mandatos, posicao]) => {
      const chave = listas[posicao]?.[0] ?? sigla ?? "";
      return { chave, sigla, votos, mandatos, parte: parte(votos, linha[3]), destacada: mesmaFamilia(chave, destacada) };
    })
    .filter((segmento) => segmento.parte > 0)
    .sort((a, b) => b.votos - a.votos);
  const pequenos = todos.filter((segmento) => segmento.parte < minimo && !segmento.destacada);
  if (pequenos.length < 2) return { segmentos: todos, outras: { n: 0, parte: 0 } };
  return {
    segmentos: todos.filter((segmento) => !pequenos.includes(segmento)),
    outras: { n: pequenos.length, parte: pequenos.reduce((soma, segmento) => soma + segmento.parte, 0) },
  };
}

// The hue a well-known list is drawn in, where it is free: the position in
// the palette of the charts, which is checked as a whole (docs/adr/0015).
const PREFERIDA = new Map([
  ["ps", 5],
  ["ppd/psd", 2],
  ["psd", 2],
  ["ppd", 2],
  ["ad", 2],
  ["pcp", 8],
  ["pcp-pev", 8],
  ["cdu", 8],
  ["apu", 8],
  ["fepu", 8],
  ["cds", 1],
  ["cds-pp", 1],
  ["ch", 7],
  ["il", 3],
  ["l", 4],
  ["pan", 6],
]);

const ORDEM_PREFERIDA = [...PREFERIDA.keys()];

/**
 * The list an option of a results document is, [sigla, denomination, key, name]:
 * its identity, where it has one, or what the source prints. Two spellings of
 * a party are one list, and one sigla in two concelhos may be two.
 */
export const chaveDaOpcao = (opcao) => opcao[2] ?? JSON.stringify(opcao.slice(0, 2));

/** The name of that list, the same in every territory. */
export const nomeDaLista = (opcao) => opcao[3] || opcao[0] || "(sem sigla)";

/** What a table of results writes: the sigla of the source, or the name of a candidate, which has no key. */
export const nomeNaTabela = (opcao) => (opcao[2] ? opcao[0] : opcao[3]) || opcao[0] || "(sem sigla)";

// The usual hue of a list and how strong its claim to it is: a list by its
// own name before an alliance, and the names in the order above. A list comes
// by its sigla or by its key: the parties of a coalition are in the order they
// were registered, so its hue is that of the one that comes first above. A
// group, or a sigla nothing explains, has none, even one that reads "PS".
function preferida(lista) {
  const [, tipo, resto] = /^(partido|coligacao|grupo|sigla):(.*)$/s.exec(lista) ?? [null, "", lista];
  if (tipo === "grupo" || tipo === "sigla") return { cor: 0, vez: Infinity };
  const nome = semAcentos(resto).trim();
  const partes = tipo ? nome.split("+") : nome.split(".").slice(0, 1);
  const [chave, aliada] = PREFERIDA.has(nome) ? [nome, 0] : [ORDEM_PREFERIDA.find((outra) => partes.includes(outra)), 1];
  if (!chave) return { cor: 0, vez: Infinity };
  return { cor: PREFERIDA.get(chave), vez: aliada * ORDEM_PREFERIDA.length + ORDEM_PREFERIDA.indexOf(chave) };
}

/** The hue a list is known by, or 0: it may repeat, so it is only for a mark with the name written on it. */
export const corHabitual = (lista) => preferida(lista).cor;

/**
 * Give each series a position in the palette, 1 to 8. A series keeps the
 * position it had; a well-known list takes its usual hue where it is free; the
 * others take the free positions in order. Past eight, a series gets none (0).
 */
export function atribuirCores(siglas, anteriores = new Map()) {
  const cores = new Map();
  const usadas = new Set();
  const dar = (sigla, cor) => {
    if (!cor || usadas.has(cor) || cores.has(sigla)) return;
    cores.set(sigla, cor);
    usadas.add(cor);
  };
  for (const sigla of siglas) dar(sigla, anteriores.get(sigla));
  const comVez = siglas.map((sigla) => [sigla, preferida(sigla)]).sort((x, y) => x[1].vez - y[1].vez);
  for (const [sigla, { cor }] of comVez) dar(sigla, cor);
  for (const sigla of siglas) {
    for (let cor = 1; cor <= MAXIMO_DE_SERIES && !cores.has(sigla); cor += 1) dar(sigla, cor);
    if (!cores.has(sigla)) cores.set(sigla, 0);
  }
  return cores;
}

/** Round ticks from zero that cover a largest value. */
export function graduacao(maior) {
  const alvo = Math.max(maior, 1);
  // past the round steps the step grows with the value: a wrong figure never asks for more ticks
  const passo = [1, 2, 5, 10, 20, 25, 50].find((p) => alvo / p <= 5) ?? Math.ceil(alvo / 5);
  const marcas = [];
  for (let marca = 0; marca < alvo + passo; marca += passo) marcas.push(marca);
  return marcas;
}

/**
 * A table as CSV text for a spreadsheet: `;` between cells, as pt-PT
 * spreadsheets expect. A text that a spreadsheet would run as a formula gets
 * an apostrophe before it, also behind spaces or in full-width signs. A text
 * read by a program that splits cells on commas is not covered.
 */
export function csv(cabecalhos, linhas) {
  const celula = (valor) => {
    if (vazio(valor)) return "";
    if (typeof valor === "number") return String(valor);
    let texto = String(valor);
    if (/^[\s\u0000]*[=+\-@＝＋－＠]/.test(texto)) texto = `'${texto}`;
    return /[";\n\r]/.test(texto) ? `"${texto.replace(/"/g, '""')}"` : texto;
  };
  return [cabecalhos, ...linhas].map((linha) => linha.map(celula).join(";")).join("\r\n") + "\r\n";
}

/**
 * Say whether a name answers a search by name: the last word typed starts the
 * last word of the name, and every other word typed starts some word of it.
 */
export function nomeCorresponde(nome, palavras) {
  const partes = semAcentos(nome).split(/\s+/).filter(Boolean);
  const ultima = palavras[palavras.length - 1] ?? "";
  return (
    (partes[partes.length - 1] ?? "").startsWith(ultima) &&
    palavras.slice(0, -1).every((palavra) => partes.some((parte) => parte.startsWith(palavra)))
  );
}

// Positions in a row of a lists document: one name a source gives in a list.
export const C = { SIGLA: 0, EFETIVO: 1, ORDEM: 2, ELEITO: 3, FONTE: 4, PESSOA: 5, NOME: 6 };

/**
 * Names in the order a ballot would give them: the lists by their votes
 * (`votos` maps a sigla to its votes; lists without votes come last, by
 * sigla), then the source, the effective before the alternates, the position.
 */
export function ordenarNomes(linhas, votos = new Map()) {
  const dosVotos = (sigla) => (Number.isInteger(votos.get(sigla)) ? votos.get(sigla) : -1);
  return [...linhas].sort(
    (a, b) =>
      dosVotos(b[C.SIGLA]) - dosVotos(a[C.SIGLA]) ||
      String(a[C.SIGLA] ?? "").localeCompare(String(b[C.SIGLA] ?? ""), "pt") ||
      a[C.FONTE] - b[C.FONTE] ||
      Number(a[C.EFETIVO] === false) - Number(b[C.EFETIVO] === false) ||
      (a[C.ORDEM] ?? 0) - (b[C.ORDEM] ?? 0),
  );
}

/** What is said of a name typed from the image of a map: the page, and whether it was corrected. */
export function marcaDaTranscricao(marca) {
  if (!Array.isArray(marca) || !Number.isInteger(marca[0])) return null;
  return `transcrito, p. ${marca[0]}${marca[1] === true ? "; retificado" : ""}`;
}

/** How many rows, lists and rows given as elected there are, and for how many the source does not say. */
export function contagemDeNomes(linhas) {
  return {
    nomes: linhas.length,
    listas: new Set(linhas.map((linha) => linha[C.SIGLA])).size,
    eleitos: linhas.filter((linha) => linha[C.ELEITO] === true).length,
    semDizer: linhas.filter((linha) => linha[C.ELEITO] !== true && linha[C.ELEITO] !== false).length,
  };
}

/**
 * The rows the project derives an office for, as [office, row]: an entry is
 * kept only where it points at a row given as elected in the first position.
 */
export function cargosDerivados(derivados, linhas) {
  if (!Array.isArray(derivados)) return [];
  return derivados
    .filter((entrada) => Array.isArray(entrada) && Number.isInteger(entrada[0]) && typeof entrada[1] === "string")
    .map(([lugar, cargo]) => [cargo, linhas[lugar]])
    .filter(([, linha]) => Array.isArray(linha) && linha[C.ELEITO] === true && linha[C.ORDEM] === 1);
}

/** The office a source prints for a territory, of an entry of the index; null where there is none. */
export function cargoPublicado(valor) {
  if (!Array.isArray(valor) || typeof valor[0] !== "string" || typeof valor[1] !== "string" || typeof valor[3] !== "string") return null;
  return { nome: valor[0], sigla: valor[1], denominacao: typeof valor[2] === "string" ? valor[2] : null, fonte: valor[3] };
}

// --- Maps -----------------------------------------------------------------------

// The positions of the palette that can be told apart whatever two of them
// touch, in the light and in the dark page: on a map any two territories may be
// neighbours, and no four of the eight hues pass that check (docs/adr/0017).
const TRIOS = [
  [1, 2, 3],
  [1, 3, 4],
  [1, 4, 5],
  [1, 5, 6],
  [2, 3, 7],
  [3, 4, 7],
  [4, 5, 7],
  [5, 6, 7],
  [1, 3, 8],
  [3, 7, 8],
];
export const MAXIMO_NO_MAPA = 3;
export const CLASSES_DO_MAPA = 5;

/**
 * Give the lists of a map a position in the palette. `siglas` come with the
 * one that wins most territories first; the first three get a hue, the usual
 * one of the list where the three can be told apart with it, and the others
 * get none (0).
 */
export function coresDoMapa(siglas) {
  const primeiras = siglas.slice(0, MAXIMO_NO_MAPA);
  let melhor = null;
  for (const trio of TRIOS) {
    const dadas = new Map();
    let pontos = 0;
    primeiras.forEach((sigla, i) => {
      const { cor } = preferida(sigla);
      if (!trio.includes(cor) || [...dadas.values()].includes(cor)) return;
      dadas.set(sigla, cor);
      pontos += 2 ** (MAXIMO_NO_MAPA - i);
    });
    const livres = trio.filter((cor) => ![...dadas.values()].includes(cor));
    for (const sigla of primeiras) if (!dadas.has(sigla)) dadas.set(sigla, livres.shift());
    if (!melhor || pontos > melhor.pontos) melhor = { pontos, dadas };
  }
  return new Map(siglas.map((sigla) => [sigla, melhor?.dadas.get(sigla) ?? 0]));
}

/**
 * Classes of equal width, in whole percentage points, that cover shares given
 * in percent (as `parte` gives them). Gives the bounds of the classes and the
 * class of a share, from 0.
 */
export function classesDoMapa(partes) {
  const pontos = partes.filter((valor) => Number.isFinite(valor));
  if (!pontos.length) return { limites: [], de: () => null };
  const menor = Math.min(...pontos);
  const maior = Math.max(...pontos);
  let passo = 1;
  let base = Math.floor(menor);
  for (const p of [1, 2, 5, 10, 20]) {
    passo = p;
    base = Math.floor(menor / p) * p;
    // a share never passes 100 %: the classes end there at most
    if (maior <= 100) base = Math.max(0, Math.min(base, 100 - p * CLASSES_DO_MAPA));
    if (base + p * CLASSES_DO_MAPA >= maior) break;
  }
  const limites = Array.from({ length: CLASSES_DO_MAPA + 1 }, (_, i) => base + i * passo);
  const de = (valor) =>
    Number.isFinite(valor) ? Math.max(0, Math.min(CLASSES_DO_MAPA - 1, Math.floor((valor - base) / passo))) : null;
  return { limites, de };
}

const MAPA_GRANDE = new Set(["total", "pais", "regiao"]);
const MUITOS_NO_MAPA = 30;
const CAMADA = { regiao: "base", distrito: "base", ilha: "base", concelho: "concelho", freguesia: "freguesia" };

/**
 * Where the shape of a territory is: the edition, the document and the code,
 * or null where the act has no boundaries for it. `guia` is the map guide of
 * the act: layer -> group -> edition.
 */
export function lugarNoMapa(tid, nivel, guia) {
  const camada = CAMADA[nivel];
  if (!camada || typeof tid !== "string" || tid.length < 2) return null;
  const grupo = nivel === "regiao" ? tid : tid.slice(0, 2);
  const grupos = guia?.[camada];
  if (!grupos || !Object.hasOwn(grupos, grupo)) return null;
  return { edicao: grupos[grupo], doc: camada === "freguesia" ? `freguesia-${grupo}` : camada, tid };
}

/** Whether an act has boundaries of a level, for any of its territories. */
export function temLimites(nivel, guia) {
  const grupos = CAMADA[nivel] ? guia?.[CAMADA[nivel]] : null;
  return Boolean(grupos) && Object.keys(grupos).length > 0;
}

/** Leave out the rows that have another of the rows above them: its shape covers theirs. */
export function semAntepassados(linhas, pais) {
  const ids = new Set(linhas.map((linha) => linha[T.ID]));
  return linhas.filter((linha) => {
    let pai = linha[T.PAI];
    for (let passos = 0; pai !== null && pai !== undefined && passos < 12; passos += 1) {
      if (ids.has(pai)) return false;
      pai = pais.get(pai);
    }
    return true;
  });
}

/** The box that holds every box given ([x0, y0, x1, y1]), with a margin around it. */
export function caixaDeTodas(caixas, margem = 0.03) {
  if (!caixas.length) return null;
  const x0 = Math.min(...caixas.map((c) => c[0]));
  const y0 = Math.min(...caixas.map((c) => c[1]));
  const x1 = Math.max(...caixas.map((c) => c[2]));
  const y1 = Math.max(...caixas.map((c) => c[3]));
  const folga = Math.max(x1 - x0, y1 - y0, 1) * margem;
  return [x0 - folga, y0 - folga, x1 - x0 + 2 * folga, y1 - y0 + 2 * folga];
}

/**
 * How large a map is drawn: "grande" for the country, a region or many territories, "medio" for the
 * territories of a district or a concelho, "pequeno" for one alone. `nivel` is that of the territory
 * whose map it is.
 */
export function tamanhoDoMapa(quantos, nivel) {
  if (quantos > MUITOS_NO_MAPA || MAPA_GRANDE.has(nivel)) return "grande";
  return quantos > 1 ? "medio" : "pequeno";
}

// The groups the pipeline lays out on the sheet (GRUPOS in geografia.py), by the start of the code.
const GRUPOS_DE_ILHAS = [
  [/^4[89]/, ["ocidental"]],
  [/^4[3-7]/, ["central"]],
  [/^4[12]/, ["oriental"]],
  [/^PT-20$/, ["ocidental", "central", "oriental"]],
  [/^(?:3|PT-30$)/, ["madeira"]],
];

/** What a map of the territories `ids` must say of where its islands are drawn, or null. */
export function notaDasIlhas(ids) {
  const grupos = new Set(ids.flatMap((id) => GRUPOS_DE_ILHAS.find(([codigo]) => codigo.test(id))?.[1] ?? ["continente"]));
  if (grupos.size < 2) return null;
  return grupos.has("continente")
    ? "As ilhas estão ao lado do continente, com os grupos mais próximos do que são, à mesma escala e fora da sua posição. "
    : "Os grupos de ilhas estão mais próximos do que são, à mesma escala e fora da sua posição. ";
}

/** Of the headings already passed ([level, text], in the order of the page), those that hold the place reached. */
export function trilho(passados) {
  const partes = [];
  for (const [nivel, texto] of passados) {
    while (partes.length && partes[partes.length - 1][0] >= nivel) partes.pop();
    partes.push([nivel, texto]);
  }
  return partes.map(([, texto]) => texto);
}

/**
 * The latest act of each organ in a history, newest first, leaving out the organs whose latest act
 * is `anos` years or more before the newest of all: what a territory last voted for, not what it
 * once did. `dataDe` gives the date of an act, and `ordem` the organs as those of one day are shown.
 */
export function ultimasPorOrgao(linhas, dataDe, anos, ordem = []) {
  const ultimas = new Map();
  for (const linha of linhas) {
    const outra = ultimas.get(linha[1]);
    if (!outra || dataDe(linha[0]) > dataDe(outra[0])) ultimas.set(linha[1], linha);
  }
  const ano = (linha) => Number(dataDe(linha[0]).slice(0, 4));
  const maior = Math.max(0, ...[...ultimas.values()].map(ano));
  return [...ultimas.values()]
    .filter((linha) => maior - ano(linha) < anos)
    .sort((a, b) => dataDe(b[0]).localeCompare(dataDe(a[0])) || ordem.indexOf(a[1]) - ordem.indexOf(b[1]));
}

/** The option or options with most votes in a row of a history; none where no votes are known. */
export function maisVotadas(linha) {
  const votos = linha[9].filter((opcao) => Number.isInteger(opcao[1]) && opcao[1] > 0);
  const maximo = Math.max(0, ...votos.map((opcao) => opcao[1]));
  return votos.filter((opcao) => opcao[1] === maximo);
}

/** What the address says of a territory: its key and, where one was chosen, the organ in view. */
export function lerTerritorio(ancora) {
  const partes = /^#t=([^&]+)(?:&org=([A-Z]+))?$/.exec(ancora);
  return partes ? { tid: partes[1], orgao: partes[2] ?? "" } : null;
}
