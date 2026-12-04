"""Modulo per il controllo di sintassi Python.

Fornisce funzioni per verificare se un testo è sintatticamente valido
e se una modifica ha rotto un file che prima compilava.
"""
import os


def _sanitizza_nome(nome: str) -> str:
    """Restituisce solo il nome base del file, senza percorsi.
    
    Prevenzione: evita che nomi come '../../etc/passwd' o contenenti
    null byte influiscano su messaggi di errore o log.
    """
    # Rimuove eventuali null byte
    nome = nome.replace("\x00", "")
    # Prende solo l'ultimo componente del percorso
    return os.path.basename(nome) or "file.py"


def sintassi_ok(testo: str, nome: str = "file.py") -> tuple[bool, str]:
    """Verifica se il testo è Python sintatticamente corretto.
    
    Args:
        testo: Codice Python da verificare.
        nome: Nome del file (usato solo nei messaggi di errore).
    
    Returns:
        Tupla (True, "") se la sintassi è corretta.
        Tupla (False, "riga N: messaggio") se c'è un SyntaxError.
    """
    nome_sicuro = _sanitizza_nome(nome)
    try:
        compile(testo, nome_sicuro, "exec")
        return True, ""
    except SyntaxError as e:
        riga = e.lineno if e.lineno is not None else 0
        msg = e.msg if e.msg else "errore di sintassi"
        msg_lower = msg.lower()
        if "missing parenthesis" in msg_lower or "was never closed" in msg_lower:
            msg = "parentesi non chiusa"
        return False, f"riga {riga}: {msg}"


def da_ripristinare(vecchio: str, nuovo: str, nome: str = "file.py") -> bool:
    """Determina se una modifica ha rotto un file che prima compilava.
    
    Args:
        vecchio: Contenuto prima della modifica.
        nuovo: Contenuto dopo la modifica.
        nome: Nome del file (usato solo nei messaggi di errore).
    
    Returns:
        True se il vecchio compilava e il nuovo no (modifica da annullare).
        False in tutti gli altri casi (nuovo valido, entrambi rotti, vecchio già rotto).
    """
    vecchio_ok, _ = sintassi_ok(vecchio, nome)
    nuovo_ok, _ = sintassi_ok(nuovo, nome)
    return vecchio_ok and not nuovo_ok
