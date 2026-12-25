// Script of the site: search and the walk through territories.
// No dependencies and no requests to other hosts. Everything shown comes from
// the JSON documents under dados/, and is written to the page as text, never
// as markup.

const raiz = document.body.dataset.raiz ?? "";
const NOME_SEGURO = /^[A-Za-z0-9][A-Za-z0-9_-]*$/;
const NIVEIS = {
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
const COM_HISTORICO = new Set(["pais", "total", "estrangeiro", "regiao", "distrito", "ilha", "concelho"]);
const ORDEM_NIVEL = ["total", "pais", "estrangeiro", "regiao", "distrito", "ilha", "concelho", "freguesia"];
const APURAMENTO = { provisorio: "provisório", definitivo: "definitivo" };
const MAXIMO = 100;

function el(tag, props = {}, ...filhos) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "text") node.textContent = value;
    else if (key === "class") node.className = value;
    else node.setAttribute(key, value === true ? "" : value);
  }
  for (const filho of filhos.flat()) {
    if (filho !== null && filho !== undefined) node.append(filho);
  }
  return node;
}

function numero(valor) {
  if (!Number.isInteger(valor)) return "—";
  return String(valor).replace(/\B(?=(\d{3})+(?!\d))/g, "\u202f");
}

function percentagem(parte, todo) {
  if (!Number.isInteger(parte) || !Number.isInteger(todo) || todo <= 0) return "—";
  return ((100 * parte) / todo).toFixed(2).replace(".", ",") + "\u202f%";
}

// A hash someone typed may not be a valid encoding.
function descodificar(texto) {
  try {
    return decodeURIComponent(texto);
  } catch {
    return "";
  }
}

function semAcentos(texto) {
  return String(texto ?? "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

const documentos = new Map();

function carregar(caminho) {
  if (!documentos.has(caminho)) {
    documentos.set(
      caminho,
      fetch(`${raiz}dados/${caminho}`).then((resposta) => {
        if (!resposta.ok) throw new Error(`${caminho}: ${resposta.status}`);
        return resposta.json();
      }),
    );
  }
  return documentos.get(caminho);
}

function tabela(cabecalhos, linhas, legenda) {
  return el(
    "div",
    { class: "rolar" },
    el(
      "table",
      {},
      legenda ? el("caption", { class: "oculto", text: legenda }) : null,
      el(
        "thead",
        {},
        el("tr", {}, cabecalhos.map(([texto, n]) => el("th", { scope: "col", class: n ? "n" : null, text: texto }))),
      ),
      el("tbody", {}, linhas),
    ),
  );
}

function celulas(valores) {
  return valores.map((valor) =>
    valor instanceof Node ? el("td", {}, valor) : el("td", { class: "n", text: numero(valor) }),
  );
}

function falha(caixa, erro) {
  caixa.replaceChildren(el("p", { class: "nota", text: `Não foi possível ler os dados (${erro.message}).` }));
}

// --- Results of one act, by territory -------------------------------------

// A row is [territory, name, level, parent, electors, voters, blank, null,
// seats, source, message, [[option, votes, seats], ...]].
function explorador(caixa) {
  const ato = caixa.dataset.ato;
  const orgaos = caixa.dataset.orgaos.split(",").filter((orgao) => NOME_SEGURO.test(orgao));
  const rotulo = caixa.dataset.opcao || "Lista";
  const nomes = (caixa.dataset.nomes ?? "").split("|");
  let atual = { orgao: orgaos[0], unidade: "", tid: "" };
  let mostrado = false;

  function lerEstado() {
    const partes = /^#t=([^/]*)\/([^/]*)\/([^/]*)$/.exec(descodificar(location.hash));
    if (!partes) return null;
    const [, orgao, unidade, tid] = partes;
    return { orgao: orgaos.includes(orgao) ? orgao : orgaos[0], unidade, tid };
  }

  const destino = (orgao, unidade, tid) => `#t=${orgao}/${unidade}/${encodeURIComponent(tid)}`;

  function detalhe(linha, doc) {
    const [, nome, nivel, , inscritos, votantes, brancos, nulos, mandatos, fonte, mensagem, votos] = linha;
    const comMandatos = votos.some((voto) => voto[2] !== null);
    const numeros = [
      ["Inscritos", inscritos],
      ["Votantes", votantes],
      ["Brancos", brancos],
      ["Nulos", nulos],
      ["Mandatos", mandatos],
    ].filter(([, valor]) => valor !== null);
    const fonteId = doc.fontes[fonte] ?? "";
    const ancora = `f-${fonteId.split("/").pop()}`;
    const titulo = document.getElementById(ancora)?.dataset.fonte ?? fonteId;
    return el(
      "section",
      { class: "resumo" },
      el("h3", {}, nome, " ", el("span", { class: "menor", text: NIVEIS[nivel] ?? nivel })),
      el("dl", { class: "numeros" }, numeros.map(([nomeDoNumero, valor]) =>
        el("div", {}, el("dt", { text: nomeDoNumero }), el("dd", { text: numero(valor) })),
      )),
      mensagem ? el("p", { class: "nota", text: mensagem }) : null,
      tabela(
        [[rotulo], ["Votos", true], ["% dos votantes", true], ...(comMandatos ? [["Mandatos", true]] : [])],
        votos.map(([opcao, quantos, eleitos]) => {
          const [sigla, denominacao] = doc.opcoes[opcao] ?? ["", null];
          return el(
            "tr",
            {},
            el("th", { scope: "row" }, sigla || "(sem sigla)", denominacao ? el("span", { class: "menor", text: ` ${denominacao}` }) : null),
            el("td", { class: "n", text: numero(quantos) }),
            el("td", { class: "n", text: percentagem(quantos, votantes) }),
            comMandatos ? el("td", { class: "n", text: numero(eleitos) }) : null,
          );
        }),
        `Votos em ${nome}`,
      ),
      el("p", { class: "fonte" }, "Fonte: ", el("a", { href: `#${ancora}`, text: titulo })),
    );
  }

  function lista(linhas, doc, ligar) {
    const nivel = (linha) => (ORDEM_NIVEL.indexOf(linha[2]) + 99) % 99;
    const ordenadas = [...linhas].sort((a, b) => nivel(a) - nivel(b) || a[1].localeCompare(b[1], "pt"));
    return tabela(
      [["Território"], ["Nível"], ["Inscritos", true], ["Votantes", true], ["Brancos", true], ["Nulos", true], ["Mais votada"]],
      ordenadas.map((linha) => {
        const primeiro = linha[11][0];
        const sigla = primeiro ? (doc.opcoes[primeiro[0]] ?? [""])[0] : "";
        return el(
          "tr",
          {},
          el("th", { scope: "row" }, el("a", { href: ligar(linha), text: linha[1] })),
          el("td", { text: NIVEIS[linha[2]] ?? linha[2] }),
          ...celulas([linha[4], linha[5], linha[6], linha[7]]),
          el("td", { text: primeiro ? `${sigla} (${numero(primeiro[1])})` : "—" }),
        );
      }),
      "Territórios",
    );
  }

  async function mostrar() {
    const { orgao } = atual;
    const topo = await carregar(`atos/${ato}/${orgao}/topo.json`);
    const unidades = new Set(topo.unidades);
    const unidade = unidades.has(atual.unidade) && NOME_SEGURO.test(atual.unidade) ? atual.unidade : "";
    const doc = unidade ? await carregar(`atos/${ato}/${orgao}/${unidade}.json`) : topo;
    const porId = new Map(doc.linhas.map((linha) => [linha[0], linha]));
    const noTopo = new Map(topo.linhas.map((linha) => [linha[0], linha]));
    const linha = porId.get(atual.tid) ?? null;
    const ligarTopo = (l) => destino(orgao, unidades.has(l[0]) ? l[0] : "", l[0]);
    const ligar = unidade ? (l) => destino(orgao, unidade, l[0]) : ligarTopo;

    const partes = [];
    if (orgaos.length > 1) {
      partes.push(
        el("div", { class: "separadores", role: "group", "aria-label": "Órgão" }, orgaos.map((codigo) => {
          const botao = el("button", { type: "button", "aria-pressed": String(codigo === orgao), text: nomes[orgaos.indexOf(codigo)] || codigo });
          botao.addEventListener("click", () => {
            location.hash = destino(codigo, atual.unidade, atual.tid);
          });
          return botao;
        })),
      );
    }
    const caminho = [];
    for (let no = linha; no; no = porId.get(no[3]) ?? (unidade && no[0] === unidade ? noTopo.get(no[3]) : null)) {
      const emTopo = !porId.has(no[0]) || !unidade;
      caminho.unshift(el("li", {}, el("a", { href: emTopo ? ligarTopo(no) : ligar(no), text: no[1] })));
      if (caminho.length > 12) break;
    }
    caminho.unshift(el("li", {}, el("a", { href: destino(orgao, "", ""), text: "Todos" })));
    partes.push(el("nav", { "aria-label": "Caminho" }, el("ol", { class: "caminho" }, caminho)));

    if (linha === null) {
      partes.push(lista(topo.linhas, topo, ligarTopo));
    } else {
      partes.push(detalhe(linha, doc));
      const filhos = doc.linhas.filter((l) => l[3] === linha[0] && l[0] !== linha[0]);
      if (filhos.length) partes.push(el("h3", { text: `Dentro de ${linha[1]}` }), lista(filhos, doc, ligar));
    }
    caixa.replaceChildren(...partes);
  }

  const atualizar = () => {
    const estado = lerEstado();
    if (estado === null && location.hash && mostrado) return; // a link inside the page
    if (estado !== null) atual = estado;
    mostrado = true;
    mostrar().catch((erro) => falha(caixa, erro));
  };
  window.addEventListener("hashchange", atualizar);
  atualizar();
}

// --- Territories ------------------------------------------------------------

async function territorios(caixa) {
  const campo = document.getElementById("q");
  const [indice, resumo] = await Promise.all([carregar("territorios.json"), carregar("atos.json")]);
  const nomes = indice.map((entrada) => semAcentos(entrada[1]));

  function procurar(texto) {
    const palavras = semAcentos(texto).split(/\s+/).filter(Boolean);
    if (!palavras.length) {
      caixa.replaceChildren(el("p", { class: "menor", text: `${numero(indice.length)} territórios com resultados.` }));
      return;
    }
    const achados = [];
    indice.forEach((entrada, i) => {
      if (palavras.every((palavra) => nomes[i].includes(palavra))) achados.push(entrada);
    });
    const peso = (entrada) => {
      const nivel = ORDEM_NIVEL.indexOf(entrada[2]);
      return (semAcentos(entrada[1]).startsWith(palavras[0]) ? 0 : 100) + (nivel < 0 ? 50 : nivel);
    };
    achados.sort((a, b) => peso(a) - peso(b) || a[1].localeCompare(b[1], "pt"));
    const linhas = achados.slice(0, MAXIMO).map(([tid, nome, nivel, pai, ato, unidade]) => {
      const href = COM_HISTORICO.has(nivel)
        ? `#t=${encodeURIComponent(tid)}`
        : `${raiz}atos/${ato}.html#t=/${unidade ?? ""}/${encodeURIComponent(tid)}`;
      return el(
        "tr",
        {},
        el("th", { scope: "row" }, el("a", { href, text: nome })),
        el("td", { text: NIVEIS[nivel] ?? nivel }),
        el("td", { text: pai ?? "—" }),
        el("td", { text: COM_HISTORICO.has(nivel) ? "histórico" : (resumo.atos[ato]?.[0] ?? ato) }),
      );
    });
    caixa.replaceChildren(
      el("p", { class: "menor", text: `${numero(achados.length)} resultados${achados.length > MAXIMO ? `, os primeiros ${MAXIMO}` : ""}.` }),
      tabela([["Território"], ["Nível"], ["Em"], ["Abre"]], linhas, "Territórios encontrados"),
    );
  }

  async function historico(tid) {
    const dados = await carregar(`historico/${tid}.json`);
    const partes = [el("h2", {}, dados.nome, " ", el("span", { class: "menor", text: NIVEIS[dados.nivel] ?? dados.nivel }))];
    const porOrgao = new Map();
    for (const linha of dados.atos) {
      if (!porOrgao.has(linha[1])) porOrgao.set(linha[1], []);
      porOrgao.get(linha[1]).push(linha);
    }
    for (const [orgao, linhas] of porOrgao) {
      partes.push(el("h3", { text: resumo.orgaos[orgao] ?? orgao }));
      partes.push(
        tabela(
          [["Ato"], ["Inscritos", true], ["Votantes", true], ["Brancos", true], ["Nulos", true], ["Mais votadas"], ["Apuramento"], ["Fonte"]],
          linhas
            .slice()
            .reverse()
            .map(([ato, , inscritos, votantes, brancos, nulos, , apuramento, fonte, votos]) => {
              const [designacao, , , , fontes] = resumo.atos[ato] ?? [ato, "", "", [], {}];
              const [titulo, oficial] = fontes[fonte] ?? [fonte, true];
              return el(
                "tr",
                {},
                el("th", { scope: "row" }, el("a", { href: `${raiz}atos/${ato}.html`, text: designacao })),
                ...celulas([inscritos, votantes, brancos, nulos]),
                el("td", { text: votos.slice(0, 3).map(([sigla, quantos]) => `${sigla} ${numero(quantos)}`).join(" · ") || "—" }),
                el("td", { text: APURAMENTO[apuramento] ?? "—" }),
                el(
                  "td",
                  {},
                  el("a", { href: `${raiz}atos/${ato}.html#f-${fonte.split("/").pop()}`, text: titulo }),
                  oficial ? null : el("strong", { class: "selo", text: "fonte não oficial" }),
                ),
              );
            }),
          `${resumo.orgaos[orgao] ?? orgao} em ${dados.nome}`,
        ),
      );
    }
    caixa.replaceChildren(...partes);
  }

  const atualizar = () => {
    const partes = /^#t=(.+)$/.exec(location.hash);
    const tid = partes ? descodificar(partes[1]) : "";
    if (tid && NOME_SEGURO.test(tid)) historico(tid).catch((erro) => falha(caixa, erro));
    else procurar(campo.value);
  };
  campo.value = new URLSearchParams(location.search).get("q") ?? "";
  campo.form.addEventListener("submit", (evento) => {
    evento.preventDefault();
    if (location.hash) history.replaceState(null, "", location.pathname);
    procurar(campo.value);
  });
  campo.addEventListener("input", () => {
    if (!location.hash) procurar(campo.value);
  });
  window.addEventListener("hashchange", atualizar);
  atualizar();
}

// --- Parties and lists ------------------------------------------------------

async function partidos(caixa) {
  const campo = document.getElementById("q");
  const [linhas, resumo] = await Promise.all([carregar("partidos.json"), carregar("atos.json")]);
  const porSigla = new Map();
  for (const linha of linhas) {
    const sigla = linha[2] ?? "";
    if (!porSigla.has(sigla)) porSigla.set(sigla, []);
    porSigla.get(sigla).push(linha);
  }
  const ano = (ato) => (resumo.atos[ato]?.[1] ?? "").slice(0, 4);

  function listar(texto) {
    const procura = semAcentos(texto.trim());
    const siglas = [...porSigla.keys()].filter((sigla) => semAcentos(sigla).includes(procura));
    siglas.sort((a, b) => porSigla.get(b).length - porSigla.get(a).length || a.localeCompare(b, "pt"));
    caixa.replaceChildren(
      el("p", { class: "menor", text: `${numero(siglas.length)} siglas.` }),
      tabela(
        [["Sigla"], ["Resultados", true], ["Primeiro ato"], ["Último ato"]],
        siglas.slice(0, 2 * MAXIMO).map((sigla) => {
          const suas = porSigla.get(sigla);
          return el(
            "tr",
            {},
            el("th", { scope: "row" }, el("a", { href: `#s=${encodeURIComponent(sigla)}`, text: sigla || "(sem sigla)" })),
            el("td", { class: "n", text: numero(suas.length) }),
            el("td", { text: ano(suas[0][0]) }),
            el("td", { text: ano(suas[suas.length - 1][0]) }),
          );
        }),
        "Siglas",
      ),
    );
  }

  function mostrar(sigla) {
    const suas = porSigla.get(sigla) ?? [];
    caixa.replaceChildren(
      el("h2", { text: sigla || "(sem sigla)" }),
      el("p", { class: "menor", text: "Resultado mais abrangente de cada ato, tal como a fonte o publica. A fonte está na página do ato." }),
      tabela(
        [["Ato"], ["Órgão"], ["Votos", true], ["Mandatos", true]],
        suas
          .slice()
          .reverse()
          .map(([ato, orgao, , votos, mandatos]) =>
            el(
              "tr",
              {},
              el("th", { scope: "row" }, el("a", { href: `${raiz}atos/${ato}.html`, text: resumo.atos[ato]?.[0] ?? ato })),
              el("td", { text: resumo.orgaos[orgao] ?? orgao }),
              el("td", { class: "n", text: numero(votos) }),
              el("td", { class: "n", text: numero(mandatos) }),
            ),
          ),
        `Resultados de ${sigla}`,
      ),
    );
  }

  const atualizar = () => {
    const partes = /^#s=(.*)$/.exec(location.hash);
    if (partes) mostrar(descodificar(partes[1]));
    else listar(campo.value);
  };
  campo.form.addEventListener("submit", (evento) => {
    evento.preventDefault();
    if (location.hash) history.replaceState(null, "", location.pathname);
    listar(campo.value);
  });
  campo.addEventListener("input", () => {
    if (!location.hash) listar(campo.value);
  });
  window.addEventListener("hashchange", atualizar);
  atualizar();
}

// --- Candidates -------------------------------------------------------------

async function pessoas(caixa) {
  const campo = document.getElementById("q");
  let chaves;
  try {
    chaves = new Set(await carregar("pessoas/indice.json"));
  } catch {
    campo.form.hidden = true;
    return;
  }
  const resumo = await carregar("atos.json");
  for (const controlo of campo.form.elements) controlo.disabled = false;
  const aviso = (texto) => caixa.replaceChildren(el("p", { class: "menor", text: texto }));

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
    const indice = await carregar(`pessoas/indice-${chave}.json`);
    const achados = indice.filter(([, nome]) => {
      const partes = semAcentos(nome).split(/\s+/);
      return (
        (partes[partes.length - 1] ?? "").startsWith(ultima) &&
        palavras.slice(0, -1).every((palavra) => partes.some((parte) => parte.startsWith(palavra)))
      );
    });
    if (!achados.length) {
      aviso("Sem resultados.");
      return;
    }
    caixa.replaceChildren(
      el("p", { class: "menor", text: `${numero(achados.length)} resultados${achados.length > MAXIMO ? `, os primeiros ${MAXIMO}` : ""}.` }),
      tabela(
        [["Nome"], ["Candidaturas", true], ["Último ato"]],
        achados.slice(0, MAXIMO).map(([id, nome, quantas, ano]) =>
          el(
            "tr",
            {},
            el("th", { scope: "row" }, el("a", { href: `#p=${id}`, text: nome })),
            el("td", { class: "n", text: numero(quantas) }),
            el("td", { text: String(ano) }),
          ),
        ),
        "Pessoas encontradas",
      ),
    );
  }

  async function mostrar(id) {
    const grupo = await carregar(`pessoas/${id.slice(2, 4)}.json`);
    const linhas = grupo[id];
    if (!linhas) {
      aviso("Sem resultados.");
      return;
    }
    const simNao = (valor, sim, nao) => (valor === true ? sim : valor === false ? nao : "—");
    caixa.replaceChildren(
      el("h2", { text: linhas[linhas.length - 1][8] }),
      tabela(
        [["Ato"], ["Órgão"], ["Território"], ["Lista"], ["Posição", true], ["Lugar"], ["Eleito"], ["Nome na fonte"], ["Ligação"]],
        linhas
          .slice()
          .reverse()
          .map(([ato, orgao, territorio, sigla, ordem, efetivo, eleito, fonte, nome, metodo]) =>
            el(
              "tr",
              {},
              el("th", { scope: "row" }, el("a", { href: `${raiz}atos/${ato}.html#f-${fonte.split("/").pop()}`, text: resumo.atos[ato]?.[0] ?? ato })),
              el("td", { text: resumo.orgaos[orgao] ?? orgao }),
              el("td", { text: territorio }),
              el("td", { text: sigla ?? "—" }),
              el("td", { class: "n", text: numero(ordem) }),
              el("td", { text: simNao(efetivo, "efetivo", "suplente") }),
              el("td", { text: simNao(eleito, "sim", "não") }),
              el("td", { text: nome }),
              el("td", { text: metodo ?? "—" }),
            ),
          ),
        "Candidaturas",
      ),
      el("p", { class: "fonte" }, "A ligação entre atos é automática. Para corrigir ou retirar um nome: ", el("a", { href: `${raiz}privacidade.html`, text: "Privacidade e retificação" }), "."),
    );
  }

  const atualizar = () => {
    const partes = /^#p=(p-[0-9a-f]{16})$/.exec(location.hash);
    const feito = partes ? mostrar(partes[1]) : procurar(campo.value);
    feito.catch((erro) => falha(caixa, erro));
  };
  campo.form.addEventListener("submit", (evento) => {
    evento.preventDefault();
    if (location.hash) history.replaceState(null, "", location.pathname);
    procurar(campo.value).catch((erro) => falha(caixa, erro));
  });
  window.addEventListener("hashchange", atualizar);
  atualizar();
}

const PAGINAS = { explorador, territorios, partidos, pessoas };
for (const [id, iniciar] of Object.entries(PAGINAS)) {
  const caixa = document.getElementById(id);
  if (caixa) Promise.resolve(iniciar(caixa)).catch((erro) => falha(caixa, erro));
}
