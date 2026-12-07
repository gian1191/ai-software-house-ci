"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica, pausa, browser, esegui, con, Evento } = require("./carica");

const modulo = (nome) => { const m = { exports: {} }; const f = browser({ extra: { module: m } }); esegui(f, nome); return m.exports; };

test("diagnosi: descrivi e stato come modulo", () => {
  const { descrivi, stato } = modulo("diagnosi.js");
  assert.deepStrictEqual({ ...descrivi({ message: "ko", filename: "http://x/a.js", lineno: 7 }) }, { messaggio: "ko", file: "a.js", riga: "7" });
  assert.strictEqual(descrivi({ reason: { message: "rifiutata" } }).messaggio, "rifiutata");
  assert.strictEqual(descrivi(null).messaggio, "errore sconosciuto");
  const f = browser();
  con(f.document, "div", "claude-room").append(f.document.createElement("p"));
  const barra = f.document.createElement("div"); barra.className = "room-bar"; f.document.body.append(barra);
  f.document.scripts = [{ src: "http://x/static/office.js" }, { src: "" }];
  f.Traduttore = {};
  assert.match(stato(f), /Traduttore=sì, SalaPagine=no, ClaudeSala=no, FilaCasa=no, scheda Claude costruita=sì, barra=sì, stanza=sì, script=office.js/);
  f.Pezzi = { FilaCasa: true };
  assert.match(stato(f), /ClaudeSala=no, FilaCasa=sì/);
  assert.match(stato({ document: null }), /stanza=no, script=\?/);
});

test("diagnosi: nel browser manda gli errori (max 12) e lo stato dopo 4 secondi", async () => {
  const f = carica("diagnosi.js");
  f.dispatchEvent(new Evento("error", { message: "boom", filename: "a.js", lineno: 1 }));
  f.dispatchEvent(new Evento("unhandledrejection", { reason: { message: "no" } }));
  for (let i = 0; i < 12; i++) f.dispatchEvent(new Evento("error", { message: "x" }));
  f.timer[0].f();
  await pausa();
  assert.strictEqual(f.chiamate.length, 12);
  assert.strictEqual(JSON.parse(f.chiamate[0].opzioni.body).messaggio, "boom");
});

test("diagnosi: uno script che non si carica viene nominato", async () => {
  const f = carica("diagnosi.js");
  const script = f.document.createElement("script");
  script.setAttribute("src", "http://x/static/fila_casa.js?v=3");
  f.dispatchEvent(new Evento("error", { target: script }));
  const foglio = f.document.createElement("link");
  foglio.setAttribute("href", "/static/office.css");
  f.dispatchEvent(new Evento("error", { target: foglio }));
  await pausa();
  assert.strictEqual(f.chiamate.length, 2);
  const primo = JSON.parse(f.chiamate[0].opzioni.body);
  assert.deepStrictEqual(primo, { messaggio: "non caricato: fila_casa.js", file: "fila_casa.js", riga: "" });
  assert.strictEqual(JSON.parse(f.chiamate[1].opzioni.body).messaggio, "non caricato: office.css");
});

test("diagnosi: un'immagine che non si carica non consuma messaggi, e l'ascolto è in cattura", async () => {
  const terzi = [];
  const f = browser({ extra: {} });
  const originale = f.addEventListener;
  f.addEventListener = (t, fn, cattura) => { terzi.push([t, cattura]); originale(t, fn); };
  esegui(f, "diagnosi.js");
  assert.ok(terzi.some(([t, c]) => t === "error" && c === true), "l'ascolto degli errori deve essere in fase di cattura");
  const img = f.document.createElement("img");
  for (let i = 0; i < 20; i++) f.dispatchEvent(new Evento("error", { target: img }));
  await pausa();
  assert.strictEqual(f.chiamate.length, 0);
  f.dispatchEvent(new Evento("error", { message: "boom", filename: "a.js", lineno: 1 }));
  await pausa();
  assert.strictEqual(f.chiamate.length, 1);
});

/** Documento finto con due fogli di stile: `mancante` è il nome di quello che non si è caricato (o niente). */
function conFogli(mancante, come = "assente") {
  return (doc) => {
    for (const nome of ["office.css", "claude_sala.css"]) {
      const link = doc.createElement("link");
      link.setAttribute("rel", "stylesheet");
      link.setAttribute("href", `/static/${nome}?v=2`);
      const guasti = { assente: null, vuoto: { cssRules: [] }, illeggibile: { get cssRules() { throw new Error("SecurityError"); } } };
      link.sheet = nome === mancante ? guasti[come] : { cssRules: [{}] };
      doc.head.append(link);
    }
  };
}

test("diagnosi: un foglio di stile che non è arrivato viene nominato, una riga sola", async () => {
  const f = carica("diagnosi.js", { prepara: conFogli("office.css") });
  await pausa();
  assert.strictEqual(f.chiamate.length, 1);
  assert.deepStrictEqual(JSON.parse(f.chiamate[0].opzioni.body), { messaggio: "foglio di stile non caricato: office.css", file: "office.css", riga: "" });
});

test("diagnosi: un foglio con `sheet` vuoto o illeggibile (come in Chrome vero con rete caduta o 404) conta come non caricato", async () => {
  for (const come of ["vuoto", "illeggibile"]) {
    const f = carica("diagnosi.js", { prepara: conFogli("claude_sala.css", come) });
    await pausa();
    assert.strictEqual(f.chiamate.length, 1, come);
    assert.strictEqual(JSON.parse(f.chiamate[0].opzioni.body).messaggio, "foglio di stile non caricato: claude_sala.css", come);
  }
});

test("diagnosi: con tutti i fogli di stile presenti non dice niente", async () => {
  const f = carica("diagnosi.js", { prepara: conFogli(null) });
  await pausa();
  assert.strictEqual(f.chiamate.length, 0);
  const senza = carica("diagnosi.js");
  await pausa();
  assert.strictEqual(senza.chiamate.length, 0);
});

test("diagnosi: l'ascolto di error è registrato con true (in cattura)", () => {
  const f = carica("diagnosi.js");
  const ascolto = f.ascolti.find((a) => a.tipo === "error");
  assert.ok(ascolto, "diagnosi ascolta error");
  assert.strictEqual(ascolto.opzioni, true);
});

test("diagnosi: fogliMancanti come modulo", () => {
  const { fogliMancanti } = modulo("diagnosi.js");
  assert.strictEqual(fogliMancanti(null).length, 0);
  assert.strictEqual(fogliMancanti({}).length, 0);
});

test("diagnosi: i pezzi claude_sala e fila_casa si segnano come partiti", () => {
  const sala = carica("claude_sala.js");
  assert.strictEqual(sala.Pezzi && sala.Pezzi.ClaudeSala, true);
  const fila = carica("fila_casa.js");
  assert.strictEqual(fila.Pezzi && fila.Pezzi.FilaCasa, true);
});

test("diagnosi: se fetch lancia subito non si rompe", () => {
  const f = carica("diagnosi.js", { extra: { fetch: () => { throw new Error("giù"); } } });
  assert.doesNotThrow(() => f.dispatchEvent(new Evento("error", { message: "x" })));
});

test("diagnosi_tempi: riassumi e invio dopo 20 secondi", async () => {
  const m = modulo("diagnosi_tempi.js");
  assert.match(m.riassumi([{ name: "http://x/static/a.js?v=1", duration: 12.4 }, { name: "http://x/static/b.css" }, { name: "/api/x.js" }], { Traduttore: 1 }), /a.js=12ms; partiti: Traduttore=sì, SalaPagine=no/);
  assert.match(m.riassumi(undefined, null), /nessuno/);
  assert.match(m.riassumi([{ name: "/static/c.js" }]), /c.js=0ms/);
  const f = carica("diagnosi_tempi.js");
  f.timer[0].f();
  await pausa();
  assert.strictEqual(f.chiamate.length, 1);
  const g = carica("diagnosi_tempi.js", { extra: { performance: { getEntriesByType: () => [{ name: "/static/z.js", duration: 3 }] } } });
  g.timer[0].f();
  const h = carica("diagnosi_tempi.js", { extra: { fetch: () => { throw new Error("no"); } } });
  h.timer[0].f();
});

test("diagnosi (U30): con due voci salvate dal telefono manda due righe «pacco non arrivato» e cancella il segno", async () => {
  const f = browser({ risposte: { "/api/errore-pagina": {} } });
  f.localStorage.setItem("paccoNonArrivato", JSON.stringify([
    { quando: new Date(2026, 11, 7, 16, 2).toISOString(), cosa: "La pagina non è arrivata tutta." },
    { quando: new Date(2026, 11, 7, 18, 30).toISOString(), cosa: "Il pacco della pagina è arrivato rotto." },
  ]));
  esegui(f, "diagnosi.js");
  await pausa();
  const mandati = f.chiamate.map((c) => JSON.parse(c.opzioni.body).messaggio);
  assert.strictEqual(mandati.length, 2, mandati.join("|"));
  assert.strictEqual(mandati[0], "pacco non arrivato il 07/12/2026 alle 16:02: La pagina non è arrivata tutta.");
  assert.match(mandati[1], /^pacco non arrivato il 07\/12\/2026 alle 18:30: Il pacco della pagina è arrivato rotto\./);
  assert.strictEqual(f.localStorage.getItem("paccoNonArrivato"), null);
});

test("diagnosi (U30): senza voci salvate non manda niente", async () => {
  const f = carica("diagnosi.js");
  await pausa();
  assert.strictEqual(f.chiamate.length, 0);
});

test("diagnosi (U30): se la rete è ancora giù il segno resta per la prossima volta", async () => {
  const f = browser({ extra: { fetch: async () => { throw new Error("rete giù"); } } });
  f.localStorage.setItem("paccoNonArrivato", JSON.stringify([{ quando: new Date().toISOString(), cosa: "x" }]));
  esegui(f, "diagnosi.js");
  await pausa();
  assert.ok(f.localStorage.getItem("paccoNonArrivato"));
});

test("diagnosi (U30): localStorage spento o elenco rovinato non rompe niente", async () => {
  const spento = browser();
  spento.localStorage.getItem = () => { throw new Error("spento"); };
  assert.doesNotThrow(() => esegui(spento, "diagnosi.js"));
  const rovinato = browser();
  rovinato.localStorage.setItem("paccoNonArrivato", "{rotto");
  assert.doesNotThrow(() => esegui(rovinato, "diagnosi.js"));
  await pausa();
  assert.strictEqual(rovinato.chiamate.length, 0);
});

// ---- U32: il conto delle volte in cui la pagina non è partita è giusto ----
const CHIAVE_PACCO = "paccoNonArrivato";
const CHIAVE_INVIO = "paccoNonArrivatoInvio";
const OK = { "/api/errore-pagina": {} }; // il browser finto risponde «ok» solo se c'è una risposta preparata
const voce = (cosa, extra = {}) => ({ quando: new Date(2026, 11, 7, 16, 2).toISOString(), cosa, ...extra });
const salvate = (f) => JSON.parse(f.localStorage.getItem(CHIAVE_PACCO) || "[]");
const mandati = (f) => f.chiamate.map((c) => JSON.parse(c.opzioni.body).messaggio);

test("diagnosi (U32): se il server risponde 500 la voce resta", async () => {
  const f = browser({ risposte: { "/api/errore-pagina": { __ko: true } } });
  f.localStorage.setItem(CHIAVE_PACCO, JSON.stringify([voce("a")]));
  esegui(f, "diagnosi.js");
  await pausa();
  assert.strictEqual(f.chiamate.length, 1);
  assert.deepStrictEqual(salvate(f).map((v) => v.cosa), ["a"]);
  assert.strictEqual(f.localStorage.getItem(CHIAVE_INVIO), null, "il «sto mandando» si toglie anche se è andata male");
});

test("diagnosi (U32): due voci, la prima va bene e la seconda dà errore: resta solo la seconda", async () => {
  let n = 0;
  const f = browser({ risposte: { "/api/errore-pagina": () => (++n === 1 ? {} : { __ko: true }) } });
  f.localStorage.setItem(CHIAVE_PACCO, JSON.stringify([voce("prima"), voce("seconda")]));
  esegui(f, "diagnosi.js");
  await pausa();
  assert.strictEqual(f.chiamate.length, 2);
  assert.deepStrictEqual(salvate(f).map((v) => v.cosa), ["seconda"]);
});

test("diagnosi (U32): dopo un errore le voci seguenti non vengono provate (una alla volta)", async () => {
  const f = browser({ risposte: { "/api/errore-pagina": { __ko: true } } });
  f.localStorage.setItem(CHIAVE_PACCO, JSON.stringify([voce("a"), voce("b"), voce("c")]));
  esegui(f, "diagnosi.js");
  await pausa();
  assert.strictEqual(f.chiamate.length, 1);
  assert.strictEqual(salvate(f).length, 3);
});

test("diagnosi (U32): una voce con «diagnosi già partita» non si manda e si toglie", async () => {
  const f = browser({ risposte: OK });
  f.localStorage.setItem(CHIAVE_PACCO, JSON.stringify([voce("già detta", { diagnosiPartita: true }), voce("nuova")]));
  esegui(f, "diagnosi.js");
  await pausa();
  assert.strictEqual(mandati(f).length, 1);
  assert.match(mandati(f)[0], /: nuova$/);
  assert.strictEqual(f.localStorage.getItem(CHIAVE_PACCO), null);
});

test("diagnosi (U32): con un «sto mandando» fresco non manda niente; con uno vecchio di un minuto manda", async () => {
  const fresca = browser({ risposte: OK });
  fresca.localStorage.setItem(CHIAVE_PACCO, JSON.stringify([voce("a")]));
  fresca.localStorage.setItem(CHIAVE_INVIO, String(Date.now() - 5000));
  esegui(fresca, "diagnosi.js");
  await pausa();
  assert.strictEqual(fresca.chiamate.length, 0);
  assert.strictEqual(salvate(fresca).length, 1, "la voce resta all'altra scheda");

  const vecchia = browser({ risposte: OK });
  vecchia.localStorage.setItem(CHIAVE_PACCO, JSON.stringify([voce("a")]));
  vecchia.localStorage.setItem(CHIAVE_INVIO, String(Date.now() - 60000));
  esegui(vecchia, "diagnosi.js");
  await pausa();
  assert.strictEqual(vecchia.chiamate.length, 1);
  assert.strictEqual(vecchia.localStorage.getItem(CHIAVE_PACCO), null);
});

test("diagnosi (U32): durante l'invio il «sto mandando» c'è, con l'ora", async () => {
  let visto = null;
  const f = browser({ risposte: { "/api/errore-pagina": () => { visto = f.localStorage.getItem(CHIAVE_INVIO); return {}; } } });
  f.localStorage.setItem(CHIAVE_PACCO, JSON.stringify([voce("a")]));
  esegui(f, "diagnosi.js");
  await pausa();
  assert.ok(Math.abs(Number(visto) - Date.now()) < 5000, `marchio: ${visto}`);
});

test("diagnosi (U32): la riga contiene il giorno e l'ora", () => {
  const { righePacco } = modulo("diagnosi.js");
  const riga = righePacco(JSON.stringify([voce("x")]))[0].messaggio;
  assert.strictEqual(riga, "pacco non arrivato il 07/12/2026 alle 16:02: x");
  assert.match(righePacco(JSON.stringify([{ quando: "boh", cosa: "y" }]))[0].messaggio, /^pacco non arrivato giorno e ora sconosciuti: y$/);
});

/** Documento finto con tre fogli di stile, nessuno arrivato. */
function treFogliMancanti(doc) {
  for (const nome of ["a.css", "b.css", "c.css"]) {
    const link = doc.createElement("link");
    link.setAttribute("rel", "stylesheet");
    link.setAttribute("href", `/static/${nome}`);
    link.sheet = null;
    doc.head.append(link);
  }
}

test("diagnosi (S13): tre fogli mancanti contano tre nel limite dei 12, ognuno con un solo argomento", async () => {
  const f = carica("diagnosi.js", { prepara: treFogliMancanti });
  await pausa();
  assert.strictEqual(f.chiamate.length, 3);
  assert.deepStrictEqual(f.chiamate.map((c) => JSON.parse(c.opzioni.body).file), ["a.css", "b.css", "c.css"]);
  for (let i = 0; i < 20; i++) f.dispatchEvent(new Evento("error", { message: "x" }));
  await pausa();
  assert.strictEqual(f.chiamate.length, 12, "i fogli mancanti devono consumare il limite come gli altri messaggi");
});

test("diagnosi (S13): un invio che fallisce non produce unhandledrejection né un secondo invio", async () => {
  const rifiuti = [];
  const segna = (motivo) => rifiuti.push(motivo);
  process.on("unhandledRejection", segna);
  try {
    let invii = 0;
    const f = browser({ prepara: treFogliMancanti, extra: { fetch: () => { invii += 1; return Promise.reject(new Error("rete giù")); } } });
    const rifiutiPagina = [];
    const originale = f.addEventListener;
    f.addEventListener = (t, fn, cattura) => { if (t === "unhandledrejection") rifiutiPagina.push(fn); originale(t, fn, cattura); };
    f.localStorage.setItem("paccoNonArrivato", JSON.stringify([{ quando: "2026-12-07T16:02:00", cosa: "x" }]));
    esegui(f, "diagnosi.js");
    f.dispatchEvent(new Evento("error", { message: "boom" }));
    f.timer[0].f();
    await pausa(); await pausa(); await new Promise((r) => setImmediate(r));
    assert.deepStrictEqual(rifiuti, []);
    assert.strictEqual(invii, 6, "tre fogli, la voce del pacco, l'errore e lo stato: nessun invio in più");
  } finally {
    process.off("unhandledRejection", segna);
  }
});
