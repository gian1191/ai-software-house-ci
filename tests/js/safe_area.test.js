"use strict";
// U31: sull'iPhone niente deve finire sotto la tacca o sotto la barra in basso.
// 1) la pagina deve dire al telefono che usa tutto lo schermo (viewport-fit=cover), altrimenti env(safe-area-inset-*) vale sempre 0;
// 2) ogni elemento fisso attaccato al bordo alto o basso deve lasciare il suo spazio con env(safe-area-inset-top/-bottom).
const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const { RADICE } = require("./carica");

const OFFICE = path.join(RADICE, "templates", "office");

// Eccezioni: selettori fissi che NON toccano un bordo con spazio proprio. Per ora nessuna.
// Ogni eccezione va scritta come «selettore: motivo».
const ECCEZIONI = {};

/** Dal testo di un foglio di stile all'elenco delle regole semplici {selettore, corpo} (senza commenti). */
function regole(css) {
  const pulito = css.replace(/\/\*[\s\S]*?\*\//g, "");
  const fuori = [];
  const re = /([^{}]+)\{([^{}]*)\}/g;
  let m;
  while ((m = re.exec(pulito))) fuori.push({ selettore: m[1].trim().replace(/\s+/g, " "), corpo: m[2] });
  return fuori;
}

/** Quali bordi tocca una regola fissa: alto e/o basso. */
function bordi(corpo) {
  const lati = new Set();
  if (/(^|[;\s])top\s*:\s*0(px)?\s*(;|$)/.test(corpo)) lati.add("top");
  if (/(^|[;\s])bottom\s*:\s*0(px)?\s*(;|$)/.test(corpo)) lati.add("bottom");
  if (/(^|[;\s])inset\s*:\s*0(px)?\s*(;|$)/.test(corpo)) { lati.add("top"); lati.add("bottom"); }
  return lati;
}

/** Se la regola è fissa e attaccata a un bordo senza env(safe-area-inset-<bordo>), torna il motivo; altrimenti null. */
function problema(selettore, corpo) {
  if (!/position\s*:\s*fixed/.test(corpo)) return null;
  if (Object.prototype.hasOwnProperty.call(ECCEZIONI, selettore)) return null;
  for (const lato of bordi(corpo)) {
    if (!corpo.includes(`env(safe-area-inset-${lato}`)) {
      return `${selettore}: è fisso e attaccato al bordo «${lato}» ma non usa env(safe-area-inset-${lato}): sull'iPhone finirebbe sotto la tacca o la barra.`;
    }
  }
  return null;
}

test("safe_area: il meta viewport di index.html contiene viewport-fit=cover", () => {
  const html = fs.readFileSync(path.join(OFFICE, "index.html"), "utf8");
  const m = /<meta[^>]*name="viewport"[^>]*>/.exec(html);
  assert.ok(m, "index.html non ha il meta viewport");
  assert.match(m[0], /viewport-fit=cover/);
});

test("safe_area: ogni regola fissa attaccata al bordo alto o basso usa env(safe-area-inset-*)", () => {
  const fogli = fs.readdirSync(OFFICE).filter((n) => n.endsWith(".css"));
  assert.ok(fogli.length > 0);
  let fisse = 0;
  for (const foglio of fogli) {
    for (const { selettore, corpo } of regole(fs.readFileSync(path.join(OFFICE, foglio), "utf8"))) {
      if (/position\s*:\s*fixed/.test(corpo)) fisse += 1;
      const sbagliato = problema(`${foglio} ${selettore}`, corpo);
      assert.strictEqual(sbagliato, null, sbagliato || "");
    }
  }
  assert.ok(fisse > 0, "la prova non ha trovato nessuna regola fissa: il lettore dei fogli è rotto");
});

test("safe_area: una regola finta fissa in alto senza env() viene fermata", () => {
  assert.match(problema(".finta", "position: fixed; top: 0; left: 0;"), /safe-area-inset-top/);
  assert.match(problema(".finta", "position: fixed; bottom: 0;"), /safe-area-inset-bottom/);
  assert.match(problema(".finta", "position: fixed; inset: 0;"), /safe-area-inset-top/);
  assert.strictEqual(problema(".buona", "position: fixed; top: 0; padding-top: env(safe-area-inset-top, 0px);"), null);
  assert.strictEqual(problema(".non-fissa", "position: absolute; top: 0;"), null);
});
