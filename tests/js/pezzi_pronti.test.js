"use strict";
// U29 + U34: ogni pezzo della pagina deve partire anche se il pacco arriva dopo che la pagina è già pronta
// (succede quando si riprova). Qui non si cerca una parola nel file: si fa partire il pezzo e si guarda cosa fa.
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const { browser, RADICE, Evento } = require("./carica");

const OFFICE = path.join(RADICE, "templates", "office");

/** Quanto ha «fatto» un pezzo appena partito: richieste, timer e intervalli che ha chiesto (il suo avvio). */
const impronta = (f) => f.chiamate.length + f.timer.length + f.intervalli.length;

/** Carica il testo di un pezzo nel browser finto con il documento nello stato dato (e, se serve, fa arrivare DOMContentLoaded). */
function avvia(testo, nome, stato, fa_arrivare) {
  const f = browser();
  f.document.readyState = stato;
  vm.runInContext(testo, f, { filename: nome });
  if (fa_arrivare) f.document.dispatchEvent(new Evento("DOMContentLoaded"));
  return f;
}

/**
 * Se il pezzo aspetta DOMContentLoaded e, a pagina già pronta, non parte lo stesso, torna il motivo; altrimenti null.
 * Prova di comportamento: confronta un avvio a pagina già pronta («complete», nessun evento in arrivo) con un avvio normale
 * («loading», poi arriva DOMContentLoaded). Devono fare le stesse cose. Un pezzo che non nomina DOMContentLoaded non aspetta niente.
 */
function problema(nome, testo) {
  if (!testo.includes("DOMContentLoaded")) return null;
  const normale = impronta(avvia(testo, nome, "loading", true));
  const inRitardo = impronta(avvia(testo, nome, "complete", false));
  if (normale === 0) return `${nome}: aspetta DOMContentLoaded ma all'avvio normale non fa niente che la prova possa vedere: la prova non può controllarlo, va aggiornata.`;
  if (inRitardo !== normale) {
    return `${nome}: se il pacco arriva dopo che la pagina è già pronta (cosa che succede quando la pagina riprova) il pezzo non parte: DOMContentLoaded è già passato. Guarda prima document.readyState.`;
  }
  return null;
}

test("pezzi_pronti: ogni pezzo del pacco parte anche a pagina già pronta", () => {
  const html = fs.readFileSync(path.join(OFFICE, "index.html"), "utf8");
  const m = /data-pezzi="([^"]+)"/.exec(html);
  assert.ok(m, "index.html non ha data-pezzi");
  const nomi = m[1].split(/\s+/).filter(Boolean);
  assert.ok(nomi.length > 0, "data-pezzi è vuoto");
  let controllati = 0;
  for (const nome of nomi) {
    const testo = fs.readFileSync(path.join(OFFICE, nome), "utf8");
    if (testo.includes("DOMContentLoaded")) controllati += 1;
    const sbagliato = problema(nome, testo);
    assert.strictEqual(sbagliato, null, sbagliato || "");
  }
  assert.ok(controllati > 0, "nessun pezzo usa DOMContentLoaded: la prova non ha controllato niente, controlla che sia ancora utile");
});

test("pezzi_pronti: un pezzo finto con readyState solo in un commento, che aspetta DOMContentLoaded, diventa rosso", () => {
  const finto = [
    "// non dimenticare document.readyState",
    'function start() { fetch("/api/x"); }',
    'document.addEventListener("DOMContentLoaded", start);',
  ].join("\n");
  assert.match(problema("finto.js", finto), /finto\.js: .*DOMContentLoaded è già passato.*document\.readyState/);
});

test("pezzi_pronti: un pezzo fatto bene (guarda readyState prima di aspettare) passa", () => {
  const buono = [
    'function start() { fetch("/api/x"); }',
    'if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();',
  ].join("\n");
  assert.strictEqual(problema("buono.js", buono), null);
});

test("pezzi_pronti: un pezzo che non aspetta DOMContentLoaded non viene toccato", () => {
  assert.strictEqual(problema("subito.js", 'fetch("/api/x");'), null);
});

test("pezzi_pronti: nella prova il numero dei pezzi non è scritto fisso", () => {
  const testo = fs.readFileSync(__filename, "utf8");
  const righe = testo.split("\n").filter((r) => !r.trim().startsWith("//") && !r.includes("assert.doesNotMatch"));
  assert.doesNotMatch(righe.join("\n"), /\b15\b/);
});
