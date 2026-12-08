"""Regola di unione (ordine B33): un lavoro bocciato dal Revisore della sua sessione non entra senza il sì
di Titolare, e un lavoro vuoto non entra mai. Solo libreria standard: uguale su Mac e su Linux.

Uso: python -m tools.unione_giudizio <numero PR> <ramo>   (esce 0 = si può unire, 1 = no; stampa il motivo)
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from tools.percorsi_ordini import cartella_ordini
from tools.ramo_base import riferimento

PREFISSO_CASA = "ai-house/"
_RAMO_VALIDO = re.compile(r"^[A-Za-z0-9/_-]+$")
_TEMA_RICHIESTA = re.compile(r"^pr-(\d{1,9})$")
# «approvato» conta solo con il segno ✅ subito prima e a parola intera: «non approvato» non vale mai.
_APPROVATO = re.compile(r"✅\s*approvat[oa]\b")
_NON_APPROVATO = re.compile(r"\bnon\s+approvat[oa]\b|⚠️|❌|\btroppi passaggi\b")
_INTERROTTA = re.compile(r"⛔|\binterrott[ao]\b")
# Commenti per tipo di file: «#» è un titolo nei .md, quindi lì non conta come commento.
_COMMENTI = {
    (".py", ".sh", ".yml", ".yaml", ".toml", ".cfg", ".ini", ".txt"): ("#",),
    (".js", ".mjs", ".ts", ".css", ".java", ".c", ".h", ".go", ".swift", ".kt"): ("//", "/*", "*"),
    (".html", ".md", ".xml", ".svg"): ("<!--",),
}
FRASE_NO = {
    "non approvato": "il Revisore della sessione aveva detto no",
    "interrotta": "la sessione si è interrotta prima del giudizio",
    "senza esito": "nel registro non c'è un esito della sessione",
}


def _esito_da_testo(testo: str) -> str:
    if _INTERROTTA.search(testo):
        return "interrotta"
    if _NON_APPROVATO.search(testo):
        return "non approvato"
    if _APPROVATO.search(testo):
        return "approvato"
    return "senza esito"


def esito_sessione(ramo: str, righe_stato) -> str:
    """«approvato», «non approvato», «interrotta» o «senza esito» per la sessione del ramo ai-house/<sessione>.
    Vale l'ultima riga «finito … (sessione '<sessione>')» del registro fila-stato.txt."""
    if not ramo.startswith(PREFISSO_CASA):
        return "senza esito"
    sessione = ramo[len(PREFISSO_CASA):]
    cerca = re.compile(r"^[^:]+: finito (?P<resto>.*)sessione '" + re.escape(sessione) + r"'\)")
    esito = "senza esito"
    for riga in righe_stato:
        trovata = cerca.match(riga.strip())
        if trovata:
            esito = _esito_da_testo(trovata["resto"])
    return esito


def _commento(nome: str, riga: str) -> bool:
    for estensioni, segni in _COMMENTI.items():
        if nome.endswith(estensioni):
            return riga.startswith(segni)
    return False


def _file_del_diff(diff: str) -> list[dict]:
    """Divide il diff unificato per file: nome, se è nuovo, righe tolte, aggiunte e già presenti."""
    files: list[dict] = []
    corrente = None
    for riga in diff.splitlines():
        if riga.startswith("diff --git "):
            corrente = {"nome": riga.rsplit(" b/", 1)[-1], "nuovo": False, "altro": False,
                        "aggiunte": [], "tolte": 0, "presenti": [], "pezzi": 0}
            files.append(corrente)
        elif corrente is None:
            continue
        elif riga.startswith("new file mode"):
            corrente["nuovo"] = True
        elif riga.startswith(("deleted file mode", "Binary files", "rename from", "old mode")):
            corrente["altro"] = True
        elif riga.startswith(("--- ", "+++ ")):
            continue
        elif riga.startswith("@@"):
            corrente["pezzi"] += 1
        elif riga.startswith("+"):
            corrente["aggiunte"].append(riga[1:])
        elif riga.startswith("-"):
            corrente["tolte"] += 1
        elif riga.startswith(" "):
            corrente["presenti"].append(riga[1:])
    return files


def _righe_vere(file: dict) -> list[str]:
    """Righe aggiunte che portano qualcosa: non vuote, non commenti, non doppie di un'altra riga del file."""
    tutte = file["presenti"] + file["aggiunte"]
    vere = []
    for riga in file["aggiunte"]:
        pulita = riga.strip()
        if not pulita or _commento(file["nome"], pulita):
            continue
        if tutte.count(riga) > 1:
            continue
        vere.append(riga)
    return vere


def lavoro_vuoto(diff: str) -> str | None:
    """Il motivo se il diff aggiunge solo file di zero righe, righe doppie, righe vuote o commenti; altrimenti None."""
    files = _file_del_diff(diff or "")
    if not files:
        return "il lavoro non cambia nessun file"
    motivi = set()
    for file in files:
        if file["altro"] or file["tolte"]:
            return None
        if not file["aggiunte"]:
            if file["nuovo"] or not file["pezzi"]:
                motivi.add(f"file di zero righe ({file['nome']})")
                continue
        if _righe_vere(file):
            return None
        if any(r.strip() and not _commento(file["nome"], r.strip()) for r in file["aggiunte"]):
            motivi.add(f"solo righe doppie, già presenti nello stesso file ({file['nome']})")
        elif file["aggiunte"]:
            motivi.add(f"solo righe vuote e commenti ({file['nome']})")
    return "; ".join(sorted(motivi)) or None


def si_presente(numero: int, righe_permesse) -> bool:
    """True se c'è una riga «SI-TITOLARE pr-<numero>» (le righe con # davanti non contano)."""
    for riga in righe_permesse:
        parole = riga.split()
        if len(parole) >= 2 and parole[0] == "SI-TITOLARE" and parole[1] == f"pr-{int(numero)}":
            return True
    return False


def permessa(numero: int, ramo: str, righe_stato, diff: str, si_di_titolare) -> tuple[bool, str]:
    """(si può unire?, motivo). Il sì di Titolare (righe di unioni-permesse.txt) vale solo per l'esito
    della sessione, mai per un lavoro vuoto."""
    vuoto = lavoro_vuoto(diff)
    if vuoto:
        return False, f"non unito: lavoro vuoto, {vuoto} (PR {numero})"
    if not ramo.startswith(PREFISSO_CASA):
        return True, "permessa: ramo fuori dalla casa, nessun giudizio di sessione da leggere"
    esito = esito_sessione(ramo, righe_stato)
    if esito == "approvato":
        return True, "permessa: il Revisore della sessione aveva detto sì"
    if si_presente(numero, si_di_titolare):
        return True, f"permessa con il sì di Titolare (esito della sessione: {esito})"
    return False, (f"non unito: {FRASE_NO[esito]} (PR {numero}, esito: {esito}). "
                   f"Per unirlo lo stesso scrivi «SI-TITOLARE pr-{numero}» in unioni-permesse.txt")


def _ultimo_commit(radice: str, tema: str) -> str:
    risposta = subprocess.run(["git", "-C", radice, "log", "-1", "--format=%s", f"ai/{tema}", "--"],
                              capture_output=True, text=True, check=False)
    return risposta.stdout.strip() if risposta.returncode == 0 else ""


def giudizio_richiesta(radice: str, tema: str, diff: str) -> tuple[bool, str] | None:
    """Per il Revisore: None se il tema non è una richiesta «pr-<N>»; altrimenti (si può unire?, motivo).
    Numero e ramo vengono dall'ultimo commit di ai/<tema>, «Unione PR <N> (<ramo>)» (allinea-pr.sh)."""
    trovato = _TEMA_RICHIESTA.match(tema or "")
    if not trovato:
        return None
    numero = int(trovato[1])
    unione = re.match(rf"^Unione PR {numero} \((?P<ramo>[A-Za-z0-9/_-]+)\)$", _ultimo_commit(radice, tema))
    if not unione:
        return False, f"non unito: nell'ultimo commit non trovo «Unione PR {numero} (<ramo>)» (PR {numero})"
    ordini = cartella_ordini(Path(radice) / "runs")
    return permessa(numero, unione["ramo"], _leggi(ordini / "fila-stato.txt"), diff,
                    _leggi(ordini / "unioni-permesse.txt"))


def _leggi(percorso: Path) -> list[str]:
    try:
        return percorso.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []


def main(argomenti: list[str], cartella: str = ".") -> int:
    if len(argomenti) != 2 or not argomenti[0].isdigit() or not _RAMO_VALIDO.match(argomenti[1]):
        print("uso: python -m tools.unione_giudizio <numero PR> <ramo>")
        return 1
    numero, ramo = int(argomenti[0]), argomenti[1]
    ordini = cartella_ordini(Path(cartella) / "runs")
    risposta = subprocess.run(["git", "diff", "--no-color", "--no-ext-diff", "-U1000000",
                               f"{riferimento()}...origin/{ramo}"],
                              cwd=cartella, capture_output=True, text=True, check=False)
    if risposta.returncode != 0:
        print(f"non unito: non riesco a leggere il lavoro del ramo {ramo} (PR {numero})")
        return 1
    ok, motivo = permessa(numero, ramo, _leggi(ordini / "fila-stato.txt"), risposta.stdout,
                          _leggi(ordini / "unioni-permesse.txt"))
    print(motivo)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
