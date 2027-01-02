"""Controllo anti-regressione della promozione: prima di scrivere in main si provano i file che ci andrebbero.

Si estrae l'albero da promuovere in una cartella temporanea, si controlla che il codice si legga e si lanciano le prove
(una suite alla volta, tramite tools/load_guard). Se qualcosa fallisce la promozione non parte.

G25: le sessioni fanno la stessa identica prova prima di chiedere l'unione, così una prova rossa solo nella copia
provvisoria si vede subito e non quando la casa pubblica:
    python -m tools.promozione_verifica prova [<albero>] [--main origin/main]
(albero predefinito: quello del lavoro, cioè l'indice con `git write-tree`, o HEAD se l'indice non si scrive).
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from tools import ambiente_pulito, load_guard, prove_senza_suite

SUITE_INTERA = ["-m", "unittest", "discover", "-s", "tests"]
FALLIREBBE = "fallirebbe quando la casa pubblica"


def _coda(testo: str, righe: int = 12) -> str:
    return " | ".join(riga.strip() for riga in (testo or "").strip().splitlines()[-righe:] if riga.strip())


def comando_prove(albero: str, estratto: Path, cartella, main: str, esegui) -> tuple[list[str], str | None]:
    """(argomenti di python, motivo del blocco) per i file cambiati tra main e albero. Mai la suite intera:
    argomenti vuoti se non c'è niente da lanciare (la suite completa la fa GitHub su sviluppo)."""
    cambiati = esegui(["git", "diff", "--name-only", "--no-renames", main, albero],
                      cwd=str(cartella) if cartella else None, capture_output=True, text=True)
    if cambiati.returncode != 0:
        return [], "non riesco a vedere quali file cambiano, quindi non so quali prove lanciare"
    scelta = prove_senza_suite.scegli(estratto, [r for r in cambiati.stdout.splitlines() if r])
    for riga in scelta.righe():
        print(riga, flush=True)
    if motivo := scelta.motivo_blocco():
        return [], motivo
    if not scelta.moduli:
        return [], None
    return ["-m", "unittest", *(f"tests.{m}" for m in scelta.moduli)], None


def verifica(albero: str, cartella: str | Path | None = None, esegui=subprocess.run,
             mirati: bool = True, main: str = "origin/main", primo_piano: bool = True) -> str | None:
    """None se la produzione da promuovere regge; altrimenti il motivo in parole.

    Di norma lancia solo i test dei file cambiati tra `main` e `albero` (stesso criterio del land, tools/prove_senza_suite.py);
    la suite intera solo con mirati=False (richiesta esplicita --suite-intera).
    C114: le prove della pubblicazione non girano in secondo piano; chi prova come lei senza pubblicare sì."""
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as cartella_indice:
        # G15: niente `git archive`, che salta i file con «export-ignore» nel foglietto .gitattributes. L'albero si
        # legge in un indice provvisorio (mai quello del progetto) e i file si scrivono tutti, così come sono salvati.
        dove = str(cartella) if cartella else None
        ambiente = {**os.environ, "GIT_INDEX_FILE": str(Path(cartella_indice) / "index")}
        letto = esegui(["git", "read-tree", albero], cwd=dove, env=ambiente, capture_output=True)
        if letto.returncode != 0:
            return "non riesco a estrarre i file da promuovere"
        estratto = esegui(["git", "checkout-index", "--all", f"--prefix={tmp}{os.sep}"], cwd=dove, env=ambiente,
                          capture_output=True)
        if estratto.returncode != 0:
            return "non riesco ad aprire i file da promuovere"
        sintassi = esegui([sys.executable, "-m", "compileall", "-q", "-x", r"(\.venv|node_modules)", tmp],
                          capture_output=True, text=True)
        if sintassi.returncode != 0:
            return f"il codice da promuovere non si legge: {_coda(sintassi.stdout + sintassi.stderr)}"
        if not (Path(tmp) / "tests").is_dir():
            return "nei file da promuovere non ci sono le prove: non promuovo senza poterle lanciare"
        argomenti, blocco = comando_prove(albero, Path(tmp), cartella, main, esegui) if mirati else (SUITE_INTERA, None)
        if blocco:
            return blocco
        if not argomenti:
            return None
        # La coda è una sola per tutto il computer: il tempo delle prove lo limita lei da quando partono; qui si
        # aggiunge il tempo passato in fila (S19c).
        limite = load_guard.MAX_WAIT + load_guard.secondi_massimi("suite")
        fila = ["run", "suite", *([load_guard.PRIMO_PIANO] if primo_piano else []), "--"]
        try:
            prove = esegui([sys.executable, "-m", "tools.load_guard", *fila, sys.executable, *argomenti], cwd=tmp,
                           capture_output=True, text=True, timeout=limite, env=ambiente_pulito.per_prove())
        except subprocess.TimeoutExpired:
            return (f"le prove non sono finite in {limite // 60} minuti (attesa in fila compresa): forse il computer "
                    "è occupato da un'altra suite; riprova quando è libero")
        if prove.returncode != 0:
            return f"le prove falliscono sui file da promuovere: {_coda(ambiente_pulito.copri(prove.stdout + prove.stderr))}"
    return None


def albero_del_lavoro(cartella: str | Path | None = None, esegui=subprocess.run) -> str | None:
    """L'albero del lavoro: l'indice (`git write-tree`), oppure HEAD se l'indice non si scrive (conflitti)."""
    for comando in (["git", "write-tree"], ["git", "rev-parse", "--verify", "HEAD^{tree}"]):
        letto = esegui(comando, cwd=str(cartella) if cartella else None, capture_output=True, text=True)
        if letto.returncode == 0 and letto.stdout.strip():
            return letto.stdout.strip()
    return None


def prove_rosse(testo: str) -> list[str]:
    """I nomi delle prove rosse nel rapporto di unittest (righe «FAIL: …» ed «ERROR: …»)."""
    return [riga.split(": ", 1)[1].strip() for riga in testo.splitlines() if riga.startswith(("FAIL: ", "ERROR: "))]


def come_la_pubblicazione(cartella: str | Path | None = None, albero: str | None = None, main: str = "origin/main",
                          esegui=subprocess.run) -> str | None:
    """None se il lavoro regge la stessa prova della pubblicazione (`verifica`, senza cambiarla); altrimenti il
    motivo, con le prove rosse per nome e la frase «fallirebbe quando la casa pubblica»."""
    albero = albero or albero_del_lavoro(cartella, esegui)
    if not albero:
        return f"non trovo i file del lavoro (né l'indice né HEAD): non posso provarlo come la pubblicazione, {FALLIREBBE}"
    rapporti: list[str] = []

    def esegui_e_tieni(cmd, *a, **k):
        fatto = esegui(cmd, *a, **k)
        if "tools.load_guard" in cmd:  # le prove: serve il rapporto intero, la coda del motivo può tagliare i nomi
            rapporti.append(f"{fatto.stdout or ''}\n{fatto.stderr or ''}")
        return fatto

    motivo = verifica(albero, cartella, esegui_e_tieni, main=main, primo_piano=False)
    if motivo is None:
        return None
    rosse = prove_rosse("\n".join(rapporti))
    davanti = f"prove rosse: {', '.join(rosse)}; " if rosse else ""
    return f"{davanti}{motivo}: {FALLIREBBE}"


def main(argv: list[str] | None = None, esegui=subprocess.run) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.promozione_verifica",
                                     description="Prova il lavoro come lo prova la pubblicazione.")
    comandi = parser.add_subparsers(dest="comando", required=True)
    prova = comandi.add_parser("prova", help="prova l'albero in una copia nella cartella provvisoria")
    prova.add_argument("albero", nargs="?", help="albero o commit (predefinito: quello del lavoro)")
    prova.add_argument("--main", default="origin/main", help="da dove contare i file cambiati")
    argomenti = parser.parse_args(argv)
    motivo = come_la_pubblicazione(albero=argomenti.albero, main=argomenti.main, esegui=esegui)
    if motivo:
        print(f"PROVA COME LA PUBBLICAZIONE, ROSSA: {motivo}", flush=True)
        return 1
    print("Prova come la pubblicazione: verde.", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
