"""Memoria a lungo termine della Ai-Software-House su ChromaDB.

Alla fine di ogni sessione si salva un riassunto (task, esito, file toccati, note del QA).
All'inizio di una sessione nuova il Product_Manager e il Context_Builder ricevono i
riassunti delle sessioni passate più simili dello stesso progetto: errori già visti,
file che contano, criteri che il QA ha chiesto.

Oltre ai riassunti si tengono le lezioni (collezione ash-lezioni): frasi brevi "quando X,
fai Y" estratte dagli errori di una sessione e date a Developer e QA nelle sessioni dopo.
Una lezione che si ripresenta non si duplica: sale la sua confidenza. Se era stata data e
l'errore si ripete lo stesso, la confidenza scende e sotto 0,3 non si usa più.

Gli embedding si calcolano in locale con il modello ONNX all-MiniLM-L6-v2 di Chroma
(scaricato una volta in ~/.cache/chroma, poi gratis e senza rete). Se Chroma non
risponde la memoria si spegne da sola: il ciclo continua senza.
"""

import hashlib
import logging
import time
from urllib.parse import urlparse

log = logging.getLogger("memory")

COLLECTION = "ash-sessioni"
LESSONS = "ash-lezioni"
SAME_LESSON_DISTANCE = 0.5  # distanza L2 di all-MiniLM: una parafrasi sta sotto 0,4, un altro tema sopra 1
MIN_CONFIDENCE = 0.3        # sotto questa confidenza una lezione non si usa più
HOUSE = "_house"            # progetto delle lezioni valide per tutti i progetti
STRONG_CONFIDENCE = 0.7     # una lezione confermata più volte entra sempre nel prompt
_collections: dict = {}
_disabled = False


def _get_collection(url: str, name: str = COLLECTION):
    global _disabled
    if name not in _collections and not _disabled:
        try:
            import chromadb
            from chromadb.utils import embedding_functions

            parsed = urlparse(url)
            client = chromadb.HttpClient(host=parsed.hostname or "localhost", port=parsed.port or 8000)
            _collections[name] = client.get_or_create_collection(
                name, embedding_function=embedding_functions.DefaultEmbeddingFunction())  # type: ignore[arg-type]
        except Exception as err:  # noqa: BLE001 - la memoria è un aiuto, non un requisito
            _disabled = True
            log.warning("memoria non disponibile (%s: %s), continuo senza", type(err).__name__, err)
    return _collections.get(name)


def session_summary(state: dict) -> str:
    esito = "approvato" if state.get("approved") else "non approvato"
    files = ", ".join(state.get("selection", {}).get("files", [])) or "nessuno"
    lines = [f"Task: {state.get('task', '')}", f"Esito: {esito} dopo {state.get('cycle', 0)} cicli",
             f"File usati: {files}"]
    if state.get("feedback"):
        lines.append(f"Ultimo feedback: {state['feedback'][:600]}")
    if state.get("visual_report"):
        lines.append(f"Test visivi: {state['visual_report'][:400]}")
    if state.get("pr_url"):
        lines.append(f"PR: {state['pr_url']}")
    return "\n".join(lines)


def remember(memory_cfg: dict, project: str, state: dict) -> bool:
    if not memory_cfg.get("enabled") or not state.get("session"):
        return False
    collection = _get_collection(memory_cfg["url"])
    if collection is None:
        return False
    try:
        collection.upsert(ids=[state["session"]], documents=[session_summary(state)],
                          metadatas=[{"project": project, "approved": bool(state.get("approved"))}])
        return True
    except Exception as err:  # noqa: BLE001
        log.warning("sessione non salvata in memoria: %s", err)
        return False


def recall(memory_cfg: dict, project: str, query: str, exclude: str | None = None) -> list[str]:
    """Riassunti delle sessioni passate più simili a `query`, solo dello stesso progetto."""
    if not memory_cfg.get("enabled"):
        return []
    collection = _get_collection(memory_cfg["url"])
    if collection is None:
        return []
    try:
        found = collection.query(query_texts=[query], n_results=int(memory_cfg.get("k", 3)) + 1,
                                 where={"project": project})
    except Exception as err:  # noqa: BLE001
        log.warning("ricerca in memoria non riuscita: %s", err)
        return []
    ids, docs = found.get("ids", [[]])[0], found.get("documents", [[]])[0]
    return [d for i, d in zip(ids, docs) if i != exclude][: int(memory_cfg.get("k", 3))]


# --- Lezioni -------------------------------------------------------------------------------

def lesson_text(lesson: dict) -> str:
    return f"Quando {lesson['quando']}: {lesson['lezione']}"


def lessons(memory_cfg: dict, project: str, query: str, k: int = 3,
            min_confidence: float = MIN_CONFIDENCE) -> list[dict]:
    """Le lezioni dello stesso progetto più vicine a `query`: [{"id", "text", "confidenza"}]."""
    if not memory_cfg.get("enabled") or not memory_cfg.get("lessons", True):
        return []
    collection = _get_collection(memory_cfg["url"], LESSONS)
    if collection is None:
        return []
    try:
        found = collection.query(query_texts=[query], n_results=k,
                                 where={"$and": [{"progetto": project}, {"confidenza": {"$gte": min_confidence}}]})
    except Exception as err:  # noqa: BLE001
        log.warning("ricerca delle lezioni non riuscita: %s", err)
        return []
    ids, docs = found.get("ids", [[]])[0], found.get("documents", [[]])[0]
    metas = (found.get("metadatas") or [[]])[0] or [{}] * len(ids)
    return [{"id": i, "text": d, "confidenza": (m or {}).get("confidenza")} for i, d, m in zip(ids, docs, metas)]


def strong_lessons(memory_cfg: dict, projects: list[str], limit: int = 3) -> list[dict]:
    """Le lezioni confermate più volte (confidenza alta), qualunque sia il task: un errore che si
    ripresenta non deve dipendere dalla somiglianza del task per essere ricordato."""
    if not memory_cfg.get("enabled") or not memory_cfg.get("lessons", True):
        return []
    collection = _get_collection(memory_cfg["url"], LESSONS)
    if collection is None:
        return []
    try:
        found = collection.get(where={"$and": [{"progetto": {"$in": projects}},
                                               {"confidenza": {"$gte": STRONG_CONFIDENCE}}]},
                               include=["documents", "metadatas"])
    except Exception as err:  # noqa: BLE001
        log.warning("lezioni forti non lette: %s", err)
        return []
    rows = [{"id": i, "text": d, "confidenza": (m or {}).get("confidenza", 0), "visti": (m or {}).get("visti", 1)}
            for i, d, m in zip(found.get("ids", []), found.get("documents", []), found.get("metadatas") or [])]
    rows.sort(key=lambda r: (-float(r["confidenza"]), -int(r["visti"])))
    return rows[:limit]


def save_lesson(memory_cfg: dict, project: str, lesson: dict, session: str, given: list[str] | None = None,
                reinforce: bool = True) -> str | None:
    """Salva una lezione, o rafforza quella già presente se è la stessa detta con altre parole.

    Con reinforce=False una lezione già presente non viene modificata (restituisce "esistente").

    Se la lezione simile era stata data in questa sessione e l'errore si è ripetuto lo stesso,
    la sua confidenza scende invece di salire. Restituisce "nuova", "rafforzata", "smentita" o None.
    """
    given = given or []
    if not memory_cfg.get("enabled") or not memory_cfg.get("lessons", True):
        return None
    collection = _get_collection(memory_cfg["url"], LESSONS)
    if collection is None:
        return None
    text = lesson_text(lesson)
    try:
        found = collection.query(query_texts=[text], n_results=1, where={"progetto": project},
                                 include=["metadatas", "distances"])
        ids, dists = found.get("ids", [[]])[0], (found.get("distances") or [[]])[0]
        if ids and dists and dists[0] < SAME_LESSON_DISTANCE:
            if not reinforce:
                return "esistente"
            meta = dict(found["metadatas"][0][0] or {})
            denied = ids[0] in given
            step = -0.1 if denied else 0.1
            meta.update(confidenza=round(min(0.9, max(0.0, float(meta.get("confidenza", 0.5)) + step)), 2),
                        visti=int(meta.get("visti", 1)) + 1, ultima_sessione=session)
            collection.update(ids=[ids[0]], metadatas=[meta])
            return "smentita" if denied else "rafforzata"
        lesson_id = "lez-" + hashlib.sha1(f"{project}\n{text}".encode()).hexdigest()[:16]
        collection.add(ids=[lesson_id], documents=[text],
                       metadatas=[{"progetto": project, "confidenza": 0.5, "visti": 1, "ultima_sessione": session,
                                   "creata": time.strftime("%Y-%m-%d")}])
        return "nuova"
    except Exception as err:  # noqa: BLE001
        log.warning("lezione non salvata: %s", err)
        return None
