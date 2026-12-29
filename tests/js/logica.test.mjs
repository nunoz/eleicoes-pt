// Tests of the site's pure logic, run by tests/test_sitio.py with `node --test`
// on a copy of logica.js beside this file.

import assert from "node:assert/strict";
import { test } from "node:test";

import {
  abaixo,
  abstencao,
  atribuirCores,
  barrasDoAto,
  caixaDeTodas,
  chaveDoHistorico,
  classesDoMapa,
  fraseDeCodigos,
  frasesDeLigacoes,
  lugarNoAto,
  chaveDaOpcao,
  coresDoMapa,
  nomeDaLista,
  nomeNaTabela,
  lugarNoMapa,
  semAntepassados,
  tamanhoDoMapa,
  notaDasIlhas,
  temLimites,
  contem,
  csv,
  cargoPublicado,
  cargosDerivados,
  contagemDeNomes,
  evolucao,
  graduacao,
  listasDeInicio,
  mesmaFamilia,
  maisVotada,
  nomeCorresponde,
  nomeCurto,
  opcoesDeNivel,
  ordenar,
  marcaDaTranscricao,
  ordenarNomes,
  parte,
  pesquisar,
  trilho,
  lerTerritorio,
  maisVotadas,
  ultimasPorOrgao,
  rotulosDeAtos,
} from "./logica.mjs";

test("rows are ordered by figures or by names, and a missing value goes last", () => {
  const linhas = [{ n: 2, t: "Évora" }, { n: null, t: "beja" }, { n: 10, t: "Aveiro" }];
  assert.deepEqual(ordenar(linhas, (l) => l.n).map((l) => l.n), [2, 10, null]);
  assert.deepEqual(ordenar(linhas, (l) => l.n, -1).map((l) => l.n), [10, 2, null]);
  assert.deepEqual(ordenar(linhas, (l) => l.t).map((l) => l.t), ["Aveiro", "beja", "Évora"]);
  assert.equal(linhas[0].n, 2); // the rows given are left as they were
});

test("a search ignores accents and case and wants every word", () => {
  assert.ok(contem("Vila Nova de Foz Côa", "coa VILA"));
  assert.ok(contem("Évora", ""));
  assert.ok(!contem("Évora", "evora beja"));
});

test("a share and the abstention are taken only from whole figures that agree", () => {
  assert.equal(parte(1, 4), 25);
  assert.equal(parte(null, 4), null);
  assert.equal(parte(1, 0), null);
  assert.equal(abstencao(100, 60), 40);
  assert.equal(abstencao(60, 100), null);
  assert.equal(abstencao(null, 100), null);
});

test("the most voted option says when another has as many votes", () => {
  const linha = (votos) => ["t", "T", "concelho", null, 0, 0, 0, 0, null, 0, null, votos];
  assert.deepEqual(maisVotada(linha([[3, 50, 1], [1, 20, 0]])), { opcao: 3, votos: 50, empate: false });
  assert.equal(maisVotada(linha([[3, 50, 1], [1, 50, 0]])).empate, true);
  assert.equal(maisVotada(linha([])), null);
  assert.equal(maisVotada(linha([[0, null, null]])), null);
});

test("the rows under a territory are found at any depth, without looping", () => {
  const linhas = [["a", "", "", null], ["b", "", "", "a"], ["c", "", "", "b"], ["d", "", "", "x"], ["a", "", "", "c"]];
  assert.deepEqual(abaixo(linhas, "a").map((l) => l[0]), ["b", "c"]);
  assert.deepEqual(abaixo(linhas, "d"), []);
});

test("the levels offered are named, and one that is the same as the first is not repeated", () => {
  const nomes = { continente: "Continentes", regiao: "Regiões autónomas", distrito: "Distritos", concelho: "Concelhos", freguesia: "Freguesias" };
  const opcoes = (diretos, contagem) => opcoesDeNivel(diretos, contagem, (nivel) => nomes[nivel]);
  assert.deepEqual(opcoes({ concelho: 19 }, { freguesia: 147, concelho: 19 }), [["", "Concelhos"], ["freguesia", "Freguesias"]]);
  assert.deepEqual(opcoes({ freguesia: 8 }, { freguesia: 8 }), [["", "Freguesias"]]);
  assert.deepEqual(opcoes({ distrito: 18, regiao: 2 }, { distrito: 18, regiao: 2 }), [
    ["", "Regiões autónomas e distritos"],
    ["regiao", "Regiões autónomas"],
    ["distrito", "Distritos"],
  ]);
  assert.equal(opcoes({ distrito: 18, regiao: 2, continente: 4 }, {})[0][1], "Continentes, regiões autónomas e distritos");
  // a continent may be under another: the whole level has more than what is just below
  assert.deepEqual(opcoes({ continente: 2 }, { continente: 5 }), [["", "Continentes"], ["continente", "Continentes, a todos os níveis"]]);
  assert.deepEqual(opcoes({}, {}), []);
});

test("acts of the same year are told apart by their month", () => {
  assert.deepEqual(rotulosDeAtos(["1979-12-02", "1980-10-05", "1998-06-28", "1998-11-08"]), [
    "1979",
    "1980",
    "06/1998",
    "11/1998",
  ]);
});

test("the series of a territory keep one share per act and order lists by their best", () => {
  const ato = (inscritos, votantes, votos) => ["a", "AR", inscritos, votantes, 0, 0, null, null, "f", votos];
  const serie = evolucao([
    ato(200, 100, [["A", 60, 2], ["B", 30, 1], ["A", 5, 0]]),
    ato(200, 150, [["B", 120, 3], ["C", null, 0]]),
    ato(null, 100, [["A", 10, 0]]),
  ]);
  assert.deepEqual(serie.siglas, ["B", "A"]);
  assert.deepEqual(serie.valores.get("A"), [60, null, 10]); // the most voted list of a sigla counts
  assert.deepEqual(serie.valores.get("B"), [30, 80, null]);
  assert.deepEqual(serie.abstencao, [50, 25, null]);
});

test("a series is one list, whatever sigla each source prints", () => {
  const ato = (votos) => ["a", "AR", 200, 100, 0, 0, null, null, "f", votos];
  const listas = [["partido:B.E.", "B.E."], ["grupo:x:1:MI", "MI (2013)"], ["grupo:y:1:MI", "MI (2017)"]];
  const serie = evolucao([ato([["BE", 60, 2, 0], ["MI", 5, 0, 1]]), ato([["B.E.", 30, 1, 0], ["MI", 6, 0, 2]])], listas);
  assert.deepEqual(serie.valores.get("partido:B.E."), [60, 30]);
  assert.deepEqual(serie.valores.get("grupo:x:1:MI"), [5, null]);
  assert.equal(serie.nomes.get("grupo:y:1:MI"), "MI (2017)");
});

test("an option is its identity, or what the source prints where it has none", () => {
  assert.equal(chaveDaOpcao(["BE", null, "partido:B.E.", "B.E."]), chaveDaOpcao(["B.E.", "Bloco", "partido:B.E.", "B.E."]));
  assert.notEqual(chaveDaOpcao(["I", "Um"]), chaveDaOpcao(["I", "Outro"]));
  assert.equal(nomeDaLista(["BE", null, "partido:B.E.", "B.E."]), "B.E.");
  assert.equal(nomeDaLista(["", null]), "(sem sigla)");
});

test("a table writes the sigla of the source, and the name shown of a candidate", () => {
  assert.equal(nomeNaTabela(["BE", null, "partido:B.E.", "B.E."]), "BE");
  assert.equal(nomeNaTabela(["PESSOA DE EXEMPLO", null, null, "Pessoa de Exemplo"]), "Pessoa de Exemplo");
  assert.equal(nomeNaTabela(["Outra Pessoa", null]), "Outra Pessoa");
  assert.equal(nomeNaTabela(["", null]), "(sem sigla)");
  // The name shown does not change the key, so an address that names a candidate still works.
  assert.equal(chaveDaOpcao(["PESSOA", null, null, "Pessoa"]), chaveDaOpcao(["PESSOA", null]));
});

test("the hue of an identity is that of the party, and a group has none of its own", () => {
  const cores = atribuirCores(["partido:PS", "coligacao:CDS-PP+PPD/PSD", "coligacao:PCP+PEV", "partido:L"]);
  assert.deepEqual([...cores.values()].sort(), [2, 4, 5, 8]);
  assert.equal(cores.get("coligacao:CDS-PP+PPD/PSD"), 2);
  assert.equal(cores.get("coligacao:PCP+PEV"), 8);
  assert.equal(coresDoMapa(["grupo:al-2021-09-26:110600:PS", "partido:PS"]).get("partido:PS"), 5);
});

test("a list is found by the siglas the sources print", () => {
  const grupos = [["Listas", [["BERÇO", "", 0], ["B.E.", "Bloco de Esquerda BE", -9, "", "", ["BE", "B.E."]]]]];
  assert.equal(pesquisar("be", grupos)[0][1][0][0], "B.E.");
});

test("a series keeps its hue, a known list takes its usual one, and nine do not fit", () => {
  const cores = atribuirCores(["AD", "PPD/PSD", "PS", "XYZ", "PPD/PSD.CDS-PP"]);
  assert.equal(cores.get("PPD/PSD"), 2); // by its own name before an alliance
  assert.equal(cores.get("PS"), 5);
  assert.deepEqual(new Set(cores.values()).size, 5);
  const depois = atribuirCores(["XYZ", "PS", "CH"], cores);
  assert.equal(depois.get("XYZ"), cores.get("XYZ"));
  assert.equal(depois.get("CH"), 7);
  const muitas = atribuirCores([..."abcdefghi"].map((letra) => `x${letra}`));
  assert.deepEqual([...muitas.values()], [1, 2, 3, 4, 5, 6, 7, 8, 0]);
});

test("a list had someone elected only where a source prints a seat", () => {
  const ato = (votos) => ["a", "CM", 200, 100, 0, 0, null, null, "f", votos];
  const serie = evolucao([ato([["A", 60, 2], ["B", 30, null], ["C", 10, 0]]), ato([["A", 50, null], ["C", 20, 0], ["C", 5, 1]])]);
  assert.deepEqual([...serie.eleitas], ["A", "C"]); // also by a row the series leaves out
  assert.equal(serie.pico.get("A"), 60);
});

test("the lines open with the four most voted lists of the last act that has votes by list", () => {
  const valores = new Map([["a", [60, 1, null]], ["b", [9, 30, null]], ["c", [8, 20, null]], ["d", [7, 10, null]], ["e", [6, 5, null]], ["f", [5, null, null]]]);
  assert.deepEqual(listasDeInicio({ siglas: [...valores.keys()], valores }), ["b", "c", "d", "e"]);
  assert.deepEqual(listasDeInicio({ siglas: [], valores: new Map() }), []);
});

test("a party stands out in its coalitions, and a group or a sigla only as itself", () => {
  assert.equal(mesmaFamilia("coligacao:CDS-PP+PPD/PSD", "partido:PPD/PSD"), true);
  assert.equal(mesmaFamilia("coligacao:CDS-PP+PPD/PSD", "partido:CDS"), false);
  assert.equal(mesmaFamilia("partido:PPD/PSD", "coligacao:CDS-PP+PPD/PSD"), false);
  assert.equal(mesmaFamilia("partido:PPD", "partido:PPD/PSD"), false);
  assert.equal(mesmaFamilia("grupo:al-2021|0101|GCE", "grupo:al-2017|0101|GCE"), false);
  assert.equal(mesmaFamilia("partido:PS", ""), false);
});

test("the bar of an act has its lists by votes and the small ones together, never one that stands out", () => {
  const listas = [["partido:PS", "PS"], ["partido:PAN", "PAN"], ["coligacao:PCP+PEV", "CDU"], ["partido:L", "L"]];
  const ato = (votantes, votos) => ["a", "AR", 2000, votantes, 0, 0, null, null, "f", votos];
  const linha = ato(1000, [["PCP-PEV", 100, 1, 2], ["PS", 500, 9, 0], ["PAN", 30, 0, 1], ["L", 20, null, 3], ["X", null, null, null]]);
  const { segmentos, outras } = barrasDoAto(linha, listas);
  assert.deepEqual(segmentos.map((s) => [s.sigla, s.parte]), [["PS", 50], ["PCP-PEV", 10]]);
  assert.deepEqual(outras, { n: 2, parte: 5 });
  const comPan = barrasDoAto(linha, listas, { destacada: "partido:PAN" });
  assert.deepEqual(comPan.segmentos.map((s) => [s.sigla, s.destacada]), [["PS", false], ["PCP-PEV", false], ["PAN", true], ["L", false]]);
  assert.equal(comPan.outras.n, 0); // one small list alone goes by its name
  assert.equal(barrasDoAto(ato(null, [["PS", 5, null, 0]]), listas), null);
  // a list twice in an act is two results: neither is dropped nor added to the other
  assert.deepEqual(barrasDoAto(ato(100, [["PS", 50, 1, 0], ["PS", 20, 1, 0]]), listas).segmentos.map((s) => s.parte), [50, 20]);
});

test("ticks are round and cover the largest value", () => {
  assert.deepEqual(graduacao(47.3), [0, 10, 20, 30, 40, 50]);
  assert.deepEqual(graduacao(0), [0, 1]);
  assert.ok(graduacao(100).at(-1) >= 100);
  assert.ok(graduacao(5e12).length <= 7); // a wrong figure never asks for more ticks
});

test("a table becomes text that a spreadsheet does not run", () => {
  assert.equal(
    csv(["a", "b"], [["x;y", 1], ['say "hi"', null], ["=1+1", 2], ["-A", 3]]),
    'a;b\r\n"x;y";1\r\n"say ""hi""";\r\n\'=1+1;2\r\n\'-A;3\r\n',
  );
  assert.equal(csv(["a"], [[" =1"], ["＝1"], [-5], ["B.E."]]), "a\r\n' =1\r\n'＝1\r\n-5\r\nB.E.\r\n");
});

test("a name answers a search by its last word and by the start of the others", () => {
  assert.ok(nomeCorresponde("Pessoa Fictícia Árvore", ["arv"]));
  assert.ok(nomeCorresponde("Pessoa Fictícia Árvore", ["fic", "arvore"]));
  assert.ok(!nomeCorresponde("Pessoa Fictícia Árvore", ["pessoa"]));
  assert.ok(!nomeCorresponde("Pessoa Fictícia Árvore", ["x", "arvore"]));
});

test("names follow the votes of their lists, then the source and the position", () => {
  // [sigla, effective, position, elected, source, person, name]
  const linhas = [
    ["B", true, 2, false, 0, null, "b2"],
    ["A", false, 1, null, 0, null, "a-sup"],
    ["B", true, 1, true, 0, null, "b1"],
    ["A", true, 1, true, 1, null, "a1-other"],
    ["A", true, 1, null, 0, null, "a1"],
    ["Z", null, 1, true, 0, null, "z1"],
  ];
  const ordem = ordenarNomes(linhas, new Map([["B", 90], ["A", 10]])).map((linha) => linha[6]);
  assert.deepEqual(ordem, ["b1", "b2", "a1", "a-sup", "a1-other", "z1"]);
  assert.deepEqual(ordenarNomes(linhas).map((linha) => linha[0]), ["A", "A", "A", "B", "B", "Z"]);
  assert.equal(linhas[0][6], "b2"); // the rows given are left as they were
  assert.deepEqual(contagemDeNomes(linhas), { nomes: 6, listas: 3, eleitos: 3, semDizer: 2 });
  assert.deepEqual(contagemDeNomes([]), { nomes: 0, listas: 0, eleitos: 0, semDizer: 0 });
  // a list the source does not name is one list, last among those without votes
  const semSigla = ordenarNomes([[null, null, 1, true, 0, null, "x"], ["A", null, 1, true, 0, null, "y"]]);
  assert.deepEqual(semSigla.map((linha) => linha[0]), [null, "A"]);
});

test("a derived office is shown only for a row given as elected in the first position", () => {
  const linhas = [
    ["A", null, 1, true, 0, null, "a1"],
    ["A", null, 2, true, 0, null, "a2"],
    ["B", true, 1, null, 1, null, "b1"],
  ];
  assert.deepEqual(cargosDerivados([[0, "presidente-da-camara"]], linhas), [["presidente-da-camara", linhas[0]]]);
  // a place that is not the first elected, or no row at all, says nothing
  assert.deepEqual(cargosDerivados([[1, "presidente-da-camara"], [2, "x"], [9, "x"], [-1, "x"]], linhas), []);
  assert.deepEqual(cargosDerivados([["0", "x"], [0, 1], null, "x"], linhas), []);
  assert.deepEqual(cargosDerivados(undefined, linhas), []);
  assert.deepEqual(cargosDerivados({ 0: "x" }, linhas), []);
});

test("a published office is kept only where it has a name, a list and a source", () => {
  assert.deepEqual(cargoPublicado(["Nome", "I", "Grupo", "f"]), { nome: "Nome", sigla: "I", denominacao: "Grupo", fonte: "f" });
  assert.equal(cargoPublicado(["Nome", "PS", null, "f"]).denominacao, null);
  for (const valor of [null, undefined, [], ["Nome"], ["Nome", null, null, "f"], [1, "PS", null, "f"], "Nome"]) assert.equal(cargoPublicado(valor), null);
});

test("a map gives a hue to three lists at most, the usual one where the three can be told apart", () => {
  // PS (5) and PSD (2) cannot be neighbours in their usual hues: the first keeps its own
  const cores = coresDoMapa(["PS", "PPD/PSD", "CH", "PCP-PEV"]);
  assert.equal(cores.get("PS"), 5);
  assert.equal(cores.get("CH"), 7);
  assert.equal(cores.get("PCP-PEV"), 0);
  const dadas = ["PS", "PPD/PSD", "CH"].map((sigla) => cores.get(sigla));
  assert.equal(new Set(dadas).size, 3);
  assert.ok(dadas.every((cor) => cor >= 1 && cor <= 8));
  // every pair of the hues given passes the check of any two neighbours
  const pares = new Set(["12", "13", "23", "14", "34", "15", "45", "16", "56", "27", "37", "47", "57", "67", "18", "38", "78"]);
  for (const siglas of [["PS", "PPD/PSD", "CH"], ["CH", "PS", "IL"], ["A", "B", "C"], ["PCP", "PS", "CDS"], ["PPD/PSD.CDS-PP", "CH", "X"]]) {
    const tres = [...coresDoMapa(siglas).values()].sort((a, b) => a - b);
    assert.equal(new Set(tres).size, 3);
    for (let i = 0; i < 3; i += 1) for (let j = i + 1; j < 3; j += 1) assert.ok(pares.has(`${tres[i]}${tres[j]}`), `${siglas}: ${tres}`);
  }
  assert.deepEqual([...coresDoMapa(["PPD/PSD.CDS-PP", "CH"])], [["PPD/PSD.CDS-PP", 2], ["CH", 7]]);
  assert.deepEqual([...coresDoMapa([])], []);
  // the same lists in the same order get the same hues
  assert.deepEqual([...coresDoMapa(["B", "A"])], [...coresDoMapa(["B", "A"])]);
});

test("the classes of a map have the same width in whole points and cover every share", () => {
  const { limites, de } = classesDoMapa([26.4, 38.2, 61.9, null]);
  assert.deepEqual(limites, [20, 30, 40, 50, 60, 70]);
  assert.equal(de(26.4), 0);
  assert.equal(de(61.9), 4);
  assert.equal(de(40), 2);
  assert.equal(de(null), null);
  assert.deepEqual(classesDoMapa([41.2, 43.9]).limites, [41, 42, 43, 44, 45, 46]);
  assert.deepEqual(classesDoMapa([0, 100]).limites, [0, 20, 40, 60, 80, 100]);
  assert.equal(classesDoMapa([0, 100]).de(100), 4);
  assert.deepEqual(classesDoMapa([50]).limites, [50, 51, 52, 53, 54, 55]);
  // no class goes past 100 %
  assert.deepEqual(classesDoMapa([45, 92]).limites, [0, 20, 40, 60, 80, 100]);
  assert.deepEqual(classesDoMapa([60, 91]).limites, [50, 60, 70, 80, 90, 100]);
  assert.deepEqual(classesDoMapa([97.2, 99.9]).limites, [95, 96, 97, 98, 99, 100]);
  assert.equal(classesDoMapa([97.2, 99.9]).de(99.9), 4);
  assert.equal(classesDoMapa([60, 91]).de(60), 1);
  const vazio = classesDoMapa([null, undefined]);
  assert.deepEqual(vazio.limites, []);
  assert.equal(vazio.de(10), null);
});

test("the shape of a territory is looked up by level and group, only where the act has boundaries", () => {
  const guia = { base: { 11: "2024", "PT-20": "2025" }, concelho: { 11: "2024" }, freguesia: { 11: "2024" } };
  assert.deepEqual(lugarNoMapa("110000", "distrito", guia), { edicao: "2024", doc: "base", tid: "110000" });
  assert.deepEqual(lugarNoMapa("110600", "concelho", guia), { edicao: "2024", doc: "concelho", tid: "110600" });
  assert.deepEqual(lugarNoMapa("110601", "freguesia", guia), { edicao: "2024", doc: "freguesia-11", tid: "110601" });
  assert.deepEqual(lugarNoMapa("PT-20", "regiao", guia), { edicao: "2025", doc: "base", tid: "PT-20" });
  assert.equal(lugarNoMapa("PT-30", "regiao", guia), null);
  assert.equal(lugarNoMapa("120000", "distrito", guia), null);
  assert.equal(lugarNoMapa("SG-E800000", "continente", guia), null);
  assert.equal(lugarNoMapa("110000", "distrito", null), null);
  assert.equal(lugarNoMapa("constructor", "regiao", { base: {} }), null);
  assert.equal(lugarNoMapa("__proto__", "regiao", guia), null);
});

test("a level is offered on the map only where the act has boundaries of it", () => {
  const guia = { concelho: { "01": "caop-2025" }, freguesia: {} };
  assert.equal(temLimites("concelho", guia), true);
  assert.equal(temLimites("freguesia", guia), false);
  assert.equal(temLimites("consulado", guia), false);
  assert.equal(temLimites("concelho", null), false);
});

test("a territory under another that is drawn is left out, and the box holds every shape", () => {
  const linha = (id, pai) => [id, id, "x", pai];
  const linhas = [linha("PT-20", "PT"), linha("420000", "PT-20"), linha("420100", "420000"), linha("110000", "PT")];
  const pais = new Map([["PT-20", "PT"], ["420000", "PT-20"], ["420100", "420000"], ["110000", "PT"], ["PT", null]]);
  assert.deepEqual(semAntepassados(linhas, pais).map((l) => l[0]), ["PT-20", "110000"]);
  // an ancestor that is not one of the rows hides nothing
  assert.deepEqual(semAntepassados([linhas[2], linhas[3]], pais).map((l) => l[0]), ["420100", "110000"]);
  assert.deepEqual(caixaDeTodas([[0, 0, 10, 10], [20, -10, 100, 5]], 0), [0, -10, 100, 20]);
  assert.deepEqual(caixaDeTodas([[0, 0, 100, 50]], 0.1), [-10, -10, 120, 70]);
  assert.equal(caixaDeTodas([]), null);
});

test("a map says so when its islands are not where they lie", () => {
  assert.match(notaDasIlhas(["110000", "PT-20"]), /ao lado do continente/);
  assert.match(notaDasIlhas(["110000", "310000"]), /ao lado do continente/);
  // two groups of the Azores, or the region drawn whole
  assert.match(notaDasIlhas(["430000", "420000"]), /^Os grupos de ilhas/);
  assert.match(notaDasIlhas(["PT-20"]), /^Os grupos de ilhas/);
  // one group keeps its own distances
  assert.equal(notaDasIlhas(["430100", "470100"]), null);
  assert.equal(notaDasIlhas(["310000", "320000"]), null);
  assert.equal(notaDasIlhas(["110000", "150000"]), null);
});

test("a map is as large as what it shows", () => {
  assert.equal(tamanhoDoMapa(1, "concelho"), "pequeno");
  assert.equal(tamanhoDoMapa(2, "concelho"), "medio");
  assert.equal(tamanhoDoMapa(30, "distrito"), "medio");
  assert.equal(tamanhoDoMapa(31, "distrito"), "grande");
  // the country and a region are large however few territories they have
  for (const nivel of ["total", "pais", "regiao"]) assert.equal(tamanhoDoMapa(2, nivel), "grande");
});

test("the history of a territory is found by its lineage, and some have none", () => {
  const guia = {
    freguesias: true,
    chaves: { "1991-12-31": { 280101: "410101" } },
    sem: { "1991-12-31": ["SG110650"] },
  };
  assert.equal(chaveDoHistorico(guia, "1991-12-31", "freguesia", "280101"), "410101");
  assert.equal(chaveDoHistorico(guia, "1991-12-31", "freguesia", "110601"), "110601");
  assert.equal(chaveDoHistorico(guia, "1991-12-31", "freguesia", "SG110650"), null);
  assert.equal(chaveDoHistorico(guia, "2021-12-31", "consulado", "SG-E1"), "SG-E1"); // not listed: has one
  assert.equal(chaveDoHistorico(guia, "1991-12-31", "concelho", "280100"), "280100");
  // without the lineages only the concelho and above have a history
  assert.equal(chaveDoHistorico({ freguesias: false }, "1991-12-31", "freguesia", "110601"), null);
  assert.equal(chaveDoHistorico(null, undefined, "freguesia", "110601"), null);
  assert.equal(chaveDoHistorico(null, undefined, "distrito", "110000"), "110000");
});

test("a row of a history says where it is read in its act", () => {
  const dados = { territorio: "410101", id: "410101", unidade: "PT-20" };
  assert.deepEqual(lugarNoAto(dados, new Array(10).fill(0)), { t: "410101", u: "PT-20" });
  assert.deepEqual(lugarNoAto(dados, [...new Array(10).fill(0), "280101", null]), { t: "280101", u: null });
  assert.deepEqual(lugarNoAto({ territorio: "PT" }, []), { t: "PT", u: null });
});

test("the codes and the ties of a territory are told in sentences", () => {
  assert.equal(fraseDeCodigos([["410101", 2001, 2025]]), "");
  assert.equal(fraseDeCodigos(undefined), "");
  assert.equal(
    fraseDeCodigos([["280101", 1981, 1991], ["410101", 2001, 2025], ["410102", 2030, 2030]]),
    "Códigos nas listas do INE: 280101 (1981 a 1991), 410101 (2001 a 2025), 410102 (2030).",
  );
  const frases = frasesDeLigacoes([
    [2025, "desagregado_em", "para", "010123", "União", false],
    [2013, "agregado_em", "de", "010123", "União", false],
    [2013, "agregado_em", "para", "A1", "A", false],
    [2013, "agregado_em", "para", null, "B", true],
    [2013, "agregado_em", "para", "C1", "C", false],
    [2025, "desagregado_em", "de", "X1", "X", false],
    [2013, "outra", "de", "Y1", "Y", false],
  ]);
  assert.deepEqual(frases, [
    ["Em 2013 foi agregada em ", ["União", "010123"], "."],
    ["Formada em 2013 pela agregação de ", ["A", "A1"], ", ", ["B", null], " (em parte)", " e ", ["C", "C1"], "."],
    ["Em 2025 foi separada de ", ["União", "010123"], "."],
    ["Em 2025 deu lugar a ", ["X", "X1"], "."],
  ]);
  assert.deepEqual(frasesDeLigacoes(), []);
});

test("an act has its everyday name, with the round where there were two", () => {
  assert.equal(nomeCurto("AR", "2025-05-18", "Eleição da Assembleia da República"), "Legislativas de 2025");
  assert.equal(nomeCurto("PR", "2026-02-08", "Eleição (segunda volta)"), "Presidenciais de 2026, 2.ª volta");
  assert.equal(nomeCurto("X", "2026-02-08", ""), "X de 2026");
});

test("a territory shows the latest act of each organ, not the organs it left long ago", () => {
  const datas = { a: "1975-04-25", b: "2021-09-26", c: "2025-10-12", d: "2025-05-18" };
  const linhas = [["a", "AC"], ["c", "CM"], ["b", "CM"], ["b", "AF"], ["d", "AR"]];
  const vistas = (de, anos) => ultimasPorOrgao(de, (ato) => datas[ato], anos).map((linha) => linha.join(" "));
  assert.deepEqual(vistas(linhas, 10), ["c CM", "d AR", "b AF"]);
  assert.deepEqual(vistas(linhas.slice(0, 1), 10), ["a AC"]); // a territory that is no more has its own last act
  assert.deepEqual(vistas([], 10), []);
  const doDia = ultimasPorOrgao([["c", "AF"], ["c", "CM"]], (ato) => datas[ato], 10, ["CM", "AF"]);
  assert.deepEqual(doDia.map((linha) => linha[1]), ["CM", "AF"]);
});

test("the most voted of a row says a tie and says nothing without votes", () => {
  const linha = (...votos) => [0, 0, 0, 0, 0, 0, 0, 0, 0, votos];
  assert.deepEqual(maisVotadas(linha(["A", 5, null], ["B", 3, null])), [["A", 5, null]]);
  assert.deepEqual(maisVotadas(linha(["A", 5], ["B", 5], ["C", 1])).map((o) => o[0]), ["A", "B"]);
  assert.deepEqual(maisVotadas(linha(["A", null], ["B", null])), []);
  assert.deepEqual(maisVotadas(linha(["A", 0], ["B", 0])), []);
  assert.deepEqual(maisVotadas(linha()), []);
});

test("the address of a territory may say the organ, and an old one still opens", () => {
  assert.deepEqual(lerTerritorio("#t=010100"), { tid: "010100", orgao: "" });
  assert.deepEqual(lerTerritorio("#t=010100&org=CM"), { tid: "010100", orgao: "CM" });
  assert.equal(lerTerritorio("#t="), null);
  assert.equal(lerTerritorio("#q=x"), null);
});

test("the place reached is the last heading passed and those above it", () => {
  assert.deepEqual(trilho([]), []);
  assert.deepEqual(trilho([[2, "Câmara"], [3, "Total"], [3, "País"]]), ["Câmara", "País"]);
  assert.deepEqual(trilho([[2, "Câmara"], [3, "Total"], [2, "Fontes"]]), ["Fontes"]);
});

test("a search puts the closest text first, and its group before the others", () => {
  const territorios = ["Territórios", [["Pombal", "Leiria", 10], ["Lapas", "Torres Novas", 11], ["Lisboa", "", 7], ["Lisboa", "Lisboa", 10], ["Santa Maria de Lisboa", "Lisboa", 11], ["Ajuda", "Lisboa", 11]]];
  const partidos = ["Partidos", [["PPD/PSD", "", -20], ["PS", "", -5], ["PSR", "", -9]]];
  const nomes = (grupos) => grupos.map(([titulo, itens]) => [titulo, itens.map((item) => item[0])]);
  assert.deepEqual(nomes(pesquisar("ps", [territorios, partidos])), [["Partidos", ["PS", "PSR", "PPD/PSD"]]]);
  assert.deepEqual(nomes(pesquisar("LISBOA", [territorios, partidos])), [
    ["Territórios", ["Lisboa", "Lisboa", "Santa Maria de Lisboa", "Ajuda"]],
  ]);
  assert.deepEqual(nomes(pesquisar("ajuda lisboa", [territorios])), [["Territórios", ["Ajuda"]]]);
  assert.equal(pesquisar("lisboa", [territorios], 2)[0][1].length, 2);
  assert.deepEqual(pesquisar("   ", [territorios]), []);
  assert.deepEqual(pesquisar("zzz", [territorios]), []);
});

test("a transcribed name says its page and whether it was corrected", () => {
  assert.equal(marcaDaTranscricao([2, false]), "transcrito, p. 2");
  assert.equal(marcaDaTranscricao([3, true]), "transcrito, p. 3; retificado");
  for (const nada of [null, undefined, [], ["<b>", true]]) assert.equal(marcaDaTranscricao(nada), null);
});
