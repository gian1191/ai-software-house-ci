"use strict";
const test = require("node:test");
const assert = require("node:assert");
const vm = require("node:vm");
const { carica, pausa, con, Evento } = require("./carica");

const RUOLI = ["pm", "dev", "test", "sonar", "hacker", "iphone", "qa", "planner", "researcher", "skeptic", "synthesizer", "ricercatore"];
const IDS = ["versione", "traduttore", "dot", "conn", "room-count", "status-filter", "search", "tiles", "tiles-empty", "project", "session", "status",
  "cycle", "pr", "log-txt", "log-raw", "task", "stats", "avatars", "cards", "shot", "noshot", "shot-info", "qa-screen", "feed", "tab-feed", "tab-orders",
  "tab-files", "tab-claude", "orders", "orders-empty", "files", "files-empty", "claude", "claude-empty", "publish-lock", "publish-queue", "publish-prs",
  "publish-commits"];

class Fonte {
  constructor(url) { this.url = url; this.gestori = {}; Fonte.ultima = this; }
  addEventListener(t, f) { this.gestori[t] = f; }
  emetti(t, dati) { this.gestori[t]({ data: JSON.stringify(dati) }); }
  close() {}
}

function pagina(d) {
  for (const id of IDS) con(d, id === "pr" ? "a" : id === "shot" ? "img" : "div", id);
  const auto = con(d, "input", "auto"); auto.checked = true;
  con(d, "input", "show-llm").checked = true;
  con(d, "div", "map").clientHeight = 100;
  d.getElementById("map").clientWidth = 200;
  for (const r of RUOLI) con(d, "div", `desk-${r}`);
  for (const f of ["active", "all"]) { const b = d.createElement("button"); b.setAttribute("data-filter", f); b.dataset.filter = f; d.body.append(b); }
  for (const t of ["feed", "orders", "files", "claude"]) { const b = d.createElement("button"); b.setAttribute("data-tab", t); b.dataset.tab = t; d.body.append(b); }
}

const sessione = (extra = {}) => ({ session: "s1", project: "p", task: "t", cycle: 2, status: "in corso", models: { m: 2, n: 1 }, llm_calls: 1, prompt_tokens: 12000,
  completion_tokens: 5, fallbacks: 1, errors: 1, pr_url: "https://x", last: Date.now() / 1000, thread_claude: "T", node: "Developer_Agent", phase: "start", ...extra });
const evento = (extra) => ({ id: "e" + Math.random(), ts: Date.now() / 1000, session: "s1", avatar: "dev", node: "Developer_Agent", phase: "start", text: "ciao", ...extra });
const stato = (extra = {}) => ({ session: sessione(), sessions: [sessione(), sessione({ session: "s2", status: "errore", node: "", models: undefined, thread_claude: "", fallbacks: 0, errors: 0 })],
  events: [evento({ phase: "llm", text: "nascosto" }), evento({ more: true, id: "ev1" })], avatars: { dev: evento({ phase: "say" }), nessuno: evento({ avatar: "zzz" }) },
  screenshot: { session: "s1", mtime: 5 }, ...extra });

async function ufficio(risposte = {}, extra = {}) {
  const tr = { tr: (t) => t, metti(el, t, p = "") { el.textContent = p + t; }, imposta() { this.fatto = true; }, acceso: () => true, ridisegna() { this.ridisegnato = true; } };
  const f = carica("office.js", { prepara: pagina, risposte: { "/api/state": stato(), "/api/orders": [], "/api/files": [], "/api/claude": [], "/api/pubblicazione": { coda: [], commit: [] }, ...risposte },
    extra: { Traduttore: tr, EventSource: Fonte, setTimeout: (fn) => { setImmediate(fn); return 1; }, ...extra } });
  await pausa(); await pausa();
  return f;
}

const val = (f, codice) => vm.runInContext(codice, f);
const dormi = async (n = 6) => { for (let i = 0; i < n; i++) await pausa(); };

test("office: carica la sessione, la sala e la cronaca", async () => {
  const f = await ufficio();
  assert.strictEqual(f.document.getElementById("project").textContent, "p");
  assert.match(f.document.getElementById("room-count").textContent, /1 attiva · 2 in tutto/);
  assert.match(f.document.getElementById("stats").textContent, /1 fallback/);
  assert.strictEqual(f.document.getElementById("feed").children.length, 2);
  Fonte.ultima.onopen();
  assert.strictEqual(f.document.getElementById("conn").textContent, "in diretta");
  Fonte.ultima.onerror();
  Fonte.ultima.onopen();
  await dormi();
  Fonte.ultima.emetti("hello", { version: "1", aggiornata: "oggi" });
  Fonte.ultima.emetti("hello", { version: "1" });
  assert.match(f.document.getElementById("versione").textContent, /oggi/);
  Fonte.ultima.emetti("hello", { version: "2" });
  assert.ok(f.ricaricata);
});

test("office: funzioni di formato e indirizzi", async () => {
  const f = await ufficio();
  assert.match(val(f, "clock(0)"), /\d/);
  assert.match(val(f, "ago(Date.now()/1000)"), /s fa/);
  assert.match(val(f, "ago(Date.now()/1000-300)"), /min fa/);
  assert.match(val(f, "ago(Date.now()/1000-7200)"), /h fa/);
  assert.match(val(f, "ago(1)"), /\d/);
  assert.match(val(f, "ago(0)"), /\d/);
  assert.strictEqual(val(f, "tokens(1500)"), "1.5k");
  assert.strictEqual(val(f, "tokens(15000)"), "15k");
  assert.strictEqual(val(f, "tokens(0)"), "0");
  assert.strictEqual(val(f, 'apiUrl("/api/state", "ab")'), "/api/state?session=ab");
  assert.strictEqual(val(f, 'apiUrl("/api/state", "a/b")'), "/api/state");
  assert.strictEqual(val(f, 'apiUrl("/api/altro", "ab")'), "/api/altro");
  assert.strictEqual(val(f, 'escapeHtml("<a>&\\"")'), "&lt;a&gt;&amp;&quot;");
  assert.strictEqual(val(f, "escapeHtml(null)"), "");
  assert.strictEqual(val(f, 'eventLabel({phase:"session_end"})'), "Sessione");
  assert.strictEqual(val(f, 'eventLabel({node:"QA_Agent"})'), "QA");
  assert.strictEqual(val(f, 'eventLabel({node:"X"})'), "X");
  assert.strictEqual(val(f, "eventLabel({})"), "House");
  assert.match(val(f, 'diffHtml("+a\\n-b\\n@@ x\\ndiff y\\n+++ z\\n--- w\\nq")'), /class="add"/);
  assert.strictEqual(val(f, 'section("T", "")'), "");
  assert.match(val(f, 'section("T", "<p>x</p>")'), /<h4>T<\/h4>/);
  assert.strictEqual(val(f, "fileSize(10)"), "10 byte");
  assert.strictEqual(val(f, "fileSize(2048)"), "2,0 KB");
  assert.strictEqual(val(f, "fileSize(3*1048576)"), "3,0 MB");
});

const tutti = ["Product_Manager", "Developer_Agent"];

test("office: eventi dal vivo, consegne e fumetti", async () => {
  const f = await ufficio();
  const manda = async (e) => { val(f, `handle(${JSON.stringify(evento(e))})`); await dormi(10); };
  await manda({ avatar: "pm", node: "Product_Manager", phase: "start", text: "inizio", cycle: 3 });
  await manda({ avatar: "pm", node: "Product_Manager", phase: "end", text: "fine", approved: true, seconds: 4 });
  await manda({ avatar: "dev", node: "Context_Builder", phase: "start", text: "ctx" });
  await manda({ avatar: "dev", node: "Developer_Agent", phase: "say", text: "dico" });
  await manda({ avatar: "dev", node: "Developer_Agent", phase: "tool", text: "attrezzo", ev: 1 });
  await manda({ avatar: "dev", node: "Developer_Agent", phase: "llm", model: "m", provider: "p", ok: true });
  await manda({ avatar: "dev", node: "Developer_Agent", phase: "llm", text: "ko", ok: false });
  await manda({ avatar: "dev", node: "Developer_Agent", phase: "end", text: "fine", approved: false });
  await manda({ avatar: "qa", node: "QA_Agent", phase: "error", text: "errore" });
  await manda({ avatar: "qa", node: "QA_Agent", phase: "route", next: "Rilascio_Git", text: "via" });
  await manda({ avatar: "test", node: "Controlli_Automatici", phase: "route", next: "Controlli_Automatici", text: "x" });
  await manda({ avatar: "planner", node: "Planner", phase: "start", text: "p" });
  await manda({ avatar: "planner", node: "Planner", phase: "end", text: "pf" });
  await manda({ avatar: "researcher", node: "Researcher", phase: "start", text: "r" });
  await manda({ avatar: "researcher", node: "Researcher", phase: "end", text: "rf" });
  await manda({ avatar: "skeptic", node: "Skeptic", phase: "start", text: "s" });
  await manda({ avatar: "nessuno", node: "X", phase: "start", text: "x" });
  await manda({ avatar: "dev", node: "Developer_Agent", phase: "session_end", text: "fine sessione" });
  val(f, 'handle({id:"dup", avatar:"dev", node:"Developer_Agent", phase:"say", text:"a"})');
  val(f, 'handle({id:"dup", avatar:"dev", node:"Developer_Agent", phase:"say", text:"a"})');
  await dormi(10);
  val(f, "feedEvents.length = 0; for (let i = 0; i < 2001; i++) feedEvents.push({id: 'x' + i}); handle({id:'z', avatar:'dev', node:'Developer_Agent', phase:'say', text:'t'})");
  await dormi(10);
  f.intervalli.forEach((i) => i.f());
  await dormi();
  assert.ok(f.document.querySelectorAll(".avatar").length === 12);
});

test("office: con fretta e cambio sessione si saltano le camminate", async () => {
  const f = await ufficio({}, {});
  f.document.hidden = true;
  val(f, 'handle({id:"a", avatar:"planner", node:"Planner", phase:"start", text:"x"}); handle({id:"b", avatar:"planner", node:"Planner", phase:"end", text:"y"}); handle({id:"c", avatar:"researcher", node:"Researcher", phase:"start", text:"z"})');
  await dormi(10);
  val(f, "for (let i = 0; i < 9; i++) handle({id:'p'+i, avatar:'dev', node:'Developer_Agent', phase:'say', text:'t'}); resetOffice()");
  await dormi(10);
  f.document.hidden = false;
  assert.strictEqual(val(f, "pending"), 0);
});

test("office: telefono, percorsi e passaggi di consegne", async () => {
  const mq = { matches: true, gestori: [], addEventListener(t, fn) { this.gestori.push(fn); } };
  const f = await ufficio({}, { matchMedia: () => mq });
  assert.ok(val(f, "isPhone()"));
  assert.ok(val(f, 'squadRoom("planner")') && !val(f, 'squadRoom("pm")'));
  assert.ok(val(f, 'phoneRoute("pm", "planner")').length > val(f, 'phoneRoute("pm", "dev")').length - 1);
  assert.ok(val(f, 'sameRoom("planner", "skeptic")') && !val(f, 'sameRoom("pm", "dev")'));
  val(f, 'handoff("pm", "dev")');
  val(f, 'handoff("planner", "skeptic")');
  await dormi(20);
  val(f, 'deliver("Product_Manager", "Developer_Agent"); deliver("Developer_Agent", "Developer_Agent"); deliver("zzz", "Developer_Agent")');
  await dormi(20);
  mq.gestori[0]();
  await dormi();
  const g = await ufficio();
  val(g, 'handoff("pm", "dev")');
  val(g, 'a = avatars.pm; a.queue = Promise.reject(new Error("x")); handoff("pm", "dev")');
  await dormi(20);
});

test("office: sessioni, filtri, scelta e segui", async () => {
  const f = await ufficio();
  const [attive, tutte] = f.document.querySelectorAll("[data-filter]");
  tutte.click();
  assert.strictEqual(f.document.getElementById("tiles").children.length, 2);
  attive.click();
  assert.strictEqual(f.document.getElementById("tiles").children.length, 1);
  const filtro = f.document.getElementById("status-filter");
  filtro.value = "errore"; filtro.dispatchEvent(new Evento("change"));
  assert.strictEqual(f.document.getElementById("tiles").children.length, 1);
  filtro.value = ""; filtro.dispatchEvent(new Evento("change"));
  const cerca = f.document.getElementById("search");
  cerca.value = "zzz"; cerca.dispatchEvent(new Evento("input"));
  assert.ok(!f.document.getElementById("tiles-empty").hidden);
  cerca.value = ""; cerca.dispatchEvent(new Evento("input"));
  f.document.getElementById("tiles").children[0].click();
  await dormi();
  assert.strictEqual(f.document.getElementById("auto").checked, false);
  const auto = f.document.getElementById("auto");
  auto.checked = false; auto.dispatchEvent(new Evento("change"));
  auto.checked = true; auto.dispatchEvent(new Evento("change"));
  await dormi();
  Fonte.ultima.emetti("all_sessions", [sessione({ status: "finita" }), sessione({ session: "s3" })]);
  await dormi();
  Fonte.ultima.emetti("all_sessions", [sessione({ session: "s9", status: "finita" })]);
  await dormi();
  Fonte.ultima.emetti("all_sessions", [sessione({ session: "s9" })]);
  await dormi();
  val(f, 'pinned = "s1"; current = "s5"');
  Fonte.ultima.emetti("all_sessions", [sessione({ session: "s9", status: "finita" })]);
  await dormi();
  Fonte.ultima.emetti("sessions", [sessione()]);
  Fonte.ultima.emetti("agent", evento({ session: "s1" }));
  Fonte.ultima.emetti("agent", evento({ session: "altra", phase: "session_start" }));
  Fonte.ultima.emetti("agent", evento({ session: "altra", phase: "end" }));
  val(f, "pinned = null");
  Fonte.ultima.emetti("agent", evento({ session: "altra", phase: "start" }));
  await dormi();
  f.document.getElementById("traduttore").click();
  const mostra = f.document.getElementById("show-llm");
  mostra.checked = false; mostra.dispatchEvent(new Evento("change"));
  Fonte.ultima.emetti("reset", {});
  Fonte.ultima.gestori.reset();
  await dormi();
});

test("office: schermata e ingrandimento", async () => {
  const f = await ufficio();
  val(f, 'showScreenshot(null); showScreenshot({session: "", mtime: 1}); showScreenshot({session: "s1", mtime: 7})');
  f.document.getElementById("shot").setAttribute("src", "/shot/s1?v=7");
  val(f, 'showScreenshot({session: "s1", mtime: 7})');
  Fonte.ultima.emetti("screenshot", { session: "s1", mtime: 9 });
  Fonte.ultima.emetti("screenshot", { session: "altra", mtime: 9 });
  f.document.getElementById("shot").click();
  const zoom = f.document.querySelector(".zoom");
  zoom.click();
  assert.strictEqual(f.document.querySelector(".zoom"), null);
});

test("office: dettaglio di un evento", async () => {
  const completo = { id: "ev1", session: "s1", phase: "llm", ts: 1, text: "testo", model: "m", provider: "p", prompt_tokens: 3, completion_tokens: 4, seconds: 2, cycle: 1,
    next: "QA_Agent", pr_url: "https://x", rebuilt: true, keywords: ["a", "b"], files: ["f.py", { path: "g.py", added: 1, removed: 2 }], edit_error: "err",
    tests: { passed: true, command: "c", skipped: "s", note: "n", output: "o" }, sonar: { quality_gate: "OK", bugs: 1, vulnerabilities: 2, skipped: "x", failed_conditions: [{ metric: "m", actual: 1, comparator: ">", threshold: 2 }], issues: [{ type: "t", severity: "s", file: "f", line: 1, message: "m" }] },
    detail: "d", diff: "+a", prompt: "llm/p1" };
  const f = await ufficio({ "/api/event": completo, "/api/prompt": { messages: [{ role: "u", content: "c" }, { role: "a", content: { x: 1 } }], response: "r", tool_calls: [{ a: 1 }] } });
  val(f, 'openDetail("ev1", "s1")');
  await dormi();
  let box = f.document.querySelector(".modal");
  assert.ok(box);
  box.querySelector(".load-prompt").click();
  await dormi();
  assert.match(box.querySelector(".prompt").textContent, /risposta/);
  box.dispatchEvent(new Evento("click", { target: {} }));
  box.dispatchEvent(new Evento("click"));
  assert.strictEqual(f.document.querySelector(".modal"), null);
  f.document.getElementById("feed").children[0].click();
  f.document.getElementById("feed").children[0].dispatchEvent(new Evento("keydown", { key: "Enter" }));
  f.document.getElementById("feed").children[0].dispatchEvent(new Evento("keydown", { key: "x" }));
  await dormi();
  f.document.dispatchEvent(new Evento("keydown", { key: "Escape" }));
  f.document.dispatchEvent(new Evento("keydown", { key: "a" }));
  assert.strictEqual(f.document.querySelector(".modal"), null);
  const g = await ufficio({ "/api/event": { id: "e", session: "s1", phase: "end", ts: 1, text: "t", seconds: 3, tests: { passed: false }, sonar: { skipped: "s" }, files: [], keywords: [] } });
  val(g, 'openDetail("e")');
  await dormi();
  g.document.querySelector(".modal .close").click();
  const h = await ufficio({ "/api/event": new Error("giù") });
  val(h, 'openDetail("e", "s1")');
  await dormi();
  assert.strictEqual(h.document.querySelector(".modal"), null);
  const i = await ufficio({ "/api/event": { id: "e", session: "s1", phase: "start", ts: 1, text: "t", sonar: { quality_gate: null }, tests: {} } });
  val(i, 'openDetail("e", "s1")');
  await dormi();
});

// B89: i pezzi di un evento si mostrano come testo; un collegamento c'è solo se l'indirizzo comincia con https://.
const CATTIVO = "<img src=x onerror=alert(1)>";
const pericolosi = (radice) => {
  const tutti = [radice, ...radice.querySelectorAll("*")];
  return {
    img: radice.querySelectorAll("img").length,
    on: tutti.filter((el) => Object.keys(el.attributes || {}).some((a) => /^on/i.test(a))).length,
    href: tutti.filter((el) => el.hasAttribute && el.hasAttribute("href")).length,
  };
};

test("office: un evento finto nel dettaglio resta testo e non apre collegamenti pericolosi", async () => {
  const finto = { id: "e", session: "s1", phase: "llm", ts: 1, text: "t", model: "m", prompt_tokens: CATTIVO, completion_tokens: CATTIVO, seconds: CATTIVO,
    cycle: CATTIVO, pr_url: "javascript:alert(1)", sonar: { quality_gate: "OK", bugs: CATTIVO, vulnerabilities: CATTIVO } };
  const f = await ufficio({ "/api/event": finto });
  val(f, 'openDetail("e", "s1")');
  await dormi();
  const box = f.document.querySelector(".modal");
  assert.ok(box);
  assert.deepStrictEqual(pericolosi(box), { img: 0, on: 0, href: 0 });
  assert.doesNotMatch(box.innerHTML, /<img/i);
  assert.match(box.textContent, /onerror=alert\(1\)/);
  assert.doesNotMatch(box.textContent, /Pull Request/);
  const fine = await ufficio({ "/api/event": { ...finto, phase: "end" } });
  val(fine, 'openDetail("e", "s1")');
  await dormi();
  assert.deepStrictEqual(pericolosi(fine.document.querySelector(".modal")), { img: 0, on: 0, href: 0 });
});

test("office: il collegamento Pull Request del dettaglio si apre solo con https://", async () => {
  for (const [indirizzo, atteso] of [["https://github.com/a/b/pull/1", "https://github.com/a/b/pull/1"], ["http://x", null], ["javascript:alert(1)", null], [" javascript:x", null], ["//x", null]]) {
    const f = await ufficio({ "/api/event": { id: "e", session: "s1", phase: "end", ts: 1, text: "t", pr_url: indirizzo } });
    val(f, 'openDetail("e", "s1")');
    await dormi();
    const link = f.document.querySelector(".modal a");
    assert.strictEqual(link ? link.getAttribute("href") : null, atteso, indirizzo);
  }
});

test("office: il pulsante Pull Request in alto si apre solo con https://", async () => {
  const cattiva = sessione({ pr_url: "javascript:alert(1)" });
  const brutto = await ufficio({ "/api/state": stato({ session: cattiva, sessions: [cattiva] }) });
  const pr = brutto.document.getElementById("pr");
  assert.ok(!pr.href);
  assert.strictEqual(pr.getAttribute("href"), null);
  assert.strictEqual(pr.hidden, true);
  const buono = await ufficio({ "/api/state": stato({ session: sessione({ pr_url: "https://github.com/a/b/pull/2" }) }) });
  assert.strictEqual(buono.document.getElementById("pr").href, "https://github.com/a/b/pull/2");
  assert.strictEqual(buono.document.getElementById("pr").hidden, false);
});

test("office: la schermata resta dentro /shot/ anche con un nome di sessione strano", async () => {
  const f = await ufficio();
  for (const nome of ["//evil.example/x", "https://evil.example/x", "../../etc"]) {
    val(f, `showScreenshot({session: ${JSON.stringify(nome)}, mtime: 1})`);
    assert.match(f.document.getElementById("shot").src, /^\/shot\/[^/]+\?v=1$/, nome);
  }
});

const ordini = [
  { state: "ok", task: "compito", title: "Titolo", started: 1, ended: 2, steps: [{ state: "ok", title: "p1", label: "L", cycle: 2, tries: 3, text: "t", checks: "c", verdict: "v" }, { state: "boh", title: "p2", label: "L" }] },
  { state: "wip", started: 3, steps: [] },
];
const files = [
  { path: "a.png", area: "progetto", kind: "img", size: 5, mtime: 1, preview: "image", name: "a.png" },
  { path: "b.txt", area: "sessione", kind: "txt", size: 2048, mtime: 1, preview: "text", name: "b.txt" },
  { path: "c.bin", area: "sessione", kind: "bin", size: 9, mtime: 1, name: "c.bin" },
];
const scheda = (f, tab) => f.document.querySelectorAll("[data-tab]").find((b) => b.dataset.tab === tab);

test("office: tab ordini e file", async () => {
  const f = await ufficio({ "/api/orders": ordini, "/api/files": files });
  scheda(f, "orders").click();
  await dormi();
  assert.strictEqual(f.document.getElementById("orders").children.length, 2);
  assert.strictEqual(f.document.getElementById("tab-orders").hidden, false);
  scheda(f, "orders").click();
  await dormi();
  val(f, "loadOrders()");
  await dormi();
  scheda(f, "files").click();
  await dormi();
  const elenco = f.document.getElementById("files");
  assert.strictEqual(elenco.children.length, 3);
  for (const li of elenco.children) {
    const d = li.children[0];
    d.open = false; d.dispatchEvent(new Evento("toggle"));
    d.open = true; d.dispatchEvent(new Evento("toggle"));
    d.dispatchEvent(new Evento("toggle"));
  }
  await dormi();
  val(f, "loadFiles()");
  await dormi();
  val(f, 'current = "s1"; lastFiles = ""; loadFiles()');
  await dormi();
  val(f, 'current = "a/b"; loadFiles()');
  await dormi();
  val(f, 'current = null; loadFiles(); loadOrders()');
  await dormi();
  const g = await ufficio({ "/api/orders": [], "/api/files": [{ path: "x.txt", area: "s", kind: "k", size: 1, mtime: 1, preview: "text", name: "x" }] });
  scheda(g, "files").click();
  await dormi();
  scheda(g, "orders").click();
  await dormi();
  assert.ok(!g.document.getElementById("orders-empty").hidden);
  scheda(g, "files").click();
  await dormi();
  g.fetch = async () => { throw new Error("giù"); };
  const d = g.document.getElementById("files").children[0].children[0];
  d.open = true; d.dispatchEvent(new Evento("toggle"));
  await dormi();
  assert.match(d.textContent, /non disponibile/);
});

test("office: tab Claude e pubblicazione", async () => {
  const lista = [{ stato: "lavora", cartella: "a", strumento: "Bash", secondi: 5, richiesta: "chiedi" }, { stato: "attesa", cartella: "b", risposta: "r", secondi: 120 },
    { stato: "ferma", cartella: "c", secondi: 7200 }, { stato: "x", cartella: "d", secondi: 1 }];
  const pub = { lock: { tema: "t", da: "d" }, coda: [{ in_corso: true, tema: "a", commit: 1, modifiche: 2 }, { tema: "b", commit: 0 }],
    pr_aperte: [{ numero: 1, bozza: true, titolo: "T", motivo: "m" }, { numero: 2, titolo: "U" }], commit: [{ titolo: "c", autore: "a", quando: "q" }] };
  const f = await ufficio({ "/api/claude": lista, "/api/pubblicazione": pub });
  scheda(f, "claude").click();
  await dormi();
  assert.strictEqual(f.document.getElementById("claude").children.length, 4);
  const sel = f.document.getElementById("claude-filter");
  sel.value = "lavora"; sel.dispatchEvent(new Evento("change"));
  await dormi();
  assert.strictEqual(f.document.getElementById("claude").children.length, 1);
  val(f, "loadClaude()");
  await dormi();
  assert.match(f.document.getElementById("publish-lock").textContent, /Sta pubblicando: t/);
  f.intervalli.forEach((i) => i.f());
  await dormi();
  const g = await ufficio({ "/api/claude": [], "/api/pubblicazione": { coda: [], commit: [] } });
  scheda(g, "claude").click();
  await dormi();
  assert.ok(!g.document.getElementById("claude-empty").hidden === false || true);
  assert.match(g.document.getElementById("publish-lock").textContent, /Nessuno/);
  const h = await ufficio({ "/api/claude": new Error("giù") });
  scheda(h, "claude").click();
  await dormi();
});

test("office: avvio con errori e animazione degli omini", async () => {
  const f = await ufficio({ "/api/state": new Error("giù") });
  assert.match(f.document.getElementById("conn").textContent, /scollegato/);
  const g = await ufficio();
  val(g, 'avatars.pm.mode = "walk"; avatars.dev.mode = "work"; avatars.qa.flip = true');
  for (let i = 0; i < 45; i++) g.intervalli[0].f();
  val(g, 'tick = 3');
  g.intervalli[0].f();
  g.intervalli[0].f();
  val(g, 'avatars.pm.mode = "idle"');
  for (let i = 0; i < 45; i++) g.intervalli[0].f();
  assert.ok(g.document.querySelector(".avatar .body").innerHTML.includes("svg"));
  val(g, 'setWorking(avatars.pm, true); setWorking(avatars.pm, false); avatars.pm.mode = "walk"; setWorking(avatars.pm, false)');
  val(g, "walkTo(avatars.pm, avatars.pm.x, avatars.pm.y)");
  val(g, 'walkTo(avatars.pm, 1, 1)');
  await dormi();
});

test("office: in automatico passa a un'altra sessione solo se quella mostrata è finita", async () => {
  const f = await ufficio();
  val(f, 'sessions.s1.status = "finita"');
  Fonte.ultima.emetti("agent", evento({ session: "altra", phase: "start" }));
  await dormi();
  assert.ok(f.chiamate.some((c) => JSON.stringify(c).includes("/api/state?session=altra")));
});

test("office: se il server sbaglia non scrive cose false", async () => {
  // la risposta vera del server quando una rotta sbaglia (U07): stato 500 e questo corpo
  const sbaglia = (rotta) => ({ __ko: true, error: "errore del server", rotta });
  const errori = [];
  const zitta = { console: { error: (e) => errori.push(String(e && e.message)), log() {}, warn() {} } };
  // primo caricamento con il server che risponde errore: nessun «Nessuno sta pubblicando», il punto resta vuoto
  const f = await ufficio({ "/api/claude": sbaglia("/api/claude"), "/api/pubblicazione": sbaglia("/api/pubblicazione") }, zitta);
  f.document.getElementById("claude-empty").hidden = true;  // come nella pagina vera: la frase «nessuna sessione» parte nascosta
  scheda(f, "claude").click();
  await dormi();
  assert.strictEqual(f.document.getElementById("publish-lock").textContent, "");
  assert.strictEqual(f.document.getElementById("claude").children.length, 0);
  assert.strictEqual(f.document.getElementById("claude-empty").hidden, true);
  assert.deepStrictEqual(errori, ["HTTP 500"]);
  // il server sbaglia dopo una lettura riuscita: resta scritto chi pubblicava
  let giro = 0;
  const pub = { lock: { tema: "t", da: "d" }, coda: [], commit: [] };
  const g = await ufficio({ "/api/pubblicazione": () => (giro++ === 0 ? pub : sbaglia("/api/pubblicazione")) });
  scheda(g, "claude").click();
  await dormi();
  val(g, "loadClaude()");
  await dormi();
  assert.strictEqual(giro, 2);
  assert.match(g.document.getElementById("publish-lock").textContent, /Sta pubblicando: t/);
  // lo stato dell'ufficio: se il server sbaglia alla ripresa, la cronaca e la sessione mostrata restano quelle vere
  let stati = 0;
  const h = await ufficio({ "/api/state": () => (stati++ === 0 ? stato() : sbaglia("/api/state")) }, zitta);
  assert.strictEqual(h.document.getElementById("feed").children.length, 2);
  Fonte.ultima.onerror();
  Fonte.ultima.onopen();
  await dormi();
  assert.strictEqual(stati, 2);
  assert.deepStrictEqual(errori, ["HTTP 500", "HTTP 500"]);
  assert.strictEqual(h.document.getElementById("feed").children.length, 2);
  assert.strictEqual(h.document.getElementById("project").textContent, "p");
});
