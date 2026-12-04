import re
from typing import Callable


def mark_unverified(text: str, status_of: Callable[[str], int]) -> str:
    """
    Marca i link GitHub non verificati nel testo markdown.

    Args:
        text: Testo markdown contenente link.
        status_of: Funzione che riceve un URL e restituisce il codice HTTP
                   (int) oppure solleva un'eccezione.

    Returns:
        Testo con ' [non verificato]' aggiunto dopo i link GitHub
        che non restituiscono 200 o che sollevano eccezione.
        URL ripetuti vengono controllati una sola volta; tutte le occorrenze
        vengono marcate. URL già seguiti da ' [non verificato]' vengono ignorati.
    """
    # Regex per trovare URL GitHub:
    # Gruppo 1: l'URL (https://github.com/... fino a prima di spazio, ), ], o punteggiatura)
    # Gruppo 2: punteggiatura finale opzionale (.,;:)
    # Lookahead negativo per evitare URL già seguiti da ' [non verificato]'
    pattern = re.compile(
        r'(https://github\.com/[^\s\)\]\.,;:`\'"*<>|]+)([.,;:])?(?=[\s\)\]`\'"*<>|]|$)'
        r'(?!\s*\[non verificato\])'
    )

    # Memorizza per ogni URL se deve essere marcato (True) o no (False)
    checked: dict[str, bool] = {}

    def replace(match: re.Match) -> str:
        url = match.group(1)
        punct = match.group(2) or ''

        if url in checked:
            # URL già controllato: applica il marker se necessario
            if checked[url]:
                return url + ' [non verificato]' + punct
            return url + punct

        # Prima volta che vediamo questo URL
        try:
            status = status_of(url)
            should_mark = status != 200
        except Exception:
            should_mark = True

        checked[url] = should_mark

        if should_mark:
            return url + ' [non verificato]' + punct
        return url + punct

    return pattern.sub(replace, text)
