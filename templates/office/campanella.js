(function () {
  "use strict";
  const INTERVALLO_MS = 30000;
  let stato = { da_leggere: 0, elenco: [] };
  let bottone = null;
  let numero = null;
  let pannello = null;

  function elemento(nome, id, testo) {
    const el = document.createElement(nome);
    if (id) el.id = id;
    if (testo) el.textContent = testo;
    return el;
  }

  function aggiungiStile() {
    const stile = document.createElement("style");
    stile.textContent =
      "#campanella-numero{margin-left:4px;color:var(--err)}" +
      "#campanella-pannello{position:fixed;top:48px;right:8px;z-index:50;width:min(340px,92vw);" +
      "max-height:70vh;overflow:auto;padding:8px;background:var(--panel);border:1px solid var(--line);color:var(--text)}" +
      "#campanella-pannello[hidden]{display:none}" +
      "#campanella-pannello .nuova{font-weight:bold}" +
      "#campanella-pannello .riga{padding:6px 0;border-bottom:1px solid var(--line);cursor:pointer}";
    document.head.appendChild(stile);
  }

  function disegnaNumero() {
    numero.textContent = stato.da_leggere > 0 ? String(stato.da_leggere) : "";
  }

  function rigaNotifica(n) {
    const riga = elemento("div");
    riga.className = n.letta ? "riga" : "riga nuova";
    riga.appendChild(elemento("div", null, n.titolo || ""));
    riga.appendChild(elemento("div", null, n.testo || ""));
    riga.appendChild(elemento("small", null, n.quando || ""));
    riga.addEventListener("click", () => void invia("/api/notifiche/letta", { id: n.id }));
    return riga;
  }

  function disegnaPannello() {
    pannello.replaceChildren();
    const tutte = elemento("button", null, "Segna tutte come lette");
    tutte.type = "button";
    tutte.addEventListener("click", () => void invia("/api/notifiche/tutte", {}));
    pannello.appendChild(tutte);
    stato.elenco.forEach((n) => pannello.appendChild(rigaNotifica(n)));
  }

  function applica(dati) {
    if (!dati || typeof dati.da_leggere !== "number") return;
    stato = { da_leggere: dati.da_leggere, elenco: Array.isArray(dati.elenco) ? dati.elenco : stato.elenco };
    disegnaNumero();
    disegnaPannello();
  }

  async function carica() {
    try {
      const risposta = await fetch("/api/notifiche");
      if (risposta.ok) applica(await risposta.json());
    } catch {
      return; // rete assente: resta l'ultimo numero, niente errori in pagina
    }
  }

  async function invia(percorso, corpo) {
    try {
      const risposta = await fetch(percorso, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(corpo),
      });
      if (risposta.ok) applica(await risposta.json());
    } catch {
      return; // rete assente: resta l'ultimo numero, niente errori in pagina
    }
  }

  function crea() {
    const barra = document.querySelector("header.bar");
    if (!barra) return false;
    bottone = elemento("button", "campanella", "🔔");
    bottone.type = "button";
    bottone.className = "pill";
    bottone.setAttribute("aria-label", "Notifiche");
    numero = elemento("span", "campanella-numero");
    bottone.appendChild(numero);
    pannello = elemento("div", "campanella-pannello");
    pannello.setAttribute("role", "dialog");
    pannello.hidden = true;
    bottone.addEventListener("click", () => { pannello.hidden = !pannello.hidden; });
    barra.insertBefore(bottone, barra.querySelector(".conn"));
    document.body.appendChild(pannello);
    return true;
  }

  function avvia() {
    if (!crea()) return;
    aggiungiStile();
    void carica();
    setInterval(() => void carica(), INTERVALLO_MS);
  }

  avvia();
})();
