#!/usr/bin/env python3
"""Ufficio virtuale della Ai-Software-House: tre omini pixel-art (PM, Dev, QA) che lavorano
nelle loro stanze mentre gira il ciclo di LangGraph, più una sala controllo con tutte le
sessioni, attive e passate.

Due metà nello stesso modulo:

- Emettitore (usato dall'orchestratore e da model_gateway): ogni evento si scrive subito,
  una riga JSON, in runs/<sessione>/events.jsonl. Il file è la fonte di verità: se l'ufficio
  è spento non si perde niente, e quando si riaccende rilegge tutto. `begin_session` ed
  `end_session` segnano inizio ed esito, `track(nome_nodo, funzione)` avvolge un nodo del
  grafo, `route` racconta dove va il grafo e perché, `llm_call` ogni chiamata a un modello,
  `emit(...)` un messaggio libero. Gli eventi partono solo dopo activate(), che chiama run()
  dell'orchestratore: i test che costruiscono il grafo non scrivono niente. ASH_OFFICE=0 lo
  disattiva.

- Server (processo a parte, resta acceso tra una sessione e l'altra):
      ~/Ai-Software-House/.venv/bin/python -m tools.visual_office
  poi si apre http://127.0.0.1:3002. Solo libreria standard: segue i file events.jsonl di
  tutte le sessioni e li manda ai browser con Server-Sent Events.
  Con --demo scrive una sessione finta per vedere l'ufficio senza far girare il ciclo.
"""

import argparse
import bisect
import contextvars
import errno
import hashlib
import html
import io
import json
import logging
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tools import cache_breve
from tools import claude_al_lavoro
from tools import lingua
from tools import notifica_mac
from tools import pr_aperte_elenco
from tools import git_cruscotto_gh
from tools import ufficio_pr_stato
from tools import ufficio_pubblicazione
from tools import ufficio_pr_stato
from tools import notifiche_http
from tools import percorso_sicuro
from tools import ferma_tutto
from tools import fila_casa
from tools import fila_vista
from tools import revisore_stato
from tools import risposta_compressa
from tools import rilancio
from tools import unioni_stato
from tools import sessioni_unite
from tools import static_lookup, static_unico
from tools import workspace
from tools.sessioni_scartate import elenco
from tools.sessione_unica_pagina import elenco_pagina

# Solo locale: il server ascolta su 127.0.0.1 e non esce dal Mac
LOCAL_SCHEME = "http"

HOUSE_DIR = Path(os.getenv("ASH_HOME", Path(__file__).resolve().parent.parent))
TEMPLATES = HOUSE_DIR / "templates" / "office"
RUNS_DIR = HOUSE_DIR / "runs"
EVENTS_FILE = "events.jsonl"
HOST, PORT = "127.0.0.1", 3002
# B89: gli script vengono solo dai file dell'ufficio (niente 'unsafe-inline'); la pagina non sta in riquadri di altri siti.
OFFICE_CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
              "frame-ancestors 'none'")

TASK_LIMIT = 600         # titolo di un ordine nelle liste (prima 160 e finiva troncato)
ORDER_TEXT_LIMIT = 6000  # testo completo di un ordine, di un compito o di un verdetto nel tab Ordini
DETAIL_LIMIT = 20000      # testo completo di un evento (risposta del modello, feedback, output)
DIFF_LIMIT = 40000        # diff del Developer allegato all'evento di fine nodo
STALL_SECONDS = 15 * 60   # una sessione in corso che tace da tanto è segnalata come "ferma?"
ABANDON_SECONDS = 2 * 3600  # solo per sessioni senza pid: oltre questo silenzio sono date per "interrotta?"
OPEN = ("in corso", "errore", "ferma?")  # stati di una sessione ancora aperta
RECENT_LIMIT = 3000        # eventi tenuti per la diretta (riprese dopo una disconnessione)
KEEP_CLOSED = 12           # sessioni chiuse con gli eventi in memoria; le altre solo col riassunto
HEAVY = ("detail", "diff", "tests", "sonar")  # campi che non viaggiano nella diretta, solo su richiesta
# U03: per quanti secondi il server tiene a mente la risposta delle rotte lente, invece di rifare i conti
CACHE_SECONDI = {"claude": 5, "fila": 5, "pubblicazione": 15}
# U06: i file della pagina che viaggiano schiacciati e non si riscaricano se non sono cambiati
FILE_LEGGERI = (".js", ".css", ".html", ".json")
# U07: gli errori del server finiscono qui, con il traceback (sul Mac: nel registro dell'ufficio)
log = logging.getLogger(__name__)
# Il browser ha chiuso la linea: non è un errore del server e non c'è nessuno a cui rispondere
LINEA_CADUTA = (ConnectionResetError, BrokenPipeError, TimeoutError)

# Nodo del grafo -> omino che lo rappresenta (e stanza in cui lavora).
AVATAR_OF = {
    "Product_Manager": "pm",
    "Ricercatore": "ricercatore",
    "Context_Builder": "dev",
    "Developer_Agent": "dev",
    "GitHub_Publisher": "dev",
    "Controlli_Automatici": "test",
    "Sonar_Agent": "sonar",
    "Rilascio_Git": "dev",
    "QA_Agent": "qa",
    "Pentest_Agent": "hacker",
    "Simulatore_iPhone": "iphone",
    "Planner": "planner",
    "Researcher": "researcher",
    "Skeptic": "skeptic",
    "Synthesizer": "synthesizer",
}

START_TEXT = {
    "Product_Manager": "Leggo la richiesta e scrivo i criteri di accettazione…",
    "Ricercatore": "Guardo i video su YouTube e scrivo il rapporto…",
    "Context_Builder": "Scelgo quali file del progetto leggere…",
    "Developer_Agent": "Scrivo il codice…",
    "Controlli_Automatici": "Lancio i test e il controllo SonarCloud…",
    "Sonar_Agent": "Leggo l'analisi di SonarCloud sul codice rilasciato…",
    "Rilascio_Git": "Pubblico il codice sul ramo e apro la Pull Request in bozza…",
    "QA_Agent": "Controllo il diff rispetto ai criteri…",
    "Pentest_Agent": "Attacco il codice in locale per trovare falle…",
    "Simulatore_iPhone": "Provo la pagina come su un iPhone e controllo che si tocchi bene…",
    "GitHub_Publisher": "Preparo la Pull Request…",
    "Planner": "Scompongo la domanda in sotto-domande…",
    "Researcher": "Rispondo alle sotto-domande con le fonti…",
    "Skeptic": "Cerco errori e affermazioni senza fonte…",
    "Synthesizer": "Scrivo la risposta finale…",
}

NODE_LABEL = {
    "Product_Manager": "Product Manager", "Ricercatore": "Ricercatore", "Context_Builder": "Context Builder", "Developer_Agent": "Developer",
    "Controlli_Automatici": "Test e Sonar", "QA_Agent": "QA", "Pentest_Agent": "Pentest", "GitHub_Publisher": "GitHub",
    "Simulatore_iPhone": "Simulatore iPhone",
    "__end__": "fine",
    "Planner": "Planner",
    "Researcher": "Researcher",
    "Skeptic": "Skeptic",
    "Synthesizer": "Synthesizer",
    "Sonar_Agent": "Sonar",
    "Rilascio_Git": "Rilascio Git",
}


# =======================================================================================
# Emettitore (lato orchestratore)
# =======================================================================================

_active = False  # lo accende run() dell'orchestratore: i test e gli import restano muti
_session: dict = {}  # progetto, sessione, task e ciclo della sessione di questo processo
_node: contextvars.ContextVar = contextvars.ContextVar("office_node", default=None)
_write_lock = threading.Lock()


def activate() -> None:
    global _active
    _active = enabled()


def enabled() -> bool:
    return os.getenv("ASH_OFFICE", "1").lower() not in ("0", "false", "no", "off")


def safe_session(name) -> str | None:
    """Il nome della sessione diventa una cartella di runs/: niente percorsi, niente caratteri di controllo (Cc) né
    mezzi caratteri (Cs), che il disco non accetta."""
    name = str(name or "").strip()
    if not name or "/" in name or "\\" in name or name.startswith("."):
        return None
    if any(unicodedata.category(c) in ("Cc", "Cs") for c in name):
        return None
    return name


def cartella_sessione(runs_dir: Path, name) -> Path | None:
    """La cartella runs/<sessione>, con il percorso vero già risolto; None se il nome non va bene o se la cartella
    (per esempio perché è un collegamento) porta fuori da runs/. Chi legge o scrive per nome passa da qui (S28)."""
    session = safe_session(name)
    if not session:
        return None
    try:
        return percorso_sicuro.dentro(runs_dir / session, runs_dir)
    except (OSError, ValueError):
        return None


FILES_SKIP_DIRS = {"llm", ".git", "node_modules", "__pycache__", "pulito", "venv", "dist", "build", "coverage"}  # registri interni, cache e dipendenze
FILES_SKIP_NAMES = {EVENTS_FILE, "finished"}
PROJECT_DIR = "worktree"  # il progetto su cui lavora la sessione: i suoi file sono il prodotto vero della casa
FILES_MAX = 300           # file elencati per area (sessione e progetto)
FILES_DEPTH = 5           # livelli di cartelle guardati dentro runs/<sessione>/
PREVIEW_LIMIT = 200_000   # byte mostrati nell'anteprima di testo
TEXT_KINDS = {".md": "text/markdown", ".txt": "text/plain", ".log": "text/plain", ".json": "application/json",
              ".csv": "text/csv", ".sh": "text/plain", ".yml": "text/plain", ".yaml": "text/plain",
              ".html": "text/plain", ".css": "text/plain", ".js": "text/plain", ".py": "text/plain"}
IMAGE_KINDS = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}

DELIVERABLE_EXT = {".html", ".htm", ".css", ".js", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico",
                   ".pdf", ".zip", ".md", ".woff", ".woff2", ".mp4", ".webm"}
SESSION_DELIVERABLE = ("rapporto", "report", "sintesi")  # nell'area sessione contano solo rapporti finali e zip
NON_DELIVERABLE_DIRS = {"tests", "test", "__tests__", "spec", "screens", "screenshots", "screenshot", "tmp", "temp",
                        "logs", "log", "ricerca", "checklist", "cache", "coverage", "docs"}
NON_DELIVERABLE_NAME = re.compile(r"(checklist|(^|[-_.])logs?([-_.]|$)|eventi|events|(^|[-_.])(test|spec|prova|debug|screen|screenshot)([-_.]|$)|"
                                  r"\.(test|spec|min)\.|^(package(-lock)?|tsconfig|license)\b)", re.I)
VERSION_SUFFIX = re.compile(r"[-_.](?:20\d{6}|\d{8})(?:[-_]?\d{4,6})?$")  # nome-20261029-101500: copia di lavoro con data e ora


def is_deliverable(rel: str) -> bool:
    """True solo per i file definitivi utili all'utente finale (sito, immagini, zip, rapporto finale):
    niente checklist, log, eventi, test, screenshot di prova, cartelle di lavoro o file di configurazione."""
    parts = Path(rel).parts
    if not parts:
        return False
    in_project = parts[0] == PROJECT_DIR
    inner = parts[1:] if in_project else parts
    if not inner or any(part.lower() in NON_DELIVERABLE_DIRS for part in inner[:-1]):
        return False
    name = Path(inner[-1])
    suffix = name.suffix.lower()
    if suffix not in DELIVERABLE_EXT or NON_DELIVERABLE_NAME.search(name.name):
        return False
    if in_project:
        return suffix != ".md" or len(inner) == 1   # i .md di progetto: solo quelli in radice (LEGGIMI, README)
    return len(inner) == 1 and (suffix in (".zip", ".pdf") or name.stem.lower().startswith(SESSION_DELIVERABLE))


def _only_latest_version(found: list[dict]) -> list[dict]:
    """Tra le copie con suffisso data/ora di uno stesso file resta solo la più recente; se esiste
    la versione senza suffisso, quella è l'unica che conta."""
    groups: dict[tuple, list[dict]] = {}
    for item in found:
        path = Path(item["path"])
        base = VERSION_SUFFIX.sub("", path.stem)
        groups.setdefault((path.parent, base, path.suffix.lower()), []).append(item)
    keep: list[dict] = []
    for items in groups.values():
        plain = [i for i in items if not VERSION_SUFFIX.search(Path(i["path"]).stem)]
        keep += plain or [max(items, key=lambda i: i["mtime"])]
    return keep


def file_kind(path: Path) -> str:
    """Tipo in parole semplici per l'elenco dei file."""
    suffix = path.suffix.lower()
    if suffix in IMAGE_KINDS or suffix == ".svg":
        return "immagine"
    if suffix == ".md":
        return "rapporto" if path.stem.lower().startswith(("rapporto", "report", "sintesi")) else "testo formattato"
    if suffix == ".html":
        return "pagina web"
    if suffix in (".css", ".js", ".py", ".sh"):
        return "codice"
    if suffix == ".json":
        return "dati"
    if suffix in TEXT_KINDS:
        return "testo"
    return "altro"


def _scan_files(base: Path, prefix: str, skip_project: bool) -> list[dict]:
    found: list[dict] = []
    stack = [(base, 0)]
    while stack and len(found) < FILES_MAX:
        folder, depth = stack.pop()
        try:
            entries = sorted(folder.iterdir())
        except OSError:
            continue
        for entry in entries:
            if entry.name.startswith(".") or entry.is_symlink():
                continue
            if entry.is_dir():
                skipped = entry.name in FILES_SKIP_DIRS or (skip_project and depth == 0 and entry.name == PROJECT_DIR)
                if depth + 1 < FILES_DEPTH and not skipped:
                    stack.append((entry, depth + 1))
            elif entry.is_file() and not (not prefix and depth == 0 and entry.name in FILES_SKIP_NAMES):
                try:
                    info = entry.stat()
                except OSError:
                    continue
                suffix = entry.suffix.lower()
                if not is_deliverable(prefix + entry.relative_to(base).as_posix()):
                    continue
                found.append({"path": prefix + entry.relative_to(base).as_posix(), "name": entry.name,
                              "kind": file_kind(entry), "area": "progetto" if prefix else "sessione",
                              "size": info.st_size, "mtime": info.st_mtime,
                              "preview": "image" if suffix in IMAGE_KINDS else "text" if suffix in TEXT_KINDS else None})
                if len(found) >= FILES_MAX:
                    break
    return found


def session_files(runs_dir: Path, session: str) -> list[dict]:
    """File definitivi (vedi is_deliverable) di runs/<sessione>/ e del progetto (runs/<sessione>/worktree/),
    senza file di lavoro, registri interni, cache, dipendenze e file nascosti. I collegamenti simbolici si
    ignorano, così nulla esce dalla cartella della sessione."""
    base = cartella_sessione(runs_dir, session)
    if not base or not base.is_dir() or (runs_dir / str(session).strip()).is_symlink():
        return []
    found = _scan_files(base, "", skip_project=True)
    project = base / PROJECT_DIR
    if project.is_dir() and not project.is_symlink():
        found += _scan_files(project, PROJECT_DIR + "/", skip_project=False)
    return sorted(_only_latest_version(found), key=lambda f: f["mtime"], reverse=True)


def resolve_session_file(runs_dir: Path, session: str, rel: str) -> Path | None:
    """Il file chiesto, solo se sta davvero dentro runs/<sessione>/ e tra quelli elencati."""
    base = cartella_sessione(runs_dir, session)
    if not base or not rel or "\\" in rel or "\0" in rel:
        return None
    parts = Path(rel).parts
    if Path(rel).is_absolute() or ".." in parts or len(parts) > FILES_DEPTH:
        return None
    if any(part.startswith(".") or part in FILES_SKIP_DIRS for part in parts) or (len(parts) == 1 and parts[0] in FILES_SKIP_NAMES):
        return None
    if not is_deliverable(Path(rel).as_posix()):
        return None
    candidate = base.joinpath(*parts)
    try:
        if any(p.is_symlink() for p in [candidate, *candidate.parents] if base in p.parents or p == candidate):
            return None
        target = candidate.resolve()
    except OSError:
        return None
    return target if base in target.parents and target.is_file() else None


def append_event(runs_dir: Path, event: dict) -> bool:
    """Aggiunge una riga a runs/<sessione>/events.jsonl. Non solleva mai: l'ufficio non deve
    fermare il ciclo. Il nome della sessione può arrivare dalla pagina: si scrive solo dentro runs/."""
    folder = cartella_sessione(runs_dir, event.get("session"))
    if not folder:
        return False
    try:
        line = json.dumps(event, ensure_ascii=False, default=str) + "\n"
        with _write_lock:
            registro = percorso_sicuro.dentro(folder / EVENTS_FILE, runs_dir)
            folder.mkdir(parents=True, exist_ok=True)
            with open(registro, "a", encoding="utf-8") as handle:
                handle.write(line)
        return True
    except (OSError, ValueError, TypeError, RecursionError):  # disco, testo o dati che non si possono scrivere
        return False


def emit(node: str | None, phase: str, text: str = "", *, detail=None, **extra) -> None:
    """Registra un evento di `node` (di default il nodo in corso). Fasi: session_start, start,
    say, tool, llm, route, end, error, session_end. Non blocca e non solleva mai."""
    if not _active:
        return
    node = node or _node.get()
    info = {key: _session.get(key) for key in ("project", "session", "task", "cycle")}
    info.update({k: v for k, v in extra.items() if k in info and v not in (None, "")})
    extra = {k: v for k, v in extra.items() if k not in info}
    summary = summarize(text)
    event = {"node": node, "avatar": AVATAR_OF.get(node, "house"), "phase": phase, "text": summary,
             "ts": time.time(), **info, **extra}
    full = str(text if detail is None else detail).strip()
    if full and full != summary:
        event["detail"] = full if len(full) <= DETAIL_LIMIT else full[:DETAIL_LIMIT] + "\n[… tagliato …]"
    append_event(RUNS_DIR, event)


def _readable_json(text: str) -> str | None:
    """Un oggetto JSON (come il task del PM) scritto come testo: titolo, descrizione, poi i
    campi restanti come "chiave: valore" e le liste come punti. None se non è JSON."""
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start or text[:start].strip("` \n").removeprefix("json").strip():
        return None
    try:
        data = json.loads(text[start:end + 1])
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None

    def value(v) -> str:
        if isinstance(v, list):
            return " ".join(f"• {value(x)}" for x in v)
        if isinstance(v, dict):
            return "; ".join(f"{k}: {value(x)}" for k, x in v.items())
        return str(v)

    first = [k for k in ("titolo", "title", "task", "descrizione", "description") if data.get(k)]
    rest = [k for k in data if k not in first and k != "id" and data[k] not in (None, "", [], {})]
    parts = [f"{value(data[k])}{'.' if k in ('titolo', 'title') else ''}" for k in first]
    parts += [f"{k.replace('_', ' ').capitalize()}: {value(data[k])}" for k in rest]
    return " ".join(parts)


def cut_text(text: str, limit: int) -> str:
    """Il testo accorciato senza spezzare il senso: frasi intere finché stanno nel limite; se già
    la prima è più lunga, si taglia a fine parola (con «…»), mai a metà."""
    if len(text) <= limit:
        return text
    head = text[:limit]
    ends = [m.end() for m in re.finditer(r"[.!?](?=\s|$)", head)]
    if ends and ends[-1] >= limit * 0.4:
        return head[:ends[-1]].strip()
    return head.rsplit(" ", 1)[0].rstrip(",;:-– ") + "…" if " " in head else head.rstrip() + "…"


def summarize(text: str, limit: int = 1200) -> str:
    """Sintesi da fumetto: niente blocchi di codice o SEARCH/REPLACE, il feedback se è JSON del QA,
    gli altri JSON (task del PM) scritti come testo."""
    text = str(text or "")
    match = re.search(r'"feedback"\s*:\s*"((?:[^"\\]|\\.)*)"', text)
    if match:
        try:
            text = json.loads(f'"{match.group(1)}"')
        except json.JSONDecodeError:
            text = match.group(1)
    else:
        text = _readable_json(text) or text
    text = re.split(r"^FILE:|^<<<<<<< SEARCH", text, maxsplit=1, flags=re.M)[0]
    text = re.sub(r"```.*?(```|$)", " ", text, flags=re.S)
    text = re.sub(r"[#*_`>|]+", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return cut_text(text, limit)


def _elapsed(text: str) -> int:
    """Secondi da `ps -o etime` ([[gg-]hh:]mm:ss)."""
    days, _, clock = text.strip().rpartition("-")
    seconds = 0
    for part in clock.split(":"):
        seconds = seconds * 60 + int(part)
    return seconds + int(days or 0) * 86400


def process_alive(pid: int, since: float) -> bool | None:
    """Il processo che ha aperto la sessione (partito prima di `since`) è ancora vivo?
    None se non si può sapere. Il controllo dell'ora di avvio evita di scambiare per
    la sessione un altro processo che ha riusato lo stesso pid."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    except (OSError, ValueError, TypeError):
        return None
    try:
        out = subprocess.run(["ps", "-o", "etime=", "-p", str(pid)], capture_output=True, text=True, timeout=2).stdout
        return bool(out.strip()) and time.time() - _elapsed(out) <= since + 5
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def cycles(n) -> str:
    return f"{n or 0} {'ciclo' if n == 1 else 'cicli'}"


def begin_session(project: str | None, session: str, task: str = "", resumed: bool = False) -> None:
    _session.clear()
    _session.update(project=project, session=session, task=summarize(task, TASK_LIMIT), cycle=0)
    emit(None, "session_start", ("▶ Riprendo la sessione" if resumed else "▶ Nuova sessione")
         + (f": {task}" if task else ""), detail=task or None, resumed=resumed, pid=os.getpid(),
         thread_claude=os.environ.get("HOUSE_THREAD_CLAUDE") or None)


def end_session(final: dict, interrupted: str | None = None, usage: dict | None = None) -> None:
    """Esito della sessione: approvata, non approvata o interrotta (con il comando per riprendere)."""
    final = final or {}
    if final.get("cycle"):
        _session["cycle"] = final["cycle"]
    if interrupted:
        outcome, text = "interrupted", f"⛔ Interrotta: {interrupted}"
    elif final.get("approved"):
        outcome, text = "approved", f"✅ Approvata dopo {cycles(final.get('cycle'))}"
    else:
        outcome, text = "rejected", f"⚠️ Non approvata entro i cicli massimi ({final.get('cycle')})"
    emit(None, "session_end", text, detail=interrupted or None, outcome=outcome,
         approved=bool(final.get("approved")), pr_url=final.get("pr_url") or None,
         branch=final.get("branch") or None, usage=usage)


def _strip_images(messages: list) -> list:
    """I prompt si salvano senza le immagini in base64 (pesano megabyte e non si leggono)."""
    out = []
    for message in messages or []:
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, list):
            content = [{"type": "image_url", "image_url": "[immagine omessa]"} if part.get("type") == "image_url"
                       else part for part in content if isinstance(part, dict)]
            message = {**message, "content": content}
        out.append(message)
    return out


def save_prompt(messages: list, response=None, tool_calls=None, model: str = "") -> str | None:
    """Salva in runs/<sessione>/llm/ il prompt completo e la risposta di una chiamata.
    Restituisce il percorso relativo alla cartella della sessione."""
    base = cartella_sessione(RUNS_DIR, _session.get("session"))
    if not (_active and base and messages):
        return None
    _session["llm_seq"] = _session.get("llm_seq", 0) + 1
    name = f"{time.strftime('%Y%m%d-%H%M%S')}-{_session['llm_seq']:04d}.json"
    record = {"model": model, "node": _node.get(), "messages": _strip_images(messages),
              "response": response, "tool_calls": tool_calls}
    try:
        file = percorso_sicuro.dentro(base / "llm" / name, base)  # anche «llm» può essere un collegamento
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(record, ensure_ascii=False, default=str, indent=1), encoding="utf-8")
        return f"llm/{name}"
    except (OSError, ValueError):
        return None


def format_llm_log(model: str, seconds: float, failures: list[str], ok: bool) -> str:
    """Formatta il messaggio di log per una chiamata LLM in italiano semplice.
    Pura: nessun effetto collaterale, solo input → stringa."""
    rounded = round(seconds)
    if ok:
        base = f"🧠 Il modello {model} ha risposto in {rounded} s"
        if failures:
            return f"{base} (ha provato prima altri {len(failures)} modelli)"
        return base
    return f"⛔ Nessun modello ha risposto ({len(failures)} tentativi)"


def llm_call(*, model: str, provider: str | None = None, seconds: float = 0.0, prompt_tokens: int = 0,
             completion_tokens: int = 0, failures: list[str] | None = None, ok: bool = True,
             kind: str = "chat", tool_calls: int = 0, messages: list | None = None, response=None,
             tool_call_list: list | None = None) -> None:
    """Una chiamata a un modello (con i fallback che l'hanno preceduta), da model_gateway.
    Con `messages` il prompt completo e la risposta si salvano a parte e si aprono dal dettaglio."""
    if not _active:
        return
    failures = failures or []
    prompt = save_prompt(messages, response, tool_call_list, model) if messages else None
    text = format_llm_log(model, seconds, failures, ok)
    emit(None, "llm", text, detail="\n".join(failures) or None, model=model, provider=provider,
         seconds=round(seconds, 2), prompt_tokens=prompt_tokens, completion_tokens=completion_tokens,
         fallbacks=failures, ok=ok, kind=kind, prompt=prompt)


def _git(worktree: str, *args: str) -> str:
    try:
        return workspace.lancia_git(Path(worktree), *args, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _diff_info(worktree: str, old: str, new: str) -> dict:
    """File toccati (+/-) e diff completo tra due commit del worktree della sessione."""
    if not (worktree and old and new) or old == new:
        return {}
    files = []
    # Fra due salvataggi git non entra nei depositi delle sottocartelle: se uno è andato avanti lo dice, in una riga.
    depositi = ("--ignore-submodules=none", "--submodule=short")
    for line in _git(worktree, "diff", "--numstat", *depositi, old, new).splitlines():
        added, removed, path = (line.split("\t", 2) + ["", ""])[:3]
        files.append({"path": path, "added": added, "removed": removed})
    diff = _git(worktree, "diff", *depositi, old, new)
    if len(diff) > DIFF_LIMIT:
        diff = diff[:DIFF_LIMIT] + "\n[… diff tagliato …]"
    return {"files": files, "diff": diff} if files or diff else {}


def _small_tests(report: dict | None) -> dict | None:
    if not report:
        return None
    output = str(report.get("output") or "")
    return {**{k: v for k, v in report.items() if k != "output"}, "output": output[-3000:]}


def step_title(body: str, limit: int = 200) -> str:
    """Titolo di un passo: l'obiettivo del compito in una frase intera (non un taglio a N caratteri).

    Il PM scrive "Obiettivo: ... File: ... - dettagli": si tiene l'obiettivo, fino al primo punto
    o all'elenco dei file. Senza "Obiettivo" vale la prima frase. Solo se la frase è lunghissima
    si accorcia, e alla fine di una parola."""
    text = summarize(body, ORDER_TEXT_LIMIT)

    # 1) Rimuove numero iniziale "N. " con parsing manuale (evita regex super-lineare)
    text = text.lstrip()
    if text:
        i = 0
        while i < len(text) and text[i].isdigit():
            i += 1
        if i > 0 and i < len(text) and text[i] == "." and (i + 1 == len(text) or text[i + 1] == " "):
            text = text[i + 1:].lstrip() if i + 1 < len(text) and text[i + 1] == " " else text[i + 1:]

    # 2) Rimuove prefissi "obiettivo:", "goal:", "task:" (case-insensitive)
    lower = text.lower()
    for prefix in ("obiettivo:", "goal:", "task:"):
        if lower.startswith(prefix):
            text = text[len(prefix):].lstrip()
            break

    # 3) Tronca a " File:", " Files:", " Criteri:", " Acceptance:" con str.find
    #    Per "Criteri" e "Acceptance" verifica che ci sia ":" entro 30 caratteri dopo la parola
    cut_pos = len(text)
    markers = [
        (" File:", 0),
        (" Files:", 0),
        (" Criteri", 30),  # verifica ":" entro 30 char
        (" Acceptance", 30),
    ]
    for marker, lookahead in markers:
        pos = text.find(marker)
        if pos != -1:
            if lookahead == 0:
                cut_pos = min(cut_pos, pos)
            else:
                # Verifica che ci sia ":" dopo la parola entro lookahead caratteri
                colon_pos = text.find(":", pos, pos + len(marker) + lookahead)
                if colon_pos != -1:
                    cut_pos = min(cut_pos, pos)
    text = text[:cut_pos]

    # 4) Se testo lungo > 160, tronca alla prima " - " seguita da maiuscola (elenco puntato)
    if len(text) > 160:
        dash_pos = text.find(" - ")
        if dash_pos != -1 and dash_pos + 3 < len(text) and text[dash_pos + 3].isupper():
            text = text[:dash_pos]

    # 5) Estrae la prima frase fino a . ! ? seguito da spazio o fine testo (scansione manuale)
    sentence_end = -1
    for i, ch in enumerate(text):
        if ch in ".!?":
            # Verifica se seguito da spazio o fine stringa
            if i + 1 == len(text) or text[i + 1].isspace():
                sentence_end = i + 1
                break
    if sentence_end > 0:
        text = text[:sentence_end]

    text = text.strip().rstrip(".")
    return cut_text(text, limit) or summarize(body, 160)




def _test_counts(report: dict) -> str:
    """"12 superati, 2 falliti" letto dal riepilogo finale di pytest/jest/vitest, o "" se non si riconosce."""
    tail = str(report.get("output") or "")[-1500:]
    found: dict[str, str] = {}
    for number, word in re.findall(r"\b(\d{1,7})\s{1,5}(passed|failed|errors?)\b", tail):
        found.setdefault({"passed": "superati", "failed": "falliti"}.get(word, "in errore"), number)
    return ", ".join(f"{n} {w}" for w, n in found.items())


def checks_text(update: dict) -> str:
    """Esito di Test e Sonar in italiano chiaro: cosa è andato storto e perché, senza output grezzo."""
    tests, sonar = update.get("test_report"), update.get("sonar_report")
    parts: list[str] = []
    if tests and not tests.get("skipped"):
        counts = _test_counts(tests)
        if tests.get("passed"):
            parts.append("test superati" + (f" ({counts})" if counts else ""))
        else:
            names = re.findall(r"^(?:FAILED\s+)?(\S+::\S+|\S+\.test\.\w+)", str(tests.get("failures") or ""), re.M)
            why = f"test falliti ({counts})" if counts else "test falliti"
            parts.append(why + (f": {', '.join(dict.fromkeys(names[:3]))}" if names else ""))
    elif tests:
        parts.append(f"test non eseguiti: {summarize(tests.get('skipped'), 120)}")
    if sonar and not sonar.get("skipped"):
        gate = str(sonar.get("quality_gate") or "").upper()
        if sonar.get("informational"):
            old = [f"Quality Gate {gate}"] if gate not in ("", "OK") else []
            old += [f"{sonar[k]} {name}" for k, name in (("bugs", "bug"), ("vulnerabilities", "vulnerabilità"))
                    if sonar.get(k)]
            parts.append("SonarCloud non ha analizzato le modifiche di questa sessione (nessuna PR): il report del "
                         f"ramo {sonar.get('branch') or 'principale'} è solo informativo"
                         + (f" ({', '.join(old)} già presenti)" if old else ""))
        elif sonar.get("passed"):
            parts.append("SonarCloud ha approvato il codice nuovo")
        else:
            sonar_issues: list[str] = [f"{c.get('metric')} è {c.get('actual')} (soglia {c.get('comparator')} {c.get('threshold')})"
                   for c in (sonar.get("failed_conditions") or [])[:3]]
            if sonar.get("bugs"):
                sonar_issues.append(f"{sonar['bugs']} bug nel codice nuovo")
            if sonar.get("vulnerabilities"):
                sonar_issues.append(f"{sonar['vulnerabilities']} vulnerabilità")
            parts.append("SonarCloud non approva" + (f" (Quality Gate {gate})" if gate else "")
                         + (": " + "; ".join(sonar_issues) if sonar_issues else ""))
    elif sonar:
        parts.append(f"SonarCloud non controllato: {summarize(sonar.get('skipped'), 120)}")
    if parts:
        ok = not update.get("checks_failed")
        return ("✅ Controlli superati: " if ok else "❌ Controlli falliti: ") + "; ".join(parts) + "."
    feedback = str(update.get("feedback") or "")
    if feedback:  # fallito prima dei test (segreti, analisi statica, modifiche non applicate...)
        return "❌ Controlli falliti: " + summarize(feedback, 300)
    return "✅ Controlli superati." if not update.get("checks_failed") else "❌ Controlli falliti."


def _end_text(node: str, update: dict, state: dict | None = None) -> tuple[str, dict]:
    """Sintesi da fumetto e dati strutturati della fine di un nodo."""
    update, state = update or {}, state or {}
    turns = update.get("conversation") or []
    raw_text = turns[-1]["content"] if turns else ""
    extra: dict = {"detail": raw_text}
    text = raw_text
    if node == "Product_Manager":
        raw = raw_text.strip()
        if raw.startswith("{") or raw.startswith("["):
            text = "Il Product Manager ha preparato le correzioni da fare"
        else:
            fallback = "il Product Manager ha scritto il task"
            titolo = lingua.frase_italiana(step_title(raw), fallback, 110) if raw else fallback
            etichetta = "📋 Correzione: " if state.get("feedback") else "📋 Compito: "
            text = etichetta + titolo
    elif node == "QA_Agent":
        extra["approved"] = bool(update.get("approved"))
        if extra["approved"]:
            text = "✅ Il QA ha approvato il lavoro"
        else:
            # Cerca problemi strutturati passati da orchestrator.py
            issues = update.get("issues")
            if issues and isinstance(issues, list) and len(issues) > 0:
                first_issue = issues[0]
                if isinstance(first_issue, dict):
                    issue_text = first_issue.get("problema") or first_issue.get("problem") or str(first_issue)
                else:
                    issue_text = str(first_issue)
                text = "❌ Il QA ha respinto il lavoro: " + lingua.frase_italiana(issue_text, "Problema rilevato dal QA", 99)
            else:
                # Nessun problema strutturato: cerca nel testo la prima frase con parole chiave di contraddizione
                verdict_text = text
                # Parole che segnalano un problema dopo eventuali lodi
                trigger_words = ["Tuttavia", "Però", "Ma ", "manca", "mancano", "non "]
                chosen_sentence = None
                # Dividi in frasi (semplice: per punto seguito da spazio o fine stringa)
                sentences = []
                import re
                for part in re.split(r'(?<=[.!?])\s+', verdict_text):
                    part = part.strip()
                    if part:
                        sentences.append(part)
                for sent in sentences:
                    if any(tw in sent for tw in trigger_words):
                        chosen_sentence = sent
                        break
                if chosen_sentence:
                    text = "❌ Il QA ha respinto il lavoro: " + lingua.frase_italiana(chosen_sentence, "Il QA ha respinto il lavoro: apri il dettaglio per il motivo", 99)
                else:
                    text = "❌ Il QA ha respinto il lavoro: apri il dettaglio per il motivo"
    elif node == "Controlli_Automatici":
        extra["approved"] = not update.get("checks_failed")
        extra["tests"] = _small_tests(update.get("test_report"))
        extra["sonar"] = update.get("sonar_report") or None
        text = checks_text(update)
    elif node == "Context_Builder":
        extra.update(update.get("selection") or {})
        files = [str(f) for f in (extra.get("files") or [])]
        if files:
            nomi = ", ".join(files[:3]) + (f" e altri {len(files) - 3}" if len(files) > 3 else "")
            text = f"Il Context Builder ha scelto {len(files)} file da leggere: {nomi}"
        else:
            text = "Il Context Builder ha scelto i file da leggere"
    elif node == "Developer_Agent":
        extra["edit_error"] = update.get("edit_error") or None
        extra.update(_diff_info(update.get("worktree") or state.get("worktree", ""),
                                state.get("head_sha", ""), update.get("head_sha", "")))
        files = extra.get("files") or []
        if extra["edit_error"]:
            text = ("Il Developer ha provato a modificare il codice ma qualcosa non ha funzionato: "
                    + lingua.frase_italiana(str(extra["edit_error"]), "modifica non applicata", 100))
        elif files:
            # files can be list[dict] or list[str]; use duck-typing with type ignore for mypy
            if files and isinstance(files[0], dict):
                nomi = ", ".join(f["path"] for f in files[:3]) + (f" e altri {len(files) - 3}" if len(files) > 3 else "")  # type: ignore[index]
            else:
                nomi = ", ".join(str(f) for f in files[:3]) + (f" e altri {len(files) - 3}" if len(files) > 3 else "")
            text = f"Il Developer ha modificato {len(files)} file: {nomi}"
        else:
            text = "Il Developer non ha cambiato nessun file"
    if update.get("pr_url"):
        extra["pr_url"] = update["pr_url"]
    # detail deve sempre esserci (anche se stringa vuota), le altre chiavi no
    filtered = {k: v for k, v in extra.items() if k == "detail" or v not in (None, "", [], {})}
    return text, filtered


def track(node: str, fn):
    """Avvolge un nodo del grafo: evento all'inizio, alla fine (con sintesi e dati) e in caso di
    errore. Il nodo resta identico per LangGraph."""

    # I nodi sono metodi di HouseNodes: il nome del progetto si legge dalla sua config.
    project = (getattr(getattr(fn, "__self__", None), "config", None) or {}).get("project", {}).get("name")

    def wrapper(state):
        info = {"project": project, "session": state.get("session"), "cycle": state.get("cycle", 0),
                "task": lingua.frase_italiana(state.get("task", ""), "Ordine della casa", TASK_LIMIT)}
        _session.update({k: v for k, v in info.items() if v not in (None, "")})
        token = _node.set(node)
        try:
            emit(node, "start", START_TEXT.get(node, "Al lavoro…"), **info)
            started = time.monotonic()
            try:
                update = fn(state)
            except Exception as err:
                emit(node, "error", f"⛔ {type(err).__name__}: {err}", **info)
                raise
            text, extra = _end_text(node, update, state)
            cycle = (update or {}).get("cycle", info["cycle"])
            _session["cycle"] = cycle
            emit(node, "end", text, **{**info, **extra, "cycle": cycle,
                                       "seconds": round(time.monotonic() - started, 1)})
            return update
        finally:
            _node.reset(token)

    wrapper.__name__ = getattr(fn, "__name__", node)
    return wrapper


def route(source: str, target: str, state: dict, max_cycles: int | None = None) -> str:
    """Racconta la decisione di un arco condizionale e restituisce la destinazione invariata."""
    cycle = state.get("cycle", 0)
    if target == "__end__":
        reason = "lavoro approvato" if state.get("approved") else "cicli massimi raggiunti"
    elif source == "Controlli_Automatici":
        reason = "controlli superati" if target == "QA_Agent" else "controlli falliti, si corregge"
    elif source == "QA_Agent":
        reason = "approvato" if state.get("approved") else "respinto dal QA, si riparte dal PM"
    else:
        reason = "decisione del grafo"

    # Mapping reason -> testo italiano semplice
    REASON_TEXT = {
        "controlli superati": "i controlli sono andati bene",
        "controlli falliti, si corregge": "i controlli sono falliti e il Developer deve correggere",
        "respinto dal QA, si riparte dal PM": "il QA ha respinto il lavoro e si riparte dal Product Manager",
        "approvato": "il QA ha approvato",
        "lavoro approvato": "lavoro approvato, la sessione finisce",
        "cicli massimi raggiunti": "sono finiti i tentativi disponibili, la sessione finisce",
        "decisione del grafo": "decisione del grafo",
    }
    reason_text = REASON_TEXT.get(reason, reason)

    label = NODE_LABEL.get(target, target)
    if max_cycles is not None:
        attempt = min(cycle, max_cycles)
        text = f"Passa al {label}: {reason_text}. Tentativo {attempt} di {max_cycles}."
    else:
        text = f"Passa al {label}: {reason_text}."

    emit(source, "route", text, next=target, reason=reason, cycle=cycle)
    return target


# =======================================================================================
# Server (lato browser)
# =======================================================================================

def light(event: dict) -> dict:
    """Versione leggera per la diretta: i campi pesanti si chiedono con /api/event?id=."""
    out = {k: v for k, v in event.items() if k not in HEAVY}
    if event.get("node") in AVATAR_OF:
        out["avatar"] = AVATAR_OF[event["node"]]  # anche gli eventi scritti prima dell'omino Test
    text, detail = str(event.get("text") or ""), event.get("detail")
    if (text.endswith("…") or text.startswith("{")) and isinstance(detail, str) and event.get("phase") != "llm":
        out["text"] = summarize(detail)  # eventi scritti con la sintesi vecchia (220 caratteri, JSON grezzo)
    if any(event.get(k) for k in HEAVY):
        out["more"] = True
    return out


def new_summary(session: str) -> dict:
    return {"session": session, "project": None, "task": "", "cycle": 0, "status": "finita", "outcome": None,
            "node": None, "phase": None, "started": 0, "last": 0, "events": 0, "llm_calls": 0,
            "prompt_tokens": 0, "completion_tokens": 0, "fallbacks": 0, "models": {}, "errors": 0,
            "approved": None, "pr_url": None}


class Office:
    """Tutte le sessioni lette da runs/*/events.jsonl, con un riassunto per ciascuna."""

    def __init__(self, runs_dir: Path, project: str | None = None, notify=None):
        self.runs_dir = runs_dir
        self.project = (project or "").lower() or None   # se indicato, gli altri progetti si ignorano
        self.lock = threading.Condition()
        # In memoria restano i riassunti di tutte le sessioni, gli eventi recenti per la diretta e
        # gli eventi leggeri solo delle sessioni guardate da poco: il resto si rilegge dal file.
        self.recent: list[dict] = []   # ultimi eventi leggeri, id crescenti e contigui
        self.loaded: dict[str, list[dict]] = {}   # sessione -> eventi leggeri
        self.used: dict[str, float] = {}          # sessione -> ultima volta che sono serviti
        self.ids: dict[str, array] = {}           # sessione -> id dei suoi eventi (crescenti)
        self.positions: dict[str, array] = {}     # sessione -> posizione di ogni riga nel file
        self.files: dict[str, Path] = {}
        self.next_id = 1
        self.sessions: dict[str, dict] = {}
        self.offsets: dict[Path, int] = {}
        self.shots: dict[str, dict] = {}  # ultimo screenshot per sessione
        self.shots_checked = 0.0
        self.scan_lock = threading.Lock()
        self.notify = notify          # funzione(titolo, testo) per gli avvisi, None = nessun avviso
        self.live = False             # diventa vero dopo la prima lettura: lo storico non manda avvisi
        self.stalled: set[str] = set()
        self.dead: set[str] = set()
        self.alive: dict[str, tuple[float, bool | None]] = {}  # sessione -> (quando, processo vivo?)

    # --- lettura dei file -------------------------------------------------------------

    def _registro(self, path: Path) -> Path:
        """Il percorso vero del registro di una sessione. ValueError se un collegamento lo porta fuori da runs/ (S28)."""
        return percorso_sicuro.dentro(path, self.runs_dir)

    def _dati_nuovi(self, path: Path) -> tuple[int, bytes] | None:
        """(da dove, byte) di quello che si è aggiunto al registro dall'ultima volta; None se non c'è niente da leggere."""
        try:
            size = path.stat().st_size
            offset = self.offsets.get(path, 0)
            if size < offset:
                offset = 0  # file ricreato
            if size == offset:
                return None
            with open(self._registro(path), "rb") as handle:
                handle.seek(offset)
                return offset, handle.read(size - offset)
        except (OSError, ValueError):
            return None

    def scan(self) -> int:
        """Legge le righe nuove di tutti gli events.jsonl. Restituisce quante ne ha aggiunte."""
        added = 0
        with self.scan_lock:
            self.forget_removed()
            for path in sorted(self.runs_dir.glob(f"*/{EVENTS_FILE}")):
                nuovi = self._dati_nuovi(path)
                if nuovi is None:
                    continue
                offset, data = nuovi
                complete = data.rfind(b"\n") + 1   # una riga a metà si legge al giro dopo
                self.offsets[path] = offset + complete
                position = offset
                for raw in data[:complete].split(b"\n")[:-1]:
                    start, position = position, position + len(raw) + 1
                    try:
                        event = json.loads(raw)
                    except ValueError:
                        continue
                    if isinstance(event, dict) and self.add(event, path.parent.name, (path, start)):
                        added += 1
        self.refresh_shots()
        self.check_stalled()
        return added

    def _locate(self, event_id: int, session: str | None = None) -> tuple[str, int] | None:
        for name in ([session] if session in self.ids else list(self.ids)):
            ids = self.ids[name]
            i = bisect.bisect_left(ids, event_id)
            if i < len(ids) and ids[i] == event_id:
                return name, self.positions[name][i]
        return None

    def _read_line(self, session: str, position: int) -> dict | None:
        try:
            with open(self._registro(self.files[session]), "rb") as handle:
                handle.seek(position)
                return json.loads(handle.readline())
        except (OSError, ValueError, KeyError):
            return None

    def forget_removed(self) -> None:
        """Le sessioni la cui cartella è stata cancellata spariscono anche dall'ufficio."""
        for path in [p for p in self.offsets if not p.exists()]:
            name = path.parent.name
            del self.offsets[path]
            with self.lock:
                for table in (self.sessions, self.loaded, self.used, self.ids, self.positions, self.files,
                              self.shots, self.alive):
                    table.pop(name, None)
                self.recent = [e for e in self.recent if e["session"] != name]
                self.lock.notify_all()

    def full_event(self, event_id: int, session: str | None = None) -> dict | None:
        """L'evento completo (testo, diff, test, Sonar), riletto dal file della sessione."""
        with self.lock:
            found = self._locate(event_id, session)
        if not found:
            return None
        event = self._read_line(*found)
        return {**event, "session": found[0], "id": event_id} if isinstance(event, dict) else None

    def check_stalled(self) -> None:
        """Avvisa una volta sola quando una sessione in corso smette di dare segni di vita
        o quando il suo processo si chiude senza averla finita."""
        summaries = self.summaries()
        stalled = {s["session"] for s in summaries if s["status"] == "ferma?"}
        dead = {s["session"] for s in summaries if s["outcome"] == "dead"}
        if self.live and self.notify:
            for name in stalled - self.stalled:
                info = self.sessions[name]
                self.notify(f"⏸️ {info.get('project') or 'Ai-Software-House'}: sessione ferma",
                            f"{name} non dà segni di vita da {int((time.time() - info['last']) // 60)} minuti")
            for name in dead - self.dead:
                info = self.sessions[name]
                self.notify(f"⛔ {info.get('project') or 'Ai-Software-House'}: sessione interrotta",
                            f"{name}: il processo si è chiuso senza finire la sessione")
        self.stalled, self.dead = stalled, dead

    def process_state(self, info: dict) -> bool | None:
        """Vivo o no il processo della sessione, ricontrollato al massimo ogni 5 secondi."""
        if not info.get("pid"):
            return None
        checked, alive = self.alive.get(info["session"], (0.0, None))
        if time.time() - checked > 5:
            alive = process_alive(info["pid"], info.get("opened") or info["started"])
            self.alive[info["session"]] = (time.time(), alive)
        return alive

    def watch(self, interval: float = 0.5) -> None:
        while True:
            try:
                self.scan()
            except Exception as err:  # noqa: BLE001 - il server non deve morire per un file strano
                print(f"⚠️  lettura eventi: {err}", flush=True)
            time.sleep(interval)

    def add(self, event: dict, session: str, where: tuple[Path, int] | None = None) -> dict | None:
        if self.project and str(event.get("project") or "").lower() != self.project:
            return None
        with self.lock:
            event = {**event, "session": session, "id": self.next_id}
            event.setdefault("avatar", "house")
            event.setdefault("phase", "say")
            self.next_id += 1
            lite = light(event)
            self.recent.append(lite)
            if len(self.recent) > RECENT_LIMIT:
                del self.recent[:len(self.recent) - RECENT_LIMIT]
            if where:
                self.files[session] = where[0]
                self.ids.setdefault(session, array("q")).append(event["id"])
                self.positions.setdefault(session, array("q")).append(where[1])
            if session in self.loaded or not where:
                self.loaded.setdefault(session, []).append(lite)
            self.summarize_into(self.sessions.setdefault(session, new_summary(session)), event)
            self.lock.notify_all()
        if self.live and self.notify and event["phase"] in ("session_end", "error"):
            project = event.get("project") or "Ai-Software-House"
            self.notify(f"{project} · {session}", event.get("text") or event["phase"])
        return event

    @staticmethod
    def summarize_into(info: dict, event: dict) -> None:
        for key in ("project", "task", "cycle", "thread_claude"):
            val = event.get(key)
            if val not in (None, ""):
                info[key] = val
        ts = event.get("ts") or time.time()
        info["started"] = info["started"] or ts
        info["last"] = max(info["last"], ts)
        info["events"] += 1
        phase = event.get("phase")
        if phase == "session_start":
            info.update(status="in corso", outcome=None, pid=event.get("pid"), opened=ts)
        elif phase == "session_end":
            info["outcome"] = event.get("outcome")
            info["status"] = {"approved": "approvata", "rejected": "non approvata",
                              "interrupted": "interrotta"}.get(str(event.get("outcome")), "finita")
            info["node"] = None
        elif phase == "llm":
            info["llm_calls"] += 1
            info["prompt_tokens"] += int(event.get("prompt_tokens") or 0)
            info["completion_tokens"] += int(event.get("completion_tokens") or 0)
            info["fallbacks"] += len(event.get("fallbacks") or [])
            if event.get("model") and event.get("ok", True):
                info["models"][event["model"]] = info["models"].get(event["model"], 0) + 1
        elif phase in ("start", "say", "tool", "end", "route", "error"):
            if phase == "error":
                info["errors"] += 1
                info["status"] = "errore"
            elif phase == "start" or info["status"] != "errore":
                info["status"] = "in corso"
            info["node"] = event.get("node")
            info["phase"] = phase
        if event.get("pr_url"):
            info["pr_url"] = event["pr_url"]
        if "approved" in event and phase in ("end", "session_end"):
            info["approved"] = event["approved"]

    # --- consultazione ---------------------------------------------------------------

    def summaries(self) -> list[dict]:
        now = time.time()
        out = []
        with self.lock:
            for info in self.sessions.values():
                info = dict(info, models=dict(info["models"]))
                if info["status"] in OPEN:
                    # Con il pid si sa se la sessione è viva; senza (sessioni vecchie) si stima dal silenzio.
                    alive = self.process_state(info)
                    if alive is False:
                        info.update(status="interrotta", outcome="dead")
                    elif alive is None and now - info["last"] > ABANDON_SECONDS:
                        info["status"] = "interrotta?"
                    elif info["status"] == "in corso" and now - info["last"] > STALL_SECONDS:
                        info["status"] = "ferma?"
                if rilancio.rilanciata_il(self.runs_dir, info["session"], info["last"]):
                    info["status"] = "rilanciata"
                elif rilancio.rilancio_fallito(self.runs_dir, info["session"], info["last"]):
                    info.update(status="errore", outcome="rilancio_fallito")   # processo morto senza eventi: da rilanciare
                info["shot"] = self.shots.get(info["session"])
                out.append(info)
        rank = {"in corso": 0, "errore": 1, "ferma?": 2}
        ufficio_pubblicazione.annota(out, self.runs_dir)
        return sorted(out, key=lambda s: (rank.get(s["status"], 3), -s["last"]))

    def since(self, last_id: int, timeout: float) -> list[dict]:
        with self.lock:
            if self.next_id - 1 <= last_id:
                self.lock.wait(timeout)
            if self.next_id - 1 <= last_id:
                return []
            return [e for e in self.recent if e["id"] > last_id]  # gli id restano crescenti, non sempre contigui

    def _events_of(self, session: str) -> list[dict]:
        """Eventi leggeri di una sessione (sotto lock): dalla memoria o riletti dal file."""
        if session not in self.loaded:
            events = []
            for event_id, position in zip(self.ids.get(session, ()), self.positions.get(session, ())):
                event = self._read_line(session, position)
                if isinstance(event, dict):
                    event = {**event, "session": session, "id": event_id}
                    event.setdefault("avatar", "house")
                    event.setdefault("phase", "say")
                    events.append(light(event))
            self.loaded[session] = events
        self.used[session] = time.time()
        self._forget_old()
        return self.loaded[session]

    def _forget_old(self) -> None:
        """Le sessioni chiuse guardate meno di recente tornano solo riassunto."""
        closed = [name for name in self.loaded if name in self.files
                  and self.sessions.get(name, {}).get("status") not in OPEN]
        closed.sort(key=lambda name: self.used.get(name, 0), reverse=True)
        for name in closed[KEEP_CLOSED:]:
            del self.loaded[name]
            self.used.pop(name, None)

    def session_events(self, session: str) -> list[dict]:
        with self.lock:
            return list(self._events_of(session)) if session in self.sessions else []

    def log_text(self, session: str, fmt: str = "jsonl") -> str | None:
        """Il log di una sessione da scaricare: jsonl = file originale, txt = cronaca leggibile con i testi interi."""
        path = self.files.get(session)
        if not path:
            return None
        try:
            raw = self._registro(path).read_text(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            return None
        if fmt != "txt":
            return raw
        lines = []
        for row in raw.splitlines():
            try:
                event = json.loads(row)
            except ValueError:
                continue
            when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(event.get("ts") or 0))
            head = f"[{when}] ciclo {event.get('cycle', '-')} · {event.get('node') or '-'} · {event.get('phase')}"
            body = str(event.get("detail") or event.get("text") or "")
            lines.append(f"{head}\n{body}\n")
        return "\n".join(lines)

    def orders(self, session: str) -> list[dict]:
        """Gli ordini di una sessione (uno per ogni session_start) e i passi di ciascuno.

        Un passo è un compito scritto dal Product Manager; il suo esito è il verdetto del QA che lo segue:
        verde (ok) = approvato, rosso (ko) = respinto o interrotto, giallo (wip) = in corso,
        grigio (wait) = in attesa (non ancora iniziato, o la sessione è ferma).
        """
        with self.lock:
            if session not in self.sessions:
                return []
            events = list(self._events_of(session))
        current = next((s for s in self.summaries() if s["session"] == session), {})
        dead = current.get("status") in ("interrotta", "interrotta?")
        out: list[dict] = []
        step: dict | None = None
        for event in events:
            phase, node = event.get("phase"), event.get("node")
            if phase == "session_start" or not out:
                full = (self.full_event(event["id"], session) or {}).get("detail") if event.get("more") else None
                text = full or event.get("task") or ""
                out.append({"task": text, "title": step_title(text, 200), "started": event.get("ts") or 0, "ended": None, "outcome": None,
                            "state": "wip", "cycle": 0, "steps": []})
                step = None
            order = out[-1]
            order["cycle"] = max(order["cycle"], int(event.get("cycle") or 0))
            if node == "Product_Manager" and phase == "end":
                full = (self.full_event(event["id"], session) or {}).get("detail") if event.get("more") else None
                body = (full or event.get("text") or "").strip()
                step = {"title": step_title(body), "text": body[:ORDER_TEXT_LIMIT], "state": "wip", "label": "in corso",
                        "cycle": event.get("cycle"), "tries": 0, "verdict": "", "checks": ""}
                order["steps"].append(step)
            elif step and node == "Controlli_Automatici" and phase == "end":
                step["checks"] = str(event.get("text") or "")[:ORDER_TEXT_LIMIT]
            elif step and node == "Developer_Agent" and phase == "start":
                step["tries"] += 1
            elif step and node == "QA_Agent" and phase == "end":
                ok = bool(event.get("approved"))
                step.update(state="ok" if ok else "ko", label="approvato" if ok else "respinto dal QA",
                            verdict=str(event.get("text") or "")[:ORDER_TEXT_LIMIT])
                step = None
            elif phase == "session_end":
                order.update(ended=event.get("ts"), outcome=event.get("outcome"),
                             state="ko" if event.get("outcome") in ("rejected", "interrupted") else "ok")
        for order in out:
            if order["state"] == "wip" and dead and order is out[-1]:
                order["state"] = "ko"
            if order["state"] != "wip" or dead and order is out[-1]:
                for item in order["steps"]:
                    if item["state"] == "wip":
                        item.update(state="ko" if order["state"] == "ko" else "ok",
                                    label="interrotto" if order["state"] == "ko" else "finito")
        stalled = current.get("status") == "ferma?"
        for order in out:
            if order is not out[-1] or order["state"] != "wip":
                continue
            last = order["steps"][-1] if order["steps"] else None
            if last and last["state"] == "wip" and stalled:
                last.update(state="wait", label="in attesa (sessione ferma)")
            found: re.Match[str] | None = re.search(r"Step (\d+)\s*/\s*(\d+)", last["title"]) if last else None
            if found:
                done, total = int(found.group(1)), int(found.group(2))
                order["steps"] += [{"title": f"Step {n}/{total} (previsto)", "text": "", "state": "wait",
                                    "label": "in attesa", "cycle": None, "tries": 0, "verdict": ""}
                                   for n in range(done + 1, min(total, 12) + 1)]
        return out

    def campaigns(self) -> list[dict]:
        """Le cartelle di ordini (runs/<nome>/*.txt, senza events.jsonl): ogni .txt è un ordine, lanciato come sessione.

        Un ordine si lega alla sessione con lo stesso testo di partenza. Esito: verde se una sessione è stata
        approvata o è finita, rosso se l'ultima è interrotta o non approvata, giallo se è in corso o non è ancora partito.
        """
        key = lambda text: re.sub(r"[\W_]+", "", text)[:80]
        by_task: dict[str, list[dict]] = {}
        for info in sorted(self.summaries(), key=lambda s: s["started"]):
            by_task.setdefault(key(info.get("task") or ""), []).append(info)
        out = []
        for folder in sorted(self.runs_dir.iterdir() if self.runs_dir.is_dir() else []):
            files = sorted(folder.glob("*.txt")) if folder.is_dir() and not (folder / EVENTS_FILE).exists() else []
            files = [f for f in files if f.name != "coda-in-pausa.txt"]
            if not files:
                continue
            paused = set()
            try:
                paused = set((folder / "coda-in-pausa.txt").read_text().split())
            except OSError:
                pass
            orders = []
            for file in sorted(files, key=lambda f: [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", f.stem)]):
                try:
                    text = file.read_text(errors="replace")
                except OSError:
                    continue
                runs = by_task.get(key(text), [])
                state, label, session = "wip", "in coda" if file.stem in paused else "non ancora partito", None
                if runs:
                    session, status = runs[-1]["session"], runs[-1]["status"]
                    label = status
                    if any(r["status"] in ("approvata", "finita") for r in runs):
                        state = "ok"
                        label = next(r["status"] for r in reversed(runs) if r["status"] in ("approvata", "finita"))
                    elif status in ("non approvata", "interrotta", "interrotta?"):
                        state = "ko"
                orders.append({"name": file.stem, "task": text.strip()[:ORDER_TEXT_LIMIT], "state": state,
                               "label": label, "session": session, "tries": len(runs)})
            out.append({"name": folder.name, "orders": orders})
        return out

    def snapshot(self, session: str | None = None) -> dict:
        """Stato di una sessione (di default la più rilevante tra quelle aperte, se ce n'è una)."""
        summaries = self.summaries()
        with self.lock:
            if session not in self.sessions:
                session = next((s["session"] for s in summaries if s["status"] in OPEN), None)
            events = list(self._events_of(session)) if session else []
            latest: dict = {}
            for event in events:
                if event["avatar"] in ("pm", "ricercatore", "dev", "test", "sonar", "hacker", "qa", "planner", "researcher", "skeptic", "synthesizer") and event["phase"] in ("start", "say", "tool", "end", "error"):
                    latest[event["avatar"]] = event
            current = next((s for s in summaries if s["session"] == session), {})
            scartate = elenco(self.runs_dir / "sessioni-scartate.txt")
            return {"session": current, "sessions": elenco_pagina(summaries, scartate), "avatars": latest,
                    "events": events[-300:], "screenshot": self.shots.get(session or "")}

    # --- screenshot del QA -----------------------------------------------------------

    def latest_screenshot(self, session: str | None = None) -> Path | None:
        if session is not None and not cartella_sessione(self.runs_dir, session):
            return None
        pattern = f"{session}/screens/*.png" if session else "*/screens/*.png"
        shots = [p for p in self.runs_dir.glob(pattern) if p.is_file()]
        if self.project and not session:
            shots = [p for p in shots if p.parent.parent.name in self.sessions]
        latest = max(shots, key=lambda p: p.stat().st_mtime, default=None)
        # Il QA salva anche la copia senza griglia: all'ufficio si mostra quella, se c'è.
        clean = latest and latest.parent / "pulito" / latest.name
        return clean if clean and clean.is_file() else latest

    def screenshot_info(self, session: str) -> dict | None:
        shot = self.latest_screenshot(session)
        if not shot:
            return None
        mtime = shot.stat().st_mtime
        query = urllib.parse.urlencode({"session": session, "v": int(mtime)})
        return {"name": shot.name, "session": session, "mtime": mtime, "url": f"/api/screenshot/latest?{query}"}

    def refresh_shots(self, every: float = 2.0) -> None:
        """Una sola scansione ogni 2 secondi per tutto il server (non una per browser): si
        guardano le sessioni in corso, più quelle mai guardate."""
        now = time.time()
        if now - self.shots_checked < every:
            return
        self.shots_checked = now
        changed = False
        for name, info in list(self.sessions.items()):
            if name in self.shots and info["status"] not in ("in corso", "errore"):
                continue
            shot = self.screenshot_info(name)
            if shot and shot != self.shots.get(name):
                self.shots[name] = shot
                changed = True
        if changed:
            with self.lock:
                self.lock.notify_all()


class OfficeServer(ThreadingHTTPServer):
    office: Office | None = None
    daemon_threads = True
    request_queue_size = 128

    def handle_error(self, request, client_address):
        # Un browser che chiude la diretta non è un errore da scrivere nel log.
        if isinstance(sys.exc_info()[1], (ConnectionResetError, BrokenPipeError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def page_version(templates: Path) -> str:
    """Cambia quando cambiano i file della pagina: le pagine aperte lo vedono e si ricaricano."""
    stamps = [f"{p.name}:{p.stat().st_mtime_ns}" for p in sorted(templates.glob("*")) if p.is_file()]
    return hashlib.sha1("|".join(stamps).encode()).hexdigest()[:12]


def ora_pagina(templates: Path) -> str:
    """Giorno e ora (locali) dell'ultimo aggiornamento dei file della pagina: serve a vedere che versione ha un telefono."""
    tempi = [p.stat().st_mtime for p in templates.glob("*") if p.is_file()]
    return time.strftime("%d/%m %H:%M", time.localtime(max(tempi))) if tempi else ""


def make_handler(office: Office, templates: Path):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        # U03: una memoria breve per ogni rotta lenta (una per server: le prove non se la passano)
        memoria = {nome: cache_breve.CacheBreve(secondi) for nome, secondi in CACHE_SECONDI.items()}

        def log_message(self, *args):
            pass

        def parse_request(self):
            """Difesa dal DNS rebinding: si risponde solo se il nome del server (intestazione Host) è nostro."""
            if not super().parse_request():
                return False
            try:
                nome = (urllib.parse.urlsplit("//" + self.headers.get("Host", "")).hostname or "").lower()
            except ValueError:
                nome = ""
            extra = {x.strip().lower() for x in os.environ.get("UFFICIO_HOST_AMMESSI", "").split(",") if x.strip()}
            if nome == "localhost" or nome in extra or ":" in nome \
                    or nome.endswith((".ts.net", ".local", ".localhost")) \
                    or re.fullmatch(r"\d{1,3}(\.\d{1,3}){3}", nome):
                return True
            self.close_connection = True
            self.send_error(403, "Host non ammesso")
            return False

        def _send_page_policy(self):
            """B89: solo i programmi dell'ufficio, mai codice scritto dentro la pagina; nessun altro sito la mette in un riquadro."""
            self.send_header("Content-Security-Policy", OFFICE_CSP)
            self.send_header("X-Frame-Options", "DENY")

        def send_json(self, data, status: int = 200):
            testo = json.dumps(data, ensure_ascii=False, default=str)
            for carattere, sicuro in (("&", "\\u0026"), ("<", "\\u003c"), (">", "\\u003e")):
                testo = testo.replace(carattere, sicuro)
            # & < > sono già \uXXXX: html.escape non cambia i dati, ma è il passaggio che Sonar riconosce (S5131)
            body = html.escape(testo, quote=False).encode()
            # «è uguale a prima» vale solo per una lettura riuscita: mai per un errore o per un comando
            richiesta = self.headers if status == 200 and self.command == "GET" \
                else {"Accept-Encoding": self.headers.get("Accept-Encoding", "")}
            self.send_leggera(status, "text/plain; charset=utf-8", body, "no-store", richiesta)

        def send_leggera(self, status: int, kind: str, body: bytes, cache: str, richiesta, pagina: bool = True):
            """U06: il corpo viaggia schiacciato se il browser lo sa leggere; se ha già questa versione
            la risposta è 304 senza corpo. `pagina` aggiunge le regole di sicurezza della pagina."""
            corpo, intestazioni = risposta_compressa.prepara(body, richiesta)
            self.send_response(304 if corpo is None else status)
            for nome, valore in intestazioni.items():
                self.send_header(nome, valore)
            self.send_header("Cache-Control", cache)
            self.send_header("X-Content-Type-Options", "nosniff")
            if pagina:
                self._send_page_policy()
            if corpo is None:  # una risposta 304 non ha corpo: il browser usa la copia che ha
                return self.end_headers()
            self.send_header("Content-Type", kind)
            self.end_headers()
            # il corpo parte copiato a pezzi, come già i file da scaricare e come i file della pagina prima di U06
            shutil.copyfileobj(io.BytesIO(corpo), self.wfile)

        def end_headers(self):
            self.intestazioni_partite = True  # U07: da qui in poi la risposta è cominciata
            super().end_headers()

        def _protetta(self, rotte):
            """U07: se una rotta sbaglia, la pagina riceve «errore del server» (stato 500) invece di una linea caduta."""
            self.intestazioni_partite = False
            try:
                return rotte()
            except LINEA_CADUTA:
                raise
            except Exception:
                path = self.path.partition("?")[0]
                log.exception("Errore del server sulla rotta %s", path)
                if self.intestazioni_partite:
                    # la risposta è già cominciata: non si può più dire 500, si chiude la linea
                    self.close_connection = True
                    return None
                self._headers_buffer = []  # intestazioni preparate ma non partite: si buttano
                if self.command != "GET":
                    # il corpo del comando può essere rimasto a metà sulla linea: dopo la risposta si chiude
                    self.close_connection = True
                return self.send_json({"error": "errore del server", "rotta": path}, 500)

        def do_POST(self):
            return self._protetta(self._rotte_post)

        def do_GET(self):
            return self._protetta(self._rotte_get)

        def _rotte_post(self):
            path, _, query = self.path.partition("?")
            params = urllib.parse.parse_qs(query)
            session = params.get("session", [None])[0]
            
            # Rotta per mettere un ordine in testa alla fila (richiede header X-Office-Request)
            if path == "/api/fila/in-testa":
                content_length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(content_length)
                intestazione = self.headers.get("X-Ufficio", "")
                code, data = fila_casa.in_testa_da_richiesta(office.runs_dir, body, intestazione)
                self.memoria["fila"].dimentica("fila")  # la fila è appena cambiata: la pagina la rivede subito
                return self.send_json(data, code)
            
            # Eventi da fuori (script, altri strumenti): finiscono nello stesso file della sessione
            if self.path == "/api/errore-pagina":
                return self.errore_pagina()
            if self.path == "/api/rilancia":
                return self.rilancia()
            if self.path == "/api/ferma-tutto":
                return self.ferma_tutto()
            if self.path.startswith("/api/notifiche"):
                corpo_notifiche = self.rfile.read(max(0, min(int(self.headers.get("Content-Length", 0)), 4000)))
                risposta_notifiche = notifiche_http.gestisci("POST", self.path, office.runs_dir, corpo_notifiche)
                if risposta_notifiche is not None:
                    return self.send_json(risposta_notifiche[1], risposta_notifiche[0])
            if self.path != "/api/event":
                return self.send_json({"error": "non trovato"}, 404)
            try:
                event = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                if not isinstance(event, dict) or not event.get("phase"):
                    raise ValueError("serve almeno 'phase'")
                if not safe_session(event.get("session")):
                    raise ValueError("serve 'session' (nome di cartella valido)")
            except (ValueError, json.JSONDecodeError) as err:
                return self.send_json({"error": str(err)}, 400)
            event.setdefault("ts", time.time())
            event.setdefault("avatar", AVATAR_OF.get(event.get("node"), "house"))
            event["text"] = summarize(event.get("text", ""))
            if not append_event(office.runs_dir, event):
                return self.send_json({"error": "evento non salvato"}, 500)
            office.scan()
            self.send_json({"ok": True})

        def _rotte_get(self):
            path, _, query = self.path.partition("?")
            params = urllib.parse.parse_qs(query)
            session = params.get("session", [None])[0]
            if path == "/api/unioni":
                return self.send_json(unioni_stato.leggi_unioni(HOUSE_DIR))
            if path == "/api/ferma-tutto":
                return self.send_json(ferma_tutto.stato(office.runs_dir))
            if path == "/api/archivio":
                from tools import archivio_destino_elenco
                return self.send_json(archivio_destino_elenco.elenco(office.runs_dir))
            if path == "/api/pr-aperte":
                return self.send_json(pr_aperte_elenco.elenco())
            if path == "/api/git":
                return self.send_json(git_cruscotto_gh.cruscotto(cartella=HOUSE_DIR))
            if path == "/git":
                return self.send_file(templates / "git.html")
            if path in ("/", "/index.html"):
                return self.send_file(templates / "index.html")
            if path == "/static/tutto.js":
                return self.send_pacco((params.get("p") or [""])[0])
            if path.startswith("/static/"):
                target = static_lookup.trova_statico(templates, path.removeprefix("/static/"))
                if target is not None:
                    return self.send_file(target)
            if path == "/api/state":
                return self.send_json(office.snapshot(session))
            if path == "/api/revisioni":
                return self.send_json(revisore_stato.elenco(office.runs_dir.parent))
            if path == "/api/fila":
                return self.send_json(self.memoria["fila"].prendi("fila", lambda: fila_vista.elenco(office.runs_dir)))
            risposta_notifiche = notifiche_http.gestisci("GET", path, office.runs_dir)
            if risposta_notifiche is not None:
                return self.send_json(risposta_notifiche[1], risposta_notifiche[0])
            if path == "/api/sessions":
                scartate = elenco(office.runs_dir / "sessioni-scartate.txt")
                return self.send_json(elenco_pagina(office.summaries(), scartate))
            if path == "/api/log" and safe_session(session):
                fmt = (params.get("format") or ["jsonl"])[0]
                body = office.log_text(session, fmt)
                if body is not None:
                    data = body.encode("utf-8")
                    extension = "txt" if fmt == "txt" else "jsonl"
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Disposition", f'attachment; filename="{session}.{extension}"')
                    self.send_header("Content-Length", str(len(data)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.end_headers()
                    return shutil.copyfileobj(io.BytesIO(data), self.wfile)
            if path == "/api/claude":
                return self.send_json(self.memoria["claude"].prendi("claude", claude_al_lavoro.sessions))
            if path == "/api/pubblicazione":
                return self.send_json(self.memoria["pubblicazione"].prendi("pubblicazione", claude_al_lavoro.publishing))
            if path == "/api/campaigns":
                return self.send_json(office.campaigns())
            if path == "/api/orders" and session:
                return self.send_json(office.orders(session))
            if path == "/api/files" and safe_session(session):
                return self.send_json(session_files(office.runs_dir, session))
            if path == "/api/file" and safe_session(session):
                target = resolve_session_file(office.runs_dir, session, (params.get("path") or [""])[0])
                if target:
                    return self.stream_file(target, download=(params.get("download") or [""])[0] == "1")
            if path == "/api/session" and session:
                return self.send_json(office.session_events(session))
            if path == "/api/event":
                raw_id = (params.get("id") or [""])[0]
                event = office.full_event(int(raw_id), session) if raw_id.isdigit() else None
                if event:
                    return self.send_json(event)
            if path == "/api/prompt" and safe_session(session):
                name = (params.get("name") or [""])[0]
                target = office.runs_dir / session / "llm" / name
                if re.fullmatch(r"[\w.-]+\.json", name) and target.is_file() and self._allowed_path(target):
                    return self.stream_file(target)
            if path == "/api/screenshot/latest":
                shot = office.latest_screenshot(session)
                if shot and self._allowed_path(shot):
                    return self.stream_file(shot)
            if path == "/api/events":
                return self.stream()
            self.send_json({"error": "non trovato"}, 404)

        def errore_pagina(self):
            """Errori che la pagina segnala (per capire cosa non va su un telefono): una riga nel registro."""
            try:
                dati = json.loads(self.rfile.read(max(0, min(int(self.headers.get("Content-Length", 0)), 4000))) or b"{}")
            except (ValueError, json.JSONDecodeError):
                dati = None
            if self.headers.get("X-Ufficio") != "1" or not isinstance(dati, dict):
                return self.send_json({"ok": False}, 400)
            riga = {"ora": time.strftime("%F %T"), "telefono": self.headers.get("User-Agent", "")[:200],
                    "messaggio": str(dati.get("messaggio", ""))[:300], "file": str(dati.get("file", ""))[:120],
                    "riga": str(dati.get("riga", ""))[:10]}
            try:
                with open(office.runs_dir / "errori-pagina.log", "a", encoding="utf-8") as registro:
                    registro.write(json.dumps(riga, ensure_ascii=False) + "\n")
            except OSError:
                return self.send_json({"ok": False}, 500)
            self.send_json({"ok": True})

        def rilancia(self):
            """Rilancia una sessione ferma o in errore: dal corpo si legge solo il nome della sessione, mai il progetto."""
            try:
                corpo = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                session = safe_session(corpo.get("session")) if isinstance(corpo, dict) else None
            except (ValueError, json.JSONDecodeError):
                session = None
            if self.headers.get("X-Ufficio") != "1" or not session:
                return self.send_json({"ok": False, "testo": "Richiesta non valida."}, 400)
            sessioni = sessioni_unite.unisci(office.summaries())
            stato = next((s["status"] for s in sessioni if s["session"] == session), None)
            in_corso = sum(1 for s in sessioni if s["status"] == "in corso")
            esito = rilancio.rilancia(office.runs_dir, session, stato, in_corso)
            self.send_json(esito, 200 if esito["ok"] else 409)

        def ferma_tutto(self):
            """O15: ferma o riaccende tutta la casa. Dal corpo si leggono solo l'azione e la conferma."""
            try:
                corpo = json.loads(self.rfile.read(max(0, min(int(self.headers.get("Content-Length", 0)), 4000))) or b"{}")
            except ValueError:
                corpo = None
            codice, risposta = ferma_tutto.da_richiesta(office.runs_dir, corpo, self.headers.get("X-Ufficio"))
            self.send_json(risposta, codice)

        def _allowed_path(self, path: Path) -> bool:
            """Verifica che il percorso risolto stia dentro templates/office o runs_dir."""
            try:
                resolved = path.resolve()
            except OSError:
                return False
            try:
                return resolved.is_relative_to(templates.resolve()) or resolved.is_relative_to(office.runs_dir.resolve())
            except AttributeError:
                # Python < 3.9 fallback
                return any(
                    resolved == base or base in resolved.parents
                    for base in (templates.resolve(), office.runs_dir.resolve())
                )

        def _safe_content_type(self, path: Path) -> str:
            """Restituisce un content-type dalla whitelist in base all'estensione."""
            suffix = path.suffix.lower()
            if suffix == ".html":
                return "text/html; charset=utf-8"
            if suffix == ".css":
                return "text/css; charset=utf-8"
            if suffix in (".js", ".mjs"):
                return "application/javascript; charset=utf-8"
            if suffix == ".json":
                return "application/json; charset=utf-8"
            if suffix == ".png":
                return "image/png"
            return "application/octet-stream"

        def stream_file(self, path: Path, download: bool = False):
            """Un file di una sessione, a pezzi. Le immagini si vedono; il testo si mostra sempre
            come testo semplice (mai come pagina), il resto si scarica soltanto."""
            suffix = path.suffix.lower()
            try:
                size = path.stat().st_size
                handle = path.open("rb")
            except OSError:
                return self.send_json({"error": "non trovato"}, 404)
            with handle:
                inline = not download and (suffix in IMAGE_KINDS or suffix in TEXT_KINDS)
                if inline and suffix in TEXT_KINDS:
                    kind, size = "text/plain; charset=utf-8", min(size, PREVIEW_LIMIT)
                else:
                    kind = (IMAGE_KINDS.get(suffix) or "application/octet-stream") if inline else "application/octet-stream"
                self.send_response(200)
                self.send_header("Content-Type", kind)
                if not inline:
                    name = re.sub(r'[^\w.\- ]', "_", path.name)
                    self.send_header("Content-Disposition", f'attachment; filename="{name}"')
                self.send_header("Content-Length", str(size))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Security-Policy", "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox")
                self.end_headers()
                left = size
                while left > 0:
                    chunk = handle.read(min(65536, left))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    left -= len(chunk)

        def send_file(self, path: Path):
            if not path.is_file() or not self._allowed_path(path):
                return self.send_json({"error": "non trovato"}, 404)
            kind = self._safe_content_type(path)
            if path.suffix.lower() in FILE_LEGGERI:
                # «no-cache»: il browser chiede ogni volta se il file è cambiato, ma non lo riscarica
                return self.send_leggera(200, kind, path.read_bytes(), "no-cache", self.headers)
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(path.stat().st_size))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self._send_page_policy()
            self.end_headers()
            with path.open("rb") as handle:
                shutil.copyfileobj(handle, self.wfile)

        def send_pacco(self, elenco: str):
            """U02: i programmi della pagina in un pacco solo; 304 se il browser ha già questa versione."""
            # Il parametro r (numero del tentativo, U29) non si legge: stesso pacco, stessa impronta.
            # Le risposte di errore sono già «no-store»: un telefono non se le tiene da parte.
            nomi = elenco.split(",") if elenco else []
            if not nomi or not all(nome.endswith(".js") for nome in nomi):
                return self.send_json({"error": "non trovato"}, 404)
            try:
                dati = static_unico.unisci(templates, nomi)
            except (ValueError, OSError):
                return self.send_json({"error": "non trovato"}, 404)
            # U06: il pacco è il file più grosso della pagina, viaggia schiacciato anche lui
            self.send_leggera(200, "text/javascript; charset=utf-8", dati, "no-cache", self.headers, pagina=False)

        def stream(self):
            """Server-Sent Events: eventi nuovi (leggeri), riassunti delle sessioni toccate e
            screenshot nuovi."""
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            raw_last = self.headers.get("Last-Event-ID") or ""
            last_id = int(raw_last) if raw_last.isdigit() else office.next_id - 1
            seen_shots = dict(office.shots)
            version = page_version(templates)
            lines = [f"event: hello\ndata: {json.dumps({'version': version, 'aggiornata': ora_pagina(templates)})}\n\n"]
            if last_id > office.next_id - 1:
                # L'ufficio è stato riavviato e gli id sono ripartiti: la pagina ricarica tutto.
                last_id = office.next_id - 1
                lines.append("event: reset\ndata: {}\n\n")
            seen_states = None
            try:
                if lines:
                    self.wfile.write("".join(lines).encode())
                    self.wfile.flush()
                    lines = []
                while True:
                    touched = set()
                    for event in office.since(last_id, timeout=5.0):
                        last_id = event["id"]
                        touched.add(event["session"])
                        lines.append(f"id: {event['id']}\nevent: agent\n"
                                     f"data: {json.dumps(event, ensure_ascii=False, default=str)}\n\n")
                    for name, shot in list(office.shots.items()):
                        if seen_shots.get(name) != shot:
                            seen_shots[name] = shot
                            lines.append(f"event: screenshot\ndata: {json.dumps(shot)}\n\n")
                    if page_version(templates) != version:   # pagina aggiornata mentre è aperta
                        version = page_version(templates)
                        lines.append(f"event: hello\ndata: {json.dumps({'version': version, 'aggiornata': ora_pagina(templates)})}\n\n")
                    summaries = office.summaries()
                    una_per_ordine = elenco_pagina(summaries, elenco(office.runs_dir / "sessioni-scartate.txt"))
                    # Stati che cambiano col tempo (ferma?, interrotta) e sessioni nuove o cancellate
                    # non hanno un evento: quando cambiano si manda l'elenco intero.
                    states = sorted((s["session"], s["status"]) for s in una_per_ordine)
                    if states != seen_states:
                        seen_states = states
                        lines.append("event: all_sessions\ndata: "
                                     f"{json.dumps(una_per_ordine, ensure_ascii=False, default=str)}\n\n")
                    elif touched:
                        lines.append("event: sessions\ndata: " + json.dumps(
                            [s for s in una_per_ordine if s["session"] in touched], ensure_ascii=False, default=str)
                            + "\n\n")
                    self.wfile.write(("".join(lines) or ": ping\n\n").encode())
                    self.wfile.flush()
                    lines = []
            except (BrokenPipeError, ConnectionResetError, TimeoutError):
                pass

    return Handler


def mac_notify(title: str, text: str) -> None:
    """Notifica del Mac (Centro notifiche). Non blocca e non solleva mai."""
    notifica_mac.manda_ovunque(title[:80], summarize(text, 200), subprocess.Popen,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def serve(host: str = HOST, port: int = PORT, runs_dir: Path | None = None,
          project: str | None = None, watch: bool = True, notify=None) -> ThreadingHTTPServer:
    office = Office(runs_dir or RUNS_DIR, project, notify=notify)
    office.scan()
    office.live = True
    server = OfficeServer((host, port), make_handler(office, TEMPLATES))
    server.office = office
    if watch:
        threading.Thread(target=office.watch, name="office-watch", daemon=True).start()
    return server


def office_answers(port: int) -> bool:
    try:
        number = int(port)
        if not 1 <= number <= 65535:
            return False
        url = urllib.parse.urlunsplit((LOCAL_SCHEME, f"{HOST}:{number}", "/api/sessions", "", ""))
        urllib.request.urlopen(url, timeout=2).close()
        return True
    except (OSError, ValueError):
        return False


# =======================================================================================
# Demo: un ciclo finto, per vedere l'ufficio senza modelli né servizi
# =======================================================================================

DEMO = [
    ("Product_Manager", "Task: aggiungere il riepilogo calorie settimanale. Criteri: 1) totale per giorno, 2) media, 3) visibile su iPhone."),
    ("Context_Builder", "File per lo sviluppatore: pianificatore.html, tests/cpm.js · parole chiave: calorie, riepilogo"),
    ("Developer_Agent", "Aggiungo una card 'Settimana' con totale e media, calcolati dai pasti già salvati.\nFILE: pianificatore.html"),
    ("Controlli_Automatici", "Controlli superati. Test `npm run verifica` superati. Quality Gate SonarCloud: OK"),
    ("QA_Agent", '{"approved": false, "feedback": "Su iPhone la card esce dallo schermo a destra: va ridotto il padding."}'),
    ("Product_Manager", "Correzione: la card Settimana deve stare nella larghezza dello schermo su iPhone."),
    ("Context_Builder", "File per lo sviluppatore: pianificatore.html · parole chiave: card, padding"),
    ("Developer_Agent", "Riduco il padding e metto la card a larghezza piena sotto i 430px.\nFILE: pianificatore.html"),
    ("Controlli_Automatici", "Controlli superati. Test superati. Quality Gate SonarCloud: OK"),
    ("QA_Agent", '{"approved": true, "feedback": "La card è leggibile e dentro lo schermo, i totali tornano."}'),
]


def run_demo(pause: float = 4.0):
    activate()
    begin_session("Demo", f"Demo-{time.strftime('%Y%m%d-%H%M%S')}", "Riepilogo calorie settimanale")
    cycle = 0
    for node, reply in DEMO:
        if node == "Product_Manager":
            cycle += 1
        _session["cycle"] = cycle
        token = _node.set(node)
        emit(node, "start", START_TEXT[node])
        time.sleep(pause / 3)
        llm_call(model="gemini-3.8-flash", provider="google", seconds=pause / 3, prompt_tokens=1800,
                 completion_tokens=240, failures=["gpt-oss-120b: 429 rate limit"] if node == "Developer_Agent" else [])
        if node == "QA_Agent":
            emit(node, "tool", "📱 tap (200, 640) sulla card Settimana", tool="mobile_action")
            time.sleep(pause / 3)
        update = {"conversation": [{"agent": node, "content": reply}], "approved": '"approved": true' in reply}
        text, extra = _end_text(node, update)
        emit(node, "end", text, **extra)
        if node == "Controlli_Automatici":
            route(node, "QA_Agent", {"cycle": cycle}, 3)
        if node == "QA_Agent":
            route(node, "__end__" if update["approved"] else "Product_Manager", {**update, "cycle": cycle}, 3)
        _node.reset(token)
        time.sleep(pause / 3)

    # Giro squadra: Planner → Researcher → Skeptic → Synthesizer
    for role in ("Planner", "Researcher", "Skeptic", "Synthesizer"):
        token = _node.set(role)
        emit(role, "start", START_TEXT[role])
        time.sleep(pause / 3)
        emit(role, "end", "fatto")
        _node.reset(token)
        time.sleep(pause / 3)

    end_session({"approved": True, "cycle": cycle})


def main():
    parser = argparse.ArgumentParser(description="Ufficio virtuale della Ai-Software-House")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--project", help="segue solo questo progetto (nome della cartella, es. Pianificatore)")
    parser.add_argument("--demo", action="store_true", help="scrive una sessione finta (l'ufficio la mostra)")
    parser.add_argument("--no-notify", action="store_true", help="niente notifiche del Mac su esiti, errori e "
                        "sessioni ferme (anche con ASH_OFFICE_NOTIFY=0)")
    parser.add_argument("--wait-port", action="store_true",
                        help="se la porta è occupata aspetta che si liberi invece di uscire (servizio launchd)")
    args = parser.parse_args()
    from tools import percorso_gh
    os.environ["PATH"] = percorso_gh.completa(os.environ.get("PATH", ""))
    if args.demo:
        return run_demo()
    warned = False
    while True:
        try:
            notify = None if args.no_notify or os.getenv("ASH_OFFICE_NOTIFY", "1") == "0" else mac_notify
            server = serve(port=args.port, project=args.project, notify=notify)
            break
        except OSError as err:
            if err.errno != errno.EADDRINUSE:
                raise
            if not args.wait_port:
                raise SystemExit(f"⚠️  La porta {args.port} è già occupata: forse l'ufficio è già acceso, prova "
                                 f"ad aprire http://{HOST}:{args.port}\n   Per vedere chi la usa: "
                                 f"lsof -nP -iTCP:{args.port} -sTCP:LISTEN")
            if not warned:
                who = "un altro ufficio" if office_answers(args.port) else "un altro programma"
                print(f"⏳ Porta {args.port} occupata da {who}: aspetto che si liberi.", flush=True)
                warned = True
            time.sleep(30)
    office = server.office
    url = urllib.parse.urlunsplit((LOCAL_SCHEME, f"{HOST}:{args.port}", "", "", ""))
    print(f"🏢 Ufficio virtuale su {url}  ({len(office.sessions)} sessioni lette da "
          f"{office.runs_dir}; Ctrl+C per chiudere)"
          + (f"\n   Seguo solo il progetto {args.project}" if args.project else ""), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
