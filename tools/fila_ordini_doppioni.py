'Doppioni nella fila: ordini in coda con lo stesso inizio di un ordine già approvato. Solo lettura.'

from __future__ import annotations

from tools import fila_casa

CARATTERI = 200


def in_coda(riga: str, stato: dict[str, str]) -> bool:
    'Vero se la riga è un ordine vero, non commentato e mai partito.'
    if not riga or riga.startswith('#') or 'IN ATTESA' in riga:
        return False
    nome = fila_casa.nome_ordine(riga)
    return nome not in stato or fila_casa.mai_provato(stato[nome])


def approvato(valore: str) -> bool:
    'Vero se l esito dice che l ordine è finito ed è stato approvato.'
    return valore.startswith('finito') and '✅ approvato' in valore


def doppioni(righe_fila: list[str], stato: dict[str, str], testi: dict[str, str],
             finiti: dict[str, str]) -> list[tuple[str, str]]:
    '(riga, motivo). `testi`: riga in fila -> testo. `finiti`: nome ordine finito -> testo.'
    approvati: dict[str, str] = {}
    for nome, testo in finiti.items():
        inizio = testo.strip()[:CARATTERI]
        if inizio and approvato(stato.get(nome, '')):
            approvati[inizio] = nome
    trovati: list[tuple[str, str]] = []
    for grezza in righe_fila:
        riga = grezza.strip()
        if not in_coda(riga, stato):
            continue
        if fila_casa.nome_ordine(riga).startswith('rilavora-'):
            continue
        gemello = approvati.get(testi.get(riga, '').strip()[:CARATTERI])
        if gemello:
            trovati.append((riga, f'doppione di {gemello}, già approvato'))
    return trovati
