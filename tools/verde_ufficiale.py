"""Una sola fonte per il verde: con i controlli pubblici accesi conta solo la copia pubblica, mai la CI privata.

Con l'interruttore acceso la CI privata di GitHub è rossa solo perché i minuti sono finiti. Chi in tools/ vuole
sapere se qualcosa è verde passa da qui: lo impone la prova di regola tests/test_regola_verde_ufficiale.py.
"""
from __future__ import annotations

import json
import subprocess

from tools import ci_verde, controlli_pubblici, riferimento_git

PROGETTO_PRIVATO = "gian1191_ai-software-house"
_STATI = {controlli_pubblici.VERDE: ci_verde.VERDE, controlli_pubblici.ROSSO: ci_verde.ROSSO,
          controlli_pubblici.ATTESA: ci_verde.IN_CORSO}


def pubblica() -> bool:
    return controlli_pubblici.attivi()


def sorgente() -> tuple[list[str], str, str]:
    """(opzioni di gh, evento della CI, progetto Sonar) del posto dove sta il verdetto vero."""
    if pubblica():
        return ["-R", controlli_pubblici.REPO_COPIA], "pull_request", controlli_pubblici.PROGETTO
    return [], "push", PROGETTO_PRIVATO


def giri_ci(ramo: str, esegui) -> list:
    """Ultimi giri della CI ufficiale sul ramo (sola lettura); lista vuota se gh non risponde."""
    opzioni, evento, _ = sorgente()
    esito = esegui(["gh", "run", "list", *opzioni, "--branch", ramo, "--event", evento, "--limit", "10",
                    "--json", "databaseId,headSha,status,conclusion"])
    try:
        dati = json.loads((esito.stdout or "[]") if esito.returncode == 0 else "[]")
    except ValueError:
        return []
    return dati if isinstance(dati, list) else []


def verde(base: str, esegui=subprocess.run, per_base=controlli_pubblici.per_base, stato=ci_verde.stato_ci) -> str:
    """Stato di origin/base: uno tra ci_verde.VERDE, ROSSO, IN_CORSO, SCONOSCIUTO.

    Con i controlli pubblici accesi risponde solo la copia (che può ricevere l'albero se è nuovo).
    """
    if pubblica():
        return _STATI.get(per_base(base).stato, ci_verde.SCONOSCIUTO)
    r = esegui(["git", "rev-parse", f"origin/{riferimento_git.sicuro(base)}"], capture_output=True, text=True,
               timeout=60, check=False)
    return stato(r.stdout.strip()) if r.returncode == 0 else ci_verde.SCONOSCIUTO


def esiti_pr(pr: dict, esegui=subprocess.run) -> list[str] | None:
    """Esiti dei controlli di una PR; None se la fonte ufficiale non li sa dire (in dubbio non si decide)."""
    controlli = pr.get("statusCheckRollup")
    if pubblica():
        try:
            ramo = controlli_pubblici.ramo_copia(str(pr.get("headRefName", "")))
            r = esegui(["gh", "pr", "list", "-R", controlli_pubblici.REPO_COPIA, "--head", ramo, "--state", "open",
                        "--json", "statusCheckRollup"], capture_output=True, text=True, timeout=60, check=False)
            trovate = json.loads(r.stdout) if r.returncode == 0 else []
            controlli = trovate[0]["statusCheckRollup"]
        except (OSError, subprocess.SubprocessError, ValueError, LookupError, TypeError):
            return None
    return [c.get("conclusion") or c.get("state") for c in controlli or []]
