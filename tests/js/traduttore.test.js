"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica, modulo, pausa, browser, esegui } = require("./carica");

test("traduttore: regole generali e dizionario", () => {
  const t = modulo("traduttore.js");
  const casi = [
    ["Traceback (most recent call last):", /si è fermato/], ["AssertionError: x", /controllo non è passato/], ["FileNotFoundError", /file non trovato/],
    ["Permission denied", /permesso negato/], ["Connection refused", /non risponde/], ["timed out", /troppo tempo/], ["HTTP 429", /troppe richieste/],
    ["status 503", /errore del servizio/], ["404", /non trovato/], ["exited with code 3", /codice 3/], ["5 passed", /5 superati/], ["2 failed", /2 falliti/],
    ["1 skipped", /1 saltati/], ["ai-house/abc", /ramo di lavoro «abc»/], ["tools/a/file.py", /il file «file.py»/], ["a1b2c3d4e5f", /versione salvata/],
  ];
  for (const [entrata, atteso] of casi) assert.match(t.semplifica(entrata), atteso, entrata);
  assert.strictEqual(t.semplifica(""), "");
  assert.strictEqual(t.semplifica(5), 5);
  assert.strictEqual(t.semplifica("a  b"), "a b");
  assert.ok(t.semplifica("Il pull request") !== undefined);
});

test("traduttore: tr, metti, imposta, ridisegna", () => {
  const f = browser();
  const m = { exports: {} };
  f.module = m;
  f.require = () => [["ordine", "lavoro"]];
  esegui(f, "traduttore.js");
  const t = m.exports;
  assert.ok(t.acceso());
  assert.strictEqual(t.tr("ordine"), "lavoro");
  assert.strictEqual(t.tr("Ordine"), "Lavoro");
  const el = f.document.createElement("p");
  f.document.body.append(el);
  t.metti(el, "ordine", "> ");
  assert.strictEqual(el.textContent, "> lavoro");
  assert.strictEqual(el.getAttribute("title"), null);
  assert.ok(el.title);
  t.metti(el, undefined);
  assert.strictEqual(el.textContent, "");
  const pulsante = f.document.createElement("button");
  pulsante.id = "traduttore";
  f.document.body.append(pulsante);
  t.imposta(false);
  assert.strictEqual(pulsante.textContent, "Parole semplici: no");
  assert.strictEqual(t.tr("ordine"), "ordine");
  t.metti(el, "ordine");
  t.imposta(true);
  assert.strictEqual(pulsante.textContent, "Parole semplici: sì");
  assert.strictEqual(f.localStorage.getItem("traduttore"), "on");
});

test("traduttore: senza memoria locale e senza documento", () => {
  const f = browser({ extra: { localStorage: { getItem() { throw new Error("no"); }, setItem() { throw new Error("no"); } } } });
  f.module = { exports: {} }; f.require = () => [];
  esegui(f, "traduttore.js");
  assert.doesNotThrow(() => f.module.exports.imposta(true));
  const g = browser({ extra: { localStorage: undefined } });
  g.module = { exports: {} }; g.require = () => []; g.document = null;
  esegui(g, "traduttore.js");
  assert.doesNotThrow(() => g.module.exports.ridisegna());
});

test("traduttore: nel browser carica il dizionario e ridisegna; se fallisce tace", async () => {
  const f = carica("traduttore.js", { risposte: { "/static/traduttore.json": [["ordine", "lavoro"]] } });
  await pausa();
  assert.strictEqual(f.Traduttore.tr("ordine"), "lavoro");
  const g = carica("traduttore.js", { risposte: { "/static/traduttore.json": new Error("giù") } });
  await pausa();
  carica("traduttore.js", { extra: { fetch: undefined } });
});

test("rilancia_scheda: regole e domanda come modulo", () => {
  const m = modulo("rilancia_scheda.js");
  assert.ok(m.puoRilanciareScheda("errore") && m.puoRilanciareScheda(" non approvata ") && !m.puoRilanciareScheda("approvata") && !m.puoRilanciareScheda(null));
  assert.match(m.domanda("s1"), /«s1»/);
});

function schede(d) {
  const elenco = d.createElement("div"); elenco.id = "tiles"; d.body.append(elenco);
  const crea = (nome, stato) => {
    const s = d.createElement("div"); s.className = "tile";
    const st = d.createElement("span"); st.className = "status"; st.textContent = stato;
    const n = d.createElement("b"); n.className = "tile-name"; n.textContent = nome;
    s.append(st, n); elenco.append(s);
  };
  crea("a", "errore"); crea("b", "approvata"); crea("", "errore");
}

test("rilancia_scheda: aggiunge il pulsante e rilancia", async () => {
  const f = carica("rilancia_scheda.js", { prepara: schede, risposte: { "/api/rilancia": { ok: true, testo: "fatto" } } });
  const bottoni = f.document.querySelectorAll(".rilancia-scheda");
  assert.strictEqual(bottoni.length, 1);
  f.osservatore.f();
  assert.strictEqual(f.document.querySelectorAll(".rilancia-scheda").length, 1);
  bottoni[0].click();
  await pausa();
  assert.strictEqual(bottoni[0].textContent, "Rilanciata ✓");
  bottoni[0].dispatchEvent(new f.Evento("keydown", { key: "Enter" }));
  bottoni[0].dispatchEvent(new f.Evento("keydown", { key: "x" }));
  await pausa();
});

test("rilancia_scheda: rifiuto, errore del server e rete giù", async () => {
  let f = carica("rilancia_scheda.js", { prepara: schede, extra: { confirm: () => false } });
  f.document.querySelector(".rilancia-scheda").click();
  await pausa();
  assert.strictEqual(f.document.querySelector(".rilancia-scheda").textContent, "Rilancia ↻");
  f = carica("rilancia_scheda.js", { prepara: schede, risposte: { "/api/rilancia": { ok: false } } });
  f.document.querySelector(".rilancia-scheda").click();
  await pausa();
  assert.strictEqual(f.document.querySelector(".rilancia-scheda").textContent, "Non riuscito");
  f = carica("rilancia_scheda.js", { prepara: schede, risposte: { "/api/rilancia": new Error("giù") } });
  f.document.querySelector(".rilancia-scheda").click();
  await pausa();
  assert.match(f.document.querySelector(".rilancia-scheda").title, /Non riesco/);
  carica("rilancia_scheda.js");
});
