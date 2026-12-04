"""Riconosce l'esito vero di un ordine dal log: una sola riga, forma fissa, nessun testo in più."""
import re

ESITO = re.compile(
    r"^(✅ approvato dopo \d+ cicli?|⚠️ non approvato entro i cicli massimi dopo \d+ cicli|❌ [^\n]{1,80})(?: \(sessione '[A-Za-z0-9-]+'\))?$"
)


def esito_valido(riga):
    """True solo se la riga è una sola riga e ha la forma di un esito della casa."""
    riga = (riga or "").strip()
    if "\n" in riga or "finito" in riga:
        return False
    return ESITO.match(riga) is not None


def ultimo_esito(righe):
    """Dall'elenco di righe del log restituisce l'ultima riga che è un esito valido, altrimenti la stringa vuota."""
    validi = [r.strip() for r in righe if esito_valido(r)]
    return validi[-1] if validi else ""
