"""Forma del testo delle PR della casa: titolo breve in italiano, corpo con sezioni fisse, log corto."""
import re

PREFISSI = ("SPIEGAZIONE SEMPLICE:", "Ai-Software-House:", "[AI]")
SEZIONI = ("## Cosa cambia", "## Perché", "## Test")
TITOLO_MAX = 70
LOG_RIGHE = 15
LOG_CARATTERI = 800
COSA_MIN = 40
ITALIANO_MIN = 0.2
PAROLE_ITALIANE = frozenset(
    "il lo la i gli le un uno una di a da in con su per tra fra e ed o ma se che non è sono ha hanno come più "
    "del dello della dei degli delle al allo alla ai agli alle dal dallo dalla dai dagli dalle nel nello nella "
    "nei negli nelle sul sullo sulla sui sugli sulle questo questa questi queste quello quella perché quando "
    "ogni solo anche così già ora poi dopo prima senza dove mai ancora tutto tutti".split())


def titolo_pr(testo: str, massimo: int = TITOLO_MAX) -> str:
    """Titolo breve: senza prefissi e markdown, prima frase, tagliato a fine parola con «…»."""
    pulito = re.sub(r"[#*`]", "", testo or "")
    pulito = " ".join(pulito.split())
    # Prefissi anche impilati e in qualsiasi ordine («Ai-Software-House: SPIEGAZIONE SEMPLICE: ...»).
    tolto = True
    while tolto:
        tolto = False
        for prefisso in PREFISSI:
            if pulito.startswith(prefisso):
                pulito = pulito[len(prefisso):].strip()
                tolto = True
    frase = re.split(r"(?<=[.?!])\s", pulito, maxsplit=1)[0].rstrip(".")
    if not frase:
        return "Modifiche della casa"
    if len(frase) <= massimo:
        if frase.count("(") > frase.count(")"):  # parentesi rimasta aperta: si toglie da lì in poi
            frase = frase.rsplit("(", 1)[0].rstrip(" ,;:(-") or "Modifiche della casa"
        return frase
    taglio = frase[:massimo - 1]
    if " " in taglio:
        taglio = taglio.rsplit(" ", 1)[0]
    if taglio.count("(") > taglio.count(")"):
        taglio = taglio.rsplit("(", 1)[0]
    return taglio.rstrip(" ,;:(-") + "…"


def log_breve(output: str) -> str:
    """Ultime righe del log dei test, al massimo LOG_RIGHE righe e LOG_CARATTERI lettere."""
    righe = [r for r in (output or "").splitlines() if r.strip()]
    return "\n".join(righe[-LOG_RIGHE:])[-LOG_CARATTERI:]


def corpo_pr(cosa: str, perche: str, test_esito: str, log: str = "") -> str:
    """Corpo con le tre sezioni fisse; il log dei test sta in un blocco ripiegabile e corto."""
    parti = ["## Cosa cambia", "", cosa.strip() or "Non indicato.", "",
             "## Perché", "", perche.strip() or "Non indicato.", "",
             "## Test", "", test_esito.strip() or "Non eseguiti."]
    if log.strip():
        parti += ["", "<details><summary>Ultime righe del log</summary>", "", "```", log_breve(log), "```", "", "</details>"]
    return "\n".join(parti)


SCOPO_MAX = 110
_ETICHETTE_SCOPO = ("scopo", "serve a", "per")
_ETICHETTE_SPIEGAZIONE = ("spiegazione semplice",)


def _dopo_etichetta(testo: str, etichette: tuple[str, ...]) -> str:
    """Il testo dopo «ETICHETTA:» della prima riga che comincia così (maiuscole indifferenti); vuoto se non c'è.
    Niente espressione regolare: gli spazi variabili attorno ai due punti sono la causa di Sonar S8786."""
    for riga in (testo or "").splitlines():
        riga = riga.strip()
        nome, due_punti, resto = riga.partition(":")
        if due_punti and " ".join(nome.lower().split()) in etichette and resto.strip():
            return resto.strip()
    return ""


def scopo_ordine(testo: str) -> str:
    """A cosa serve il lavoro, in parole semplici, preso dall'ordine: riga «SCOPO:» (o «SERVE A:», «PER:»),
    altrimenti la «SPIEGAZIONE SEMPLICE:». Vuoto se l'ordine non lo dice (allora i titoli restano come prima)."""
    for etichette, controlla in ((_ETICHETTE_SCOPO, False), (_ETICHETTE_SPIEGAZIONE, True)):
        trovato = _dopo_etichetta(testo, etichette)
        if trovato:
            frase = re.split(r"(?<=[.?!])\s", re.sub(r"[#*`]", "", trovato).strip(), maxsplit=1)[0].rstrip(". ")
            frase = re.sub(r"^serve a\s+", "", frase, flags=re.IGNORECASE)
            if len(frase) >= 8 and (not controlla or sembra_italiano(frase)):
                return frase if len(frase) <= SCOPO_MAX else frase[:SCOPO_MAX].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return ""


def titolo_scopo(testo: str, ripiego: str) -> str:
    """Titolo che dice A COSA SERVE il lavoro («Per: leggere i dati salvati dall'app»); senza scopo, il ripiego."""
    scopo = scopo_ordine(testo)
    return f"Per: {scopo[0].lower()}{scopo[1:]}" if scopo else ripiego


COSA_RIGHE = 12
COSA_CARATTERI = 900


def cosa_breve(testo: str, ordine: str | None = None) -> str:
    """«Cosa cambia» generato dalla casa: primo pezzo del compito (poche righe), in italiano.
    Se il compito non sembra italiano (es. un ordine di traduzioni) si scrive una frase fissa in italiano."""
    righe = [re.sub(r"^\s*#+\s*", "", r).rstrip() for r in (testo or "").strip().splitlines()]  # titoli markdown: via i «#», sennò «Cosa cambia» risulta vuota
    corto = "\n".join(righe[:COSA_RIGHE]).strip()[:COSA_CARATTERI].rstrip()
    scopo = scopo_ordine(testo)
    if len(corto) >= COSA_MIN and sembra_italiano(corto):
        return f"A cosa serve: {scopo}.\n\n{corto}" if scopo else corto
    nome = (ordine or "").replace("/", " ").replace("-", " ").strip() or "della sessione"
    return f"Modifiche fatte dalla casa per l'ordine «{nome}»: il dettaglio è nei file cambiati della PR."


def testo_sezione(corpo: str, intestazione: str) -> str:
    """Testo di una sezione (fino alla successiva «## »), senza intestazione; vuoto se manca."""
    inizio = corpo.find(intestazione)
    if inizio < 0:
        return ""
    resto = corpo[inizio + len(intestazione):]
    fine = resto.find("\n## ")
    return (resto if fine < 0 else resto[:fine]).strip()


def sembra_italiano(testo: str) -> bool:
    """Vero se almeno il 20% delle parole è una parola comune italiana (una sola parola non basta)."""
    parole = re.findall(r"[a-zàèéìòù]+", (testo or "").lower())
    if len(parole) < 3:
        return False
    return sum(p in PAROLE_ITALIANE for p in parole) / len(parole) >= ITALIANO_MIN


def controlla_pr(titolo: str, corpo: str, titolo_max: int = TITOLO_MAX) -> list[str]:
    """Elenco dei difetti di forma (vuoto se la PR va bene). Il titolo con nome ordine e sessione può essere più lungo."""
    difetti = []
    if len(titolo) > titolo_max:
        difetti.append(f"titolo più lungo di {titolo_max} caratteri")
    if titolo.endswith(("(", ":", ",", "-")) or titolo.count("(") != titolo.count(")"):
        difetti.append("titolo tagliato a metà")
    if any(titolo.startswith(p) for p in PREFISSI):
        difetti.append("titolo con un prefisso non ammesso")
    difetti += [f"manca la sezione «{s[3:]}»" for s in SEZIONI if s not in corpo]
    cosa = testo_sezione(corpo, SEZIONI[0])
    if SEZIONI[0] in corpo and len(cosa) < COSA_MIN:
        difetti.append(f"«Cosa cambia» più corta di {COSA_MIN} caratteri")
    if cosa and not sembra_italiano(cosa):
        difetti.append("«Cosa cambia» non sembra scritta in italiano")
    if len(corpo.splitlines()) > 60:
        difetti.append("corpo troppo lungo (log dei test incollato per intero?)")
    return difetti


def titolo_con_ordine(ordine: str | None, testo: str, ramo: str, massimo: int = 90) -> str:
    """
    Compose PR title with order name, session, and clean title.
    - ordine: order file name without .txt (e.g. "chrome-iphone/4b-aggancio-tempi")
    - testo: PR text (same input as titolo_pr)
    - ramo: branch name (e.g. "ai-house/Ai-Software-House-20261114-071016")
    - massimo: max length for the title part only (default 90)
    
    Returns: "<nome ordine> · sessione <data-ora> · <titolo_pr(testo)>" truncated at word boundary
    Order name and session are never truncated; only the title part is.
    If ordine is empty/None, returns just titolo_pr(testo).
    If ramo has no date at the end, "sessione ..." is omitted.
    """
    if not ordine:
        return titolo_pr(testo, massimo=massimo)
    
    # Transform ordine: replace "/" and "-" with spaces
    nome_ordine = ordine.replace("/", " ").replace("-", " ").strip()
    
    # Extract session from ramo: pattern after last "-" that looks like a date-time
    sessione = None
    # ramo format: "ai-house/Ai-Software-House-20261114-071016"
    # We want the part after the last "-" that is a date-time (8 digits + 6 digits)
    parti_ramo = ramo.split("-")
    if len(parti_ramo) >= 2:
        # Check if last two parts form a date-time (YYYYMMDD-HHMMSS)
        ultima = parti_ramo[-1]
        penultima = parti_ramo[-2]
        if len(penultima) == 8 and penultima.isdigit() and len(ultima) == 6 and ultima.isdigit():
            sessione = f"{penultima}-{ultima}"
    
    # Get clean title from testo (using titolo_pr logic but without length limit for now)
    titolo_pulito = titolo_pr(testo, massimo=massimo)
    
    # Build prefix
    if sessione:
        prefisso = f"{nome_ordine} · sessione {sessione} · "
    else:
        prefisso = f"{nome_ordine} · "
    
    # Calculate available space for title part
    spazio_disponibile = massimo - len(prefisso)
    if spazio_disponibile <= 0:
        # Prefix alone exceeds massimo - return prefix + truncated title at word boundary
        # But per spec, order name and session are NEVER truncated
        # So we return prefix + "…" if there's no space
        return prefisso.rstrip(" · ") + "…"
    
    # Truncate titolo_pulito to fit in spazio_disponibile at word boundary
    if len(titolo_pulito) <= spazio_disponibile:
        return prefisso + titolo_pulito
    
    # Truncate at word boundary
    taglio = titolo_pulito[:spazio_disponibile - 1]
    if " " in taglio:
        taglio = taglio.rsplit(" ", 1)[0]
    if taglio.count("(") > taglio.count(")"):  # il taglio non deve lasciare una parentesi aperta
        taglio = taglio.rsplit("(", 1)[0]
    return prefisso + taglio.rstrip(" ,;:(-") + "…"
