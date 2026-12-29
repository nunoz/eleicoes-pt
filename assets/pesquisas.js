// The three searches of the site (territories, lists, candidates), each with
// its filters. What is typed in the search for a person never goes to the
// address; the other searches keep their filters there.

import {
  APURAMENTO,
  NIVEIS,
  NOME_SEGURO,
  OPCAO,
  atoNaTabela,
  carregar,
  descodificar,
  el,
  escolha,
  escreverProcura,
  falha,
  fonte,
  notasDoHistorico,
  numero,
  por,
  porCento,
  procura,
  raiz,
  visto,
} from "./base.js";
import { barras, notaDasBarras } from "./barras.js";
import { barra } from "./grafico.js";
import {
  abstencao,
  contem,
  evolucao,
  lerTerritorio,
  lugarNoAto,
  maisVotadas,
  marcaDaTranscricao,
  nomeCorresponde,
  nomeCurto,
  ordemDoNivel,
  parte,
  rotulosDeAtos,
  semAcentos,
  ultimasPorOrgao,
} from "./logica.js";
import { tabela } from "./tabela.js";

const TODOS = "";
const ANOS_DE_HOJE = 10;
const ORGAOS_DE_INICIO = ["AR", "CM", "AF"]; // the first of these a territory has is the one in view
const MAIS_VOTADO = { PR: "candidato mais votado", REF: "resposta mais votada" };

function naConsulta(escolhas) {
  const params = new URLSearchParams(Object.entries(escolhas).filter(([, valor]) => valor));
  return `${raiz}consulta.html?${params}`;
}

/** Wire a search box: typing filters at once, and sending the form does not load the page. */
function ligarCaixa(campo, aoMudar) {
  campo.form.addEventListener("submit", (evento) => {
    evento.preventDefault();
    aoMudar(true);
  });
  campo.addEventListener("input", () => aoMudar(false));
}

// --- Territories ------------------------------------------------------------

// An entry of the index is [territory, name, level, name of the parent, latest act, its unit there].
export async function territorios(caixa) {
  const campo = document.getElementById("q");
  const caixaDosFiltros = document.getElementById("filtros-territorios");
  const [indice, resumo] = await Promise.all([carregar("territorios.json"), carregar("atos.json")]);
  const nomes = new Map(indice.map((entrada) => [entrada[0], entrada[1]]));
  const niveis = [...new Set(indice.map((entrada) => entrada[2]))].sort((a, b) => ordemDoNivel(a) - ordemDoNivel(b));
  const unidades = [...new Set(indice.map((entrada) => entrada[5]).filter((tid) => nomes.has(tid)))].sort((a, b) =>
    nomes.get(a).localeCompare(nomes.get(b), "pt"),
  );
  // The page starts with the districts and regions of today: those with results in the last years.
  const anoDe = (entrada) => Number((resumo.atos[entrada[4]]?.[1] ?? "0").slice(0, 4));
  const ultimo = Math.max(0, ...indice.map(anoDe));
  const deInicio = indice
    .filter((entrada) => ["distrito", "regiao"].includes(entrada[2]) && entrada[6] && ultimo - anoDe(entrada) < ANOS_DE_HOJE)
    .sort((a, b) => ordemDoNivel(b[2]) - ordemDoNivel(a[2]) || a[1].localeCompare(b[1], "pt"));
  const inicio = procura();
  const estado = {
    q: inicio.get("q") ?? "",
    niv: niveis.includes(inicio.get("niv")) ? inicio.get("niv") : TODOS,
    em: unidades.includes(inicio.get("em")) ? inicio.get("em") : TODOS,
  };
  campo.value = estado.q;

  function filtros() {
    por(caixaDosFiltros,
      escolha("Nível", [[TODOS, "— todos —"], ...niveis.map((nivel) => [nivel, NIVEIS[nivel] ?? nivel])], estado.niv, (niv) => {
        estado.niv = niv;
        procurar(true);
      }),
      escolha("Distrito, região ou círculo", [[TODOS, "— todos —"], ...unidades.map((tid) => [tid, nomes.get(tid)])], estado.em, (em) => {
        estado.em = em;
        procurar(true);
      }),
    );
  }

  function procurar(guardar) {
    estado.q = campo.value;
    if (guardar) escreverProcura(estado, { substituir: true });
    if (!estado.q.trim() && !estado.niv && !estado.em) {
      por(caixa, 
        el("h2", { text: "Distritos e regiões autónomas" }),
        el("ul", { class: "cartoes" }, deInicio.map((entrada) => el("li", {}, el("a", { href: `#t=${encodeURIComponent(entrada[6])}`, text: entrada[1] })))),
        el("p", { class: "menor", text: `${numero(indice.length)} territórios com resultados. Para os outros, escreva um nome ou escolha um filtro.` }),
      );
      return;
    }
    const primeira = semAcentos(estado.q).trim().split(/\s+/)[0] ?? "";
    const achados = indice.filter(
      (entrada) =>
        (!estado.niv || entrada[2] === estado.niv) &&
        (!estado.em || entrada[5] === estado.em || entrada[0] === estado.em) &&
        contem(entrada[1], estado.q),
    );
    // names that start with what was typed come first, the wider territories before the narrower
    const peso = (entrada) => (primeira && semAcentos(entrada[1]).startsWith(primeira) ? 0 : 100) + ordemDoNivel(entrada[2]);
    achados.sort((a, b) => peso(a) - peso(b) || a[1].localeCompare(b[1], "pt"));
    const { no } = tabela({
      justa: true,
      legenda: "Territórios encontrados",
      linhas: achados,
      colunas: [
        {
          titulo: "Território",
          cabecalho: true,
          valor: (entrada) => entrada[1],
          celula: ([tid, nome, , , ato, unidade, historia]) =>
            el("a", {
              href: historia ? `#t=${encodeURIComponent(historia)}` : naConsulta({ ato, u: unidade, t: tid }),
              text: nome,
            }),
        },
        { titulo: "Nível", valor: (entrada) => NIVEIS[entrada[2]] ?? entrada[2] },
        { titulo: "Em", valor: (entrada) => entrada[3] },
        {
          titulo: "Abre",
          valor: (entrada) => (entrada[6] ? "todos os atos" : (resumo.atos[entrada[4]]?.[0] ?? entrada[4])),
        },
      ],
    });
    por(caixa, el("p", { class: "menor", text: `${numero(achados.length)} territórios.` }), no);
  }

  // --- One territory: what it last voted for, how that changed, and every act ---

  const nomeDoAto = (ato) => {
    const [nome, data, tipo] = resumo.atos[ato];
    return nomeCurto(tipo, data, nome);
  };
  const nomeDoOrgao = (orgao) => resumo.orgaos[orgao] ?? orgao;
  const sigla = (texto) => texto || "(sem sigla)";
  const verNaConsulta = (dados, linha, sep = "", vis = "") => naConsulta({ ato: linha[0], org: linha[1], ...lugarNoAto(dados, linha), sep, vis });

  // A row of a history is [act, organ, electors, voters, blank, null, seats, count, source, [[sigla, votes, seats, list], ...]].
  function cartao(dados, linha) {
    const [ato, orgao, inscritos, votantes, , , , , fonteId, votos] = linha;
    const primeiras = maisVotadas(linha);
    const maior = primeiras[0]?.[1] ?? 0;
    const varios = new Set(resumo.atos[ato][3]).size > 1; // local elections have three organs
    const falta = parte(abstencao(inscritos, votantes), inscritos);
    return el(
      "li",
      {},
      el("h4", {}, el("a", { href: verNaConsulta(dados, linha), text: nomeDoAto(ato) })),
      varios ? el("p", { class: "menor", text: nomeDoOrgao(orgao) }) : null,
      primeiras.length
        ? el("p", { class: "vencedor", text: primeiras.map((opcao) => sigla(opcao[0])).join(" e ") })
        : el("p", { class: "menor", text: "Sem votos por lista nesta fonte." }),
      primeiras.length
        ? el("p", { class: "menor", text: primeiras.length > 1 ? "com o mesmo número de votos" : (MAIS_VOTADO[resumo.atos[ato][2]] ?? "lista mais votada") })
        : null,
      el(
        "dl",
        {},
        votos.slice(0, 3).map(([nome, quantos]) => [
          el("dt", { text: sigla(nome) }),
          el("dd", { text: porCento(parte(quantos, votantes), 1) }),
          Number.isInteger(quantos) && maior ? el("dd", { class: "faixa" }, barra(quantos / maior)) : null,
        ]),
        falta === null ? null : [el("dt", { class: "menor", text: "Abstenção" }), el("dd", { class: "menor", text: porCento(falta, 1) })],
      ),
      el("p", { class: "fonte" }, "Fonte: ", fonte(resumo, ato, fonteId), linha[7] in APURAMENTO ? ` (${APURAMENTO[linha[7]]})` : null),
    );
  }

  function evolucaoDe(dados, orgao, linhas) {
    const seus = [...linhas].sort((a, b) => resumo.atos[a[0]][1].localeCompare(resumo.atos[b[0]][1]));
    if (seus.length < 2) return el("p", { class: "menor", text: "Só há um ato com este órgão neste território." });
    // candidates and answers are others in each act: none stands out through them
    const comListas = !(resumo.atos[seus[0][0]][2] in OPCAO);
    const { siglas, nomes } = evolucao(seus, dados.listas);
    const rotulos = rotulosDeAtos(seus.map((l) => resumo.atos[l[0]][1]));
    return [
      barras({
        atos: seus
          .map((l, i) => ({
            rotulo: rotulos[i],
            nome: nomeDoAto(l[0]),
            endereco: verNaConsulta(dados, l),
            linha: l,
            abstencao: parte(abstencao(l[2], l[3]), l[2]),
          }))
          .reverse(),
        listas: dados.listas,
        opcoes: comListas ? siglas.map((chave) => [chave, nomes.get(chave)]) : [],
        descricao: `${nomeDoOrgao(orgao)} em ${dados.nome}: votos de cada ato, em percentagem dos votantes`,
      }),
      el("p", { class: "menor", text: notaDasBarras(comListas) }),
      el("p", {}, el("a", { href: verNaConsulta(dados, seus[seus.length - 1], "evolucao", "tendencia"), text: "Ver a tendência em linhas" })),
    ];
  }

  function todosOsAtos(dados, orgao, linhas) {
    return tabela({
      legenda: `${nomeDoOrgao(orgao)} em ${dados.nome}`,
      linhas,
      ordem: { coluna: 0, sentido: -1 },
      colunas: [
        {
          titulo: "Ato",
          cabecalho: true,
          valor: (linha) => resumo.atos[linha[0]][1],
          celula: (linha) => atoNaTabela(resumo, linha[0], verNaConsulta(dados, linha)),
        },
        { titulo: "Inscritos", n: true, valor: (linha) => linha[2] },
        { titulo: "Votantes", n: true, valor: (linha) => linha[3] },
        {
          titulo: "Abstenção",
          n: true,
          valor: (linha) => parte(abstencao(linha[2], linha[3]), linha[2]),
          celula: (linha) => porCento(parte(abstencao(linha[2], linha[3]), linha[2])),
        },
        { titulo: "Brancos", n: true, valor: (linha) => linha[4] },
        { titulo: "Nulos", n: true, valor: (linha) => linha[5] },
        {
          titulo: "Mais votadas",
          celula: (linha) =>
            linha[9]
              .slice(0, 3)
              .map(([nome, quantos]) => `${sigla(nome)} ${numero(quantos)}`)
              .join(" · ") || null,
        },
        { titulo: "Apuramento", valor: (linha) => APURAMENTO[linha[7]] ?? null },
        { titulo: "Fonte", celula: (linha) => fonte(resumo, linha[0], linha[8]) },
      ],
    }).no;
  }

  async function historico(tid, pedido) {
    const dados = await carregar(`historico/${tid}.json`);
    if (descodificar(lerTerritorio(location.hash)?.tid ?? "") !== tid) return;
    const entrada = indice.find((outra) => outra[6] === tid);
    const porOrgao = new Map();
    for (const linha of dados.atos.filter((outra) => resumo.atos[outra[0]])) {
      if (!porOrgao.has(linha[1])) porOrgao.set(linha[1], []);
      porOrgao.get(linha[1]).push(linha);
    }
    const ultimas = ultimasPorOrgao([...porOrgao.values()].flat(), (ato) => resumo.atos[ato][1], ANOS_DE_HOJE, Object.keys(resumo.orgaos));
    let orgao = [pedido, ...ORGAOS_DE_INICIO, ...porOrgao.keys()].find((codigo) => porOrgao.has(codigo));
    const zona = el("div");
    const desenhar = () => por(zona, evolucaoDe(dados, orgao, porOrgao.get(orgao)), todosOsAtos(dados, orgao, porOrgao.get(orgao)));
    const temAbaixo = entrada && dados.nivel !== "freguesia";
    document.title = `${dados.nome} — ${tituloDaPagina}`;
    por(
      caixa,
      el("p", { class: "voltar" }, el("a", { href: `${raiz}territorios.html${location.search}`, text: "Voltar à pesquisa" })),
      el("h2", {}, dados.nome, " ", el("span", { class: "menor", text: NIVEIS[dados.nivel] ?? dados.nivel })),
      notasDoHistorico(dados, (outra) => `#t=${encodeURIComponent(outra)}`),
      temAbaixo
        ? el(
            "p",
            {},
            el("a", {
              class: "botao",
              href: naConsulta({ ato: entrada[4], u: entrada[5], t: entrada[0], sep: "territorios" }),
              text: "Ver os territórios abaixo",
            }),
          )
        : null,
      ultimas.length
        ? [
            el("h3", { text: "Últimas eleições" }),
            el("p", { class: "menor", text: "O ato mais recente de cada órgão. Percentagens dos votantes; a abstenção, dos inscritos." }),
            el("ul", { class: "ultimas" }, ultimas.map((linha) => cartao(dados, linha))),
          ]
        : null,
      porOrgao.size
        ? [
            el("h3", { text: "Todas as eleições" }),
            el(
              "div",
              { class: "filtros" },
              escolha("Órgão", [...porOrgao.keys()].map((codigo) => [codigo, nomeDoOrgao(codigo)]), orgao, (escolhido) => {
                orgao = escolhido;
                // the address keeps the choice, without another step to go back through
                history.replaceState(null, "", `#t=${encodeURIComponent(tid)}&org=${orgao}`);
                desenhar();
              }),
            ),
            zona,
          ]
        : null,
    );
    if (porOrgao.size) desenhar();
  }

  const introducao = document.querySelector("main .lead");
  const tituloDaPagina = document.title;
  const atualizar = () => {
    const pedido = lerTerritorio(location.hash);
    const tid = descodificar(pedido?.tid ?? "");
    caixaDosFiltros.hidden = campo.form.hidden = Boolean(tid);
    if (introducao) introducao.hidden = Boolean(tid);
    document.title = tituloDaPagina;
    if (tid && NOME_SEGURO.test(tid)) historico(tid, pedido.orgao).catch((erro) => falha(caixa, erro));
    else procurar(false);
  };
  ligarCaixa(campo, (enviado) => {
    if (location.hash) history.replaceState(null, "", location.search || location.pathname.replace(/^\/+/, "/"));
    procurar(enviado);
  });
  window.addEventListener("hashchange", atualizar);
  filtros();
  atualizar();
}

// --- Parties and lists ------------------------------------------------------

const TIPOS_DE_LISTA = [
  ["partido", "Partidos"],
  ["coligacao", "Coligações"],
  ["grupo", "Grupos de cidadãos"],
  ["nenhum", "Por classificar"],
];
const TIPO_DE_LISTA = { partido: "Partido", coligacao: "Coligação", grupo: "Grupo de cidadãos" };

// A row is [act, organ, sigla, votes, seats, voters of the row, list], where
// the list is a position in `listas`: the rows of a list have one identity,
// and each keeps the sigla its source prints (docs/adr/0033).
export async function partidos(caixa) {
  const campo = document.getElementById("q");
  const barra = document.getElementById("filtros-partidos");
  const [{ listas, linhas }, resumo] = await Promise.all([carregar("partidos.json"), carregar("atos.json")]);
  const data = (ato) => resumo.atos[ato]?.[1] ?? "";
  const tipo = (ato) => resumo.atos[ato]?.[2] ?? "";
  const tipos = resumo.tipos.filter(([codigo]) => linhas.some((linha) => tipo(linha[0]) === codigo));
  const deLista = (lista) => (lista.tipo in TIPO_DE_LISTA ? lista.tipo : "nenhum");
  const classes = TIPOS_DE_LISTA.filter(([codigo]) => listas.some((lista) => deLista(lista) === codigo));
  const inicio = procura();
  const estado = {
    q: inicio.get("q") ?? "",
    tipo: tipos.some(([codigo]) => codigo === inicio.get("tipo")) ? inicio.get("tipo") : TODOS,
    lista: classes.some(([codigo]) => codigo === inicio.get("lista")) ? inicio.get("lista") : TODOS,
    mand: inicio.get("mand") === "1" ? "1" : "",
  };
  campo.value = estado.q;
  const share = (linha) => parte(linha[3], linha[5]);
  const nomeDe = (lista) => lista.nome || "(sem sigla)";
  const grafias = (suas) => [...new Set(suas.map((linha) => linha[2] ?? ""))].filter(Boolean);
  const ano = (linha) => data(linha[0]).slice(0, 4);

  function filtros() {
    por(barra, 
      escolha("Eleição", [[TODOS, "— todas —"], ...tipos], estado.tipo, (escolhido) => {
        estado.tipo = escolhido;
        listar(true);
      }),
      classes.length > 1
        ? escolha("Tipo de lista", [[TODOS, "— todos —"], ...classes], estado.lista, (escolhido) => {
            estado.lista = escolhido;
            listar(true);
          })
        : null,
      visto("Só com mandatos", estado.mand === "1", (ligado) => {
        estado.mand = ligado ? "1" : "";
        listar(true);
      }),
    );
  }

  function listar(guardar) {
    estado.q = campo.value;
    if (guardar) escreverProcura(estado, { substituir: true });
    const suas = new Map();
    for (const linha of linhas) {
      if (estado.tipo && tipo(linha[0]) !== estado.tipo) continue;
      const lista = listas[linha[6]];
      if (estado.lista && deLista(lista) !== estado.lista) continue;
      if (!suas.has(lista)) suas.set(lista, []);
      suas.get(lista).push(linha);
    }
    const visiveis = [...suas.keys()].filter(
      (lista) =>
        contem([lista.nome, lista.denominacao ?? "", ...grafias(suas.get(lista))].join(" "), estado.q) &&
        (!estado.mand || suas.get(lista).some((linha) => linha[4] > 0)),
    );
    const maximo = (lista, valor) => suas.get(lista).reduce((maior, linha) => Math.max(maior, valor(linha) ?? 0), 0);
    const { no } = tabela({
      legenda: "Partidos e listas",
      linhas: visiveis,
      ordem: { coluna: 2, sentido: -1 },
      colunas: [
        {
          titulo: "Lista",
          cabecalho: true,
          valor: nomeDe,
          celula: (lista) => [
            el("a", { href: `#s=${encodeURIComponent(lista.id)}`, text: nomeDe(lista) }),
            lista.denominacao ? el("span", { class: "menor", text: ` ${lista.denominacao}` }) : null,
          ],
        },
        { titulo: "Tipo", valor: (lista) => TIPO_DE_LISTA[lista.tipo] ?? null },
        { titulo: "Resultados", n: true, valor: (lista) => suas.get(lista).length },
        { titulo: "Primeiro ato", n: true, valor: (lista) => Number(ano(suas.get(lista)[0])), celula: (lista) => ano(suas.get(lista)[0]) },
        { titulo: "Último ato", n: true, valor: (lista) => Number(ano(suas.get(lista).at(-1))), celula: (lista) => ano(suas.get(lista).at(-1)) },
        { titulo: "Melhor % dos votantes", n: true, valor: (lista) => maximo(lista, share), celula: (lista) => porCento(maximo(lista, share)) },
        { titulo: "Mais mandatos", n: true, valor: (lista) => maximo(lista, (linha) => linha[4]) },
      ],
    });
    por(caixa, el("p", { class: "menor", text: `${numero(visiveis.length)} listas.` }), no);
  }

  // What the register says of a list: its name, its parties, what it was before or after.
  function ficha(lista, suas) {
    const ligar = (outra) => el("a", { href: `#s=${encodeURIComponent(outra.id)}`, text: nomeDe(outra) });
    const antes = listas.find((outra) => outra.id === lista.sucede);
    const depois = listas.filter((outra) => outra.sucede === lista.id);
    const escritas = grafias(suas);
    const factos = [
      ["Tipo", TIPO_DE_LISTA[lista.tipo] ?? null],
      ["Nome", lista.denominacao ?? null],
      ["Partidos", lista.partidos?.join(", ") ?? null],
      ["Sucede a", antes ? ligar(antes) : null],
      ["Continua em", depois.length ? depois.flatMap((outra, i) => [i ? ", " : null, ligar(outra)]) : null],
      [escritas.length > 1 ? "Siglas nas fontes" : "Sigla na fonte", escritas.join(" · ") || null],
    ].filter(([, valor]) => valor);
    return [
      el("dl", { class: "ficha" }, factos.map(([nome, valor]) => el("div", {}, el("dt", { text: nome }), el("dd", {}, valor)))),
      lista.tipo === "grupo"
        ? el("p", {
            class: "nota",
            text: "O resultado mais abrangente junta, na própria fonte, os grupos de cidadãos que usaram esta sigla em concelhos diferentes. Podem não ter nada em comum: veja cada concelho na consulta.",
          })
        : null,
    ];
  }

  // An address may have a sigla as a source prints it: it is read as a party or
  // a coalition before a group that has the same.
  function encontrar(pedida) {
    const suas = listas.filter((lista, i) => lista.id === pedida || linhas.some((linha) => linha[6] === i && (linha[2] ?? "") === pedida));
    return suas.find((lista) => lista.id === pedida) ?? suas.find((lista) => lista.tipo && lista.tipo !== "grupo") ?? suas[0] ?? null;
  }

  function mostrar(lista) {
    const sigla = nomeDe(lista);
    const suas = linhas.filter((linha) => listas[linha[6]] === lista);
    const orgaos = [...new Set(suas.map((linha) => linha[1]))].sort(
      (a, b) => suas.filter((linha) => linha[1] === b).length - suas.filter((linha) => linha[1] === a).length,
    );
    let orgao = orgaos[0];
    const zona = el("div");

    function desenhar() {
      const serie = suas.filter((linha) => linha[1] === orgao).sort((a, b) => data(a[0]).localeCompare(data(b[0])));
      por(zona, 
        serie.length > 1
          ? graficoDeLinhas({
              rotulos: rotulosDeAtos(serie.map((linha) => data(linha[0]))),
              detalhes: serie.map((linha) => resumo.atos[linha[0]]?.[0] ?? linha[0]),
              series: [{ nome: sigla, cor: 1, valores: serie.map(share) }],
              descricao: `${sigla}: percentagem dos votantes em cada ato, ${resumo.orgaos[orgao] ?? orgao}`,
            })
          : null,
        serie.length > 1
          ? el("p", { class: "menor", text: "Percentagem dos votantes no resultado mais abrangente de cada ato em que a lista aparece." })
          : null,
      );
    }
    desenhar();
    por(caixa, 
      el("p", { class: "voltar" }, el("a", { href: `${raiz}partidos.html${location.search}`, text: "Voltar à lista" })),
      el("h2", { text: sigla }),
      ficha(lista, suas),
      el("p", { class: "menor", text: "Resultado mais abrangente de cada ato, tal como a fonte o publica. A fonte está na página do ato." }),
      orgaos.length > 1
        ? el(
            "div",
            { class: "filtros" },
            escolha("Órgão do gráfico", orgaos.map((codigo) => [codigo, resumo.orgaos[codigo] ?? codigo]), orgao, (escolhido) => {
              orgao = escolhido;
              desenhar();
            }),
          )
        : null,
      zona,
      tabela({
        legenda: `Resultados de ${sigla}`,
        linhas: suas,
        ordem: { coluna: 0, sentido: -1 },
        colunas: [
          {
            titulo: "Ato",
            cabecalho: true,
            valor: (linha) => data(linha[0]),
            celula: (linha) => el("a", { href: `${raiz}atos/${linha[0]}.html`, text: resumo.atos[linha[0]]?.[0] ?? linha[0] }),
          },
          { titulo: "Órgão", valor: (linha) => resumo.orgaos[linha[1]] ?? linha[1] },
          { titulo: "Sigla na fonte", valor: (linha) => linha[2] || null },
          { titulo: "Votos", n: true, valor: (linha) => linha[3] },
          { titulo: "% dos votantes", n: true, valor: share, celula: (linha) => porCento(share(linha)) },
          { titulo: "Mandatos", n: true, valor: (linha) => linha[4] },
        ],
      }).no,
    );
  }

  const atualizar = () => {
    const partes = /^#s=(.*)$/.exec(location.hash);
    const lista = partes ? encontrar(descodificar(partes[1])) : null;
    barra.hidden = campo.form.hidden = Boolean(lista);
    if (lista) mostrar(lista);
    else listar(false);
  };
  ligarCaixa(campo, (enviado) => {
    if (location.hash) history.replaceState(null, "", location.search || location.pathname.replace(/^\/+/, "/"));
    listar(enviado);
  });
  window.addEventListener("hashchange", atualizar);
  filtros();
  atualizar();
}

// --- Candidates -------------------------------------------------------------

// An entry of the index is [person, name, candidacies, year of the latest act, kinds of act, elected in any].
export async function pessoas(caixa) {
  const campo = document.getElementById("q");
  const barra = document.getElementById("filtros-pessoas");
  let chaves;
  try {
    chaves = new Set(await carregar("pessoas/indice.json"));
  } catch {
    campo.form.hidden = true;
    return;
  }
  const resumo = await carregar("atos.json");
  for (const controlo of campo.form.elements) controlo.disabled = false;
  const aviso = (texto) => por(caixa, el("p", { class: "menor", text: texto }));
  const estado = { tipo: TODOS, eleitos: false };
  let vez = 0; // a slow answer must not replace a newer view
  por(barra, 
    escolha("Eleição", [[TODOS, "— todas —"], ...resumo.tipos], estado.tipo, (escolhido) => {
      estado.tipo = escolhido;
      procurar(campo.value).catch((erro) => falha(caixa, erro));
    }),
    visto("Só quem a fonte dá como eleito", estado.eleitos, (ligado) => {
      estado.eleitos = ligado;
      procurar(campo.value).catch((erro) => falha(caixa, erro));
    }),
  );

  // The acts that have lists of names, by family; each leads to those lists.
  function oQueHa() {
    const comNomes = Object.values(resumo.atos).filter((ato) => Object.keys(ato[5] ?? {}).length);
    if (!comNomes.length) return null;
    const familias = resumo.tipos
      .map(([codigo, nome]) => [codigo, nome, comNomes.filter((ato) => ato[2] === codigo).length])
      .filter(([, , quantos]) => quantos);
    return [
      el("h2", { text: "Onde há nomes" }),
      el("p", { class: "menor", text: `${numero(comNomes.length)} atos têm listas de candidatos ou mapas de eleitos com nomes.` }),
      el(
        "ul",
        { class: "cartoes" },
        familias.map(([codigo, nome, quantos]) =>
          el("li", {}, el("a", { href: `${raiz}listas.html?tipo=${codigo}` }, nome, el("span", { class: "menor", text: ` ${quantos} ${quantos === 1 ? "ato" : "atos"}` }))),
        ),
      ),
    ];
  }

  async function procurar(texto) {
    const palavras = semAcentos(texto).split(/\s+/).filter(Boolean);
    const ultima = palavras[palavras.length - 1] ?? "";
    if (ultima.length < 3) {
      const como = el("p", { class: "menor", text: "Escreva o último apelido, com pelo menos três letras; pode pôr outros nomes antes." });
      // before anything is typed, the page says what there is to look for: counts of acts, never names
      por(caixa, como, palavras.length ? null : oQueHa());
      return;
    }
    const chave = /^[a-z]{2}/.test(ultima) ? ultima.slice(0, 2) : "0";
    if (!chaves.has(chave)) {
      aviso("Sem resultados.");
      return;
    }
    vez += 1;
    const minha = vez;
    const indice = await carregar(`pessoas/indice-${chave}.json`);
    if (minha !== vez) return;
    const achados = indice.filter(
      ([, nome, , , tipos, eleito]) =>
        nomeCorresponde(nome, palavras) &&
        (!estado.tipo || String(tipos ?? "").split(" ").includes(estado.tipo)) &&
        (!estado.eleitos || eleito === true),
    );
    if (!achados.length) {
      aviso("Sem resultados.");
      return;
    }
    const nomeDoTipo = new Map(resumo.tipos);
    const { no } = tabela({
      legenda: "Pessoas encontradas",
      linhas: achados,
      colunas: [
        {
          titulo: "Nome",
          cabecalho: true,
          valor: (entrada) => entrada[1],
          celula: ([id, nome]) => el("a", { href: `#p=${id}`, text: nome }),
        },
        { titulo: "Candidaturas", n: true, valor: (entrada) => entrada[2] },
        { titulo: "Último ato", n: true, valor: (entrada) => entrada[3], celula: (entrada) => String(entrada[3]) },
        {
          titulo: "Eleições",
          celula: (entrada) =>
            String(entrada[4] ?? "")
              .split(" ")
              .filter(Boolean)
              .map((codigo) => nomeDoTipo.get(codigo) ?? codigo)
              .join(" · ") || null,
        },
        // absent where a source of the person's candidacies does not say who was elected
        { titulo: "Eleito", valor: (entrada) => (entrada[5] === true ? "sim" : entrada[5] === false ? "não" : null) },
      ],
    });
    por(caixa, el("p", { class: "menor", text: `${numero(achados.length)} pessoas.` }), no);
  }

  // A candidacy is [act, organ, territory, sigla, position, effective, elected, source, name, how it was tied].
  async function mostrar(id) {
    vez += 1;
    const minha = vez;
    const grupo = await carregar(`pessoas/${id.slice(2, 4)}.json`);
    if (minha !== vez) return;
    const suas = grupo[id];
    if (!suas) {
      aviso("Sem resultados.");
      return;
    }
    const simNao = (valor, sim, nao) => (valor === true ? sim : valor === false ? nao : null);
    por(caixa, 
      el("p", { class: "voltar" }, el("a", { href: `${raiz}pessoas.html`, text: "Voltar à pesquisa" })),
      el("h2", { text: suas[suas.length - 1][11] ?? suas[suas.length - 1][8] }),
      tabela({
        legenda: "Candidaturas",
        linhas: suas,
        ordem: { coluna: 0, sentido: -1 },
        colunas: [
          {
            titulo: "Ato",
            cabecalho: true,
            valor: (linha) => resumo.atos[linha[0]]?.[1] ?? linha[0],
            celula: (linha) =>
              el("a", {
                href: `${raiz}atos/${linha[0]}.html#f-${String(linha[7]).split("/").pop()}`,
                text: resumo.atos[linha[0]]?.[0] ?? linha[0],
              }),
          },
          { titulo: "Órgão", valor: (linha) => resumo.orgaos[linha[1]] ?? linha[1] },
          { titulo: "Território", valor: (linha) => linha[2] },
          { titulo: "Lista", valor: (linha) => linha[3] },
          { titulo: "Posição", n: true, valor: (linha) => linha[4] },
          { titulo: "Lugar", valor: (linha) => simNao(linha[5], "efetivo", "suplente") },
          { titulo: "Eleito", valor: (linha) => simNao(linha[6], "sim", "não") },
          {
            titulo: "Nome na fonte",
            valor: (linha) => linha[8],
            // a name the project typed from an image is not the text of the source
            celula: (linha) => {
              const marca = marcaDaTranscricao(linha[10]);
              return marca ? el("span", {}, linha[8], " ", el("span", { class: "menor", text: `(${marca})` })) : linha[8];
            },
          },
          { titulo: "Ligação", valor: (linha) => linha[9] },
        ],
      }).no,
      el("p", { class: "fonte" }, "A ligação entre atos é automática. Para corrigir ou retirar um nome: ", el("a", { href: `${raiz}privacidade.html`, text: "Privacidade e retificação" }), "."),
    );
  }

  const atualizar = () => {
    const partes = /^#p=(p-[0-9a-f]{16})$/.exec(location.hash);
    barra.hidden = campo.form.hidden = Boolean(partes);
    const feito = partes ? mostrar(partes[1]) : procurar(campo.value);
    feito.catch((erro) => falha(caixa, erro));
  };
  campo.form.addEventListener("submit", (evento) => {
    evento.preventDefault();
    if (location.hash) history.replaceState(null, "", location.pathname.replace(/^\/+/, "/"));
    procurar(campo.value).catch((erro) => falha(caixa, erro));
  });
  window.addEventListener("hashchange", atualizar);
  atualizar();
}
