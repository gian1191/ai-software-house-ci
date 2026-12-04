"""Utilità per rilevamento lingua ed estrazione frasi in italiano."""

import re


def sembra_inglese(testo: str) -> bool:
    """Conta parole inglesi e italiane comuni (case-insensitive).

    Restituisce True se le parole inglesi sono almeno 3 e superano quelle italiane.
    """
    testo_lower = testo.lower()

    parole_inglesi = [
        "the", "and", "with", "that", "this", "user", "wants",
        "let me", "need", "should", "must", "will", "which",
        "have", "has", "but", "analyze", "looking"
    ]

    parole_italiane = [
        "il", "la", "di", "che", "per", "non", "con", "sono",
        "nel", "del", "una", "le", "gli", "è"
    ]

    count_en = 0
    for parola in parole_inglesi:
        pattern = r'\b' + re.escape(parola) + r'\b'
        count_en += len(re.findall(pattern, testo_lower))

    count_it = 0
    for parola in parole_italiane:
        pattern = r'\b' + re.escape(parola) + r'\b'
        count_it += len(re.findall(pattern, testo_lower))

    return count_en >= 3 and count_en > count_it


def frase_italiana(testo: str, fallback: str, n: int = 110) -> str:
    """Estrae la prima frase italiana pulita da markdown, troncata a n caratteri.

    Se testo è vuoto o sembra inglese, restituisce fallback.
    Rimuove #, *, backtick, collassa spazi doppi, prende la prima frase
    (fino a . ? o newline), troncando con "…" se supera n caratteri.
    """
    if not testo or sembra_inglese(testo):
        return fallback

    # Rimuovi simboli markdown
    testo_pulito = re.sub(r'[#*`]', '', testo)

    # Collassa spazi multipli (inclusi newline/tab) in singolo spazio
    testo_pulito = re.sub(r'\s+', ' ', testo_pulito).strip()

    # Prima frase fino a . ? o newline
    match = re.search(r'^[^.?\n]*[.?\n]', testo_pulito)
    if match:
        prima_frase = match.group(0).rstrip('.?\n').strip()
    else:
        prima_frase = testo_pulito.strip()

    # Tronca a n caratteri con ellissi
    if len(prima_frase) > n:
        return prima_frase[:n].rstrip() + "…"
    return prima_frase

