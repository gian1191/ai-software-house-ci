"""Prove di regola: i controlli rapidi su tutto il repository, da lanciare sempre prima di pubblicare e promuovere.

Una prova lo è se ha la riga `# prova-di-regola`. Uso: python -m tools.prove_di_regola [--base origin/<ramo>]   (dal worktree)

G17: quando conosce la base (`--base`, che `session_sync.sh land` passa, oppure la variabile RAMO_BASE) l'elenco lo
decide anche la base: una prova marcata nella base che nel lavoro non è più marcata, o non c'è più, ferma tutto con
«questo lavoro toglie una prova di regola: <file>». Per toglierla davvero va scritta, con il motivo, in
tests/prove_di_regola_tolte.txt (file protetto). Senza base il comando guarda solo il lavoro, come prima.

G45: con la base nota valgono solo le righe di quell'elenco già presenti nella base (approvate prima, con una
richiesta a parte): una riga scritta dallo stesso lavoro non vale. E le prove marcate si prendono dai punti da cui
il lavoro è partito (`git merge-base --all`: tutti gli antenati comuni), non dalla punta della base: una prova
arrivata dopo non sembra «tolta».
"""
from __future__ import annotations

import os
import re
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from tools import ambiente_pulito, recinto, riferimento_git

MARCA = "# prova-di-regola"
TOLTE = "prove_di_regola_tolte.txt"  # nella cartella delle prove: «tests/test_x.py  motivo», una riga per prova
# Nel cloud di Claude il primo `git` del PATH è la guardia di Claude: per leggere l'indice chiama questo programma.
GUARDIA_DI_CLAUDE = re.compile(r"/root/\.claude/rm-guard/[0-9a-f]{32}/git")
AIUTANTE_DELLA_GUARDIA = Path("/opt/claude-code/bin/claude")
USO = "Uso: python -m tools.prove_di_regola [--base origin/<ramo>]"


def marcata(testo: str) -> bool:
    return MARCA in testo.splitlines()


def moduli(worktree: Path, cartella: str = "tests") -> list[str]:
    """Nomi dei moduli di prova marcati, in ordine."""
    return [p.stem for p in sorted((worktree / cartella).glob("test_*.py"))
            if marcata(p.read_text(encoding="utf-8", errors="replace"))]


def _git(worktree: Path, *argomenti: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(worktree), *argomenti], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False)


def marcate_nella_base(worktree: Path, base: str, cartella: str = "tests") -> set[str] | None:
    """I moduli marcati nella base (stessa regola di `moduli`); None se la base non si legge."""
    trovati = _git(worktree, "grep", "-l", "-z", "-F", "-e", MARCA, base, "--", f":(glob){cartella}/test_*.py")
    if trovati.returncode not in (0, 1):
        return None
    marcati: set[str] = set()
    for nome in filter(None, trovati.stdout.split("\0")):
        percorso = nome.removeprefix(f"{base}:")
        testo = _git(worktree, "show", f"{base}:{percorso}")
        if testo.returncode != 0:
            return None
        if marcata(testo.stdout):
            marcati.add(Path(percorso).stem)
    return marcati


def punti_di_partenza(worktree: Path, base: str) -> list[str] | None:
    """G45: i salvataggi da cui il lavoro è partito (`git merge-base --all <base> HEAD`); None se non si trovano.
    Si confronta con questi e non con la punta della base: una prova arrivata dopo nella base non è «tolta».
    Tutti, non uno solo: con unioni incrociate gli antenati comuni sono più di uno e git ne sceglierebbe uno a caso."""
    trovato = _git(worktree, "merge-base", "--all", base, "HEAD")
    codici = trovato.stdout.split()
    if trovato.returncode != 0 or not codici or any(c not in "0123456789abcdef" for c in "".join(codici)):
        return None
    return codici


def marcate_alla_partenza(worktree: Path, base: str) -> set[str] | None:
    """Le prove marcate in almeno uno dei punti di partenza (la scelta più severa); None se uno non si legge."""
    partenze = punti_di_partenza(worktree, base)
    if partenze is None:
        return None
    marcate: set[str] = set()
    for partenza in partenze:
        trovate = marcate_nella_base(worktree, partenza)
        if trovate is None:
            return None
        marcate |= trovate
    return marcate


def tolte(worktree: Path, cartella: str = "tests") -> tuple[dict[str, str], set[str]]:
    """Dall'elenco scritto nel lavoro: {modulo: motivo} delle prove tolte per scelta, e i moduli scritti senza motivo."""
    file = worktree / cartella / TOLTE
    if not file.is_file():
        return {}, set()
    return leggi_tolte(file.read_text(encoding="utf-8", errors="replace"))


def tolte_nella_base(worktree: Path, base: str, cartella: str = "tests") -> tuple[dict[str, str], set[str]] | None:
    """G45: l'elenco delle tolte come è nella base, cioè le righe già approvate; None se c'è ma non si legge."""
    percorso = f"{cartella}/{TOLTE}"
    elenco = _git(worktree, "ls-tree", "--name-only", base, "--", percorso)
    if elenco.returncode != 0:
        return None
    if not elenco.stdout.strip():
        return {}, set()
    testo = _git(worktree, "show", f"{base}:{percorso}")
    if testo.returncode != 0:
        return None
    return leggi_tolte(testo.stdout)


def leggi_tolte(testo: str) -> tuple[dict[str, str], set[str]]:
    """Il testo dell'elenco: {modulo: motivo} delle prove tolte per scelta, e i moduli scritti senza motivo."""
    con_motivo: dict[str, str] = {}
    senza_motivo: set[str] = set()
    for riga in testo.splitlines():
        parti = riga.strip().split(maxsplit=1)
        if not parti or parti[0].startswith("#"):
            continue
        modulo = Path(parti[0]).stem
        if len(parti) == 2:
            con_motivo[modulo] = parti[1].strip()
        else:
            senza_motivo.add(modulo)
    return con_motivo, senza_motivo


def leggi_base(argv: list[str]) -> tuple[str | None, str | None]:
    """(base, errore): da `--base <rif>`, altrimenti da RAMO_BASE (origin/<ramo>), altrimenti nessuna base."""
    if argv:
        if len(argv) != 2 or argv[0] != "--base":
            return None, USO
        try:
            return riferimento_git.sicuro(argv[1]), None
        except ValueError as errore:
            return None, str(errore)
    ramo = os.environ.get("RAMO_BASE", "").strip()
    if not ramo:
        return None, None
    try:
        return riferimento_git.sicuro(f"origin/{ramo}"), None
    except ValueError as errore:
        return None, str(errore)


def main(argv: list[str] | None = None) -> int:
    base, errore = leggi_base(argv or [])
    if errore:
        print(errore)
        return 2
    cartella = Path.cwd()
    trovati = set(moduli(cartella))
    if base:
        nella_base = marcate_alla_partenza(cartella, base)
        approvate = tolte_nella_base(cartella, base)
        if nella_base is None or approvate is None:
            print(f"Prove di regola: non riesco a leggere le prove di regola di {base}: non vado avanti.")
            return 1
        con_motivo, senza_motivo = approvate
        nel_lavoro, nel_lavoro_senza_motivo = tolte(cartella)
        scritte_dal_lavoro = set(nel_lavoro) | nel_lavoro_senza_motivo
        mancano = sorted(nella_base - trovati - con_motivo.keys())
        for modulo in mancano:
            if modulo in senza_motivo:
                nota = f" (in tests/{TOLTE} manca il motivo)"
            elif modulo in scritte_dal_lavoro:
                nota = (f" (la riga in tests/{TOLTE} la scrive questo stesso lavoro e non vale:"
                        " la riga va approvata prima, con una richiesta a parte)")
            else:
                nota = ""
            print(f"Prove di regola: questo lavoro toglie una prova di regola: tests/{modulo}.py{nota}")
        if mancano:
            return 1
        for modulo in sorted((nella_base - trovati) & con_motivo.keys()):
            print(f"Prova di regola tolta per scelta: tests/{modulo}.py ({con_motivo[modulo]})")
    elenco = [f"tests.{m}" for m in sorted(trovati)]
    if not elenco:
        print("Nessuna prova di regola.")
        return 0
    print("Prove di regola:", " ".join(elenco))
    return lancia(elenco, cartella)


def casa_per_il_recinto(cartella: Path, esegui=subprocess.run) -> Path | None:
    """La casa da dare al recinto quando le prove partono dal ramo di una sessione (work/<tema> della casa vera,
    con il codice della copia stessa): la cartella principale del progetto git. Senza, la casa sarebbe la copia
    stessa e il recinto rifiuterebbe il lavoro («tocca la casa»). None se ASH_HOME c'è già o se non serve."""
    if os.environ.get("ASH_HOME"):
        return None
    vera = cartella.resolve()
    principale = recinto._principale(vera, esegui)
    if principale is None or principale == vera or (principale / "work") not in vera.parents:
        return None
    return principale


def percorso_per_il_recinto(aiutante: Path = AIUTANTE_DELLA_GUARDIA) -> str | None:
    """Il PATH con cui il recinto sceglie che cosa far vedere; None se va bene quello di chi chiama.

    La guardia di Claude su git resta accesa anche nel recinto, ma lì non vedeva il suo programma: ogni
    `git status` rispondeva «couldn't copy git's index» e 40 prove buone erano rosse. Solo se il primo `git` è
    proprio quella guardia, la cartella del programma si aggiunge IN FONDO: il recinto la apre in sola lettura,
    come ogni strumento, e la guardia resta davanti. Vale solo per una cartella di root che nessun altro può
    scrivere. Sul Mac, su GitHub e su Oracle la guardia non c'è e non cambia niente."""
    git = shutil.which("git")
    if git is None or not GUARDIA_DI_CLAUDE.fullmatch(git) or not aiutante.is_file():
        return None
    for posto in (aiutante, aiutante.parent):
        stato = posto.lstat()
        if stat.S_ISLNK(stato.st_mode) or stato.st_uid != 0 or stato.st_mode & (stat.S_IWGRP | stat.S_IWOTH):
            return None
    return os.pathsep.join((os.environ.get("PATH", ""), str(aiutante.parent)))


def lancia(elenco: list[str], cartella: Path) -> int:
    """K46: le prove girano nel recinto, con l'ambiente pulito e la casa finta come HOME (niente chiavi del
    computer). Se il recinto manca o non accetta la cartella: «non eseguito» con il motivo, e uscita 1."""
    casa = casa_per_il_recinto(cartella)
    prima = os.environ.get("ASH_HOME")
    if casa is not None:
        os.environ["ASH_HOME"] = str(casa)
    try:
        with recinto.chiuso([sys.executable, "-m", "unittest", *elenco], cartella,
                            percorso=percorso_per_il_recinto()) as dentro:
            return subprocess.run(dentro.argv, cwd=cartella, check=False,
                                  env=ambiente_pulito.ambiente(dentro.casa_finta)).returncode
    except recinto.RecintoMancante as errore:
        print(f"Prove di regola: non eseguito: {errore}")
        return 1
    finally:
        if casa is not None:
            if prima is None:
                os.environ.pop("ASH_HOME", None)
            else:
                os.environ["ASH_HOME"] = prima


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
