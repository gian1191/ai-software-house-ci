"""Claude al lavoro: stato delle sessioni Claude Code lette dai file locali, senza hook né processi in più.

Ogni sessione scrive un file .jsonl in ~/.claude/projects/<cartella>/; ne leggiamo solo la coda
(pochi KB) e il file con il pid in ~/.claude/sessions/. Niente rete, niente modelli.
"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

from tools import pr_chiuse_numeri, pr_da_seguire

CLAUDE_DIR = Path.home() / ".claude"
TAIL_BYTES = 96 * 1024
ACTIVE_SECONDS = 90          # scritto da meno di così: sta lavorando
RECENT_SECONDS = 6 * 3600    # più vecchio di così non si mostra
MAX_SESSIONS = 25
ATTESA_MAX_SECONDS = 30 * 60  # in attesa da più di così: la domanda è rimasta senza risposta, non la mostro più
CATEGORIE_CHIUSE = ("completed", "review_ready")  # per l'app il thread ha finito: nessuna domanda aperta


def _tail_records(path: Path) -> list[dict]:
    try:
        with open(path, "rb") as fh:
            size = fh.seek(0, os.SEEK_END)
            fh.seek(max(0, size - TAIL_BYTES))
            raw = fh.read()
    except OSError:
        return []
    lines = raw.split(b"\n")[1:] if size > TAIL_BYTES else raw.split(b"\n")
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def _clip(text: str, limit: int = 140) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def describe_tool(name: str, args: dict) -> str:
    """Una riga leggibile per l'ultimo strumento usato (comando, file, ricerca...)."""
    args = args if isinstance(args, dict) else {}
    for key in ("command", "file_path", "path", "pattern", "url", "query", "description", "prompt"):
        if args.get(key):
            return f"{name}: {_clip(args[key])}"
    return name


def _user_text(message: dict) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        for block in content:
            if isinstance(block, dict) and block.get("type") == "text":
                return block.get("text", "")
    return ""


def _result_text(block: dict) -> str:
    content = block.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return " ".join(b.get("text", "") for b in content if isinstance(b, dict))
    return ""


def _spoken_by_tool(name: str, args: dict) -> str:
    """Il testo che un thread di progetto scrive all'utente con gli strumenti hearthbot (post_message, request_decision)."""
    if not name.startswith("mcp__hearthbot__") or not isinstance(args, dict):
        return ""
    if name.endswith("request_decision"):
        return str(args.get("question") or args.get("text") or "?")
    if name.endswith(("post_message", "post_widget")):
        return str(args.get("text") or "")
    return ""


def has_question(text: str) -> bool:
    """Una domanda aperta: un punto interrogativo nelle ultime righe dell'ultimo messaggio."""
    return "?" in text.strip()[-300:]


def summarize_records(records: list[dict]) -> dict:
    """Ultimo strumento, ultimo messaggio dell'utente, ultima risposta e cartella di lavoro."""
    info = {"tool": "", "asked": "", "said": "", "cwd": "", "waiting": False, "resolved": False, "question": False}
    for rec in records:
        if rec.get("cwd"):
            info["cwd"] = rec["cwd"]
        message: dict = rec["message"] if isinstance(rec.get("message"), dict) else {}
        if rec.get("type") == "user" and not rec.get("isSidechain"):
            text = " ".join(re.sub(r"<[^>]+>", " ", _user_text(message)).split())
            blocks_u = message["content"] if isinstance(message.get("content"), list) else []
            results = [_result_text(b) for b in blocks_u if isinstance(b, dict) and b.get("type") == "tool_result"]
            if results:
                info["waiting"] = False
                for res in results:
                    if '"resolved":true' in res.replace(" ", ""):
                        info["resolved"] = True
                    elif '"resolved":false' in res.replace(" ", ""):
                        info["resolved"] = False
            elif text:
                info["asked"] = text
                info["resolved"] = False  # una nuova richiesta riapre il thread
            if text and not results:
                info["question"] = False
        elif rec.get("type") == "assistant" and not rec.get("isSidechain"):
            blocks: list = message["content"] if isinstance(message.get("content"), list) else []
            for block in blocks:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use":
                    info["tool"] = describe_tool(block.get("name", ""), block.get("input") or {})
                    spoken = _spoken_by_tool(block.get("name", ""), block.get("input") or {})
                    if spoken:
                        info["said"] = spoken
                        info["question"] = has_question(spoken)
                elif block.get("type") == "text" and block.get("text", "").strip():
                    info["said"] = block["text"]
                    info["question"] = has_question(block["text"])
            info["waiting"] = message.get("stop_reason") == "end_turn"
    return info


def _live_pids(claude_dir: Path) -> dict[str, int]:
    """sessionId → pid per i processi Claude ancora vivi."""
    found = {}
    for meta in (claude_dir / "sessions").glob("*.json"):
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
            pid = int(data["pid"])
            os.kill(pid, 0)
        except (OSError, ValueError, KeyError, TypeError):
            continue
        found[str(data.get("sessionId", ""))] = pid
    return found


APP_SESSIONI = Path.home() / "Library" / "Application Support" / "Claude" / "claude-code-sessions"
_TITOLI_PRIMA: dict[str, str] = {}
_FRASI_AUTOMATICHE = (
    "The note below was written by the coordinator session, a Claude session, not by your user.",
    "The messages below are picked by the coordinator session and not necessarily consecutive.",
    "User messages are copied verbatim by the server.",
)


def titoli_dei_thread(cartella: Path | None = None) -> dict[str, str]:
    """Il nome di ogni thread di Claude Code, come lo vede l'app: dal codice della sessione al titolo."""
    titoli = {}
    for percorso in (cartella or APP_SESSIONI).glob("*/*/local_*.json"):
        try:
            dati = json.loads(percorso.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(dati, dict) and dati.get("cliSessionId") and dati.get("title"):
            titoli[str(dati["cliSessionId"])] = _clip(dati["title"], 120)
    return titoli


def stato_dei_thread(cartella: Path | None = None) -> dict[str, dict]:
    """Per ogni thread dell'app: se è archiviato e come lo classifica (completed, review_ready, blocked...)."""
    stati = {}
    for percorso in (cartella or APP_SESSIONI).glob("*/*/local_*.json"):
        try:
            dati = json.loads(percorso.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(dati, dict) or not dati.get("cliSessionId"):
            continue
        riassunto = dati.get("postTurnSummary")
        categoria = riassunto.get("status_category") if isinstance(riassunto, dict) else None
        stati[str(dati["cliSessionId"])] = {"archiviato": bool(dati.get("isArchived")), "categoria": categoria or ""}
    return stati


def titolo_dalla_prima_richiesta(percorso: Path) -> str:
    """Un nome per un thread senza titolo: l'inizio della sua prima richiesta (tolti i testi automatici), al massimo 70 lettere."""
    chiave = str(percorso)
    if chiave in _TITOLI_PRIMA:
        return _TITOLI_PRIMA[chiave]
    titolo = ""
    try:
        with open(percorso, encoding="utf-8", errors="ignore") as righe:
            for _, riga in zip(range(200), righe):
                try:
                    record = json.loads(riga)
                except ValueError:
                    continue
                testo = _user_text(record.get("message") or {}) if record.get("type") == "user" else ""
                for frase in _FRASI_AUTOMATICHE:
                    testo = testo.replace(frase, " ")
                testo = " ".join(re.sub(r"<[^>]+>", " ", testo).split())
                if testo:
                    titolo = testo.split(". ")[0][:70].rstrip() + ("…" if len(testo) > 70 else "")
                    break
    except OSError:
        return ""
    _TITOLI_PRIMA[chiave] = titolo
    return titolo


def _titolo_vero(titolo: str, percorso: Path) -> str:
    """Il titolo dell'app; se manca o è quello generico dei thread avviati da remoto, l'inizio della prima richiesta."""
    if titolo and not titolo.startswith(("Remote Control session", "Local session")):
        return titolo
    return titolo_dalla_prima_richiesta(percorso) or titolo


def sessions(claude_dir: Path | None = None, now: float | None = None) -> list[dict]:
    claude_dir = claude_dir or CLAUDE_DIR
    now = now if now is not None else time.time()
    files = []
    for path in (claude_dir / "projects").glob("*/*.jsonl"):
        try:
            age = now - path.stat().st_mtime
        except OSError:
            continue
        if age <= RECENT_SECONDS:
            files.append((age, path))
    files.sort(key=lambda item: item[0])
    pids = _live_pids(claude_dir)
    titoli = titoli_dei_thread()
    stati_app = stato_dei_thread()
    out = []
    for age, path in files[:MAX_SESSIONS]:
        info = summarize_records(_tail_records(path))
        alive = path.stem in pids
        app = stati_app.get(path.stem, {})
        if app.get("archiviato"):
            continue  # thread archiviato nell'app: non c'è più niente da seguire
        if info["resolved"] and age > ACTIVE_SECONDS:
            continue  # thread risolto: non lo mostro in nessun modo
        if info["waiting"] and age > ACTIVE_SECONDS and (
                app.get("categoria") in CATEGORIE_CHIUSE or age > ATTESA_MAX_SECONDS
                or info["resolved"] or not info["question"]):
            continue  # thread risolto, senza domanda per l'utente o in attesa da troppo: non c'è niente da rispondere
        if not alive and age > ACTIVE_SECONDS:
            continue  # processo chiuso (turno finito o interrotto, es. rilanci di ordini falliti): niente da seguire, non la mostro
        if age <= ACTIVE_SECONDS and not info["waiting"]:
            state = "lavora"
        elif alive and info["waiting"]:
            # In attesa solo con processo vivo e turno finito con una domanda (il filtro sopra scarta gli altri casi).
            state = "attesa"
        else:
            state = "ferma"
        cwd = info["cwd"] or path.parent.name
        out.append({
            "id": path.stem, "cartella": Path(cwd).name or cwd, "percorso": cwd, "stato": state,
            "titolo": _titolo_vero(titoli.get(path.stem, ""), path),
            "aperta": alive, "secondi": int(age), "strumento": info["tool"],
            "richiesta": _clip(info["asked"], 200), "risposta": _clip(info["said"], 200),
        })
    return out


def _git(root: Path, *args: str) -> str:
    try:
        return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _lock_holder(root: Path) -> dict | None:
    """Chi tiene il lock di session_sync.sh land (pid e tema dal comando), se è ancora vivo."""
    try:
        pid = int((root / ".git" / "session-sync.lock" / "pid").read_text().strip())
        os.kill(pid, 0)
    except (OSError, ValueError):
        return None
    cmd = subprocess.run(["ps", "-p", str(pid), "-o", "etime=,command="], capture_output=True, text=True).stdout.strip()
    theme = cmd.split("land")[-1].strip().split()[0] if " land " in f" {cmd} " else ""
    return {"tema": theme, "da": cmd.split()[0] if cmd else ""}


def _pr_finita(theme: str, chiuse: set[int]) -> bool:
    """Cartella pr-N la cui PR è chiusa o unita: il suo lavoro non va più pubblicato."""
    m = re.fullmatch(r"pr-(\d+)", theme)
    return bool(m and int(m.group(1)) in chiuse)


def publishing(root: Path | None = None) -> dict:
    """Lock di pubblicazione, temi in coda (ramo con commit non su main) e ultimi commit di main."""
    root = root or Path(__file__).resolve().parent.parent
    base = "origin/main"
    holder = _lock_holder(root)
    chiuse = pr_chiuse_numeri.numeri()
    waiting = []
    # La prima cartella dell'elenco è sempre quella principale: non è un tema, anche se sta sotto un'altra work/.
    for line in _git(root, "worktree", "list", "--porcelain").split("\n\n")[1:]:
        fields = dict(part.split(" ", 1) for part in line.splitlines() if " " in part)
        path = fields.get("worktree", "")
        if "/work/" not in path:
            continue
        theme = Path(path).name
        if _pr_finita(theme, chiuse) and not (holder and holder["tema"] == theme):
            continue  # PR chiusa o unita: non è più in attesa di pubblicazione
        ahead = _git(root, "-C", path, "rev-list", "--count", f"{base}..HEAD").strip()
        # Ramo il cui remoto è sparito ([gone]): PR unita o chiusa, il lavoro è già in main (squash) o abbandonato.
        if "[gone]" in _git(root, "-C", path, "status", "-sb").split("\n", 1)[0]:
            continue
        # .venv è un collegamento locale, non una modifica da pubblicare.
        dirty = len([r for r in _git(root, "-C", path, "status", "--porcelain").splitlines() if r[3:].rstrip("/") != ".venv"])
        if (ahead.isdigit() and int(ahead) > 0) or dirty:
            waiting.append({"tema": theme, "commit": int(ahead or 0), "modifiche": dirty,
                            "in_corso": bool(holder and holder["tema"] == theme)})
    commits = []
    for line in _git(root, "log", base, "-10", "--format=%h\x1f%an\x1f%cr\x1f%s").splitlines():
        sha, author, when, subject = (line.split("\x1f") + ["", "", "", ""])[:4]
        commits.append({"sha": sha, "autore": author, "quando": when, "titolo": _clip(subject, 110)})
    return {"lock": holder, "coda": waiting, "commit": commits, "pr_aperte": pr_da_seguire.elenco()}
