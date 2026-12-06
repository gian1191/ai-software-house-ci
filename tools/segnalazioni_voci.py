"""Una segnalazione di Sonar e il confronto tra due elenchi di segnalazioni."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Voce:
    regola: str
    file: str
    messaggio: str
    riga: int = 0

    def chiave(self) -> tuple[str, str, str]:
        """Senza la riga: aggiungendo codice sopra, la stessa segnalazione si sposta."""
        return self.regola, self.file, self.messaggio

    def testo(self) -> str:
        return f"{self.regola} in {self.file} riga {self.riga}: {self.messaggio}"


def da_sonar(dati: dict, campo_regola: str) -> Voce:
    file = str(dati["component"]).partition(":")[2]
    return Voce(str(dati[campo_regola]), file, str(dati["message"]), int(dati.get("line") or 0))


def aggiunte(candidata: list[Voce], base: list[Voce]) -> list[Voce]:
    """Le voci della candidata che la base non ha già (contate: due uguali valgono due)."""
    avanzo = Counter(v.chiave() for v in base)
    nuove = []
    for voce in candidata:
        if avanzo[voce.chiave()]:
            avanzo[voce.chiave()] -= 1
        else:
            nuove.append(voce)
    return nuove
