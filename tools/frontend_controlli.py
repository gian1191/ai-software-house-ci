"""Controlli meccanici sui siti e sulle pagine: le espressioni regolari che riconoscono dati inventati, foto, lingue."""
import logging
import re
from pathlib import Path

from tools import workspace

log = logging.getLogger("orchestrator")

FRONTEND_KEYWORDS = ["frontend", "landing", "interfaccia", "sito", "sito web", "pagina web", "ui", "css", "dashboard",
                     "homepage", "home page", "website", "web app", "webapp", "e-commerce", "ecommerce", "portfolio"]

FRONTEND_FILES = (".html", ".htm", ".css", ".jsx", ".tsx", ".vue")
IMAGE_WANTED_RE = re.compile(r"\b(immagin[ei]|foto|fotograf\w+|hero)\b", re.I)
IMAGE_USED_RE = re.compile(r"""(?:src\s{0,20}=\s{0,20}["'][^"']{1,300}\.(?:jpe?g|png|webp|avif|svg)|url\(\s{0,20}["']?[^)"']{1,300}\.(?:jpe?g|png|webp|avif|svg))""", re.I)
FAKE_DATA_RE = re.compile(r"123456|lorem ipsum|john doe|jane doe|\bacme\b", re.I)
PHONE_RE = re.compile(r"(?<![\w.#-])(?:\+\d{1,3}[\s.-]?\(?\d{1,4}\)?(?:[\s.-]?\d{2,4}){2,4}|[03]\d{1,3}[\s.-]\d{3}[\s.-]?\d{3,4})(?![\w])")
CARD_WORDS_RE = re.compile(r"immagin|foto|fotograf|hero|galleria|image|photo|picture|gallery", re.I)  # il task chiede immagini: le schede le hanno
FACT_RE = re.compile(r"(?:\bnel\s+(?:19|20|21)\d\d\b|(?-i:\b(?i:il|la)\s+nostr[oa]\s+[a-zà-ù]+\s+[A-Z][a-zà-ù]+)|\bsince\s+(?:19|20)\d\d\b|\bfounded\b|\baward[- ]winning\b|\bover\s+\d{1,3}\s+years\b|\bin\s+(?:19|20)\d\d\s+we\b|(?-i:\bdi\s+[A-Z][a-zà-ù]+,\s+(?:il|la)\s+\w+)|\bdal(?:l')?\s*(?:19|20)\d\d\b|\bdal\s+'?\d\d\b|\bfondat[oa]\b|\b(?:da|di|oltre)\s+\d{1,3}\s+anni\b|"
                     r"\bpremiat[oaie]\b|\bstell[ae]\s+michelin\b|\bgambero\s+rosso\b|\bguida\s+michelin\b|\bcertificat[oaie]\b|"
                     r"\bgenerazion[ei]\b|\bdal\s+(?:nonno|nonna)\b|\b\d{2,}\s+(?:clienti|recensioni|piatti serviti)\b)", re.I)
VAT_RE = re.compile(r"(?:p\.?\s?iva|partita iva)\D{0,6}\d{11}", re.I)
MONOLINGUAL_RE = re.compile(r"solo italiano|monolingua|senza multilingua|una sola lingua|only italian|single[- ]language", re.I)


DESIGN_DIGEST_CHARS = 3000


def is_frontend_task(text: str) -> bool:
    """Il testo parla di costruire un'interfaccia (parole intere, così "build" o "guida" non contano).
    I nomi di file tecnici (.css, .html, .htm, .js) vengono ignorati: non sono richieste di interfaccia."""
    senza_file = re.sub(r"[\w./-]{1,200}\.(?:css|html?|js)\b", " ", (text or "").lower())
    senza_file = re.sub(r"<{7} search.*?>{7} replace|<{3}file.*?file>{3}", " ", senza_file, flags=re.S)
    return any(re.search(rf"\b{re.escape(k)}\b", senza_file) for k in FRONTEND_KEYWORDS)


def design_digest(worktree: Path) -> str:
    """Inizio del DESIGN.md del progetto (palette e tipografia con i valori esatti), per i prompt di Developer e QA."""
    try:
        text = (Path(worktree) / "DESIGN.md").read_text(errors="ignore")
    except OSError:
        return ""
    body = text.split("\n---\n", 1)[-1] if text.startswith("---") else text
    start = body.find("colors:")
    chunk = body[start if start != -1 else 0:][:DESIGN_DIGEST_CHARS]
    return ("DESIGN.md del progetto: colori, font e spaziatura vanno presi da qui con questi valori esatti, "
            "mai inventati:\n" + chunk.rsplit("\n", 1)[0]) if chunk.strip() else ""


def page_outline(worktree: Path, limit: int = 2500) -> str:
    """Struttura reale della pagina (sezioni, titoli, pulsanti, immagini): il diff passato al QA è troncato e
    il QA gratuito dichiarava "manca la sezione orari" quando la sezione c'era, oltre il taglio."""
    page = Path(worktree) / "index.html"
    if not page.is_file():
        return ""
    html = re.sub(r"(?is)<(style|script).*?</\1>|<!--.*?-->", " ", page.read_text(errors="ignore"))
    strip = lambda t: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t)).strip()
    lines = [f"- {m.group(1).lower()}: {strip(m.group(2))[:80]}"
             for m in re.finditer(r"(?is)<(h[1-3]|button|footer)\b[^>]*>(.*?)</\1>", html) if strip(m.group(2))]
    lines += [f"- sezione id=\"{m.group(1)}\"" for m in re.finditer(r"(?i)<section[^>]*\bid=[\"']([^\"']+)", html)]
    lines += [f"- immagine: {m.group(1)}" for m in re.finditer(r"(?i)<img[^>]*\bsrc=[\"']([^\"']+)", html)]
    return ("Struttura REALE di index.html (letta dal file, completa: fidati di questa e non del diff troncato):\n"
            + "\n".join(lines))[:limit] if lines else ""




def i18n_problem(text: str) -> str:
    """Una pagina web si consegna predisposta al multilingua: testi con chiave, dizionario con più lingue, selettore."""
    keyed = len(re.findall(r"data-i18n(?:-[\w]+)?\s*=", text))
    languages = re.search(r"(?:I18N|i18n|translations|TRANSLATIONS|dict)\s*=\s*\{[^;]*?[\"']?\b(?:en|EN)\b[\"']?\s*:", text, re.S) \
        or re.search(r"[\"']lang/\w+\.json[\"']|[\"']locales?/", text)
    switcher = re.search(r"data-lang\b|setLang\s*\(|lang-switch|language-switch|hreflang", text)
    missing = []
    if keyed < 3:
        missing.append("i testi non hanno la chiave `data-i18n`")
    if not languages:
        missing.append("manca il dizionario con almeno italiano e inglese (I18N = { it: {...}, en: {...} })")
    if not switcher:
        missing.append("manca il selettore di lingua (pulsanti IT / EN con setLang)")
    if not missing:
        return ""
    return ("Pagina non predisposta al multilingua: " + "; ".join(missing)
            + ". Regola della casa: ogni pagina nasce con italiano e inglese e un selettore di lingua (skill multilingua-predisposto).")


def seed_design_md(task: str, worktree: Path, house_dir: Path) -> str | None:
    """Copia il file DESIGN.md nella radice del worktree se non esiste e il task contiene una parola chiave frontend."""
    task_lower = task.lower()
    if not is_frontend_task(task_lower):
        return None
    design_md_path = worktree / "DESIGN.md"
    if design_md_path.exists():
        return None
    design_md_dir = house_dir / "riferimenti" / "awesome-design-md" / "design-md"
    if not design_md_dir.exists():
        return None
    for folder in design_md_dir.iterdir():
        if folder.is_dir():
            folder_name = folder.name.replace(".app", "").replace("-", "").replace(".", "").lower()
            if folder_name and re.search(rf"\b{re.escape(folder_name)}\b", task_lower):
                try:
                    design_md_file = folder / "DESIGN.md"
                    if design_md_file.exists():
                        with open(design_md_file, "r") as f:
                            content = f.read()
                        with open(design_md_path, "w") as f:
                            f.write(content)
                        print(f"🎨 DESIGN.md di {folder.name} copiato nel progetto")
                        return folder.name
                except Exception as e:
                    log.warning(f"Errore durante la copia di DESIGN.md: {e}")
    return None


def _commit_quietly(root: Path, message: str) -> None:
    """Commit delle riparazioni automatiche: fuori da un repository (o se git fallisce) non è un errore."""
    try:
        workspace.commit_all(root, message)
    except Exception as err:  # noqa: BLE001 - la riparazione è già scritta su disco
        log.warning("commit della riparazione non riuscito: %s", err)


def frontend_gaps(task: str, worktree: Path, translate=None) -> list[str]:
    """Controlli meccanici su un frontend: i modelli gratuiti ignorano spesso le istruzioni dei prompt.

    Colore primario del DESIGN.md mai usato, immagine chiesta ma assente, dati finti. Ogni voce è un
    ordine preciso per il Developer; il QA non li vedeva e approvava.
    """
    root = Path(worktree)
    from tools.sanitize import sanitize_invented
    from tools.sanitize import ensure_html_lang
    if ensure_html_lang(root):
        print("   🌍 Aggiunto <html lang=\"it\"> alla pagina")
        _commit_quietly(root, "Ai-Software-House: lingua della pagina dichiarata")
    if (cleaned := sanitize_invented(root, task)):  # telefoni, P.IVA e fatti inventati: li toglie la casa
        print(f"   🧹 Tolti {cleaned} dati inventati dalla pagina (telefoni, anni, premi)")
        _commit_quietly(root, "Ai-Software-House: tolti i dati inventati dalla pagina")
    files = [p for p in sorted(root.rglob("*")) if p.suffix.lower() in FRONTEND_FILES and p.is_file()
             and "node_modules" not in p.parts and ".git" not in p.parts and len(p.relative_to(root).parts) <= 4][:30]
    if not files:
        return []
    text = "\n".join(p.read_text(errors="ignore") for p in files)
    gaps = []
    design = root / "DESIGN.md"
    if design.is_file():
        match = re.search(r"^\s*primary:\s*[\"']?(#[0-9a-fA-F]{6})", design.read_text(errors="ignore"), re.M)
        if match and match.group(1).lower() not in text.lower():
            gaps.append(f"Il DESIGN.md indica il colore primario {match.group(1)} ma nessun file HTML/CSS lo usa: "
                        "definisci la variabile CSS con quel valore e usala per pulsanti e link.")
    if IMAGE_WANTED_RE.search(task) and not IMAGE_USED_RE.search(text):
        gaps.append("Il task chiede un'immagine ma la pagina non ne usa nessuna: scrivi una riga "
                    "'IMMAGINE: assets/hero.jpg | descrizione in inglese' e usa assets/hero.jpg nell'HTML con un alt.")
    defined = set(re.findall(r"(--[\w-]+)\s*:", text))
    undefined = sorted({v for v in re.findall(r"var\(\s*(--[\w-]+)\s*\)", text)} - defined)
    if undefined:
        gaps.append("Variabili CSS usate ma mai definite (il colore o la misura va perso): " + ", ".join(undefined[:8])
                    + ". Definiscile in :root con i valori del DESIGN.md oppure usa i nomi che hai già definito.")
    fake = FAKE_DATA_RE.search(text)
    if fake:
        gaps.append(f"Dati finti nel testo ('{fake.group(0)}'): togli numeri di telefono, P.IVA e nomi di "
                    "comodo, oppure usa un segnaposto chiaro come [telefono].")
    visible = re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(style|script).*?</\1>|<!--.*?-->", " ", text))
    facts = [m.group(0) for m in FACT_RE.finditer(visible) if m.group(0).lower() not in task.lower()]
    if facts:
        gaps.append(f"Fatti inventati nel testo ('{facts[0]}'): anni di fondazione, premi, certificazioni e numeri non "
                    "dati dal task non vanno scritti. Togli la frase o riformulala senza date, premi o cifre.")
    candidates = re.findall(r"""(?:src\s*=|url\()\s*["']?(https?://[^"')\s>]{1,500})|(https?://images\.unsplash\.com[^"')\s>]{0,500})""", text, re.I)
    external = [a or b for a, b in candidates if re.search(r"\.(?:jpe?g|png|webp|avif)\b|unsplash\.com", a or b, re.I)]
    if external:
        gaps.append(f"Immagine presa da un sito esterno ({external[0][:60]}): usa solo immagini nella cartella assets/, "
                    "create con 'IMMAGINE: assets/nome.jpg | descrizione', mai link a siti esterni.")
    if "<html" in text.lower() and not MONOLINGUAL_RE.search(task) and i18n_problem(text):
        # Il multilingua lo aggiunge la casa a pagina finita: il Developer gratuito non ce la faceva nei cicli a disposizione
        from tools.i18n import add_multilingua
        if (keys := add_multilingua(root, translate)):
            print(f"   🌍 Multilingua aggiunto in automatico: {keys} testi con chiave, dizionario IT/EN e selettore")
            _commit_quietly(root, "Ai-Software-House: multilingua predisposto in automatico")
            text = "\n".join(p.read_text(errors="ignore") for p in files)
    if "<html" in text.lower() and not MONOLINGUAL_RE.search(task) and (problem := i18n_problem(text)):
        gaps.append(problem)
    invented = [m.group(0).strip() for m in PHONE_RE.finditer(
                    re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(style|script).*?</\1>", " ", text)))
                if m.group(0).strip() not in task] + [m.group(0) for m in VAT_RE.finditer(text)]
    if invented:
        gaps.append(f"Numeri inventati nella pagina ('{invented[0]}'): telefono e P.IVA non vanno inventati, "
                    "se il task non li dà togli del tutto quella riga (niente icone o etichette vuote, niente segnaposto).")
    from tools.render_check import render_problems
    cards = bool(CARD_WORDS_RE.search(task))
    shown = render_problems(worktree, cards_need_photos=cards)
    if cards and any("schede" in f for f in shown):
        # Chrome conferma schede senza foto: tornano quelle già create e non usate, abbinate al nome del piatto.
        from tools.sanitize import attach_card_photos
        from tools.imagegen import generate

        def make_photo(prompt: str, dest: Path) -> None:
            generate(prompt, dest, 800, 600)
        if (attached := attach_card_photos(root, make=make_photo)):
            print(f"   🖼️  Rimesse le foto in {attached} schede")
            _commit_quietly(root, "Ai-Software-House: foto rimesse nelle schede")
            shown = render_problems(worktree, cards_need_photos=cards)
    if any("scorre in orizzontale" in f for f in shown):
        from tools.render_check import repair_overflow
        if (fixed := repair_overflow(worktree)):
            print(f"   🛠️  Scorrimento orizzontale su telefono riparato in automatico ({fixed} regole)")
            _commit_quietly(root, "Ai-Software-House: riparato lo scorrimento orizzontale su telefono")
            shown = render_problems(worktree, cards_need_photos=cards)
    if any("poco leggibile" in f for f in shown):
        # I modelli gratuiti non sistemano il contrasto in tempo utile: lo ripara la casa con una regola CSS.
        from tools.render_check import repair_contrast
        if fixed := repair_contrast(worktree):
            print(f"   🛠️  Contrasto riparato in automatico su {fixed} testi")
            _commit_quietly(Path(worktree), "Ai-Software-House: riparazione automatica del contrasto")
            shown = render_problems(worktree, cards_need_photos=bool(CARD_WORDS_RE.search(task)))
    if shown:
        gaps.append("Difetti nella pagina vista nel browser: " + "; ".join(shown[:6])
                    + ". Correggi il CSS o l'HTML (per esempio width:100% e object-fit:cover sulle foto; testo sopra una foto: "
                    "aggiungi un velo scuro con linear-gradient(rgba(13,37,61,.4), rgba(13,37,61,.4)) (mai più scuro di .55, la foto deve restare visibile) e testo bianco).")
    return gaps


def false_css_claims(issues: list[dict], worktree: Path) -> list[dict]:
    """Accuse del QA del tipo "la variabile --x non è definita" quando il codice la definisce: sono sbagliate."""
    text = "".join(f.read_text(errors="ignore") for pattern in ("*.css", "*.html")
                   for f in Path(worktree).rglob(pattern) if ".git" not in f.parts)
    defined = set(re.findall(r"(--[\w-]+)\s*:", text))
    wrong = []
    for issue in issues:
        claim = str(issue.get("problema") or issue.get("problem") or "")
        names = re.findall(r"--[\w-]+", claim)
        if names and re.search(r"non (?:sono |è |e' )?defini|undefined|mancan", claim, re.I) \
                and all(n in defined for n in names):
            wrong.append(issue)
    return wrong
