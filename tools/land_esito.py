"""Un land rifiutato si può ritentare? No, se a rifiutarlo è un controllo che darà sempre lo stesso risultato.

Uso (da allinea-pr.sh): <ultime righe del land> | python -m tools.land_esito
Esce con 0 e stampa il motivo se il rifiuto è certo (si rimette subito in coda il lavoro), con 1 se conviene
ritentare (rete, Sonar muto, ramo che si è mosso).
"""
from __future__ import annotations

import sys

CERTI = (
    "righe nuove o cambiate non coperte",
    "non hanno nessun test che li nomina",
    "non ha nessun test che li nomina",
    "Controlli di qualità NON superati",
    "Questa modifica rischia di rompere",
    "Copertura non Python NON superata",
    "Copertura shell NON superata",
    "prove di regola fallite",
    "la documentazione non è aggiornata",
)


def certo(testo: str) -> str | None:
    """La riga che dice perché il rifiuto si ripeterebbe uguale, o None."""
    return next((riga.strip() for riga in testo.splitlines() if any(segno in riga for segno in CERTI)), None)


def main() -> int:
    trovato = certo(sys.stdin.read())
    if trovato is None:
        return 1
    print(trovato[:300])
    return 0


if __name__ == "__main__":
    sys.exit(main())
