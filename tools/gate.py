"""Funzioni di gate per decisioni automatiche nel flusso QA."""
import re


def chiede_test(task: str) -> bool:
    """
    Restituisce True se il task chiede esplicitamente di scrivere test.

    Rileva frasi imperative come "scrivi test", "aggiungi test", "crea test", ecc.
    Ignora frasi come "i test esistenti passano", "senza test", "test passano".
    """
    if not task:
        return False

    task_lower = task.lower()

    # Verbi imperativi che indicano azione di scrittura/creazione
    action_verbs = [
        "scrivi", "scrivere", "scrivete",
        "aggiungi", "aggiungere", "aggiungete",
        "crea", "creare", "create",
        "fai", "fare", "fate",
        "implementa", "implementare", "implementate",
        "prepara", "preparare", "preparate",
        "genera", "generare", "generate",
        "produci", "produrre", "producete",
    ]

    # Pattern negativi: frasi che contengono "test" ma NON chiedono di scriverne
    # Questi hanno la precedenza sui verbi d'azione
    negative_patterns = [
        r"test\s+esistent",
        r"test\s+passan",
        r"test\s+verdi",
        r"test\s+passati",
        r"senza\s+test",
        r"no\s+test",
        r"test\s+gi[àa]",
        r"test\s+attuali",
        r"test\s+correnti",
        r"test\s+funzionan",
        r"test\s+ok\b",
        r"test\s+superati",
        r"tutt[ie]\s+test",
        r"test\s+suite",
        r"test\s+coverage",
        r"copertura\s+test",
    ]

    # Prima controlla i pattern negativi (esclusioni)
    for pattern in negative_patterns:
        if re.search(pattern, task_lower):
            return False

    # Poi cerca verbi d'azione vicini a "test" (con parole opzionali in mezzo)
    # Pattern: verbo_azione ... test
    for verb in action_verbs:
        # Cerca il verbo seguito da "test" entro ~5 parole
        pattern = rf"{re.escape(verb)}\b(.{{0,30}})?\btest\b"
        if re.search(pattern, task_lower):
            return True

    # Pattern inglese comuni
    english_patterns = [
        r"write\s+(?:unit\s+)?tests?",
        r"add\s+(?:unit\s+)?tests?",
        r"create\s+(?:unit\s+)?tests?",
        r"implement\s+(?:unit\s+)?tests?",
        r"unit\s+tests?",
        r"integration\s+tests?",
    ]
    for pattern in english_patterns:
        if re.search(pattern, task_lower):
            return True

    return False
