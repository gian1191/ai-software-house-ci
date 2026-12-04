"""Modulo per estrarre informazioni reali dai moduli e dagli errori di tipo/lint."""
import ast
import re
from pathlib import Path


def nomi_pubblici(sorgente: str) -> list[str]:
    """
    Restituisce i nomi pubblici di primo livello (funzioni, classi, assegnazioni semplici)
    che non iniziano con "_", nell'ordine del file, senza duplicati.
    Se il codice ha errori di sintassi, restituisce lista vuota.
    """
    try:
        albero = ast.parse(sorgente)
    except SyntaxError:
        return []

    nomi: list[str] = []
    visti: set[str] = set()

    for nodo in albero.body:
        nome: str | None = None
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            nome = nodo.name
        elif isinstance(nodo, ast.Assign):
            # Assegnazione semplice: un solo target che è un Name
            if len(nodo.targets) == 1 and isinstance(nodo.targets[0], ast.Name):
                nome = nodo.targets[0].id

        if nome and not nome.startswith("_") and nome not in visti:
            visti.add(nome)
            nomi.append(nome)

    return nomi


def moduli_citati(feedback: str) -> list[str]:
    """
    Estrae i nomi dei moduli dagli errori mypy del tipo:
    Module "tools.cartella_ordini" has no attribute "cartella_ordini"
    Restituisce al massimo 3 moduli unici nell'ordine di comparsa.
    """
    # Anche l'analisi statica della casa: «x.y non esiste in tools/modulo.py: scrivila o usa una funzione esistente»
    pattern = r'Module "([\w.]+)" has no attribute "\w+"|non esiste in ([\w/]+)\.py: scrivila'
    trovati = [a or b.replace("/", ".") for a, b in re.findall(pattern, feedback)]
    unici: list[str] = []
    visti: set[str] = set()
    for m in trovati:
        if m not in visti:
            visti.add(m)
            unici.append(m)
            if len(unici) >= 3:
                break
    return unici


def nomi_non_definiti(feedback: str) -> list[tuple[str, str]]:
    """
    Estrae coppie (nome, file) dagli errori ruff F821 del tipo:
    F821 Undefined name `res` --> tools/workspace.py:77:12
    Restituisce al massimo 3 coppie uniche nell'ordine di comparsa.
    """
    pattern = r'F821 Undefined name `(\w+)`\s+--> ([\w/.]+\.py):'
    trovati = re.finditer(pattern, feedback)
    unici: list[tuple[str, str]] = []
    visti: set[tuple[str, str]] = set()
    for match in trovati:
        coppia = (match.group(1), match.group(2))
        if coppia not in visti:
            visti.add(coppia)
            unici.append(coppia)
            if len(unici) >= 3:
                break
    return unici


def istruzione(feedback: str, radice: Path) -> str:
    """
    Genera un'istruzione correttiva basata su moduli citati e nomi non definiti.
    """
    moduli = moduli_citati(feedback)
    non_definiti = nomi_non_definiti(feedback)

    if not moduli and not non_definiti:
        return ""

    righe: list[str] = ["Istruzione precisa per correggere:"]

    for modulo in moduli:
        percorso = radice / (modulo.replace(".", "/") + ".py")
        if percorso.exists():
            nomi = nomi_pubblici(percorso.read_text(encoding="utf-8"))
            elenco = ", ".join(nomi) if nomi else "(nessun nome pubblico)"
            righe.append(
                f'Il modulo {modulo} contiene SOLO questi nomi: {elenco}. '
                f'Non inventarne altri: usa uno di questi oppure scrivi tu la funzione mancante nel file giusto.'
            )
        else:
            # Verifica se esiste come package (cartella con __init__.py)
            percorso_package = radice / modulo.replace(".", "/") / "__init__.py"
            if not percorso_package.exists():
                righe.append(
                    f'Il file {percorso} non esiste (forse la modifica precedente è stata annullata): '
                    f'scrivilo PER INTERO con un blocco FILE / SEARCH vuoto / REPLACE con il contenuto completo.'
                )

    for nome, file in non_definiti:
        righe.append(
            f'In {file} il nome {nome} non è né importato né definito: '
            f'aggiungi l\'import giusto o definiscilo, non lasciarlo dov\'è.'
        )

    return "\n".join(righe)


PERCORSO_MODULO = re.compile(r"\b(?:tools|youtube_tool)/[\w/-]{1,100}\.py\b")


def firme_pubbliche(sorgente: str) -> list[str]:
    """Firme delle funzioni e nomi delle classi pubbliche di primo livello, es. «passo(cartella, esegui=None) -> bool»."""
    try:
        albero = ast.parse(sorgente)
    except SyntaxError:
        return []
    firme: list[str] = []
    for nodo in albero.body:
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)) and not nodo.name.startswith("_"):
            ritorno = f" -> {ast.unparse(nodo.returns)}" if nodo.returns else ""
            firme.append(f"{nodo.name}({ast.unparse(nodo.args)}){ritorno}")
        elif isinstance(nodo, ast.ClassDef) and not nodo.name.startswith("_"):
            firme.append(f"class {nodo.name}")
        elif nome := _costante_pubblica(nodo):
            firme.append(f"costante {nome}")
    return firme


def _costante_pubblica(nodo: ast.stmt) -> str | None:
    """Nome di una costante di primo livello in MAIUSCOLO (STATO_X = ...), che il modello altrimenti inventa."""
    if isinstance(nodo, ast.Assign) and len(nodo.targets) == 1 and isinstance(nodo.targets[0], ast.Name):
        nome = nodo.targets[0].id
    elif isinstance(nodo, ast.AnnAssign) and isinstance(nodo.target, ast.Name):
        nome = nodo.target.id
    else:
        return None
    return nome if nome.isupper() and not nome.startswith("_") else None


def api_citata(testo_ordine: str, radice: Path, massimo_moduli: int = 4, massimo_firme: int = 25) -> str:
    """Prima che il modello scriva: per ogni modulo esistente citato nell'ordine, le sue firme vere.

    Evita le funzioni inventate (errori «Module ... has no attribute» che oggi si vedono solo dopo mypy).
    Vuota se l'ordine non cita moduli esistenti.
    """
    righe: list[str] = []
    for citato in list(dict.fromkeys(PERCORSO_MODULO.findall(testo_ordine))):
        percorso = Path(radice) / citato
        if not percorso.is_file():
            continue
        try:
            firme = firme_pubbliche(percorso.read_text(encoding="utf-8"))[:massimo_firme]
        except OSError:
            continue
        if firme:
            righe.append(f"- {citato}: " + "; ".join(firme))
        if len(righe) >= massimo_moduli:
            break
    if not righe:
        return ""
    return ("Nomi veri dei moduli che l'ordine cita (usa SOLO questi, non inventarne altri; "
            "se serve una funzione che manca, scrivila tu nel file che stai creando):\n" + "\n".join(righe))
