"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica, modulo, pausa, con, Evento } = require("./carica");

const ora = new Date().toISOString();
const dati = { pr_aperte: [{ numero: 1, titolo: "A", url: "https://x", data: ora }, { numero: 2, titolo: "B" }], al_lavoro: 1 };

test("app_pr_aperte: elenco, ritorno ai vuoti e errori", async () => {
  const prepara = (d) => { const h = d.createElement("header"); h.className = "bar"; d.body.append(h); };
  const f = carica("app_pr_aperte.js", { prepara, risposte: { "/api/pr-aperte": dati } });
  await pausa();
  const sezione = f.document.getElementById("pr-aperte");
  assert.match(sezione.textContent, /2 aperte su GitHub, 1 al lavoro adesso/);
  assert.match(sezione.textContent, /#1 · A/);
  f.intervalli[0].f();
  await pausa();
  f.PrAperte.stop();
  f.PrAperte.stop();
  f.PrAperte.start();
  await pausa();
  const g = carica("app_pr_aperte.js", { risposte: { "/api/pr-aperte": { pr_aperte: [{ numero: 3, titolo: "C", data: "2026-01-01 10:00:00" }, { numero: 4, titolo: "D", data: "boh" }, { numero: 5, titolo: "E", data: new Date(Date.now() - 3 * 60000).toISOString() }, { numero: 6, titolo: "F", data: new Date(Date.now() - 5 * 3600000).toISOString() }] } } });
  await pausa();
  assert.match(g.document.getElementById("pr-aperte").textContent, /4 aperte su GitHub/);
  assert.doesNotMatch(g.document.getElementById("pr-aperte").textContent, /al lavoro/);
  carica("app_pr_aperte.js", { risposte: { "/api/pr-aperte": { __ko: true } } });
  const vuoto = carica("app_pr_aperte.js", { risposte: { "/api/pr-aperte": { pr_aperte: [] } } });
  await pausa();
  assert.match(vuoto.document.getElementById("pr-aperte").textContent, /Nessuna richiesta/);
  for (const r of [{ __ko: true }, new Error("giù")]) {
    const e = carica("app_pr_aperte.js", { prepara: (d) => { const s = d.createElement("div"); s.className = "room-panel"; const b = d.createElement("div"); b.className = "room-bar"; s.append(b); d.body.append(s); }, risposte: { "/api/pr-aperte": r } });
    await pausa();
    assert.match(e.document.getElementById("pr-aperte").textContent, /non disponibile/);
    e.intervalli[0].f();
    await pausa();
  }
  const l = carica("app_pr_aperte.js", { prepara: (d) => { d.readyState = "loading"; }, risposte: { "/api/pr-aperte": dati } });
  l.document.dispatchEvent(new Evento("DOMContentLoaded"));
  await pausa();
});

test("fila_casa: frasi, ordine e messaggi come modulo", () => {
  const m = modulo("fila_casa.js");
  assert.strictEqual(m.esito("non approvato"), "Finito, da rifare");
  assert.match(m.esito("approvato"), /Revisore/);
  assert.match(m.esito("servizi non pronti"), /non pronti/);
  assert.strictEqual(m.esito("non serve più"), "Non serve più");
  assert.strictEqual(m.esito(null), "Esito non registrato");
  assert.match(m.frase({ stato: "in corso" }), /lavorando/);
  assert.strictEqual(m.frase({ stato: "boh" }), "boh");
  assert.strictEqual(m.frase({ stato: "finito", dettaglio: "approvato" }), "Finito, approvato dal Revisore");
  const lista = [{ stato: "finito", n: 1 }, { stato: "finito", n: 2 }, { stato: "in coda" }, { stato: "in corso" }, { stato: "in attesa" }];
  assert.deepStrictEqual(Array.from(m.ordina(lista, 1)).map((v) => v.stato), ["in corso", "in attesa", "in coda", "finito"]);
  assert.strictEqual(m.ordina(lista)[3].n, 2);
  assert.strictEqual(m.frase({ stato: "fermo", motivo: "Manca il file" }), "Fermo. Manca il file");
  assert.strictEqual(m.frase({ stato: "fermo" }), "Fermo.");
  assert.match(m.frase({ stato: "da riprovare" }), /Da riprovare/);
  const mista = [{ stato: "fermo" }, { stato: "da riprovare" }, { stato: "in coda" }];
  assert.deepStrictEqual(Array.from(m.ordina(mista)).map((v) => v.stato), ["da riprovare", "in coda", "fermo"]);
  assert.match(m.messaggioFila(0, true), /vuota/);
  assert.match(m.messaggioFila(2, false), /riprovo/);
  assert.strictEqual(m.messaggioFila(0, false), "");
});

const sala = (aperta) => (d) => {
  const p = d.createElement("div"); p.className = "room-panel"; d.body.append(p);
  const tiles = con(d, "div", "tiles"); const auto = d.createElement("span"); auto.className = "auto"; d.body.append(auto);
  for (const filtro of ["all", "fila"]) { const b = d.createElement("button"); b.setAttribute("data-filter", filtro); b.dataset.filter = filtro; if (aperta && filtro === "fila") b.setAttribute("aria-pressed", "true"); d.body.append(b); }
  return tiles;
};
const voci = [{ stato: "in corso", nome: "a", descrizione: "d" }, { stato: "in coda", nome: "b", ordine: "b/1.txt" }, { stato: "in attesa", nome: "c" }, { stato: "finito", nome: "e", dettaglio: "approvato" }];

test("fila_casa: si apre, disegna e «Passa per primo»", async () => {
  const f = carica("fila_casa.js", { prepara: sala(false), risposte: { "/api/fila": voci, "/api/fila/in-testa": { testo: "fatto" } } });
  f.document.querySelectorAll("[data-filter]")[1].click();
  await pausa();
  const stanza = f.document.getElementById("fila-room");
  assert.strictEqual(stanza.hidden, false);
  assert.strictEqual(f.document.getElementById("tiles").style.display, "none");
  const pulsanti = stanza.querySelectorAll("button");
  assert.strictEqual(pulsanti.length, 1);
  pulsanti[0].click();
  await pausa();
  assert.ok(f.chiamate.some((c) => c.url === "/api/fila/in-testa" && JSON.parse(c.opzioni.body).ordine === "b/1.txt"));
  f.document.querySelectorAll("[data-filter]")[0].click();
  assert.strictEqual(f.document.getElementById("tiles").style.display, "");
  f.intervalli[0].f();
  await pausa();
});

test("fila_casa: rifiuto, rete giù, errori ripetuti, già aperta", async () => {
  let f = carica("fila_casa.js", { prepara: sala(true), extra: { confirm: () => false }, risposte: { "/api/fila": voci } });
  await pausa();
  f.document.getElementById("fila-room").querySelector("button").click();
  await pausa();
  f = carica("fila_casa.js", { prepara: sala(true), risposte: { "/api/fila": voci, "/api/fila/in-testa": new Error("giù") } });
  await pausa();
  f.document.getElementById("fila-room").querySelector("button").click();
  await pausa();
  assert.ok(f.chiamate.some((c) => c.url === "/api/fila/in-testa"));
  for (const r of [{ __ko: true }, { x: 1 }, new Error("giù")]) {
    const g = carica("fila_casa.js", { prepara: sala(true), risposte: { "/api/fila": r } });
    let errori = 0;
    g.addEventListener("error", () => { errori++; });
    await pausa();
    for (let i = 0; i < 3; i++) { g.intervalli[0].f(); await pausa(); }
    assert.ok(errori >= 1);
    assert.match(g.document.getElementById("fila-room").children[0].textContent, /riprovo/);
  }
  const v = carica("fila_casa.js", { prepara: sala(true), risposte: { "/api/fila": [] } });
  await pausa();
  assert.match(v.document.getElementById("fila-room").children[0].textContent, /vuota/);
  const abort = new Error("stop"); abort.name = "AbortError";
  const h = carica("fila_casa.js", { prepara: sala(true), risposte: { "/api/fila": abort } });
  await pausa();
  h.timer.forEach((t) => t.f());
  carica("fila_casa.js");
  const doppio = carica("fila_casa.js", { prepara: sala(false), risposte: { "/api/fila": voci } });
  doppio.document.querySelectorAll("[data-filter]")[1].click();
  doppio.document.querySelectorAll("[data-filter]")[1].click();
  await pausa();
});
