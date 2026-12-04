// Pulsante «Rilancia» dell'ufficio: fa ripartire una sessione ferma o in errore, e «Rilancia tutte» una alla volta.
"use strict";

(function (root) {
  const RILANCIABILI = ["errore", "ferma?", "interrotta", "interrotta?"];

  /** Solo le sessioni in errore, ferme o interrotte si possono rilanciare. */
  const puoRilanciare = (stato) => RILANCIABILI.includes(String(stato || "").trim());

  /** «Rilancia tutte» vale solo per le sessioni non riuscite: mai approvate, completate, in corso o ferme. */
  const NON_RIUSCITE = ["errore", "non approvata", "interrotta", "interrotta?"];
  const MASSIMO_ORE = 24;

  /** Domanda di conferma, in parole semplici. */
  const domanda = (sessione) =>
    `Rilancio la sessione «${sessione}»?\n\nLa casa riparte da dove si era fermata e usa solo i modelli gratuiti. Se ci sono altri lavori in corso, aspetta il suo turno.`;

  const domandaTutte = (quante) =>
    `Rilancio ${quante} ${quante === 1 ? "sessione ferma" : "sessioni ferme"}?\n\nLe faccio ripartire una alla volta: la prossima solo quando la casa è libera.`;

  /** Le sessioni da rilanciare, dalla più recente, tolte quelle già rilanciate. */
  const daRilanciare = (sessioni, fatte = []) =>
    sessioni.filter((s) => NON_RIUSCITE.includes(s.status) && !fatte.includes(s.session)).sort((a, b) => b.last - a.last);

  /** Solo le sessioni attive nelle ultime `ore` ore, mai più di 24. */
  const recenti = (sessioni, ore = MASSIMO_ORE, adesso = Date.now() / 1000) => {
    const limite = Math.min(Math.max(Number(ore) || MASSIMO_ORE, 1), MASSIMO_ORE) * 3600;
    return sessioni.filter((s) => adesso - s.last <= limite);
  };

  /** La casa è libera quando nessuna sessione è in corso. */
  const casaLibera = (sessioni) => !sessioni.some((s) => s.status === "in corso");

  async function invia(sessione, fetcher) {
    try {
      const risposta = await (fetcher || root.fetch.bind(root))("/api/rilancia", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Ufficio": "1" },
        body: JSON.stringify({ session: sessione }),
      });
      const dati = await risposta.json();
      return { ok: Boolean(dati.ok), testo: String(dati.testo || "") };
    } catch {
      return { ok: false, testo: "Non riesco a parlare con l'ufficio: riprova tra poco." };
    }
  }

  const api = { puoRilanciare, domanda, domandaTutte, daRilanciare, recenti, casaLibera, invia, MASSIMO_ORE };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; return; }

  const doc = root.document;
  const riga = doc.querySelector(".session");
  const nome = doc.getElementById("session");
  const stato = doc.getElementById("status");
  const barra = doc.querySelector(".room-bar");
  if (!riga || !nome || !stato || !barra) return;

  const messaggio = doc.createElement("span");
  messaggio.id = "rilancia-testo";
  messaggio.setAttribute("role", "status");
  const uno = doc.createElement("button");
  uno.type = "button";
  uno.className = "pill";
  uno.hidden = true;
  uno.textContent = "Rilancia ↻";
  uno.title = "Fa ripartire la sessione da dove si era fermata";
  const tutte = doc.createElement("button");
  tutte.type = "button";
  tutte.textContent = "Rilancia tutte (0)";
  tutte.title = "Fa ripartire le sessioni ferme o in errore, una alla volta";
  riga.append(uno, messaggio);
  const periodo = doc.createElement("select");
  periodo.setAttribute("aria-label", "Rilancia le sessioni delle ultime ore");
  for (const ore of [1, 3, 6, 12, MASSIMO_ORE]) periodo.add(new Option(`Ultime ${ore} ${ore === 1 ? "ora" : "ore"}`, String(ore)));
  periodo.value = "6";
  periodo.addEventListener("change", () => aggiorna());
  const etichetta = doc.createElement("span");
  etichetta.textContent = "Rilancia le sessioni non riuscite:";
  const gruppo = doc.createElement("div");
  gruppo.className = "sala-filtri";
  gruppo.append(etichetta, periodo, tutte);
  barra.after(gruppo);

  const elenco = async () => recenti(await (await root.fetch("/api/sessions")).json(), Number(periodo.value));

  uno.addEventListener("click", async () => {
    const sessione = nome.textContent.trim();
    if (!root.confirm(domanda(sessione))) return;
    uno.disabled = true;
    messaggio.textContent = "Rilancio in corso…";
    messaggio.textContent = (await invia(sessione)).testo;
    root.setTimeout(() => { uno.disabled = false; }, 5000);
  });

  tutte.addEventListener("click", async () => {
    const fatte = [];
    let prossime = daRilanciare(await elenco(), fatte);
    if (!prossime.length || !root.confirm(domandaTutte(prossime.length))) return;
    tutte.disabled = true;
    while (prossime.length) {
      const sessione = prossime[0].session;
      fatte.push(sessione);
      messaggio.textContent = `Rilancio ${sessione}… (ne restano ${prossime.length - 1})`;
      const esito = await invia(sessione);
      messaggio.textContent = esito.testo;
      let sessioni = await elenco();
      while (!casaLibera(sessioni)) { // la prossima parte solo quando la casa è libera
        await new Promise((fine) => root.setTimeout(fine, 15000));
        sessioni = await elenco();
      }
      prossime = daRilanciare(sessioni, fatte);
    }
    messaggio.textContent = "Fatto: tutte le sessioni ferme sono state rilanciate.";
    tutte.disabled = false;
  });

  async function aggiorna() {
    uno.hidden = stato.hidden || !puoRilanciare(stato.textContent);
    try {
      const quante = daRilanciare(await elenco()).length;
      tutte.disabled = quante === 0;   // il pulsante resta sempre visibile: spento se non c'è niente da rilanciare
      tutte.textContent = `Rilancia tutte (${quante})`;
    } catch { /* l'ufficio riprova al prossimo giro */ }
  }
  aggiorna().catch(() => {});
  root.setInterval(aggiorna, 5000);
})(typeof window !== "undefined" ? window : globalThis);
