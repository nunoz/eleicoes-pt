// The map of the territories under the one chosen, drawn as SVG with no
// library. The shapes come from the official administrative map (CAOP), cut
// down by the pipeline; an act is drawn only where its territories are those
// of the edition (docs/adr/0017). Every figure of the map is also in the table
// of territories. Colours come from the style sheet by class.

import { NIVEIS, NOME_SEGURO, OPCAO, carregar, el, escolha, numero, por, porCento, svg } from "./base.js";
import {
  CLASSES_DO_MAPA,
  MAXIMO_NO_MAPA,
  T,
  abstencao,
  caixaDeTodas,
  classesDoMapa,
  chaveDaOpcao,
  coresDoMapa,
  nomeDaLista,
  notaDasIlhas,
  lugarNoMapa,
  maisVotada,
  parte,
  semAntepassados,
  tamanhoDoMapa,
  temLimites,
} from "./logica.js";

const TODOS = "";
const ABSTENCAO = "abs";
const EMPATE = "(empate)";
const ID_DO_MAPA = "mapa-da-consulta";

const amostra = (classe) =>
  svg("svg", { class: "amostra", viewBox: "0 0 14 14", width: 14, height: 14, "aria-hidden": "true" }, svg("rect", { class: `limite ${classe}`, x: 1, y: 1, width: 12, height: 12, rx: 2 }));

const nomeDaOpcao = (opcao) => `${nomeDaLista(opcao)}${opcao[1] ? ` — ${opcao[1]}` : ""}`;

/**
 * Draw the map of `reunidas.linhas` (rows with the document each came from)
 * into `painel`. `ir` changes the view and `atual` says whether this view is
 * still the one asked for; `fonteDe` gives the link to a source.
 */
export async function mapa({ estado, arvore, painel, ir, atual, reunidas, fonteDe }) {
  const { linhas, niveis, nivel } = reunidas;
  const { linha: aqui } = arvore;
  const rotulo = OPCAO[estado.tipo] ?? "Lista";
  const paraATabela = () => {
    const botao = el("button", { type: "button", class: "ligacao", text: "Ver estes territórios em tabela" });
    botao.addEventListener("click", () => ir({ sep: "territorios" }));
    return botao;
  };

  if (!linhas.length) {
    por(painel, el("p", { class: "menor", text: "A fonte não dá resultados abaixo deste território, neste ato e órgão." }));
    return;
  }
  const guia = await carregar(`atos/${estado.ato}/mapa.json`);
  if (!atual()) return;
  // Only the levels with boundaries are offered, and the one in view: a level that cannot be drawn is in the table.
  const oferecidos = niveis.filter(([valor]) => valor === TODOS || valor === nivel || temLimites(valor, guia));
  const mostrar = () => (oferecidos.length > 1 ? escolha("Mostrar", oferecidos, nivel, (niv) => ir({ niv }, true)) : null);
  const barra = (...controlos) => el("div", { class: "filtros", role: "group", "aria-label": "Filtros do mapa" }, controlos);
  const semMapa = (texto) =>
    por(painel, oferecidos.length > 1 ? barra(mostrar()) : null, el("p", { class: "menor", text: texto }), el("p", {}, paraATabela()));

  // --- The rows that have a shape ----------------------------------------------
  const pais = new Map();
  for (const d of new Set([arvore.topo, ...linhas.map((item) => item.doc)])) {
    for (const outra of d.linhas) pais.set(outra[T.ID], outra[T.PAI]);
  }
  const comLugar = linhas
    .map((item) => ({ ...item, lugar: lugarNoMapa(item.linha[T.ID], item.linha[T.NIVEL], guia) }))
    .filter((item) => item.lugar && NOME_SEGURO.test(item.lugar.edicao) && NOME_SEGURO.test(item.lugar.doc));
  const porLinha = new Map(comLugar.map((item) => [item.linha, item]));
  const livres = semAntepassados(comLugar.map((item) => item.linha), pais).map((l) => porLinha.get(l));
  const ficheiros = [...new Set(livres.map((item) => `${item.lugar.edicao}/${item.lugar.doc}`))];
  if (!ficheiros.length) {
    semMapa("Não há limites para estes territórios neste ato: os seus códigos e nomes não são os de nenhuma edição carregada da carta administrativa.");
    return;
  }
  por(painel, el("p", { class: "menor", text: "A carregar o mapa…" }));
  const lidos = await Promise.all(ficheiros.map((ficheiro) => carregar(`geo/${ficheiro}.json`)));
  if (!atual()) return;
  const formas = new Map(ficheiros.map((ficheiro, i) => [ficheiro, lidos[i].limites ?? {}]));
  const desenhadas = livres
    .map((item) => {
      const doDoc = formas.get(`${item.lugar.edicao}/${item.lugar.doc}`);
      const forma = Object.hasOwn(doDoc, item.lugar.tid) ? doDoc[item.lugar.tid] : null;
      return forma && typeof forma[2] === "string" && Array.isArray(forma[1]) ? { ...item, caixa: forma[1], caminho: forma[2] } : null;
    })
    .filter(Boolean)
    .sort((a, b) => a.linha[T.NOME].localeCompare(b.linha[T.NOME], "pt"));
  const quadro = caixaDeTodas(desenhadas.map((item) => item.caixa));
  if (!quadro) {
    semMapa("Não há limites para estes territórios neste ato.");
    return;
  }

  // --- What the colour says ------------------------------------------------------
  const opcoes = new Map();
  for (const { linha: l, doc: d } of linhas) {
    for (const voto of l[T.VOTOS]) opcoes.set(chaveDaOpcao(d.opcoes[voto[0]]), d.opcoes[voto[0]]);
  }
  const lista = opcoes.has(estado.lista) ? estado.lista : TODOS;
  const medida = estado.med === ABSTENCAO ? ABSTENCAO : lista ? "lista" : "primeira";
  const votoDe = ({ linha: l, doc: d }) => l[T.VOTOS].find((voto) => chaveDaOpcao(d.opcoes[voto[0]]) === lista) ?? null;
  const abst = ({ linha: l }) => parte(abstencao(l[T.INSCRITOS], l[T.VOTANTES]), l[T.INSCRITOS]);
  const primeira = ({ linha: l, doc: d }) => {
    const mais = maisVotada(l);
    if (!mais) return null;
    return mais.empate ? EMPATE : chaveDaOpcao(d.opcoes[mais.opcao]);
  };
  const nomeDe = (chave) => (chave === EMPATE ? EMPATE : nomeDaLista(opcoes.get(chave)));
  const valor = (item) => (medida === ABSTENCAO ? abst(item) : parte(votoDe(item)?.[1], item.linha[T.VOTANTES]));

  let classeDe;
  let legenda;
  if (medida === "primeira") {
    const vitorias = new Map();
    for (const item of desenhadas) {
      const sigla = primeira(item);
      if (sigla) vitorias.set(sigla, (vitorias.get(sigla) ?? 0) + 1);
    }
    const ordem = [...vitorias.keys()]
      .filter((sigla) => sigla !== EMPATE)
      .sort((a, b) => vitorias.get(b) - vitorias.get(a) || nomeDe(a).localeCompare(nomeDe(b), "pt"));
    const cores = coresDoMapa(ordem);
    classeDe = (item) => {
      const sigla = primeira(item);
      if (!sigla) return "vazio";
      return cores.get(sigla) ? `c${cores.get(sigla)}` : "outra";
    };
    const outras = ordem.slice(MAXIMO_NO_MAPA);
    const semVotos = desenhadas.filter((item) => !primeira(item)).length;
    legenda = [
      ...ordem.slice(0, MAXIMO_NO_MAPA).map((sigla) => [`c${cores.get(sigla)}`, `${nomeDe(sigla)} (${numero(vitorias.get(sigla))})`]),
      outras.length
        ? ["outra", `${outras.length === 1 ? nomeDe(outras[0]) : `Outras ${outras.length} ${rotulo === "Lista" ? "listas" : "opções"}`} (${numero(outras.reduce((soma, sigla) => soma + vitorias.get(sigla), 0))})`]
        : null,
      vitorias.has(EMPATE) ? ["outra", `Empate (${numero(vitorias.get(EMPATE))})`] : null,
      semVotos ? ["vazio", `Sem votos na fonte (${numero(semVotos)})`] : null,
    ].filter(Boolean);
  } else {
    const classes = classesDoMapa(desenhadas.map(valor));
    classeDe = (item) => {
      const classe = classes.de(valor(item));
      return classe === null ? "vazio" : `q${classe + 1}`;
    };
    const semValor = desenhadas.filter((item) => classes.de(valor(item)) === null).length;
    legenda = [
      ...Array.from({ length: classes.limites.length ? CLASSES_DO_MAPA : 0 }, (_, i) => [
        `q${i + 1}`,
        `${classes.limites[i]} a ${classes.limites[i + 1]} %`,
      ]),
      semValor ? ["vazio", `Sem valor (${numero(semValor)})`] : null,
    ].filter(Boolean);
  }

  // --- The drawing ---------------------------------------------------------------
  const oQueMostra =
    medida === ABSTENCAO
      ? "abstenção, em percentagem dos inscritos"
      : medida === "lista"
        ? `${nomeDaLista(opcoes.get(lista))}, em percentagem dos votantes`
        : rotulo === "Lista"
          ? "lista mais votada"
          : "opção mais votada";
  const desenho = svg("svg", {
    class: `mapa ${tamanhoDoMapa(desenhadas.length, aqui[T.NIVEL])}`,
    id: ID_DO_MAPA,
    viewBox: quadro.join(" "),
    role: "group",
    tabindex: 0,
    "aria-label": `Mapa de ${aqui[T.NOME]}: ${oQueMostra}, em ${numero(desenhadas.length)} territórios. Setas para percorrer, Enter para abrir.`,
  });
  desenho.style.setProperty("--proporcao", quadro[2] / quadro[3]);
  const tracos = desenhadas.map((item, i) => svg("path", { class: `limite ${classeDe(item)}`, d: item.caminho, "data-i": i }));
  desenho.append(...tracos);
  const leitura = el("div", { class: "mapa-leitura", hidden: true });
  const falada = el("p", { class: "oculto", role: "status" });
  const figura = el("figure", { class: "mapa-caixa" }, desenho, leitura);

  const linhasDaLeitura = (item) => {
    const l = item.linha;
    const mais = maisVotada(l);
    const sigla = primeira(item);
    const voto = lista ? votoDe(item) : null;
    return [
      [NIVEIS[l[T.NIVEL]] ?? l[T.NIVEL], pais.has(l[T.PAI]) && nivel ? (linhas.find((o) => o.linha[T.ID] === l[T.PAI])?.linha[T.NOME] ?? null) : null],
      sigla ? [rotulo === "Lista" ? "Mais votada" : "Mais votado", `${nomeDe(sigla)}${mais && !mais.empate ? ` · ${porCento(parte(mais.votos, l[T.VOTANTES]), 1)}` : ""}`] : null,
      lista ? [nomeDaLista(opcoes.get(lista)), voto ? `${numero(voto[1])} votos · ${porCento(parte(voto[1], l[T.VOTANTES]), 1)}` : "sem votos na fonte"] : null,
      ["Abstenção", abst(item) === null ? "sem valor" : porCento(abst(item), 1)],
      ["Votantes", numero(l[T.VOTANTES])],
    ].filter(Boolean);
  };

  let ativo = -1;
  function realcar(i, onde = null) {
    if (ativo >= 0) tracos[ativo].classList.remove("ativo");
    ativo = i;
    if (i < 0) {
      leitura.hidden = true;
      return;
    }
    const item = desenhadas[i];
    tracos[i].classList.add("ativo");
    desenho.append(tracos[i]); // the last drawn is on top: its border is whole
    por(
      leitura,
      el("strong", { text: item.linha[T.NOME] }),
      el(
        "dl",
        {},
        linhasDaLeitura(item).map(([nome, texto]) => el("div", {}, el("dt", { text: nome }), el("dd", { text: texto ?? "" }))),
      ),
    );
    leitura.hidden = false;
    const caixa = figura.getBoundingClientRect();
    const alvo = onde ?? (() => {
      const r = tracos[i].getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    })();
    const x = alvo.x - caixa.left;
    const y = alvo.y - caixa.top;
    leitura.style.left = "0"; // measured with the whole width at hand, then kept inside the figure
    const largura = leitura.offsetWidth;
    const lado = x < caixa.width / 2 ? x + 14 : x - 14 - largura;
    leitura.style.left = `${Math.max(0, Math.min(lado, caixa.width - largura))}px`;
    leitura.style.top = `${Math.max(0, Math.min(y, caixa.height - leitura.offsetHeight))}px`;
  }
  // A freguesia has nothing under it to map: its own results are shown instead.
  const abrir = (i, comTeclado = false) => {
    const { linha: l, u } = desenhadas[i];
    const folha = l[T.NIVEL] === "freguesia";
    const foco = comTeclado ? { id: folha ? "aba-resultados" : ID_DO_MAPA } : null;
    ir({ ...arvore.destino(l[T.ID], u), niv: TODOS, ...(folha ? { sep: "resultados" } : {}) }, false, foco);
  };
  const indiceDe = (evento) => {
    const traco = evento.target instanceof Element ? evento.target.closest("path[data-i]") : null;
    return traco ? Number(traco.dataset.i) : -1;
  };
  desenho.addEventListener("pointermove", (evento) => {
    if (evento.pointerType !== "mouse") return;
    const i = indiceDe(evento);
    if (i !== ativo) realcar(i, { x: evento.clientX, y: evento.clientY });
  });
  desenho.addEventListener("pointerleave", (evento) => {
    if (evento.pointerType === "mouse") realcar(-1);
  });
  desenho.addEventListener("click", (evento) => {
    const i = indiceDe(evento);
    if (i < 0) realcar(-1);
    // with a finger the first touch reads the territory and the second opens it
    else if ((evento.pointerType ?? "mouse") === "mouse" || i === ativo) abrir(i);
    else realcar(i, { x: evento.clientX, y: evento.clientY });
  });
  desenho.addEventListener("blur", () => realcar(-1));
  desenho.addEventListener("keydown", (evento) => {
    const passos = { ArrowLeft: -1, ArrowUp: -1, ArrowRight: 1, ArrowDown: 1 };
    const n = desenhadas.length;
    if (evento.altKey || evento.ctrlKey || evento.metaKey) return; // the browser's own shortcuts
    if (evento.key === "Escape") realcar(-1);
    else if (evento.key === "Enter" && ativo >= 0) abrir(ativo, true);
    else if (evento.key === "Home") realcar(0);
    else if (evento.key === "End") realcar(n - 1);
    else if (evento.key in passos) realcar(ativo < 0 ? 0 : (ativo + passos[evento.key] + n) % n);
    else return;
    evento.preventDefault();
    falada.textContent =
      ativo < 0
        ? ""
        : `${desenhadas[ativo].linha[T.NOME]}: ${linhasDaLeitura(desenhadas[ativo])
            .slice(1)
            .map(([nome, texto]) => `${nome} ${texto}`)
            .join("; ")}`;
  });

  // --- Around the drawing ----------------------------------------------------------
  const controlos = [
    mostrar(),
    escolha(
      "Pintar por",
      [
        [TODOS, rotulo === "Lista" ? "Lista mais votada" : "Mais votado"],
        [ABSTENCAO, "Abstenção"],
        ...[...opcoes].sort((a, b) => nomeDaOpcao(a[1]).localeCompare(nomeDaOpcao(b[1]), "pt")).map(([chave, o]) => [chave, nomeDaOpcao(o)]),
      ],
      medida === ABSTENCAO ? ABSTENCAO : lista,
      (escolhida) => ir(escolhida === ABSTENCAO ? { med: ABSTENCAO } : { med: TODOS, lista: escolhida }, true),
    ),
  ];
  const edicoes = [...new Set(desenhadas.map((item) => item.lugar.edicao))].sort();
  const fontes = new Set(desenhadas.map(({ linha: l, doc: d }) => d.fontes[l[T.FONTE]]));
  const emFalta = linhas.length - desenhadas.length;
  por(
    painel,
    barra(controlos),
    el(
      "p",
      { class: "menor", role: "status" },
      `${numero(desenhadas.length)} de ${numero(linhas.length)} territórios no mapa.`,
      emFalta ? " Os restantes não têm limites neste ato, ou estão dentro de um território já desenhado; estão todos na tabela." : null,
    ),
    figura,
    falada,
    el("ul", { class: "legenda" }, legenda.map(([classe, texto]) => el("li", {}, amostra(classe), texto))),
    el(
      "p",
      { class: "menor" },
      medida === "primeira"
        ? `As três ${rotulo === "Lista" ? "listas" : "opções"} que ganham mais territórios têm cor; as outras ficam a cinzento, com o nome na leitura de cada território e na tabela. `
        : `Cada classe tem a mesma largura, em pontos percentuais; a cor mais forte é a percentagem mais alta. `,
      notaDasIlhas(desenhadas.map((item) => item.lugar.tid)),
      paraATabela(),
    ),
    el(
      "div",
      { class: "ferramentas" },
      el(
        "p",
        { class: "fonte" },
        fontes.size > 1 ? "Fontes dos resultados: " : "Fonte dos resultados: ",
        [...fontes].flatMap((id, i) => [i ? "; " : null, fonteDe(id)]),
        `. Limites administrativos: CAOP ${edicoes.join(" e ")}, Direção-Geral do Território, CC BY 4.0; geometria simplificada por este projeto. São os limites da edição indicada, que podem diferir dos da data do ato.`,
      ),
    ),
  );
}
