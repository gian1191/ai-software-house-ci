"""Controlli prima dei controlli lunghi, per i modelli gratuiti che riscrivono i file.

Caso 235441: il modello aggiungeva codice in fondo al file di test invece di sostituirlo. Risultato:
classe definita due volte, `import shutil` sparito, e ogni ciclo rompeva un controllo diverso
(mypy, poi ruff, poi mypy) senza mai scendere. Qui ci sono cinque difese generiche, senza modelli:

1. doppioni e import mancanti in un file Python (`problemi_testo`);
2. gli errori devono scendere da un ciclo all'altro (`non_scende`);
3. un file di test nuovo non può crescere oltre MAX_RIGHE_TEST (`troppo_lungo`);
4. una riscrittura intera non deve perdere gli import del file vecchio (`import_persi`);
5. una prova «0 test eseguiti» non vale come verde (`nessun_test`).
"""
import ast
import re
import sys

MAX_RIGHE_TEST = 300
PERCORSO_PY = re.compile(r"(?<![\w./-])([\w./-]{1,200}\.py)\b")
CODICE_RUFF = re.compile(r"[A-Z]{1,3}\d{3,4}\s")


def _albero(testo: str) -> ast.Module | None:
    try:
        return ast.parse(testo)
    except (SyntaxError, ValueError):
        return None  # la sintassi la controlla già l'analisi statica


def _nomi_definiti(corpo: list[ast.stmt]) -> list[str]:
    # con un decoratore (@property/.setter, @overload) lo stesso nome può comparire più volte
    return [n.name for n in corpo if isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and not n.decorator_list]


def _doppi(nomi: list[str]) -> list[str]:
    return sorted({n for n in nomi if nomi.count(n) > 1})


def nomi_alto_livello(testo: str) -> set[str]:
    """Classi e funzioni definite al livello più alto del file."""
    albero = _albero(testo)
    return set(_nomi_definiti(albero.body)) if albero else set()


def doppioni(testo: str) -> list[str]:
    """Classi/funzioni definite due volte nello stesso file, e metodi doppi nella stessa classe."""
    albero = _albero(testo)
    if not albero:
        return []
    righe = [f"«{n}» è definito più volte nel file" for n in _doppi(_nomi_definiti(albero.body))]
    for nodo in albero.body:
        if isinstance(nodo, ast.ClassDef):
            righe += [f"«{n}» è definito più volte nella classe {nodo.name}" for n in _doppi(_nomi_definiti(nodo.body))]
    return righe


def _legati(albero: ast.Module) -> set[str]:
    legati: set[str] = set()
    for n in ast.walk(albero):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            legati |= {(a.asname or a.name).split(".")[0] for a in n.names}
        elif isinstance(n, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            legati.add(n.name)
        elif isinstance(n, ast.arg):
            legati.add(n.arg)
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            legati.add(n.id)
        elif isinstance(n, ast.ExceptHandler) and n.name:
            legati.add(n.name)
    return legati


def import_mancanti(testo: str) -> list[str]:
    """Moduli della libreria standard usati (es. `shutil.which`) ma mai importati."""
    albero = _albero(testo)
    if not albero:
        return []
    legati = _legati(albero)
    usati = {n.id for n in ast.walk(albero) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
    return sorted(n for n in usati - legati if n in sys.stdlib_module_names and not n.startswith("_"))


def import_alto_livello(testo: str) -> set[str]:
    albero = _albero(testo)
    if not albero:
        return set()
    nomi: set[str] = set()
    for n in ast.walk(albero):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            nomi |= {(a.asname or a.name).split(".")[0] for a in n.names}
    return nomi


def definizioni_perse(vecchio: str, nuovo: str) -> list[str]:
    """Funzioni e classi di primo livello presenti nel file vecchio e sparite dal nuovo (riscrittura che cancella)."""
    if not _albero(vecchio) or not _albero(nuovo):
        return []
    return sorted(nomi_alto_livello(vecchio) - nomi_alto_livello(nuovo))


def messaggio_perse(percorso: str, perse: list[str]) -> str:
    """Rifiuto di una riscrittura che ha tolto codice che l'ordine non chiedeva di togliere."""
    return (f"in {percorso} la riscrittura ha cancellato {', '.join(perse)}: il file è stato rimesso com'era. "
            "Cambia solo ciò che l'ordine chiede e tieni tutto il resto identico (meglio un blocco FUNZIONE o ANCORA).")


def import_persi(vecchio: str, nuovo: str) -> list[str]:
    """Import presenti nel file vecchio, spariti dal nuovo, ma ancora usati nel nuovo."""
    albero = _albero(nuovo)
    if not albero:
        return []
    usati = {n.id for n in ast.walk(albero) if isinstance(n, ast.Name)}
    return sorted((import_alto_livello(vecchio) - import_alto_livello(nuovo)) & usati)


def troppo_lungo(percorso: str, testo: str, massimo: int = MAX_RIGHE_TEST) -> str:
    """Un file di test oltre `massimo` righe va diviso: i modelli gratuiti lì si perdono."""
    nome = percorso.rsplit("/", 1)[-1]
    righe = len(testo.splitlines())
    if nome.startswith("test") and righe > massimo:
        return f"{percorso} ha {righe} righe (massimo {massimo} per un file di test): dividilo in file più piccoli"
    return ""


def senza_prove(percorso: str, testo: str) -> str:
    nome = percorso.rsplit("/", 1)[-1]
    if nome.startswith("test") and nome.endswith(".py") and "def test" not in testo:
        return f"{percorso} non contiene nessuna funzione test_…: i test non verrebbero eseguiti"
    return ""


def problemi_testo(percorso: str, testo: str, nuovo: bool = True) -> list[str]:
    """Tutti i problemi di un file Python (vuota se è pulito). Lunghezza e prove contano solo per i file nuovi."""
    if not percorso.endswith(".py"):
        return []
    righe = [f"{percorso}: {r}" for r in doppioni(testo)]
    righe += [f"{percorso}: usa «{m}» ma manca `import {m}`" for m in import_mancanti(testo)]
    if nuovo:
        righe += [r for r in (troppo_lungo(percorso, testo), senza_prove(percorso, testo)) if r]
    return righe


def feedback(problemi: list[str]) -> str:
    if not problemi:
        return ""
    return ("Controllo del file prima dei test: il file scritto ha difetti che i controlli lunghi segnalerebbero a uno a uno:\n"
            + "\n".join(f"- {p}" for p in problemi)
            + "\nRiscrivi PER INTERO il file (un solo blocco FILE / SEARCH vuoto / REPLACE): " + ISTRUZIONE_RISCRITTURA)


ISTRUZIONE_RISCRITTURA = (
    "parti dal codice attuale mostrato; ogni classe e funzione compare UNA sola volta; non aggiungere in fondo "
    "una seconda copia; tieni tutti gli import che il codice usa (controlla in testa al file prima di rispondere).")


def istruzione_riscrittura(vecchio: str, file: str) -> str:
    """Istruzione per riscrivere un file intero giusto, con l'elenco degli import da conservare."""
    imp = sorted(import_alto_livello(vecchio))
    nomi = sorted(nomi_alto_livello(vecchio))
    testo = f"Riscrittura intera di {file}: " + ISTRUZIONE_RISCRITTURA
    if imp:
        testo += "\nImport che esistono ora e che devi tenere se li usi: " + ", ".join(imp) + "."
    if nomi:
        testo += "\nClassi/funzioni già nel file (ognuna UNA volta): " + ", ".join(nomi) + "."
    return testo


def conta_errori(testo: str) -> int:
    """Quanti errori ci sono nel feedback di un ciclo (almeno 1 se c'è del testo)."""
    righe = testo.splitlines()
    n = sum(1 for r in righe if ": error:" in r or r.startswith(("FAIL: ", "ERROR: ")) or CODICE_RUFF.match(r))
    return n or (1 if testo.strip() else 0)


def non_scende(conteggi: list[int], cicli: int = 2) -> bool:
    """Vero se negli ultimi `cicli` passi gli errori non sono mai diminuiti."""
    if len(conteggi) < cicli + 1:
        return False
    ultimi = conteggi[-(cicli + 1):]
    return all(ultimi[i + 1] >= ultimi[i] for i in range(cicli))


def file_citati(feedback_testo: str) -> list[str]:
    """Percorsi .py citati dagli errori, senza doppioni e senza il Python del venv."""
    visti: list[str] = []
    for p in PERCORSO_PY.findall(feedback_testo):
        if p not in visti and not p.startswith(("/", ".venv")) and "site-packages" not in p:
            visti.append(p)
    return visti[:3]


def nessun_test(output: str) -> bool:
    """Vero se l'output dice che non è girato nessun test (un verde finto)."""
    return bool(re.search(r"NO TESTS RAN|Ran 0 tests|collected 0 items", output or ""))


def e_ripartenza(corrente: str, pezzo: str) -> bool:
    """Un blocco «da aggiungere in coda» che ridefinisce nomi già presenti è una riscrittura da capo, non un seguito."""
    return bool(nomi_alto_livello(pezzo) & nomi_alto_livello(corrente))
