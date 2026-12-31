// L'interruttore di emergenza (O15): il pulsante «Ferma tutto» e, a casa ferma, la striscia rossa con «Riaccendi».
"use strict";

(function (root) {
  const INDIRIZZO = "/api/ferma-tutto";
  const CONFERMA = "RIACCENDI";
  const OGNI = 15000;   // ogni quanto si rilegge lo stato: l'interruttore si può premere anche da un altro telefono
  const TEMPO = 15000;  // fermare i lavori prende qualche secondo; oltre questo si dice che l'ufficio non risponde

  const DOMANDA_FERMA = "Fermo tutta la casa?\n\nI lavori in corso si fermano, la fila non fa partire niente e non si pubblica niente. Il lavoro già fatto non si perde.";
  const DOMANDA_RIACCENDI = "Riaccendo la casa?\n\nLa fila riparte e la casa torna a pubblicare da sola.";
  const NON_RISPONDE = "Non riesco a parlare con l'ufficio: la casa potrebbe NON essere cambiata. Riprova.";

  /** «Casa ferma dalle 02:10 del 31/12»: senza un'ora leggibile dice solo che è ferma. */
  const scritta = (da) => {
    const trovata = /^\d{4}-(\d{2})-(\d{2}) (\d{2}:\d{2})/.exec(String(da || ""));
    return trovata ? `Casa ferma dalle ${trovata[3]} del ${trovata[2]}/${trovata[1]}` : "Casa ferma";
  };

  async function chiama(opzioni, fetcher) {
    const risposta = await (fetcher || root.fetch.bind(root))(INDIRIZZO, { ...opzioni, signal: AbortSignal.timeout(TEMPO) });
    return risposta.json();
  }

  /** Lo stato di adesso, o null se l'ufficio non risponde: allora la pagina non cambia quello che mostra. */
  async function leggi(fetcher) {
    try {
      const dati = await chiama({}, fetcher);
      return typeof dati.ferma === "boolean" ? dati : null;
    } catch {
      return null;
    }
  }

  async function invia(corpo, fetcher) {
    try {
      return await chiama({
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Ufficio": "1" },
        body: JSON.stringify(corpo),
      }, fetcher);
    } catch {
      return { ok: false, testo: NON_RISPONDE };
    }
  }

  const api = { scritta, leggi, invia, DOMANDA_FERMA, DOMANDA_RIACCENDI, NON_RISPONDE, CONFERMA };
  if (typeof module !== "undefined" && module.exports) { module.exports = api; }

  const doc = root.document;
  const barra = doc?.querySelector("header.bar");
  if (!barra) return;

  const bottone = (id, testo, titolo) => {
    const nuovo = doc.createElement("button");
    nuovo.type = "button";
    nuovo.id = id;
    nuovo.textContent = testo;
    nuovo.title = titolo;
    return nuovo;
  };
  const ferma = bottone("ferma-tutto", "Ferma tutto", "Ferma subito tutta la casa: lavori in corso, fila e pubblicazione");
  const riaccendi = bottone("riaccendi", "Riaccendi", "Fa ripartire la casa, dopo una conferma");
  const striscia = doc.createElement("div");
  striscia.id = "casa-ferma";
  striscia.hidden = true;
  const frase = doc.createElement("strong");
  striscia.append(frase, riaccendi);
  const esito = doc.createElement("p");
  esito.id = "ferma-esito";
  esito.setAttribute("role", "status");
  esito.hidden = true;
  barra.append(ferma);
  barra.after(striscia, esito);

  const mostra = (stato) => {
    if (typeof stato?.ferma !== "boolean") return;
    striscia.hidden = !stato.ferma;
    ferma.hidden = stato.ferma;
    frase.textContent = scritta(stato.da);
  };
  const di = (testo) => {
    esito.textContent = testo;
    esito.hidden = !testo;
  };
  const premi = async (domanda, corpo) => {
    if (!root.confirm(domanda)) return;
    ferma.disabled = riaccendi.disabled = true;
    di("Un attimo…");
    const risposta = await invia(corpo);
    ferma.disabled = riaccendi.disabled = false;
    mostra(risposta);
    di(String(risposta.testo || NON_RISPONDE));
  };
  ferma.addEventListener("click", () => premi(DOMANDA_FERMA, { azione: "ferma" }));
  riaccendi.addEventListener("click", () => premi(DOMANDA_RIACCENDI, { azione: "riaccendi", conferma: CONFERMA }));

  const aggiorna = async () => mostra(await leggi());
  void aggiorna();
  root.setInterval(() => void aggiorna(), OGNI);
})(typeof window === "undefined" ? globalThis : window);
