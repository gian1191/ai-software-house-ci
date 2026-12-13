// Tab «Claude al lavoro» della Sala controllo: le sessioni Claude in parole semplici, con i propri filtri.
// Si apre al posto delle sessioni della casa quando si sceglie il pulsante «Claude al lavoro».
"use strict";

(function (root) {
  const STATI = { lavora: "Lavora adesso", attesa: "In attesa", ferma: "Ferma" };
  const CLASSE = { lavora: "run", attesa: "warn", ferma: "" };
  const PERIODI = [["", "Qualsiasi momento"], ["900", "Ultimi 15 minuti"], ["1800", "Ultima mezz'ora"],
    ["3600", "Ultima ora"], ["21600", "Ultime 6 ore"]];

  /** Filtra e ordina: prima chi lavora, poi chi aspetta, poi chi è ferma; a parità la più recente. */
  function filtra(lista, { stato = "", periodo = "", testo = "" } = {}) {
    const rango = { lavora: 0, attesa: 1, ferma: 2 };
    const cerca = String(testo).trim().toLowerCase();
    const limite = Number(periodo) || 0;
    return (Array.isArray(lista) ? lista : [])
      .filter((s) => !stato || s.stato === stato)
      .filter((s) => !limite || s.secondi <= limite)
      .filter((s) => !cerca || `${s.titolo || ""} ${s.cartella} ${s.richiesta || ""} ${s.strumento || ""}`.toLowerCase().includes(cerca))
      .sort((a, b) => (rango[a.stato] ?? 3) - (rango[b.stato] ?? 3) || a.secondi - b.secondi);
  }

  /** «adesso», «5 minuti fa», «2 ore fa». */
  function quantoFa(secondi) {
    const s = Number(secondi) || 0;
    if (s < 60) return "adesso";
    if (s < 3600) return `${Math.floor(s / 60)} min fa`;
    return `${Math.floor(s / 3600)} ${Math.floor(s / 3600) === 1 ? "ora" : "ore"} fa`;
  }

  /** Cosa sta facendo una sessione Claude, in parole semplici (lo strumento tecnico resta nel suggerimento). */
  function cosaFa(strumento, risposta) {
    const s = String(strumento || "");
    if (!s) return risposta ? "Ha scritto una risposta" : "In attesa di una richiesta";
    const nome = s.split(":")[0].trim();
    if (nome === "Bash") return "Sta eseguendo un comando";
    if (["Read", "NotebookRead"].includes(nome)) return "Sta leggendo un file";
    if (["Edit", "Write", "NotebookEdit"].includes(nome)) return "Sta modificando un file";
    if (["Grep", "Glob"].includes(nome)) return "Sta cercando nei file";
    if (["WebFetch", "WebSearch"].includes(nome)) return "Sta cercando sul web";
    if (nome === "Agent") return "Ha affidato un lavoro a un aiutante";
    if (nome === "Monitor") return "Sta aspettando che la casa finisca";
    if (nome === "Artifact") return "Sta preparando un documento";
    if (nome.startsWith("mcp__hearthbot__")) return "Sta scrivendo nella conversazione con Titolare";
    if (nome.startsWith("mcp__Claude_Browser__")) return "Sta guardando una pagina nel browser";
    return "Sta usando uno strumento";
  }

  /** L'ultima richiesta in parole semplici: i messaggi automatici o in inglese diventano una frase chiara. */
  function ultimaRichiesta(testo) {
    const t = String(testo || "").trim();
    if (!t) return "Nessuna richiesta recente";
    if (/note below|messages below|coordinator|system notification|task-id|toolu_|<task|If one quick read/i.test(t)) {
      return "Messaggio automatico o di un altro thread";
    }
    return t.length > 140 ? `${t.slice(0, 139)}…` : t;
  }

  const PAROLE_IT = ["il", "lo", "la", "le", "gli", "di", "che", "per", "una", "non", "con", "sono", "nel", "della", "del", "dei", "è", "ho", "ha", "ma"];
  const PAROLE_EN = ["the", "is", "of", "to", "and", "for", "that", "this", "with", "are", "was", "from", "your", "you", "by", "has", "have", "will", "below", "after"];

  /** Vero se il testo è scritto in italiano normale: niente codici, identificativi, messaggi di sistema o frasi in inglese. */
  function comprensibile(testo) {
    const t = String(testo || "").trim();
    if (!t) return false;
    if (/task-notification|task-id|toolu_|<[a-z/-]+>|expired after|\bmonitor\b|\bevent\b/i.test(t)) return false;
    if (/\b(?=[a-z]*\d)[a-z0-9]{8,}\b/i.test(t)) return false;
    const parole = t.toLowerCase().match(/[a-zàèéìòù']+/g) || [];
    const conta = (elenco) => parole.filter((p) => elenco.includes(p)).length;
    return conta(PAROLE_EN) <= conta(PAROLE_IT);
  }

  /** Il titolo della scheda: il nome del thread se si capisce, altrimenti una frase italiana sul lavoro in corso. */
  function titoloScheda(s) {
    return comprensibile(s.titolo) ? s.titolo : cosaFa(s.strumento, s.risposta);
  }

  /** La richiesta da mostrare: solo se si capisce, altrimenti niente. */
  const richiestaChiara = (testo) => (comprensibile(testo) ? ultimaRichiesta(testo) : "");

  const api = { filtra, quantoFa, cosaFa, ultimaRichiesta, comprensibile, titoloScheda, richiestaChiara, STATI, PERIODI };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }
  // Segnala a diagnosi.js che questo pezzo è partito (anche se poi la pagina non ha il posto per mostrarlo).
  root.Pezzi = root.Pezzi || {};
  root.Pezzi.ClaudeSala = true;

  const doc = root.document;
  const tr = (testo) => (root.Traduttore ? root.Traduttore.tr(testo) : testo);  // le parole semplici valgono anche qui
  const stanza = doc.getElementById("claude-room");
  const pannello = doc.querySelector(".room-panel");
  if (!stanza || !pannello) return;
  let lista = [];
  let aperto = false;
  let caricando = false;
  let erroreAttivo = false;

  function elemento(tag, classe, testo) {
    const el = doc.createElement(tag);
    if (classe) el.className = classe;
    if (testo !== undefined) el.textContent = testo;
    return el;
  }

  const barra = elemento("div", "claude-bar");
  const scelta = elemento("select");
  scelta.setAttribute("aria-label", "Filtra per stato");
  scelta.add(new Option("Ogni stato", ""));
  for (const [valore, nome] of Object.entries(STATI)) scelta.add(new Option(nome, valore));
  const periodo = elemento("select");
  periodo.setAttribute("aria-label", "Filtra per periodo");
  for (const [valore, nome] of PERIODI) periodo.add(new Option(nome, valore));
  const cerca = elemento("input");
  cerca.type = "search";
  cerca.placeholder = "Cerca cartella o richiesta";
  cerca.setAttribute("aria-label", "Cerca tra le sessioni Claude");
  const statoCaricamento = elemento("p", "claude-status", "");
  statoCaricamento.hidden = true;
  const vuoto = elemento("p", "empty", "Nessuna sessione Claude con questi filtri.");
  const griglia = elemento("div", "claude-tiles");
  barra.append(scelta, periodo, cerca);
  stanza.append(barra, statoCaricamento, griglia, vuoto);

  function disegna() {
    const scelte = filtra(lista, { stato: scelta.value, periodo: periodo.value, testo: cerca.value });
    vuoto.hidden = scelte.length > 0;
    griglia.replaceChildren(...scelte.map((s) => {
      const scheda = elemento("div", `tile ${CLASSE[s.stato] || ""}`);
      const testa = elemento("div", "tile-head");
      testa.append(elemento("b", "proj", tr(titoloScheda(s))), elemento("span", "status", STATI[s.stato] || s.stato));
      const chiara = richiestaChiara(s.richiesta);
      const cosa = elemento("div", "tile-task", comprensibile(s.titolo) ? cosaFa(s.strumento, s.risposta) : "");
      cosa.setAttribute("title", s.strumento || "");
      scheda.append(testa, elemento("small", "", `Progetto: ${s.cartella}`),
        elemento("div", "tile-name", chiara ? `Richiesta: ${tr(chiara)}` : ""), cosa,
        elemento("div", "tile-stats", `Ultima attività: ${quantoFa(s.secondi)}`));
      return scheda;
    }));
  }

  const titoloPubblica = elemento("h3", "", "Pubblicazione in main");
  const lucchetto = elemento("p", "empty", "");
  const codaPubblica = elemento("ul", "orders claude");
  const titoloPr = elemento("h3", "", "PR aperte su GitHub, verso sviluppo e verso main (di Claude e della casa)");
  const elencoPr = elemento("ul", "orders claude");
  const titoloInMain = elemento("h3", "", "Già in main");
  const elencoInMain = elemento("ul", "orders claude");
  stanza.append(titoloPubblica, lucchetto, codaPubblica, titoloPr, elencoPr, titoloInMain, elencoInMain);

  async function pubblicazione() {
    const risposta = await root.fetch("/api/pubblicazione");
    // il server ha sbagliato: non si sa chi pubblica, e dire «nessuno» sarebbe falso. Resta quello che c'era.
    if (!risposta.ok) throw new Error(`HTTP ${risposta.status}`);
    const p = await risposta.json();
    lucchetto.textContent = p.lock
      ? `Sta pubblicando: ${p.lock.tema || "?"} (da ${p.lock.da || "?"})`
      : "Nessuno sta pubblicando in questo momento.";
    codaPubblica.replaceChildren(...p.coda.map((q) => {
      const riga = elemento("li", q.in_corso ? "wip" : "");
      riga.append(elemento("span", "mark", q.in_corso ? "▶" : "⏳"),
        elemento("span", "what", `${q.tema}: ${q.commit} commit da pubblicare${q.modifiche ? `, ${q.modifiche} file non committati` : ""}`),
        elemento("span", "when", q.in_corso ? "in corso" : "in coda"));
      return riga;
    }));
    elencoPr.replaceChildren(...(p.pr_aperte || []).map((r) => {
      const riga = elemento("li", "");
      riga.append(elemento("span", "mark", r.bozza ? "✎" : "⇄"),
        elemento("span", "what", `PR ${r.numero} (${r.da || "?"}) → ${r.verso || "main"}: ${tr(r.titolo)}${r.motivo ? ` — ${r.motivo}` : ""}`),
        elemento("span", "when", r.bozza ? "bozza" : "aperta"));
      return riga;
    }));
    elencoInMain.replaceChildren(...(p.commit || []).map((c) => {
      const riga = elemento("li", "");
      riga.append(elemento("span", "mark", "✔"),
        elemento("span", "what", `${c.titolo} (${c.autore})`),
        elemento("span", "when", c.quando || ""));
      return riga;
    }));
  }

  async function carica() {
    if (!aperto || caricando) return;
    caricando = true;
    pubblicazione().catch(() => {});
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 10000);
    try {
      const resp = await root.fetch("/api/claude", { signal: controller.signal });
      clearTimeout(timeout);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const dati = await resp.json();
      if (!Array.isArray(dati)) throw new Error("Risposta non è un array");
      lista = dati;
      disegna();
      if (erroreAttivo) {
        erroreAttivo = false;
        statoCaricamento.textContent = "";
        statoCaricamento.hidden = true;
      }
    } catch (errore) {
      clearTimeout(timeout);
      if (!erroreAttivo) {
        erroreAttivo = true;
        statoCaricamento.textContent = "Non riesco a caricare Claude al lavoro: riprovo tra poco.";
        statoCaricamento.hidden = false;
      }
      root.dispatchEvent(new root.ErrorEvent("error", { message: `scheda Claude: ${errore && errore.message}` }));
    } finally {
      caricando = false;
    }
  }

  function apri(apertoNuovo) {
    if (apertoNuovo === aperto) return;
    aperto = apertoNuovo;
    pannello.classList.toggle("claude-aperto", aperto);
    stanza.hidden = !aperto;
    if (aperto) carica().catch(() => {});
  }

  for (const campo of [scelta, periodo]) campo.addEventListener("change", disegna);
  cerca.addEventListener("input", disegna);
  for (const bottone of doc.querySelectorAll("[data-filter]")) {
    bottone.addEventListener("click", () => {
      apri(bottone.dataset.filter === "claude");
    });
  }
  const pulsanteClaude = doc.querySelector('[data-filter="claude"][aria-pressed="true"]');
  if (pulsanteClaude) apri(true);
  root.setInterval(carica, 5000);
})(typeof window !== "undefined" ? window : globalThis);
