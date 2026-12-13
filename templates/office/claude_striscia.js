// Striscia in alto nella Sala controllo: quante sessioni Claude lavorano e quante aspettano, aggiornata ogni 10 secondi.
"use strict";

(function (root) {
  /** Conta le sessioni con stato "lavora" e "attesa" e ritorna una frase in italiano semplice. */
  function riassunto(lista) {
    if (!Array.isArray(lista)) return "Nessuna sessione Claude attiva adesso.";
    let lavora = 0;
    let attesa = 0;
    for (const s of lista) {
      if (s && s.stato === "lavora") lavora++;
      else if (s && s.stato === "attesa") attesa++;
    }
    if (lavora === 0 && attesa === 0) return "Nessuna sessione Claude attiva adesso.";
    const parti = [];
    if (lavora > 0) parti.push(`${lavora} al lavoro`);
    if (attesa > 0) parti.push(`${attesa} in attesa`);
    return `Claude: ${parti.join(", ")}.`;
  }

  const api = { riassunto };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const doc = root.document;
  const pannello = doc.querySelector(".room-panel");
  if (!pannello) return;

  const striscia = doc.createElement("p");
  striscia.id = "claude-striscia";
  striscia.className = "empty";
  pannello.insertBefore(striscia, pannello.firstChild);

  async function aggiorna() {
    try {
      const risposta = await root.fetch("/api/claude");
      // il server ha sbagliato: la risposta non è un elenco di sessioni, e dire «nessuna sessione» sarebbe falso
      if (!risposta.ok) return;
      const lista = await risposta.json();
      if (Array.isArray(lista)) striscia.textContent = riassunto(lista);
    } catch {
      // se il fetch fallisce non fa nulla
    }
  }

  void aggiorna();
  root.setInterval(() => void aggiorna(), 10000);
})(typeof window !== "undefined" ? window : globalThis);
