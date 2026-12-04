"""Multilingua automatico per una pagina web: chiavi sui testi, dizionario italiano e inglese, selettore di lingua.

Il Developer gratuito non riusciva a scrivere anche il dizionario nei cicli a disposizione: la casa lo aggiunge
da sola a pagina finita, in modo meccanico. L'inglese lo traduce il modello (`translate`); se non risponde,
il dizionario inglese ripete l'italiano: l'infrastruttura c'è e le traduzioni si completano dopo.
"""
import json
import re
from pathlib import Path
from typing import Callable, Optional

from tools.sanitize import _nodes, _text

TEXT_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "a", "button", "span", "label", "small", "td", "th",
             "dt", "dd", "figcaption", "strong", "em", "b", "i", "summary", "legend", "blockquote", "cite", "address"}
BLOCK_TAGS = ("div", "p", "ul", "ol", "li", "section", "article", "header", "footer", "nav", "main", "table", "tr",
              "td", "th", "form", "h1", "h2", "h3", "h4", "h5", "h6", "dl", "dt", "dd", "figure", "select", "option",
              "button", "aside", "details", "summary", "address", "blockquote", "svg", "script", "style", "iframe")
BLOCK_RE = re.compile(r"<\s*(?:" + "|".join(BLOCK_TAGS) + r")\b", re.I)
SKIP_ZONES = ("script", "style", "svg", "head", "noscript", "textarea")
CHUNK = 40

START, END = "<!-- i18n-auto -->", "<!-- /i18n-auto -->"
MARKED_RE = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
OWN_ATTRS_RE = re.compile(r' data-i18n(?:-alt)?="[^"]*"')

SWITCHER_CSS = (".lang-switch{position:fixed;right:16px;bottom:16px;z-index:1000;display:flex;gap:4px;padding:4px;"
                "background:rgba(13,37,61,.92);border-radius:999px;box-shadow:0 4px 16px rgba(0,0,0,.25)}"
                ".lang-switch button{all:unset;cursor:pointer;color:#fff;font:600 12px/1 system-ui,sans-serif;"
                "padding:8px 12px;border-radius:999px;min-width:20px;text-align:center}"
                ".lang-switch button[aria-pressed=true]{background:#fff;color:#0d253d}"
                ".lang-switch button:focus-visible{outline:2px solid #fff;outline-offset:2px}")

SCRIPT = """<script>
const I18N = %s;
function setLang(code){
  if(!I18N[code]) code = 'it';
  document.documentElement.lang = code;
  document.querySelectorAll('[data-i18n]').forEach(function(el){ var v = I18N[code][el.dataset.i18n]; if(v !== undefined) el.innerHTML = v; });
  document.querySelectorAll('[data-i18n-alt]').forEach(function(el){ var v = I18N[code][el.dataset.i18nAlt]; if(v !== undefined) el.alt = v; });
  document.querySelectorAll('.lang-switch button').forEach(function(b){ b.setAttribute('aria-pressed', String(b.dataset.lang === code)); });
  try { localStorage.setItem('lang', code); } catch (e) {}
}
document.querySelectorAll('.lang-switch button').forEach(function(b){ b.addEventListener('click', function(){ setLang(b.dataset.lang); }); });
(function(){ var saved = null; try { saved = localStorage.getItem('lang'); } catch (e) {}
  var wanted = saved || (navigator.language || 'it').slice(0, 2);
  setLang(I18N[wanted] ? wanted : 'it'); })();
</script>"""


def _candidates(html: str) -> list[dict]:
    """Elementi con solo testo (e tag in linea) da tradurre, senza doppioni annidati e fuori da script e stile."""
    zones = [(m.start(), m.end()) for tag in SKIP_ZONES for m in re.finditer(rf"(?is)<{tag}\b.*?</{tag}>", html)]
    nodes = []
    for node in _nodes(html):
        open_tag = html[node["start"]:node["open_end"]]
        inner = node["inner"]
        if node["tag"] not in TEXT_TAGS or "data-i18n" in open_tag or BLOCK_RE.search(inner):
            continue
        if any(a <= node["start"] < b for a, b in zones):
            continue
        text = _text(inner)
        if len(text) < 2 or not re.search(r"[A-Za-zÀ-ÿ]{2,}", text):
            continue
        nodes.append(node)
    nodes.sort(key=lambda n: (n["start"], -(n["end"] - n["start"])))
    chosen: list[dict] = []
    for node in nodes:  # il più esterno vince: un <a> dentro a un <li> con solo testo resta nel <li>
        if not chosen or node["start"] >= chosen[-1]["end"]:
            chosen.append(node)
    return chosen


def _translate_all(texts: dict[str, str], translate: Optional[Callable[[str], str]]) -> dict[str, str]:
    """Inglese per ogni chiave: a gruppi, con il modello; dove manca resta l'italiano."""
    english = dict(texts)
    if translate is None:
        return english
    keys = list(texts)
    for i in range(0, len(keys), CHUNK):
        part = {k: texts[k] for k in keys[i:i + CHUNK]}
        try:
            reply = translate(json.dumps(part, ensure_ascii=False))
            match = re.search(r"\{.*\}", reply or "", re.S)
            got = json.loads(match.group(0)) if match else {}
        except Exception:  # noqa: BLE001 - una traduzione mancata non ferma la pagina
            continue
        for key, value in got.items():
            if key in part and isinstance(value, str) and value.strip():
                english[key] = value.strip()
    return english


def add_multilingua(worktree: Path | str, translate: Optional[Callable[[str], str]] = None,
                    page_name: str = "index.html") -> int:
    """Aggiunge chiavi, dizionario it/en e selettore. Restituisce quanti testi ha reso traducibili (0 = niente fatto)."""
    page = Path(worktree) / page_name
    if not page.is_file():
        return 0
    html = page.read_text(errors="ignore")
    if "<body" not in html.lower():
        return 0
    if START in html or "const I18N" in html:
        # una versione precedente (la nostra, anche rimasta a metà dopo una modifica del Developer): si toglie e si rifà
        if "const I18N" in MARKED_RE.sub("", html):
            return 0  # c'è un dizionario scritto a mano dal Developer: non lo si tocca
        html = OWN_ATTRS_RE.sub("", MARKED_RE.sub("", html))
    chosen = _candidates(html)
    alts = [m for m in re.finditer(r"(?i)<img\b[^>]*?\balt\s*=\s*\"([^\"]{2,})\"[^>]*>", html)
            if "data-i18n-alt" not in m.group(0)]
    if not chosen and not alts:
        return 0
    italian: dict[str, str] = {}
    edits: list[tuple[int, str, int, str]] = []  # (posizione, testo da inserire, lunghezza da togliere, ...)
    for n, node in enumerate(chosen, 1):
        key = f"t{n}"
        italian[key] = node["inner"].strip()
        tag_end = node["open_end"] - 1  # posizione di ">" dell'apertura
        if html[tag_end - 1] == "/":
            tag_end -= 1
        edits.append((tag_end, f' data-i18n="{key}"', 0, ""))
    for n, match in enumerate(alts, 1):
        key = f"a{n}"
        italian[key] = match.group(1)
        tag_end = match.end() - 1
        if html[tag_end - 1] == "/":
            tag_end -= 1
        edits.append((tag_end, f' data-i18n-alt="{key}"', 0, ""))
    for pos, text, _, _ in sorted(edits, key=lambda e: -e[0]):  # dal fondo, così le posizioni restano valide
        html = html[:pos] + text + html[pos:]
    english = _translate_all(italian, translate)
    dictionary = json.dumps({"it": italian, "en": english}, ensure_ascii=False).replace("</", "<\\/")
    switcher = (START + '<div class="lang-switch" role="group" aria-label="Language / Lingua">'
                '<button type="button" data-lang="it" aria-pressed="true">IT</button>'
                '<button type="button" data-lang="en" aria-pressed="false">EN</button></div>' + END)
    body = re.search(r"<body\b[^>]*>", html, re.I)
    if not body:  # una pagina senza <body> non si tocca
        return 0
    html = html[:body.end()] + switcher + html[body.end():]
    style = f"{START}<style>{SWITCHER_CSS}</style>{END}"
    html = html.replace("</head>", style + "</head>", 1) if "</head>" in html.lower() else style + html
    script = START + SCRIPT % dictionary + END
    html = re.sub(r"(?i)</body>", lambda m: script + "</body>", html, count=1) if re.search(r"(?i)</body>", html) else html + script
    page.write_text(html)
    return len(italian)
