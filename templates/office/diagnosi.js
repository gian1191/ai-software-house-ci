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
  const CHIAVE_INVIO = "paccoNonArrivatoInvio"; // «sto mandando»: l'ora in cui una scheda ha cominciato a raccontare
  const ATTESA_INVIO = 30000; // millisecondi: un «sto mandando» più giovane di così vuol dire che un'altra scheda sta già lavorando

  /** Giorno e ora di una voce, «07/12/2026 alle 16:02» (se il momento non si legge: «giorno e ora sconosciuti»). */
  function quando(valore) {
    const data = new Date(valore);
    if (Number.isNaN(data.getTime())) return "giorno e ora sconosciuti";
    const due = (n) => String(n).padStart(2, "0");
    return `${due(data.getDate())}/${due(data.getMonth() + 1)}/${data.getFullYear()} alle ${due(data.getHours())}:${due(data.getMinutes())}`;
  }

  /** Da una voce salvata dal telefono alla riga da mandare: «pacco non arrivato il 07/12/2026 alle 16:02: <cosa>». */
  function rigaPacco(voce) {
    const momento = quando(voce.quando);
    const frase = momento.startsWith("giorno") ? momento : `il ${momento}`;
    return { messaggio: `pacco non arrivato ${frase}: ${voce.cosa}`, file: "pacco_riprova.js", riga: "" };
  }

  /** Le voci salvate (solo quelle valide, al massimo le ultime 10), da un testo JSON. */
  function vociPacco(testo) {
    let voci;
    try { voci = JSON.parse(testo || "[]"); } catch { return []; }
    if (!Array.isArray(voci)) return [];
    return voci.filter((v) => v && typeof v.cosa === "string").slice(-10);
  }

  /** Dalle voci salvate dal telefono alle righe da mandare. */
  function righePacco(testo) {
    return vociPacco(testo).map(rigaPacco);
  }

  const api = { descrivi, stato, nonCaricato, fogliMancanti, righePacco, rigaPacco, vociPacco, quando };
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

  /** Toglie dall'elenco salvato una sola voce (si riconosce dal momento e dalla frase), rileggendo l'elenco com'è adesso. */
  function togliVoce(voce) {
    try {
      const rimaste = vociPacco(root.localStorage.getItem(CHIAVE_PACCO)).filter((v) => !(v.quando === voce.quando && v.cosa === voce.cosa));
      if (rimaste.length) root.localStorage.setItem(CHIAVE_PACCO, JSON.stringify(rimaste));
      else root.localStorage.removeItem(CHIAVE_PACCO);
    } catch { /* pazienza */ }
  }

  /**
   * Le volte che il pacco non è arrivato (segnate dal telefono quando la rete era giù): ora che si riesce, si raccontano una alla volta.
   * Una voce si toglie solo dopo una risposta buona; a una risposta cattiva ci si ferma e il resto aspetta la prossima volta.
   * Le voci con «diagnosi già partita» sono già state raccontate al momento: si tolgono senza mandarle.
   */
  async function raccontaPaccoPerso() {
    let testo = null;
    try { testo = root.localStorage.getItem(CHIAVE_PACCO); } catch { return; } // localStorage spento
    if (!testo) return;
    try {
      const marchio = Number(root.localStorage.getItem(CHIAVE_INVIO));
      if (marchio && Date.now() - marchio < ATTESA_INVIO) return; // un'altra scheda sta già raccontando
      root.localStorage.setItem(CHIAVE_INVIO, String(Date.now()));
    } catch { return; }
    try {
      for (const voce of vociPacco(testo)) {
        if (voce.diagnosiPartita) { togliVoce(voce); continue; }
        const risposta = await invia(rigaPacco(voce), true);
        if (!risposta || !risposta.ok) break; // rete giù o casa che risponde male: la voce resta
        togliVoce(voce);
      }
    } finally {
      try { root.localStorage.removeItem(CHIAVE_INVIO); } catch { /* pazienza */ }
    }
  }

  // Fase di cattura: gli errori di caricamento di script e fogli di stile non risalgono, si vedono solo così.
  root.addEventListener("error", (evento) => {
    const el = evento && evento.target;
    const tag = el && el.tagName ? String(el.tagName).toUpperCase() : "";
    if (tag && tag !== "SCRIPT" && tag !== "LINK") return; // immagini, audio, video: non interessano
    void invia(nonCaricato(evento) || descrivi(evento));
  }, true);
  // I fogli di stile sono chiamati prima di noi: se uno non è arrivato nessuno se ne accorge, quindi lo guardiamo adesso.
  // Un argomento solo: con forEach(invia) la posizione finiva in `vecchio` e i fogli dal secondo in poi non contavano nel limite.
  fogliMancanti(root.document).forEach((voce) => { void invia(voce); });
  // Un racconto fallito non deve mai diventare un «unhandledrejection», che chiamerebbe di nuovo invia.
  raccontaPaccoPerso().catch(() => null);
  root.addEventListener("unhandledrejection", (evento) => { void invia(descrivi(evento)); });
  root.setTimeout(() => { void invia({ messaggio: stato(root), file: "diagnosi.js", riga: "" }); }, 4000);
})(typeof window !== "undefined" ? window : globalThis);
