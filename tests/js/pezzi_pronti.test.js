"use strict";
// U29: ogni pezzo della pagina deve partire anche se il pacco arriva dopo che la pagina è già pronta (succede quando si riprova).
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { RADICE } = require("./carica");

const OFFICE = path.join(RADICE, "templates", "office");

/** Se il testo usa DOMContentLoaded senza guardare prima document.readyState, torna il motivo; altrimenti null. */
function problema(nome, testo) {
  if (testo.includes("DOMContentLoaded") && !testo.includes("readyState")) {
    return `${nome}: aspetta solo DOMContentLoaded. Se il pacco arriva dopo che la pagina è pronta (cosa che succede quando la pagina riprova) quell'evento è già passato e il pezzo non parte mai. Guarda prima document.readyState.`;
  }
  return null;
}

test("pezzi_pronti: nessuno dei pezzi del pacco aspetta solo DOMContentLoaded", () => {
  const html = fs.readFileSync(path.join(OFFICE, "index.html"), "utf8");
  const m = /data-pezzi="([^"]+)"/.exec(html);
  assert.ok(m, "index.html non ha data-pezzi");
  const nomi = m[1].split(/\s+/).filter(Boolean);
  assert.strictEqual(nomi.length, 15);
  for (const nome of nomi) {
    const sbagliato = problema(nome, fs.readFileSync(path.join(OFFICE, nome), "utf8"));
    assert.strictEqual(sbagliato, null, sbagliato || "");
  }
});

test("pezzi_pronti: un pezzo finto che aspetta solo DOMContentLoaded viene fermato, con la spiegazione", () => {
  const finto = 'document.addEventListener("DOMContentLoaded", start);';
  assert.match(problema("finto.js", finto), /finto\.js: aspetta solo DOMContentLoaded.*document\.readyState/);
  const buono = 'if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();';
  assert.strictEqual(problema("buono.js", buono), null);
});
