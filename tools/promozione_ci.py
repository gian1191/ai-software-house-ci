"""Prima di promuovere in main: i controlli di GitHub sul commit di sviluppo devono essere verdi.

Rosso, ancora in corso dopo l'attesa o GitHub che non risponde fermano la promozione (ordine di Titolare, 27/11):
Sonar gira dentro la CI, e senza un verde chiaro non si sa se il codice è a posto. La promozione riprova al giro dopo.
"""

from __future__ import annotations

from tools import ci_attesa, ci_verde


def motivo(commit: str, aspetta=ci_attesa.aspetta_verde) -> str | None:
    """None se si può promuovere; altrimenti il motivo in parole."""
    esito = aspetta(commit)
    if esito == ci_verde.VERDE:
        return None
    sigla = commit[:8]
    if esito == ci_verde.ROSSO:
        return f"i controlli di GitHub sono rossi su sviluppo ({sigla}): guarda le Actions"
    if esito == ci_verde.IN_CORSO:
        return f"i controlli di GitHub su sviluppo ({sigla}) non sono ancora finiti: riprovo al prossimo giro"
    return f"non so se i controlli di GitHub su sviluppo ({sigla}) sono verdi (gh o GitHub non rispondono): riprovo al prossimo giro"
