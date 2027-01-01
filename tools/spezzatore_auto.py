"""Giro automatico dello spezzatore, da lanciare da launchd: python -m tools.spezzatore_auto"""

from __future__ import annotations

import sys
from pathlib import Path

from tools import da_spezzare_elenco, ferma_tutto, spezzatore, spezzatore_tetto
from tools.percorsi_ordini import cartella_ordini


def giro_auto(cartella: Path | None = None, chiama=spezzatore.chiedi_a_claude) -> list[str]:
    """Spezza gli ordini bocciati entro il tetto del giorno. Esce senza fare niente se il tetto è finito."""
    cartella = cartella or cartella_ordini(Path("runs"))
    if ferma := ferma_tutto.motivo(cartella.parent):  # O45: runs/ sta sopra la cartella degli ordini
        return [ferma]
    conteggio = cartella / "spezzatore-tetto"
    posti = spezzatore_tetto.rimaste(conteggio)
    if posti == 0:
        return ["tetto di oggi raggiunto: riprovo domani"]
    stato = cartella / "fila-stato.txt"
    righe = stato.read_text(encoding="utf-8").splitlines() if stato.is_file() else []
    gia = {r.split(":", 1)[0] for r in righe if ": spezzato" in r or ": non-spezzabile" in r}
    nomi = spezzatore.con_file([n for n in da_spezzare_elenco.da_spezzare(stato) if n not in gia], cartella)
    if not nomi:
        return ["nessun ordine da spezzare"]
    esiti = spezzatore.giro(nomi, cartella, spezzatore._motivo(righe), usa_modello=True, chiama=chiama, ancora=posti)
    risultato: list[str] = []
    for nome, esito in esiti:
        risultato.append(f"{nome}: {esito}")
        if esito.startswith("spezzato"):
            spezzatore_tetto.registra(conteggio)
            with stato.open("a", encoding="utf-8") as f:
                f.write(f"{nome}: spezzato {esito}\n")
    return risultato


if __name__ == "__main__":
    print("\n".join(giro_auto()))
    sys.exit(0)
