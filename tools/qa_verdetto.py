"""Il verdetto del QA deve arrivare in JSON: se i modelli gratuiti rispondono in prosa si riprova una volta."""
import json
import re

from tools import workspace

BLOCKING = ("CRITICO", "ALTO")
SEVERITY_RE = re.compile(r"(?m)^\W*(CRITICO|ALTO|MEDIO|BASSO)\b")
# Risposta legittima "non c'è niente da cambiare": non va rimandata indietro come formato sbagliato.
# Vale solo se la frase apre una riga: citata di passaggio in un testo non basta.
NO_CHANGE_RE = re.compile(r"^\W*nessuna modifica\b", re.I | re.M)
APPROVED_RE = re.compile(r'"approved"\s*:\s*(true|false)', re.I)

PROMEMORIA = (
    "\n\nLa tua risposta precedente non conteneva il verdetto in JSON. Rispondi ORA solo con una riga JSON, "
    'senza ragionamenti prima: {"approved": true|false, "feedback": "breve", "issues": []}.'
)


BLOCCO_JSON_RE = re.compile(r"\A```(?:json)?[ \t]*\n(.*)\n```\Z", re.S)


def json_intero(testo: str | None) -> dict | None:
    """L'oggetto JSON se la risposta è tutta e solo quello (al più dentro un unico blocco ```json), altrimenti None.

    Un JSON in mezzo alla prosa non conta (K06): il testo intorno potrebbe venire dal lavoro rivisto.
    """
    pulito = (testo or "").strip()
    if blocco := BLOCCO_JSON_RE.match(pulito):
        pulito = blocco.group(1).strip()
    try:
        data = json.loads(pulito)
    except (json.JSONDecodeError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def ha_verdetto(testo: str) -> bool:
    """Vero se nel testo c'è il campo approved con true o false."""
    return bool(APPROVED_RE.search(testo or ""))


def extract_list(text: str) -> list:
    """Primo array JSON nel testo (anche dentro ```json), oppure lista vuota."""
    decoder = json.JSONDecoder()
    for i, char in enumerate(text or ""):
        if char == "[":
            try:
                data, _ = decoder.raw_decode(text, i)
            except json.JSONDecodeError:
                continue
            if isinstance(data, list):
                return data
    return []


def extract_json(text: str, accept=lambda d: True) -> dict:
    """Primo oggetto JSON nel testo che soddisfa `accept`, anche dentro ```json o in mezzo a prosa."""
    try:
        data = json.loads(text)
        if isinstance(data, dict) and accept(data):
            return data
    except (json.JSONDecodeError, TypeError):
        pass
    decoder = json.JSONDecoder()
    for i, char in enumerate(text or ""):
        if char != "{":
            continue
        try:
            data, _ = decoder.raw_decode(text, i)
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and accept(data):
            return data
    return {}


TRUNCATED_APPROVED_RE = re.compile(r'"approved"\s*:\s*(true|false)', re.I)
TRUNCATED_FEEDBACK_RE = re.compile(r'"feedback"\s*:\s*"(.*)', re.S)


def truncated_verdict(text: str) -> dict:
    """Verdetto di un JSON tagliato a metà dal limite di token: serve il campo approved, il resto è feedback.

    Senza questo un QA che approvava ma si fermava a metà frase passava per bocciato e il Product
    Manager chiedeva di incollargli il resto del testo.
    """
    found = TRUNCATED_APPROVED_RE.search(text or "")
    if not found:
        return {}
    feedback = TRUNCATED_FEEDBACK_RE.search(text)
    return {"approved": found.group(1).lower() == "true",
            "feedback": feedback.group(1).rstrip(' "}`\n') if feedback else ""}


def parse_verdict(text: str, severities: bool = False) -> dict:
    """Verdetto del QA. Con `severities` (checklist attiva) una bocciatura senza nessun problema
    CRITICO o ALTO diventa un'approvazione con note; se il QA non indica gravità vale il suo verdetto."""
    data = extract_json(text, lambda d: "approved" in d)
    if not data:
        data = truncated_verdict(text)
    approved = data.get("approved")
    if isinstance(approved, str):
        approved = approved.strip().lower() in ("true", "sì", "si", "yes")
    verdict = {"approved": approved is True, "feedback": str(data.get("feedback") or text.strip())}
    if not severities:
        return verdict
    issues = [i for i in data.get("issues") or [] if isinstance(i, dict)]
    found = [str(i.get("gravita") or i.get("gravità") or i.get("severity") or "").strip().upper() for i in issues]
    found += SEVERITY_RE.findall(verdict["feedback"])  # type: ignore[call-overload]
    notes = [f"{str(i.get('gravita') or i.get('gravità') or i.get('severity') or '').upper()}: "
             f"{i.get('problema') or i.get('problem') or ''}".strip(": ") for i in issues]
    verdict["notes"] = "\n".join(f"- {n}" for n in notes if n)
    verdict["downgraded"] = False
    if not verdict["approved"] and found and not any(g in BLOCKING for g in found):
        verdict.update(approved=True, downgraded=True)
        verdict["notes"] = verdict["notes"] or verdict["feedback"]
    return verdict


def declares_no_change(reply: str) -> bool:
    """True se la risposta dichiara che non c'è nulla da cambiare (e non è un COMMAND:/tool call)."""
    return not workspace.wrong_format(reply) and bool(NO_CHANGE_RE.search(reply or ""))


def missing_evidence(verdict_text: str, seen: str) -> list[str] | None:
    """Prove citate dal QA che non compaiono in nessuna schermata vista; None se non ne ha citate.

    Evita che un modello approvi descrivendo una schermata che non ha mai raggiunto.
    """
    data = extract_json(verdict_text, lambda d: "approved" in d)
    evidence = [e for e in data.get("evidence") or [] if isinstance(e, str) and e.strip()]
    if not evidence:
        return None
    norm = lambda t: " ".join(t.casefold().split())  # noqa: E731
    corpus = norm(seen)
    return [e for e in evidence if norm(e) not in corpus]
