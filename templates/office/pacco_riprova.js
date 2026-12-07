// Se il pacco dei programmi della pagina non arriva, lo richiede (2 volte) e poi lo dice. Viaggia da solo, prima del pacco.
"use strict";

(function (root) {
  const ATTESE = [1000, 3000]; // millisecondi prima del 1° e del 2° nuovo tentativo
  const FRASE_NON_ARRIVATA = "La pagina non è arrivata tutta. Controlla la rete e riprova.";
  let tentativi = 0;

  /** Il tag del pacco è l'unico <script> con l'attributo data-pezzi (altrimenti null). */
  function delPacco(evento) {
    const el = evento && evento.target;
    const tag = el && el.tagName ? String(el.tagName).toUpperCase() : "";
    return tag === "SCRIPT" && el.hasAttribute && el.hasAttribute("data-pezzi") ? el : null;
  }

  /** Il riquadro in cima alla pagina, con il pulsante che ricarica. Uno solo. */
  function mostra(frase) {
    const doc = root.document;
    if (!doc || !doc.body || doc.getElementById("pacco-avviso")) return;
    const riquadro = doc.createElement("div");
    riquadro.id = "pacco-avviso";
    riquadro.setAttribute("role", "alert");
    Object.assign(riquadro.style, {
      position: "fixed", top: "0", left: "0", right: "0", zIndex: "99999", padding: "12px 16px",
      background: "#fff3cd", color: "#3b2f00", fontFamily: "sans-serif", fontSize: "16px", textAlign: "center",
    });
    const testo = doc.createElement("span");
    testo.textContent = frase + " ";
    const pulsante = doc.createElement("button");
    pulsante.textContent = "Riprova";
    pulsante.style.minHeight = "44px";
    pulsante.style.fontSize = "16px";
    pulsante.addEventListener("click", () => root.location.reload());
    riquadro.append(testo, pulsante);
    doc.body.prepend(riquadro);
  }

  /** Mette al posto del tag che ha fallito un tag nuovo, uguale. */
  function richiedi(vecchio) {
    const nuovo = root.document.createElement("script");
    nuovo.setAttribute("src", vecchio.getAttribute("src"));
    nuovo.setAttribute("data-pezzi", vecchio.getAttribute("data-pezzi"));
    if (vecchio.parentNode) { vecchio.parentNode.insertBefore(nuovo, vecchio); vecchio.remove(); }
  }

  // Fase di cattura: gli errori di caricamento di uno <script> non risalgono, si vedono solo così.
  root.addEventListener("error", (evento) => {
    const pacco = delPacco(evento);
    if (!pacco) return; // immagini, fogli di stile, altri tag, errori di codice: non è affar nostro
    if (tentativi < ATTESE.length) {
      const attesa = ATTESE[tentativi];
      tentativi += 1;
      root.setTimeout(() => richiedi(pacco), attesa);
    } else {
      mostra(FRASE_NON_ARRIVATA);
    }
  }, true);

  // Il pacco è arrivato: ogni pezzo partito bene ha lasciato il suo segno in window.pezziPartiti (U27).
  // (l'evento load di un tag non arriva alla finestra: si ascolta sul documento.)
  root.document.addEventListener("load", (evento) => {
    const pacco = delPacco(evento);
    if (!pacco) return;
    const partiti = Array.isArray(root.pezziPartiti) ? root.pezziPartiti : [];
    const mancante = String(pacco.getAttribute("data-pezzi") || "").split(/\s+/).filter(Boolean).find((nome) => !partiti.includes(nome));
    if (!mancante) return;
    const frase = `Un pezzo della pagina non è partito: ${mancante}`;
    mostra(frase);
    try { // la diagnosi ascolta gli errori della finestra: le passiamo la stessa frase come un errore
      root.dispatchEvent(new root.ErrorEvent("error", { message: frase, filename: "pacco_riprova.js" }));
    } catch { /* se la diagnosi non c'è, pazienza */ }
  }, true);
})(typeof window !== "undefined" ? window : globalThis);
