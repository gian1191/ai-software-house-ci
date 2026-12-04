// Traduttore dell'ufficio: mostra i testi tecnici (ordini, eventi, errori, nomi di file) in italiano semplice.
// Vale per qualsiasi progetto: regole generali + dizionario di parole. Il testo originale resta sempre consultabile.
"use strict";

(function (root) {
  // Regole generali: schemi di errori e nomi, applicate nell'ordine.
  const REGOLE = [
    [/Traceback \(most recent call last\):?/gi, "Il programma si è fermato con un errore (i dettagli sono nel testo originale):"],
    [/\b(?:Assertion|Assert)Error\b:?/g, "un controllo non è passato:"],
    [/\bFileNotFoundError\b:?|No such file or directory/gi, "file non trovato"],
    [/\bPermission(?:Error)? denied\b|\bPermissionError\b/gi, "permesso negato"],
    [/\bConnection (?:refused|reset)\b|\bConnectionError\b/gi, "il servizio non risponde"],
    [/\b(?:Timeout ?Error|timed out|timeout)\b/gi, "ci ha messo troppo tempo"],
    [/\b(?:HTTP |status |codice )?429\b|rate[ -]?limit(?:ed)?/gi, "troppe richieste in poco tempo, bisogna aspettare"],
    [/\b(?:HTTP |status |codice )?50[0-4]\b/g, "errore del servizio dall'altra parte"],
    [/\b(?:HTTP |status |codice )?404\b/g, "non trovato"],
    [/\bexit(?:ed with)? (?:code|status) (\d+)\b/gi, "è finito con codice $1"],
    [/\b(\d+) passed\b/gi, "$1 superati"],
    [/\b(\d+) failed\b/gi, "$1 falliti"],
    [/\b(\d+) skipped\b/gi, "$1 saltati"],
    [/\b(?:ai-house|ai|work|claude|feature|fix|hotfix)\/([\w.-]+)/g, "il ramo di lavoro «$1»"],
    [/(?<![\w:/.@-])(?:[\w.-]+\/)+([\w.-]+\.[A-Za-z0-9]{1,8})\b(?![\w/])/g, "il file «$1»"],
    [/\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b/g, "una versione salvata"],
  ];

  
  const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\/]/g, "\\$&");
  // Dizionario (parola tecnica → parole semplici, più specifici prima) in traduttore.json.
  let PAROLE_RE = [];
  function carica(lista) {
    PAROLE_RE = lista.map(([da, a]) => [new RegExp(`(?<![\\p{L}\\p{N}_./-])${escapeRe(da)}(?![\\p{L}\\p{N}_])`, "giu"), a]);
  }

  const maiuscola = (originale, nuovo) => (/^\p{Lu}/u.test(originale) ? nuovo[0].toUpperCase() + nuovo.slice(1) : nuovo);

  /** Riscrive un testo tecnico in italiano semplice. Testo vuoto o non testo: restituito com'è. */
  function semplifica(testo) {
    if (typeof testo !== "string" || !testo) return testo;
    let out = testo;
    for (const [re, a] of REGOLE) out = out.replace(re, a);
    for (const [re, a] of PAROLE_RE) out = out.replace(re, (m) => maiuscola(m, a));
    return out.replace(/ {2,}/g, " ");
  }

  let attivo = true;
  try { attivo = root.localStorage?.getItem("traduttore") !== "off"; } catch { /* senza memoria locale resta acceso */ }

  /** Testo da mostrare: semplificato se il traduttore è acceso, altrimenti l'originale. */
  const tr = (testo) => (attivo ? semplifica(testo) : testo);

  /** Scrive il testo in un elemento e ne ricorda l'originale, per ritradurlo quando si preme il pulsante. */
  function metti(el, originale, prefisso = "") {
    el.dataset.orig = originale ?? "";
    el.dataset.pre = prefisso;
    const mostrato = prefisso + tr(originale ?? "");
    el.textContent = mostrato;
    if (attivo && mostrato !== prefisso + (originale ?? "")) el.title = `Originale: ${originale}`;
    else el.removeAttribute("title");
  }

  function ridisegna() {
    if (!root.document) return;
    for (const el of root.document.querySelectorAll("[data-orig]")) metti(el, el.dataset.orig, el.dataset.pre || "");
    const pulsante = root.document.getElementById("traduttore");
    if (pulsante) {
      pulsante.setAttribute("aria-pressed", String(attivo));
      pulsante.textContent = attivo ? "Parole semplici: sì" : "Parole semplici: no";
    }
  }

  function imposta(acceso) {
    attivo = Boolean(acceso);
    try { root.localStorage?.setItem("traduttore", attivo ? "on" : "off"); } catch { /* pazienza */ }
    ridisegna();
  }

  if (typeof module !== "undefined" && module.exports) carica(require("./traduttore.json"));
  else if (root.fetch) root.fetch("/static/traduttore.json").then((r) => r.json()).then((l) => { carica(l); ridisegna(); }).catch(() => {});

  const api = { semplifica, tr, metti, imposta, ridisegna, acceso: () => attivo };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.Traduttore = api;
})(typeof window !== "undefined" ? window : globalThis);
