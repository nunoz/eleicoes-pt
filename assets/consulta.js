// Consultation of one act: filters in one row, the figures of the territory
// chosen, and three views of it (its votes, the territories under it, and its
// history across acts). What is chosen lives in the address.

import {
  APURAMENTO,
  NIVEIS,
  NIVEIS_PLURAL,
  NOME_SEGURO,
  OPCAO,
  atoNaTabela,
  caixaDeTexto,
  carregar,
  descarregar,
  descodificar,
  el,
  escolha,
  escreverProcura,
  falha,
  fonte,
  notasDoHistorico,
  notaDaFonte,
  numero,
  por,
  porCento,
  procura,
  raiz,
} from "./base.js";
import { barras, notaDasBarras } from "./barras.js";
import { escolhaDeListas } from "./etiquetas.js";
import { barra, linhas as graficoDeLinhas } from "./grafico.js";
import { listas } from "./listas.js";
import { mapa } from "./mapa.js";
import {
  T,
  abaixo,
  abstencao,
  atribuirCores,
  chaveDaOpcao,
  nomeDaLista,
  nomeNaTabela,
  chaveDoHistorico,
  contem,
  csv,
  evolucao,
  listasDeInicio,
  lugarNoAto,
  maisVotada,
  opcoesDeNivel,
  ordemDoNivel,
  parte,
  rotulosDeAtos,
} from "./logica.js";
import { tabela } from "./tabela.js";

const MAPA = "mapa";
const SEPARADORES = [
  ["resultados", "Resultados"],
  ["territorios", "Territórios"],
  [MAPA, "Mapa"],
  ["evolucao", "Evolução"],
];
// The view of names lives on a page of its own, which asks not to be indexed.
const LISTAS = "listas";
const TENDENCIA = "tendencia";
const RAIZ_PREFERIDA = ["TOTAL", "PT"];
const TODOS = "";

const EMPATE = "(empate)";
const nomeDaOpcao = (opcao) => `${nomeDaLista(opcao)}${opcao[1] ? ` — ${opcao[1]}` : ""}`;

// A control is found again after the view is redrawn by its label and its place among those with it.
function guardarFoco(caixa) {
  const ativo = document.activeElement;
  if (!ativo || !caixa.contains(ativo)) return null;
  if (ativo.id.startsWith("aba-")) return { id: ativo.id };
  const rotulo = ativo.labels?.[0]?.textContent ?? "";
  const iguais = [...caixa.querySelectorAll(ativo.tagName)].filter((outro) => (outro.labels?.[0]?.textContent ?? "") === rotulo);
  return rotulo ? { etiqueta: ativo.tagName, rotulo, indice: iguais.indexOf(ativo) } : null;
}

function reporFoco(caixa, foco) {
  if (!foco) return;
  const alvo = foco.id
    ? document.getElementById(foco.id)
    : [...caixa.querySelectorAll(foco.etiqueta)].filter((outro) => (outro.labels?.[0]?.textContent ?? "") === foco.rotulo)[foco.indice];
  alvo?.focus({ preventScroll: true });
}

function ligacaoPara(pagina, escolhas) {
  const params = new URLSearchParams(Object.entries(escolhas).filter(([, valor]) => valor));
  const texto = params.toString();
  return texto ? `${pagina}?${texto}` : pagina;
}

export async function consulta(caixa) {
  const resumo = await carregar("atos.json");
  const conhecido = (ato) => typeof ato === "string" && Object.hasOwn(resumo.atos, ato);
  const fixo = conhecido(caixa.dataset.ato) ? caixa.dataset.ato : "";
  const comNomes = caixa.dataset.nomes === "sim";
  const temListas = (ato, org) => Boolean(resumo.atos[ato][5]?.[org]?.length);
  const maisRecentes = Object.keys(resumo.atos).sort((a, b) => resumo.atos[b][1].localeCompare(resumo.atos[a][1]));
  // The page of names offers the acts that have names, where any has.
  const dosNomes = maisRecentes.filter((ato) => resumo.atos[ato][3].some((org) => temListas(ato, org)));
  const porData = comNomes && dosNomes.length ? dosNomes : maisRecentes;
  const tipos = resumo.tipos.filter(([codigo]) => porData.some((ato) => resumo.atos[ato][2] === codigo));
  const atosDe = (tipo) => porData.filter((ato) => resumo.atos[ato][2] === tipo);
  // On the page of names the consultation shows the lists; on any other, that view is a link to it.
  const pagina = fixo ? `${raiz}atos/${fixo}.html` : comNomes ? `${raiz}listas.html` : `${raiz}consulta.html`;
  // An act has a map where its territories are those of an edition of the administrative map.
  const temMapa = (ato) => Boolean(resumo.atos[ato][6]?.length);
  const separadores = (estado) => {
    const vistas = SEPARADORES.filter(([id]) => id !== MAPA || temMapa(estado.ato));
    return comNomes || temListas(estado.ato, estado.org) ? [...vistas, [LISTAS, "Listas e eleitos"]] : vistas;
  };
  // Where the options are people (candidates for President), the one picked is kept here and not in the address.
  const naMemoria = { ato: "", lista: "" };
  // Lists picked for the chart of each territory and organ, kept while the page lives.
  const escolhidas = new Map();
  let vez = 0;

  function lerEstado() {
    const p = procura();
    let ato = fixo || p.get("ato") || "";
    if (!conhecido(ato) || !porData.includes(ato)) ato = atosDe(p.get("tipo"))[0] ?? porData[0];
    const [, , tipo, orgaos] = resumo.atos[ato];
    return {
      ato,
      tipo,
      org: orgaos.includes(p.get("org")) ? p.get("org") : orgaos[0],
      u: p.get("u") ?? "",
      t: p.get("t") ?? "",
      sep: comNomes
        ? LISTAS
        : SEPARADORES.some(([id]) => id === p.get("sep") && (id !== MAPA || temMapa(ato)))
          ? p.get("sep")
          : "resultados",
      niv: p.get("niv") ?? "",
      med: p.get("med") === "abs" ? "abs" : "",
      vis: p.get("vis") === TENDENCIA ? TENDENCIA : "",
      lista: tipo in OPCAO ? (naMemoria.ato === ato ? naMemoria.lista : "") : (p.get("lista") ?? ""),
    };
  }

  const endereco = (estado) => ({
    ato: fixo ? "" : estado.ato,
    org: resumo.atos[estado.ato][3].length > 1 ? estado.org : "",
    u: estado.u,
    t: estado.t,
    sep: estado.sep === "resultados" || estado.sep === LISTAS ? "" : estado.sep,
    niv: estado.niv,
    med: estado.sep === MAPA ? estado.med : "",
    vis: estado.sep === "evolucao" ? estado.vis : "",
    lista: estado.tipo in OPCAO ? "" : estado.lista,
  });

  function ir(mudancas, substituir = false, foco = guardarFoco(caixa)) {
    const novo = { ...lerEstado(), ...mudancas };
    if (conhecido(novo.ato)) novo.tipo = resumo.atos[novo.ato][2];
    Object.assign(naMemoria, { ato: novo.ato, lista: novo.tipo in OPCAO ? novo.lista : "" });
    if ((novo.sep === LISTAS) !== comNomes) {
      // the names are on their own page, and the other views are not on it
      const destino = { ...endereco(novo), ato: novo.ato, niv: "", med: "", vis: "", lista: "" };
      location.assign(ligacaoPara(`${raiz}${novo.sep === LISTAS ? "listas" : "consulta"}.html`, destino));
      return;
    }
    escreverProcura(endereco(novo), { substituir });
    mostrar(foco).catch((erro) => falha(caixa, erro));
  }

  // --- Filters -------------------------------------------------------------

  function filtros(estado, arvore) {
    const campos = [];
    if (!fixo) {
      campos.push(
        escolha("Eleição", tipos, estado.tipo, (tipo) => ir({ ato: atosDe(tipo)[0], lista: TODOS })),
        escolha(
          "Ato",
          atosDe(estado.tipo).map((ato) => [ato, resumo.atos[ato][1].split("-").reverse().join("/")]),
          estado.ato,
          (ato) => ir({ ato, lista: TODOS }),
        ),
      );
    }
    const orgaos = resumo.atos[estado.ato][3];
    if (orgaos.length > 1) {
      campos.push(
        escolha(
          "Órgão",
          orgaos.map((orgao) => [orgao, resumo.orgaos[orgao] ?? orgao]),
          estado.org,
          (org) => ir({ org, lista: TODOS }),
        ),
      );
    }
    const { caminho, raizes, filhos, destino } = arvore;
    const nivelDe = (opcoes) => {
      const niveis = new Set(opcoes.map((linha) => linha[T.NIVEL]));
      return niveis.size === 1 ? (NIVEIS[[...niveis][0]] ?? "Território") : "Território";
    };
    const pares = (opcoes) => opcoes.map((linha) => [linha[T.ID], linha[T.NOME]]);
    if (raizes.length > 1) {
      campos.push(escolha("Âmbito", pares(raizes), caminho[0][T.ID], (tid) => ir({ ...destino(tid), niv: TODOS })));
    }
    caminho.forEach((no, i) => {
      const opcoes = filhos(no[T.ID]);
      if (!opcoes.length) return;
      const seguinte = caminho[i + 1];
      campos.push(
        escolha(nivelDe(opcoes), [[TODOS, "— todos —"], ...pares(opcoes)], seguinte ? seguinte[T.ID] : TODOS, (tid) =>
          ir({ ...destino(tid || no[T.ID]), niv: TODOS }),
        ),
      );
    });
    return el("div", { class: "filtros lateral", role: "group", "aria-label": "Filtros" }, campos);
  }

  // --- Figures of the territory ---------------------------------------------

  function indicadores(linha) {
    const inscritos = linha[T.INSCRITOS];
    const votantes = linha[T.VOTANTES];
    const fora = abstencao(inscritos, votantes);
    const cartoes = [
      ["Inscritos", inscritos, null],
      ["Votantes", votantes, parte(votantes, inscritos), "dos inscritos"],
      ["Abstenção", fora, parte(fora, inscritos), "dos inscritos"],
      ["Brancos", linha[T.BRANCOS], parte(linha[T.BRANCOS], votantes), "dos votantes"],
      ["Nulos", linha[T.NULOS], parte(linha[T.NULOS], votantes), "dos votantes"],
      ["Mandatos", linha[T.MANDATOS], null],
    ].filter(([nome, valor]) => valor !== null || nome === "Inscritos" || nome === "Votantes");
    return el(
      "dl",
      { class: "indicadores" },
      cartoes.map(([nome, valor, share, de]) =>
        el(
          "div",
          { class: "cartao" },
          el("dt", { text: nome }),
          el("dd", {}, numero(valor), share === null || share === undefined ? null : el("span", { class: "menor", text: ` ${porCento(share)} ${de}` })),
        ),
      ),
    );
  }

  const linhaDaFonte = (estado, doc, linha) =>
    el("p", { class: "fonte" }, "Fonte: ", fonte(resumo, estado.ato, doc.fontes[linha[T.FONTE]], fixo ? "" : undefined));

  const botaoCsv = (nome, cabecalhos, dar) => {
    const botao = el("button", { type: "button", text: "Descarregar (CSV)" });
    botao.addEventListener("click", () => descarregar(nome, csv(cabecalhos, dar())));
    return botao;
  };

  // --- Votes of the territory -------------------------------------------------

  function resultados(estado, doc, linha) {
    const votos = linha[T.VOTOS];
    const rotulo = OPCAO[estado.tipo] ?? "Lista";
    const comMandatos = votos.some((voto) => voto[2] !== null);
    const maior = Math.max(1, ...votos.map((voto) => (Number.isInteger(voto[1]) ? voto[1] : 0)));
    const opcao = (voto) => doc.opcoes[voto[0]] ?? ["", null];
    const { no, linhas } = tabela({
      legenda: `Votos em ${linha[T.NOME]}`,
      vazio: "A fonte não dá votos para este território.",
      colunas: [
        {
          titulo: rotulo,
          cabecalho: true,
          valor: (voto) => nomeNaTabela(opcao(voto)),
          celula: (voto) => {
            const [, denominacao] = opcao(voto);
            return [nomeNaTabela(opcao(voto)), denominacao ? el("span", { class: "menor", text: ` ${denominacao}` }) : null];
          },
        },
        { titulo: "Votos", n: true, valor: (voto) => voto[1] },
        {
          titulo: "% dos votantes",
          n: true,
          valor: (voto) => parte(voto[1], linha[T.VOTANTES]),
          celula: (voto) => porCento(parte(voto[1], linha[T.VOTANTES])),
        },
        { titulo: "Barra dos votos", oculto: true, celula: (voto) => (Number.isInteger(voto[1]) ? barra(voto[1] / maior) : null) },
        ...(comMandatos ? [{ titulo: "Mandatos", n: true, valor: (voto) => voto[2] }] : []),
      ],
      linhas: votos,
    });
    return [
      linha[T.MENSAGEM] ? notaDaFonte(linha[T.MENSAGEM]) : null,
      no,
      el(
        "div",
        { class: "ferramentas" },
        linhaDaFonte(estado, doc, linha),
        botaoCsv(
          `${estado.ato}-${estado.org}-${linha[T.ID]}.csv`,
          ["ato", "orgao", "territorio", "nome", "sigla", "denominacao", "sigla_normalizada", "votos", "mandatos", "fonte"],
          () =>
            linhas().map((voto) => [
              estado.ato,
              estado.org,
              linha[T.ID],
              linha[T.NOME],
              ...opcao(voto).slice(0, 2),
              opcao(voto)[3] ?? null,
              voto[1],
              voto[2],
              doc.fontes[linha[T.FONTE]],
            ]),
        ),
      ),
    ];
  }

  // --- Territories under the one chosen ---------------------------------------

  // A row with the document it came from, which numbers its own lists and sources, and the unit
  // that document is of: a territory outside the top document is read in its unit.
  const comDoc = (doc, u) => (linha) => ({ linha, doc, u });

  const contarNiveis = (linhas) => {
    const contagem = {};
    for (const l of linhas) contagem[l[T.NIVEL]] = (contagem[l[T.NIVEL]] ?? 0) + 1;
    return contagem;
  };

  // The rows under the territory chosen, at the level asked for; nothing when another view was asked meanwhile.
  async function reunir(estado, arvore, painel, minha) {
    const { topo, doc, u, linha, raizes, filhos, noTopo } = arvore;
    const naRaiz = raizes.some((raizDoAto) => raizDoAto[T.ID] === linha[T.ID]);
    const diretos = filhos(linha[T.ID]);
    // A total has nothing under it: every territory of the act is listed. Any other root lists its own.
    const tudo = naRaiz && !diretos.length && linha[T.NIVEL] === "total";
    const base = tudo ? topo.linhas.filter((l) => noTopo.has(l[T.PAI])) : diretos;
    const contagem = naRaiz ? (topo.niveis_de[linha[T.ID]] ?? {}) : contarNiveis(abaixo(doc.linhas, linha[T.ID]));
    // The levels to offer, as [value, name]: the first is what is just below.
    const niveis = opcoesDeNivel(contarNiveis(base), contagem, (n) => NIVEIS_PLURAL[n] ?? NIVEIS[n] ?? n);
    const nivel = niveis.some(([valor]) => valor === estado.niv) ? estado.niv : TODOS;

    let linhas;
    if (!nivel) {
      linhas = base.map((l) => (topo.linhas.includes(l) ? comDoc(topo, "") : comDoc(doc, u))(l));
    } else if (!naRaiz) {
      linhas = abaixo(doc.linhas, linha[T.ID]).filter((l) => l[T.NIVEL] === nivel).map(comDoc(doc, u));
    } else {
      por(painel, el("p", { class: "menor", text: "A carregar…" }));
      const ids = topo.unidades.filter((unidade) => NOME_SEGURO.test(unidade));
      const partes = await Promise.all(ids.map((unidade) => carregar(`atos/${estado.ato}/${estado.org}/${unidade}.json`)));
      if (minha !== vez) return null;
      // the units under this root; under a total, all of them
      const sob = new Set([linha[T.ID], ...abaixo(topo.linhas, linha[T.ID]).map((l) => l[T.ID])]);
      const unidadeDe = new Map(partes.map((parte, i) => [parte, ids[i]]));
      // a unit with no row of its own is not in the top document: the parent of its rows says where it is
      const daRaiz = (parte, i) => sob.has(ids[i]) || parte.linhas.some((l) => sob.has(l[T.PAI]));
      const docs = [topo, ...partes.filter((parte, i) => tudo || daRaiz(parte, i))];
      // a unit is in the top document and in its own: the first one found is kept
      const vistos = new Set();
      linhas = docs.flatMap((d) =>
        d.linhas
          .filter((l) => l[T.NIVEL] === nivel && (d !== topo || tudo || sob.has(l[T.ID])))
          .filter((l) => !vistos.has(l[T.ID]) && vistos.add(l[T.ID]))
          .map(comDoc(d, unidadeDe.get(d) ?? "")),
      );
    }
    return { linhas, niveis, nivel, tudo };
  }

  async function territorios(estado, arvore, painel, minha) {
    const reunidas = await reunir(estado, arvore, painel, minha);
    if (!reunidas) return;
    const { linhas, niveis, nivel, tudo } = reunidas;
    const { topo, linha } = arvore;

    const nomes = new Map();
    for (const d of new Set([topo, ...linhas.map((item) => item.doc)])) {
      for (const outra of d.linhas) nomes.set(outra[T.ID], outra[T.NOME]);
    }
    const opcoes = new Map();
    for (const { linha: l, doc: d } of linhas) {
      for (const voto of l[T.VOTOS]) opcoes.set(chaveDaOpcao(d.opcoes[voto[0]]), d.opcoes[voto[0]]);
    }
    const lista = opcoes.has(estado.lista) ? estado.lista : TODOS;
    const votoDe = ({ linha: l, doc: d }) => l[T.VOTOS].find((voto) => chaveDaOpcao(d.opcoes[voto[0]]) === lista) ?? null;
    const primeira = ({ linha: l, doc: d }) => {
      const mais = maisVotada(l);
      if (!mais) return null;
      return mais.empate ? EMPATE : chaveDaOpcao(d.opcoes[mais.opcao]);
    };
    const nomeDe = (chave) => (chave === EMPATE ? EMPATE : nomeDaLista(opcoes.get(chave)));
    // The table shows the sigla the source prints, or the name of a candidate; the filters go by the list.
    const impressa = ({ linha: l, doc: d }) => {
      const mais = maisVotada(l);
      return !mais ? null : mais.empate ? EMPATE : nomeNaTabela(d.opcoes[mais.opcao]);
    };
    const fontes = new Set(linhas.map(({ linha: l, doc: d }) => d.fontes[l[T.FONTE]]));
    const rotulo = OPCAO[estado.tipo] ?? "Lista";

    let texto = "";
    let vencedora = TODOS;
    const zona = el("div");
    const conta = el("p", { class: "menor", role: "status" });
    let dar = () => [];

    function desenhar() {
      const visiveis = linhas.filter(
        (item) => contem(item.linha[T.NOME], texto) && (!vencedora || primeira(item) === vencedora),
      );
      const abst = ({ linha: l }) => parte(abstencao(l[T.INSCRITOS], l[T.VOTANTES]), l[T.INSCRITOS]);
      const colunas = [
        {
          titulo: "Território",
          cabecalho: true,
          valor: ({ linha: l }) => l[T.NOME],
          celula: ({ linha: l, u: unidade }) => {
            const ligacao = el("a", { href: ligacaoPara(pagina, endereco({ ...estado, ...arvore.destino(l[T.ID], unidade), niv: TODOS })), text: l[T.NOME] });
            ligacao.addEventListener("click", (evento) => {
              if (evento.metaKey || evento.ctrlKey || evento.shiftKey) return;
              evento.preventDefault();
              ir({ ...arvore.destino(l[T.ID], unidade), niv: TODOS });
            });
            return ligacao;
          },
        },
        ...(nivel || tudo
          ? [{ titulo: "Em", valor: ({ linha: l }) => nomes.get(l[T.PAI]) ?? null }]
          : []),
        ...(!nivel && new Set(linhas.map(({ linha: l }) => l[T.NIVEL])).size > 1
          ? [{ titulo: "Nível", valor: ({ linha: l }) => NIVEIS[l[T.NIVEL]] ?? l[T.NIVEL] }]
          : []),
        { titulo: "Inscritos", n: true, valor: ({ linha: l }) => l[T.INSCRITOS] },
        { titulo: "Votantes", n: true, valor: ({ linha: l }) => l[T.VOTANTES] },
        { titulo: "Abstenção", n: true, valor: abst, celula: (item) => porCento(abst(item)) },
        ...(lista
          ? [
              { titulo: "Votos", n: true, valor: (item) => votoDe(item)?.[1] ?? null },
              {
                titulo: "% dos votantes",
                n: true,
                valor: (item) => parte(votoDe(item)?.[1], item.linha[T.VOTANTES]),
                celula: (item) => porCento(parte(votoDe(item)?.[1], item.linha[T.VOTANTES])),
              },
              { titulo: "Mandatos", n: true, valor: (item) => votoDe(item)?.[2] ?? null },
            ]
          : [
              { titulo: "Mais votada", valor: impressa },
              { titulo: "Votos", n: true, valor: ({ linha: l }) => maisVotada(l)?.votos ?? null },
              {
                titulo: "% dos votantes",
                n: true,
                valor: ({ linha: l }) => parte(maisVotada(l)?.votos, l[T.VOTANTES]),
                celula: ({ linha: l }) => porCento(parte(maisVotada(l)?.votos, l[T.VOTANTES])),
              },
            ]),
        ...(fontes.size > 1
          ? [{ titulo: "Fonte", celula: ({ linha: l, doc: d }) => fonte(resumo, estado.ato, d.fontes[l[T.FONTE]], fixo ? "" : undefined) }]
          : []),
      ];
      const feita = tabela({
        legenda: `Territórios em ${linha[T.NOME]}`,
        colunas,
        linhas: visiveis,
        ordem: lista ? { coluna: colunas.findIndex((c) => c.titulo === "% dos votantes"), sentido: -1 } : { coluna: 0, sentido: 1 },
        vazio: "Nenhum território com estes filtros.",
      });
      dar = feita.linhas;
      conta.textContent = `${numero(visiveis.length)} de ${numero(linhas.length)} territórios.`;
      por(zona, feita.no);
    }

    if (!linhas.length) {
      por(painel, el("p", { class: "menor", text: "A fonte não dá resultados abaixo deste território, neste ato e órgão." }));
      return;
    }
    const ganhadoras = [...new Set(linhas.map(primeira).filter(Boolean))].sort((a, b) => nomeDe(a).localeCompare(nomeDe(b), "pt"));
    const controlos = [
      niveis.length > 1 ? escolha("Mostrar", niveis, nivel, (niv) => ir({ niv }, true)) : null,
      escolha(
        rotulo,
        [[TODOS, rotulo === "Lista" ? "A mais votada" : "O mais votado"], ...[...opcoes].sort((a, b) => nomeDaOpcao(a[1]).localeCompare(nomeDaOpcao(b[1]), "pt")).map(([chave, o]) => [chave, nomeDaOpcao(o)])],
        lista,
        (escolhida) => ir({ lista: escolhida }, true),
      ),
      lista || ganhadoras.length < 2
        ? null
        : escolha("Ganha por", [[TODOS, "— qualquer —"], ...ganhadoras.map((g) => [g, nomeDe(g)])], vencedora, (v) => {
            vencedora = v;
            desenhar();
          }),
      caixaDeTexto("Nome contém", texto, (v) => {
        texto = v;
        desenhar();
      }),
    ];
    desenhar();
    por(painel, 
      el("div", { class: "filtros", role: "group", "aria-label": "Filtros da lista de territórios" }, controlos),
      conta,
      zona,
      el(
        "div",
        { class: "ferramentas" },
        el(
          "p",
          { class: "fonte" },
          fontes.size > 1 ? "Fontes desta lista: " : "Fonte desta lista: ",
          [...fontes].flatMap((id, i) => [i ? "; " : null, fonte(resumo, estado.ato, id, fixo ? "" : undefined)]),
        ),
        botaoCsv(
          `${estado.ato}-${estado.org}-${linha[T.ID]}-territorios.csv`,
          ["ato", "orgao", "territorio", "nome", "nivel", "inscritos", "votantes", "brancos", "nulos", "mandatos", "sigla", "sigla_normalizada", "votos", "mandatos_da_lista", "fonte"],
          () =>
            dar().map((item) => {
              const { linha: l, doc: d } = item;
              const voto = lista ? votoDe(item) : l[T.VOTOS][0];
              return [
                estado.ato,
                estado.org,
                l[T.ID],
                l[T.NOME],
                l[T.NIVEL],
                l[T.INSCRITOS],
                l[T.VOTANTES],
                l[T.BRANCOS],
                l[T.NULOS],
                l[T.MANDATOS],
                voto ? d.opcoes[voto[0]][0] : null,
                voto ? (d.opcoes[voto[0]][3] ?? null) : null,
                voto?.[1],
                voto?.[2],
                d.fontes[l[T.FONTE]],
              ];
            }),
        ),
      ),
    );
  }

  // --- The territory across acts ------------------------------------------------

  async function historia(estado, arvore, painel) {
    const { linha } = arvore;
    const aviso = (texto) => por(painel, el("p", { class: "menor", text: texto }));
    por(painel, el("p", { class: "menor", text: "A carregar…" }));
    const guia = await carregar("linhagens.json").catch(() => null);
    const historico = chaveDoHistorico(guia, resumo.atos[estado.ato]?.[7], linha[T.NIVEL], linha[T.ID]);
    if (!historico || !NOME_SEGURO.test(historico)) {
      aviso(
        guia?.freguesias
          ? "Este território não tem evolução entre atos: nenhum documento oficial o liga aos territórios de outros atos."
          : "A evolução entre atos mostra-se do concelho para cima. Abaixo disso os territórios e os seus códigos mudam de ato para ato, e o conjunto de dados não os liga.",
      );
      return;
    }
    let dados;
    try {
      dados = await carregar(`historico/${historico}.json`);
    } catch {
      aviso("Sem histórico para este território.");
      return;
    }
    const notas = notasDoHistorico(dados, (outra) => `${raiz}territorios.html#t=${encodeURIComponent(outra)}`);
    const seus = dados.atos
      .filter((l) => l[1] === estado.org && resumo.atos[l[0]])
      .sort((a, b) => resumo.atos[a[0]][1].localeCompare(resumo.atos[b[0]][1]));
    if (seus.length < 2) {
      por(painel, el("p", { class: "menor", text: "Só há um ato com este órgão neste território." }), ...notas);
      return;
    }
    const datas = seus.map((l) => resumo.atos[l[0]][1]);
    const rotulos = rotulosDeAtos(datas);
    const detalhes = seus.map((l) => resumo.atos[l[0]][0]);
    const comListas = !(estado.tipo in OPCAO);
    const serie = evolucao(seus, dados.listas);
    const chave = `${estado.org}|${linha[T.ID]}`;
    if (!escolhidas.has(chave)) {
      escolhidas.set(chave, { siglas: new Set(listasDeInicio(serie)), cores: new Map(), abstencao: true, destacada: "" });
    }
    const marcadas = escolhidas.get(chave);
    const emLinhas = estado.vis === TENDENCIA;
    const enderecoDoAto = (l, mais = {}) =>
      ligacaoPara(`${raiz}consulta.html`, {
        ato: l[0],
        org: resumo.atos[l[0]][3].length > 1 ? estado.org : "",
        ...lugarNoAto(dados, l),
        ...mais,
      });
    const faltaDe = (l) => parte(abstencao(l[2], l[3]), l[2]);
    const local = `${resumo.orgaos[estado.org] ?? estado.org} em ${linha[T.NOME]}`;

    function tabelaDosAtos(siglas) {
      const colunas = [
        { titulo: "Ato", cabecalho: true, valor: (l) => resumo.atos[l[0]][1], celula: (l) => atoNaTabela(resumo, l[0], enderecoDoAto(l)) },
        { titulo: "Votantes", n: true, valor: (l) => l[3] },
        { titulo: "Abstenção", n: true, valor: faltaDe, celula: (l) => porCento(faltaDe(l)) },
        {
          titulo: comListas ? "Mais votada" : "Mais votado",
          valor: (l) => l[9][0]?.[0] ?? null,
          celula: (l) => (l[9][0] ? `${l[9][0][0] || "(sem sigla)"} (${porCento(parte(l[9][0][1], l[3]))})` : null),
        },
        ...siglas.map((sigla) => {
          const valores = serie.valores.get(sigla);
          return {
            titulo: serie.nomes.get(sigla),
            n: true,
            valor: (l) => valores[seus.indexOf(l)],
            celula: (l) => porCento(valores[seus.indexOf(l)]),
          };
        }),
        { titulo: "Apuramento", valor: (l) => APURAMENTO[l[7]] ?? null },
        { titulo: "Fonte", celula: (l) => fonte(resumo, l[0], l[8]) },
      ];
      return tabela({ legenda: `Atos em ${linha[T.NOME]}`, colunas, linhas: seus, ordem: { coluna: 0, sentido: -1 } }).no;
    }

    function porAto() {
      const zona = el("div");
      const desenhar = () => por(zona, tabelaDosAtos(marcadas.destacada ? [marcadas.destacada] : []));
      desenhar();
      return [
        barras({
          atos: seus
            .map((l, i) => ({ rotulo: rotulos[i], nome: detalhes[i], endereco: enderecoDoAto(l), linha: l, abstencao: faltaDe(l) }))
            .reverse(),
          listas: dados.listas,
          opcoes: comListas ? serie.siglas.map((sigla) => [sigla, serie.nomes.get(sigla)]) : [],
          destacada: marcadas.destacada,
          aoDestacar: (chave) => {
            marcadas.destacada = chave;
            desenhar();
          },
          descricao: `${local}: votos de cada ato, em percentagem dos votantes`,
        }),
        el("p", { class: "menor", text: notaDasBarras(comListas) }),
        zona,
      ];
    }

    function tendencia() {
      const zona = el("div");
      function desenhar() {
        const siglas = comListas ? serie.siglas.filter((sigla) => marcadas.siglas.has(sigla)) : [];
        marcadas.cores = atribuirCores(siglas, marcadas.cores);
        const series = siglas.map((sigla) => ({ nome: serie.nomes.get(sigla), cor: marcadas.cores.get(sigla), valores: serie.valores.get(sigla) }));
        if (marcadas.abstencao || !series.length) {
          series.push({ nome: "Abstenção (dos inscritos)", final: "Abstenção", cor: 1, valores: serie.abstencao, tracejada: series.length > 0 });
        }
        por(
          zona,
          graficoDeLinhas({
            rotulos,
            detalhes,
            series,
            descricao: `${local}: ${comListas ? "percentagem dos votantes por lista" : "abstenção"} em cada ato`,
          }),
          el("p", {
            class: "menor",
            text: comListas
              ? "Percentagem dos votantes de cada lista, com as várias grafias de uma sigla juntas: uma coligação ou uma mudança de nome é outra linha, por isso um partido pode cair ou desaparecer só porque concorreu coligado. Um grupo de cidadãos é outro em cada ato. A linha tracejada é a abstenção, em percentagem dos inscritos."
              : "Abstenção em percentagem dos inscritos.",
          }),
          tabelaDosAtos(siglas),
        );
      }
      desenhar();
      return [comListas ? escolhaDeListas({ serie, marcadas, aoMudar: desenhar }) : null, zona];
    }

    const vistas = [
      ["", "Por ato"],
      [TENDENCIA, "Tendência"],
    ].map(([vis, texto]) => {
      const botao = el("button", { type: "button", id: `aba-vis-${vis || "atos"}`, "aria-pressed": String(vis === estado.vis), text: texto });
      botao.addEventListener("click", () => ir({ vis }));
      return botao;
    });
    por(painel, el("div", { class: "segmentos", role: "group", "aria-label": "Forma de ver a evolução" }, vistas), emLinhas ? tendencia() : porAto(), ...notas);
  }

  // --- The whole view -------------------------------------------------------------

  async function mostrar(foco = null) {
    vez += 1;
    const minha = vez;
    const estado = lerEstado();
    caixa.setAttribute("aria-busy", "true");
    const topo = await carregar(`atos/${estado.ato}/${estado.org}/topo.json`);
    const unidades = new Set(topo.unidades.filter((unidade) => NOME_SEGURO.test(unidade)));
    const noTopo = new Map(topo.linhas.map((l) => [l[T.ID], l]));
    const raizes = topo.linhas.filter((l) => !noTopo.has(l[T.PAI]));
    const padrao = RAIZ_PREFERIDA.map((tid) => noTopo.get(tid)).find(Boolean) ?? raizes[0] ?? topo.linhas[0];
    // A territory of the top document is read there; any other in the unit the address names.
    const pedido = estado.t || estado.u;
    let u = "";
    if (unidades.has(pedido)) u = pedido;
    else if (!noTopo.has(pedido) && unidades.has(estado.u)) u = estado.u;
    let doc = u ? await carregar(`atos/${estado.ato}/${estado.org}/${u}.json`) : topo;
    if (minha !== vez) return;
    let porId = new Map(doc.linhas.map((l) => [l[T.ID], l]));
    let linha = porId.get(pedido) ?? null;
    const perdido = Boolean(pedido) && !linha;
    if (!linha) {
      linha = padrao;
      doc = topo;
      u = "";
      porId = noTopo;
    }
    // A root may be a unit as well (a region that is the whole act): what is under it is in its own document.
    if (!u && linha && unidades.has(linha[T.ID])) {
      u = linha[T.ID];
      doc = await carregar(`atos/${estado.ato}/${estado.org}/${u}.json`);
      if (minha !== vez) return;
      porId = new Map(doc.linhas.map((l) => [l[T.ID], l]));
      linha = porId.get(u) ?? linha;
    }
    if (!linha) {
      por(caixa, el("p", { class: "nota", text: "Este ato não tem resultados para este órgão." }));
      return;
    }
    const caminho = [];
    for (let no = linha; no && caminho.length < 12; no = porId.get(no[T.PAI]) ?? noTopo.get(no[T.PAI])) {
      if (caminho.some((outro) => outro[T.ID] === no[T.ID])) break;
      caminho.unshift(no);
    }
    const filhos = (tid) => {
      const vistos = new Set([tid]);
      return [...topo.linhas, ...doc.linhas]
        .filter((l) => l[T.PAI] === tid && !vistos.has(l[T.ID]) && vistos.add(l[T.ID]))
        .sort((a, b) => ordemDoNivel(a[T.NIVEL]) - ordemDoNivel(b[T.NIVEL]) || a[T.NOME].localeCompare(b[T.NOME], "pt"));
    };
    // Where a territory is read: a unit in its own document, the rest of the top in the top one,
    // and any other in the unit it came from (the one in view, unless another is given).
    const destino = (tid, unidade = u) => ({
      u: unidades.has(tid) ? tid : noTopo.has(tid) ? "" : unidade,
      t: tid === padrao[T.ID] ? "" : tid,
    });
    const arvore = { topo, doc, u, linha, caminho, raizes, filhos, destino, noTopo };
    const actual = { ...estado, u, t: linha[T.ID] };

    const painel = el("div", { class: "painel", role: "tabpanel", id: "painel-da-consulta", "aria-labelledby": `aba-${estado.sep}` });
    const abas = el(
      "div",
      { class: "abas", role: "tablist", "aria-label": "Vistas" },
      separadores(estado).map(([id, nome], i, todos) => {
        const aba = el("button", {
          type: "button",
          role: "tab",
          id: `aba-${id}`,
          "aria-selected": String(id === estado.sep),
          "aria-controls": "painel-da-consulta",
          tabindex: id === estado.sep ? 0 : -1,
          text: nome,
        });
        aba.addEventListener("click", () => ir({ sep: id }));
        aba.addEventListener("keydown", (evento) => {
          const passo = { ArrowLeft: -1, ArrowRight: 1 }[evento.key];
          if (!passo) return;
          const [seguinte] = todos[(i + passo + todos.length) % todos.length];
          // a view on another page is only reached by choosing it: the arrows just move to its tab
          if ((seguinte === LISTAS) !== comNomes) document.getElementById(`aba-${seguinte}`)?.focus();
          else ir({ sep: seguinte }, false, { id: `aba-${seguinte}` });
          evento.preventDefault();
        });
        return aba;
      }),
    );
    const acima = caminho.slice(0, -1).map((no) => {
      const escolhas = { ...destino(no[T.ID]), niv: TODOS };
      const ligacao = el("a", { href: ligacaoPara(pagina, endereco({ ...actual, ...escolhas })), text: no[T.NOME] });
      ligacao.addEventListener("click", (evento) => {
        if (evento.metaKey || evento.ctrlKey || evento.shiftKey) return;
        evento.preventDefault();
        ir(escolhas);
      });
      return el("li", {}, ligacao);
    });
    const corpo = el(
      "div",
      { class: "consulta-corpo" },
      perdido
        ? el("p", { class: "nota", text: "O território pedido não existe neste ato ou neste órgão; mostra-se o resultado mais abrangente." })
        : null,
      acima.length ? el("nav", { "aria-label": "Territórios acima" }, el("ol", { class: "caminho" }, acima)) : null,
      el(
        // under the title of the page, unless the page puts the consultation in a section of its own
        caixa.dataset.nivel === "3" ? "h3" : "h2",
        {
          class: "titulo-da-consulta",
          // out of view, the name of a territory alone does not say what the figures are of
          "data-contexto": [linha[T.NOME], resumo.orgaos[estado.org] ?? estado.org, fixo ? null : resumo.atos[estado.ato][0]]
            .filter(Boolean)
            .join(" · "),
        },
        linha[T.NOME],
      ),
      el("p", {
        class: "menor subtitulo",
        text: `${NIVEIS[linha[T.NIVEL]] ?? linha[T.NIVEL]} · ${resumo.orgaos[estado.org] ?? estado.org} · ${resumo.atos[estado.ato][0]}`,
      }),
      indicadores(linha),
      abas,
      painel,
    );
    por(caixa, el("div", { class: "consulta-grelha" }, filtros(actual, arvore), corpo));
    caixa.removeAttribute("aria-busy");
    if (estado.sep === LISTAS) await listas({ resumo, estado: actual, arvore, painel, ir, atual: () => minha === vez });
    else if (estado.sep === "territorios") await territorios(actual, arvore, painel, minha);
    else if (estado.sep === MAPA) {
      const reunidas = await reunir(actual, arvore, painel, minha);
      if (reunidas) {
        await mapa({
          estado: actual,
          arvore,
          painel,
          ir,
          atual: () => minha === vez,
          reunidas,
          fonteDe: (id) => fonte(resumo, estado.ato, id, fixo ? "" : undefined),
        });
      }
    }
    else if (estado.sep === "evolucao") await historia(actual, arvore, painel);
    else por(painel, ...resultados(actual, doc, linha).filter(Boolean));
    if (minha === vez) reporFoco(caixa, foco);
  }

  window.addEventListener("popstate", () => mostrar().catch((erro) => falha(caixa, erro)));
  await mostrar();
  // The view just drawn pushed down what is after it: an address that points there is followed again.
  const alvo = location.hash ? document.getElementById(descodificar(location.hash.slice(1))) : null;
  if (alvo && caixa.compareDocumentPosition(alvo) & Node.DOCUMENT_POSITION_FOLLOWING) alvo.scrollIntoView();
}
