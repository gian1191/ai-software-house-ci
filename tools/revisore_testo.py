"""Funzioni di testo per il Revisore: preparazione messaggi e lettura verdetto, senza chiamate ai modelli."""
import json
import re

MAX_DIFF = 24000
MAX_NOMI_TOLTI = 20

# File che un revisore non può giudicare riga per riga: generati, compressi o binari.
# Vengono tolti dal testo mandato al modello (la firma usa sempre il diff intero) e
# solo elencati per nome, così il revisore sa che sono cambiati.
FILE_RUMORE = re.compile(
    r"(^|/)(package-lock\.json|npm-shrinkwrap\.json|yarn\.lock|pnpm-lock\.yaml|poetry\.lock|"
    r"Pipfile\.lock|uv\.lock|Cargo\.lock|Gemfile\.lock|composer\.lock|go\.sum|Podfile\.lock)$"
    r"|\.min\.(js|css)$|\.map$|\.snap$|(^|/)__snapshots__/"
)
BINARIO = re.compile(r"(?m)^(Binary files .* differ|GIT binary patch)$")


def _percorso(intestazione: str) -> str:
    """Il percorso del file da una riga 'diff --git a/x b/y' (il nome nuovo, dopo b/)."""
    _, trovato, dopo = intestazione.rpartition(" b/")
    return dopo.strip() if trovato else intestazione


def filtra_diff(diff: str) -> tuple[str, list[str]]:
    """Toglie dal diff i file generati (lockfile, minificati, mappe, snapshot) e i binari.

    Returns:
        (diff_filtrato, percorsi_dei_file_tolti)
    """
    tenuti, tolti = [], []
    for pezzo in re.split(r"(?m)^(?=diff --git )", diff):
        if not pezzo.startswith("diff --git "):
            tenuti.append(pezzo)
            continue
        percorso = _percorso(pezzo.split("\n", 1)[0])
        if FILE_RUMORE.search(percorso) or BINARIO.search(pezzo):
            tolti.append(percorso)
        else:
            tenuti.append(pezzo)
    return "".join(tenuti), tolti


def taglia_diff(diff: str, massimo: int = MAX_DIFF) -> tuple[str, bool]:
    """Taglia il diff se supera 'massimo' caratteri.

    Returns:
        (diff_da_usare, troncato) dove troncato è True se il diff è stato tagliato.
    """
    if len(diff) <= massimo:
        return diff, False
    return diff[:massimo], True


def messaggi(tema: str, diff: str, controlli: str) -> list[dict]:
    """Prepara i messaggi system e user per il Revisore."""
    from orchestrator import QA_CHECKLIST

    diff_filtrato, tolti = filtra_diff(diff)
    diff_usato, troncato = taglia_diff(diff_filtrato)

    system_content = (
        "Sei il Revisore della Software House. Rileggi il cambiamento (diff) come farebbe un collega esperto. "
        "Rispondi SOLO con JSON: {\"approved\": true|false, \"feedback\": \"...\", \"issues\": []}. "
        "Il feedback è sempre in italiano semplice. Verifica anche che il cambiamento sia in linea con la richiesta originale indicata sotto e che l'esito dei controlli automatici (prove, stile, tipi, regole del progetto) sia positivo: se la richiesta non è rispettata o i controlli sono falliti, approved è false.\n\n"
        + QA_CHECKLIST
    )

    controlli_testo = controlli.strip() if controlli else "nessun problema"

    user_content = (
        f"Cambiamento '{tema}' da rivedere.\n\n"
        f"Esito dei controlli automatici:\n{controlli_testo}\n\n"
        f"Diff:\n{diff_usato}"
    )

    if tolti:
        altri = ", ..." if len(tolti) > MAX_NOMI_TOLTI else ""
        user_content += (f"\n\n(cambiati anche {len(tolti)} file generati o binari, non mostrati: "
                         f"{', '.join(tolti[:MAX_NOMI_TOLTI])}{altri}. "
                         "Se uno di questi non c'entra con la richiesta, segnalalo)")
    if troncato:
        user_content += "\n\n(diff troncato: giudica solo ciò che vedi)"

    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_content},
    ]


def leggi_verdetto(testo: str) -> dict | None:
    """Estrae il verdetto JSON dal testo e applica le regole di BLOCKING.

    Returns:
        dict con chiavi 'approvato' (bool), 'feedback' (str), 'problemi' (list), oppure None se non valido.
    """
    from orchestrator import BLOCKING

    if not testo:
        return None

    # Prova 1: JSON sull'intero testo
    data = None
    try:
        data = json.loads(testo)
    except json.JSONDecodeError:
        pass

    # Prova 2: cerca il primo oggetto JSON nel testo
    if data is None:
        match = re.search(r"\{.*\}", testo, re.S)
        if match:
            try:
                data = json.loads(match.group(0))
            except json.JSONDecodeError:
                return None

    if data is None or "approved" not in data:
        return None

    approved = bool(data.get("approved"))
    feedback = str(data.get("feedback", ""))
    issues = data.get("issues", [])
    if not isinstance(issues, list):
        issues = []

    # Regola BLOCKING: approvato è False se approved è false OPPURE
    # se tra i problemi ce n'è almeno uno con gravita in BLOCKING
    approvato = approved
    for issue in issues:
        if isinstance(issue, dict):
            gravita = str(issue.get("gravita", "")).upper()
            if gravita in BLOCKING:
                approvato = False
                break

    return {
        "approvato": approvato,
        "feedback": feedback,
        "problemi": issues,
    }
