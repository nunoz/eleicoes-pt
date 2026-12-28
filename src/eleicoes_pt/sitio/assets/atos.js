// The list of acts is whole in the page; this adds the choice of a family.

import { carregar, el, escreverProcura, por, procura } from "./base.js";

export async function atos(caixa) {
  const barra = document.getElementById("filtros-atos");
  const itens = [...caixa.querySelectorAll("li[data-tipo]")];
  let tipos;
  try {
    ({ tipos } = await carregar("atos.json"));
  } catch {
    return; // the list stays whole, only without its filter
  }
  const presentes = tipos.filter(([codigo]) => itens.some((item) => item.dataset.tipo === codigo));

  function mostrar(escolhido) {
    for (const item of itens) item.hidden = Boolean(escolhido) && item.dataset.tipo !== escolhido;
    for (const ano of caixa.querySelectorAll(".ano")) ano.hidden = !ano.querySelector("li:not([hidden])");
    for (const botao of barra.children) botao.setAttribute("aria-pressed", String(botao.value === escolhido));
  }
  const doEndereco = () => {
    const pedido = procura().get("tipo") ?? "";
    return presentes.some(([codigo]) => codigo === pedido) ? pedido : "";
  };

  por(
    barra,
    [["", "Todas"], ...presentes].map(([codigo, nome]) => {
      const botao = el("button", { type: "button", value: codigo, text: nome });
      botao.addEventListener("click", () => {
        escreverProcura({ tipo: codigo });
        mostrar(codigo);
      });
      return botao;
    }),
  );
  window.addEventListener("popstate", () => mostrar(doEndereco()));
  mostrar(doEndereco());
}
