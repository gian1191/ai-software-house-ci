"""Gestione degli ordini appesi nella fila: chiude quelli rimasti 'avviato' senza 'finito'
quando la casa non è più in esecuzione (es. riavvio del Mac)."""
import subprocess
from datetime import datetime
from pathlib import Path


def casa_viva() -> bool:
    """
    True se c'è un processo che contiene 'start_house.py --project'.
    Se pgrep non si può eseguire (OSError) ritorna True, così nel dubbio non tocca nulla.
    """
    try:
        return subprocess.run(
            ["pgrep", "-f", "start_house.py --project"],
            capture_output=True
        ).returncode == 0
    except OSError:
        return True


def riga_di_chiusura(righe_stato: list[str], adesso: datetime) -> str:
    """
    Guarda SOLO l'ultima riga del file che contiene ': avviato '.
    Se lo stesso nome (testo prima del primo ':') non ha righe dopo quella,
    ritorna "<nome>: finito <AAAA-MM-GG HH:MM:SS> ❌ Interrotta: la casa si è fermata a metà, si rilancia".
    Altrimenti ritorna "". Gli «avviato» più vecchi non si toccano.
    """
    # Trova l'ultimo indice con ': avviato '
    idx_avviato = -1
    nome_ordine = None
    for i, riga in enumerate(righe_stato):
        if ": avviato " in riga:
            idx_avviato = i
            # Nome = testo prima del primo ':'
            nome_ordine = riga.split(":", 1)[0].strip()

    if idx_avviato == -1 or nome_ordine is None:
        return ""

    # Verifica se ci sono righe DOPO quell'avviato per lo stesso nome
    for riga in righe_stato[idx_avviato + 1:]:
        if riga.startswith(nome_ordine + ":"):
            # C'è una riga successiva per questo ordine (es. 'finito')
            return ""

    # Nessuna riga successiva: genera riga di chiusura
    timestamp = adesso.strftime("%Y-%m-%d %H:%M:%S")
    return f"{nome_ordine}: finito {timestamp} ❌ Interrotta: la casa si è fermata a metà, si rilancia"


def chiudi(stato: Path, viva=casa_viva, adesso: datetime | None = None) -> str:
    """
    Se il file non c'è o viva() è vero ritorna "";
    altrimenti, se riga_di_chiusura non è vuota, la aggiunge in fondo al file (con a capo) e la ritorna.
    """
    if not stato.is_file() or viva():
        return ""

    righe = stato.read_text(encoding="utf-8").splitlines()
    riga = riga_di_chiusura(righe, adesso or datetime.now())
    if riga:
        # Aggiunge in fondo al file con newline
        testo = stato.read_text(encoding="utf-8")
        with stato.open("a", encoding="utf-8") as f:
            f.write(("\n" if testo and not testo.endswith("\n") else "") + riga + "\n")
    return riga
