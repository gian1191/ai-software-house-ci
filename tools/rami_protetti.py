"""Un solo controllo prima di cancellare un ramo remoto: main, master, HEAD e sviluppo non si cancellano mai.

Vale anche se il ramo è l'origine (head) di una PR appena chiusa, e anche se il nome arriva come
«origin/sviluppo», «refs/heads/sviluppo», «heads/main» o «/main» (K57: git completa da solo «heads/main»
e cancella main). Ogni punto del codice che fa `push --delete` passa da qui, e cancella col nome intero.
"""

from __future__ import annotations

from tools.ramo_base import PROTETTI

_PREFISSI = ("refs/heads/", "refs/remotes/", "remotes/", "origin/", "heads/", "/")


def nome_semplice(ramo: str) -> str:
    """Il nome del ramo senza «refs/heads/», «heads/», «origin/», barra iniziale e simili, senza spazi.

    I prefissi si tolgono in ciclo e senza badare a maiuscole: «HEADS/Main» diventa «Main»."""
    nome = (ramo or "").strip()
    cambiato = True
    while cambiato:
        cambiato = False
        for prefisso in _PREFISSI:
            if nome.lower().startswith(prefisso):
                nome, cambiato = nome[len(prefisso):].strip(), True
    return nome


def protetto(ramo: str) -> bool:
    """Vero se il ramo non va mai cancellato (nome vuoto incluso: nel dubbio no)."""
    nome = nome_semplice(ramo)
    return not nome or nome.lower() in {p.lower() for p in PROTETTI}


def comando_cancella(ramo: str) -> list[str]:
    """Il comando per cancellare il ramo remoto, col nome intero «refs/heads/…»; ValueError se il ramo è protetto."""
    if protetto(ramo):
        raise ValueError(f"il ramo {ramo!r} è protetto: non si cancella mai")
    return ["git", "push", "origin", "--delete", f"refs/heads/{nome_semplice(ramo)}"]
