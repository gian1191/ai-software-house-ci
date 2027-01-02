"""Verifica la pagina renderizzata in Chrome: difetti che il QA gratuito non vede leggendo il codice.

Usa il Chrome installato sul Mac. Se non c'è, o se Playwright manca, non controlla niente (lista vuota).

Il «clicca a caso» (O16) tocca i comandi di una pagina e scrive cose assurde nei campi:
    python -m tools.render_check clic <pagina.html> [--seme 1] [--radice <cartella del sito, se la pagina sta più in basso>]
    python -m tools.render_check clic --ufficio          (ufficio con dati finti, anche la pagina /git)
La pagina si apre da un piccolo server usa e getta (solo 127.0.0.1, porta a caso), così funzionano anche
le pagine fatte di più file. Il server dà solo i file della cartella della pagina, mai quelli nascosti.
Gira anche con il browser di Playwright (Linux); CLIC_CHROME indica un altro programma Chrome.
Esce con 0 (verde), 1 (rosso) o 3 (non provato).
Sull'ufficio parte da solo (O16b): lo lancia la macchina Oracle (tools/giri_da_soli.py) per le richieste che toccano una
pagina, dopo il giro verde. La copia pubblica non ha il browser: lì non si prova e non si scrive «verde».
"""
import argparse
import contextlib
import functools
import json
import logging
import os
import random
import sys
import tempfile
import threading
import time
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

log = logging.getLogger(__name__)

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
MANCA_BROWSER = "manca il browser"

PAGE_SCRIPT = """(needCardPhotos) => {
  const out = [];
  const vh = window.innerHeight;
  // la foto può stare in uno sfondo o in un pseudo-elemento (::before, ::after)
  const hasBg = e => ['', '::before', '::after'].some(ps => getComputedStyle(e, ps).backgroundImage.includes('url('));
  const imgs = [...document.querySelectorAll('img')];
  for (const img of imgs) {
    const r = img.getBoundingClientRect();
    const name = (img.getAttribute('src') || '').slice(0, 60);
    if (img.complete && img.naturalWidth === 0) { out.push(`immagine rotta: ${name}`); continue; }
    const pr = img.parentElement.getBoundingClientRect(), pcs = getComputedStyle(img.parentElement);
    // larghezza utile del contenitore: senza imbottitura e bordi (un'immagine a tutta larghezza dentro una scheda con padding è giusta)
    const p = {width: pr.width - parseFloat(pcs.paddingLeft) - parseFloat(pcs.paddingRight)
      - parseFloat(pcs.borderLeftWidth) - parseFloat(pcs.borderRightWidth)};
    if (r.width > 0 && r.height >= 120 && p.width > 0 && r.width < p.width * 0.9 && r.width > 60)
      out.push(`l'immagine ${name} riempie solo ${Math.round(r.width)}px su ${Math.round(p.width)}px del suo contenitore`);
  }
  const clicks = [...document.querySelectorAll('a,button')].filter(e => !e.closest('nav,footer'))
    .map(e => [e.textContent.trim().toLowerCase(), e]);
  for (const e of document.querySelectorAll('p,span,div,small,h2,h3')) {
    if (e.children.length > 0 || e.closest('nav,footer,a,button')) continue;
    const t = e.textContent.trim().toLowerCase();
    const twin = t.length >= 4 && clicks.find(([ct, c]) => ct === t && e.closest('section,header,main') === c.closest('section,header,main'));
    if (twin) out.push(`etichetta uguale al pulsante: "${e.textContent.trim()}" compare due volte nella stessa sezione`);
  }
  if (needCardPhotos) {
    const groups = [];
    for (const parent of document.querySelectorAll('body *')) {
      const kids = [...parent.children];
      if (kids.length < 3 || kids.length > 8 || parent.closest('nav,footer,header')) continue;
      const cls = kids[0].className;
      if (!cls || typeof cls !== 'string') continue;
      const same = kids.filter(k => k.className === cls && k.querySelector('h3,h4'));
      if (same.length < 3) continue;
      const priced = same.every(k => /€|eur\\b|\\d+[.,]\\d{2}/i.test(k.textContent));
      groups.push({same, priced, size: same.reduce((n, k) => n + k.textContent.length, 0)});
    }
    // una sola serie di schede conta: quella con i prezzi (piatti, prodotti), altrimenti la più ricca di testo;
    // gli orari o i contatti in tre riquadri non hanno bisogno di foto
    groups.sort((x, y) => (y.priced - x.priced) || (y.size - x.size));
    const main = groups[0];
    const hasPhoto = k => k.querySelector('img,picture') || [k, ...k.querySelectorAll('*')]
      .some(e => hasBg(e));
    // senza prezzi non si sa quale serie sia "la" serie: se un'altra ha già le sue foto, non si pretende altro
    const othersHavePhotos = groups.slice(1).some(g => g.same.every(hasPhoto));
    if (main && (main.priced || !othersHavePhotos)) {
      if (main.same.some(k => !hasPhoto(k))) {
        out.push(`le ${main.same.length} schede ("${main.same[0].querySelector('h3,h4').textContent.trim().slice(0, 30)}"...) non hanno tutte la loro foto`);
      }
    }
  }
  const heading = document.querySelector('h1');
  if (heading && innerWidth >= 900) {
    const box = heading.getBoundingClientRect(), align = getComputedStyle(heading).textAlign;
    const actions = [...(heading.closest('section,header,main,div') || document.body).querySelectorAll('a,button')]
      .filter(a => { const r = a.getBoundingClientRect(), cs = getComputedStyle(a);
        return r.width > 60 && r.height > 28 && r.top > box.bottom - 5 && r.top < box.bottom + 400
          && (cs.backgroundColor !== 'rgba(0, 0, 0, 0)' || parseFloat(cs.borderTopWidth) > 0) && !a.closest('nav'); });
    if (actions.length) {
      const left = Math.min(...actions.map(a => a.getBoundingClientRect().left));
      const right = Math.max(...actions.map(a => a.getBoundingClientRect().right));
      const centered = align === 'center';
      const off = centered ? Math.abs((left + right) / 2 - (box.left + box.right) / 2) : Math.abs(left - box.left);
      if (off > (centered ? 80 : 48)) out.push('i pulsanti sotto il titolo non sono allineati al titolo (' + Math.round(off) + 'px di scarto)');
    }
  }
  const seenText = {};
  for (const e of document.querySelectorAll('p,h1,h2,h3,span,div')) {
    if (e.children.length > 0 || e.closest('nav,footer,a,button')) continue;
    const t = e.textContent.trim().replace(/\\s+/g, ' ').toLowerCase();
    if (t.length < 25 || e.getBoundingClientRect().width === 0) continue;
    seenText[t] = (seenText[t] || 0) + 1;
    if (seenText[t] === 2) out.push(`testo ripetuto due volte: "${e.textContent.trim().slice(0, 50)}"`);
  }
  if (innerWidth >= 900) {
    const blocks = [...document.querySelectorAll('body > section, body > main > section, main > section, body > div > section')]
      .filter(b => b.textContent.trim().length > 60 && b.getBoundingClientRect().height > 80);
    const pad = b => parseFloat(getComputedStyle(b).paddingTop) + parseFloat(getComputedStyle(b).paddingBottom);
    const leftOf = b => Math.min(...[...b.querySelectorAll('h1,h2,h3,p,li,address,dt,dd,span')]
      .filter(e => e.children.length === 0 && e.textContent.trim()).map(e => e.getBoundingClientRect().left));
    const styled = blocks.filter(b => pad(b) >= 32);
    const styledLeft = styled.length ? Math.min(...styled.map(leftOf)) : 0;
    for (const b of blocks) {
      // sezione nuda: senza spaziatura e col testo più vicino al bordo di quello delle sezioni impaginate
      if (styled.length && pad(b) < 16 && leftOf(b) + 24 <= styledLeft) {
        const title = (b.querySelector('h1,h2,h3') || b).textContent.trim().slice(0, 40);
        out.push(`la sezione "${title}" non ha impaginazione: nessuna spaziatura e testo attaccato al bordo`);
      }
    }
  }
  const visibleImage = imgs.some(i => { const r = i.getBoundingClientRect();
      return r.width >= 300 && r.height >= 150 && r.top < vh && r.bottom > 0; }) ||
    [...document.querySelectorAll('body *')].some(e => { const r = e.getBoundingClientRect();
      return hasBg(e) && r.width >= 300 && r.height >= 150 && r.top < vh; });
  if (!visibleImage) out.push('nella prima schermata non si vede nessuna fotografia');
  for (const e of document.querySelectorAll('h1,h2,p,a,button,li')) {
    if (!e.textContent.trim() || e.closest('footer')) continue;  // il piè di pagina è spesso volutamente tenue
    let o = 1; for (let n = e; n; n = n.parentElement) o *= parseFloat(getComputedStyle(n).opacity);
    const r = e.getBoundingClientRect();
    if (o < 0.6 && r.width > 0 && getComputedStyle(e).visibility !== 'hidden') {
      out.push(`testo sbiadito (opacità ${o.toFixed(2)}): "${e.textContent.trim().slice(0, 40)}"`); break; }
  }
  return out;
}"""


TEXT_BOXES_SCRIPT = """() => {
  const boxes = [];
  const parse = c => c.match(/[\\d.]+/g).map(Number);
  document.querySelectorAll('h1,h2,h3,h4,p,a,button,li,span,em,strong,b,i,small,label,td,th,dd,dt,figcaption,blockquote,cite').forEach((e, i) => {
    // si misura ogni elemento che ha testo suo (anche un paragrafo con un <em> dentro), non solo le foglie
    const own = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    if (!own && e.tagName !== 'A' && e.tagName !== 'BUTTON') return;
    const text = e.textContent.trim(); const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
    if (!text || r.width < 20 || r.height < 8 || r.top + scrollY > 6000 || cs.visibility === 'hidden') return;
    if (cs.webkitBackgroundClip === 'text' || cs.backgroundClip === 'text') return;
    const [R, G, B, A = 1] = parse(cs.color);
    let hero = null;
    for (let n = e.parentElement; n && n.tagName !== 'BODY'; n = n.parentElement) {
      if (!['SECTION', 'HEADER'].includes(n.tagName)) continue;
      const hr = n.getBoundingClientRect();
      if (hr.width >= innerWidth * 0.9 && hr.height >= 300 && hr.top + scrollY < 1200) { hero = n; break; }
    }
    const pathOf = el => { const parts = []; for (let n = el; n && n.tagName !== 'BODY'; n = n.parentElement) {
      const same = [...n.parentElement.children].filter(c => c.tagName === n.tagName);
      parts.unshift(n.tagName.toLowerCase() + (same.length > 1 ? `:nth-of-type(${same.indexOf(n) + 1})` : '')); }
      return 'body > ' + parts.join(' > '); };
    const path = []; for (let n = e; n && n.tagName !== 'BODY'; n = n.parentElement) {
      const same = [...n.parentElement.children].filter(c => c.tagName === n.tagName);
      path.unshift(n.tagName.toLowerCase() + (same.length > 1 ? `:nth-of-type(${same.indexOf(n) + 1})` : '')); }
    boxes.push({i, hero: hero ? pathOf(hero) : '', path: 'body > ' + path.join(' > '), x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: r.height, rgb: [R, G, B], alpha: A,
                align: cs.textAlign, size: parseFloat(cs.fontSize), bold: parseInt(cs.fontWeight) >= 700, text: text.slice(0, 40)});
  });
  return boxes.slice(0, 90);
}"""


def _luminance(rgb) -> float:
    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (channel(v) for v in rgb[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: float, b: float) -> float:
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def _measure(tab) -> list[dict]:
    """Per ogni testo della prima parte della pagina: contrasto nel caso peggiore e luminosità media dello sfondo."""
    import io
    from PIL import Image
    boxes = tab.evaluate(TEXT_BOXES_SCRIPT)
    if not boxes:
        return []
    style = tab.add_style_tag(content="* { -webkit-text-fill-color: transparent !important; color: transparent !important; text-shadow: none !important; }")
    tab.wait_for_timeout(150)
    shot = Image.open(io.BytesIO(tab.screenshot(full_page=True))).convert("RGB")
    tab.evaluate("(el) => el.remove()", style)
    out = []
    for box in boxes:
        x0, y0 = max(0, int(box["x"])), max(0, int(box["y"]))
        x1, y1 = min(shot.width, int(box["x"] + box["w"])), min(shot.height, int(box["y"] + box["h"]))
        if x1 - x0 < 4 or y1 - y0 < 4:
            continue
        pixels = sorted((_luminance(p) for p in shot.crop((x0, y0, x1, y1)).resize((24, 8)).getdata()))  # type: ignore[attr-defined]
        mean = sum(pixels) / len(pixels)
        text_lum = _luminance(box["rgb"])
        # il caso peggiore dietro al testo: lo sfondo più simile al colore del testo (un terzo dei pixel; gli angoli
        # tondi di un pulsante lasciano vedere lo sfondo della pagina e non contano)
        worst = pixels[-max(1, len(pixels) // 3)] if text_lum > mean else pixels[len(pixels) // 3]
        large = box["size"] >= 24 or (box["size"] >= 18.6 and box["bold"])
        ratio = _contrast(text_lum, worst)
        out.append({**box, "ratio": ratio, "mean": mean, "ok": ratio >= (3.0 if large else 4.5)})
    return out


def browser_vero() -> str | None:
    """Il programma del browser che si userebbe: CLIC_CHROME, il Chrome del Mac, quello di Playwright. None = nessuno."""
    return os.getenv("CLIC_CHROME") or (CHROME if Path(CHROME).exists() else "") or _di_playwright()


def _di_playwright() -> str | None:
    """Il Chromium scaricato da Playwright, se c'è davvero sul disco."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            suo = p.chromium.executable_path
    except Exception:  # noqa: BLE001 - Playwright assente o rotto: non c'è un browser
        return None
    return suo if Path(suo).exists() else None


def cartella_dei_browser() -> Path | None:
    """La cartella dove Playwright tiene i suoi browser, e nient'altro: è quella che si fa vedere dentro il recinto."""
    suo = _di_playwright()
    return Path(suo).parents[2] if suo else None  # <cartella>/chromium-1234/chrome-linux/chrome


def _del_mac() -> bool:
    return not os.getenv("CLIC_CHROME") and Path(CHROME).exists()


def _lancia(p):
    """Sul Mac il suo Chrome, come sempre. Ogni altro browser è chiuso alla rete, come in `apri_browser`."""
    return p.chromium.launch(executable_path=CHROME) if _del_mac() else apri_browser(p)


def _ascolta_la_rete(tab) -> list[str]:
    """Le cose che la pagina chiede alla rete e che il browser chiuso non vedrà. I caratteri non contano."""
    fermate: list[str] = []
    if not _del_mac():
        def segna(richiesta):
            if richiesta.url.startswith(("http://", "https://")) and richiesta.resource_type != "font":
                fermate.append(richiesta.url)
        tab.on("request", segna)
    return fermate


def c_e_un_browser() -> bool:
    """Un browser vero parte davvero? Lo chiedono le prove, per saltare dicendo perché."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            apri_browser(p).close()
        return True
    except Exception:  # noqa: BLE001 - senza browser le prove vere si saltano
        return False


def contrast_problems(tab, label: str) -> list[str]:
    """Contrasto reale del testo sul suo sfondo, foto comprese: si nasconde il testo e si guardano i pixel dietro."""
    bad = [f'"{m["text"]}" ha contrasto {m["ratio"]:.1f}:1' for m in _measure(tab) if not m["ok"]]
    return [f"[{label}] testo poco leggibile sul suo sfondo: " + "; ".join(bad[:3])] if bad else []


def repair_contrast(worktree: Path | str, page_name: str = "index.html") -> int:
    """Ripara da sola i testi illeggibili con una regola CSS in fondo allo stile: restituisce quanti ne ha sistemati.

    Sfondo chiaro: testo blu notte. Sfondo scuro o foto: testo bianco su un velo blu notte dietro al solo testo.
    La regola resta solo se, rimisurata nel browser, il contrasto è davvero sufficiente.
    """
    import re
    if not re.match(r"^[A-Za-z0-9_.-]{1,100}$", page_name) or page_name.startswith(".."):
        return 0
    target = str(Path(worktree) / page_name)
    if not re.match(r"^[\w ./-]{1,500}$", target):
        return 0
    page = Path(target)
    if not page.resolve().is_relative_to(Path(worktree).resolve()):
        return 0
    if not page.is_file() or browser_vero() is None:
        return 0
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = _lancia(p)
            try:
                tab = browser.new_page(viewport={"width": 1280, "height": 800})
                fermate = _ascolta_la_rete(tab)
                tab.goto(page.resolve().as_uri(), wait_until="load")
                tab.wait_for_timeout(2500)
                if fermate:  # la pagina non è quella vera: non si tocca
                    return 0
                failing = [m for m in _measure(tab) if not m["ok"]]
                if not failing:
                    return 0
                rules = []
                dark = [m for m in failing if m["mean"] <= 0.5]
                for m in failing:
                    if m["mean"] > 0.5:
                        rules.append(f'{m["path"]} {{ color: #0d253d !important; }}')
                heroes = sorted({m["hero"] for m in dark if m["hero"]})
                verified = False  # le regole sono già state rimisurate nel browser
                if dark:
                    scrim = [f'{m["path"]} {{ color: #ffffff !important; }}' for m in dark]  # testo scuro su foto scura
                    for hero in heroes:
                        scrim += [f"{hero} {{ position: relative; isolation: isolate; }}",
                                  f'{hero}::after {{ content: ""; position: absolute; inset: 0; z-index: 0; '
                                  "pointer-events: none; background: linear-gradient(rgba(13,37,61,.35), "
                                  "rgba(13,37,61,.65)); }",
                                  f"{hero} > *:not(img):not(picture) {{ position: relative; z-index: 1; }}"]
                    style = tab.add_style_tag(content="\n".join(rules + scrim) or "/* niente */")
                    if heroes and not [m for m in _measure(tab) if not m["ok"]]:
                        rules += scrim  # un velo morbido su tutta la foto: niente riquadri sul testo
                        verified = True
                    else:  # il velo non basta o non c'è un hero: riquadro scuro dietro al solo testo
                        tab.evaluate("(el) => el.remove()", style)
                        for m in dark:
                            centred = " margin-left: auto; margin-right: auto;" if m.get("align") == "center" else ""
                            rules.append(f'{m["path"]} {{ color: #ffffff !important; background-color: rgba(13,37,61,.66) '
                                         '!important; padding: .1em .5em; border-radius: 10px; width: fit-content; '
                                         f'max-width: 100%;{centred} -webkit-box-decoration-break: clone; '
                                         'box-decoration-break: clone; }')
                if not rules:
                    return 0
                if not verified:
                    tab.add_style_tag(content="\n".join(rules))
                    if [m for m in _measure(tab) if not m["ok"]]:  # la riparazione non basta: meglio non toccare la pagina
                        return 0
            finally:
                browser.close()
    except Exception as err:  # noqa: BLE001 - la riparazione non deve mai fermare la casa
        log.warning("riparazione del contrasto non riuscita: %s", err)
        return 0
    block = "/* Riparazione automatica del contrasto */\n" + "\n".join(rules) + "\n"
    with page.open("a", encoding="utf-8") as handle:
        handle.write(f"\n<style>\n{block}</style>\n")
    return len(rules)


HERO_BOX_SCRIPT = """() => {
  const vh = window.innerHeight;
  const hasBg = e => ['', '::before', '::after'].some(ps => getComputedStyle(e, ps).backgroundImage.includes('url('));
  const cands = [...document.querySelectorAll('body *')].filter(e => {
    const r = e.getBoundingClientRect();
    return r.width >= 300 && r.height >= 150 && r.top < vh && (e.tagName === 'IMG' ||
      hasBg(e));
  });
  if (!cands.length) return null;
  const r = cands[0].getBoundingClientRect();
  return {x: r.left + scrollX, y: r.top + scrollY, w: r.width, h: Math.min(r.height, vh)};
}"""


def veiled_photo_problems(tab, label: str) -> list[str]:
    """Foto di apertura quasi invisibile sotto un velo troppo scuro: si misura quanto varia la luce nella zona."""
    import io
    import statistics
    from PIL import Image
    box = tab.evaluate(HERO_BOX_SCRIPT)
    if not box:
        return []
    tab.add_style_tag(content="* { -webkit-text-fill-color: transparent !important; color: transparent !important; text-shadow: none !important; }"
                              " button, a { background: transparent !important; }")
    tab.wait_for_timeout(150)
    shot = Image.open(io.BytesIO(tab.screenshot(full_page=True))).convert("L")
    region = shot.crop((int(box["x"]), int(box["y"]), int(box["x"] + box["w"]), int(box["y"] + box["h"])))
    pixels = list(region.resize((64, 32)).tobytes())
    spread = statistics.pstdev(pixels)
    if spread < 14:
        return [f"[{label}] la foto in cima è quasi invisibile (variazione di luce {spread:.0f}): il velo "
                "scuro è troppo forte o la foto è troppo uniforme"]
    return []


OVERFLOW_SCRIPT = """() => {
  const w = window.innerWidth, out = [];
  for (const e of document.querySelectorAll('body *')) {
    const r = e.getBoundingClientRect();
    if (r.right > w + 2 && r.width > 0 && getComputedStyle(e).position !== 'fixed') {
      const p = e.parentElement; if (!p || p === document.body) continue;
      const path = []; for (let n = p; n && n.tagName !== 'BODY'; n = n.parentElement) {
        const same = [...n.parentElement.children].filter(c => c.tagName === n.tagName);
        path.unshift(n.tagName.toLowerCase() + (same.length > 1 ? `:nth-of-type(${same.indexOf(n) + 1})` : '')); }
      out.push({path: 'body > ' + path.join(' > '), flex: /flex|grid/.test(getComputedStyle(p).display)});
    }
  }
  return out.slice(0, 12);
}"""


def repair_overflow(worktree: Path | str, page_name: str = "index.html") -> int:
    """Se su telefono la pagina scorre in orizzontale aggiunge una regola CSS (a capo nei contenitori, immagini al 100%).

    La regola resta solo se, rimisurata a 375px, lo scorrimento è sparito. Restituisce quante regole ha scritto.
    """
    import re
    page = Path(worktree) / page_name
    if not re.match(r"^[A-Za-z0-9_.-]{1,100}$", page_name) or not page.is_file() or browser_vero() is None:
        return 0
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = _lancia(p)
            try:
                tab = browser.new_page(viewport={"width": 375, "height": 800})
                fermate = _ascolta_la_rete(tab)
                tab.goto(page.resolve().as_uri(), wait_until="load")
                tab.wait_for_timeout(2000)
                if fermate:
                    return 0
                wide = "document.documentElement.scrollWidth > window.innerWidth + 2"
                if not tab.evaluate(wide):
                    return 0
                parents = tab.evaluate(OVERFLOW_SCRIPT)
                rules = ["img, video, iframe, table, pre { max-width: 100% !important; }"]
                for item in {i["path"]: i for i in parents}.values():
                    rules.append(f'{item["path"]} {{ flex-wrap: wrap !important; max-width: 100% !important; gap: 8px 16px; }}\n'
                                 f'{item["path"]} > * {{ white-space: normal !important; min-width: 0 !important; }}'
                                 if item["flex"] else f'{item["path"]} {{ max-width: 100% !important; overflow-wrap: anywhere; }}')
                tab.add_style_tag(content="\n".join(rules))
                if tab.evaluate(wide):  # ultima risorsa: il resto scorre dentro il corpo, non si allarga la pagina
                    rules.append("html, body { overflow-x: clip !important; }")
                    tab.add_style_tag(content=rules[-1])
                    if tab.evaluate(wide):
                        return 0
            finally:
                browser.close()
    except Exception as err:  # noqa: BLE001 - la riparazione non deve mai fermare la casa
        log.warning("riparazione dello scorrimento orizzontale non riuscita: %s", err)
        return 0
    with page.open("a", encoding="utf-8") as handle:
        handle.write("\n<style>\n/* Riparazione automatica dello scorrimento orizzontale */\n" + "\n".join(rules) + "\n</style>\n")
    return len(rules)


def render_problems(worktree: Path | str, page_name: str = "index.html", cards_need_photos: bool = False) -> list[str]:
    page = Path(worktree) / page_name
    if not page.is_file() or browser_vero() is None:
        return []
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []
    problems: list[str] = []
    try:
        with sync_playwright() as p:
            browser = _lancia(p)
            try:
                for label, width, height in (("desktop", 1280, 800), ("telefono", 375, 800)):
                    tab = browser.new_page(viewport={"width": width, "height": height})
                    fermate = _ascolta_la_rete(tab)
                    tab.goto(page.resolve().as_uri(), wait_until="load")
                    tab.wait_for_timeout(2500)  # animazioni di ingresso finite
                    found = tab.evaluate(PAGE_SCRIPT, cards_need_photos)
                    if tab.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2"):
                        wide = tab.evaluate("""() => [...document.querySelectorAll('body *')]
                            .filter(e => e.getBoundingClientRect().right > window.innerWidth + 2)
                            .slice(0, 3).map(e => e.tagName.toLowerCase() + (e.className ? '.' + String(e.className).split(' ')[0] : ''))""")
                        found.append("la pagina scorre in orizzontale"
                                     + (f" (escono dallo schermo: {', '.join(wide)})" if wide else ""))
                    if not _del_mac():  # chiuso alla rete: una foto presa da lì non si può giudicare
                        found = [f for f in found if not f.startswith(("immagine rotta: http://", "immagine rotta: https://"))]
                    if fermate:  # manca un pezzo della pagina: restano solo i difetti che non dipendono da come appare
                        found = [f for f in found if f.startswith(("immagine rotta: ", "etichetta uguale"))]
                    problems += [f"[{label}] {f}" for f in dict.fromkeys(found)]
                    if label == "desktop" and not fermate:
                        problems += contrast_problems(tab, label)
                        problems += veiled_photo_problems(tab, label)
                    tab.close()
            finally:
                browser.close()
    except Exception as err:  # noqa: BLE001 - il controllo non deve mai fermare la casa
        log.warning("controllo della pagina renderizzata non riuscito: %s", err)
        return []
    return problems


# =======================================================================================
# Il «clicca a caso» (O16)
# =======================================================================================

COMANDI = ("button, a[href], input:not([type=hidden]):not([type=file]), textarea, select, summary, "
           "[role=button], [role=tab], [onclick]")

# per ogni comando che si può toccare adesso: la sua posizione fra tutti, il tipo e un nome leggibile
ELENCO_SCRIPT = """() => [...document.querySelectorAll('__COMANDI__')].map((e, posto) => {
  const r = e.getBoundingClientRect();
  if (!r.width || !r.height || e.disabled || getComputedStyle(e).visibility === 'hidden') return null;
  const nome = (e.getAttribute('aria-label') || e.textContent || e.getAttribute('placeholder') || e.id || e.name || '')
    .trim().replace(/\\s+/g, ' ').slice(0, 40);
  const tipo = e.tagName === 'INPUT' ? e.type : e.tagName.toLowerCase();
  return {posto, tipo, nome, voci: e.options ? e.options.length : 0};
}).filter(Boolean)""".replace("__COMANDI__", COMANDI)

NASCOSTA = "la pagina è tutta nascosta"
BIANCA = "la pagina è bianca"
PAGINA_CRUSCOTTO = "/git"  # la seconda pagina dell'ufficio

# pagina bianca o tutta nascosta, oppure testo tagliato dal bordo destro (non conta quello dentro un riquadro che scorre)
GUASTI_SCRIPT = """() => {
  const out = [], w = document.documentElement.clientWidth, body = document.body;
  if (!body || (!body.innerText.trim() && !body.querySelector('img,canvas,svg,video,input,button'))) return ['__BIANCA__'];
  const stile = e => getComputedStyle(e);
  // `display: contents` non ha un riquadro suo: vale quello di chi lo contiene
  const conRiquadro = e => { while (e !== body && stile(e).display === 'contents') e = e.parentElement; return e; };
  const visibile = e => stile(e).visibility === 'visible' && conRiquadro(e).checkVisibility({opacityProperty: true});
  // dentro un contenitore schiacciato a zero che taglia il resto (chi è «absolute» esce dai contenitori non posizionati)
  const schiacciato = e => {
    let posto = 'static';
    for (let n = conRiquadro(e); n && n !== body; n = n.parentElement) {
      const s = stile(n), r = n.getBoundingClientRect();
      const conta = posto === 'static' || (posto === 'absolute' && s.position !== 'static');
      if (conta && s.display !== 'contents' && s.display !== 'inline'
          && ((s.overflowY !== 'visible' && r.height <= 1) || (s.overflowX !== 'visible' && r.width <= 1))) return true;
      if (conta) posto = s.position === 'fixed' || s.position === 'absolute' ? s.position : 'static';
      if (posto === 'fixed') return false;
    }
    return false;
  };
  // in un punto dove nemmeno scorrendo si arriva
  const pagina = document.scrollingElement || document.documentElement;
  const fermo = [document.documentElement, body].some(e => /hidden|clip/.test(stile(e).overflowX));
  const fuori = r => stile(body).direction !== 'rtl' && (r.right + scrollX <= 0 || r.bottom + scrollY <= 0
    || r.left + scrollX >= (fermo ? w : Math.max(w, pagina.scrollWidth)) || r.top + scrollY >= Math.max(innerHeight, pagina.scrollHeight));
  const inVista = (e, r) => r.width > 1 && r.height > 1 && visibile(e) && !fuori(r) && !schiacciato(e);
  const testoInVista = (dove = body) => {
    const nodi = document.createTreeWalker(dove, NodeFilter.SHOW_TEXT);
    for (let t = nodi.nextNode(); t; t = nodi.nextNode()) {
      const pezzo = document.createRange(); pezzo.selectNodeContents(t);
      if (t.textContent.trim() && inVista(t.parentElement, pezzo.getBoundingClientRect())) return true;
    }
    return false;
  };
  const COSE = 'img,canvas,svg,video,iframe,input,button,select,textarea';
  const qualcosa = dove => [...dove.querySelectorAll(COSE)].some(e => inVista(e, e.getBoundingClientRect())) || testoInVista(dove);
  // un velo: un elemento solo, pieno di colore e vuoto, davanti a tutto lo schermo
  const velo = () => {
    const punti = [.02, .25, .5, .75, .98].flatMap(x => [.02, .25, .5, .75, .98].map(y => [x * w, y * innerHeight]));
    const davanti = new Set(punti.map(([x, y]) => document.elementFromPoint(x, y)));
    const e = [...davanti][0];
    if (davanti.size !== 1 || !e || e === body || e === document.documentElement || e.matches(COSE)) return false;
    const s = stile(e), colore = s.backgroundColor.match(/[\\d.]+/g) || [];
    if (!/fixed|absolute/.test(s.position) || s.backgroundImage !== 'none' || (colore.length > 3 && Number(colore[3]) < .99)) return false;
    for (let n = e; n && n !== body; n = n.parentElement) if (Number(stile(n).opacity) < .99) return false;
    if (qualcosa(e)) return false;
    // qualcosa di vero sta davanti al colore, in un punto che la griglia non ha guardato: è uno sfondo, non un velo
    return ![...body.querySelectorAll('*')].some(n => { const r = n.getBoundingClientRect();
      if (n === e || !(n.matches(COSE) || [...n.childNodes].some(t => t.nodeType === 3 && t.textContent.trim())) || !inVista(n, r)) return false;
      const davanti = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return davanti && n.contains(davanti); });
  };
  if (!qualcosa(body) || velo()) return ['__NASCOSTA__'];
  if (document.documentElement.scrollWidth > w + 2) out.push('la pagina scorre di lato: qualcosa esce dallo schermo');
  const riparato = e => { for (let n = e; n && n !== body; n = n.parentElement) {
    if (/auto|scroll|hidden|clip/.test(getComputedStyle(n).overflowX) && n.getBoundingClientRect().right <= w + 2) return true; }
    return false; };
  const giro = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
  for (let t = giro.nextNode(); t; t = giro.nextNode()) {
    const e = t.parentElement, testo = t.textContent.trim();
    if (!testo || !e.checkVisibility({opacityProperty: true, visibilityProperty: true})) continue;
    const pezzo = document.createRange(); pezzo.selectNodeContents(t);
    const r = pezzo.getBoundingClientRect();
    if (r.width > 1 && r.left < w && r.right > w + 2 && !riparato(e)) {
      out.push(`un testo esce dallo schermo: "${testo.slice(0, 40)}"`); break; }
  }
  return out;
}""".replace("__NASCOSTA__", NASCOSTA).replace("__BIANCA__", BIANCA)

# Si può fare adesso questo gesto? Falso se l'elemento è coperto o bloccato: così si passa oltre subito, senza aspettare
# tutto ATTESA_GESTO. Se una dissolvenza sta finendo si aspetta la sua fine, che non dipende da quanto è veloce il computer.
TOCCABILE_SCRIPT = """async ([posto, come, voce]) => {
  const e = document.querySelectorAll('__COMANDI__')[posto];
  if (!e || e.matches(':disabled') || e.closest('[aria-disabled="true"]')) return false;
  if (come === 'scrivo') return !e.readOnly;
  if (come === 'scelgo') return !!e.options[voce] && !e.options[voce].matches(':disabled');
  const miei = [e.closest('button,a,[role=button],[role=link]') || e, ...(e.labels || [])];
  const libero = () => {
    for (const r of e.getClientRects()) {
      const da = [Math.max(r.left, 0), Math.max(r.top, 0)], a = [Math.min(r.right, innerWidth), Math.min(r.bottom, innerHeight)];
      if (a[0] - da[0] < 1 || a[1] - da[1] < 1) continue;
      const davanti = document.elementFromPoint((da[0] + a[0]) / 2, (da[1] + a[1]) / 2);
      return miei.some(m => m.contains(davanti));
    }
    return false;
  };
  const provo = () => libero() || ['center', 'end', 'start'].some(block => {
    e.scrollIntoView({block, inline: 'nearest', behavior: 'instant'}); return libero(); });
  if (provo()) return true;
  const limite = performance.now() + __ATTESA__;
  const inMoto = () => document.getAnimations().some(a => a.playState === 'running' && a.effect
    && Number.isFinite(a.effect.getComputedTiming().endTime));
  while (inMoto() && performance.now() < limite) await new Promise(requestAnimationFrame);
  return provo();
}"""

NUMERI = ("-1", "0", "-999999999", "999999999999", "0.0000001", "1e308")
TESTI = ("", "   ", "x" * 3000, "<img src=x onerror=alert(1)>", "'\";--{}[]%s\\", "😀🔥 مرحبا", "-1", "null")
SCRITTURA = ("text", "search", "textarea", "email", "password", "tel", "url", "number", "range", "date")


# millisecondi concessi a un gesto. Con pochi (500) un computer carico rispondeva tardi: il gesto, pur fatto,
# risultava «non riuscito» e lo stesso seme dava storie diverse. Chi è coperto o bloccato si salta subito (TOCCABILE_SCRIPT).
ATTESA_GESTO = 5000
TOCCHI_A_VUOTO = 8  # se così tanti tocchi vanno tutti a vuoto, la pagina non si usa: mai un verde
TOCCABILE_SCRIPT = TOCCABILE_SCRIPT.replace("__COMANDI__", COMANDI).replace("__ATTESA__", str(ATTESA_GESTO))


# I timer della pagina (setTimeout, setInterval) non seguono l'orologio vero: avanzano solo fra un gesto e l'altro,
# di quanto dice il robot. Così un pulsante che cambia «dopo 5 secondi» cambia sempre dopo lo stesso gesto, su un
# computer veloce come su uno lento. Date e performance restano vere: chi le legge in un ciclo non si blocca.
OROLOGIO_SCRIPT = """(() => {
  let ora = 0, numero = 0;
  const coda = new Map();
  const metti = (cosa, attesa, ripete, argomenti) => {
    const passo = Math.max(Number(attesa) || 0, ripete ? 1 : 0);
    coda.set(++numero, {cosa, quando: ora + passo, ogni: ripete ? passo : 0, argomenti});
    return numero;
  };
  window.setTimeout = (cosa, attesa, ...argomenti) => metti(cosa, attesa, false, argomenti);
  window.setInterval = (cosa, attesa, ...argomenti) => metti(cosa, attesa, true, argomenti);
  window.clearTimeout = window.clearInterval = id => { coda.delete(id); };
  window.__avanza = millisecondi => {
    const fine = ora + millisecondi;
    for (let giri = 0; giri < 10000; giri++) {
      let primo = null;
      for (const [id, t] of coda) if (t.quando <= fine && (!primo || t.quando < primo[1].quando)) primo = [id, t];
      if (!primo) break;
      const [id, t] = primo;
      ora = t.quando;
      if (t.ogni) t.quando += t.ogni; else coda.delete(id);
      // un timer scritto a parole si esegue come farebbe il browser
      try { if (typeof t.cosa === 'function') t.cosa(...t.argomenti); else (0, eval)(String(t.cosa)); } catch (errore) { reportError(errore); }
    }
    ora = fine;
  };
  // il filo sempre aperto (EventSource) porta notizie quando vuole lui: si conta cosa arriva, per aspettarlo
  const Filo = window.EventSource;
  if (!Filo) return;
  const fili = window.__fili = {aperti: 0, muti: new Set(), arrivati: 0};
  window.EventSource = class extends Filo {
    constructor(...argomenti) {
      super(...argomenti);
      fili.aperti++;
      fili.muti.add(this);
      this.arrivato = () => { fili.muti.delete(this); fili.arrivati++; };
      super.addEventListener('message', this.arrivato);
      super.addEventListener('error', () => fili.muti.delete(this));
    }
    addEventListener(tipo, ascolto, opzioni) {
      if (tipo !== 'open' && tipo !== 'error') super.addEventListener(tipo, this.arrivato);
      super.addEventListener(tipo, ascolto, opzioni);
    }
  };
})();"""
# lo stato dei fili: quanti aperti, quanti ancora senza notizie, quante notizie arrivate
FILI_SCRIPT = "() => window.__fili ? [window.__fili.aperti, window.__fili.muti.size, window.__fili.arrivati] : [0, 0, 0]"
PASSO_OROLOGIO = 500  # millisecondi che passano per la pagina a ogni gesto
GIRI_DI_ATTESA = 600  # quante volte si guarda se la rete è ferma (almeno 30 secondi): largo, per i computer lenti


def apri_browser(p, casa: str = ""):
    """Chrome del Mac se c'è, altrimenti il browser di Playwright: stessi comandi su Mac e Linux.

    `casa` (nome:porta) è l'unico indirizzo che il browser può raggiungere.
    """
    programma = os.getenv("CLIC_CHROME") or (CHROME if Path(CHROME).exists() else None)
    # Un messaggio mandato mentre la pagina si chiude salta i controlli sulle richieste: per questo è il browser
    # intero a passare da un proxy che non esiste (porta 9), anche per questo computer. Si salta solo `casa`.
    eccezioni = "<-loopback>" + (f";{casa}" if casa else "")
    opzioni: dict = {"args": ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
                        "--proxy-server=http://127.0.0.1:9", f"--proxy-bypass-list={eccezioni}",
                        # senza aggiornamenti: il browser, di suo, chiamava i server di Google
                        "--disable-background-networking", "--disable-component-update",
                        # WebRTC manda pacchetti UDP che il proxy non vede
                        # i due nomi: il primo vale nel Chromium intero, il secondo in quello senza finestra di Playwright
                        "--webrtc-ip-handling-policy=disable_non_proxied_udp",
                        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp"]}
    if programma:
        opzioni["executable_path"] = programma
    return p.chromium.launch(**opzioni)


def _chiedi(pagina, script: str, valore=None):
    """Un comando alla pagina; se proprio in quel momento sta cambiando indirizzo non risponde, e non è un guasto."""
    try:
        return pagina.evaluate(script, valore)
    except Exception:  # noqa: BLE001 - se invece il browser si è chiuso, se ne accorge l'attesa dopo
        return None


class _Guardiano:
    """Raccoglie i guasti (ognuno con il gesto che lo ha fatto uscire) e tiene le richieste in casa."""

    def __init__(self, indirizzo: str):
        parti = urllib.parse.urlsplit(indirizzo)
        self.casa = (parti.scheme, parti.netloc)
        self.gesto = "apertura della pagina"
        self.errori: dict = {}
        self.fermate = 0
        self.finte = 0
        self.rilanci = 0
        self.in_volo: set = set()
        self.fili = (0, 0)  # quanti fili aperti e quante notizie erano arrivate l'ultima volta che tutto era fermo

    def partita(self, richiesta) -> None:
        if richiesta.resource_type != "eventsource":  # il filo sempre aperto non finisce mai: non si aspetta
            self.in_volo.add(richiesta)

    def calma(self, pagina, millisecondi: int = PASSO_OROLOGIO) -> None:
        """Aspetta le risposte in arrivo, poi fa avanzare l'orologio della pagina e aspetta quelle nuove."""
        self._rete_ferma(pagina)
        for numero, cornice in enumerate(pagina.frames):  # la pagina e i suoi riquadri (iframe): ognuno ha i suoi timer
            if numero and not cornice.url:
                continue  # un riquadro «loading=lazy» non ancora caricato non risponde mai: non si aspetta
            _chiedi(cornice, "ms => window.__avanza && window.__avanza(ms)", millisecondi)
        self._rete_ferma(pagina)

    def _rete_ferma(self, pagina) -> None:
        prima, quieti = None, 0
        for _giro in range(GIRI_DI_ATTESA):
            pagina.wait_for_timeout(50)
            # chiedendo i fili, la pagina finisce anche di lavorare quello che le è arrivato
            aperti, muti, arrivati = _chiedi(pagina, FILI_SCRIPT) or (0, 0, 0)
            quieti = quieti + 1 if not self.in_volo and not muti and arrivati == prima else 0
            prima = arrivati
            # se dall'ultima volta i fili non hanno portato niente di nuovo, basta che la rete sia ferma
            if not self.in_volo and not muti and ((aperti, arrivati) == self.fili or quieti >= 4):
                self.fili = (aperti, arrivati)
                return
        # una risposta o un filo che non dà mai niente non deve fermare il robot a ogni gesto
        self.in_volo.clear()
        _chiedi(pagina, "() => window.__fili && window.__fili.muti.clear()")

    def mio(self, url: str) -> bool:
        parti = urllib.parse.urlsplit(url)
        return parti.scheme in ("data", "blob", "about") or (parti.scheme, parti.netloc) == self.casa

    def guasto(self, testo: str) -> None:
        self.errori.setdefault(testo[:300], self.gesto)

    def rotta(self, rotta) -> None:
        richiesta = rotta.request
        if not self.mio(richiesta.url):
            self.fermate += 1
            # «aborted»: un cambio di pagina verso fuori si annulla e si resta dove si era. Con la risposta vuota (204)
            # Playwright 1.64 aspettava per sempre quel cambio di pagina, e ogni tocco dopo finiva il suo tempo
            # Per i dati chiesti dalla pagina resta «failed»: con «aborted» il suo «onerror» non partirebbe
            return rotta.abort("aborted" if richiesta.is_navigation_request() else "failed")
        if richiesta.method not in ("GET", "HEAD"):
            self.finte += 1  # rilanci, pubblicazioni, «Ferma tutto»: mai al programma vero
            self.rilanci += urllib.parse.urlsplit(richiesta.url).path == "/api/rilancia"
            return rotta.fulfill(status=200, content_type="application/json",
                                 body=json.dumps({"ok": True, "testo": "Prova: non ho fatto niente."}))
        return rotta.continue_()

    def console(self, messaggio) -> None:
        dove = (messaggio.location or {}).get("url") or ""
        if messaggio.type == "error" and (not dove or self.mio(dove)):
            self.guasto(f"errore nella console: {messaggio.text}")

    def risposta(self, risposta) -> None:
        if risposta.status >= 400 and self.mio(risposta.url):
            self.guasto(f"risposta di errore {risposta.status} da {urllib.parse.urlsplit(risposta.url).path}")

    def collega(self, contesto, pagina) -> None:
        contesto.add_init_script(OROLOGIO_SCRIPT)
        pagina.on("request", self.partita)
        # Playwright 1.64 (quello del Mac) non accetta un metodo di serie come «set.discard»: serve una funzione nostra
        for fine in ("requestfinished", "requestfailed"):
            pagina.on(fine, lambda richiesta: self.in_volo.discard(richiesta))
        contesto.route("**/*", self.rotta)
        # la presa resta aperta e muta, e fuori non arriva niente: chiudendola qui Playwright 1.64 si bloccava per sempre
        contesto.route_web_socket("**/*", lambda _presa: None)
        pagina.on("console", self.console)
        pagina.on("pageerror", lambda errore: self.guasto(f"errore nel programma della pagina: {errore}"))
        pagina.on("response", self.risposta)
        pagina.on("dialog", lambda finestra: finestra.accept())
        pagina.on("popup", lambda nuova: nuova.close())

    def guarda(self, pagina) -> None:
        trovati = pagina.evaluate(GUASTI_SCRIPT)
        for passo in (800, 0, 0):  # una dissolvenza, o una pagina che compare con calma, non è un guasto: si riguarda
            if not {BIANCA, NASCOSTA}.intersection(trovati) or not set(trovati).difference(self.errori):
                break
            pagina.wait_for_timeout(800)
            self.calma(pagina, passo)  # l'orologio della pagina avanza una volta sola: la storia non dipende dal computer
            trovati = pagina.evaluate(GUASTI_SCRIPT)
        for testo in trovati:
            self.guasto(testo)

    def saluta(self, pagina) -> None:
        """Prima di lasciare una pagina: un errore può uscire un attimo dopo l'ultimo gesto."""
        pagina.wait_for_timeout(1000)
        self.calma(pagina)
        self.guarda(pagina)


class _NonToccabile(Exception):
    """L'elemento è coperto o bloccato: il gesto non si può fare."""


def _gesto(pagina, caso: random.Random, comandi: list, toccati: set) -> tuple:
    """Sceglie un gesto: la sua descrizione e la funzione che lo fa. Il caso viene tutto dal seme."""
    if caso.random() < 0.08:
        return "tasto Esc", lambda: pagina.keyboard.press("Escape")
    # tre volte su quattro un comando mai toccato, se ce n'è: così il robot arriva anche a quelli rari
    nuovi = [c for c in comandi if (c["tipo"], c["nome"]) not in toccati]
    scelto = caso.choice(nuovi if nuovi and caso.random() < 0.75 else comandi)
    toccati.add((scelto["tipo"], scelto["nome"]))
    tipo, nome = scelto["tipo"], scelto["nome"]

    posto = scelto.get("posto", 0)

    def elemento(come: str, voce: int = 0):
        if _chiedi(pagina, TOCCABILE_SCRIPT, [posto, come, voce]) is False:
            raise _NonToccabile
        return pagina.locator(COMANDI).nth(posto)

    if tipo in SCRITTURA:
        valore = caso.choice(NUMERI if tipo in ("number", "range") else TESTI)
        corto = valore if len(valore) <= 30 else f"{valore[:10]}… ({len(valore)} segni)"
        return f"scrivo «{corto}» in {tipo} «{nome}»", lambda: elemento("scrivo").fill(valore, timeout=ATTESA_GESTO)
    if tipo == "select":
        voce = caso.randrange(4) % (scelto.get("voci") or 4)  # una voce che c'è: se manca si aspetta a vuoto
        return (f"scelgo la voce {voce + 1} di «{nome}»",
                lambda: elemento("scelgo", voce).select_option(index=voce, timeout=ATTESA_GESTO))
    return f"tocco {tipo} «{nome}»", lambda: elemento("tocco").click(timeout=ATTESA_GESTO)


def _tocca(pagina, guardiano: _Guardiano, indirizzo: str, caso: random.Random, gesti: int, finito,
           storia: list, toccati: set) -> None:
    """Aggiunge gesti a `storia` finché ne contiene `gesti`."""
    tocchi = riusciti = 0
    while len(storia) < gesti and not finito():
        comandi = pagina.evaluate(ELENCO_SCRIPT)
        if not comandi:
            _apri(pagina, guardiano, indirizzo)  # pagina senza comandi: si torna all'inizio
            comandi = pagina.evaluate(ELENCO_SCRIPT)
        if not comandi:
            break
        nome, azione = _gesto(pagina, caso, comandi, toccati)
        guardiano.gesto = f"gesto {len(storia) + 1}: {nome}"
        try:
            azione()
        except Exception:  # noqa: BLE001 - coperto, sparito o non scrivibile: non è un guasto della pagina
            nome += " (non riuscito)"
        if nome.startswith("tocco "):
            tocchi, riusciti = tocchi + 1, riusciti + (not nome.endswith(" (non riuscito)"))
        storia.append(nome)
        guardiano.calma(pagina)  # comincia con una piccola attesa vera
        guardiano.guarda(pagina)
    if tocchi >= TOCCHI_A_VUOTO and not riusciti:
        guardiano.guasto("nessun pulsante si lascia toccare: qualcosa copre la pagina")


def _apri(pagina, guardiano: _Guardiano, indirizzo: str) -> None:
    pagina.goto(indirizzo, wait_until="load")
    pagina.wait_for_timeout(500)
    guardiano.calma(pagina, 1500)
    guardiano.guarda(pagina)


def _in_piu(gesti: int) -> int:
    """I gesti che si aggiungono per ogni pagina in più."""
    return max(1, gesti // 5)


GESTI = 100  # quanti se non si dice
GESTI_UFFICIO = GESTI + _in_piu(GESTI)  # l'ufficio ha una pagina in più, /git


def _non_provato(seme: int, motivo: str) -> dict:
    return {"ok": None, "seme": seme, "gesti": 0, "errori": [], "storia": [],
            "riga": f"Clic a caso: NON PROVATO ({motivo})"}


def clic_a_caso(indirizzo: str, seme: int = 1, gesti: int = GESTI, secondi: float = 600.0,
                orologio=time.monotonic, altre: tuple = ()) -> dict:
    """Apre `indirizzo` su uno schermo da telefono e fa fino a `gesti` gesti a caso, per al massimo `secondi`.

    `altre` sono pagine in più dello stesso sito (percorsi), ognuna con un quinto dei gesti in aggiunta.
    `ok` è True (nessun guasto), False (guasti, ognuno con il gesto e il seme) o None (non provato).
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return _non_provato(seme, "manca Playwright")
    guardiano = _Guardiano(indirizzo)
    try:
        with sync_playwright() as p:
            browser = apri_browser(p, guardiano.casa[1])
            try:
                contesto = browser.new_context(viewport={"width": 390, "height": 844}, has_touch=True,
                                               service_workers="block", accept_downloads=False)
                pagina = contesto.new_page()
                guardiano.collega(contesto, pagina)
                _apri(pagina, guardiano, indirizzo)
                limite = orologio() + secondi
                # caso con il seme, apposta: deve ridare gli stessi gesti e non protegge nessun segreto
                caso = random.Random(seme)  # noqa: S311
                storia: list = []
                toccati: set = set()

                def finito() -> bool:
                    return orologio() >= limite

                _tocca(pagina, guardiano, indirizzo, caso, gesti, finito, storia, toccati)
                guardiano.saluta(pagina)
                for altra in altre:
                    dove = urllib.parse.urljoin(indirizzo, altra)
                    guardiano.gesto = f"apertura di {altra}"
                    _apri(pagina, guardiano, dove)
                    _tocca(pagina, guardiano, dove, caso, len(storia) + _in_piu(gesti), finito, storia, toccati)
                    guardiano.saluta(pagina)
            finally:
                browser.close()
    except Exception as err:  # noqa: BLE001 - senza un browser funzionante non si dice mai «verde»
        log.warning("clic a caso non riuscito: %s", err)
        return _non_provato(seme, "il browser non è partito o si è chiuso")
    errori = [f"{testo} [{gesto}, seme {seme}]" for testo, gesto in guardiano.errori.items()]
    diversi = len({gesto.removesuffix(" (non riuscito)") for gesto in storia})
    return {"ok": not errori, "seme": seme, "gesti": len(storia), "diversi": diversi, "errori": errori,
            "storia": storia, "comandi_finti": guardiano.finte, "rilanci_finti": guardiano.rilanci,
            "richieste_fermate": guardiano.fermate,
            "riga": f"Clic a caso: {len(storia)} gesti, {len(errori)} errori (seme {seme}), "
                    f"gesti diversi {diversi} su {len(storia)}"}


def _nella_cartella(percorso: Path, radice: Path) -> bool:
    """Vero se il file sta davvero nella cartella (i collegamenti si seguono) e non è nascosto (.env, .git)."""
    vero = percorso.resolve()
    return vero.is_relative_to(radice) and not any(p.startswith(".") for p in vero.relative_to(radice).parts)


class _Cartella(SimpleHTTPRequestHandler):
    """Dà al browser i soli file della cartella della pagina."""

    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript",
                      ".mjs": "text/javascript", ".json": "application/json", ".wasm": "application/wasm"}

    def send_head(self):
        # il nome chiesto deve essere il nostro: un sito aperto altrove non può farsi passare per questo
        if self.headers.get("Host") != f"127.0.0.1:{self.server.server_address[1]}":
            return self.send_error(403)
        radice = Path(self.directory).resolve()
        chiesto = Path(self.translate_path(self.path))
        candidati = [chiesto]
        if chiesto.is_dir():
            candidati += [chiesto / "index.html", chiesto / "index.htm"]
        if not all(_nella_cartella(c, radice) for c in candidati):
            return self.send_error(404)
        if self.path == "/favicon.ico" and not chiesto.exists():
            self.send_response(204)  # la chiede il browser, non la pagina: se manca non è un guasto
            return self.end_headers()
        return super().send_head()

    def list_directory(self, _path):
        return self.send_error(404)  # mai l'elenco dei file

    def do_POST(self) -> None:
        """Un comando scappato mentre la pagina si chiude non fa niente."""
        self.close_connection = True
        self.send_response(204)
        self.end_headers()

    def log_message(self, *_a) -> None:
        """Il server usa e getta non scrive niente."""


@contextlib.contextmanager
def pagina_servita(pagina: Path, radice: Path | None = None):
    """Accende un server locale sulla cartella della pagina e dà l'indirizzo con cui aprirla.

    `radice`: la cartella del sito, se la pagina sta più in basso e usa file delle cartelle sopra."""
    pagina = pagina.resolve()
    radice = radice.resolve() if radice else pagina.parent
    nome = pagina.relative_to(radice).as_posix()
    gestore = functools.partial(_Cartella, directory=str(radice))
    server = ThreadingHTTPServer(("127.0.0.1", 0), gestore)
    threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/{urllib.parse.quote(nome)}"
    finally:
        server.shutdown()
        server.server_close()


@contextlib.contextmanager
def ufficio_finto():
    """L'ufficio vero, acceso su dati inventati: niente GitHub, niente sessioni di Claude, niente casa vera."""
    from tools import claude_al_lavoro, git_cruscotto_gh, pr_aperte_elenco, visual_office
    with tempfile.TemporaryDirectory() as cartella:
        casa = Path(cartella)
        runs = casa / "runs"
        runs.mkdir()
        lungo = "Aggiungere il riepilogo settimanale " + "con_un_nome_lunghissimo_senza_spazi_" * 4
        passi = [(nodo, "end", testo) for nodo, testo in visual_office.DEMO]
        adesso = time.time()
        # con le ultime due compare «Rilancia»: una tace da venti minuti (ferma), una è finita in errore
        for sessione, eventi, quando in (
                ("Demo-20261222-100000", passi, adesso),
                ("Demo-20261222-110000", [("Product_Manager", "start", lungo), ("QA_Agent", "errore", lungo)], adesso),
                ("Demo-20261222-120000", [("Developer_Agent", "start", lungo)], adesso - 20 * 60),
                ("Demo-20261222-130000", [("Developer_Agent", "error", "Il modello non risponde.")], adesso)):
            for nodo, fase, testo in eventi:
                visual_office.append_event(runs, {"session": sessione, "project": "Demo", "node": nodo,
                                                  "phase": fase, "text": testo, "task": f"{sessione}: {lungo}", "ts": quando,
                                                  "avatar": visual_office.AVATAR_OF.get(nodo, "house")})
        indirizzo_finto = "https://example.invalid/pr/"
        cruscotto = {"repo": "prova/finta", "aggiornato": 0,
                     "aperte": [{"numero": 2, "titolo": "Aggiungere il riepilogo settimanale dei pasti con il totale", "bozza": True, "ci": "rosso", "sonar": "verde",
                                 "url": indirizzo_finto + "2"}],
                     "chiuse": [{"numero": 1, "titolo": "Prima prova", "unita": True, "url": indirizzo_finto + "1"}],
                     "esecuzioni": [{"nome": "prove", "ramo": "ai/prova", "esito": "success",
                                     "url": indirizzo_finto + "3"}]}
        pubblicazione = {"lock": None, "coda": [], "commit": [], "pr_aperte": []}
        with mock.patch.object(visual_office, "HOUSE_DIR", casa), \
                mock.patch.object(pr_aperte_elenco, "elenco", return_value=[]), \
                mock.patch.object(git_cruscotto_gh, "cruscotto", return_value=cruscotto), \
                mock.patch.object(claude_al_lavoro, "sessions", return_value=[]), \
                mock.patch.object(claude_al_lavoro, "publishing", return_value=pubblicazione):
            server = visual_office.serve(port=0, runs_dir=runs, watch=False)
            server.RequestHandlerClass.do_POST = _comando_finto
            server.office.since = _niente_di_nuovo
            threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
            try:
                yield f"http://127.0.0.1:{server.server_address[1]}/"
            finally:
                server.shutdown()
                server.server_close()


def _niente_di_nuovo(_ultimo, timeout: float) -> list:
    """Nella casa finta non succede mai niente. L'ufficio vero aspetta 5 secondi prima di mandare l'elenco sul filo:
    quelle notizie arrivavano in mezzo ai gesti, in un punto diverso a ogni giro."""
    time.sleep(min(timeout, 0.05))
    return []


def _comando_finto(richiesta) -> None:
    """La casa finta non esegue comandi, nemmeno quelli che scappano al browser mentre la pagina si chiude."""
    richiesta.close_connection = True  # il corpo del comando resta non letto
    richiesta.send_json({"ok": True, "testo": "Prova: non ho fatto niente."})


def main(argv: list | None = None) -> int:
    parser = argparse.ArgumentParser(description="Controlli sulla pagina nel browser")
    parser.add_argument("cosa", choices=["clic"])
    parser.add_argument("pagina", nargs="?", default="index.html")
    parser.add_argument("--ufficio", action="store_true", help="prova l'ufficio, acceso con dati finti")
    parser.add_argument("--radice", type=Path, help="la cartella del sito, se la pagina usa file delle cartelle sopra")
    parser.add_argument("--seme", type=int, default=1)
    parser.add_argument("--gesti", type=int, default=GESTI)
    parser.add_argument("--secondi", type=float, default=600.0)
    args = parser.parse_args(argv)
    altre: tuple = ()
    if args.ufficio:
        dove, altre = ufficio_finto(), (PAGINA_CRUSCOTTO,)
    else:
        dove = pagina_servita(Path(args.pagina), args.radice)
    if not args.ufficio and not Path(args.pagina).is_file():
        esito = _non_provato(args.seme, "la pagina non c'è")
    elif args.radice and not Path(args.pagina).resolve().is_relative_to(args.radice.resolve()):
        esito = _non_provato(args.seme, "la pagina non sta nella cartella del sito")
    else:
        with dove as indirizzo:
            esito = clic_a_caso(indirizzo, seme=args.seme, gesti=args.gesti, secondi=args.secondi, altre=altre)
    print(esito["riga"])
    for errore in esito["errori"]:
        print(f"  - {errore}")
    return {True: 0, False: 1, None: 3}[esito["ok"]]


if __name__ == "__main__":
    sys.exit(main())
