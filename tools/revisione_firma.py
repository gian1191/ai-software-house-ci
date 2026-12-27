from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
from pathlib import Path

from tools import percorso_sicuro

CARTELLA = "runs/revisioni"
CHIAVE_PREDEFINITA = "~/.config/ai-house/revisore.key"


def percorso_chiave() -> Path:
    """Restituisce il percorso della chiave segreta.
    
    Usa la variabile d'ambiente REVISORE_CHIAVE se impostata,
    altrimenti il percorso predefinito ~/.config/ai-house/revisore.key.
    Il percorso viene espanso (tilde -> home directory).
    """
    valore = os.environ.get("REVISORE_CHIAVE", CHIAVE_PREDEFINITA)
    return Path(valore).expanduser()


def leggi_chiave(crea: bool = False) -> bytes | None:
    """Legge la chiave segreta dal file.
    
    Args:
        crea: Se True e il file non esiste, genera una nuova chiave casuale
              di 32 byte, la salva con permessi 0o600 e la restituisce.
    
    Returns:
        I byte della chiave, o None se il file non esiste e crea=False.
    """
    percorso = percorso_chiave()
    
    if percorso.exists():
        return percorso.read_bytes()
    
    if not crea:
        return None
    
    # Crea la directory se non esiste
    percorso.parent.mkdir(parents=True, exist_ok=True)
    
    # Genera 32 byte casuali
    chiave = os.urandom(32)
    
    # Scrive la chiave
    percorso.write_bytes(chiave)
    
    # Imposta permessi 0o600 (solo lettura/scrittura per il proprietario)
    os.chmod(percorso, 0o600)
    
    return chiave


def impronta(testo_diff: str) -> str:
    """Calcola l'impronta SHA-256 di un testo diff.
    
    Args:
        testo_diff: Il testo su cui calcolare l'hash.
    
    Returns:
        L'hash SHA-256 in formato esadecimale (64 caratteri).
    """
    return hashlib.sha256(testo_diff.encode("utf-8")).hexdigest()


VERSIONE = 2
ROTTO = "il file della revisione è rotto"


_TEMA_BUONO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def _file_del_tema(radice: str, tema: str) -> Path | None:
    """Il file <tema>.json dentro Path(radice)/CARTELLA, oppure None se il tema non è un nome semplice.

    Il tema arriva da chi lancia il comando: con «/», «..» o caratteri strani potrebbe far leggere o scrivere
    un file fuori dalla cartella delle revisioni (Sonar pythonsecurity:S2083). Si accetta solo un nome semplice
    e si ricontrolla che il file stia davvero dentro la cartella.
    """
    if not isinstance(tema, str) or not _TEMA_BUONO.fullmatch(tema) or os.path.basename(tema) != tema:
        return None
    cartella = os.path.realpath(os.path.join(radice, CARTELLA))
    percorso = os.path.realpath(os.path.join(cartella, os.path.basename(tema) + ".json"))
    if os.path.dirname(percorso) != cartella:
        return None
    return Path(percorso)


def _forma_fissa(esito: dict) -> str:
    """L'esito come testo sempre uguale (chiavi in ordine, niente spazi): è questo che si firma."""
    return json.dumps(esito, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def firma(chiave: bytes, tema: str, commit: str, impronta_diff: str, esito: dict) -> str:
    """Calcola la firma HMAC-SHA256 di una revisione.

    Il messaggio firmato è: "tema\ncommit\nimpronta_diff\n<esito in forma fissa>".
    Il verdetto sta dentro la firma: cambiare `approvato` (o qualunque altro campo dell'esito) la rompe.

    Returns:
        La firma HMAC-SHA256 in formato esadecimale (64 caratteri).
    """
    messaggio = f"{tema}\n{commit}\n{impronta_diff}\n{_forma_fissa(esito)}".encode("utf-8")
    return hmac.new(chiave, messaggio, hashlib.sha256).hexdigest()


def scrivi(radice: str, tema: str, commit: str, impronta_diff: str, esito: dict, chiave: bytes) -> Path:
    """Scrive il file di revisione firmato.

    Crea la cartella Path(radice)/CARTELLA se non esiste e scrive <tema>.json con
    versione, tema, commit, impronta, esito e firma (che copre anche l'esito).

    Returns:
        Il percorso del file creato.
    """
    percorso_file = _file_del_tema(radice, tema)
    if percorso_file is None:
        raise ValueError(f"tema non valido per una revisione: {tema!r}")
    percorso_file.parent.mkdir(parents=True, exist_ok=True)

    dati = {
        "versione": VERSIONE,
        "tema": tema,
        "commit": commit,
        "impronta": impronta_diff,
        "esito": esito,
        "firma": firma(chiave, tema, commit, impronta_diff, esito),
    }

    percorso_file.write_text(json.dumps(dati, ensure_ascii=False, indent=2), encoding="utf-8")

    return percorso_file


def _leggi(radice: str, percorso_file: Path) -> dict | None:
    """I dati del file se hanno la forma giusta (testi dove servono testi, esito dizionario), altrimenti None.

    Si apre solo un file che sta davvero dentro la cartella delle revisioni: si guarda il percorso vero, proprio qui
    dove il file si apre (S28). Un file fuori vale come rotto."""
    try:
        file = percorso_sicuro.dentro(percorso_file, os.path.join(radice, CARTELLA))
        dati = json.loads(file.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    if not isinstance(dati, dict) or not isinstance(dati.get("esito"), dict):
        return None
    if not all(isinstance(dati.get(campo), str) for campo in ("tema", "commit", "impronta", "firma")):
        return None
    return dati


def verifica(radice: str, tema: str, commit: str, impronta_diff: str, chiave: bytes | None) -> tuple[bool, str]:
    """Verifica la validità di una revisione firmata. Non solleva mai eccezioni: nel dubbio dice no.

    Il guardiano del land (tools/hooks/comune.py `esegui`) lascia passare se qualcosa cade, quindi qui ogni
    errore (carattere spezzato, file annidato troppo a fondo, ...) diventa «il file della revisione è rotto».
    """
    try:
        return _verifica(radice, tema, commit, impronta_diff, chiave)
    except Exception:  # fallisce chiuso: un foglio fatto apposta per far cadere la verifica non passa
        return (False, ROTTO)


def _verifica(radice: str, tema: str, commit: str, impronta_diff: str, chiave: bytes | None) -> tuple[bool, str]:
    """I controlli di `verifica`, che può sollevare eccezioni su un file fatto apposta.

    Controlli in ordine:
    1. chiave è None -> "manca la chiave del Revisore"
    2. file non esiste -> "manca la revisione del Revisore per '{tema}': lancia python -m tools.revisore {tema}"
    3. JSON non leggibile, non dizionario, esito non dizionario -> "il file della revisione è rotto"
    4. versione assente o diversa da 2 -> "revisione fatta con la firma vecchia: rilancia il Revisore"
    5. firma (su tema, commit, impronta ed esito) non coincide -> "la firma non coincide: il file è stato manomesso"
    6. tema del file diverso da quello chiesto -> rifiutata
    7. commit o impronta cambiati -> "il codice è cambiato dopo la revisione: rilancia il Revisore"
    8. esito.approvato non è True -> "il Revisore ha bocciato: correggi e rilancia"

    Returns:
        Tupla (bool, str): (True, "") se valido, altrimenti (False, motivo).
    """
    if chiave is None:
        return (False, "manca la chiave del Revisore")

    percorso_file = _file_del_tema(radice, tema)
    if percorso_file is None:
        return (False, f"tema non valido per una revisione: {tema!r}")
    if not percorso_file.exists():
        return (False, f"manca la revisione del Revisore per '{tema}': lancia python -m tools.revisore {tema}")

    dati = _leggi(radice, percorso_file)
    if dati is None:
        return (False, ROTTO)

    if dati.get("versione") != VERSIONE:
        return (False, "revisione fatta con la firma vecchia: rilancia il Revisore")

    # La firma si ricalcola con i valori SCRITTI NEL FILE, verdetto compreso.
    firma_attesa = firma(chiave, dati["tema"], dati["commit"], dati["impronta"], dati["esito"])
    if not hmac.compare_digest(firma_attesa.encode("utf-8"), dati["firma"].encode("utf-8")):
        return (False, "la firma non coincide: il file è stato manomesso")

    if dati["tema"] != tema:
        return (False, f"la revisione nel file è per '{dati['tema']}', non per '{tema}': rilancia il Revisore")

    if dati["commit"] != commit or dati["impronta"] != impronta_diff:
        return (False, "il codice è cambiato dopo la revisione: rilancia il Revisore")

    if dati["esito"].get("approvato") is not True:
        return (False, "il Revisore ha bocciato: correggi e rilancia")

    return (True, "")


def temi_validi(radice: str, calcola_impronta, chiave: bytes | None) -> set[str]:
    """Restituisce l'insieme dei temi che hanno una revisione ancora valida.

    Per ogni file *.json in Path(radice)/CARTELLA, prende tema = nome senza .json.
    Chiama calcola_impronta(tema), che deve restituire (commit, impronta).
    Se calcola_impronta solleva un'eccezione, il tema viene saltato.
    Inserisce il tema nell'insieme solo se verifica(...)[0] è True.
    """
    cartella = Path(radice) / CARTELLA
    if not cartella.exists():
        return set()

    validi: set[str] = set()
    for percorso_file in cartella.glob("*.json"):
        tema = percorso_file.stem
        try:
            commit, impronta_diff = calcola_impronta(tema)
        except Exception:
            continue
        ok, _ = verifica(radice, tema, commit, impronta_diff, chiave)
        if ok:
            validi.add(tema)

    return validi
