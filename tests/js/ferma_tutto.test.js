"use strict";
// O15: il pulsante «Ferma tutto» e la striscia rossa, con una pagina e un ufficio finti.
const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");

const PEZZO = path.join(__dirname, "../../templates/office/ferma_tutto.js");
const pausa = () => new Promise((fatto) => setImmediate(fatto));

const nodo = (tag) => ({
  tag, hidden: false, figli: [], ascolti: {},
  setAttribute() {},
  append(...nuovi) { this.figli.push(...nuovi); },
  after(...nuovi) { this.dopo = nuovi; },
  addEventListener(evento, cosa) { this.ascolti[evento] = cosa; },
});

/** Carica il pezzo in una pagina nuova; `risposte` sono quelle dell'ufficio, in fila: finite quelle, la linea è giù. */
async function pagina(risposte, { conBarra = true } = {}) {
  const barra = nodo("header");
  const f = { chiamate: [], si: true, barra };
  globalThis.document = { querySelector: () => (conBarra ? barra : null), createElement: nodo };
  globalThis.confirm = (domanda) => { f.domanda = domanda; return f.si; };
  globalThis.setInterval = (giro) => { f.giro = giro; };
  globalThis.fetch = async (indirizzo, opzioni) => {
    f.chiamate.push([opzioni.method || "GET", indirizzo, opzioni.headers || {}, opzioni.body || ""]);
    const risposta = risposte.shift();
    if (!risposta) throw new Error("linea giù");
    return { json: async () => risposta };
  };
  delete require.cache[PEZZO];
  f.api = require(PEZZO);
  await pausa();
  if (conBarra) {
    [f.ferma] = barra.figli;
    [f.striscia, f.esito] = barra.dopo;
    [f.frase, f.riaccendi] = f.striscia.figli;
  }
  return f;
}

test.afterEach(() => {
  delete globalThis.document;
  delete globalThis.confirm;
});

test("ferma tutto mostra la striscia, riaccendi la toglie", async () => {
  const f = await pagina([
    { ferma: false, da: "" },
    { ok: true, ferma: true, da: "2026-12-31 02:10:00", testo: "Casa ferma." },
    { ok: true, ferma: false, da: "", testo: "Casa riaccesa." },
  ]);
  assert.deepStrictEqual([f.ferma.hidden, f.striscia.hidden], [false, true]);
  await f.ferma.ascolti.click();
  assert.match(f.domanda, /Fermo tutta la casa/);
  assert.deepStrictEqual([f.ferma.hidden, f.striscia.hidden], [true, false]);
  assert.strictEqual(f.frase.textContent, "Casa ferma dalle 02:10 del 31/12");
  await f.riaccendi.ascolti.click();
  assert.match(f.domanda, /Riaccendo la casa/);
  assert.deepStrictEqual([f.ferma.hidden, f.striscia.hidden, f.esito.textContent], [false, true, "Casa riaccesa."]);
  assert.deepStrictEqual(f.chiamate.map(([metodo]) => metodo), ["GET", "POST", "POST"]);
  assert.strictEqual(f.chiamate[1][2]["X-Ufficio"], "1");
  assert.deepStrictEqual(JSON.parse(f.chiamate[2][3]), { azione: "riaccendi", conferma: "RIACCENDI" });
});

test("senza conferma non parte niente", async () => {
  const f = await pagina([{ ferma: true, da: "" }]);
  f.si = false;
  await f.riaccendi.ascolti.click();
  assert.strictEqual(f.chiamate.length, 1);
  assert.strictEqual(f.frase.textContent, "Casa ferma");
});

test("se l'ufficio non risponde la striscia resta e il comando non sembra riuscito", async () => {
  const f = await pagina([{ ferma: true, da: "" }]);
  await f.giro();
  assert.strictEqual(f.striscia.hidden, false);
  await f.riaccendi.ascolti.click();
  assert.strictEqual(f.striscia.hidden, false);
  assert.match(f.esito.textContent, /potrebbe NON essere cambiata/);
  assert.strictEqual(f.riaccendi.disabled, false);
});

test("una risposta senza lo stato non cambia la pagina", async () => {
  const f = await pagina([{ ferma: true, da: "" }, { error: "errore del server" }, { error: "errore del server" }]);
  await f.giro();
  await f.riaccendi.ascolti.click();
  assert.strictEqual(f.striscia.hidden, false);
  assert.match(f.esito.textContent, /potrebbe NON/);
});

test("in una pagina senza la barra non fa niente", async () => {
  const f = await pagina([], { conBarra: false });
  assert.strictEqual(f.chiamate.length, 0);
  assert.strictEqual(f.api.scritta("boh"), "Casa ferma");
});
