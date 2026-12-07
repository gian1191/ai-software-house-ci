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
