"""Ricerca su YouTube: da una richiesta a parole a un rapporto, con i soli modelli gratuiti.

Quando il task chiede di guardare video, canali o playlist, la house non scrive codice:
il Ricercatore pianifica cosa guardare, raccoglie i video, legge trascrizioni e metadati
(e le immagini quando manca la trascrizione), riassume ogni video rispetto alla domanda e
scrive un rapporto unico con le fonti.

È una pipeline fissa e non un agente con i tool: i modelli gratuiti sbagliano spesso le
chiamate ai tool, mentre qui ogni passo chiede al modello una cosa sola. I riassunti si
salvano uno per file, così una ricerca interrotta riprende senza rifare i video già visti.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from pathlib import Path
from typing import Callable, cast

from tools.untrusted import wrap, RULE

log = logging.getLogger("research")

Ask = Callable[..., str]  # (messages, **kwargs) -> testo, cioè model_gateway.call_free_model

HINT_RE = re.compile(r"youtube|youtu\.be|\bvideo\b|\bcanal[ei]\b|\bplaylist\b", re.I)
SEARCH_VERB_RE = re.compile(r"\b(cerca|cercare|cercami|trova|trovami|ricerca su|search)\b", re.I)
URL_RE = re.compile(r"https?://(?:www\.|m\.)?(?:youtube\.com|youtu\.be)/[^\s)\"'>]+", re.I)
DEFAULT_MAX_VIDEOS = 10
BATCH_VIDEOS = 50
MAX_VIDEOS = 500
TRANSCRIPT_CHARS = 12000   # quanto di una trascrizione va al modello per il riassunto
SUMMARIES_PER_BATCH = 8    # oltre, il rapporto si fa a blocchi e poi si uniscono
PAUSE_BETWEEN_VIDEOS = 3   # secondi: senza pause YouTube smette di dare le trascrizioni dopo una decina
SUMMARY_VERSION = 4       # cambia quando cambia il modo di riassumere: i riassunti vecchi si rifanno
SHARED_CACHE = ".ricerca"  # in runs/: trascrizioni e riassunti restano tra una sessione e l'altra
REPORT_TOKENS = 8000       # un rapporto su 50 video con 3000 token si fermava a metà

CLASSIFY_PROMPT = (
    "Classifichi le richieste fatte a una software house. Rispondi con UNA parola:\n"
    "RICERCA se chiede di guardare, cercare, riassumere, confrontare o analizzare video, canali o "
    "playlist di YouTube per ricavarne informazioni;\n"
    "SVILUPPO se chiede di scrivere, correggere o modificare codice o uno strumento, anche se lo "
    "strumento riguarda YouTube.")

PLAN_PROMPT = (
    "Prepari una ricerca su YouTube. Dalla richiesta ricavi un piano e rispondi SOLO con un JSON:\n"
    '{"domanda": "cosa deve dire il rapporto finale, con parole tue", '
    '"canali": ["link o nome del canale"], "playlist": ["link"], "video": ["link"], '
    '"ricerche": ["parole da cercare su YouTube"], "max_video": 10}\n'
    "Metti in ricerche solo quello che la richiesta chiede di cercare. max_video è il numero di video "
    "da guardare in tutto (\"tutti i video\" = 500).")

VIDEO_PROMPT = (
    "Riassumi un video di YouTube per una ricerca. Scrivi in italiano, al massimo 12 righe: i punti "
    "che rispondono alla domanda della ricerca, con dati, nomi, passi e consigli concreti. Riporta con "
    "il nome esatto ogni strumento, skill, repository GitHub o link citato. Se il video non c'entra con "
    "la domanda scrivi solo: NON PERTINENTE.") + "\n\n" + RULE

# Regex per normalizzare i titoli delle sezioni (solo lettere e cifre, minuscolo)
NORMALIZE_TITLE_RE = re.compile(r"[^a-z0-9]+", re.I)

NOTES_PROMPT = (
    "Raccogli in appunti, in italiano, quello che dei riassunti risponde alla domanda della ricerca. "
    "Per ogni punto indica tra parentesi quadre i video da cui viene, con il loro numero [V3]. Scrivi nomi "
    "di persone, canali, strumenti, skill e repository esattamente come nei riassunti. Non inventare nulla.") + "\n\n" + RULE

OUTLINE_PROMPT = (
    "Dividi la domanda di una ricerca nelle cose che chiede. I video sono già stati guardati e riassunti: "
    "ogni sezione riguarda un contenuto che la domanda chiede (per esempio 'Idee da implementare', "
    "'Skill consigliate', 'Repository GitHub'), mai l'accesso a YouTube, il metodo, i template o i limiti "
    'dell\'analisi. Rispondi SOLO con un JSON: {"sezioni": ["titolo breve", ...]}, da 2 a 6 titoli.')
# Sezioni che i modelli aggiungevano credendo di non poter vedere i video: si scartano.
OFF_TOPIC_RE = re.compile(r"access|acceder|impossibil|non (posso|riesco)|limitazion|limiti|metodolog|template"
                          r"|richiesta (dei )?dati|dati (dei )?video", re.I)

SECTION_PROMPT = (
    "Scrivi UNA sezione del rapporto finale di una ricerca su YouTube, in italiano e in Markdown, senza il "
    "titolo della sezione. Usa solo gli appunti. Per ogni punto indica i video da cui viene [V3]. Scrivi "
    "nomi di persone, canali, strumenti, skill e repository esattamente come negli appunti. Se gli appunti "
    "non dicono nulla su questa sezione, scrivi una riga che lo dice.") + "\n\n" + RULE

SUMMARY_PROMPT = (
    "Scrivi in italiano 3-5 righe di sintesi di un rapporto di ricerca, con le conclusioni più utili. "
    "Scrivi i nomi esattamente come nel rapporto.") + "\n\n" + RULE


def _youtube():
    """Il pacchetto youtube_tool della house, importato solo quando serve."""
    from youtube_tool import navigate, transcript, visual  # noqa: PLC0415
    return navigate, transcript, visual


def might_be_research(task: str) -> bool:
    return bool(HINT_RE.search(task or ""))


RESEARCH_VERB_RE = re.compile(r"\b(guarda|guardati|vedi|vediti|riassum|analizz|confront|dimmi|trova|cerca|studia|"
                              r"ricerca|scopri|elenca)", re.I)
DEV_VERB_RE = re.compile(r"\b(crea|implementa|sviluppa|programma|scrivi (il |del )?codice|correggi|aggiungi|"
                         r"modifica|refactor|strumento|funzione|test unitari|pacchetto|modulo)", re.I)


def is_research(task: str, ask: Ask) -> bool:
    """True se il task chiede una ricerca su YouTube e non del codice.

    Decide il modello; se non risponde o la risposta è ambigua decidono i verbi della richiesta.
    Si legge l'ultima parola chiave della risposta: i modelli che ragionano ad alta voce
    (Nemotron) citano entrambe le parole prima di concludere.
    """
    if not might_be_research(task):
        return False
    verdict = None
    try:
        reply = ask([{"role": "system", "content": CLASSIFY_PROMPT},
                     {"role": "user", "content": task}], max_tokens=400)
        found = re.findall(r"RICERCA|SVILUPPO", reply.upper())
        verdict = found[-1] if found else None
    except Exception as err:  # noqa: BLE001
        log.warning("classificazione del task non riuscita: %s", err)
    if verdict is None:
        return bool(RESEARCH_VERB_RE.search(task)) and not DEV_VERB_RE.search(task)
    return verdict == "RICERCA"


def _json(reply: str) -> dict:
    match = re.search(r"\{.*\}", reply or "", re.S)
    try:
        data = json.loads(match.group(0)) if match else {}
    except ValueError:
        data = {}
    return data if isinstance(data, dict) else {}


def make_plan(task: str, ask: Ask) -> dict:
    """Piano della ricerca. I link scritti nel task entrano sempre, anche se il modello li perde."""
    try:
        data = _json(ask([{"role": "system", "content": PLAN_PROMPT},
                          {"role": "user", "content": task}], max_tokens=600))
    except Exception as err:  # noqa: BLE001
        log.warning("piano della ricerca non riuscito: %s", err)
        data = {}
    plan = {key: [str(v) for v in data.get(key) or [] if str(v).strip()]
            for key in ("canali", "playlist", "video", "ricerche")}
    links = [url.rstrip(".,;") for url in URL_RE.findall(task)]
    if links:
        # Con dei link nella richiesta si guardano quelli. Il modello aggiungeva canali con nomi
        # storpiati ("Michele Cottini") e ricerche mai chieste, che portavano video di altri.
        plan = {key: values if key == "ricerche" else [v for v in values if v.startswith("http")]
                for key, values in plan.items()}
        if not SEARCH_VERB_RE.search(task):
            plan["ricerche"] = []
    for url in links:
        kind = ("playlist" if "list=" in url and "watch" not in url
                else "video" if "watch" in url or "youtu.be/" in url or "/shorts/" in url else "canali")
        if url not in plan[kind]:
            plan[kind].append(url)
    if not any(plan.values()):
        plan["ricerche"] = [task[:200]]
    try:
        limit = int(data.get("max_video") or DEFAULT_MAX_VIDEOS)
    except (TypeError, ValueError):
        limit = DEFAULT_MAX_VIDEOS
    explicit = re.search(r"(?:al massimo|fino a|max)\s+(\d{1,3})\s+video", task, re.I)
    if explicit:  # il numero scritto dall'utente vince su quello del modello, che lo ignorava
        limit = int(explicit.group(1))
    plan["max_video"] = max(1, min(MAX_VIDEOS, limit))  # type: ignore[arg-type]
    # La domanda è la richiesta dell'utente, parola per parola: riscritta dal modello prendeva dettagli
    # inventati (FreeLLMAPI) che i riassunti attribuivano poi ai video.
    plan["domanda"] = task.strip()  # type: ignore[assignment]
    return plan


def _channel_url(name: str) -> str:
    if name.startswith("http"):
        return name.rstrip("/") + ("" if name.rstrip("/").endswith("/videos") else "/videos")
    handle = name.strip().lstrip("@").replace(" ", "")
    return f"https://www.youtube.com/@{handle}/videos"


def collect_videos(plan: dict, navigate) -> list[dict]:
    """Video da guardare, senza doppioni, al massimo plan["max_video"]."""
    limit = plan["max_video"]
    found: list[dict] = []
    sources = ([lambda u=u: [{"url": u, "id": u}] for u in plan["video"]]
               + [lambda u=u: navigate.playlist_videos(u, limit) for u in plan["playlist"]]
               + [lambda u=u: navigate.channel_videos(_channel_url(u), limit) for u in plan["canali"]]
               + [lambda q=q: navigate.search(q, limit) for q in plan["ricerche"]])
    for source in sources:
        try:
            found += source() or []
        except Exception as err:  # noqa: BLE001 - una fonte che non risponde non ferma le altre
            log.warning("fonte della ricerca non raggiungibile: %s", err)
    unique, seen = [], set()
    for video in found:
        key = video.get("id") or video.get("url")
        if key and key not in seen:
            seen.add(key)
            unique.append(video)
    return unique[:limit]


def _cached_transcript(url: str, transcript, folder: Path | None, key: str) -> str:
    """Trascrizione letta da folder se c'è già: con whisper un video costa un minuto o due."""
    path = folder / f"{key}.txt" if folder else None
    if path and path.is_file():
        return path.read_text()
    text = transcript.get_transcript(url) or ""
    if path and text.strip():
        folder.mkdir(parents=True, exist_ok=True)  # type: ignore[union-attr]
        path.write_text(text)
    return text


def summarize_video(video: dict, question: str, ask: Ask, cache: Path, tools, retry_transcript: bool = True,
                    transcripts: Path | None = None) -> dict:
    """Riassunto di un video rispetto alla domanda, letto dalla cache se c'è già."""
    navigate, transcript, visual = tools
    url = video.get("url") or f"https://www.youtube.com/watch?v={video.get('id')}"
    key = re.sub(r"[^\w-]", "_", str(video.get("id") or url))[-60:]
    path = cache / f"{key}.json"
    cached = None
    if path.is_file():
        try:
            cached = json.loads(path.read_text())
        except ValueError:
            cached = None
    if cached and (cached.get("source") == "trascrizione" or retry_transcript is False):
        return cached
    info = {}
    try:
        info = navigate.video_info(url)
    except Exception as err:  # noqa: BLE001
        log.warning("info non lette per %s: %s", url, err)
    title = info.get("title") or video.get("title") or url
    text, source = "", "trascrizione"
    try:
        text = _cached_transcript(url, transcript, transcripts, key)
    except Exception as err:  # noqa: BLE001
        log.info("trascrizione assente per %s: %s", url, err)
    if cached and not text.strip():
        return cached  # ancora niente trascrizione: il riassunto dalle immagini resta quello
    if not text.strip():
        # Senza trascrizione si guarda il video (miniatura e anteprime), se la parte visiva risponde.
        source = "immagini"
        try:
            text = visual.describe_video(url, question) or ""
        except Exception as err:  # noqa: BLE001
            log.info("parte visiva non disponibile per %s: %s", url, err)
    # G87b: titolo e canale li sceglie chi pubblica il video, come la descrizione: stanno nel recinto anche loro.
    channel = info.get("channel") or video.get("channel") or ""
    wrapped_names = wrap(f"Titolo: {title}\nCanale: {channel}", "titolo e canale")
    description = (info.get('description') or '')[:1500]
    wrapped_description = wrap(description, "descrizione")
    wrapped_content = wrap(text[:TRANSCRIPT_CHARS] or '(non disponibile)', f"contenuto ({source})")
    material = (f"Titolo e canale:\n{wrapped_names}\n"
                f"Descrizione: {wrapped_description}\n\n"
                f"Contenuto ({source}):\n{wrapped_content}")
    try:
        summary = ask([{"role": "system", "content": VIDEO_PROMPT},
                       {"role": "user", "content": f"Domanda della ricerca: {question}\n\n{material}"}],
                      max_tokens=700)
    except Exception as err:  # noqa: BLE001
        log.warning("riassunto non riuscito per %s: %s", url, err)
        summary = ""
    result = {"url": url, "title": title, "channel": channel,
              "summary": summary.strip(), "source": source if text.strip() else "solo metadati"}
    if result["summary"]:
        path.write_text(json.dumps(result, ensure_ascii=False, indent=1))
    return result


def _outline(question: str, ask: Ask) -> list[str]:
    try:
        sections = _json(ask([{"role": "system", "content": OUTLINE_PROMPT},
                              {"role": "user", "content": "Domanda (i video sono già stati trascritti e "
                               f"riassunti, non serve accedere a YouTube): {question}"}], max_tokens=400)).get("sezioni")
    except Exception as err:  # noqa: BLE001
        log.warning("sezioni del rapporto non decise: %s", err)
        sections = None
    sections = [str(t).strip() for t in sections or [] if str(t).strip() and not OFF_TOPIC_RE.search(str(t))][:6]
    # Deduplicazione: normalizza (minuscolo, solo alfanumerici) e rimuovi duplicati/quasi-duplicati
    normalized_seen: set[str] = set()
    deduped = []
    for title in sections:
        norm = NORMALIZE_TITLE_RE.sub("", title.lower())
        if norm in normalized_seen:
            continue
        # Se un titolo inizia con un altro già visto (dopo normalizzazione), scarta il più lungo
        is_dup = False
        for seen_norm in normalized_seen:
            if seen_norm.startswith(norm) or norm.startswith(seen_norm):
                is_dup = True
                break
        if not is_dup:
            normalized_seen.add(norm)
            deduped.append(title)
    return deduped or ["Punti principali"]


LEAK_RE = re.compile(r"Thinking Process|^\s*(The user|I need to|I will|Let's|Let me|Okay|Wait,|We need|Constraints?:)",
                     re.I | re.M)
EN_RE = re.compile(r"\b(the|and|of|to|is|that|this|with|should|need)\b", re.I)
IT_RE = re.compile(r"\b(il|la|di|che|per|un|una|non|del|della|con|sono)\b", re.I)


def _leaked(text: str) -> bool:
    """Il modello ha scritto il suo ragionamento (in inglese) invece della risposta in italiano."""
    head = text[:1500]
    return bool(LEAK_RE.search(head)) or len(EN_RE.findall(head)) > len(IT_RE.findall(head))


def _answer(ask: Ask, messages: list, max_tokens: int) -> str:
    """Risposta senza ragionamento trapelato: si riprova una volta, poi con un altro modello."""
    text = ask(messages, max_tokens=max_tokens)
    for extra in ({}, {"other_model": True}):
        if not _leaked(text):
            return text
        log.warning("ragionamento al posto della risposta: riprovo%s", " con un altro modello" if extra else "")
        text = ask([messages[0], {"role": "user", "content": messages[1]["content"] + "\n\nRispondi direttamente, "
                                  "in italiano, solo con il testo richiesto: niente ragionamento."}] + messages[2:],
                   max_tokens=max_tokens, **extra)
    return "" if _leaked(text) else text


def _looks_cut(text: str) -> bool:
    """Una risposta finita chiude la frase; una tagliata dal limite di token si ferma a metà."""
    end = text.rstrip()
    return bool(end) and not re.search(r"[.!?:)\]*_`|»\"']$", end)


def _whole(ask: Ask, messages: list, max_tokens: int, rounds: int = 2) -> str:
    """Risposta completa: se si ferma a metà frase, chiede il seguito fino a rounds volte."""
    text = _answer(ask, messages, max_tokens)
    for _ in range(rounds):
        if not _looks_cut(text):
            break
        more = ask(messages + [{"role": "assistant", "content": text},
                               {"role": "user", "content": "Ti sei fermato a metà. Continua esattamente da dove "
                                "ti sei interrotto, senza ripetere nulla."}], max_tokens=max_tokens)
        if not more.strip():
            break
        text = text.rstrip() + ("" if text.endswith((" ", "\n")) else " ") + more.lstrip()
    return text


def _senza_titolo(text: str) -> str:
    """Rimuove la prima riga se inizia con '#' e restituisce il resto, altrimenti restituisce text.strip()."""
    text = text.strip()
    if not text:
        return text
    if text[0] == '#':
        lines = text.split('\n', 1)
        if len(lines) > 1:
            return lines[1].strip()
        else:
            return ''
    return text

def github_status(url: str) -> int:
    """
    Apre l'URL con urllib.request.urlopen (timeout 8 secondi, context=ssl_context)
    e restituisce response.status.
    """
    import urllib.request
    from youtube_tool.visual import ssl_context
    ctx = ssl_context()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8, context=ctx) as response:
        return response.status


def verify_github_links(text: str) -> str:
    """
    Chiama tools.link_check.mark_unverified(text, github_status) importandolo
    dentro la funzione.
    """
    from tools.link_check import mark_unverified
    return mark_unverified(text, github_status)


SEZIONE_CASA_PROMPT = (
    "Confronta le idee di un rapporto di ricerca con l'inventario di cosa c'è già nella Software House. "
    "Scrivi in italiano semplice, in due parti. Prima 'Già presente': per ogni idea importante del rapporto che la casa "
    "ha già, il nome esatto della skill o dello strumento dell'inventario. Poi 'Manca': le idee che nell'inventario non "
    "compaiono. Chiudi con 'Consigli': al massimo 5 cose da fare, in ordine di priorità, ognuna con il perché. "
    "Cita solo nomi che compaiono nell'inventario e solo idee che compaiono nel rapporto: non inventare niente. "
    "Se il rapporto non parla di niente che riguardi la casa, scrivilo in una riga."
) + "\n\n" + RULE


def _sezione_casa(question: str, body: str, ask: Ask) -> str:
    """Cosa c'è già nella casa e cosa manca, confrontando il rapporto con l'inventario vero; vuoto se non riesce."""
    from tools.inventario_casa import inventario
    try:
        return _answer(ask, [{"role": "system", "content": SEZIONE_CASA_PROMPT},
                             {"role": "user", "content": f"Domanda: {question}\n\nInventario della casa:\n{inventario()}"
                              f"\n\nRapporto:\n{wrap(body[:12000], 'rapporto')}"}], 1500).strip()
    except Exception as err:  # noqa: BLE001 - la sezione è un di più, il rapporto esce comunque
        log.warning("sezione sulla casa non riuscita: %s", err)
        return ""


def write_report(question: str, summaries: list[dict], ask: Ask, task: str = "",
                 say: Callable[[str], None] | None = None) -> str:
    """Rapporto scritto a pezzi: appunti a blocchi, poi una sezione per chiamata, poi la sintesi.

    In una sola risposta un rapporto su 50 video si fermava a metà e storpiava i nomi; le fonti e i
    nomi dei canali li mette il codice, così restano esatti.
    """
    useful = [s for s in summaries if s["summary"] and "NON PERTINENTE" not in s["summary"].upper()]
    if not useful:
        return f"# Ricerca\n\nNessun video utile trovato per: {question}\n"
    numbered = [f"[V{i}] {s['title']} ({s['channel']}) {s['url']}\n{s['summary']}"
                for i, s in enumerate(useful, 1)]
    channels = sorted({s["channel"] for s in useful if s["channel"]})
    # G87b: nomi dei canali, riassunti, appunti e rapporto nascono da testi di altri: al modello vanno nel recinto.
    names = f"\nCanali, da scrivere esattamente così:\n{wrap(', '.join(channels), 'canali')}" if channels else ""
    batches = [numbered[i:i + SUMMARIES_PER_BATCH] for i in range(0, len(numbered), SUMMARIES_PER_BATCH)]
    if say:
        say(f"✍️ Scrivo gli appunti sui video utili ({len(useful)} video)")
    if len(batches) == 1:
        notes = numbered
    else:
        notes = [ask([{"role": "system", "content": NOTES_PROMPT},
                      {"role": "user", "content": f"Domanda: {question}{names}\n\nRiassunti dei video:\n\n"
                       + wrap("\n\n".join(batch), "riassunti dei video")}], max_tokens=REPORT_TOKENS // 2) for batch in batches]
    material = wrap("\n\n---\n\n".join(notes), "appunti")
    parts = []
    for title in _outline(question, ask):
        if say:
            say(f"✍️ Scrivo la sezione: {title}")
        text = _whole(ask, [{"role": "system", "content": SECTION_PROMPT},
                            {"role": "user", "content": f"Domanda: {question}{names}\nSezione da scrivere: {title}"
                             f"\n\nAppunti:\n\n{material}"}], REPORT_TOKENS // 2)
        text = _senza_titolo(text)
        # Se la sezione è vuota, riprova una volta con _whole
        if not text.strip():
            text = _whole(ask, [{"role": "system", "content": SECTION_PROMPT},
                                {"role": "user", "content": f"Domanda: {question}{names}\nSezione da scrivere: {title}"
                                 f"\n\nAppunti:\n\n{material}"}], REPORT_TOKENS // 2)
            text = _senza_titolo(text)
        # Se è ancora vuota, metti il messaggio di default
        if not text.strip():
            text = "_Nessun elemento trovato nei video._"
        parts.append(f"## {title}\n\n{text.strip()}")
    body = "\n\n".join(parts)
    if say:
        say("🧩 Preparo la sintesi finale")
    summary = _answer(ask, [{"role": "system", "content": SUMMARY_PROMPT},
                            {"role": "user", "content": f"Domanda: {question}{names}\n\nRapporto:\n\n"
                             + wrap(body, "rapporto")}], 800)
    sources = "\n".join(f"- [V{i}] [{s['title']}]({s['url']})" + (f" ({s['channel']})" if s["channel"] else "")
                        + (f", da {s['source']}" if s.get("source") else "") for i, s in enumerate(useful, 1))
    heading = f"# Ricerca: {', '.join(channels)}" if channels else "# Ricerca"
    casa = _sezione_casa(question, body, ask)
    section = f"## Cosa c'è già nella casa e cosa manca\n\n{casa}\n\n" if casa else ""
    report = (f"{heading}\n\n**Richiesta:** {task or question}\n\n## Sintesi\n\n{summary.strip()}\n\n{body}\n\n"
              f"{section}## Fonti\n\n{sources}\n")
    return verify_github_links(report)


def run_research(task: str, run_dir: Path, ask: Ask, say: Callable[[str], None] = print, tools=None) -> dict:
    """Esegue la ricerca e salva il rapporto in run_dir/rapporto.md."""
    tools = tools or _youtube()
    # I riassunti dipendono dalla richiesta, le trascrizioni no. Stanno fuori dalla sessione, così
    # una ricerca interrotta e rilanciata riparte da dove era arrivata.
    shared = Path(run_dir).parent / SHARED_CACHE
    key = f"v{SUMMARY_VERSION} " + " ".join(task.lower().split())
    cache = shared / hashlib.sha1(key.encode()).hexdigest()[:12]
    transcripts = shared / "trascrizioni"
    cache.mkdir(parents=True, exist_ok=True)
    plan = make_plan(task, ask)
    (Path(run_dir) / "ricerca").mkdir(parents=True, exist_ok=True)
    (Path(run_dir) / "ricerca" / "piano.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1))
    done = len(list(cache.glob("*.json")))
    if done:
        say(f"♻️  Riprendo una ricerca già avviata: {done} video sono già riassunti")
    say(f"🔎 Piano: {len(plan['canali'])} canali, {len(plan['playlist'])} playlist, {len(plan['video'])} video, "
        f"{len(plan['ricerche'])} ricerche, al massimo {plan['max_video']} video")
    videos = collect_videos(plan, tools[0])
    say(f"🎬 Video da guardare: {len(videos)}")
    summaries = []
    for i, video in enumerate(videos, 1):
        if i > 1:
            time.sleep(PAUSE_BETWEEN_VIDEOS)
        result = summarize_video(video, plan["domanda"], ask, cache, tools, retry_transcript=False,
                                 transcripts=transcripts)
        summaries.append(result)
        if (i - 1) % BATCH_VIDEOS == 0:
            say(f'📦 Lotto {(i - 1) // BATCH_VIDEOS + 1}/{-(-len(videos) // BATCH_VIDEOS)}')
        say(f"   {i}/{len(videos)} {result['title'][:70]} ({result['source']})")
    missing = [i for i, s in enumerate(summaries) if s["source"] != "trascrizione"]
    if missing:
        # Secondo giro sulle trascrizioni mancanti, dopo una pausa: spesso era solo un limite di YouTube.
        say(f"⏳ Aspetto {PAUSE_BETWEEN_VIDEOS * 10} secondi: YouTube limita le richieste e riprovo le {len(missing)} trascrizioni mancanti")
        time.sleep(PAUSE_BETWEEN_VIDEOS * 10)
        for i in missing:
            time.sleep(PAUSE_BETWEEN_VIDEOS)
            summaries[i] = summarize_video(videos[i], plan["domanda"], ask, cache, tools, transcripts=transcripts)
        recovered = sum(1 for i in missing if summaries[i]["source"] == "trascrizione")
        if recovered:
            say(f"🔁 Recuperate {recovered} trascrizioni su {len(missing)}")
        else:
            say("🔁 Le altre trascrizioni non sono disponibili: per quei video uso solo titolo e descrizione")
    report = write_report(plan["domanda"], summaries, ask, task, say)
    path = Path(run_dir) / "rapporto.md"
    path.write_text(report)
    if say is not None:
        say(f"📄 Rapporto pronto: {path}")
    return {"report": report, "path": str(path), "videos": len(videos),
            "useful": sum(1 for s in summaries if s["summary"] and "NON PERTINENTE" not in s["summary"].upper())}
