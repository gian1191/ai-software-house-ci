"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica, modulo, pausa, con } = require("./carica");

test("sala_pagine: filtri, limite, pagine e scelta", () => {
  const m = modulo("sala_pagine.js");
  const adesso = new Date(2026, 5, 10, 15, 0, 0).getTime() / 1000;
  const lista = [{ last: adesso - 60 }, { last: adesso - 2000 }, { last: adesso - 5 * 86400 }];
  assert.strictEqual(m.filtraPeriodo(lista, undefined, adesso).length, 3);
  assert.strictEqual(m.filtraPeriodo(lista, { periodo: "900" }, adesso).length, 1);
  assert.strictEqual(m.filtraPeriodo(lista, { periodo: "oggi" }, adesso).length, 2);
  const giorno = new Date(adesso * 1000); const iso = `${giorno.getFullYear()}-${String(giorno.getMonth() + 1).padStart(2, "0")}-${String(giorno.getDate()).padStart(2, "0")}`;
  assert.strictEqual(m.filtraPeriodo(lista, { data: iso }, adesso).length, 2);
  assert.strictEqual(m.filtraPeriodo(lista, { data: "boh" }, adesso).length, 3);
  assert.strictEqual(m.limita([1, 2, 3], 2).length, 2);
  assert.strictEqual(m.limita([1, 2, 3], "x").length, 3);
  const p = m.pagina(Array.from({ length: 30 }, (_, i) => i), 99);
  assert.strictEqual(p.numero, 3);
  assert.strictEqual(m.pagina([], "x").numero, 1);
  assert.strictEqual(m.scegli({ periodo: "1", data: "" }, "data", "2026-01-01").periodo, "");
  assert.strictEqual(m.scegli({ periodo: "1", data: "d" }, "periodo", "").data, "d");
  assert.strictEqual(m.scegli({ periodo: "", data: "d" }, "periodo", "900").data, "");
});

test("sala_pagine: nel browser filtra, azzera e cambia pagina", () => {
  const prepara = (d) => { const b = d.createElement("div"); b.className = "room-bar"; const sopra = d.createElement("div"); d.body.append(sopra); sopra.append(b); };
  let ridisegni = 0;
  const f = carica("sala_pagine.js", { prepara, extra: { renderRoom: () => { ridisegni++; } } });
  const gruppo = f.document.querySelector(".sala-filtri");
  const [, periodo, giorno, azzera, pagine] = gruppo.children;
  const adesso = Date.now() / 1000;
  const lista = Array.from({ length: 30 }, (_, i) => ({ last: adesso - i }));
  assert.strictEqual(f.SalaPagine.applica(lista).length, 12);
  const [indietro, numero, avanti] = pagine.children;
  assert.match(numero.textContent, /Pagina 1 di 3 · 30/);
  assert.ok(indietro.disabled && !avanti.disabled && !pagine.hidden);
  avanti.click(); avanti.click(); avanti.click();
  assert.strictEqual(f.SalaPagine.applica(lista).length, 6);
  indietro.click();
  periodo.value = "900"; periodo.dispatchEvent(new f.Evento("change"));
  assert.ok(giorno.hidden && !azzera.hidden);
  giorno.value = "2026-01-01"; giorno.dispatchEvent(new f.Evento("change"));
  assert.ok(periodo.hidden);
  azzera.click();
  assert.ok(azzera.hidden && !periodo.hidden && !giorno.hidden);
  assert.ok(ridisegni >= 5);
  assert.strictEqual(f.SalaPagine.applica([]).length, 0);
  assert.ok(pagine.hidden);
  carica("sala_pagine.js", { prepara, extra: { renderRoom: undefined } }).document.querySelector(".sala-filtri").children[4].children[2].click();
  carica("sala_pagine.js");
});

const notifiche = { da_leggere: 2, elenco: [{ id: 1, titolo: "T", testo: "x", quando: "ora", letta: false }, { id: 2, letta: true }] };
const barra = (d) => { const b = d.createElement("header"); b.className = "bar"; d.body.append(b); };

test("campanella: numero, pannello, segna lette", async () => {
  const f = carica("campanella.js", { prepara: barra, risposte: { "/api/notifiche": notifiche, "/api/notifiche/letta": { da_leggere: 1, elenco: [] }, "/api/notifiche/tutte": { da_leggere: 0 } } });
  await pausa();
  const campanella = f.document.getElementById("campanella");
  assert.strictEqual(f.document.getElementById("campanella-numero").textContent, "2");
  const pannello = f.document.getElementById("campanella-pannello");
  assert.ok(pannello.hidden);
  campanella.click();
  assert.ok(!pannello.hidden);
  pannello.children[1].click();
  await pausa();
  assert.strictEqual(f.document.getElementById("campanella-numero").textContent, "1");
  pannello.children[0].click();
  await pausa();
  assert.strictEqual(f.document.getElementById("campanella-numero").textContent, "");
  f.intervalli[0].f();
  await pausa();
});

test("campanella: dati strani, rete giù, senza barra", async () => {
  for (const risposta of [{ __ko: true }, new Error("giù"), { da_leggere: "x" }]) {
    const f = carica("campanella.js", { prepara: barra, risposte: { "/api/notifiche": risposta, "/api/notifiche/tutte": risposta } });
    await pausa();
    f.document.getElementById("campanella-pannello").children[0]?.click?.();
  }
  const g = carica("campanella.js", { prepara: barra, risposte: { "/api/notifiche": notifiche, "/api/notifiche/tutte": new Error("giù") } });
  await pausa();
  g.document.getElementById("campanella-pannello").children[0].click();
  await pausa();
  const h = carica("campanella.js", { prepara: barra, risposte: { "/api/notifiche": { da_leggere: 1 }, "/api/notifiche/tutte": { __ko: true } } });
  await pausa();
  h.document.getElementById("campanella-pannello").children[0].click();
  await pausa();
  assert.strictEqual(g.document.getElementById("campanella-numero").textContent, "2");
  assert.strictEqual(h.document.getElementById("campanella-numero").textContent, "1");
  assert.doesNotThrow(() => carica("campanella.js"));
});

test("rilancia_pulsante: funzioni pure", async () => {
  const m = modulo("rilancia_pulsante.js");
  assert.ok(m.puoRilanciare("ferma?") && !m.puoRilanciare("approvata") && !m.puoRilanciare(undefined));
  assert.match(m.domanda("s"), /«s»/);
  assert.match(m.domandaTutte(1), /1 sessione ferma/);
  assert.match(m.domandaTutte(3), /3 sessioni ferme/);
  const s = [{ session: "a", status: "errore", last: 1 }, { session: "b", status: "non approvata", last: 5 }, { session: "c", status: "ok", last: 9 }];
  assert.deepStrictEqual(Array.from(m.daRilanciare(s, ["a"])).map((x) => x.session), ["b"]);
  assert.strictEqual(m.daRilanciare(s).length, 2);
  assert.strictEqual(m.recenti([{ last: 100 }, { last: 0 }], 1, 3700).length, 1);
  assert.strictEqual(m.recenti([{ last: 100 }], "x", 100).length, 1);
  assert.ok(m.casaLibera([{ status: "x" }]) && !m.casaLibera([{ status: "in corso" }]));
  assert.deepStrictEqual({ ...await m.invia("s", async () => ({ json: async () => ({ ok: 1, testo: "t" }) })) }, { ok: true, testo: "t" });
  assert.strictEqual((await m.invia("s", async () => { throw new Error("x"); })).ok, false);
  assert.strictEqual((await m.invia("s", async () => ({ json: async () => ({}) }))).testo, "");
});

function rilancia(d) {
  const riga = d.createElement("div"); riga.className = "session"; d.body.append(riga);
  const sopra = d.createElement("div"); d.body.append(sopra);
  const b = d.createElement("div"); b.className = "room-bar"; sopra.append(b);
  con(d, "span", "session").textContent = " s1 ";
  const st = con(d, "span", "status"); st.textContent = "errore";
}
const sessioni = [{ session: "a", status: "errore", last: Date.now() / 1000 }, { session: "b", status: "non approvata", last: Date.now() / 1000 - 10 }];

test("rilancia_pulsante: pulsante singolo e «tutte»", async () => {
  let chiamate = 0;
  const risposte = { "/api/sessions": () => (chiamate++ < 4 ? sessioni : []), "/api/rilancia": { ok: true, testo: "ok" } };
  const f = carica("rilancia_pulsante.js", { prepara: rilancia, risposte });
  await pausa();
  const uno = f.document.querySelector(".session").children[0];
  const gruppo = f.document.querySelector(".sala-filtri");
  const [, periodo, tutte] = gruppo.children;
  assert.ok(!uno.hidden);
  assert.match(tutte.textContent, /Rilancia tutte \(2\)/);
  uno.click();
  await pausa();
  assert.strictEqual(f.document.getElementById("rilancia-testo").textContent, "ok");
  f.timer[0].f();
  periodo.dispatchEvent(new f.Evento("change"));
  tutte.click();
  for (let i = 0; i < 20; i++) await pausa();
  while (f.timer.length) { const t = f.timer.shift(); t.f(); await pausa(); await pausa(); }
  for (let i = 0; i < 10; i++) await pausa();
  f.intervalli[0].f();
  await pausa();
});

test("rilancia_pulsante: attese, rifiuti, nulla da rilanciare, rete giù", async () => {
  let giri = 0;
  const risposte = { "/api/sessions": () => (giri++ < 6 ? [{ session: "a", status: giri < 6 ? "in corso" : "errore", last: Date.now() / 1000 }] : []), "/api/rilancia": { ok: true, testo: "t" } };
  let f = carica("rilancia_pulsante.js", { prepara: rilancia, risposte });
  await pausa();
  f.document.querySelector(".sala-filtri").children[2].click();
  await pausa();
  f = carica("rilancia_pulsante.js", { prepara: rilancia, risposte: { "/api/sessions": [{ session: "a", status: "errore", last: Date.now() / 1000 }, { session: "z", status: "in corso", last: Date.now() / 1000 }], "/api/rilancia": { ok: true, testo: "t" } } });
  await pausa();
  const tutte = f.document.querySelector(".sala-filtri").children[2];
  tutte.click();
  await pausa(); await pausa(); await pausa();
  for (let i = 0; i < 3; i++) { f.timer.splice(0).forEach((t) => t.f()); await pausa(); await pausa(); }
  f = carica("rilancia_pulsante.js", { prepara: rilancia, extra: { confirm: () => false }, risposte: { "/api/sessions": sessioni } });
  await pausa();
  f.document.querySelector(".session").children[0].click();
  f.document.querySelector(".sala-filtri").children[2].click();
  await pausa();
  f = carica("rilancia_pulsante.js", { prepara: rilancia, risposte: { "/api/sessions": [] } });
  await pausa();
  f.document.querySelector(".sala-filtri").children[2].click();
  await pausa();
  carica("rilancia_pulsante.js", { prepara: rilancia, risposte: { "/api/sessions": new Error("giù") } });
  await pausa();
  const g = carica("rilancia_pulsante.js", { prepara: (d) => { rilancia(d); d.getElementById("status").textContent = "approvata"; }, risposte: { "/api/sessions": [] } });
  await pausa();
  assert.ok(g.document.querySelector(".session").children[0].hidden);
  carica("rilancia_pulsante.js");
});
