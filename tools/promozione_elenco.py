"""Elenco di ciò che una promozione porta in main: i numeri delle PR unite in sviluppo dopo la promozione precedente.

Serve a dare un nome comprensibile al giro di GitHub Actions, al commit di promozione e alla PR sviluppo→main.
Se una modifica non ha numero di PR (commit diretto) si scrive il suo titolo. Se non si riesce a capire, non si scrive niente.
"""

from __future__ import annotations

import re
import subprocess

PREFISSO = "Promozione da sviluppo"
MAX_TITOLO = 90  # oltre, il titolo si accorcia e l'elenco intero resta nel corpo
_NUMERO_PR = re.compile(r"\(#(\d+)\)\s*$")
_SOLO_NUMERO = re.compile(r"#\d+")
_ULTIMA = re.compile(r"^" + PREFISSO + r" ([0-9a-f]{7,40})")


def _git(args: list[str], cwd: str | None = None, esegui=subprocess.run) -> str | None:
    r = esegui(["git", *args], capture_output=True, text=True, cwd=cwd)
    return r.stdout if r.returncode == 0 else None


def modifiche(sviluppo: str = "origin/sviluppo", main: str = "origin/main", cwd: str | None = None,
              esegui=subprocess.run) -> list[str]:
    """Titoli dei commit di sviluppo dopo l'ultima promozione (dal più nuovo), senza promozioni e unioni di main."""
    titoli = _git(["log", main, "--format=%s", "-n", "50"], cwd, esegui)
    if titoli is None:
        return []
    ultima = next((m.group(1) for t in titoli.splitlines() if (m := _ULTIMA.match(t))), None)
    if ultima is None:
        return []
    righe = _git(["log", f"{ultima}..{sviluppo}", "--format=%s"], cwd, esegui)
    if righe is None:
        return []
    return [r for r in righe.splitlines() if r and not r.startswith(PREFISSO) and not r.startswith("Unisce main")]


def sigle(titoli: list[str]) -> list[str]:
    """Numeri di PR ('#623') se il titolo ne ha uno, altrimenti il titolo stesso; senza doppioni."""
    visti: list[str] = []
    for t in titoli:
        m = _NUMERO_PR.search(t)
        voce = f"#{m.group(1)}" if m else t
        if voce not in visti:
            visti.append(voce)
    return visti


def riassunto(titoli: list[str]) -> str:
    """Una riga breve, es. 'PR 623, 622' (con i titoli dei commit diretti senza PR); vuota se non c'è niente."""
    voci = sigle(titoli)
    numeri = [v[1:] for v in voci if _SOLO_NUMERO.fullmatch(v)]
    altre = [v for v in voci if not _SOLO_NUMERO.fullmatch(v)]
    testo = "; ".join(([f"PR {', '.join(numeri)}"] if numeri else []) + altre)
    if len(testo) > MAX_TITOLO:
        testo = testo[: MAX_TITOLO - 1].rstrip(" ,;") + "…"
    return testo


def _elenco(titoli: list[str]) -> str:
    return "Contiene:\n" + "\n".join(f"- {t}" for t in titoli)


def messaggio_commit(corto: str, titoli: list[str]) -> str:
    """Messaggio del commit di promozione: la prima riga resta «Promozione da sviluppo <hash>», con l'elenco accanto."""
    riga = f"{PREFISSO} {corto}"
    if (r := riassunto(titoli)):
        riga += f": {r}"
    return riga + (f"\n\n{_elenco(titoli)}\n" if titoli else "")


def titolo_pr(titoli: list[str]) -> str:
    base = "Promozione sviluppo → main"
    r = riassunto(titoli)
    return f"{base}: {r}" if r else f"{base} (controllo Sonar)"


def corpo_pr(titoli: list[str], corpo_base: str) -> str:
    return f"{corpo_base}\n\n{_elenco(titoli)}" if titoli else corpo_base
