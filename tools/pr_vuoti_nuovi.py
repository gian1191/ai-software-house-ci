"""Controllo prima del modello: la PR aggiunge file NUOVI vuoti (0 byte o solo spazi)?"""

from __future__ import annotations

from tools import pr_solo_vuoti

NOMI_IGNORATI = ("__init__.py", ".gitkeep")


def _tema_valido(tema: object) -> bool:
    """Stessa regola di pr_solo_vuoti: il tema finisce negli argomenti di git, quindi si controlla prima."""
    return isinstance(tema, str) and bool(pr_solo_vuoti._TEMA_VALIDO.fullmatch(tema)) and ".." not in tema


def file_vuoti_nuovi(radice: str, tema: str) -> list[str]:
    """Nomi dei file aggiunti da ai/<tema> che sono vuoti. Nel dubbio (errore di git) lista vuota."""
    if not _tema_valido(tema):
        return []
    elenco = pr_solo_vuoti._git(radice, "diff", "--name-status", "-z", "--no-renames", f"origin/main...ai/{tema}")
    if not elenco:
        return []
    campi = elenco.decode("utf-8", "replace").split("\0")
    aggiunti = [campi[i + 1] for i in range(0, len(campi) - 1, 2) if campi[i].startswith("A")]
    vuoti = []
    for nome in aggiunti:
        if nome.rsplit("/", 1)[-1] in NOMI_IGNORATI:
            continue
        contenuto = pr_solo_vuoti._git(radice, "show", f"ai/{tema}:{nome}")
        if contenuto is not None and not contenuto.strip():
            vuoti.append(nome)
    return vuoti


def feedback(nomi: list[str]) -> str:
    """Frase per chi ha scritto la PR."""
    return "La PR aggiunge file vuoti: " + ", ".join(nomi) + " (scrivi il contenuto o togli il file)"
