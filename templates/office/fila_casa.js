// Fila della casa nell'ufficio: gli ordini in attesa, quello in corso e gli ultimi finiti, con il pulsante «Passa per primo».
"use strict";

(function (root) {
  const STATI = {
    "in corso": "La casa ci sta lavorando",
    "in attesa": "In testa alla fila, in attesa che parta",
    "interrotto": "Interrotto: non ha finito",
    "in coda": "In attesa del suo turno",
    "da riprovare": "Da riprovare: aspetta il suo turno",
  };

  /** L'esito di un ordine finito, in parole semplici. */
  function esito(dettaglio) {
    const testo = String(dettaglio || "");
    if (/non approvat/i.test(testo)) return "Finito, da rifare";
    if (/approvat/i.test(testo)) return "Finito, approvato dal Revisore";
    if (/servizi non pronti/i.test(testo)) return "Non partito: servizi non pronti";
    if (/non serve più/i.test(testo)) return "Non serve più";
    return "Esito non registrato";
  }

  /** Una frase per ogni voce della fila. */
  const frase = (voce) => {
    if (voce.stato === "finito") return esito(voce.dettaglio);
    if (voce.stato === "fermo") return `Fermo. ${voce.motivo || ""}`.trim();
    return STATI[voce.stato] || voce.stato;
  };

  const aspetta = (voce) => voce.stato === "in coda" || voce.stato === "da riprovare";

  /** Prima quello in corso, poi la coda nell'ordine di lancio, poi i fermi, poi gli ultimi finiti (il più recente per primo). */
  function ordina(lista, ultimiFiniti = 8) {
    const di = (stato) => lista.filter((voce) => voce.stato === stato);
    return [...di("in corso"), ...di("in attesa"), ...lista.filter(aspetta), ...di("fermo"), ...di("finito").slice(-ultimiFiniti).reverse()];
  }

  /** Messaggio per la fila: se vuota dice che è vuota, se ci sono errori consecutivi dice che riprova. */
  function messaggioFila(errori, vuota) {
    if (vuota) return "La fila è vuota.";
    if (errori > 0) return "Non riesco a caricare la fila: riprovo tra poco.";
    return "";
  }

  const api = { esito, frase, ordina, messaggioFila };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
  // Segnala a diagnosi.js che questo pezzo è partito (anche se poi la pagina non ha il posto per mostrarlo).
  root.Pezzi = root.Pezzi || {};
  root.Pezzi.FilaCasa = true;

  const doc = root.document;
  const pannello = doc.querySelector(".room-panel");
  if (!pannello) return;
  const stanza = doc.createElement("div");
  stanza.id = "fila-room";
  stanza.hidden = true;
  const messaggio = doc.createElement("p");
  messaggio.setAttribute("role", "status");
  const griglia = doc.createElement("div");
  griglia.className = "claude-tiles";
  stanza.append(messaggio, griglia);
  pannello.append(stanza);
  let aperto = false;
  let caricamentoInCorso = false;
  let erroriConsecutivi = 0;
  let ultimaListaBuona = [];

  function elemento(tag, classe, testo) {
    const el = doc.createElement(tag);
    if (classe) el.className = classe;
    if (testo !== undefined) el.textContent = testo;
    return el;
  }

  /** Restituisce testo sicuro: forza l'escape HTML via textContent. */
  function sanitizza(testo) {
    const div = doc.createElement("div");
    div.textContent = String(testo ?? "");
    return div.textContent;
  }

  function apri(vero) {
    aperto = vero;
    stanza.hidden = !aperto;
    for (const id of nascondibili) { const el = doc.getElementById(id); if (el) el.style.display = aperto ? "none" : ""; }
    for (const el of doc.querySelectorAll(".auto, .sala-filtri")) el.style.display = aperto ? "none" : "";
    void carica();
  }

  async function passaPerPrimo(voce) {
    if (!root.confirm(`Metto «${voce.nome}» per primo?\n\nNon parte insieme agli altri: parte appena la casa è libera.`)) return;
    try {
      const risposta = await root.fetch("/api/fila/in-testa", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Ufficio": "1" },
        body: JSON.stringify({ ordine: voce.ordine }),
      });
      messaggio.textContent = String((await risposta.json()).testo || "");
    } catch {
      messaggio.textContent = "Non riesco a parlare con l'ufficio: riprova tra poco.";
    }
    void carica();
  }

  function disegna(lista) {
    griglia.replaceChildren(...ordina(lista).map((voce) => {
      const classe = voce.stato === "in corso" ? "run" : aspetta(voce) || voce.stato === "in attesa" ? "warn" : "";
      const scheda = elemento("div", `tile ${classe}`);
      const testa = elemento("div", "tile-head");
      testa.append(elemento("b", "proj", sanitizza(voce.nome)), elemento("span", "status", frase(voce)));
      scheda.append(testa, elemento("div", "tile-task", sanitizza(voce.descrizione || "")));
      if (voce.stato === "in coda") {
        const pulsante = elemento("button", "pill", "Passa per primo");
        pulsante.type = "button";
        pulsante.addEventListener("click", () => passaPerPrimo(voce));
        scheda.append(pulsante);
      }
      return scheda;
    }));
  }

  async function carica() {
    if (!aperto || caricamentoInCorso) return;
    caricamentoInCorso = true;
    const controller = new root.AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
      const risposta = await root.fetch("/api/fila", { signal: controller.signal });
      clearTimeout(timeout);
      if (!risposta.ok) throw new Error(`HTTP ${risposta.status}`);
      const dati = await risposta.json();
      if (!Array.isArray(dati)) throw new Error("Risposta non è un array");
      ultimaListaBuona = dati;
      erroriConsecutivi = 0;
      disegna(dati);
      messaggio.textContent = messaggioFila(0, dati.length === 0);
    } catch (errore) {
      clearTimeout(timeout);
      if (errore.name === "AbortError") {
        // timeout
      }
      erroriConsecutivi += 1;
      messaggio.textContent = messaggioFila(erroriConsecutivi, false);
      if (erroriConsecutivi >= 3) {
        root.dispatchEvent(new root.ErrorEvent("error", { message: `fila casa: ${errore && errore.message}` }));
      }
      // Non svuota la griglia: resta l'ultimo elenco buono
    } finally {
      caricamentoInCorso = false;
    }
  }

  const nascondibili = ["tiles", "tiles-empty", "status-filter", "search"];
  for (const bottone of doc.querySelectorAll("[data-filter]")) {
    bottone.addEventListener("click", () => {
      apri(bottone.dataset.filter === "fila");
    });
  }

  // All'avvio, se il pulsante fila ha aria-pressed="true", apri subito
  const bottoneFila = doc.querySelector('[data-filter="fila"]');
  if (bottoneFila && bottoneFila.getAttribute("aria-pressed") === "true") {
    apri(true);
  }

  root.setInterval(() => void carica(), 5000);
})(typeof window !== "undefined" ? window : globalThis);
