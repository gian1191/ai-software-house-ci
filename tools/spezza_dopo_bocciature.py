"""Modulo per decidere se un ordine va spezzato dopo troppe bocciature.

Un ordine che finisce 'non approvato' due volte NON si rilavora e NON si rilancia;
va spezzato in ordini più piccoli (uno per file nuovo, ciascuno con la sua prova).

Eccezione: ordini con prefisso 'rilavora-pr-' vanno spezzati già alla prima bocciatura,
perché rilavorare una PR rifiutata non converge.
"""

import re
from typing import List

CICLI_MOLTI = 14  # una bocciatura dopo tanti cicli e' gia' prova che l'ordine e' troppo grande


def _conta_bocciature(nome: str, righe_stato: List[str]) -> int:
    """Conta quante righe 'finito ... non approvato' ci sono per l'ordine esatto.

    Il match è su prefisso 'nome:' (due punti incluso) per non confondere
    nomi simili come 'rilavora-pr-30' vs 'rilavora-pr-300'.
    """
    prefisso = f"{nome}:"
    count = 0
    for riga in righe_stato:
        if riga.startswith(prefisso) and "finito" in riga and "non approvat" in riga:
            count += 1
    return count


def _bocciata_dopo_molti_cicli(nome: str, righe_stato: List[str]) -> bool:
    """True se una riga 'finito ... non approvato ... dopo N cicli' dell'ordine ha N >= CICLI_MOLTI."""
    prefisso = f"{nome}:"
    for riga in righe_stato:
        if riga.startswith(prefisso) and "finito" in riga and "non approvato" in riga:
            m = re.search(r"dopo (\d+) cicli", riga)
            if m and int(m.group(1)) >= CICLI_MOLTI:
                return True
    return False


def _ultima_riga_approvata(nome: str, righe_stato: List[str]) -> bool:
    """Verifica se l'ultima riga per questo ordine è approvata (✅)."""
    prefisso = f"{nome}:"
    for riga in reversed(righe_stato):
        if riga.startswith(prefisso):
            return "✅" in riga or ("approvata" in riga and "non approvata" not in riga)
    return False


def _is_rilavora_pr(nome: str) -> bool:
    """Verifica se il nome inizia con 'rilavora-pr-'."""
    return nome.startswith("rilavora-pr-")


def da_spezzare(nome: str, righe_stato: List[str], bocciature_max: int = 2) -> bool:
    """Restituisce True se l'ordine ha almeno 'bocciature_max' bocciature ('non approvato').

    Args:
        nome: nome esatto dell'ordine (es. 'ordine-123' o 'rilavora-pr-300')
        righe_stato: lista di righe dal file fila-stato.txt
        bocciature_max: soglia di bocciature oltre cui spezzare (default 2)

    Returns:
        True se ci sono almeno 'bocciature_max' righe 'finito ... non approvato'
        per quell'ordine esatto (prefix match su 'nome:').
    """
    return _conta_bocciature(nome, righe_stato) >= bocciature_max


def azione(nome: str, righe_stato: List[str]) -> str:
    """Decide l'azione per l'ordine: 'esegui' o 'spezza'.

    Regole:
    - Nessuna riga per l'ordine -> 'esegui'
    - Una sola bocciatura -> 'esegui' (salvo rilavora-pr-* e bocciature dopo 15 cicli o più)
    - Due o più bocciature -> 'spezza'
    - Due bocciature ma ultima riga è ✅ (approvata) -> 'esegui'
    - rilavora-pr-N con una bocciatura -> 'spezza' (già alla prima)
    - Nomi simili non si confondono (match esatto su 'nome:')
    """
    # Nessuna riga per questo ordine
    prefisso = f"{nome}:"
    righe_ordine = [r for r in righe_stato if r.startswith(prefisso)]
    if not righe_ordine:
        return "esegui"

    # Se l'ultima riga è approvata, si può rieseguire
    if _ultima_riga_approvata(nome, righe_stato):
        return "esegui"

    bocciature = _conta_bocciature(nome, righe_stato)

    # Ordini rilavora-pr-*: spezza già alla prima bocciatura
    if _is_rilavora_pr(nome):
        return "spezza" if bocciature >= 1 else "esegui"

    # Una bocciatura dopo molti cicli (es. 15): spezza subito
    if _bocciata_dopo_molti_cicli(nome, righe_stato):
        return "spezza"

    # Ordini normali: spezza solo da 2 bocciature in su
    if bocciature >= 2:
        return "spezza"

    return "esegui"


if __name__ == "__main__":
    # Test veloci manuali
    righe = [
        "ordine-1: finito 2026-11-15 10:00:00 ⚠️ non approvato",
        "ordine-1: finito 2026-11-15 11:00:00 ⚠️ non approvato",
        "ordine-2: finito 2026-11-15 12:00:00 ✅ approvata",
    ]
    print("da_spezzare(ordine-1):", da_spezzare("ordine-1", righe))
    print("azione(ordine-1):", azione("ordine-1", righe))
    print("azione(ordine-2):", azione("ordine-2", righe))
    print("azione(nuovo):", azione("nuovo", righe))
    print("azione(rilavora-pr-300) con 1 bocciatura:", azione("rilavora-pr-300", [
        "rilavora-pr-300: finito 2026-11-15 10:00:00 ⚠️ non approvato"
    ]))
