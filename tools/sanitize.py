"""Toglie da sola dalla pagina i dati inventati (telefoni, P.IVA, anni di fondazione, premi).

I modelli gratuiti li rimettono ciclo dopo ciclo; invece di respingere la pagina all'infinito,
la casa cancella il più piccolo elemento che li contiene (o la sola frase, se l'elemento è lungo).
"""
import re
from pathlib import Path

TAG_RE = re.compile(r"<!--.*?-->|<(/?)([a-zA-Z][\w-]*+)((?:[^>/]|/(?!>))*+)(/?)>", re.S)
VOID = {"img", "br", "hr", "input", "meta", "link", "source", "area", "base", "col", "embed", "wbr"}
REMOVABLE = {"li", "p", "span", "a", "div", "dd", "dt", "td", "small", "address", "strong", "em"}
MAX_BLOCK_TEXT = 140  # un elemento più lungo non si butta via: si toglie solo la frase
SKIP_CONTENT = ("style", "script")


def _nodes(html: str) -> list[dict]:
    """Elementi con inizio, fine e testo: (tag, start, end, text_len)."""
    stack: list[dict] = []
    nodes: list[dict] = []
    for m in TAG_RE.finditer(html):
        if m.group(2) is None:
            continue
        closing, tag, selfclose = m.group(1), m.group(2).lower(), m.group(4)
        if closing:
            for i in range(len(stack) - 1, -1, -1):
                if stack[i]["tag"] == tag:
                    node = stack[i]
                    del stack[i:]
                    node["end"] = m.end()
                    node["inner"] = html[node["open_end"]:m.start()]
                    nodes.append(node)
                    break
        elif tag not in VOID and not selfclose:
            stack.append({"tag": tag, "start": m.start(), "open_end": m.end()})
    return nodes


def _text(fragment: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", fragment)).strip()


def _in_skipped(html: str, pos: int) -> bool:
    for tag in SKIP_CONTENT:
        for m in re.finditer(rf"(?is)<{tag}\b.*?</{tag}>", html):
            if m.start() <= pos < m.end():
                return True
    return False


def _remove_at(html: str, pos: int, length: int, nodes: list[dict]) -> str:
    """Toglie il più piccolo elemento breve che contiene [pos, pos+length); altrimenti solo quel testo."""
    best = None
    for node in nodes:
        if node["tag"] in REMOVABLE and node["start"] <= pos and pos + length <= node["end"] \
                and len(_text(node["inner"])) <= MAX_BLOCK_TEXT:
            if best is None or node["end"] - node["start"] < best["end"] - best["start"]:
                best = node
    if best and re.search(r"[.!?]\s+\S", _text(best["inner"])):  # più frasi: si toglie solo quella col dato
        start, end = _sentence_span(html, pos, length)
        return html[:start] + html[end:]
    if best:
        return html[:best["start"]] + html[best["end"]:]
    return html[:pos] + html[pos + length:]


def _sentence_span(html: str, pos: int, length: int) -> tuple[int, int]:
    """Confini della frase che contiene la parte [pos, pos+length), dentro lo stesso testo (senza tag)."""
    start = max(html.rfind(">", 0, pos), html.rfind(".", 0, pos), html.rfind("!", 0, pos), html.rfind("?", 0, pos)) + 1
    ends = [i for i in (html.find("<", pos + length), html.find(".", pos + length)) if i != -1]
    end = min(ends) if ends else len(html)
    if end < len(html) and html[end] == ".":
        end += 1
    return start, end


LABEL_ONLY_RE = re.compile(
    r"(?is)<(p|li|span|div|dd|small|address)\b[^>]*>\s*(?:<[^>]+>\s*)*(?:telefono|tel|cellulare|cell|whatsapp|fax|p\.?\s?iva|partita\s+iva)\.?[\s:]*(?:<[^>]+>\s*)*</\1>")
DANGLING_SENTENCE_RE = re.compile(
    r"[^.!?<>]{0,200}\b(?:chiam\w*|telefon\w*|contatt\w*|scriv\w*)\b[^.!?<>]{0,200}?\b(?:il|al|allo|lo|numero|tel|telefono|n\.)\s{0,3}\.", re.I)


def _remove_orphans(html: str) -> tuple[str, int]:
    """Dopo aver tolto un numero restano etichette vuote ("Tel.") e frasi tagliate ("chiama il ."): si tolgono."""
    count = 0
    html, n = LABEL_ONLY_RE.subn("", html)
    count += n
    html, n = DANGLING_SENTENCE_RE.subn("", html)
    return html, count + n


def sanitize_invented(worktree: Path | str, task: str, page_name: str = "index.html") -> int:
    """Riscrive la pagina senza dati inventati: restituisce quante cose ha tolto."""
    from orchestrator import FACT_RE, PHONE_RE, VAT_RE  # le stesse regole del controllo
    page = Path(worktree) / page_name
    if not page.is_file():
        return 0
    html = page.read_text(errors="ignore")
    low_task, removed = task.lower(), 0
    for _ in range(40):  # ogni giro toglie una cosa e ricalcola le posizioni
        nodes = _nodes(html)
        target = None
        for m in re.finditer(r"(?is)<a\b[^>]*\bhref=[\"']tel:([^\"']*)[\"']", html):
            if re.sub(r"\D", "", m.group(1)) not in re.sub(r"\D", "", low_task):
                target = ("elem", m.start(), 1)
                break
        if target is None:
            for regex, kind in ((PHONE_RE, "elem"), (VAT_RE, "elem"), (FACT_RE, "frase")):
                for m in regex.finditer(html):
                    if _in_skipped(html, m.start()) or m.group(0).strip().lower() in low_task:
                        continue
                    if html.rfind(">", 0, m.start()) < html.rfind("<", 0, m.start()):
                        kind = "testo"  # dentro a un tag (per esempio meta description): si toglie solo il testo
                    target = (kind, m.start(), len(m.group(0)))
                    break
                if target:
                    break
        if target is None:
            break
        kind, pos, length = target
        if kind == "frase":
            start, end = _sentence_span(html, pos, length)
            html = html[:start] + html[end:]
        elif kind == "testo":
            start = pos - 1 if pos and html[pos - 1] == " " else pos
            html = html[:start] + html[pos + length:]
        else:
            html = _remove_at(html, pos, length, nodes)
        removed += 1
    html, orphans = _remove_orphans(html)
    removed += orphans
    if removed:
        html = re.sub(r"<(p|li|span|small|div)\b[^>]*>\s*</\1>", "", html)  # elementi rimasti vuoti
        page.write_text(html)
    return removed


def _words(text: str) -> set[str]:
    """Parole significative (4+ lettere, senza accenti né plurali semplici) per confrontare titolo e nome file."""
    import unicodedata
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    return {w.rstrip("aeio") for w in re.findall(r"[a-z]{4,}", plain)}


def attach_card_photos(worktree: Path | str, page_name: str = "index.html", make=None) -> int:
    """Mette nelle schede senza foto le immagini già create in assets/ e non usate (di solito perse in una riscrittura).

    Le schede sono 3-8 elementi fratelli con lo stesso class e un titolo h3/h4. Se le foto da rimettere non bastano e
    `make(prompt, percorso)` è dato, le mancanti si creano dal titolo e dalla descrizione della scheda.
    Restituisce quante schede ha sistemato.
    """
    root = Path(worktree)
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", page_name):
        return 0
    page = root / page_name
    assets = root / "assets"
    if not page.is_file() or not (assets.is_dir() or make):
        return 0
    assets.mkdir(exist_ok=True)
    html = page.read_text(errors="ignore")
    unused = [f.name for f in sorted(assets.iterdir())
              if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") and f.name not in html
              and not f.name.lower().startswith(("hero", "logo", "favicon"))]
    if not unused and not make:
        return 0
    groups: dict[tuple[int, str], list[dict]] = {}
    for node in _nodes(html):
        open_tag = html[node["start"]:node["open_end"]]
        cls = re.search(r"\bclass=[\"']([^\"']+)[\"']", open_tag)
        if node["tag"] in ("article", "div", "li", "section") and cls and re.search(r"<h[34]\b", node["inner"]):
            parent_key = (hash(cls.group(1)), cls.group(1))
            groups.setdefault(parent_key, []).append(node)
    done = 0
    fixed_zones = [n for n in _nodes(html) if n["tag"] in ("footer", "nav", "header")]
    candidates = []
    for cards in groups.values():
        cards = [c for c in cards if not any(o is not c and o["start"] < c["start"] < o["end"] and o in cards for o in cards)]
        if not 3 <= len(cards) <= 8 or any(z["start"] <= cards[0]["start"] < z["end"] for z in fixed_zones):
            continue
        if any(re.search(r"<img\b|<picture\b|url\(", c["inner"]) for c in cards):
            continue
        priced = all(re.search(r"€|eur\b|\d{1,9}[.,]\d{2}", _text(c["inner"]), re.I) for c in cards)
        candidates.append((priced, sum(len(_text(c["inner"])) for c in cards), cards))
    if candidates:  # una sola serie di schede: quella con i prezzi, altrimenti la più ricca di testo
        cards = max(candidates, key=lambda c: (c[0], c[1]))[2]
        titles = {}
        for card in cards:
            heading = re.search(r"(?is)<h[34]\b[^>]*>(.*?)</h[34]>", card["inner"])
            titles[card["start"]] = _text(heading.group(1)) if heading else "Piatto"
        pool, chosen = list(unused), {}
        for card in cards:  # prima l'abbinamento per parole in comune tra titolo e nome del file, poi l'ordine
            words = _words(titles[card["start"]])
            best = max(pool, key=lambda n: len(words & _words(Path(n).stem)), default=None)
            if best and words & _words(Path(best).stem):
                chosen[card["start"]] = best
                pool.remove(best)
        for card in cards:
            if card["start"] not in chosen and pool:
                chosen[card["start"]] = pool.pop(0)
        for n, card in enumerate(cards, 1):  # ancora senza foto: si crea dal titolo e dalla descrizione della scheda
            if card["start"] in chosen or make is None:
                continue
            description = _text(re.sub(r"(?is)<h[34]\b.*?</h[34]>", " ", card["inner"]))[:140]
            name = f"scheda-{n}.jpg"
            try:
                make(f"Close-up product photo of: {titles[card['start']]}. {description}. Plain neutral background, "
                     "no landscape, no text", assets / name)
                chosen[card["start"]] = name
            except Exception:  # noqa: BLE001 - una foto non creata non ferma la pagina
                continue
        for card in sorted(cards, key=lambda c: -c["start"]):
            photo, title = chosen.get(card["start"]), titles[card["start"]]
            if not photo:
                continue
            img = (f'<img src="assets/{photo}" alt="{title}" loading="lazy" '
                   'style="width:100%;height:200px;object-fit:cover;display:block">')
            html = html[:card["open_end"]] + img + html[card["open_end"]:]
            done += 1
    if done:
        with open(page, "w", encoding="utf-8") as fuori:
            fuori.write(html)
    return done


def ensure_html_lang(worktree: Path | str, page_name: str = "index.html", lang: str = "it") -> bool:
    """Dichiara la lingua della pagina (`<html lang="it">`) se manca: la casa lo scrive da sola."""
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", page_name):
        return False
    page = Path(worktree) / page_name
    if not page.is_file():
        return False
    html = page.read_text(errors="ignore")
    match = re.search(r"<html\b([^>]*)>", html, re.I)
    if not match or re.search(r"\blang\s*=", match.group(1), re.I):
        return False
    with open(page, "w", encoding="utf-8") as fuori:
        fuori.write(html[:match.end(1)] + f' lang="{lang}"' + html[match.end(1):])
    return True
