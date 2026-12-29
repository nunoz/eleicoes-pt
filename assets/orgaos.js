// The page of an act with several organs has the result of each one after the other.
// This shows one at a time, picked by a tab; the address keeps which.

import { el } from "./base.js";

export function orgaos(caixa) {
  const seccoes = [...caixa.querySelectorAll(":scope > .orgao[id]")];
  if (seccoes.length < 2) return;
  const abas = seccoes.map((seccao, i) => {
    const aba = el("button", {
      type: "button",
      role: "tab",
      id: `aba-${seccao.id}`,
      "aria-controls": seccao.id,
      text: seccao.querySelector("h2")?.textContent ?? seccao.id,
    });
    aba.addEventListener("click", () => escolher(i, true));
    aba.addEventListener("keydown", (evento) => {
      const passo = { ArrowLeft: -1, ArrowRight: 1 }[evento.key];
      if (!passo) return;
      const seguinte = (i + passo + seccoes.length) % seccoes.length;
      escolher(seguinte, true);
      abas[seguinte].focus();
      evento.preventDefault();
    });
    seccao.setAttribute("role", "tabpanel");
    seccao.setAttribute("aria-labelledby", aba.id);
    return aba;
  });

  function escolher(posicao, escrever = false) {
    seccoes.forEach((seccao, i) => {
      seccao.hidden = i !== posicao;
      abas[i].setAttribute("aria-selected", String(i === posicao));
      abas[i].tabIndex = i === posicao ? 0 : -1;
    });
    // the address is replaced, not followed: the page stays where it is
    if (escrever) history.replaceState(null, "", `${location.pathname}${location.search}#${seccoes[posicao].id}`);
  }

  // an address may name an organ, or something inside the result of one
  const doEndereco = () => {
    const alvo = location.hash.length > 1 ? document.getElementById(decodeURIComponent(location.hash.slice(1))) : null;
    return seccoes.findIndex((seccao) => alvo && seccao.contains(alvo));
  };

  caixa.prepend(el("div", { class: "abas", role: "tablist", "aria-label": "Órgãos" }, abas));
  escolher(Math.max(0, doEndereco()));
  addEventListener("hashchange", () => {
    const pedido = doEndereco();
    if (pedido >= 0) escolher(pedido);
  });
}
