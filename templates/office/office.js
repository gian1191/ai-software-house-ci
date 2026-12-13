// Ufficio virtuale: riceve gli eventi di tutte le sessioni (SSE da tools/visual_office.py),
// riempie la sala controllo e muove gli omini della sessione mostrata tra le stanze. Coordinate in % della mappa (16:9).
"use strict";

// Il Ricercatore della ricerca YouTube ha la sua scheda, distinta dal Researcher della squadra.
const ROLES = {
  pm:  { name: "PM",  title: "Product Manager", color: "#f2a541", hair: "#5a3825", dark: "#b86f12", pants: "#33415c",
         home: [5.5, 62], desk: "desk-pm", door: 11, visit: [17, 66] },
  dev: { name: "Dev", title: "Developer", color: "#4fc3f7", hair: "#1d1d1d", dark: "#1f7fae", pants: "#2e2e3a",
         home: [26.5, 62], desk: "desk-dev", door: 33, visit: [40, 66] },
  test: { name: "Test", title: "Test e Sonar", color: "#c792ea", hair: "#e8e4f0", dark: "#7e57c2", pants: "#2e2e3a",
          home: [48.8, 62], desk: "desk-test", door: 54, visit: [52, 66] },
  sonar: { name: "Sonar", title: "Sonar (SonarCloud)", color: "#4dd0e1", hair: "#2b2b35", dark: "#1c8b99", pants: "#2e2e3a",
           home: [58.5, 62], desk: "desk-sonar", door: 54, visit: [61.5, 66] },
  hacker: { name: "Hacker", title: "Pentest (hacker etico)", color: "#ff6e6e", hair: "#1d1d1d", dark: "#a83a3a", pants: "#2e2e3a",
            home: [67.6, 62], desk: "desk-hacker", door: 69.3, visit: [73, 66] },
  iphone: { name: "iPhone", title: "Simulatore iPhone", color: "#8fa8bf", hair: "#2b2b35", dark: "#5d7690", pants: "#2e2e3a",
            home: [90.5, 62], desk: "desk-iphone", door: 69.3, visit: [95, 66] },
  qa:  { name: "QA",  title: "Quality Assurance", color: "#8bd36b", hair: "#c8743a", dark: "#4f8f35", pants: "#3d3a52",
         home: [77.5, 62], desk: "desk-qa", door: 69.3, visit: [82, 66] },
  planner:     { name: "Planner",     title: "Planner",     color: "#6C5CE7", hair: "#5a3825", dark: "#b86f12", pants: "#33415c",
                 home: [5.5, 95.5], desk: "desk-planner",     door: 11, visit: [17, 95.5] },
  researcher:  { name: "Researcher",  title: "Researcher",  color: "#00B894", hair: "#5a3825", dark: "#b86f12", pants: "#33415c",
                 home: [26.5, 95.5], desk: "desk-researcher",  door: 33, visit: [40, 95.5] },
  skeptic:     { name: "Skeptic",     title: "Skeptic",     color: "#E17055", hair: "#5a3825", dark: "#b86f12", pants: "#33415c",
                 home: [48.8, 95.5], desk: "desk-skeptic",     door: 54, visit: [59.5, 95.5] },
  synthesizer: { name: "Synthesizer", title: "Synthesizer", color: "#74B9FF", hair: "#5a3825", dark: "#b86f12", pants: "#33415c",
                 home: [67.8, 95.5], desk: "desk-synthesizer", door: 69.3, visit: [79, 95.5] },
  ricercatore: { name: "Ricercatore", title: "Ricercatore (YouTube)", color: "#ffb142", hair: "#1d1d1d", dark: "#b86f12", pants: "#33415c",
                 home: [83, 95.5], desk: "desk-ricercatore", door: 89, visit: [95, 95.5] },
};
// Sul telefono (schermo stretto) le stanze stanno su due colonne con un corridoio verticale in mezzo
// e la Squadra in basso: posti di ciascuno in % della mappa, che lì è quasi quadrata. `door` è il punto
// dentro la stanza davanti alla porta, `lane` il punto sul corridoio (verticale a x=50, orizzontale a y=67.5).
const PHONE_QUERY = window.matchMedia("(max-width: 760px)");
const HALL_X = 50, HALL_JUNCTION_Y = 67.5;
const PHONE = {
  pm:   { home: [24, 28], door: [47, 23], lane: [50, 23], visit: [38, 28] },
  dev:  { home: [74, 28], door: [53, 23], lane: [50, 23], visit: [62, 28] },
  test: { home: [24, 60], door: [47, 55], lane: [50, 55], visit: [31, 64] },
  sonar: { home: [38, 60], door: [47, 55], lane: [50, 55], visit: [42, 64] },
  hacker: { home: [57, 60], door: [53, 55], lane: [50, 55], visit: [62, 64] },
  iphone: { home: [84, 30], door: [53, 55], lane: [50, 55], visit: [62, 64] },
  qa:   { home: [70, 60], door: [53, 55], lane: [50, 55], visit: [62, 60] },
  planner:     { home: [10.8, 95], door: [10.8, 76], lane: [10.8, HALL_JUNCTION_Y], visit: [19.5, 95] },
  researcher:  { home: [30.4, 95], door: [30.4, 76], lane: [30.4, HALL_JUNCTION_Y], visit: [39, 95] },
  skeptic:     { home: [50, 95], door: [50, 76], lane: [50, HALL_JUNCTION_Y], visit: [58.5, 95] },
  synthesizer: { home: [69.6, 95], door: [69.6, 76], lane: [69.6, HALL_JUNCTION_Y], visit: [78, 95] },
  ricercatore: { home: [89.2, 95], door: [89.2, 76], lane: [89.2, HALL_JUNCTION_Y], visit: [95, 95] },
};
const isPhone = () => PHONE_QUERY.matches;
/** Dove sta un omino nel disegno attuale: le coordinate del telefono se lo schermo è stretto. */
const spot = (id) => (isPhone() ? PHONE[id] : null) || ROLES[id];
const squadRoom = (id) => PHONE[id].lane[1] === HALL_JUNCTION_Y && PHONE[id].home[1] > 90;

/** Percorso del telefono da una stanza all'altra: porta, corridoio (passando dall'incrocio se serve), porta. */
function phoneRoute(fromId, toId) {
  const from = PHONE[fromId], to = PHONE[toId];
  const route = [from.door, from.lane];
  if (squadRoom(fromId) !== squadRoom(toId)) route.push([HALL_X, HALL_JUNCTION_Y]);
  route.push(to.lane, to.door, to.visit);
  return route;
}

const NODE_LABEL = {
  Product_Manager: "Product Manager", Ricercatore: "Ricercatore", Context_Builder: "Context Builder", Developer_Agent: "Developer",
  Controlli_Automatici: "Test e Sonar", Sonar_Agent: "Sonar", Rilascio_Git: "Rilascio Git", QA_Agent: "QA", GitHub_Publisher: "GitHub", __end__: "fine",
  Planner: "Planner", Researcher: "Researcher", Skeptic: "Skeptic", Synthesizer: "Synthesizer",
};
const DOOR_Y = 71, CORRIDOR_Y = 88, SPEED = 30; // % della mappa al secondo

// --- Sprite pixel-art (12x14) ------------------------------------------------------------

const BODY = [
  "....HHHH....", "...HHHHHH...", "...HSSSSH...", "...SESSES...", "...SSSSSS...", "....SMMS....",
  "...BBBBBB...", "..BBBBBBBB..", "..SBBBBBBS..", "..SBBDDBBS..", "...PPPPPP...",
];
const LEGS = {
  stand: ["...PP..PP...", "...PP..PP...", "...KK..KK..."],
  walkA: ["..PP....PP..", "..PP....PP..", ".KK......KK."],
  walkB: ["....PPPP....", "....PPPP....", "....KKKK...."],
};
const ARMS = { typeA: [".SSBBBBBBB..", "..BBBBBBBB.."], typeB: ["..BBBBBBBSS.", "..BBBBBBBB.."] };

function frameRows(id, legs, arms, blink) {
  const rows = BODY.concat(LEGS[legs]).map((r) => r.split(""));
  if (arms) { rows[8] = ARMS[arms][0].split(""); rows[9] = ARMS[arms][1].split(""); }
  if (blink) rows[3] = "...SSSSSS...".split("");
  if (id === "pm") { rows[6][5] = rows[6][6] = "T"; rows[7][5] = rows[7][6] = "T"; rows[8][6] = "T"; rows[6][4] = rows[6][7] = "W"; }
  if (id === "dev") { for (const y of [1, 2, 3]) { rows[y][2] = "X"; rows[y][9] = "X"; } rows[0][3] = rows[0][8] = "X"; rows[7][2] = rows[7][9] = "D"; }
  if (id === "qa" && !blink) rows[3] = "...GEGGEG...".split("");
  if (id === "hacker") { rows[0] = "...KKKKKK...".split(""); rows[1][2] = rows[1][9] = "K"; rows[2][2] = rows[2][9] = "K"; }
  if (id === "test" || id === "sonar") { rows[0] = "...KKKKKK...".split(""); rows[1][2] = rows[1][9] = "K"; rows[2][2] = rows[2][9] = "K"; rows[7][3] = rows[7][4] = "W"; }
  return rows;
}

function spriteSVG(id, legs = "stand", arms = null, blink = false) {
  const r = ROLES[id];
  const palette = { H: r.hair, S: "#f4c89a", E: "#241f33", M: "#c2665a", B: r.color, D: r.dark, P: r.pants,
                    K: "#1a1726", T: "#d64545", W: "#ffffff", X: "#2b2b35", G: "#241f33" };
  let rects = "";
  frameRows(id, legs, arms, blink).forEach((row, y) => row.forEach((c, x) => {
    if (palette[c]) rects += `<rect x="${x}" y="${y}" width="1.02" height="1.02" fill="${palette[c]}"/>`;
  }));
  return `<svg class="sprite" viewBox="0 0 12 14" shape-rendering="crispEdges" xmlns="http://www.w3.org/2000/svg">${rects}</svg>`;
}

// --- Omini -----------------------------------------------------------------------------

const $ = (id) => document.getElementById(id);
const avatars = {};
// Cronaca e omini vanno sulla stessa linea del tempo: gli eventi si mostrano in fila, e chi riceve il
// lavoro inizia (anche nella cronaca) solo quando il collega gliel'ha portato. Chi finisce lo porta
// al prossimo indicato dal grafo. Se la fila si allunga (raffica di eventi, pagina nascosta) si
// salta la camminata per tornare in pari.
let stage = Promise.resolve();
let pending = 0;
let generation = 0;            // cambia a ogni cambio di sessione: gli eventi in fila si buttano
let arrivals = {};             // omino -> promessa che il lavoro gli è arrivato
const BACKLOG = 6;
const NODE_AVATAR = { Product_Manager: "pm", Ricercatore: "ricercatore", Context_Builder: "dev", Developer_Agent: "dev", GitHub_Publisher: "dev",
                      Controlli_Automatici: "test", Sonar_Agent: "sonar", Rilascio_Git: "dev", Pentest_Agent: "hacker", QA_Agent: "qa", Simulatore_iPhone: "iphone" };
const MAIN_NODE = { pm: "Product_Manager", ricercatore: "Ricercatore", dev: "Developer_Agent", test: "Controlli_Automatici", sonar: "Sonar_Agent", hacker: "Pentest_Agent", qa: "QA_Agent", iphone: "Simulatore_iPhone" };
// La Squadra non ha un grafo con archi: il lavoro passa da chi ha finito per ultimo a chi comincia
// (Researcher e Skeptic possono alternarsi più volte), quindi la consegna si decide all'inizio del turno.
const SQUAD_NODES = { Planner: "planner", Researcher: "researcher", Skeptic: "skeptic", Synthesizer: "synthesizer" };
let lastSquad = null;          // l'omino della Squadra che ha finito per ultimo
const NEXT_NODE = { Product_Manager: "Context_Builder", Context_Builder: "Developer_Agent",
                    Developer_Agent: "Controlli_Automatici" };  // Test e QA decidono con un evento "route"

function createAvatar(id) {
  const r = ROLES[id];
  const el = document.createElement("div");
  el.className = "avatar";
  el.dataset.id = id;
  el.style.setProperty("--c", r.color);
  el.innerHTML = `<div class="bubble"></div><div class="body"></div><div class="paper"></div>`
               + `<div class="shadow"></div><span class="tag">${r.name}</span>`;
  $("avatars").appendChild(el);
  const card = document.createElement("article");
  card.className = "card";
  card.style.setProperty("--c", r.color);
  card.innerHTML = `<header>${spriteSVG(id)}<h3>${r.title}</h3><span class="state">in attesa</span></header><p>—</p><small class="model"></small>`;
  $("cards").appendChild(card);
  const a = { id, el, card, x: spot(id).home[0], y: spot(id).home[1], mode: "idle", flip: false, queue: Promise.resolve(), typer: null };
  avatars[id] = a;
  place(a, 0);
  return a;
}

function place(a, seconds) {
  a.el.style.transitionDuration = `${seconds}s`;
  a.el.style.left = `${a.x}%`;
  a.el.style.top = `${a.y}%`;
}

function walkTo(a, x, y) {
  return new Promise((done) => {
    const map = $("map");  // la mappa del telefono è più alta che larga: il passo in verticale pesa di più
    const dist = Math.hypot(x - a.x, (y - a.y) * (map.clientHeight / map.clientWidth || 0.5625));
    if (dist < 0.1) return done();
    if (Math.abs(x - a.x) > 0.1) a.flip = x < a.x;
    a.x = x; a.y = y;
    const seconds = dist / SPEED;
    place(a, seconds);
    setTimeout(done, seconds * 1000 + 30);
  });
}

async function walkPath(a, points) {
  const was = a.mode;
  a.mode = "walk";
  a.el.classList.add("front");
  for (const [x, y] of points) await walkTo(a, x, y);
  a.el.classList.remove("front");
  a.mode = was === "walk" ? "idle" : was;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Due omini sono nella stessa stanza se stanno entrambi nella striscia della Squadra (scrivanie in basso, y > 90): è una stanza sola. */
function sameRoom(fromId, toId) {
  return spot(fromId).home[1] > 90 && spot(toId).home[1] > 90;
}

/** L'omino `fromId` porta il lavoro nella stanza di `toId` e torna alla sua scrivania. */
function handoff(fromId, toId) {
  const a = avatars[fromId], from = ROLES[fromId], to = ROLES[toId];
  // Stessa stanza (la Squadra sta tutta nella stessa striscia): si va dritti dal collega, senza passare dal corridoio.
  const route = sameRoom(fromId, toId) ? [to.visit]
    : isPhone() ? phoneRoute(fromId, toId)
    : [[from.door, DOOR_Y], [from.door, CORRIDOR_Y], [to.door, CORRIDOR_Y], [to.door, DOOR_Y], to.visit];
  const home = spot(fromId).home;
  let delivered;
  const delivery = new Promise((resolve) => { delivered = resolve; });
  a.queue = a.queue.then(async () => {
    a.el.classList.add("carrying");
    await walkPath(a, route);
    a.el.classList.remove("carrying");
    a.flip = true;
    await sleep(600);
    delivered();
    await sleep(600);
    await walkPath(a, route.slice(0, -1).reverse().concat([home]));
    a.flip = false;
  }).catch(() => delivered());
  return delivery;
}

/** Dopo la fine di un nodo (o la decisione del grafo) il lavoro va al prossimo omino, appena
 *  letto il risultato nel fumetto. Chi lo riceve aspetta che arrivi (al massimo 10 secondi). */
function deliver(fromNode, toNode) {
  const from = NODE_AVATAR[fromNode], to = NODE_AVATAR[toNode], gen = generation;
  if (!from || !to || from === to) return;
  const arrived = sleep(700).then(() => gen === generation && handoff(from, to));
  arrivals[to] = Promise.race([arrived, sleep(10000)]);
}

// --- Fumetti e schede ------------------------------------------------------------------

function say(a, text, kind = "", label = "") {
  // In tutto l'ufficio c'è un solo fumetto: l'ultimo messaggio dell'ultimo agente che ha parlato.
  for (const other of Object.values(avatars)) if (other !== a) hush(other);
  const bubble = a.el.querySelector(".bubble");
  text = Traduttore.tr(text);
  clearInterval(a.typer);
  bubble.className = `bubble show ${kind}`;
  bubble.innerHTML = label ? `<b></b><span></span>` : `<span></span>`;
  if (label) bubble.querySelector("b").textContent = label;
  const span = bubble.querySelector("span");
  let i = 0;
  const step = Math.max(2, Math.ceil(text.length / 100)); // i testi lunghi si scrivono in pochi secondi
  a.typer = setInterval(() => {
    i += step;
    span.textContent = text.slice(0, i);
    if (window.Fumetto) window.Fumetto.tieniDentro(bubble, $("map"));
    if (i >= text.length) clearInterval(a.typer);
  }, 25);
}

/** Chiude il fumetto (reset). */
function hush(a) {
  clearInterval(a.typer);
  a.el.querySelector(".bubble").classList.remove("show");
}

function setCard(a, state, text, working) {
  a.card.classList.toggle("working", working);
  a.card.querySelector(".state").textContent = state;
  Traduttore.metti(a.card.querySelector("p"), text || "—");
}

function setWorking(a, on) {
  a.mode = on ? "work" : (a.mode === "walk" ? "walk" : "idle");
  a.el.classList.toggle("working", on);
  $(ROLES[a.id].desk).classList.toggle("on", on);
}

// --- Eventi ----------------------------------------------------------------------------

function clock(ts) {
  return new Date((ts || Date.now() / 1000) * 1000).toLocaleTimeString("it-IT", { hour12: false });
}

function ago(ts) {
  const s = Math.max(0, Date.now() / 1000 - (ts || 0));
  if (s < 60) return `${Math.round(s)}s fa`;
  if (s < 3600) return `${Math.round(s / 60)} min fa`;
  if (s < 86400) return `${Math.round(s / 3600)} h fa`;
  return new Date(ts * 1000).toLocaleDateString("it-IT");
}

function tokens(n) {
  return n >= 1000 ? `${(n / 1000).toFixed(n >= 10000 ? 0 : 1)}k` : String(n || 0);
}

function apiUrl(path, session) {
  const allowed = ["/api/state", "/api/orders"];
  if (!allowed.includes(path)) return path;
  const clean = typeof session === "string" && /^[\w.-]{1,80}$/.test(session) ? session : "";
  const params = clean ? new URLSearchParams({ session: clean }) : null;
  return path + (params ? "?" + params.toString() : "");
}

const PHASE_ICON = { start: "▶", end: "■", error: "⛔", route: "➜", tool: "📱", llm: "🧠", say: "💬",
                     session_start: "🚀", session_end: "🏁" };

function eventLabel(ev) {
  if (ev.phase === "session_start" || ev.phase === "session_end") return "Sessione";
  return NODE_LABEL[ev.node] || ev.node || "House";
}

function addFeed(ev) {
  if (!ev.text) return;
  if (ev.phase === "llm" && !$("show-llm").checked) return;
  const li = document.createElement("li");
  li.style.setProperty("--c", (ROLES[ev.avatar] || { color: "#c9c2e0" }).color);
  li.className = `ph-${ev.phase}${ev.more ? " more" : ""}${ev.ok === false || ev.phase === "error" ? " bad" : ""}`;
  li.innerHTML = `<time></time><span class="who"></span><span class="txt"></span>`;
  const [t, who, text] = li.children;
  t.textContent = clock(ev.ts);
  who.textContent = `${PHASE_ICON[ev.phase] || ""} ${eventLabel(ev)}`;
  Traduttore.metti(text, ev.text);
  if (ev.more) {
    li.tabIndex = 0;
    li.title = "Apri il dettaglio";
    li.addEventListener("click", () => openDetail(ev.id, ev.session).catch((err) => console.error(err)));
    li.addEventListener("keydown", (e) => { if (e.key === "Enter") openDetail(ev.id, ev.session).catch((err) => console.error(err)); });
  }
  $("feed").prepend(li);
  while ($("feed").children.length > 400) $("feed").lastChild.remove();
}

// --- Sala controllo: tutte le sessioni ----------------------------------------------------

const sessions = {};
const params = new URLSearchParams(location.search);
let pinned = params.get("session");     // sessione scelta a mano (null = automatico)
let current = null;
let feedEvents = [];                    // eventi della sessione mostrata, per ridisegnare la cronaca
let roomFilter = "active";
let statusFilter = "";               // "" = ogni stato

const STATUS_CLASS = { "in corso": "run", "rilanciata": "run", "errore": "err", "ferma?": "warn", "approvata": "ok",
                       "non approvata": "warn", "interrotta": "err", "interrotta?": "err", "finita": "" };
/** "interrotta?" (stima senza pid) conta come "interrotta" nel filtro. */
const sameStatus = (status, wanted) => (status === "interrotta?" ? "interrotta" : status) === wanted;
const isActive = (s) => ["in corso", "rilanciata"].includes(s.status);

/** Elenco intero dal server (sessioni nuove, cancellate o con lo stato cambiato col tempo). */
function allSessions(list) {
  const names = new Set(list.map((s) => s.session));
  for (const name of Object.keys(sessions)) if (!names.has(name)) delete sessions[name];
  noteSessions(list);
  loadOrders().catch((err) => console.error(err));
  loadFiles().catch((err) => console.error(err));
  // "Segui": se quella mostrata è sparita o chiusa e ce n'è una aperta, si passa a quella.
  const shown = sessions[current];
  if (following() && (!shown || !isActive(shown)) && list.some(isActive)) load(null).catch(() => connected(false));
  else if (current && !shown) load(following() ? null : current).catch(() => connected(false));
}

function noteSessions(list) {
  for (const s of list) sessions[s.session] = { ...(sessions[s.session] || {}), ...s };
  renderRoom();
  if (current && sessions[current]) setSession(sessions[current]);
}

function renderRoom() {
  const query = $("search").value.trim().toLowerCase();
  const all = Object.values(sessions);
  const list = all
    .filter((s) => statusFilter ? sameStatus(s.status, statusFilter) : (roomFilter === "all" || isActive(s)))
    .filter((s) => !query || `${s.project} ${s.session} ${s.task}`.toLowerCase().includes(query))
    .sort((a, b) => (isActive(b) - isActive(a)) || (b.last - a.last));
  const active = all.filter(isActive).length;
  $("room-count").textContent = `${active} attiv${active === 1 ? "a" : "e"} · ${all.length} in tutto`;
  const tiles = (window.SalaPagine ? window.SalaPagine.applica(list) : list).map((s) => {
    const el = document.createElement("button");
    el.type = "button";
    el.className = `tile ${STATUS_CLASS[s.status] || ""}${s.session === current ? " selected" : ""}`;
    const models = Object.entries(s.models || {}).sort((a, b) => b[1] - a[1]).map(([m, n]) => `${m}×${n}`).join(", ");
    el.innerHTML = `
      <div class="tile-head"><b class="proj"></b><span class="status"></span></div>
      <div class="tile-name"></div>
      <div class="tile-thread"></div>
      <div class="tile-task"></div>
      <div class="tile-node"></div>
      <div class="tile-stats"></div>
      <div class="tile-models"></div>`;
    el.querySelector(".proj").textContent = s.project || "?";
    el.querySelector(".status").textContent = (s.pubblicazione || s.status).split(":")[0];
    el.querySelector(".status").title = s.pubblicazione || "";
    if (s.pubblicazione) el.querySelector(".tile-head").style.flexWrap = "wrap";
    el.querySelector(".tile-name").textContent = s.session;
    el.querySelector(".tile-thread").textContent = s.thread_claude ? `Thread Claude: ${s.thread_claude}` : "";
    Traduttore.metti(el.querySelector(".tile-task"), s.task || "");
    el.querySelector(".tile-task").title = s.task || "";
    el.querySelector(".tile-node").textContent = s.node
      ? `${PHASE_ICON[s.phase] || ""} ${NODE_LABEL[s.node] || s.node} · ciclo ${s.cycle || 0} · ${ago(s.last)}`
      : `ciclo ${s.cycle || 0} · ${ago(s.last)}`;
    el.querySelector(".tile-stats").textContent =
      `🧠 ${s.llm_calls || 0} chiamate · ${tokens(s.prompt_tokens)}→${tokens(s.completion_tokens)} token`
      + (s.fallbacks ? ` · ${s.fallbacks} fallback` : "") + (s.errors ? ` · ⛔ ${s.errors}` : "");
    el.querySelector(".tile-models").textContent = models;
    el.querySelector(".tile-models").title = models;
    el.addEventListener("click", () => choose(s.session));
    return el;
  });
  $("tiles").replaceChildren(...tiles);
  $("tiles-empty").hidden = tiles.length > 0;
}

function choose(session) {
  pinned = session;
  $("auto").checked = false;
  const url = new URL(location.href);
  url.searchParams.set("session", session);
  history.replaceState(null, "", url);
  load(session).catch(() => connected(false));
}

function escapeHtml(text) {
  return String(text ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
}

/** B89: un collegamento preso da un evento vale solo se comincia con https:// (come in git.js); altrimenti "". */
function safeHttps(url) {
  return typeof url === "string" && /^https:\/\//i.test(url) ? url : "";
}

function resetOffice() {
  generation++; lastSquad = null;
  stage = Promise.resolve();
  pending = 0;
  arrivals = {};
  for (const a of Object.values(avatars)) {
    setWorking(a, false);
    hush(a);
    a.queue = Promise.resolve();
    a.x = spot(a.id).home[0]; a.y = spot(a.id).home[1]; a.flip = false; a.mode = "idle";
    a.el.classList.remove("carrying", "error", "front");
    a.el.querySelector(".tag").textContent = ROLES[a.id].name;
    place(a, 0);
    setCard(a, "in attesa", "", false);
    a.card.querySelector(".model").textContent = "";
  }
  $("feed").replaceChildren();
  feedEvents = [];
  $("cycle").hidden = true;
  $("task").textContent = "";
  showScreenshot(null);
}

/** Legge un dato dal server. Se il server ha sbagliato (stato 500) la risposta non è un dato:
 * vale come una linea caduta, così la pagina non scrive cose false e resta quello che c'era. */
async function datoVero(url) {
  const risposta = await fetch(url);
  if (!risposta.ok) throw new Error(`HTTP ${risposta.status}`);
  return risposta.json();
}

/** Carica dal server lo stato della sessione da mostrare (null = la più rilevante). */
async function load(session) {
  const state = await datoVero(apiUrl("/api/state", session));
  resetOffice();
  current = state.session.session || null;
  const names = new Set(state.sessions.map((s) => s.session));
  for (const name of Object.keys(sessions)) if (!names.has(name)) delete sessions[name];
  noteSessions(state.sessions);
  loadOrders().catch((err) => console.error(err));
  loadFiles().catch((err) => console.error(err));
  setSession(state.session);
  feedEvents = state.events;
  feedEvents.forEach(addFeed);
  for (const ev of Object.values(state.avatars)) handle(ev, false);
  showScreenshot(state.screenshot);
}

const following = () => !pinned && $("auto").checked;

/** Ricarica dal server la sessione mostrata (in automatico: la più rilevante): dopo una riconnessione o un cambio di pianta. */
const resync = () => load(following() ? null : pinned || current).catch((err) => console.error(err));

function onAgent(ev) {
  if (ev.session === current) {
    handle(ev);
    return;
  }
  // In automatico si passa a un'altra sessione solo se quella mostrata non è più in corso:
  // con più sessioni in parallelo la vista non rimbalza, le altre si seguono dalla sala controllo.
  const shown = sessions[current];
  if (following() && ["session_start", "start"].includes(ev.phase) && (!shown || !isActive(shown))) {
    load(ev.session).catch(() => connected(false));
  }
}

function setSession(s) {
  $("project").textContent = s.project || "—";
  $("session").textContent = s.session || "Nessuna sessione aperta";
  Traduttore.metti($("task"), s.task || "");
  if (s.cycle) { $("cycle").hidden = false; $("cycle").textContent = `ciclo ${s.cycle}`; }
  const status = $("status");
  status.hidden = !s.status;
  status.textContent = s.pubblicazione || s.status || "";
  status.className = `pill status ${STATUS_CLASS[s.status] || ""}`;
  const models = Object.entries(s.models || {}).sort((a, b) => b[1] - a[1]).map(([m, n]) => `${m} ×${n}`).join(" · ");
  $("stats").textContent = s.session
    ? `🧠 ${s.llm_calls || 0} chiamate · ${tokens(s.prompt_tokens)} token in · ${tokens(s.completion_tokens)} out`
      + (s.fallbacks ? ` · ${s.fallbacks} fallback` : "") + (s.errors ? ` · ⛔ ${s.errors} errori` : "")
      + (models ? ` · ${models}` : "")
    : "";
  const pr = $("pr");
  const prUrl = safeHttps(s.pr_url);
  pr.hidden = !prUrl;
  if (prUrl) pr.href = prUrl;
  else pr.removeAttribute("href");
}

/** Un evento dal vivo entra in fila: cronaca e omini lo mostrano insieme, al suo turno. */
function handle(ev, animate = true) {
  if (!animate) return show(ev, false);   // stato iniziale: tutto fermo, subito
  const gen = generation;
  pending++;
  stage = stage.then(async () => {
    if (gen !== generation) return;
    const hurry = pending > BACKLOG || document.hidden;
    if (ev.phase === "start" && SQUAD_NODES[ev.node]) {
      if (lastSquad && lastSquad !== ev.avatar && !hurry) await handoff(lastSquad, ev.avatar);
      lastSquad = null;
    }
    if (ev.phase === "start" && arrivals[ev.avatar] && !hurry) await arrivals[ev.avatar];
    if (ev.phase === "start") delete arrivals[ev.avatar];
    if (gen !== generation || feedEvents.some((e) => e.id === ev.id)) return;  // già mostrato dal caricamento
    feedEvents.push(ev);
    if (feedEvents.length > 2000) feedEvents.shift();
    addFeed(ev);
    show(ev, !hurry);
    if (ev.phase === "start" && !hurry) await sleep(1500);  // il tempo di vederlo al lavoro
    // "Segui" mostra solo sessioni aperte: a fine sessione passa a un'altra aperta, o all'ufficio vuoto.
    if (ev.phase === "session_end" && following()) setTimeout(() => load(null).catch(() => connected(false)), 6000);
  }).catch(() => {}).finally(() => { if (gen === generation) pending--; });
}

function show(ev, walk) {
  if (ev.cycle) { $("cycle").hidden = false; $("cycle").textContent = `ciclo ${ev.cycle}`; }
  if (ev.phase === "route" && walk) deliver(ev.node, ev.next);
  const a = avatars[ev.avatar];
  if (!a) return;
  const label = NODE_LABEL[ev.node] || "";
  if (ev.phase === "start") {
    setWorking(a, true);
    // Sotto l'omino il nome, più il passo solo se non è il suo di sempre (es. "Dev · Context Builder").
    a.el.querySelector(".tag").textContent = MAIN_NODE[a.id] === ev.node ? ROLES[a.id].name : `${ROLES[a.id].name} · ${label}`;
    say(a, ev.text, "", label);
    setCard(a, `al lavoro · ${label}`, ev.text, true);
  } else if (ev.phase === "say" || ev.phase === "tool") {
    say(a, ev.text, "", label);
    setCard(a, `al lavoro · ${label}`, ev.text, true);
  } else if (ev.phase === "llm") {
    a.card.querySelector(".model").textContent = ev.ok === false ? ev.text : `${ev.model}${ev.provider ? " · " + ev.provider : ""}`;
  } else if (ev.phase === "end") {
    setWorking(a, false);
    if (SQUAD_NODES[ev.node]) lastSquad = a.id;
    a.el.querySelector(".tag").textContent = ROLES[a.id].name;
    const kind = ev.approved === true ? "ok" : ev.approved === false ? "err" : "";
    say(a, ev.text, kind, label);
    setCard(a, `finito · ${label}${ev.seconds ? ` · ${ev.seconds}s` : ""}`, ev.text, false);
    if (walk && NEXT_NODE[ev.node]) deliver(ev.node, NEXT_NODE[ev.node]);
  } else if (ev.phase === "error") {
    setWorking(a, false);
    a.el.classList.remove("error"); void a.el.offsetWidth; a.el.classList.add("error");
    say(a, ev.text, "err", label);
    setCard(a, "errore", ev.text, false);
  }
}

// --- Dettaglio di un evento ---------------------------------------------------------------

function diffHtml(diff) {
  return diff.split("\n").map((line) => {
    const cls = line.startsWith("+") && !line.startsWith("+++") ? "add"
      : line.startsWith("-") && !line.startsWith("---") ? "del"
      : line.startsWith("@@") ? "hunk" : line.startsWith("diff ") ? "file" : "";
    return `<span class="${cls}">${escapeHtml(line)}</span>`;
  }).join("\n");
}

function section(title, html) {
  return html ? `<h4>${escapeHtml(title)}</h4>${html}` : "";
}

async function openDetail(id, session) {
  let ev;
  try {
    ev = await (await fetch(`/api/event?${new URLSearchParams({ id, session: session || "" })}`)).json();
  } catch (err) {
    return;
  }
  const meta = [
    ev.model && `modello <b>${escapeHtml(ev.model)}</b>${ev.provider ? ` via ${escapeHtml(ev.provider)}` : ""}`,
    ev.prompt_tokens != null && ev.phase === "llm"
      && `${escapeHtml(ev.prompt_tokens)}→${escapeHtml(ev.completion_tokens)} token · ${escapeHtml(ev.seconds)}s`,
    ev.seconds && ev.phase === "end" && `durata ${escapeHtml(ev.seconds)}s`,
    ev.cycle && `ciclo ${escapeHtml(ev.cycle)}`,
    ev.next && `prossimo: ${escapeHtml(NODE_LABEL[ev.next] || ev.next)}`,
    safeHttps(ev.pr_url) && `<a href="${escapeHtml(safeHttps(ev.pr_url))}" target="_blank" rel="noopener noreferrer">Pull Request</a>`,
    ev.rebuilt && "ricostruito dai checkpoint (senza chiamate ai modelli)",
  ].filter(Boolean).join(" · ");
  const files = (ev.files || []).map((f) => typeof f === "string"
    ? `<li>${escapeHtml(f)}</li>`
    : `<li>${escapeHtml(f.path)} <span class="add">+${escapeHtml(f.added)}</span> <span class="del">-${escapeHtml(f.removed)}</span></li>`).join("");
  const tests = ev.tests ? `<p>${ev.tests.passed ? "✅ superati" : "❌ falliti"}${ev.tests.command ? ` · <code>${escapeHtml(ev.tests.command)}</code>` : ""}`
    + `${ev.tests.skipped ? ` · ${escapeHtml(ev.tests.skipped)}` : ""}${ev.tests.note ? ` · ${escapeHtml(ev.tests.note)}` : ""}</p>`
    + (ev.tests.output ? `<pre>${escapeHtml(ev.tests.output)}</pre>` : "") : "";
  const sonar = ev.sonar ? `<p>Quality Gate <b>${escapeHtml(ev.sonar.quality_gate ?? (ev.sonar.skipped ? "saltato" : "n/d"))}</b>`
    + `${ev.sonar.bugs != null ? ` · bug ${escapeHtml(ev.sonar.bugs)} · vulnerabilità ${escapeHtml(ev.sonar.vulnerabilities)}` : ""}`
    + `${ev.sonar.skipped ? ` · ${escapeHtml(ev.sonar.skipped)}` : ""}</p>`
    + `<ul>${(ev.sonar.failed_conditions || []).map((c) => `<li>${escapeHtml(c.metric)} = ${escapeHtml(c.actual)} (soglia ${escapeHtml(c.comparator)} ${escapeHtml(c.threshold)})</li>`).join("")}`
    + `${(ev.sonar.issues || []).map((i) => `<li>${escapeHtml(i.type)} ${escapeHtml(i.severity)} ${escapeHtml(i.file)}:${escapeHtml(i.line)} ${escapeHtml(i.message)}</li>`).join("")}</ul>` : "";
  const box = document.createElement("div");
  box.className = "modal";
  box.innerHTML = `<article role="dialog" aria-modal="true">
      <header><b>${escapeHtml(PHASE_ICON[ev.phase] || "")} ${escapeHtml(eventLabel(ev))}</b>
        <span>${clock(ev.ts)} · ${escapeHtml(ev.session)}</span><button type="button" class="close" aria-label="Chiudi">✕</button></header>
      <p class="meta">${meta}</p>
      <p>${escapeHtml(Traduttore.tr(ev.text))}</p>
      ${Traduttore.tr(ev.text) !== ev.text ? `<details class="orig"><summary>Mostra originale</summary><pre>${escapeHtml(ev.text)}</pre></details>` : ""}
      ${section("Parole chiave", (ev.keywords || []).length ? `<p>${escapeHtml(ev.keywords.join(", "))}</p>` : "")}
      ${section("File", files && `<ul>${files}</ul>`)}
      ${section("Errore nelle modifiche", ev.edit_error && `<p>${escapeHtml(ev.edit_error)}</p>`)}
      ${section("Test", tests)}
      ${section("SonarCloud", sonar)}
      ${section(ev.phase === "llm" ? "Tentativi falliti prima" : "Testo completo", ev.detail && `<pre>${escapeHtml(ev.detail)}</pre>`)}
      ${section("Diff", ev.diff && `<pre class="diff">${diffHtml(ev.diff)}</pre>`)}
      ${ev.prompt ? `<h4>Prompt e risposta</h4><button type="button" class="load-prompt">Mostra il prompt completo inviato al modello</button><div class="prompt"></div>` : ""}
    </article>`;
  box.querySelector(".load-prompt")?.addEventListener("click", async (e) => {
    e.target.disabled = true;
    const query = new URLSearchParams({ session: ev.session, name: ev.prompt.replace(/^llm\//, "") });
    const record = await (await fetch(`/api/prompt?${query}`)).json();
    const text = (content) => typeof content === "string" ? content : JSON.stringify(content, null, 1);
    box.querySelector(".prompt").innerHTML = (record.messages || []).map((m) =>
      `<h5>${escapeHtml(m.role)}</h5><pre>${escapeHtml(text(m.content))}</pre>`).join("")
      + `<h5>risposta</h5><pre>${escapeHtml(record.response || "")}</pre>`
      + ((record.tool_calls || []).length ? `<h5>tool chiamati</h5><pre>${escapeHtml(text(record.tool_calls))}</pre>` : "");
    e.target.remove();
  });
  const close = () => box.remove();
  box.addEventListener("click", (e) => { if (e.target === box) close(); });
  box.querySelector(".close").addEventListener("click", close);
  document.addEventListener("keydown", function esc(e) {
    if (e.key === "Escape") { close(); document.removeEventListener("keydown", esc); }
  });
  document.body.appendChild(box);
  box.querySelector(".close").focus();
}

function showScreenshot(info) {
  const img = $("shot");
  if (!info) {
    img.hidden = true; img.removeAttribute("src");
    $("noshot").hidden = false; $("shot-info").textContent = "";
    return;
  }
  const session = info.session;
  const mtime = info.mtime;
  if (!session) {
    img.hidden = true;
    $("noshot").style.display = "";
    return;
  }
  const url = `/shot/${encodeURIComponent(session)}?v=${encodeURIComponent(String(mtime))}`;
  if (img.getAttribute("src") === url) return;
  img.src = url;
  img.hidden = false;
  $("noshot").hidden = true;
  $("shot-info").textContent = `${session} · ${clock(mtime)}`;
  const box = $("qa-screen");
  box.classList.remove("flash"); void box.offsetWidth; box.classList.add("flash");
}

// --- Animazione dei passi e della tastiera -----------------------------------------------

let tick = 0;
setInterval(() => {
  tick++;
  for (const a of Object.values(avatars)) {
    let legs = "stand", arms = null, blink = false;
    if (a.mode === "walk") legs = tick % 4 < 2 ? "walkA" : "walkB";
    else if (a.mode === "work") arms = tick % 6 < 3 ? "typeA" : "typeB";
    else blink = (tick + a.id.length * 7) % 40 === 0;
    const key = `${legs}${arms}${blink}${a.flip}`;
    if (a.frame === key) continue;
    a.frame = key;
    a.el.querySelector(".body").innerHTML = spriteSVG(a.id, legs, arms, blink).replace('class="sprite"', `class="sprite${a.flip ? " flip" : ""}"`);
  }
}, 90);

// --- Avvio -----------------------------------------------------------------------------

Object.keys(ROLES).forEach(createAvatar);

$("shot").addEventListener("click", () => {
  const zoom = document.createElement("div");
  zoom.className = "zoom";
  zoom.innerHTML = `<img alt="Screenshot ingrandito">`;
  zoom.firstChild.src = $("shot").src;
  zoom.addEventListener("click", () => zoom.remove());
  document.body.appendChild(zoom);
});

function connected(on) {
  $("dot").className = `dot ${on ? "on" : "off"}`;
  $("conn").textContent = on ? "in diretta" : "ufficio scollegato, riprovo…";
}

$("auto").checked = !pinned;
$("auto").addEventListener("change", (e) => {
  if (!e.target.checked) { pinned = current; return; }
  pinned = null;
  const url = new URL(location.href);
  url.searchParams.delete("session");
  history.replaceState(null, "", url);
  load(null).catch(() => connected(false));
});
for (const button of document.querySelectorAll("[data-filter]")) {
  button.addEventListener("click", () => {
    roomFilter = button.dataset.filter;
    document.querySelectorAll("[data-filter]").forEach((b) => b.setAttribute("aria-pressed", b === button));
    renderRoom();
  });
}
$("status-filter").addEventListener("change", (e) => { statusFilter = e.target.value; renderRoom(); });
$("search").addEventListener("input", renderRoom);

// --- Tab Ordini: un ordine per ogni avvio della sessione, con la spunta del suo esito -----------
const ORDER_MARK = { ok: ["✔", "approvato o finito"], ko: ["✘", "interrotto o non approvato"], wip: ["●", "in corso"], wait: ["○", "in attesa"] };
let tab = "feed";
let lastOrders = "";

function logLinks() {
  const base = current ? `/api/log?session=${encodeURIComponent(current)}` : "";
  for (const [id, query] of [["log-txt", "&format=txt"], ["log-raw", ""]]) {
    $(id).hidden = !current;
    if (current) $(id).href = base + query;
  }
}

async function loadOrders() {
  logLinks();
  if (tab !== "orders" || !current) { $("orders").replaceChildren(); $("orders-empty").hidden = !!current; return; }
  const asked = current;
  const list = await (await fetch(apiUrl("/api/orders", asked))).json();
  if (asked !== current) return;
  const signature = asked + JSON.stringify(list);
  if (signature === lastOrders) return;   // niente da ridisegnare: non chiude i dettagli aperti
  lastOrders = signature;
  const mark = (state) => ORDER_MARK[state] || ORDER_MARK.wip;
  const detailsOf = (summary, body) => {
    const d = document.createElement("details");
    const sm = document.createElement("summary");
    const pre = document.createElement("pre");
    sm.textContent = summary;
    pre.textContent = body;
    d.append(sm, pre);
    return d;
  };
  $("orders").replaceChildren(...list.map((o, i) => {
    const li = document.createElement("li");
    li.className = `order ${o.state}`;
    li.innerHTML = '<span class="mark"></span><div class="what"></div>';
    li.querySelector(".mark").textContent = mark(o.state)[0];
    li.querySelector(".mark").title = mark(o.state)[1];
    const what = li.querySelector(".what");
    const full = o.task || "(senza testo)";
    const brief = o.title || full;   // la sintesi la scrive il server (frase intera); il testo completo è nel dettaglio
    what.append(detailsOf(`Ordine ${i + 1}: ${brief} · ${ago(o.ended || o.started)}`, full));
    if (o.steps.length) {
      const ul = document.createElement("ul");
      ul.className = "steps";
      ul.replaceChildren(...o.steps.map((st, n) => {
        const item = document.createElement("li");
        item.className = st.state;
        item.innerHTML = '<span class="mark"></span><div></div>';
        item.querySelector(".mark").textContent = mark(st.state)[0];
        item.querySelector(".mark").title = mark(st.state)[1];
        const box = item.querySelector("div");
        const head = document.createElement("div");
        Traduttore.metti(head, st.title, `${n + 1}. `);
        const meta = document.createElement("div");
        meta.className = "meta";
        meta.textContent = `${st.label}${st.cycle ? ` · ciclo ${st.cycle}` : ""}${st.tries > 1 ? ` · ${st.tries} tentativi` : ""}`;
        box.append(head, meta);
        if (st.text) box.append(detailsOf("Compito completo", st.text));
        if (st.checks) box.append(detailsOf("Test e Sonar", st.checks));
        if (st.verdict) box.append(detailsOf("Verdetto del QA", st.verdict));
        return item;
      }));
      what.append(ul);
    }
    return li;
  }));
  $("orders-empty").hidden = list.length > 0;
}

// --- Tab File: quello che la casa ha prodotto in questa sessione, con anteprima e download ------
let lastFiles = "";

function fileSize(n) {
  if (n < 1024) return `${n} byte`;
  return n < 1048576 ? `${(n / 1024).toFixed(1).replace(".", ",")} KB` : `${(n / 1048576).toFixed(1).replace(".", ",")} MB`;
}

async function loadFiles() {
  if (tab !== "files" || !current) { $("files").replaceChildren(); $("files-empty").hidden = !!current; return; }
  const asked = current;
  if (!/^[A-Za-z0-9_.-]{1,120}$/.test(asked)) return;
  const list = await (await fetch(`/api/files?session=${encodeURIComponent(asked)}`)).json();
  if (asked !== current) return;
  const signature = asked + JSON.stringify(list);
  if (signature === lastFiles) return;   // niente da ridisegnare: non chiude le anteprime aperte
  lastFiles = signature;
  const url = (f, extra = "") => `/api/file?session=${encodeURIComponent(asked)}&path=${encodeURIComponent(f.path)}${extra}`;
  $("files").replaceChildren(...list.map((f) => {
    const li = document.createElement("li");
    li.className = "order file";
    const d = document.createElement("details");
    const sm = document.createElement("summary");
    sm.textContent = `${f.area === "progetto" ? "Progetto" : "Sessione"}: ${f.path} · ${f.kind} · ${fileSize(f.size)} · ${ago(f.mtime)}`;
    d.append(sm);
    if (f.preview) {
      let loaded = false;
      d.addEventListener("toggle", async () => {
        if (!d.open || loaded) return;
        loaded = true;
        if (f.preview === "image") {
          const img = document.createElement("img");
          img.src = url(f);
          img.alt = f.name;
          img.style.maxWidth = "100%";
          d.append(img);
        } else {
          const pre = document.createElement("pre");
          pre.textContent = "Carico l'anteprima…";
          d.append(pre);
          try { pre.textContent = await (await fetch(url(f))).text(); } catch { pre.textContent = "Anteprima non disponibile."; }
        }
      });
    }
    const link = document.createElement("a");
    link.href = url(f, "&download=1");
    link.textContent = "Scarica";
    link.download = f.name;
    link.style.marginLeft = "0.5rem";
    li.append(d, link);
    return li;
  }));
  $("files-empty").hidden = list.length > 0;
}

for (const button of document.querySelectorAll("[data-tab]")) {
  button.addEventListener("click", () => {
    tab = button.dataset.tab;
    lastOrders = "";
    lastFiles = "";
    document.querySelectorAll("[data-tab]").forEach((b) => b.setAttribute("aria-pressed", b === button));
    $("tab-feed").hidden = tab !== "feed";
    $("tab-orders").hidden = tab !== "orders";
    $("tab-files").hidden = tab !== "files";
    $("tab-claude").hidden = tab !== "claude";
    loadClaude().catch((err) => console.error(err));
    loadOrders().catch((err) => console.error(err));
  loadFiles().catch((err) => console.error(err));
    loadFiles().catch((err) => console.error(err));
  });
}
$("show-llm").addEventListener("change", () => {
  $("feed").replaceChildren();
  feedEvents.forEach(addFeed);
});
const CLAUDE_MARK = { lavora: "●", attesa: "◐", ferma: "○" };
async function loadClaude() {
  if (tab !== "claude") return;
  loadPublishing().catch(() => {});
  if (!$("claude-filter")) {
    const sel = document.createElement("select");
    sel.id = "claude-filter";
    for (const v of ["tutte", "lavora", "attesa", "ferma"]) sel.add(new Option(v, v));
    sel.addEventListener("change", () => { claudeFilter = sel.value; lastClaude = ""; loadClaude().catch(() => {}); });
    $("claude").before(sel);
  }
  const all = await datoVero("/api/claude");
  const rank = { lavora: 0, attesa: 1, ferma: 2 };
  const list = all.filter((s) => claudeFilter === "tutte" || s.stato === claudeFilter)
    .sort((a, b) => rank[a.stato] - rank[b.stato] || a.secondi - b.secondi);
  const signature = claudeFilter + JSON.stringify(list);
  if (signature === lastClaude) return;
  lastClaude = signature;
  $("claude").replaceChildren(...list.map((s) => {
    const li = document.createElement("li");
    li.className = s.stato === "lavora" ? "wip" : s.stato === "attesa" ? "" : "ko";
    const mark = document.createElement("span"); mark.className = "mark"; mark.textContent = CLAUDE_MARK[s.stato] || "○";
    const what = document.createElement("span"); what.className = "what";
    const title = document.createElement("strong"); title.textContent = s.cartella;
    what.append(title, document.createElement("br"), s.strumento || s.risposta || "—");
    if (s.richiesta) { const ask = document.createElement("small"); ask.textContent = ` ← ${s.richiesta}`; what.append(document.createElement("br"), ask); }
    const when = document.createElement("span"); when.className = "when";
    when.textContent = s.secondi < 60 ? `${s.secondi}s fa` : s.secondi < 3600 ? `${Math.round(s.secondi / 60)} min fa` : `${Math.round(s.secondi / 3600)} h fa`;
    li.append(mark, what, when);
    return li;
  }));
  $("claude-empty").hidden = list.length > 0;
}
function plainList(id, rows) {
  $(id).replaceChildren(...rows.map(([mark, text, when]) => {
    const li = document.createElement("li");
    const m = document.createElement("span"); m.className = "mark"; m.textContent = mark;
    const w = document.createElement("span"); w.className = "what"; w.textContent = text;
    const t = document.createElement("span"); t.className = "when"; t.textContent = when || "";
    li.append(m, w, t);
    return li;
  }));
}
async function loadPublishing() {
  const p = await datoVero("/api/pubblicazione");
  $("publish-lock").textContent = p.lock
    ? `Sta pubblicando: ${p.lock.tema || "?"} (da ${p.lock.da || "?"})`
    : "Nessuno sta pubblicando in questo momento.";
  plainList("publish-queue", p.coda.map((q) => [q.in_corso ? "▶" : "⏳", `${q.tema}: ${q.commit} commit da pubblicare${q.modifiche ? `, ${q.modifiche} file non committati` : ""}`, q.in_corso ? "in corso" : "in coda"]));
  plainList("publish-prs", (p.pr_aperte || []).map((r) => [r.motivo ? "⚠" : "✔", `PR ${r.numero}${r.bozza ? " (bozza)" : ""}: ${r.titolo}`, r.motivo || "a posto"]));
  plainList("publish-commits", p.commit.map((c) => ["✔", `${c.titolo} (${c.autore})`, c.quando]));
}
let lastClaude = "";
let claudeFilter = "tutte";
setInterval(() => loadClaude().catch(() => {}), 5000);
setInterval(renderRoom, 15000); // aggiorna "x min fa" e lo stato "ferma?"

async function start() {
  try {
    await load(pinned);
  } catch (err) {
    console.error(err);
    connected(false);
  }
  const source = new EventSource("/api/events");
  let broken = false;
  source.onopen = () => {
    connected(true);
    if (broken) resync().catch((err) => console.error(err));   // dopo una disconnessione (o un riavvio dell'ufficio) si riparte dallo stato vero
    broken = false;
  };
  source.onerror = () => { connected(false); broken = true; };
  source.addEventListener("reset", resync);
  // Se l'ufficio è stato aggiornato (codice della pagina cambiato) la pagina si ricarica da sola,
  // così non resta mai una versione vecchia aperta con stati vecchi.
  let version = null;
  source.addEventListener("hello", (msg) => {
    const dati = JSON.parse(msg.data);
    const seen = dati.version;
    if ($("versione") && dati.aggiornata) $("versione").textContent = `Versione della pagina: ${dati.aggiornata}`;
    if (version && seen !== version) location.reload();
    version = seen;
  });
  source.addEventListener("all_sessions", (msg) => allSessions(JSON.parse(msg.data)));
  source.addEventListener("agent", (msg) => onAgent(JSON.parse(msg.data)));
  source.addEventListener("sessions", (msg) => noteSessions(JSON.parse(msg.data)));
  source.addEventListener("screenshot", (msg) => {
    const info = JSON.parse(msg.data);
    if (sessions[info.session]) sessions[info.session].shot = info;
    if (info.session === current) showScreenshot(info);
  });
}

start().catch((err) => console.error(err));

// Girando il telefono (o allargando la finestra) cambia la pianta: gli omini tornano alla loro scrivania.
// Si ricarica la sessione mostrata (load rimette a posto gli omini e poi riempie di nuovo cronaca, schede e compito):
// un resetOffice da solo lascerebbe la pagina vuota fino al prossimo clic sulla sessione.
PHONE_QUERY.addEventListener("change", () => load(current).catch((err) => console.error(err)));

$("traduttore").addEventListener("click", () => Traduttore.imposta(!Traduttore.acceso()));
Traduttore.ridisegna();
