"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica, modulo, pausa, browser, esegui, con, Evento } = require("./carica");

test("revisore_scheda: testo e ordine", () => {
  const m = modulo("revisore_scheda.js");
  assert.strictEqual(m.testoRev({ stato: "approvata" }), "Approvata e firmata");
  assert.strictEqual(m.testoRev({ stato: "boh" }), "boh");
  const ordinate = m.ordinaRev([{ stato: "bocciata" }, { stato: "x" }, { stato: "approvata", aggiornato: "2026-01-01" }, { stato: "approvata", aggiornato: "2026-02-01" }, { stato: "in revisione" }]);
  assert.deepStrictEqual(Array.from(ordinate.map((v) => v.stato)), ["in revisione", "approvata", "approvata", "bocciata", "x"]);
  assert.strictEqual(ordinate[1].aggiornato, "2026-02-01");
});

const sala = (d) => {
  const p = d.createElement("div"); p.className = "room-panel"; d.body.append(p);
  for (const filtro of ["all", "revisore"]) { const b = d.createElement("button"); b.setAttribute("data-filter", filtro); b.dataset.filter = filtro; d.body.append(b); }
};

test("revisore_scheda: si apre col filtro e disegna le revisioni", async () => {
  const dati = [{ nome: "PR 1", stato: "approvata", dettaglio: "ok" }, { stato: "in revisione" }];
  const f = carica("revisore_scheda.js", { prepara: sala, risposte: { "/api/revisioni": dati } });
  const [tutti, rev] = f.document.querySelectorAll("[data-filter]");
  f.intervalli[0].f();  // chiusa: non carica
  await pausa();
  assert.strictEqual(f.chiamate.length, 0);
  rev.click();
  await pausa();
  const stanza = f.document.getElementById("revisore-room");
  assert.strictEqual(stanza.hidden, false);
  assert.match(stanza.textContent, /Senza nome/);
  assert.match(stanza.textContent, /PR 1/);
  tutti.click();
  assert.strictEqual(stanza.hidden, true);
  rev.click();
  const g = carica("revisore_scheda.js", { prepara: sala, risposte: { "/api/revisioni": [] } });
  g.document.querySelectorAll("[data-filter]")[1].click();
  await pausa();
  assert.match(g.document.getElementById("revisore-room").textContent, /Nessuna revisione/);
  const h = carica("revisore_scheda.js", { prepara: sala, risposte: { "/api/revisioni": new Error("giù") } });
  h.document.querySelectorAll("[data-filter]")[1].click();
  await pausa();
  carica("revisore_scheda.js");
});

class FinteFonte {
  constructor(url) { this.url = url; this.ascoltatori = {}; FinteFonte.tutte.push(this); }
  addEventListener(t, f) { (this.ascoltatori[t] = this.ascoltatori[t] || []).push(f); }
  close() { this.chiusa = true; }
}
FinteFonte.tutte = [];

function ambiente(risposta = { ok: true }) {
  const stati = [];
  const timer = [];
  FinteFonte.tutte = [];
  return { stati, timer, env: { EventSource: FinteFonte, fetch: async () => { if (risposta instanceof Error) throw risposta; return risposta; },
    mostra: (v) => stati.push(v), setInterval: (f) => { timer.push(f); return timer.length; }, clearInterval: () => { timer.cleared = true; } } };
}

test("riconnetti: apre il flusso, rilancia gli eventi e segnala i cadute", async () => {
  const { crea, RISERVA_MS } = modulo("riconnetti.js");
  assert.strictEqual(RISERVA_MS, 4000);
  const { env, stati, timer } = ambiente();
  const c = crea(env);
  c.riparti();  // senza indirizzo non fa nulla
  const visti = [];
  c.addEventListener("state", (e) => visti.push(e));
  c.apri("/api/events");
  c.addEventListener("state", () => {});
  c.addEventListener("altro", () => {});
  let aperto = 0, errore = 0;
  c.onopen = () => { aperto++; };
  c.onerror = () => { errore++; };
  const fonte = FinteFonte.tutte[0];
  fonte.ascoltatori.state[0]({ x: 1 });
  assert.strictEqual(visti.length, 1);
  fonte.onerror();
  assert.ok(c.interrotto());
  fonte.onerror();
  assert.strictEqual(timer.length, 1);
  await timer[0]();
  assert.deepStrictEqual(stati.slice(-1), [true]);
  fonte.onopen();
  assert.ok(!c.interrotto());
  assert.strictEqual(aperto + errore, 3);
  c.riparti();
  assert.strictEqual(FinteFonte.tutte.length, 2);
  assert.ok(FinteFonte.tutte[0].chiusa);
  c.close();
  c.close();
});

test("riconnetti: senza gestori e con riserva che fallisce", async () => {
  for (const risposta of [{ ok: false }, new Error("giù")]) {
    const { env, stati, timer } = ambiente(risposta);
    const { crea } = modulo("riconnetti.js");
    const c = crea(env);
    c.apri("/api/events");
    FinteFonte.tutte[0].onerror();
    await timer[0]();
    assert.strictEqual(stati[stati.length - 1], false);
    FinteFonte.tutte[0].onopen();
  }
});

test("riconnetti: nel browser sostituisce EventSource solo per /api/events", () => {
  const prepara = (d) => { con(d, "span", "dot"); con(d, "span", "conn"); };
  const f = browser({ prepara, extra: { EventSource: FinteFonte } });
  esegui(f, "riconnetti.js");
  const altra = new f.EventSource("/altro");
  assert.strictEqual(altra.url, "/altro");
  const nostra = new f.EventSource("/api/events");
  FinteFonte.tutte[FinteFonte.tutte.length - 1].onopen();
  assert.strictEqual(f.document.getElementById("conn").textContent, "in diretta");
  assert.strictEqual(f.document.getElementById("dot").className, "dot on");
  FinteFonte.tutte[FinteFonte.tutte.length - 1].onerror();
  assert.match(f.document.getElementById("conn").textContent, /scollegato/);
  f.document.dispatchEvent(new Evento("visibilitychange"));
  f.dispatchEvent(new Evento("pageshow"));
  f.document.visibilityState = "hidden";
  f.document.dispatchEvent(new Evento("visibilitychange"));
  assert.ok(nostra);
  const g = browser({ extra: { EventSource: FinteFonte } });
  esegui(g, "riconnetti.js");
  g.document.dispatchEvent(new Evento("visibilitychange"));
  new g.EventSource("/api/events");  // senza pallino né testo
  FinteFonte.tutte[FinteFonte.tutte.length - 1].onopen();
});

test("riconnetti: senza EventSource o documento non fa nulla", () => {
  assert.doesNotThrow(() => esegui(browser({ extra: { EventSource: undefined } }), "riconnetti.js"));
  assert.doesNotThrow(() => esegui(browser({ extra: { document: undefined } }), "riconnetti.js"));
});
