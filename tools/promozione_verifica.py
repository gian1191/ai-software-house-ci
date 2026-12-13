"""Controllo anti-regressione della promozione: prima di scrivere in main si provano i file che ci andrebbero.

Si estrae l'albero da promuovere in una cartella temporanea, si controlla che il codice si legga e si lanciano le prove
(una suite alla volta, tramite tools/load_guard). Se qualcosa fallisce la promozione non parte.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from tools import prove_senza_suite

ATTESA_MASSIMA = 3600  # secondi per le prove
SUITE_INTERA = ["-m", "unittest", "discover", "-s", "tests"]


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
             mirati: bool = True, main: str = "origin/main") -> str | None:
    """None se la produzione da promuovere regge; altrimenti il motivo in parole.

    Di norma lancia solo i test dei file cambiati tra `main` e `albero` (stesso criterio del land, tools/prove_senza_suite.py);
    la suite intera solo con mirati=False (richiesta esplicita --suite-intera)."""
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
        prove = esegui([sys.executable, "-m", "tools.load_guard", "run", "suite", "--", sys.executable, *argomenti],
                       cwd=tmp, capture_output=True, text=True, timeout=ATTESA_MASSIMA)
        if prove.returncode != 0:
            return f"le prove falliscono sui file da promuovere: {_coda(prove.stdout + prove.stderr)}"
    return None
