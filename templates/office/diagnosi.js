// Segnala al server gli errori della pagina (serve a capire cosa non va su un telefono).
"use strict";

(function (root) {
  /** Dall'evento di errore del browser a quello che si manda al server. */
  function descrivi(evento) {
    const motivo = evento && evento.reason && evento.reason.message;
    return {
      messaggio: String((evento && (evento.message || motivo)) || "errore sconosciuto"),
      file: String((evento && evento.filename) || "").split("/").pop(),
      riga: String((evento && evento.lineno) || ""),
    };
  }

  /** Se l'evento viene da uno <script> o <link> che non si è caricato, dice quale (altrimenti null). */
  function nonCaricato(evento) {
    const el = evento && evento.target;
    const tag = el && el.tagName ? String(el.tagName).toUpperCase() : "";
    if (tag !== "SCRIPT" && tag !== "LINK") return null;
    const indirizzo = String((el.getAttribute && (el.getAttribute("src") || el.getAttribute("href"))) || el.src || el.href || "");
    const nome = indirizzo.split("?")[0].split("/").pop() || "sconosciuto";
    return { messaggio: `non caricato: ${nome}`, file: nome, riga: "" };
  }

  /** Una frase sullo stato della pagina: quali pezzi sono partiti e se la scheda Claude è stata costruita. */
  function stato(finestra) {
    const si = (nome) => (finestra[nome] ? "sì" : "no");
    const pezzo = (nome) => (finestra.Pezzi && finestra.Pezzi[nome] ? "sì" : "no");
    const doc = finestra.document;
    const stanza = doc && doc.getElementById("claude-room");
    const barra = doc && doc.querySelector && doc.querySelector(".room-bar");
    const script = doc && doc.scripts ? Array.from(doc.scripts).map((s) => String(s.src || "").split("/").pop()).filter(Boolean).join(",") : "?";
    return `stato pagina: Traduttore=${si("Traduttore")}, SalaPagine=${si("SalaPagine")}, `
      + `ClaudeSala=${pezzo("ClaudeSala")}, FilaCasa=${pezzo("FilaCasa")}, `
      + `scheda Claude costruita=${stanza && stanza.children.length > 0 ? "sì" : "no"}, `
      + `barra=${barra ? "sì" : "no"}, stanza=${stanza ? "sì" : "no"}, script=${script}`;
  }

  /** Un foglio è arrivato davvero solo se ha delle regole: in Chrome, se la rete cade o c'è un 404, `sheet` esiste lo stesso ma è vuoto o non si legge. */
  function foglioCaricato(link) {
    if (!link.sheet) return false;
    try {
      const regole = link.sheet.cssRules;
      return !!regole && regole.length > 0;
    } catch { return false; }
  }

  /** I fogli di stile del documento che non si sono caricati: «foglio di stile non caricato: <nome>», uno per foglio. */
  function fogliMancanti(doc) {
    const fogli = doc && doc.querySelectorAll ? Array.from(doc.querySelectorAll('link[rel="stylesheet"]')) : [];
    return fogli.filter((link) => !foglioCaricato(link)).map((link) => {
      const indirizzo = String((link.getAttribute && link.getAttribute("href")) || link.href || "");
      const nome = indirizzo.split("?")[0].split("/").pop() || "sconosciuto";
      return { messaggio: `foglio di stile non caricato: ${nome}`, file: nome, riga: "" };
    });
  }

  const CHIAVE_PACCO = "paccoNonArrivato"; // la scrive pacco_riprova.js quando il pacco non arriva

  /** Dalle voci salvate dal telefono alle righe da mandare: «pacco non arrivato alle 16:02: <cosa>». */
  function righePacco(testo) {
    let voci;
    try { voci = JSON.parse(testo || "[]"); } catch { return []; }
    if (!Array.isArray(voci)) return [];
    return voci.filter((v) => v && typeof v.cosa === "string").slice(-10).map((v) => {
      const data = new Date(v.quando);
      const ora = Number.isNaN(data.getTime()) ? "ora sconosciuta"
        : `${String(data.getHours()).padStart(2, "0")}:${String(data.getMinutes()).padStart(2, "0")}`;
      return { messaggio: `pacco non arrivato alle ${ora}: ${v.cosa}`, file: "pacco_riprova.js", riga: "" };
    });
  }

  const api = { descrivi, stato, nonCaricato, fogliMancanti, righePacco };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  let inviati = 0;
  function invia(contenuto, vecchio = false) {
    if (!vecchio) { // le righe arrivate dal telefono (un'apertura fa) non consumano il limite di questa
      if (inviati >= 12) return; // pochi messaggi, non un diluvio
      inviati += 1;
    }
    try {
      return root.fetch("/api/errore-pagina", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Ufficio": "1" },
        body: JSON.stringify(contenuto),
        keepalive: true,
      }).catch(() => null);
    } catch { /* se non si riesce, pazienza */ }
    return null;
  }

  /** Le volte che il pacco non è arrivato (segnate dal telefono quando la rete era giù): ora che si riesce, si raccontano e si cancella il segno. */
  function raccontaPaccoPerso() {
    let testo = null;
    try { testo = root.localStorage.getItem(CHIAVE_PACCO); } catch { return; } // localStorage spento
    if (!testo) return;
    const richieste = righePacco(testo).map((riga) => invia(riga, true));
    // Il segno si cancella solo se la rete ha risposto: se è ancora giù, resta per la prossima volta.
    Promise.all(richieste).then((esiti) => {
      if (esiti.length && esiti.some((esito) => !esito)) return;
      try { root.localStorage.removeItem(CHIAVE_PACCO); } catch { /* pazienza */ }
    });
  }

  // Fase di cattura: gli errori di caricamento di script e fogli di stile non risalgono, si vedono solo così.
  root.addEventListener("error", (evento) => {
    const el = evento && evento.target;
    const tag = el && el.tagName ? String(el.tagName).toUpperCase() : "";
    if (tag && tag !== "SCRIPT" && tag !== "LINK") return; // immagini, audio, video: non interessano
    invia(nonCaricato(evento) || descrivi(evento));
  }, true);
  // I fogli di stile sono chiamati prima di noi: se uno non è arrivato nessuno se ne accorge, quindi lo guardiamo adesso.
  fogliMancanti(root.document).forEach(invia);
  raccontaPaccoPerso();
  root.addEventListener("unhandledrejection", (evento) => invia(descrivi(evento)));
  root.setTimeout(() => invia({ messaggio: stato(root), file: "diagnosi.js", riga: "" }), 4000);
})(typeof window !== "undefined" ? window : globalThis);
