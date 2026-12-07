"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica, browser, esegui, Evento, RADICE } = require("./carica");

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
  assert.strictEqual(tag[0].getAttribute("src"), "/static/tutto.js?p=a.js,b.js,c.js&r=1");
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

test("pacco_riprova (U28): senza nessun segno (pezziPartiti assente) il pacco è arrivato rotto, senza nomi di pezzi", () => {
  const { f, pacco } = pagina("a.js b.js");
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.match(avviso(f).textContent, /Il pacco della pagina è arrivato rotto\. Controlla la rete e riprova\./);
  assert.doesNotMatch(avviso(f).textContent, /a\.js|b\.js|non è partito/);
});

test("pacco_riprova (U28): con pezziPartiti vuoto il pacco è arrivato rotto, senza nomi di pezzi", () => {
  const { f, pacco } = pagina("a.js b.js");
  f.pezziPartiti = [];
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.match(avviso(f).textContent, /Il pacco della pagina è arrivato rotto/);
  assert.doesNotMatch(avviso(f).textContent, /a\.js|b\.js/);
});

test("pacco_riprova (U28): con un solo pezzo mancante dice il nome di quel pezzo", () => {
  const { f, pacco } = pagina("a.js b.js c.js");
  f.pezziPartiti = ["a.js", "c.js"];
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.match(avviso(f).textContent, /Un pezzo della pagina non è partito: b\.js/);
  assert.doesNotMatch(avviso(f).textContent, /arrivato rotto/);
});

test("pacco_riprova (U28): il riquadro usa la classe del foglio di stile (e U33: ha le regole di scorta) e sposta in giù la pagina della sua altezza", () => {
  const { f, pacco } = pagina("a.js");
  const originale = f.document.createElement;
  f.document.createElement = (t) => { const el = originale(t); if (t === "div") el.offsetHeight = 80; return el; };
  f.document.body.style.paddingTop = "3px";
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  const riquadro = avviso(f);
  assert.ok(riquadro.classList.contains("pacco-avviso"));
  assert.strictEqual(riquadro.style.position, "fixed", "U33: le regole di scorta sono nel codice");
  assert.strictEqual(f.document.body.style.paddingTop, "83px", "3px di prima + 80 del riquadro");
});

test("pacco_riprova (U28): se poi un load arriva con tutti i pezzi partiti, il riquadro sparisce e lo spostamento torna com'era", () => {
  const { f, pacco } = pagina("a.js b.js");
  f.document.body.style.paddingTop = "3px";
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.ok(avviso(f));
  f.pezziPartiti = ["a.js", "b.js"];
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.strictEqual(avviso(f), null);
  assert.strictEqual(f.document.body.style.paddingTop, "3px");
});

test("pacco_riprova (U28): nel foglio di stile la classe del riquadro tiene conto della tacca (safe-area-inset-top)", () => {
  const css = require("node:fs").readFileSync(require("node:path").join(RADICE, "templates", "office", "office.css"), "utf8");
  const blocco = /\.pacco-avviso\s*\{[^}]*\}/.exec(css);
  assert.ok(blocco, "manca la classe .pacco-avviso");
  assert.match(blocco[0], /env\(safe-area-inset-top/);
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

test("pacco_riprova (U29): ogni nuovo tentativo chiede un indirizzo diverso (&r=1, &r=2) e il tag è async falso", () => {
  const { f, pacco } = pagina();
  f.dispatchEvent(new Evento("error", { target: pacco }));
  f.timer[0].f();
  let tag = scripts(f)[0];
  assert.strictEqual(tag.getAttribute("src"), "/static/tutto.js?p=a.js,b.js,c.js&r=1");
  assert.strictEqual(tag.async, false);
  f.dispatchEvent(new Evento("error", { target: tag }));
  f.timer[1].f();
  tag = scripts(f)[0];
  assert.strictEqual(tag.getAttribute("src"), "/static/tutto.js?p=a.js,b.js,c.js&r=2", "il numero sostituisce quello di prima");
  assert.strictEqual(tag.async, false);
});

const CHIAVE = "paccoNonArrivato";
const salvate = (f) => JSON.parse(f.localStorage.getItem(CHIAVE) || "[]");

test("pacco_riprova (U30): al terzo errore il riquadro compare e nel localStorage c'è una voce {quando, cosa}", () => {
  const { f, pacco } = pagina();
  f.dispatchEvent(new Evento("error", { target: pacco }));
  f.timer[0].f();
  f.dispatchEvent(new Evento("error", { target: scripts(f)[0] }));
  f.timer[1].f();
  assert.deepStrictEqual(salvate(f), [], "finché si riprova non si scrive niente");
  f.dispatchEvent(new Evento("error", { target: scripts(f)[0] }));
  const voci = salvate(f);
  assert.strictEqual(voci.length, 1);
  assert.match(voci[0].cosa, /La pagina non è arrivata tutta/);
  assert.ok(!Number.isNaN(Date.parse(voci[0].quando)), "quando è un'ora leggibile");
  assert.match(voci[0].quando, /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$/, "quando è il momento intero (giorno e ora) in formato ISO");
  assert.strictEqual(voci[0].diagnosiPartita, false, "al terzo errore la diagnosi non è stata avvisata");
});

test("pacco_riprova (U30): anche un pezzo non partito lascia una voce", () => {
  const { f, pacco } = pagina("a.js b.js");
  f.pezziPartiti = ["diagnosi.js", "a.js"];
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.match(salvate(f)[0].cosa, /non è partito: b\.js/);
  assert.strictEqual(salvate(f)[0].diagnosiPartita, true, "la diagnosi è partita e ha già ricevuto la frase subito: alla riapertura non va ripetuta");
});

test("pacco_riprova (U32): pacco arrivato rotto, senza diagnosi.js partita: la voce resta da mandare", () => {
  const { f, pacco } = pagina("diagnosi.js a.js");
  f.pezziPartiti = [];
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.strictEqual(salvate(f).length, 1);
  assert.strictEqual(salvate(f)[0].diagnosiPartita, false, "nessuno ascoltava: alla riapertura va raccontata");
});

test("pacco_riprova (U32): se diagnosi.js non è partita ma gli altri sì, la voce resta da mandare", () => {
  const { f, pacco } = pagina("diagnosi.js a.js");
  f.pezziPartiti = ["a.js"];
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.strictEqual(salvate(f)[0].diagnosiPartita, false);
});

test("pacco_riprova (U30): se localStorage dà errore non si rompe niente e il riquadro compare lo stesso", () => {
  const { f, pacco } = pagina("a.js");
  f.localStorage.getItem = () => { throw new Error("spento"); };
  f.localStorage.setItem = () => { throw new Error("spento"); };
  assert.doesNotThrow(() => f.document.dispatchEvent(new Evento("load", { target: pacco })));
  assert.ok(avviso(f));
});

test("pacco_riprova (U30): l'elenco non supera le 10 voci (restano le ultime)", () => {
  const { f, pacco } = pagina("a.js");
  f.localStorage.setItem(CHIAVE, JSON.stringify(Array.from({ length: 10 }, (_, i) => ({ quando: "2026-12-07T10:00:00.000Z", cosa: `vecchia ${i}` }))));
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  const voci = salvate(f);
  assert.strictEqual(voci.length, 10);
  assert.strictEqual(voci[0].cosa, "vecchia 1");
  assert.match(voci[9].cosa, /arrivato rotto/);
});

test("pacco_riprova (U30): un elenco rovinato nel localStorage non rompe niente", () => {
  const { f, pacco } = pagina("a.js");
  f.localStorage.setItem(CHIAVE, "{non è un elenco");
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.strictEqual(salvate(f).length, 1);
});

test("pacco_riprova (U33): il riquadro ha nel suo style le regole di scorta: fisso in cima, a tutta larghezza, con sfondo e colore", () => {
  const { f, pacco } = pagina("a.js");
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  const riquadro = avviso(f);
  assert.ok(riquadro.classList.contains("pacco-avviso"), "la classe del foglio c'è ancora");
  assert.strictEqual(riquadro.style.position, "fixed");
  assert.strictEqual(riquadro.style.top, "0");
  assert.strictEqual(riquadro.style.left, "0");
  assert.strictEqual(riquadro.style.right, "0");
  assert.ok(riquadro.style.background, "ha uno sfondo");
  assert.ok(riquadro.style.color, "ha un colore del testo");
  assert.ok(Number(riquadro.style.zIndex) >= 1000, "sta sopra il resto");
});

test("pacco_riprova (U33): niente tag <style> aggiunto alla pagina: le regole stanno nell'elemento", () => {
  const { f, pacco } = pagina("a.js");
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.strictEqual(f.document.querySelectorAll("style").length, 0);
});

test("pacco_riprova (U33): lo spostamento della pagina usa l'altezza vera misurata del riquadro già fisso", () => {
  const { f, pacco } = pagina("a.js");
  const originale = f.document.createElement;
  let posizioneAlMomentoDellaMisura = null;
  f.document.createElement = (t) => {
    const el = originale(t);
    if (t === "div") Object.defineProperty(el, "offsetHeight", { get() { posizioneAlMomentoDellaMisura = el.style.position; return 64; } });
    return el;
  };
  f.document.dispatchEvent(new Evento("load", { target: pacco }));
  assert.strictEqual(posizioneAlMomentoDellaMisura, "fixed", "si misura quando il riquadro è già fisso e dentro la pagina");
  assert.strictEqual(f.document.body.style.paddingTop, "64px");
});
