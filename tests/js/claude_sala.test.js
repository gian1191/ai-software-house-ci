"use strict";
const test = require("node:test");
const assert = require("node:assert");
const { carica, modulo, pausa, con } = require("./carica");

test("claude_sala: filtra, tempo, cosa fa, richieste", () => {
  const m = modulo("claude_sala.js");
  const l = [{ stato: "ferma", secondi: 5, cartella: "z" }, { stato: "lavora", secondi: 100, cartella: "p", titolo: "Mio titolo", richiesta: "ciao", strumento: "Bash" }, { stato: "attesa", secondi: 1, cartella: "q" }, { stato: "boh", secondi: 2, cartella: "q" }];
  assert.deepStrictEqual(Array.from(m.filtra(l)).map((s) => s.cartella), ["p", "q", "z", "q"]);
  assert.strictEqual(m.filtra(l, { stato: "lavora" }).length, 1);
  assert.strictEqual(m.filtra(l, { periodo: "10" }).length, 3);
  assert.strictEqual(m.filtra(l, { testo: " MIO " }).length, 1);
  assert.strictEqual(m.filtra(null).length, 0);
  assert.strictEqual(m.quantoFa(5), "adesso");
  assert.strictEqual(m.quantoFa("x"), "adesso");
  assert.strictEqual(m.quantoFa(120), "2 min fa");
  assert.strictEqual(m.quantoFa(3600), "1 ora fa");
  assert.strictEqual(m.quantoFa(7300), "2 ore fa");
  const casi = [["", true, /risposta/], ["", false, /attesa di una richiesta/], ["Bash: ls", 0, /comando/], ["Read", 0, /leggendo/], ["Edit", 0, /modificando/],
    ["Grep", 0, /cercando nei file/], ["WebSearch", 0, /web/], ["Agent", 0, /aiutante/], ["Monitor", 0, /aspettando/], ["Artifact", 0, /documento/],
    ["mcp__hearthbot__x", 0, /Titolare/], ["mcp__Claude_Browser__x", 0, /browser/], ["Altro", 0, /uno strumento/]];
  for (const [s, r, atteso] of casi) assert.match(m.cosaFa(s, r), atteso, s);
  assert.match(m.ultimaRichiesta(""), /Nessuna/);
  assert.match(m.ultimaRichiesta("the note below"), /automatico/);
  assert.strictEqual(m.ultimaRichiesta("x".repeat(200)).length, 140);
  assert.strictEqual(m.ultimaRichiesta("breve"), "breve");
  assert.ok(m.comprensibile("il lavoro che non finisce"));
  assert.ok(!m.comprensibile("") && !m.comprensibile("<task>") && !m.comprensibile("abc12345678") && !m.comprensibile("the and for that this"));
  assert.strictEqual(m.titoloScheda({ titolo: "Fai il lavoro per me", strumento: "Bash" }), "Fai il lavoro per me");
  assert.match(m.titoloScheda({ titolo: "toolu_x", strumento: "Bash" }), /comando/);
  assert.strictEqual(m.richiestaChiara("toolu_x"), "");
  assert.strictEqual(m.richiestaChiara("il testo che vedo"), "il testo che vedo");
});

const sale = [
  { stato: "lavora", secondi: 10, cartella: "p", titolo: "Il lavoro che faccio", richiesta: "il testo chiaro", strumento: "Bash" },
  { stato: "attesa", secondi: 20, cartella: "q", titolo: "toolu_xx", richiesta: "toolu_y" },
  { stato: "x", secondi: 30, cartella: "r" },
];
const pub = {
  lock: { tema: "t", da: "d" }, coda: [{ in_corso: true, tema: "a", commit: 2, modifiche: 1 }, { tema: "b", commit: 1 }],
  pr_aperte: [{ numero: 1, da: "me", verso: "sviluppo", titolo: "T", motivo: "m", bozza: true }, { numero: 2, titolo: "U" }],
  commit: [{ titolo: "c", autore: "a", quando: "ieri" }, { titolo: "d", autore: "b" }],
};
const sala = (aperta) => (d) => {
  con(d, "div", "claude-room");
  const p = d.createElement("div"); p.className = "room-panel"; d.body.append(p);
  const b = d.createElement("button"); b.setAttribute("data-filter", "claude"); b.dataset.filter = "claude"; if (aperta) b.setAttribute("aria-pressed", "true"); d.body.append(b);
  const a = d.createElement("button"); a.setAttribute("data-filter", "all"); a.dataset.filter = "all"; d.body.append(a);
};

test("claude_sala: disegna schede, pubblicazione e filtri", async () => {
  const f = carica("claude_sala.js", { prepara: sala(false), extra: { Traduttore: { tr: (t) => t } }, risposte: { "/api/claude": sale, "/api/pubblicazione": pub } });
  const stanza = f.document.getElementById("claude-room");
  const [bClaude, bTutti] = f.document.querySelectorAll("[data-filter]");
  f.intervalli[0].f();  // chiusa: niente
  bClaude.click();
  await pausa();
  assert.strictEqual(stanza.hidden, false);
  assert.match(stanza.textContent, /Il lavoro che faccio/);
  assert.match(stanza.textContent, /Sta sta pubblicando|Sta pubblicando: t \(da d\)/);
  assert.match(stanza.textContent, /a: 2 commit da pubblicare, 1 file non committati/);
  assert.match(stanza.textContent, /PR 1 \(me\) → sviluppo: T — m/);
  assert.match(stanza.textContent, /c \(a\)/);
  const [scelta, periodo, cerca] = stanza.querySelector(".claude-bar").children;
  scelta.value = "lavora"; scelta.dispatchEvent(new f.Evento("change"));
  assert.strictEqual(stanza.querySelectorAll(".tile").length, 1);
  scelta.value = ""; periodo.value = "15"; periodo.dispatchEvent(new f.Evento("change"));
  cerca.value = "zzz"; cerca.dispatchEvent(new f.Evento("input"));
  assert.strictEqual(stanza.querySelectorAll(".tile").length, 0);
  bClaude.click();
  bTutti.click();
  assert.strictEqual(stanza.hidden, true);
  bClaude.click();
  f.intervalli[0].f();
  await pausa();
});

test("claude_sala: senza lucchetto né coda, già aperta, errori e ripresa", async () => {
  const f = carica("claude_sala.js", { prepara: sala(true), risposte: { "/api/claude": sale, "/api/pubblicazione": { coda: [] } } });
  await pausa();
  assert.match(f.document.getElementById("claude-room").textContent, /Nessuno sta pubblicando/);
  for (const r of [{ __ko: true }, { x: 1 }, new Error("giù")]) {
    const g = carica("claude_sala.js", { prepara: sala(true), risposte: { "/api/claude": r, "/api/pubblicazione": new Error("no") } });
    let errori = 0;
    g.addEventListener("error", () => { errori++; });
    await pausa();
    g.intervalli[0].f();
    await pausa();
    assert.ok(errori >= 1);
    assert.match(g.document.getElementById("claude-room").textContent, /Non riesco a caricare/);
  }
  let chiamata = 0;
  const h = carica("claude_sala.js", { prepara: sala(true), risposte: { "/api/claude": () => (chiamata++ === 0 ? { __ko: true } : sale), "/api/pubblicazione": pub } });
  await pausa();
  h.intervalli[0].f();
  await pausa();
  assert.strictEqual(h.document.querySelector(".claude-status").hidden, true);
  h.intervalli[0].f(); h.intervalli[0].f();
  await pausa();
  carica("claude_sala.js");
  carica("claude_sala.js", { prepara: (d) => con(d, "div", "claude-room") });
});

test("claude_sala: se il server sbaglia non scrive «Nessuno sta pubblicando»", async () => {
  // la risposta vera del server quando una rotta sbaglia (U07): stato 500 e questo corpo
  const sbaglia = { __ko: true, error: "errore del server", rotta: "/api/pubblicazione" };
  // primo caricamento con il server che risponde errore: il punto resta vuoto
  const f = carica("claude_sala.js", { prepara: sala(true), risposte: { "/api/claude": sale, "/api/pubblicazione": sbaglia } });
  await pausa();
  const stanza = f.document.getElementById("claude-room");
  assert.match(stanza.textContent, /Pubblicazione in main/);
  assert.doesNotMatch(stanza.textContent, /Nessuno sta pubblicando/);
  // il server sbaglia dopo una lettura riuscita: resta scritto chi pubblicava, non «Nessuno»
  let giro = 0;
  const g = carica("claude_sala.js", { prepara: sala(true), risposte: { "/api/claude": sale, "/api/pubblicazione": () => (giro++ === 0 ? pub : sbaglia) } });
  await pausa();
  g.intervalli[0].f();
  await pausa();
  assert.strictEqual(giro, 2);
  const testo = g.document.getElementById("claude-room").textContent;
  assert.match(testo, /Sta pubblicando: t \(da d\)/);
  assert.doesNotMatch(testo, /Nessuno sta pubblicando/);
});
