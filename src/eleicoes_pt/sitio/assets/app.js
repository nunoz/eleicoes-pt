// Script of the site: it starts what each page has.
// No dependencies and no requests to other hosts. Everything shown comes from
// the JSON documents under dados/, and is written to the page as text, never
// as markup.

import { atos } from "./atos.js";
import { falha } from "./base.js";
import { consulta } from "./consulta.js";
import { iniciarPesquisa } from "./pesquisa.js";
import { partidos, pessoas, territorios } from "./pesquisas.js";

iniciarPesquisa();
const PAGINAS = { atos, consulta, territorios, partidos, pessoas };
for (const [id, iniciar] of Object.entries(PAGINAS)) {
  // only a box is filled: a heading of a document may have the same name as anchor
  const caixa = document.querySelector(`div#${id}`);
  if (caixa) Promise.resolve(iniciar(caixa)).catch((erro) => falha(caixa, erro));
}
