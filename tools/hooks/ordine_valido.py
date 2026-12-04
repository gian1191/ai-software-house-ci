#!/usr/bin/env python3
"""Hook PreToolUse (Write): valida gli ordini in runs/cotti-ordini prima di scriverli."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from tools.ordine_nomi_file import nomi_con_spazi


FILE_IGNORATI = ("fila.txt", "STATO.md")


def decidi(percorso, testo):
    """Valida il contenuto di un file ordine.

    Ritorna:
    - None: ordine valido o non pertinente
    - ('blocca', messaggio): manca un pezzo obbligatorio
    - ('avvisa', messaggio): manca la dichiarazione "Non modificare altri file"
    """
    if not percorso:
        return None

    # Controlla che sia un file .txt dentro runs/cotti-ordini/
    if "runs/cotti-ordini/" not in percorso or not percorso.endswith(".txt"):
        return None

    # Ignora file speciali
    nome_file = os.path.basename(percorso)
    if nome_file in FILE_IGNORATI:
        return None

    # Nomi di file con gli spazi al posto dei trattini bassi: la casa non li trova
    sbagliati = nomi_con_spazi(testo)
    if sbagliati:
        elenco = "; ".join(f"«{n}» va scritto «{n.replace(' ', '_')}»" for n in sbagliati)
        return ("blocca", f"Nei nomi dei file ci sono spazi invece dei trattini bassi: {elenco}.")

    # Controlli obbligatori
    if "PARTE TECNICA" not in testo:
        return ("blocca", "Nell'ordine manca PARTE TECNICA.")

    if "SPIEGAZIONE SEMPLICE" not in testo and "Cosa cambia e perché" not in testo:
        return ("blocca", "Nell'ordine manca la spiegazione semplice all'inizio.")

    if "Criterio di accettazione" not in testo:
        return ("blocca", "Nell'ordine manca il criterio di accettazione con il test.")

    if "tests/" not in testo:
        return ("blocca", "Nell'ordine manca il file di test (tests/...).")

    # Avviso (non blocca)
    if "Non modificare altri file" not in testo:
        return ("avvisa", "Scrivi che l'ordine non modifica altri file: una modifica sola.")

    return None


def da_evento(evento):
    percorso = comune.campo(evento, "file_path")
    testo = comune.campo(evento, "content")
    return decidi(percorso, testo)


if __name__ == "__main__":
    comune.esegui(da_evento)
