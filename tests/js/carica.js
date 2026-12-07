"use strict";
// Browser finto per le prove: carica un programma di templates/office in un contesto vm e lo fa misurare da node.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const RADICE = path.resolve(__dirname, "..", "..");

class Evento {
  constructor(tipo, extra = {}) { this.type = tipo; this.defaultPrevented = false; Object.assign(this, extra); }
  preventDefault() { this.defaultPrevented = true; }
  stopPropagation() {}
}

function corrisponde(el, sel) {
  sel = sel.trim();
  if (!sel || !el.tagName) return false;
  const re = /(#[\w-]+|\.[\w-]+|\[[^\]]+\]|^[a-zA-Z][\w-]*)/g;
  const pezzi = sel.match(re) || [];
  return pezzi.every((p) => {
    if (p[0] === "#") return el.id === p.slice(1);
    if (p[0] === ".") return el.classList.contains(p.slice(1));
    if (p[0] === "[") {
      const m = /^\[([\w-]+)(?:=["']?([^"'\]]*)["']?)?\]$/.exec(p);
      if (!m) return false;
      return m[2] === undefined ? el.hasAttribute(m[1]) : el.getAttribute(m[1]) === m[2];
    }
    return el.tagName.toLowerCase() === p.toLowerCase();
  });
}

class Nodo {
  constructor(tagName, doc) {
    this.tagName = tagName ? tagName.toUpperCase() : "";
    this.ownerDocument = doc;
    this.children = [];
    this.parentNode = null;
    this.attributes = {};
    this.style = { setProperty(k, v) { this[k] = v; } };
    this.dataset = {};
    this.listeners = {};
    this._testo = "";
    this.id = "";
    this.value = "";
    this.checked = false;
    this.disabled = false;
    this.hidden = false;
    const sé = this;
    const set = new Set();
    this.classList = {
      add: (...c) => c.forEach((x) => set.add(x)),
      remove: (...c) => c.forEach((x) => set.delete(x)),
      toggle: (c, forza) => { const vuole = forza === undefined ? !set.has(c) : forza; vuole ? set.add(c) : set.delete(c); return vuole; },
      contains: (c) => set.has(c),
      get _set() { return set; },
    };
    Object.defineProperty(this, "className", {
      get: () => Array.from(set).join(" "),
      set: (v) => { set.clear(); String(v).split(/\s+/).filter(Boolean).forEach((x) => set.add(x)); },
    });
    this.sé = sé;
  }
  get textContent() { return this._testo + this.children.map((c) => (c.nodeType === 3 ? c.data : c.textContent)).join(""); }
  set textContent(v) { this.children.forEach((c) => { c.parentNode = null; }); this.children = []; this._testo = String(v); }
  set innerHTML(v) {
    this.children.forEach((c) => { c.parentNode = null; });
    this.children = []; this._testo = ""; this._html = String(v);
    const pila = [this];
    const VUOTI = new Set(["img", "br", "input", "hr"]);
    for (const m of String(v).matchAll(/<(\/?)([a-zA-Z][\w-]*)([^>]*?)(\/?)>|([^<]+)/g)) {
      const cima = pila[pila.length - 1];
      if (m[5] !== undefined) { cima._aggiungi(this.ownerDocument.createTextNode(m[5])); continue; }
      if (m[1]) { if (pila.length > 1) pila.pop(); continue; }
      const el = this.ownerDocument.createElement(m[2]);
      for (const a of m[3].matchAll(/([\w-]+)(?:="([^"]*)")?/g)) el.setAttribute(a[1], a[2] === undefined ? "" : a[2]);
      cima._aggiungi(el);
      if (!m[4] && !VUOTI.has(m[2].toLowerCase())) pila.push(el);
    }
  }
  get innerHTML() { return this._html === undefined ? this.textContent : this._html; }
  get firstChild() { return this.children[0] || null; }
  get lastChild() { return this.children[this.children.length - 1] || null; }
  get nextSibling() { const f = this.parentNode ? this.parentNode.children : []; return f[f.indexOf(this) + 1] || null; }
  get childElementCount() { return this.children.filter((c) => c.nodeType !== 3).length; }
  get isConnected() { let n = this; while (n.parentNode) n = n.parentNode; return n === this.ownerDocument.documentElement; }
  _aggiungi(n, dove) {
    if (typeof n === "string") { n = this.ownerDocument.createTextNode(n); }
    if (n.parentNode) n.parentNode.children.splice(n.parentNode.children.indexOf(n), 1);
    n.parentNode = this;
    if (dove === "inizio") this.children.unshift(n); else this.children.push(n);
    return n;
  }
  append(...n) { n.forEach((x) => this._aggiungi(x)); }
  prepend(...n) { n.reverse().forEach((x) => this._aggiungi(x, "inizio")); }
  appendChild(n) { return this._aggiungi(n); }
  insertBefore(n, rif) {
    if (n.parentNode) n.parentNode.children.splice(n.parentNode.children.indexOf(n), 1);
    n.parentNode = this;
    const i = rif ? this.children.indexOf(rif) : -1;
    if (i < 0) this.children.push(n); else this.children.splice(i, 0, n);
    return n;
  }
  replaceChildren(...n) { this.children.forEach((c) => { c.parentNode = null; }); this.children = []; this._testo = ""; n.forEach((x) => this._aggiungi(x)); }
  removeChild(n) { const i = this.children.indexOf(n); if (i >= 0) { this.children.splice(i, 1); n.parentNode = null; } return n; }
  add(n) { this.append(n); }
  before(n) { const p = this.parentNode; if (p) { if (n.parentNode) n.parentNode.removeChild(n); n.parentNode = p; p.children.splice(p.children.indexOf(this), 0, n); } }
  after(n) { const p = this.parentNode; if (p) { if (n.parentNode) n.parentNode.removeChild(n); n.parentNode = p; p.children.splice(p.children.indexOf(this) + 1, 0, n); } }
  remove() { if (this.parentNode) this.parentNode.removeChild(this); }
  setAttribute(k, v) { this.attributes[k] = String(v); if (k === "id") this.id = String(v); if (k === "class") this.className = v; }
  getAttribute(k) { return k in this.attributes ? this.attributes[k] : null; }
  hasAttribute(k) { return k in this.attributes; }
  removeAttribute(k) { delete this.attributes[k]; }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  removeEventListener(t, f) { this.listeners[t] = (this.listeners[t] || []).filter((x) => x !== f); }
  dispatchEvent(e) { e.target = e.target || this; (this.listeners[e.type] || []).slice().forEach((f) => f.call(this, e)); return !e.defaultPrevented; }
  click() { this.dispatchEvent(new Evento("click")); }
  focus() { this.focused = true; }
  blur() { this.focused = false; }
  scrollIntoView() {}
  getBoundingClientRect() { return this.rect || { left: 0, top: 0, right: 0, bottom: 0, width: 0, height: 0 }; }
  contains(n) { while (n) { if (n === this) return true; n = n.parentNode; } return false; }
  closest(sel) { let n = this; while (n && n.tagName) { if (sel.split(",").some((s) => corrisponde(n, s))) return n; n = n.parentNode; } return null; }
  matches(sel) { return sel.split(",").some((s) => corrisponde(this, s)); }
  querySelectorAll(sel) {
    const trovati = [];
    const scorri = (n) => (n.children || []).forEach((c) => { if (c.tagName && sel.split(",").some((s) => this._regola(c, s))) trovati.push(c); scorri(c); });
    scorri(this);
    return trovati;
  }
  _regola(el, sel) {
    const parti = sel.trim().split(/\s+/);
    if (!corrisponde(el, parti[parti.length - 1])) return false;
    let n = el.parentNode;
    for (let i = parti.length - 2; i >= 0; i--) {
      while (n && !corrisponde(n, parti[i])) n = n.parentNode;
      if (!n) return false;
      n = n.parentNode;
    }
    return true;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
  getElementsByTagName(t) { return this.querySelectorAll(t); }
}

class Testo { constructor(d) { this.data = String(d); this.nodeType = 3; this.parentNode = null; } get textContent() { return this.data; } }

function creaDocumento() {
  const doc = { listeners: {}, readyState: "complete", scripts: [] };
  doc.createElement = (t) => new Nodo(t, doc);
  doc.createTextNode = (t) => new Testo(t);
  doc.documentElement = new Nodo("html", doc);
  doc.body = new Nodo("body", doc);
  doc.head = new Nodo("head", doc);
  doc.documentElement.append(doc.head, doc.body);
  doc.getElementById = (id) => doc.documentElement.querySelector(`#${id}`);
  doc.querySelector = (s) => doc.documentElement.querySelector(s);
  doc.querySelectorAll = (s) => doc.documentElement.querySelectorAll(s);
  doc.addEventListener = (t, f) => { (doc.listeners[t] = doc.listeners[t] || []).push(f); };
  doc.removeEventListener = () => {};
  doc.dispatchEvent = (e) => { (doc.listeners[e.type] || []).forEach((f) => f(e)); };
  return doc;
}

/** Costruisce il browser finto. Opzioni: html (funzione che riempie il documento), risposte {url: dati}, extra. */
function browser({ prepara, risposte = {}, extra = {} } = {}) {
  const doc = creaDocumento();
  const chiamate = [];
  const timer = [];
  const intervalli = [];
  const finestra = {
    document: doc,
    console,
    Evento,
    Nodo,
    chiamate,
    timer,
    intervalli,
    listeners: {},
    location: { href: "http://localhost/", search: "", hash: "", reload() { finestra.ricaricata = true; }, pathname: "/" },
    navigator: { userAgent: "prova", clipboard: { writeText: async () => {} } },
    localStorage: { _d: {}, getItem(k) { return k in this._d ? this._d[k] : null; }, setItem(k, v) { this._d[k] = String(v); }, removeItem(k) { delete this._d[k]; } },
    matchMedia: () => ({ matches: false, addEventListener() {} }),
    performance: { getEntriesByType: () => [], now: () => 0 },
    setTimeout: (f, ms) => { timer.push({ f, ms }); return timer.length; },
    clearTimeout() {},
    setInterval: (f, ms) => { intervalli.push({ f, ms }); return intervalli.length; },
    clearInterval() {},
    requestAnimationFrame: (f) => { f(0); return 1; },
    fetch: async (url, opzioni) => {
      chiamate.push({ url, opzioni });
      const chiave = String(url).split("?")[0];
      const r = risposte[chiave];
      if (r instanceof Error) throw r;
      const dati = typeof r === "function" ? r(url, opzioni) : r;
      return { ok: dati !== undefined && dati !== null && dati.__ko !== true, status: dati && dati.__ko ? 500 : 200,
        json: async () => (dati === undefined ? {} : dati), text: async () => JSON.stringify(dati === undefined ? {} : dati) };
    },
    addEventListener(t, f, opzioni) { (finestra.listeners[t] = finestra.listeners[t] || []).push(f); (finestra.ascolti = finestra.ascolti || []).push({ tipo: t, opzioni }); },
    removeEventListener() {},
    dispatchEvent(e) { (finestra.listeners[e.type] || []).forEach((f) => f(e)); },
    MutationObserver: class { constructor(f) { this.f = f; finestra.osservatore = this; } observe(el, o) { this.el = el; this.o = o; } },
    confirm: () => true,
    URL,
    history: { replaceState() {} },
    AbortController: class { constructor() { this.signal = {}; } abort() { this.abortito = true; } },
    ErrorEvent: class extends Evento { constructor(t, init) { super(t, init); } },
    Option: function (testo, valore) { const o = doc.createElement("option"); o.textContent = testo; o.value = valore; return o; },
    EventSource: class { constructor(u) { this.url = u; finestra.fonte = this; } close() { this.chiuso = true; } },
    URLSearchParams, Promise, Map, Set, JSON, Math, Date, Number, String, Array, Object, Error, RegExp, encodeURIComponent, decodeURIComponent,
    ...extra,
  };
  finestra.window = finestra;
  finestra.self = finestra;
  if (prepara) prepara(doc, finestra);
  vm.createContext(finestra);
  return finestra;
}

function esegui(finestra, nome) {
  const file = path.join(RADICE, "templates", "office", nome);
  vm.runInContext(fs.readFileSync(file, "utf8"), finestra, { filename: file });
  return finestra;
}

/** Carica un programma con il browser finto. */
function carica(nome, opzioni = {}) {
  return esegui(browser(opzioni), nome);
}

/** Carica un programma «come modulo» (module.exports) e ne restituisce le funzioni. */
function modulo(nome, extra = {}) {
  const m = { exports: {} };
  const richiesti = (p) => JSON.parse(fs.readFileSync(path.join(RADICE, "templates", "office", p), "utf8"));
  esegui(browser({ extra: { module: m, require: richiesti, ...extra } }), nome);
  return m.exports;
}

/** Aspetta che le promesse in sospeso finiscano. */
const pausa = () => new Promise((r) => setImmediate(r));

/** Elemento con id dentro il documento finto. */
function con(doc, tag, id, padre) {
  const el = doc.createElement(tag);
  el.id = id;
  (padre || doc.body).append(el);
  return el;
}

module.exports = { modulo, carica, browser, esegui, pausa, con, Evento, Nodo, RADICE };
