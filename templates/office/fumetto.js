// Fumetti dell'ufficio: li tiene dentro la mappa anche sul telefono, dove uscivano dal bordo destro.
"use strict";

(function (root) {
  /** Di quanto spostare a sinistra il fumetto (numero negativo) perché stia dentro la mappa; 0 se ci sta già. */
  function spostamento(destraFumetto, destraMappa, margine = 4) {
    const fuori = destraFumetto - (destraMappa - margine);
    return fuori > 0 ? -fuori : 0;
  }

  /** Mette il fumetto dentro la mappa, spostandolo a sinistra se esce dal bordo destro. */
  function tieniDentro(fumetto, mappa) {
    if (!fumetto || !mappa) return;
    fumetto.style.left = "0px";
    const spostare = spostamento(fumetto.getBoundingClientRect().right, mappa.getBoundingClientRect().right);
    if (spostare) fumetto.style.left = `${spostare}px`;
  }

  const api = { spostamento, tieniDentro };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
  root.Fumetto = api;
})(typeof window !== "undefined" ? window : globalThis);
