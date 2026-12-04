"""Modulo per decidere se un ramo con PR chiusa non unita debba essere cancellato.

Contiene la regola di decisione pura: un ramo con prefisso "ai-house/" o "ai/",
che ha una PR chiusa senza unione da almeno ORE_ATTESA ore, nessuna PR aperta
sul ramo, nessuna sessione viva e nessun ordine in coda che lo cita, viene
segnalato per cancellazione. Non esegue alcuna operazione di cancellazione.
"""

from __future__ import annotations

from tools import ramo_base

ORE_ATTESA = 2


def decidi_pr_chiusa(
    ramo: str,
    pr_chiusa_non_unita: bool,
    ore_da_chiusura: float,
    pr_aperta_sul_ramo: bool,
    sessione_viva: bool,
    ordine_in_fila: bool,
) -> bool:
    """Decide se un ramo con PR chiusa non unita deve essere cancellato.

    Args:
        ramo: Nome del ramo Git (es. "ai-house/feature-x").
        pr_chiusa_non_unita: True se esiste una PR chiusa SENZA unione per questo ramo.
        ore_da_chiusura: Ore trascorse dalla chiusura della PR.
        pr_aperta_sul_ramo: True se esiste una PR APERTA sullo stesso ramo.
        sessione_viva: True se c'è una sessione di lavoro attiva sul ramo.
        ordine_in_fila: True se c'è un ordine in coda che cita questo ramo.

    Returns:
        True se il ramo soddisfa TUTTI i criteri per la cancellazione, False altrimenti.
    """
    # 1. Prefisso riconosciuto
    if not (ramo.startswith("ai-house/") or ramo.startswith("ai/")):
        return False

    # 2. Rami protetti
    if ramo in ramo_base.PROTETTI:
        return False

    # 3. PR chiusa non unita
    if not pr_chiusa_non_unita:
        return False

    # 4. Tempo di attesa rispettato
    if ore_da_chiusura < ORE_ATTESA:
        return False

    # 5. Nessuna PR aperta sul ramo
    if pr_aperta_sul_ramo:
        return False

    # 6. Nessuna sessione viva
    if sessione_viva:
        return False

    # 7. Nessun ordine in fila
    if ordine_in_fila:
        return False

    return True
