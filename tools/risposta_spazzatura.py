"""Riconosce le risposte senza senso di un modello (lettere di scritture che nessuno ha usato)."""
import unicodedata

SCRITTURE = ("CJK", "HIRAGANA", "KATAKANA", "HANGUL", "ARABIC", "DEVANAGARI", "THAI", "HEBREW")


def _ha_scrittura_estranea(testo: str) -> bool:
    return any(c.isalpha() and unicodedata.name(c, "").startswith(SCRITTURE) for c in testo)


def e_spazzatura(risposta: str, messaggi: list) -> bool:
    """Vero se la risposta ha U+FFFD o lettere di una scrittura assente dai messaggi inviati."""
    if "\ufffd" in risposta:
        return True
    if not _ha_scrittura_estranea(risposta):
        return False
    testi = [m.get("content") for m in messaggi if isinstance(m, dict)]
    return not any(isinstance(t, str) and _ha_scrittura_estranea(t) for t in testi)
