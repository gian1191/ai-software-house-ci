// Dopo 20 secondi manda al registro quanto ci ha messo ogni programma della pagina ad arrivare (utile sui telefoni lenti).
(function (root) {
  "use strict";

  /** Una frase: per ogni programma /static/*.js il tempo in millisecondi; poi quali pezzi sono partiti. */
  function riassumi(voci, finestra) {
    const arrivati = new Map();
    (voci || []).forEach((v) => {
      const nome = String(v.name || "").split("?")[0].split("/").pop();
      if (/\.js$/.test(nome) && String(v.name).includes("/static/")) arrivati.set(nome, Math.round(v.duration || 0));
    });
    const tempi = Array.from(arrivati, ([nome, ms]) => `${nome}=${ms}ms`).join(",") || "nessuno";
    const parte = (nome) => (finestra && finestra[nome] ? "sì" : "no");
    return `tempi script: ${tempi}; partiti: Traduttore=${parte("Traduttore")}, SalaPagine=${parte("SalaPagine")}`;
  }

  const api = { riassumi };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  root.setTimeout(() => {
    try {
      const voci = root.performance && root.performance.getEntriesByType ? root.performance.getEntriesByType("resource") : [];
      root.fetch("/api/errore-pagina", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Ufficio": "1" },
        body: JSON.stringify({ messaggio: riassumi(voci, root), file: "diagnosi_tempi.js", riga: "" }),
        keepalive: true,
      }).catch(() => {});
    } catch { /* se non si riesce, pazienza */ }
  }, 20000);
})(typeof window !== "undefined" ? window : globalThis);
