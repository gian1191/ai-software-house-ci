import hashlib
import hmac
import json
import os
from pathlib import Path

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


def firma(chiave: bytes, tema: str, commit: str, impronta_diff: str) -> str:
    """Calcola la firma HMAC-SHA256 di una revisione.
    
    Il messaggio firmato è: "tema\ncommit\nimpronta_diff"
    
    Args:
        chiave: La chiave segreta (32 byte).
        tema: Il tema della revisione.
        commit: L'hash del commit.
        impronta_diff: L'impronta SHA-256 del diff.
    
    Returns:
        La firma HMAC-SHA256 in formato esadecimale (64 caratteri).
    """
    messaggio = f"{tema}\n{commit}\n{impronta_diff}".encode("utf-8")
    return hmac.new(chiave, messaggio, hashlib.sha256).hexdigest()


def scrivi(radice: str, tema: str, commit: str, impronta_diff: str, esito: dict, chiave: bytes) -> Path:
    """Scrive il file di revisione firmato.
    
    Crea la cartella Path(radice)/CARTELLA se non esiste.
    Scrive un file JSON <tema>.json con campi: tema, commit, impronta, esito, firma.
    
    Args:
        radice: Percorso radice del progetto.
        tema: Il tema della revisione.
        commit: L'hash del commit.
        impronta_diff: L'impronta SHA-256 del diff.
        esito: Dizionario con l'esito della revisione (es. {"approvato": True}).
        chiave: La chiave segreta per firmare.
    
    Returns:
        Il percorso del file creato.
    """
    cartella = Path(radice) / CARTELLA
    cartella.mkdir(parents=True, exist_ok=True)
    
    firma_valore = firma(chiave, tema, commit, impronta_diff)
    
    dati = {
        "tema": tema,
        "commit": commit,
        "impronta": impronta_diff,
        "esito": esito,
        "firma": firma_valore,
    }
    
    percorso_file = cartella / f"{tema}.json"
    percorso_file.write_text(json.dumps(dati, ensure_ascii=False, indent=2), encoding="utf-8")
    
    return percorso_file


def verifica(radice: str, tema: str, commit: str, impronta_diff: str, chiave: bytes | None) -> tuple[bool, str]:
    """Verifica la validità di una revisione firmata.
    
    Controlli in ordine:
    1. chiave è None -> "manca la chiave del Revisore"
    2. file non esiste -> "manca la revisione del Revisore per '{tema}': lancia python -m tools.revisore {tema}"
    3. JSON non leggibile o non dizionario -> "il file della revisione è rotto"
    4. firma non coincide -> "la firma non coincide: il file è stato manomesso"
    5. commit o impronta cambiati -> "il codice è cambiato dopo la revisione: rilancia il Revisore"
    6. esito.approvato non True -> "il Revisore ha bocciato: correggi e rilancia"
    
    Args:
        radice: Percorso radice del progetto.
        tema: Il tema della revisione.
        commit: L'hash del commit attuale.
        impronta_diff: L'impronta SHA-256 del diff attuale.
        chiave: La chiave segreta del Revisore (o None).
    
    Returns:
        Tupla (bool, str): (True, "") se valido, altrimenti (False, motivo).
    """
    # 1. Chiave mancante
    if chiave is None:
        return (False, "manca la chiave del Revisore")
    
    # 2. File non esiste
    percorso_file = Path(radice) / CARTELLA / f"{tema}.json"
    if not percorso_file.exists():
        return (False, f"manca la revisione del Revisore per '{tema}': lancia python -m tools.revisore {tema}")
    
    # 3. JSON non leggibile o non dizionario
    try:
        contenuto = percorso_file.read_text(encoding="utf-8")
        dati = json.loads(contenuto)
        if not isinstance(dati, dict):
            return (False, "il file della revisione è rotto")
    except (json.JSONDecodeError, OSError):
        return (False, "il file della revisione è rotto")
    
    # 4. Verifica firma (usando i valori SCRITTI NEL FILE)
    tema_file = dati.get("tema", "")
    commit_file = dati.get("commit", "")
    impronta_file = dati.get("impronta", "")
    firma_file = str(dati.get("firma", ""))
    
    firma_attesa = firma(chiave, tema_file, commit_file, impronta_file)
    
    if not hmac.compare_digest(firma_attesa, firma_file):
        return (False, "la firma non coincide: il file è stato manomesso")
    
    # 5. Verifica commit e impronta (usando i valori PASSATI ALLA FUNZIONE)
    if dati.get("commit") != commit or dati.get("impronta") != impronta_diff:
        return (False, "il codice è cambiato dopo la revisione: rilancia il Revisore")
    
    # 6. Verifica esito approvato
    if dati.get("esito", {}).get("approvato") is not True:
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
