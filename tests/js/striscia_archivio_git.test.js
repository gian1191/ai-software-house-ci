"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica, pausa, browser, esegui, con } = require("./carica");

test("claude_striscia: riassunto come modulo", () => {
  const m = { exports: {} };
  esegui(browser({ extra: { module: m } }), "claude_striscia.js");
  const { riassunto } = m.exports;
  assert.match(riassunto(null), /Nessuna/);
  assert.match(riassunto([]), /Nessuna/);
  assert.match(riassunto([null, { stato: "x" }]), /Nessuna/);
  assert.strictEqual(riassunto([{ stato: "lavora" }, { stato: "lavora" }, { stato: "attesa" }]), "Claude: 2 al lavoro, 1 in attesa.");
  assert.strictEqual(riassunto([{ stato: "attesa" }]), "Claude: 1 in attesa.");
});

test("claude_striscia: nel browser si aggiorna e tollera gli errori", async () => {
  const prepara = (d) => { const p = d.createElement("div"); p.className = "room-panel"; d.body.append(p); };
  const f = carica("claude_striscia.js", { prepara, risposte: { "/api/claude": [{ stato: "lavora" }] } });
  await pausa();
  assert.strictEqual(f.document.getElementById("claude-striscia").textContent, "Claude: 1 al lavoro.");
  f.intervalli[0].f();
  await pausa();
  const g = carica("claude_striscia.js", { prepara, risposte: { "/api/claude": new Error("giù") } });
  await pausa();
  assert.strictEqual(g.document.getElementById("claude-striscia").textContent, "");
  carica("claude_striscia.js");  // senza pannello non fa nulla
});

test("app_archivio: disegna l'elenco e riprova se fallisce", async () => {
  const righe = [{ ordine: "a.txt", destino: "archivio", perche: "vecchio" }];
  const f = carica("app_archivio.js", { risposte: { "/api/archivio": righe } });
  await pausa();
  const box = f.document.getElementById("archivio-lavori");
  assert.match(box.textContent, /Archivio \(1\)a.txt: archivio \(vecchio\)/);
  f.intervalli[0].f();
  await pausa();
  const g = carica("app_archivio.js", { prepara: (d) => con(d, "main", "m"), risposte: { "/api/archivio": { __ko: true } } });
  await pausa();
  assert.strictEqual(g.document.getElementById("archivio-lavori"), null);
  carica("app_archivio.js", { risposte: { "/api/archivio": new Error("giù") } });
});

test("git.js: disegna pull request, chiuse ed esecuzioni", async () => {
  const dati = {
    aperte: [{ numero: 1, titolo: "A", bozza: true, ci: "verde", sonar: "rosso", url: "https://x/1" }, { numero: 2, titolo: "B", ci: "in corso", sonar: "nessuno", url: "http://no" }],
    chiuse: [{ unita: true, numero: 3, titolo: "C" }, { unita: false, numero: 4, titolo: "D" }],
    esecuzioni: [{ esito: "ok", nome: "n", ramo: "r" }, { stato: "s", nome: "n", ramo: "r" }, { nome: "n", ramo: "r" }],
    repo: "r/r", aggiornato: 0,
  };
  const prepara = (d) => ["n-aperte", "aperte", "chiuse", "esecuzioni", "stato", "dot"].forEach((id) => con(d, id === "aperte" || id === "chiuse" || id === "esecuzioni" ? "ul" : "span", id));
  const f = carica("git.js", { prepara, risposte: { "/api/git": dati } });
  await pausa();
  assert.strictEqual(f.document.getElementById("n-aperte").textContent, "(2)");
  assert.match(f.document.getElementById("aperte").textContent, /#1 A \[bozza\] · prove 🟢 verde · Sonar 🔴 rosso/);
  assert.match(f.document.getElementById("chiuse").textContent, /✅ unita #3 C✖ chiusa #4 D/);
  assert.match(f.document.getElementById("esecuzioni").textContent, /ok · n · r\ns|ok · n · rs · n · r\? · n · r/);
  assert.strictEqual(f.document.getElementById("dot").className, "dot ok");
  f.intervalli[0].f();
  const vuoto = { aperte: [], chiuse: [], esecuzioni: [], aggiornato: 0 };
  const g = carica("git.js", { prepara, risposte: { "/api/git": vuoto } });
  await pausa();
  assert.match(g.document.getElementById("aperte").textContent, /Niente da mostrare/);
  assert.match(g.document.getElementById("stato").textContent, /repository non trovato/);
  const h = carica("git.js", { prepara, risposte: { "/api/git": new Error("giù") } });
  await pausa();
  assert.match(h.document.getElementById("stato").textContent, /non riesco/);
});

// La risposta vera del server quando una rotta sbaglia (U07): stato 500 e questo corpo.
const serverSbaglia = (rotta) => ({ __ko: true, error: "errore del server", rotta });

test("claude_striscia: se il server sbaglia non scrive «Nessuna sessione»", async () => {
  const prepara = (d) => { const p = d.createElement("div"); p.className = "room-panel"; d.body.append(p); };
  // primo caricamento con il server che risponde errore: la striscia resta vuota, non dice una cosa falsa
  const f = carica("claude_striscia.js", { prepara, risposte: { "/api/claude": serverSbaglia("/api/claude") } });
  await pausa();
  assert.strictEqual(f.document.getElementById("claude-striscia").textContent, "");
  // una risposta che non è un elenco di sessioni non è un dato: stessa cosa
  const g = carica("claude_striscia.js", { prepara, risposte: { "/api/claude": { altro: 1 } } });
  await pausa();
  assert.strictEqual(g.document.getElementById("claude-striscia").textContent, "");
  // il server sbaglia dopo una lettura riuscita: resta l'ultima frase vera
  let giro = 0;
  const h = carica("claude_striscia.js", { prepara, risposte: { "/api/claude": () => (giro++ === 0 ? [{ stato: "lavora" }] : serverSbaglia("/api/claude")) } });
  await pausa();
  h.intervalli[0].f();
  await pausa();
  assert.strictEqual(giro, 2);
  assert.strictEqual(h.document.getElementById("claude-striscia").textContent, "Claude: 1 al lavoro.");
});
