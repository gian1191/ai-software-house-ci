// Tiene l'ufficio collegato anche sui telefoni dove il flusso /api/events si interrompe (es. Chrome su iPhone).
// Si carica PRIMA di office.js: sostituisce EventSource solo per /api/events, con gli stessi metodi.
(function (radice) {
  "use strict";
  const RISERVA_MS = 4000;

  function crea(env) {
    const ascoltatori = {};
    const fascia = { onopen: null, onerror: null };
    let vero = null;
    let url = "";
    let timer = null;
    let rotto = false;

    function avvisa(tipo, evento) {
      (ascoltatori[tipo] || []).slice().forEach((f) => f(evento));
    }
    function collega(tipo) {
      if (vero) vero.addEventListener(tipo, (e) => avvisa(tipo, e));
    }
    function ferma() {
      if (timer !== null) env.clearInterval(timer);
      timer = null;
    }
    async function riserva() {
      try {
        const r = await env.fetch("/api/state");
        if (!r.ok) throw new Error("stato non disponibile");
        env.mostra(true);
        avvisa("reset", {});
      } catch (err) {
        env.mostra(false);
      }
    }
    function avvia() {
      if (timer === null) timer = env.setInterval(riserva, RISERVA_MS);
    }
    function apri() {
      if (vero) vero.close();
      vero = new env.EventSource(url);
      vero.onopen = () => {
        ferma();
        rotto = false;
        env.mostra(true);
        if (fascia.onopen) fascia.onopen({});
      };
      vero.onerror = () => {
        rotto = true;
        env.mostra(false);
        avvia();
        if (fascia.onerror) fascia.onerror({});
      };
      Object.keys(ascoltatori).forEach(collega);
    }
    function riparti() {
      if (!url) return;
      apri();
      avvisa("reset", {});
    }

    return {
      apri(indirizzo) { url = indirizzo; apri(); },
      riparti,
      interrotto: () => rotto,
      addEventListener(tipo, f) {
        if (!ascoltatori[tipo]) { ascoltatori[tipo] = []; collega(tipo); }
        ascoltatori[tipo].push(f);
      },
      close() { ferma(); if (vero) vero.close(); vero = null; },
      set onopen(f) { fascia.onopen = f; },
      set onerror(f) { fascia.onerror = f; },
    };
  }

  if (typeof module !== "undefined" && module.exports) module.exports = { crea, RISERVA_MS };
  if (!radice || !radice.EventSource || !radice.document) return;

  const Vero = radice.EventSource;
  const doc = radice.document;
  const mostra = (on) => {
    const pallino = doc.getElementById("dot");
    const testo = doc.getElementById("conn");
    if (pallino) pallino.className = `dot ${on ? "on" : "off"}`;
    if (testo) testo.textContent = on ? "in diretta" : "ufficio scollegato, riprovo…";
  };
  let corrente = null;
  radice.EventSource = function (indirizzo) {
    if (indirizzo !== "/api/events") return new Vero(indirizzo);
    corrente = crea({
      EventSource: Vero, fetch: radice.fetch.bind(radice), mostra,
      setInterval: radice.setInterval.bind(radice), clearInterval: radice.clearInterval.bind(radice),
    });
    corrente.apri(indirizzo);
    return corrente;
  };
  const ripartiSeVisibile = () => { if (corrente && doc.visibilityState !== "hidden") corrente.riparti(); };
  doc.addEventListener("visibilitychange", ripartiSeVisibile);
  radice.addEventListener("pageshow", ripartiSeVisibile);
})(typeof window !== "undefined" ? window : null);
