// The three searches of the site (territories, lists, candidates), each with
// its filters. What is typed in the search for a person never goes to the
// address; the other searches keep their filters there.

import {
  APURAMENTO,
  NIVEIS,
  NOME_SEGURO,
  OPCAO,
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
import { barra, linhas as graficoDeLinhas } from "./grafico.js";
import {
  abstencao,
  atribuirCores,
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
const SERIES_DO_TERRITORIO = 6;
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
  const verNaConsulta = (dados, linha, sep = "") => naConsulta({ ato: linha[0], org: linha[1], ...lugarNoAto(dados, linha), sep });

  // A row of a history is [act, organ, electors, voters, blank, null, seats, count, source, [[sigla, votes, seats], ...]].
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
    const serie = evolucao(seus);
    // candidates and answers are others in each act: only the turnout runs through them
    const siglas = resumo.atos[seus[0][0]][2] in OPCAO ? [] : serie.siglas.slice(0, SERIES_DO_TERRITORIO);
    const cores = atribuirCores(siglas);
    const series = siglas.map((nome) => ({ nome: sigla(nome), cor: cores.get(nome), valores: serie.valores.get(nome) }));
    series.push({ nome: "Abstenção (dos inscritos)", cor: 1, valores: serie.abstencao, tracejada: siglas.length > 0 });
    return [
      graficoDeLinhas({
        rotulos: rotulosDeAtos(seus.map((l) => resumo.atos[l[0]][1])),
        detalhes: seus.map((l) => nomeDoAto(l[0])),
        series,
        descricao: `${nomeDoOrgao(orgao)} em ${dados.nome}: ${siglas.length ? "percentagem dos votantes por lista" : "abstenção"} em cada ato`,
      }),
      el("p", {
        class: "menor",
        text: siglas.length
          ? "As seis siglas que chegaram a maior percentagem dos votantes, tal como cada fonte as escreve: uma coligação ou uma mudança de nome é outra linha. A linha tracejada é a abstenção, em percentagem dos inscritos."
          : "Abstenção em percentagem dos inscritos.",
      }),
      siglas.length
        ? el("p", {}, el("a", { href: verNaConsulta(dados, seus[seus.length - 1], "evolucao"), text: "Escolher outras listas para o gráfico" }))
        : null,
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
          celula: (linha) => el("a", { href: verNaConsulta(dados, linha), text: nomeDoAto(linha[0]) }),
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

// A row is [act, organ, sigla, votes, seats, voters of the row].
export async function partidos(caixa) {
  const campo = document.getElementById("q");
  const barra = document.getElementById("filtros-partidos");
  const [linhas, resumo] = await Promise.all([carregar("partidos.json"), carregar("atos.json")]);
  const data = (ato) => resumo.atos[ato]?.[1] ?? "";
  const tipo = (ato) => resumo.atos[ato]?.[2] ?? "";
  const tipos = resumo.tipos.filter(([codigo]) => linhas.some((linha) => tipo(linha[0]) === codigo));
  const inicio = procura();
  const estado = {
    q: inicio.get("q") ?? "",
    tipo: tipos.some(([codigo]) => codigo === inicio.get("tipo")) ? inicio.get("tipo") : TODOS,
    mand: inicio.get("mand") === "1" ? "1" : "",
  };
  campo.value = estado.q;
  const share = (linha) => parte(linha[3], linha[5]);

  function filtros() {
    por(barra, 
      escolha("Eleição", [[TODOS, "— todas —"], ...tipos], estado.tipo, (escolhido) => {
        estado.tipo = escolhido;
        listar(true);
      }),
      visto("Só com mandatos", estado.mand === "1", (ligado) => {
        estado.mand = ligado ? "1" : "";
        listar(true);
      }),
    );
  }

  function listar(guardar) {
    estado.q = campo.value;
    if (guardar) escreverProcura(estado, { substituir: true });
    const porSigla = new Map();
    for (const linha of linhas) {
      if (estado.tipo && tipo(linha[0]) !== estado.tipo) continue;
      const sigla = linha[2] ?? "";
      if (!porSigla.has(sigla)) porSigla.set(sigla, []);
      porSigla.get(sigla).push(linha);
    }
    const siglas = [...porSigla.keys()].filter(
      (sigla) => contem(sigla, estado.q) && (!estado.mand || porSigla.get(sigla).some((linha) => linha[4] > 0)),
    );
    const maximo = (sigla, valor) => porSigla.get(sigla).reduce((maior, linha) => Math.max(maior, valor(linha) ?? 0), 0);
    const { no } = tabela({
      legenda: "Siglas",
      linhas: siglas,
      ordem: { coluna: 1, sentido: -1 },
      colunas: [
        {
          titulo: "Sigla",
          cabecalho: true,
          valor: (sigla) => sigla,
          celula: (sigla) => el("a", { href: `#s=${encodeURIComponent(sigla)}`, text: sigla || "(sem sigla)" }),
        },
        { titulo: "Resultados", n: true, valor: (sigla) => porSigla.get(sigla).length },
        { titulo: "Primeiro ato", n: true, valor: (sigla) => Number(data(porSigla.get(sigla)[0][0]).slice(0, 4)), celula: (sigla) => data(porSigla.get(sigla)[0][0]).slice(0, 4) },
        { titulo: "Último ato", n: true, valor: (sigla) => Number(data(porSigla.get(sigla).at(-1)[0]).slice(0, 4)), celula: (sigla) => data(porSigla.get(sigla).at(-1)[0]).slice(0, 4) },
        { titulo: "Melhor % dos votantes", n: true, valor: (sigla) => maximo(sigla, share), celula: (sigla) => porCento(maximo(sigla, share)) },
        { titulo: "Mais mandatos", n: true, valor: (sigla) => maximo(sigla, (linha) => linha[4]) },
      ],
    });
    por(caixa, el("p", { class: "menor", text: `${numero(siglas.length)} siglas.` }), no);
  }

  function mostrar(sigla) {
    const suas = linhas.filter((linha) => (linha[2] ?? "") === sigla);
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
              series: [{ nome: sigla || "(sem sigla)", cor: 1, valores: serie.map(share) }],
              descricao: `${sigla}: percentagem dos votantes em cada ato, ${resumo.orgaos[orgao] ?? orgao}`,
            })
          : null,
        serie.length > 1
          ? el("p", { class: "menor", text: "Percentagem dos votantes no resultado mais abrangente de cada ato em que a sigla aparece." })
          : null,
      );
    }
    desenhar();
    por(caixa, 
      el("p", { class: "voltar" }, el("a", { href: `${raiz}partidos.html${location.search}`, text: "Voltar à lista" })),
      el("h2", { text: sigla || "(sem sigla)" }),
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
          { titulo: "Votos", n: true, valor: (linha) => linha[3] },
          { titulo: "% dos votantes", n: true, valor: share, celula: (linha) => porCento(share(linha)) },
          { titulo: "Mandatos", n: true, valor: (linha) => linha[4] },
        ],
      }).no,
    );
  }

  const atualizar = () => {
    const partes = /^#s=(.*)$/.exec(location.hash);
    barra.hidden = campo.form.hidden = Boolean(partes);
    if (partes) mostrar(descodificar(partes[1]));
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

  async function procurar(texto) {
    const palavras = semAcentos(texto).split(/\s+/).filter(Boolean);
    const ultima = palavras[palavras.length - 1] ?? "";
    if (ultima.length < 3) {
      aviso("Escreva o último apelido, com pelo menos três letras; pode pôr outros nomes antes.");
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
      el("h2", { text: suas[suas.length - 1][8] }),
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
