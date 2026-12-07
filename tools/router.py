"""Router economico per classificare i task e scegliere la catena di modelli appropriata."""

import logging
import re
from typing import Literal

from model_gateway import call_free_model

# Come PERCORSO di tools/ordine_semplice.py, ma conta ogni nome di file, non solo quelli in tools/, tests/,
# templates/ e docs/: anche orchestrator.py, .github/…, .claude/…, skills/…, agenti/… e i nomi senza cartella.
# Con il solo PERCORSO un ordine con 6 file, di cui uno in tools/, contava 1 ed era «semplice».
# S13: la ricerca è in due passi, così non ci sono ripetizioni che si sovrappongono e un testo lungo non la rallenta.
# Prima si prende ogni tratto di caratteri da percorso; poi, in quel tratto, le cartelle e un nome con estensione nota.
_TRATTO = re.compile(r"[\w/.-]+")
_NOME_FILE = re.compile(r"[\w-]+\.(?:py|js|css|html|json|md|sh|ya?ml|toml|txt|swift|plist)\b")
CREA_SOLO_IL_FILE = re.compile(r"(?<![«\"“'])crea solo il file")

log = logging.getLogger("router")


def _percorso_nel_tratto(tratto: str) -> str | None:
    """Il nome di file all'inizio del tratto, con le sue cartelle (le più possibili), oppure None."""
    pezzi = tratto.split("/")
    cartelle = pezzi.index("") if "" in pezzi[:-1] else len(pezzi) - 1  # una cartella vuota («//») chiude le cartelle
    inizi = [0]
    for pezzo in pezzi[:cartelle]:
        inizi.append(inizi[-1] + len(pezzo) + 1)
    for inizio in reversed(inizi):
        trovato = _NOME_FILE.match(tratto, inizio)
        if trovato:
            return tratto[:trovato.end()]
    return None


def percorsi_file(testo: str) -> list[str]:
    """I nomi di file citati nel testo (anche con cartelle), nell'ordine in cui compaiono; al massimo uno per tratto."""
    trovati = (_percorso_nel_tratto(t.group()) for t in _TRATTO.finditer(testo))
    return [p for p in trovati if p]

# Parole chiave che indicano task complessi
COMPLEX_KEYWORDS = [
    "architettura", "refactoring", "migrazione", "sicurezza", "progetta",
    "più file", "piu file", "multi file", "multi-file", "sistema", "design",
    "pianifica", "analizza", "ottimizza", "performance", "scalabilit",
    "database", "api", "autenticazione", "autorizzazione", "deploy",
    "infrastruttura", "microservizi", "kubernetes", "docker", "ci/cd"
]

# Parole chiave che indicano task semplici
SIMPLE_KEYWORDS = [
    "correggi", "rinomina", "testo", "colore", "typo", "fix", "rename",
    "testo", "stringa", "messaggio", "label", "titolo", "button", "pulsante",
    "css", "stile", "margin", "padding", "font", "size", "dimensione",
    "sposta", "allinea", "centra", "nascondi", "mostra", "toggle"
]


def classify(task: str, config: dict | None = None) -> Literal["semplice", "complesso"]:
    """Classifica un task come semplice o complesso.

    Prima applica regole veloci basate su parole chiave e lunghezza.
    Se le regole non bastano, chiede a un modello piccolo e gratuito.
    """
    if not task:
        return "semplice"

    task_lower = task.lower()
    task_len = len(task)

    # Regola 0: un ordine che crea un solo file, o che cita uno o due file, è semplice anche se è lungo.
    # Senza nessun percorso valgono le regole di sotto (un testo lungo e basta resta complesso).
    # La frase conta solo se è un comando, non se è citata tra virgolette (come in «crea SOLO il file»).
    if CREA_SOLO_IL_FILE.search(task_lower) or 1 <= len(set(percorsi_file(task))) <= 2:
        log.debug("classify: un solo file o pochi percorsi -> semplice")
        return "semplice"

    # Regola 1: task molto lunghi => complesso
    if task_len > 500:
        log.debug("classify: task lungo (%d char) -> complesso", task_len)
        return "complesso"

    # Regola 2: parole chiave complesse
    for kw in COMPLEX_KEYWORDS:
        if kw in task_lower:
            log.debug("classify: keyword '%s' -> complesso", kw)
            return "complesso"

    # Regola 3: parole chiave semplici (sovrascrivono se non c'era match complesso)
    for kw in SIMPLE_KEYWORDS:
        if kw in task_lower:
            log.debug("classify: keyword '%s' -> semplice", kw)
            return "semplice"

    # Regola 4: task medio-lunghi senza keyword chiare => complesso
    if task_len > 200:
        log.debug("classify: task medio (%d char) senza keyword -> complesso", task_len)
        return "complesso"

    # Fallback: chiede a un modello piccolo
    return _classify_with_model(task, config)


def _classify_with_model(task: str, config: dict | None = None) -> Literal["semplice", "complesso"]:
    """Usa un modello piccolo per classificare il task."""
    prompt = (
        "Classifica il seguente task come 'semplice' o 'complesso'. "
        "Rispondi con una sola parola: semplice o complesso.\n\n"
        f"Task: {task}"
    )
    try:
        # Usa la catena router economica da config (default: nemotron-3.5-lightning, gemini-flash)
        router_chain = (
            config.get("models", {}).get("router", {}).get("chain")
            if config
            else None
        )
        chain = router_chain or ["nemotron-3.5-lightning", "gemini-flash"]
        response = call_free_model(
            [{"role": "user", "content": prompt}],
            chain=chain,
            max_tokens=10,
            temperature=0
        )
        answer = response.strip().lower()
        if "semplice" in answer:
            return "semplice"
        if "complesso" in answer:
            return "complesso"
        log.warning("classify: risposta inaspettata dal modello: %s", answer)
    except Exception as err:  # noqa: BLE001
        log.warning("classify: errore modello (%s), default a semplice", err)
    return "semplice"


def choose_chain(role: str, task: str, config: dict) -> list[str]:
    """Sceglie la catena di modelli in base al ruolo e alla complessità del task.

    Se config contiene models.router con cheap_chain, usa quella per i task semplici.
    Altrimenti restituisce la catena normale del ruolo (comportamento attuale).
    """
    router_cfg = config.get("models", {}).get("router")
    if not router_cfg:
        # Nessuna configurazione router: comportamento attuale
        role_cfg = config.get("roles", {}).get(role, {})
        return role_cfg.get("chain", config.get("models", {}).get("chain", []))

    cheap_chain = router_cfg.get("cheap_chain")
    if not cheap_chain:
        # Router configurato ma senza cheap_chain: comportamento attuale
        role_cfg = config.get("roles", {}).get(role, {})
        return role_cfg.get("chain", config.get("models", {}).get("chain", []))

    classification = classify(task)
    if classification == "semplice":
        log.info("choose_chain: role=%s task=simple -> cheap_chain", role)
        return cheap_chain
    else:
        log.info("choose_chain: role=%s task=complex -> normal chain", role)
        role_cfg = config.get("roles", {}).get(role, {})
        return role_cfg.get("chain", config.get("models", {}).get("chain", []))
