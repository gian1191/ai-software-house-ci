"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica, browser, esegui, Evento } = require("./carica");

/** Pagina finta con il tag del pacco (quello con data-pezzi) già dentro, e il programmino caricato. */
function pagina(pezzi = "a.js b.js c.js") {
  const f = browser();
  const pacco = f.document.createElement("script");
  pacco.setAttribute("src", "/static/tutto.js?p=a.js,b.js,c.js");
  pacco.setAttribute("data-pezzi", pezzi);
  f.document.body.append(pacco);
  esegui(f, "pacco_riprova.js");
  return { f, pacco };
}

const scripts = (f) => f.document.querySelectorAll("script");
const avviso = (f) => f.document.getElementById("pacco-avviso");

test("pacco_riprova: al primo e al secondo errore nasce un tag nuovo uguale, senza avviso", () => {
  const { f, pacco } = pagina();
  f.dispatchEvent(new Evento("error", { target: pacco }));
  assert.strictEqual(f.timer.length, 1);
  assert.strictEqual(f.timer[0].ms, 1000);
  f.timer[0].f();
  let tag = scripts(f);
  assert.strictEqual(tag.length, 1, "il tag nuovo prende il posto del vecchio");
  assert.notStrictEqual(tag[0], pacco);
  assert.strictEqual(tag[0].getAttribute("src"), "/static/tutto.js?p=a.js,b.js,c.js");
  assert.strictEqual(tag[0].getAttribute("data-pezzi"), "a.js b.js c.js");
  assert.strictEqual(avviso(f), null);

  f.dispatchEvent(new Evento("error", { target: tag[0] }));
  assert.strictEqual(f.timer[1].ms, 3000);
  f.timer[1].f();
  tag = scripts(f);
  assert.strictEqual(tag.length, 1);
  assert.strictEqual(tag[0].getAttribute("data-pezzi"), "a.js b.js c.js");
  assert.strictEqual(avviso(f), null);
});

test("pacco_riprova: al terzo errore niente tag nuovo, compare il riquadro con il pulsante Riprova", () => {
  const { f, pacco } = pagina();
  f.dispatchEvent(new Evento("error", { target: pacco }));
  f.timer[0].f();
  f.dispatchEvent(new Evento("error", { target: scripts(f)[0] }));
  f.timer[1].f();
  const ultimo = scripts(f)[0];
  f.dispatchEvent(new Evento("error", { target: ultimo }));
  assert.strictEqual(f.timer.length, 2, "nessun terzo tentativo");
  assert.strictEqual(scripts(f).length, 1);
  assert.strictEqual(scripts(f)[0], ultimo);
  const riquadro = avviso(f);
  assert.ok(riquadro, "il riquadro c'è");
  assert.match(riquadro.textContent, /La pagina non è arrivata tutta\. Controlla la rete e riprova\./);
  const pulsante = riquadro.querySelector("button");
  assert.strictEqual(pulsante.textContent, "Riprova");
  assert.ok(!f.ricaricata);
  pulsante.click();
  assert.strictEqual(f.ricaricata, true);
  // un quarto errore non mette un secondo riquadro
  f.dispatchEvent(new Evento("error", { target: ultimo }));
  assert.strictEqual(f.document.querySelectorAll("#pacco-avviso").length, 1);
});

test("pacco_riprova: l'errore di un'immagine o di un altro tag non fa niente", () => {
  const { f } = pagina();
  const img = f.document.createElement("img");
  const altro = f.document.createElement("script");
  altro.setAttribute("src", "/static/altro.js");
  const foglio = f.document.createElement("link");
  for (const el of [img, altro, foglio]) f.dispatchEvent(new Evento("error", { target: el }));
  f.dispatchEvent(new Evento("error", { message: "boom" }));
  assert.strictEqual(f.timer.length, 0);
  assert.strictEqual(scripts(f).length, 1);
  assert.strictEqual(avviso(f), null);
});

test("pacco_riprova: l'ascolto è in fase di cattura", () => {
  const f = browser();
  const dati = [];
  f.addEventListener = (t, fn, cattura) => dati.push([t, cattura]);
  f.document.addEventListener = (t, fn, cattura) => dati.push(["doc-" + t, cattura]);
  esegui(f, "pacco_riprova.js");
  assert.ok(dati.some(([t, c]) => t === "error" && c === true));
  assert.ok(dati.some(([t, c]) => t === "doc-load" && c === true), "il load si ascolta sul documento, in cattura");
});

test("pacco_riprova: se manca un pezzo, al load compare il nome del primo mancante", () => {
  const { f, pacco } = pagina("a.js b.js c.js");
  f.pezziPartiti = ["a.js"];
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  const riquadro = avviso(f);
  assert.ok(riquadro);
  assert.match(riquadro.textContent, /Un pezzo della pagina non è partito: b\.js/);
  assert.strictEqual(riquadro.querySelector("button").textContent, "Riprova");
});

test("pacco_riprova: con tutti i pezzi partiti non compare niente", () => {
  const { f, pacco } = pagina("a.js b.js c.js");
  f.pezziPartiti = ["a.js", "b.js", "c.js"];
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.strictEqual(avviso(f), null);
});

test("pacco_riprova: senza nessun segno (pezziPartiti assente) manca il primo pezzo", () => {
  const { f, pacco } = pagina("a.js b.js");
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.match(avviso(f).textContent, /non è partito: a\.js/);
});

test("pacco_riprova: il load di un altro tag non fa niente", () => {
  const { f } = pagina();
  const altro = f.document.createElement("script");
  altro.setAttribute("src", "/static/altro.js");
  f.document.dispatchEvent(new Evento("load", { target: altro }));
  assert.strictEqual(avviso(f), null);
});

test("pacco_riprova: la frase del pezzo rotto arriva anche alla diagnosi (come un errore della pagina)", async () => {
  const f = carica("diagnosi.js");
  const pacco = f.document.createElement("script");
  pacco.setAttribute("data-pezzi", "a.js b.js");
  f.document.body.append(pacco);
  esegui(f, "pacco_riprova.js");
  f.pezziPartiti = ["a.js"];
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  await new Promise((r) => setImmediate(r));
  const inviati = f.chiamate.map((c) => JSON.parse(c.opzioni.body).messaggio);
  assert.ok(inviati.some((m) => /Un pezzo della pagina non è partito: b\.js/.test(m)), inviati.join("|"));
});
