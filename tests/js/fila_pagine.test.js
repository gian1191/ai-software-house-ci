"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica, browser, esegui } = require("./carica");

test("fila_pagine: taglia l'elenco e tiene la pagina nei limiti", () => {
  const m = { exports: {} };
  esegui(browser({ extra: { module: m } }), "fila_pagine.js");
  const { pagina } = m.exports;
  const lista = Array.from({ length: 25 }, (_, i) => i);
  assert.deepStrictEqual({ ...pagina(lista, 2) }.voci, [10, 11, 12, 13, 14, 15, 16, 17, 18, 19]);
  assert.strictEqual(pagina(lista, 99).pagina, 3);
  assert.strictEqual(pagina(lista, "x").pagina, 1);
  assert.strictEqual(pagina(lista, -5, 5).pagina, 1);
  assert.deepStrictEqual({ ...pagina(null, 1, 0) }.totale, 0);
});

test("fila_pagine: i pulsanti chiamano vaA e si disattivano ai bordi", () => {
  const f = carica("fila_pagine.js");
  const salti = [];
  const barra = f.FilaPagine.disegnaControlli(f.document, { pagina: 2, pagine: 3 }, (n) => salti.push(n));
  const [indietro, scritta, avanti] = barra.children;
  assert.strictEqual(scritta.textContent, "Pagina 2 di 3");
  indietro.click(); avanti.click();
  assert.deepStrictEqual(salti, [1, 3]);
  const primo = f.FilaPagine.disegnaControlli(f.document, { pagina: 1, pagine: 1 }, () => {});
  assert.ok(primo.children[0].disabled && primo.children[2].disabled);
});
