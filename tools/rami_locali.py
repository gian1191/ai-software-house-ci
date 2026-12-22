"""Rami locali ai/<tema> della casa con lavoro pronto da pubblicare nel ramo base (sola lettura)."""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from tools.ramo_base import riferimento
from tools.ramo_in_main import contenuto_in_main


def _git(cwd, *argomenti) -> tuple[int, str]:
    r = subprocess.run(
        ["git", *argomenti], cwd=str(cwd), capture_output=True, text=True, timeout=60, check=False
    )
    return r.returncode, r.stdout.strip()


# G26: la stessa regola di `tema_ok` in tools/session_sync.sh. Un nome che comincia con «-» (ai/--help)
# il Revisore lo leggerebbe come un'istruzione invece che come il nome del lavoro.
TEMA_VALIDO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
# G63: il titolo che la casa dà al suo unico salvataggio quando prepara work/pr-<N> da un suo ramo ai-house/…
UNIONE_CASA = re.compile(r"Unione PR (\d+) \((ai-house/[\w./-]+)\)", re.ASCII)


def tema_da_ramo(ramo: str) -> str:
    """'ai/pr-207' -> 'pr-207'; un nome non valido (ai/--help) o un altro ramo (main, ai-house/...) -> ''."""
    if not ramo.startswith("ai/"):
        return ""
    tema = ramo[3:]
    return tema if TEMA_VALIDO.fullmatch(tema) else ""


def _rami_ai(radice) -> dict[str, str]:
    """Ogni ramo locale ai/<nome>, con il suo nome vero -> il suo tema, oppure '' se va messo da parte.

    G26b: il nome si legge nella forma lunga (refs/heads/ai/x). Quella corta serve solo da confronto: git la scrive
    diversa («heads/ai/x», o tutta intera) quando «ai/x» indica anche altro, per esempio un'etichetta con lo stesso
    nome. Allora il ramo resta da parte: i comandi di dopo potrebbero guardare l'etichetta al posto del lavoro.
    """
    _, uscita = _git(radice, "for-each-ref", "--format=%(refname)%09%(refname:short)", "refs/heads/ai/")
    rami = {}
    for riga in filter(None, uscita.split("\n")):  # non splitlines: spezzerebbe i nomi con un a capo speciale
        lungo, *corto = riga.split("\t")
        ramo = lungo.removeprefix("refs/heads/")  # solo dalla lunga: con due doppioni anche la corta è per intero
        concordi = corto in ([ramo], [])  # git dà sempre le due forme; una sola la dà il git finto delle prove
        rami[ramo] = tema_da_ramo(ramo) if concordi else ""
    return rami


def non_validi(radice) -> list[str]:
    """Rami locali ai/<nome> da mettere da parte (G26, G26b): non vanno né al Revisore né a land."""
    return [ramo[3:] for ramo, tema in _rami_ai(Path(radice)).items() if not tema]


def della_casa(radice, tema: str, base: str) -> bool:
    """G63: vero solo se ai/<tema> è un lavoro preparato dalla casa; nel dubbio è falso.

    Il segno non è il nome del ramo, che può scegliere chiunque: è un salvataggio solo sopra la base, «Unione PR <N>
    (ai-house/…)» su ai/pr-<N>, che contiene esattamente quel ramo della casa preso da origin. Un titolo copiato con un
    altro contenuto, o un salvataggio aggiunto dopo, non bastano.
    """
    rc, uscita = _git(radice, "log", "--format=%P%x09%T%x09%s", f"{base}..refs/heads/ai/{tema}")
    salvataggi = uscita.splitlines()
    if rc != 0 or len(salvataggi) != 1 or salvataggi[0].count("\t") < 2:  # meno di due: salvataggio senza titolo
        return False
    genitore, albero, titolo = salvataggi[0].split("\t", 2)
    segno = UNIONE_CASA.fullmatch(titolo)
    if not segno or tema != f"pr-{segno[1]}":
        return False
    rc, atteso = _git(radice, "merge-tree", "--write-tree", genitore, f"refs/remotes/origin/{segno[2]}")
    return rc == 0 and atteso == albero


def _pronto(r: dict) -> bool:
    """Lavoro in più, cartella esistente, nessuna modifica non salvata, nessun conflitto."""
    return bool(r.get("tema") and r.get("commit", 0) > 0 and r.get("cartella")
                and not r.get("modifiche", 0) and not r.get("conflitto"))


def pubblicabili(rami: list[dict]) -> list[str]:
    """Temi pronti e della casa (G63): solo questi vanno al Revisore e a land."""
    return [r["tema"] for r in rami if _pronto(r) and r.get("casa")]


def lasciati(rami: list[dict]) -> list[str]:
    """Temi pronti ma non della casa (G63): entrano solo con una richiesta, il giro non li tocca."""
    return [r["tema"] for r in rami if _pronto(r) and not r.get("casa")]


def elenco(radice) -> list[dict]:
    """Descrive ogni ramo locale ai/<tema>: commit da pubblicare, modifiche, conflitto, cartella, se è della casa."""
    radice = Path(radice)
    base = riferimento()  # il ramo dove land pubblica oggi (origin/sviluppo), non origin/main fisso
    rami = []
    for ramo, tema in _rami_ai(radice).items():
        if not tema:
            continue
        _, cherry = _git(radice, "cherry", base, ramo)
        commit = sum(1 for riga in cherry.splitlines() if riga.startswith("+"))
        if commit and contenuto_in_main(radice, ramo, base):
            commit = 0
        lavoro = radice / "work" / tema
        modifiche = 0
        if lavoro.is_dir():
            _, stato = _git(lavoro, "status", "--porcelain")
            modifiche = len(stato.splitlines())
        rc, _ = _git(radice, "merge-tree", "--write-tree", base, ramo)
        rami.append(
            {"tema": tema, "commit": commit, "modifiche": modifiche, "conflitto": rc != 0, "cartella": lavoro.is_dir(),
             "casa": commit > 0 and della_casa(radice, tema, base)}
        )
    return rami


if __name__ == "__main__":
    if sys.argv[1:] == ["--non-validi"]:
        scelti = non_validi(Path.cwd())
    else:
        scelti = (lasciati if sys.argv[1:] == ["--lasciati"] else pubblicabili)(elenco(Path.cwd()))
    for tema in scelti:
        print(tema)
