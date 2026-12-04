// Fila della casa a pagine: taglia l'elenco in pagine e disegna i pulsanti «Indietro» e «Avanti».
"use strict";

(function (root) {
  /** Porta un numero dentro i limiti, e a 1 se non è un numero. */
  const fissa = (valore, minimo, massimo) => {
    const numero = Number.isFinite(Number(valore)) ? Math.trunc(Number(valore)) : 1;
    return Math.min(Math.max(numero, minimo), massimo);
  };

  /** Prende la pagina richiesta: {voci, pagina, pagine, totale}. La pagina resta tra 1 e l'ultima. */
  function pagina(lista, numeroPagina, perPagina = 10) {
    const elenco = Array.isArray(lista) ? lista : [];
    const taglia = Math.max(1, Math.trunc(Number(perPagina)) || 10);
    const pagine = Math.max(1, Math.ceil(elenco.length / taglia));
    const scelta = fissa(numeroPagina, 1, pagine);
    const da = (scelta - 1) * taglia;
    return { voci: elenco.slice(da, da + taglia), pagina: scelta, pagine, totale: elenco.length };
  }

  /** Disegna «Indietro», «Pagina X di Y» e «Avanti». vaA(numero) viene chiamata al clic. */
  function disegnaControlli(doc, stato, vaA) {
    const barra = doc.createElement("div");
    barra.className = "fila-pagine";
    const indietro = doc.createElement("button");
    indietro.type = "button";
    indietro.className = "pill";
    indietro.textContent = "Indietro";
    indietro.disabled = stato.pagina <= 1;
    indietro.addEventListener("click", () => vaA(stato.pagina - 1));
    const scritta = doc.createElement("span");
    scritta.setAttribute("role", "status");
    scritta.textContent = `Pagina ${stato.pagina} di ${stato.pagine}`;
    const avanti = doc.createElement("button");
    avanti.type = "button";
    avanti.className = "pill";
    avanti.textContent = "Avanti";
    avanti.disabled = stato.pagina >= stato.pagine;
    avanti.addEventListener("click", () => vaA(stato.pagina + 1));
    barra.append(indietro, scritta, avanti);
    return barra;
  }

  const api = { pagina, disegnaControlli };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  root.FilaPagine = api;
})(typeof window !== "undefined" ? window : globalThis);
