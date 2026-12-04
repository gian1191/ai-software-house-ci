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

  /** Una frase sullo stato della pagina: quali pezzi sono partiti e se la scheda Claude è stata costruita. */
  function stato(finestra) {
    const si = (nome) => (finestra[nome] ? "sì" : "no");
    const doc = finestra.document;
    const stanza = doc && doc.getElementById("claude-room");
    const barra = doc && doc.querySelector && doc.querySelector(".room-bar");
    const script = doc && doc.scripts ? Array.from(doc.scripts).map((s) => String(s.src || "").split("/").pop()).filter(Boolean).join(",") : "?";
    return `stato pagina: Traduttore=${si("Traduttore")}, SalaPagine=${si("SalaPagine")}, `
      + `scheda Claude costruita=${stanza && stanza.children.length > 0 ? "sì" : "no"}, `
      + `barra=${barra ? "sì" : "no"}, stanza=${stanza ? "sì" : "no"}, script=${script}`;
  }

  const api = { descrivi, stato };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  let inviati = 0;
  function invia(contenuto) {
    if (inviati >= 6) return; // pochi messaggi, non un diluvio
    inviati += 1;
    try {
      root.fetch("/api/errore-pagina", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Ufficio": "1" },
        body: JSON.stringify(contenuto),
        keepalive: true,
      }).catch(() => {});
    } catch { /* se non si riesce, pazienza */ }
  }

  root.addEventListener("error", (evento) => invia(descrivi(evento)));
  root.addEventListener("unhandledrejection", (evento) => invia(descrivi(evento)));
  root.setTimeout(() => invia({ messaggio: stato(root), file: "diagnosi.js", riga: "" }), 4000);
})(typeof window !== "undefined" ? window : globalThis);
