"use strict";
// Confini della pagina dell'ufficio che nessuna prova guardava (B61, rilievi R2-3.x e R2-4.13):
// ogni errore messo apposta dalla seconda rilettura deve far diventare rossa almeno una di queste prove.
const test = require("node:test");
const assert = require("node:assert");
const vm = require("node:vm");
const { carica, modulo, pausa, con } = require("./carica");

test("sala_pagine: il giorno scelto finisce dopo 86400 secondi esatti", () => {
  const { filtraPeriodo } = modulo("sala_pagine.js");
  const inizio = new Date(2026, 0, 15).getTime() / 1000;
  const lista = [inizio - 1, inizio, inizio + 86399, inizio + 86400, inizio + 88200].map((last) => ({ last }));
  const viste = Array.from(filtraPeriodo(lista, { data: "2026-01-15" })).map((s) => s.last - inizio);
  assert.deepStrictEqual(viste, [0, 86399]);
});

test("riconnetti: quando il flusso si apre, il controllo di riserva si ferma", () => {
  const { crea } = modulo("riconnetti.js");
  const fonti = [];
  class Fonte {
    constructor(url) { this.url = url; fonti.push(this); }
    addEventListener() {}
    close() {}
  }
  const avviati = [];
  const fermati = [];
  const env = {
    EventSource: Fonte, fetch: async () => ({ ok: true }), mostra() {},
    setInterval: () => { avviati.push(avviati.length + 1); return avviati.length; },
    clearInterval: (id) => { fermati.push(id); },
  };
  const c = crea(env);
  c.apri("/api/events");
  fonti[0].onerror();
  assert.deepStrictEqual(avviati, [1]);
  fonti[0].onopen();
  assert.deepStrictEqual(fermati, [1]);
  assert.strictEqual(c.interrotto(), false);
  fonti[0].onerror();
  assert.deepStrictEqual(avviati, [1, 2]);  // il primo controllo è stato fermato davvero: ne parte uno nuovo
});

const IDS = ["versione", "traduttore", "dot", "conn", "room-count", "status-filter", "search", "tiles", "tiles-empty", "project", "session", "status",
  "cycle", "pr", "log-txt", "log-raw", "task", "stats", "avatars", "cards", "shot", "noshot", "shot-info", "qa-screen", "feed", "tab-feed", "tab-orders",
  "tab-files", "tab-claude", "orders", "orders-empty", "files", "files-empty", "claude", "claude-empty", "publish-lock", "publish-queue", "publish-prs",
  "publish-commits"];
const RUOLI = ["pm", "dev", "test", "sonar", "hacker", "iphone", "qa", "planner", "researcher", "skeptic", "synthesizer", "ricercatore"];

class Fonte {
  constructor(url) { this.url = url; this.gestori = {}; }
  addEventListener(t, f) { this.gestori[t] = f; }
  close() {}
}

function pagina(d) {
  for (const id of IDS) con(d, id === "pr" ? "a" : id === "shot" ? "img" : "div", id);
  con(d, "input", "auto").checked = true;
  con(d, "input", "show-llm").checked = true;
  con(d, "div", "map").clientHeight = 100;
  d.getElementById("map").clientWidth = 200;
  for (const r of RUOLI) con(d, "div", `desk-${r}`);
  for (const f of ["active", "all"]) { const b = d.createElement("button"); b.setAttribute("data-filter", f); b.dataset.filter = f; d.body.append(b); }
  for (const t of ["feed", "orders", "files", "claude"]) { const b = d.createElement("button"); b.setAttribute("data-tab", t); b.dataset.tab = t; d.body.append(b); }
}

async function ufficio() {
  const tr = { tr: (t) => t, metti(el, t, p = "") { el.textContent = p + t; }, imposta() {}, acceso: () => true, ridisegna() {} };
  const sessione = { session: "s1", project: "p", task: "t", cycle: 1, status: "in corso", models: {}, llm_calls: 0, prompt_tokens: 0,
    completion_tokens: 0, fallbacks: 0, errors: 0, last: Date.now() / 1000, node: "Developer_Agent", phase: "start" };
  const stato = { session: sessione, sessions: [sessione], events: [], avatars: {}, screenshot: null };
  const f = carica("office.js", { prepara: pagina,
    risposte: { "/api/state": stato, "/api/orders": [], "/api/files": [], "/api/claude": [], "/api/pubblicazione": { coda: [], commit: [] } },
    extra: { Traduttore: tr, EventSource: Fonte, setTimeout: (fn) => { setImmediate(fn); return 1; } } });
  await pausa(); await pausa();
  return f;
}

const val = (f, codice) => vm.runInContext(codice, f);
const dormi = async (n = 12) => { for (let i = 0; i < n; i++) await pausa(); };
const dice = (id) => `handle({id:"${id}", avatar:"dev", node:"Developer_Agent", phase:"say", text:"a"})`;

test("office: lo stesso evento arrivato due volte si mostra una volta sola", async () => {
  const f = await ufficio();
  val(f, `${dice("doppio")}; ${dice("doppio")}; ${dice("altro")}`);
  await dormi();
  assert.strictEqual(val(f, "feedEvents.filter((e) => e.id === 'doppio').length"), 1);
  assert.strictEqual(val(f, "feedEvents.length"), 2);
});

test("office: con sei eventi in fila si cammina ancora, con sette si va di fretta", async () => {
  for (const [quanti, camminaIlPrimo] of [[6, true], [7, false]]) {
    const f = await ufficio();
    assert.strictEqual(val(f, "pending"), 0);
    val(f, "globalThis.camminate = []; show = (ev, walk) => { globalThis.camminate.push(walk); }");
    val(f, Array.from({ length: quanti }, (_, i) => dice(`e${quanti}-${i}`)).join("; "));
    await dormi(30);
    assert.strictEqual(val(f, "camminate.length"), quanti);
    assert.strictEqual(val(f, "camminate[0]"), camminaIlPrimo, `${quanti} eventi in fila`);
  }
});

test("rilancia_scheda: «in corso» e le sessioni riuscite non si rilanciano", () => {
  const { puoRilanciareScheda } = modulo("rilancia_scheda.js");
  for (const stato of ["errore", "non approvata", "interrotta", "interrotta?", " errore "]) assert.ok(puoRilanciareScheda(stato), stato);
  for (const stato of ["in corso", "approvata", "completata", "ferma", "attesa", "", undefined]) assert.ok(!puoRilanciareScheda(stato), String(stato));
});

test("claude_sala: il periodo e la frase «uguale» comprendono il bordo", () => {
  const m = modulo("claude_sala.js");
  const lista = [{ cartella: "a", stato: "lavora", secondi: 10 }, { cartella: "b", stato: "lavora", secondi: 11 }];
  assert.deepStrictEqual(Array.from(m.filtra(lista, { periodo: "10" })).map((s) => s.cartella), ["a"]);
  assert.ok(m.comprensibile("il the"), "una parola italiana e una inglese: pari, si capisce");
  assert.ok(!m.comprensibile("the the il"), "più inglese che italiano: non si capisce");
});

const sala = (aperta) => (d) => {
  const p = d.createElement("div"); p.className = "room-panel"; d.body.append(p);
  con(d, "div", "tiles");
  const auto = d.createElement("span"); auto.className = "auto"; d.body.append(auto);
  for (const filtro of ["all", "fila"]) {
    const b = d.createElement("button"); b.setAttribute("data-filter", filtro); b.dataset.filter = filtro;
    if (aperta && filtro === "fila") b.setAttribute("aria-pressed", "true");
    d.body.append(b);
  }
};

test("fila_casa: l'errore si segnala alla terza volta di fila, non alla prima", async () => {
  const f = carica("fila_casa.js", { prepara: sala(true), risposte: { "/api/fila": { __ko: true } } });
  let errori = 0;
  f.addEventListener("error", () => { errori++; });
  await pausa();  // primo giro, all'apertura: primo errore
  assert.strictEqual(errori, 0, "dopo 1 errore");
  f.intervalli[0].f(); await pausa();
  assert.strictEqual(errori, 0, "dopo 2 errori");
  f.intervalli[0].f(); await pausa();
  assert.strictEqual(errori, 1, "dopo 3 errori");
});

test("git: solo gli indirizzi https diventano collegamenti", async () => {
  const dati = {
    aperte: [{ numero: 1, titolo: "A", ci: "verde", sonar: "verde", url: "https://x/1" }, { numero: 2, titolo: "B", ci: "verde", sonar: "verde", url: "http://no" },
      { numero: 3, titolo: "C", ci: "verde", sonar: "verde", url: "javascript:alert(1)" }],
    chiuse: [], esecuzioni: [], repo: "r/r", aggiornato: 0,
  };
  const prepara = (d) => ["n-aperte", "aperte", "chiuse", "esecuzioni", "stato", "dot"].forEach((id) => con(d, id === "aperte" || id === "chiuse" || id === "esecuzioni" ? "ul" : "span", id));
  const f = carica("git.js", { prepara, risposte: { "/api/git": dati } });
  await pausa();
  const link = f.document.getElementById("aperte").querySelectorAll("a");
  assert.strictEqual(link.length, 3);
  assert.strictEqual(link[0].href, "https://x/1");
  assert.strictEqual(link[0].rel, "noopener noreferrer");
  assert.strictEqual(link[1].href, undefined);
  assert.strictEqual(link[2].href, undefined);
});

test("campanella: un numero «da leggere» scritto come testo non si accetta", async () => {
  const barra = (d) => { const b = d.createElement("header"); b.className = "bar"; d.body.append(b); };
  const f = carica("campanella.js", { prepara: barra, risposte: { "/api/notifiche": { da_leggere: "7", elenco: [{ id: 1, titolo: "T" }] } } });
  await pausa();
  assert.strictEqual(f.document.getElementById("campanella-numero").textContent, "");
  assert.strictEqual(f.document.getElementById("campanella-pannello").children.length, 0);
});

test("app_archivio: con una risposta non riuscita non si disegna niente", async () => {
  const righe = [{ ordine: "a.txt", destino: "archivio", perche: "vecchio" }];
  const rotta = async () => ({ ok: false, status: 500, json: async () => righe });
  const f = carica("app_archivio.js", { prepara: (d) => con(d, "main", "m"), extra: { fetch: rotta } });
  await pausa();
  assert.strictEqual(f.document.getElementById("archivio-lavori"), null);
  const buona = async () => ({ ok: true, status: 200, json: async () => righe });
  const g = carica("app_archivio.js", { prepara: (d) => con(d, "main", "m"), extra: { fetch: buona } });
  await pausa();
  assert.match(g.document.getElementById("archivio-lavori").textContent, /Archivio \(1\)/);
});

test("app_pr_aperte: sessanta minuti esatti sono «1 ore», cinquantanove sono minuti", async () => {
  const adesso = Date.UTC(2026, 11, 8, 12, 0, 0);
  class Fisso extends Date { static now() { return adesso; } }
  const quando = (minuti) => new Date(adesso - minuti * 60000).toISOString();
  const f = carica("app_pr_aperte.js", { extra: { Date: Fisso }, risposte: { "/api/pr-aperte": { pr_aperte: [
    { numero: 1, titolo: "A", data: quando(59) }, { numero: 2, titolo: "B", data: quando(60) }] } } });
  await pausa();
  const tempi = f.document.querySelectorAll("time").map((t) => t.textContent);
  assert.deepStrictEqual(tempi, ["59 minuti fa", "1 ore fa"]);
});
