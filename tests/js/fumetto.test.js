"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica } = require("./carica");

test("spostamento: 0 se il fumetto sta dentro, negativo se esce", () => {
  const { Fumetto } = carica("fumetto.js");
  assert.strictEqual(Fumetto.spostamento(100, 200), 0);
  assert.strictEqual(Fumetto.spostamento(250, 200), -54);
});

test("tieniDentro sposta a sinistra solo se serve e ignora i valori vuoti", () => {
  const { Fumetto } = carica("fumetto.js");
  Fumetto.tieniDentro(null, {});
  const fumetto = { style: {}, getBoundingClientRect: () => ({ right: 250 }) };
  Fumetto.tieniDentro(fumetto, { getBoundingClientRect: () => ({ right: 200 }) });
  assert.strictEqual(fumetto.style.left, "-54px");
  const dentro = { style: {}, getBoundingClientRect: () => ({ right: 100 }) };
  Fumetto.tieniDentro(dentro, { getBoundingClientRect: () => ({ right: 200 }) });
  assert.strictEqual(dentro.style.left, "0px");
});
