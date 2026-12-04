"""Testo da dare al revisore forte per spezzare un ordine fallito in ordini piccoli."""

from __future__ import annotations

REGOLE = (
    "Spezza l'ordine in 2-4 ordini piccoli, in sequenza.\n"
    "Ogni ordine: UN solo compito, SOLO file nuovi (tools/<nome>.py e tests/test_<nome>.py), con il codice completo nel testo.\n"
    "Ogni ordine comincia con «SPIEGAZIONE SEMPLICE:» in italiano, poi «PARTE TECNICA:», poi i blocchi «FILE NUOVO: percorso» con il codice.\n"
    "Chiudi ogni ordine con «Criterio di accettazione: `python -m unittest tests.test_<nome>` passa.»\n"
    "Nessun file esistente viene modificato. Rispondi SOLO con un elenco JSON di oggetti {\"nome\": \"...\", \"testo\": \"...\"}."
)


def costruisci(nome_ordine: str, testo_ordine: str, motivo: str, massimo: int = 6000) -> str:
    """Il prompt completo. Il testo dell'ordine e il motivo sono tagliati a `massimo` caratteri."""
    return (
        f"Ordine fallito: {nome_ordine}\n\n"
        f"TESTO DELL'ORDINE:\n{testo_ordine[:massimo]}\n\n"
        f"MOTIVO DELLA BOCCIATURA:\n{motivo[:massimo]}\n\n"
        f"{REGOLE}"
    )
