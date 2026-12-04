"""Verifica la pagina renderizzata in Chrome: difetti che il QA gratuito non vede leggendo il codice.

Usa il Chrome installato sul Mac. Se non c'è, o se Playwright manca, non controlla niente (lista vuota).
"""
import logging
from pathlib import Path

log = logging.getLogger(__name__)

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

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
    if not page.is_file() or not Path(CHROME).exists():
        return 0
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME)
            try:
                tab = browser.new_page(viewport={"width": 1280, "height": 800})
                tab.goto(page.resolve().as_uri(), wait_until="load")
                tab.wait_for_timeout(2500)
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
    if not re.match(r"^[A-Za-z0-9_.-]{1,100}$", page_name) or not page.is_file() or not Path(CHROME).exists():
        return 0
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME)
            try:
                tab = browser.new_page(viewport={"width": 375, "height": 800})
                tab.goto(page.resolve().as_uri(), wait_until="load")
                tab.wait_for_timeout(2000)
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
    if not page.is_file() or not Path(CHROME).exists():
        return []
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return []
    problems: list[str] = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=CHROME)
            try:
                for label, width, height in (("desktop", 1280, 800), ("telefono", 375, 800)):
                    tab = browser.new_page(viewport={"width": width, "height": height})
                    tab.goto(page.resolve().as_uri(), wait_until="load")
                    tab.wait_for_timeout(2500)  # animazioni di ingresso finite
                    found = tab.evaluate(PAGE_SCRIPT, cards_need_photos)
                    if tab.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2"):
                        wide = tab.evaluate("""() => [...document.querySelectorAll('body *')]
                            .filter(e => e.getBoundingClientRect().right > window.innerWidth + 2)
                            .slice(0, 3).map(e => e.tagName.toLowerCase() + (e.className ? '.' + String(e.className).split(' ')[0] : ''))""")
                        found.append("la pagina scorre in orizzontale"
                                     + (f" (escono dallo schermo: {', '.join(wide)})" if wide else ""))
                    problems += [f"[{label}] {f}" for f in dict.fromkeys(found)]
                    if label == "desktop":
                        problems += contrast_problems(tab, label)
                        problems += veiled_photo_problems(tab, label)
                    tab.close()
            finally:
                browser.close()
    except Exception as err:  # noqa: BLE001 - il controllo non deve mai fermare la casa
        log.warning("controllo della pagina renderizzata non riuscito: %s", err)
        return []
    return problems
