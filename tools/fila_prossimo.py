"""Prossimo ordine della fila da lanciare: i non approvati tornano in fila (una seconda volta) invece di restare fermi.

Uso dalla fila (al posto del ciclo che salta ogni ordine con una riga nello stato):
    python -m tools.fila_prossimo <fila.txt> <fila-stato.txt>
Stampa la riga di fila da lanciare, niente se non c'è nulla. Non chiama modelli.
Dopo la seconda bocciatura decide `fila_guardie` (salta e lo spezzatore lo divide); la pulizia automatica
toglie dalla fila gli ordini inutili (già in main).
"""
from __future__ import annotations

import sys
from pathlib import Path

from tools import esito_ripreso, fila_appesi, fila_non_partiti, fila_precedenza, ordine_da_eseguire, ordine_gia_fatto, ordine_semplice, percorso_sicuro, servizi_fila

TENTATIVI = 2


def nome_ordine(riga: str) -> str:
    """Come la fila: «a/b.txt» diventa «a-b»."""
    nome = riga.replace("/", "-")
    return nome[:-4] if nome.endswith(".txt") else nome


def prossimo(righe_fila: list[str], righe_stato: list[str], tentativi: int = TENTATIVI, gia_fatto=None, riammesso=None,
             fermo=None) -> str:
    """Prima riga attiva della fila da lanciare: mai fatta oppure finita non approvata con tentativi liberi.
    I rifacimenti («rilavora-…») passano davanti a tutto.

    `gia_fatto(riga) -> bool` (facoltativa): le righe il cui ordine chiede file già in main sono saltate.
    `riammesso(riga) -> bool` (facoltativa): ordini saltati che con la regola di adesso possono ripartire.
    `fermo(riga) -> bool` (facoltativa): ordini a cui manca ancora qualcosa sul ramo di lavoro, da non lanciare."""
    for riga in fila_precedenza.rifacimenti_prima(righe_fila):
        riga = riga.strip()
        if not riga or riga.startswith("#"):
            continue
        if gia_fatto is not None and gia_fatto(riga):
            continue
        if ordine_da_eseguire.da_eseguire(nome_ordine(riga), righe_stato, tentativi) or (riammesso and riammesso(riga)):
            if fermo is None or not fermo(riga):
                return riga
    return ""


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        return 2
    try:
        fila, stato = percorso_sicuro.dentro(argv[1]), percorso_sicuro.dentro(argv[2])
    except ValueError:
        return 1
    fila_precedenza.riordina(fila)  # i rifacimenti accodati in fondo tornano in testa
    radice = fila.parent.parent.parent  # <casa>/runs/<cartella ordini>/fila.txt
    if (radice / "start_house.py").is_file():
        fila_appesi.chiudi(stato)  # PRIMA di leggere lo stato: l'ordine interrotto si sceglie subito
    righe_fila = fila.read_text(encoding="utf-8").splitlines() if fila.is_file() else []
    if stato.is_file():
        esito_ripreso.registra(stato)  # approvati con «Rilancia»: non si rifanno
    cartella = fila.parent
    fila_non_partiti.recupera(righe_fila, stato, cartella, nome_ordine)  # PRIMA di leggere lo stato
    righe_stato = stato.read_text(encoding="utf-8").splitlines() if stato.is_file() else []

    def gia_fatto(riga: str) -> bool:
        try:
            testo = (cartella / riga).read_text(encoding="utf-8")
        except OSError:
            return False
        return ordine_gia_fatto.gia_fatto(testo, lambda p: Path(p).is_file())

    def riammesso(riga: str) -> bool:
        try:
            testo = (cartella / riga).read_text(encoding="utf-8")
        except OSError:
            return False
        return ordine_semplice.riammesso(nome_ordine(riga), testo, righe_stato)

    fermo = fila_non_partiti.guardia(cartella, radice) if (radice / "start_house.py").is_file() else None
    scelto = prossimo(righe_fila, righe_stato, gia_fatto=gia_fatto, riammesso=riammesso, fermo=fermo)
    if scelto and (radice / "start_house.py").is_file() and not servizi_fila.pronti(cartella, radice):
        scelto = ""  # niente «avviato»: la fila aspetta e riprova, senza consumare tentativi
    print(scelto)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
