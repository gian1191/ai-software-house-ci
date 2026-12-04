"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica } = require("./carica");

test("leggi dà auto per valori sconosciuti o assenti", () => {
  assert.strictEqual(carica("app_tema.js").AppTema.leggi(), "auto");
  assert.strictEqual(carica("app_tema.js", { extra: { localStorage: { getItem: () => "buio" } } }).AppTema.leggi(), "auto");
  assert.strictEqual(carica("app_tema.js", { extra: { localStorage: { getItem: () => "scuro" } } }).AppTema.leggi(), "scuro");
  assert.strictEqual(carica("app_tema.js", { extra: { localStorage: { getItem() { throw new Error("no"); } } } }).AppTema.leggi(), "auto");
});

test("imposta scrive il tema e lo toglie con auto", () => {
  const salvati = {};
  const finto = carica("app_tema.js", { extra: { localStorage: { getItem: () => null, setItem: (k, v) => { salvati[k] = v; } } } });
  finto.AppTema.imposta("chiaro");
  assert.strictEqual(finto.document.documentElement.dataset.tema, "chiaro");
  assert.strictEqual(salvati["app-tema"], "chiaro");
  finto.AppTema.imposta("xyz");
  assert.strictEqual(finto.document.documentElement.dataset.tema, undefined);
  finto.AppTema.imposta("scuro");
  finto.AppTema.imposta("auto");
  assert.strictEqual(finto.document.documentElement.dataset.tema, undefined);
  const rotto = carica("app_tema.js", { extra: { localStorage: { getItem: () => null, setItem() { throw new Error("no"); } } } });
  rotto.AppTema.imposta("scuro");
});
