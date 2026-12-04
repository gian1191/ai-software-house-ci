"""Passo di pulizia: chiude le PR superate (già in main o sostituite) e cancella il loro ramo."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from tools import pr_da_rilavorare, pr_superate_giro
from tools.percorsi_ordini import cartella_ordini


def passo(cartella: Path, esegui=subprocess.run) -> list[str]:
    """Legge le PR aperte e chiude quelle superate. Se gh non risponde non fa niente."""
    esito = esegui(["gh", "pr", "list", "--state", "open", "--limit", "100",
                    "--json", "number,headRefName,body,isDraft,updatedAt,statusCheckRollup"],
                   cwd=str(cartella), capture_output=True, text=True, timeout=120)
    if esito.returncode != 0:
        return ["non riesco a leggere le PR: non chiudo niente"]
    try:
        elenco = json.loads(esito.stdout or "[]")
    except ValueError:
        return ["risposta di gh non valida: non chiudo niente"]
    ordini = cartella_ordini(Path(cartella) / "runs")
    try:
        fila = (ordini / "fila.txt").read_text(encoding="utf-8")
    except OSError:
        fila = ""
    # La PR passata in rifacimento si chiude subito (con il suo ramo): non occupa un posto in attesa.
    return pr_superate_giro.giro(elenco, str(cartella), chiudere=True, esegui=esegui,
                                 rilavorazioni=pr_da_rilavorare.con_ordine(pr_da_rilavorare.motivi(fila), ordini))


if __name__ == "__main__":
    for riga in passo(Path.cwd()):
        print(riga)
