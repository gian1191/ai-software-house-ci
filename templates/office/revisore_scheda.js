// Scheda Revisore nell'ufficio: mostra lo stato delle revisioni (in revisione, approvata, bocciata).
"use strict";

(function (root) {
  const ETICHETTE = {
    "in revisione": "In revisione",
    "approvata": "Approvata e firmata",
    "bocciata": "Bocciata",
  };

  /** Testo per ogni revisione. */
  function testoRev(voce) {
    return ETICHETTE[voce.stato] || voce.stato;
  }

  /** Ordina: prima quelle in revisione, poi approvate, poi bocciate (più recenti prima). */
  function ordinaRev(lista) {
    const priorita = { "in revisione": 0, "approvata": 1, "bocciata": 2 };
    return [...lista].sort((a, b) => {
      const pa = priorita[a.stato] ?? 9;
      const pb = priorita[b.stato] ?? 9;
      if (pa !== pb) return pa - pb;
      return new Date(b.aggiornato || 0) - new Date(a.aggiornato || 0);
    });
  }

  const api = { testoRev, ordinaRev };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const doc = root.document;
  const pannello = doc.querySelector(".room-panel");
  if (!pannello) return;
  const stanza = doc.createElement("div");
  stanza.id = "revisore-room";
  stanza.hidden = true;
  const messaggio = doc.createElement("p");
  messaggio.setAttribute("role", "status");
  const lista = doc.createElement("div");
  lista.className = "claude-tiles";
  stanza.append(messaggio, lista);
  pannello.append(stanza);
  let aperto = false;

  function elemento(tag, classe, testo) {
    const el = doc.createElement(tag);
    if (classe) el.className = classe;
    if (testo !== undefined) el.textContent = testo;
    return el;
  }

  function disegna(dati) {
    lista.replaceChildren(...ordinaRev(dati).map((voce) => {
      const scheda = elemento("div", "tile");
      const testa = elemento("div", "tile-head");
      testa.append(elemento("b", "proj", voce.nome || "Senza nome"), elemento("span", "status", testoRev(voce)));
      scheda.append(testa);
      if (voce.dettaglio) {
        scheda.append(elemento("div", "tile-task", voce.dettaglio));
      }
      return scheda;
    }));
    if (!dati.length) {
      messaggio.textContent = "Nessuna revisione al momento.";
    } else {
      messaggio.textContent = "";
    }
  }

  async function carica() {
    if (!aperto) return;
    try {
      const resp = await root.fetch("/api/revisioni");
      const dati = await resp.json();
      disegna(dati);
    } catch { /* riprova al prossimo giro */ }
  }

  for (const bottone of doc.querySelectorAll("[data-filter]")) {
    bottone.addEventListener("click", () => {
      aperto = bottone.dataset.filter === "revisore";
      stanza.hidden = !aperto;
      if (aperto) void carica();
    });
  }
  root.setInterval(() => void carica(), 5000);
})(typeof window !== "undefined" ? window : globalThis);
