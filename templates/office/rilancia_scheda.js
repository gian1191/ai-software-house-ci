// Pulsante «Rilancia» sulla scheda di ogni sessione della casa: compare solo se la sessione è fallita, non approvata o interrotta.
"use strict";

(function (root) {
  const DA_RILANCIARE = ["errore", "non approvata", "interrotta", "interrotta?"];

  /** Sulla scheda il pulsante c'è solo per le sessioni non riuscite: mai per completate, approvate, in corso o ferme. */
  const puoRilanciareScheda = (stato) => DA_RILANCIARE.includes(String(stato || "").trim());

  const domanda = (sessione) =>
    `Rilancio la sessione «${sessione}»?\n\nLa casa riparte da dove si era fermata e usa solo i modelli gratuiti. Se ci sono altri lavori in corso, aspetta il suo turno.`;

  const api = { puoRilanciareScheda, domanda };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const doc = root.document;
  const elenco = doc.getElementById("tiles");
  if (!elenco) return;

  async function invia(sessione) {
    try {
      const risposta = await root.fetch("/api/rilancia", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Ufficio": "1" },
        body: JSON.stringify({ session: sessione }),
      });
      const dati = await risposta.json();
      return { ok: Boolean(dati.ok), testo: String(dati.testo || "") };
    } catch {
      return { ok: false, testo: "Non riesco a parlare con l'ufficio: riprova tra poco." };
    }
  }

  async function rilancia(evento, bottone, sessione) {
    evento.stopPropagation(); // non deve selezionare la scheda
    evento.preventDefault();
    if (!root.confirm(domanda(sessione))) return;
    bottone.textContent = "Rilancio…";
    const esito = await invia(sessione);
    bottone.textContent = esito.ok ? "Rilanciata ✓" : "Non riuscito";
    bottone.title = esito.testo;
  }

  /** Aggiunge il pulsante alle schede che ne hanno diritto (la lista si ridisegna ogni pochi secondi). */
  function segna() {
    for (const scheda of elenco.querySelectorAll(".tile")) {
      if (scheda.querySelector(".rilancia-scheda")) continue;
      const stato = scheda.querySelector(".status")?.textContent;
      const sessione = scheda.querySelector(".tile-name")?.textContent;
      if (!sessione || !puoRilanciareScheda(stato)) continue;
      const bottone = doc.createElement("span"); // dentro un pulsante non può stare un altro pulsante
      bottone.className = "rilancia-scheda pill";
      bottone.setAttribute("role", "button");
      bottone.tabIndex = 0;
      bottone.textContent = "Rilancia ↻";
      bottone.title = "Fa ripartire la sessione da dove si era fermata";
      bottone.addEventListener("click", (evento) => rilancia(evento, bottone, sessione));
      bottone.addEventListener("keydown", (evento) => {
        if (evento.key === "Enter" || evento.key === " ") rilancia(evento, bottone, sessione).catch(() => {});
      });
      scheda.append(bottone);
    }
  }

  new root.MutationObserver(segna).observe(elenco, { childList: true });
  segna();
})(typeof window !== "undefined" ? window : globalThis);
