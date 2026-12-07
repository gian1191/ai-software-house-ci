// Se il pacco dei programmi della pagina non arriva, lo richiede (2 volte) e poi lo dice. Viaggia da solo, prima del pacco.
"use strict";

(function (root) {
  const ATTESE = [1000, 3000]; // millisecondi prima del 1° e del 2° nuovo tentativo
  const FRASE_NON_ARRIVATA = "La pagina non è arrivata tutta. Controlla la rete e riprova.";
  const FRASE_ROTTO = "Il pacco della pagina è arrivato rotto. Controlla la rete e riprova.";
  const CHIAVE = "paccoNonArrivato"; // anche diagnosi.js la legge, alla prossima apertura riuscita
  const MASSIMO_VOCI = 10;
  let tentativi = 0;
  let spostamentoPrima = "";

  /** Il tag del pacco è l'unico <script> con l'attributo data-pezzi (altrimenti null). */
  function delPacco(evento) {
    const el = evento && evento.target;
    const tag = el && el.tagName ? String(el.tagName).toUpperCase() : "";
    return tag === "SCRIPT" && el.hasAttribute && el.hasAttribute("data-pezzi") ? el : null;
  }

  /** Si segna nel telefono che il pacco non è arrivato (ora e frase, niente altro): a rete caduta non si può avvisare la casa subito. */
  function ricorda(frase) {
    try { // localStorage può essere spento
      let voci = [];
      try {
        const letto = JSON.parse(root.localStorage.getItem(CHIAVE) || "[]");
        if (Array.isArray(letto)) voci = letto;
      } catch { /* elenco rovinato: si riparte da capo */ }
      voci.push({ quando: new Date().toISOString(), cosa: String(frase) });
      root.localStorage.setItem(CHIAVE, JSON.stringify(voci.slice(-MASSIMO_VOCI)));
    } catch { /* pazienza: l'avviso sulla pagina c'è lo stesso */ }
  }

  /** Il riquadro in cima alla pagina, con il pulsante che ricarica. Uno solo. Lo stile sta in office.css (.pacco-avviso). */
  function mostra(frase) {
    const doc = root.document;
    if (!doc || !doc.body || doc.getElementById("pacco-avviso")) return;
    const riquadro = doc.createElement("div");
    riquadro.id = "pacco-avviso";
    riquadro.className = "pacco-avviso";
    riquadro.setAttribute("role", "alert");
    const testo = doc.createElement("span");
    testo.textContent = frase + " ";
    const pulsante = doc.createElement("button");
    pulsante.textContent = "Riprova";
    pulsante.addEventListener("click", () => root.location.reload());
    riquadro.append(testo, pulsante);
    doc.body.prepend(riquadro);
    ricorda(frase);
    // Il riquadro è fisso in alto: la pagina scende della sua altezza, così non copre niente.
    spostamentoPrima = doc.body.style.paddingTop || "";
    const altezza = riquadro.offsetHeight || (riquadro.getBoundingClientRect && riquadro.getBoundingClientRect().height) || 0;
    doc.body.style.paddingTop = `${(parseFloat(spostamentoPrima) || 0) + altezza}px`;
  }

  /** Toglie il riquadro (se c'è) e rimette la pagina dov'era. */
  function togli() {
    const doc = root.document;
    const riquadro = doc && doc.getElementById("pacco-avviso");
    if (!riquadro) return;
    riquadro.remove();
    doc.body.style.paddingTop = spostamentoPrima;
  }

  /** Lo stesso indirizzo con il numero del tentativo (&r=1, &r=2): il telefono non può ridare una risposta sbagliata tenuta da parte. */
  function conTentativo(indirizzo, numero) {
    const pulito = String(indirizzo || "").replace(/([?&])r=\d+(&|$)/, (_, segno, dopo) => (dopo ? segno : "")).replace(/[?&]$/, "");
    return `${pulito}${pulito.includes("?") ? "&" : "?"}r=${numero}`;
  }

  /** Mette al posto del tag che ha fallito un tag nuovo, uguale ma con indirizzo nuovo. */
  function richiedi(vecchio, numero) {
    const nuovo = root.document.createElement("script");
    nuovo.async = false; // un tag creato dal codice è «async» di suo: così parte nell'ordine, come il primo
    nuovo.setAttribute("src", conTentativo(vecchio.getAttribute("src"), numero));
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
      const numero = tentativi;
      root.setTimeout(() => richiedi(pacco, numero), attesa);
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
    const nomi = String(pacco.getAttribute("data-pezzi") || "").split(/\s+/).filter(Boolean);
    const mancanti = nomi.filter((nome) => !partiti.includes(nome));
    if (!mancanti.length) { togli(); return; } // tutto partito (anche se in ritardo): l'avviso non serve più
    // Nessun pezzo partito = il pacco stesso è arrivato rotto (o al suo posto è arrivata un'altra pagina): non è colpa del primo pezzo.
    const frase = mancanti.length === nomi.length ? FRASE_ROTTO : `Un pezzo della pagina non è partito: ${mancanti[0]}`;
    mostra(frase);
    try { // la diagnosi ascolta gli errori della finestra: le passiamo la stessa frase come un errore
      root.dispatchEvent(new root.ErrorEvent("error", { message: frase, filename: "pacco_riprova.js" }));
    } catch { /* se la diagnosi non c'è, pazienza */ }
  }, true);
})(typeof window !== "undefined" ? window : globalThis);
