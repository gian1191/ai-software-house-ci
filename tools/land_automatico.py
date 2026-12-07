"""Land automatico: rebase, invio col nome vero, verde pubblico e land, senza che un thread Claude ci metta le mani.

Il controllo sulla copia pubblica è legato al commit esatto: se un altro lavoro entra su sviluppo mentre si aspetta,
il rebase cambia il commit e il verde va rifatto. Qui si fa da soli, fino a 4 giri:
1. rebase del worktree su origin/<base> (conflitto vero: ci si ferma e si dice quali file);
2. invio normale (mai forzato) col nome vero ai/<tema>: niente rami gemelli; se quel nome ha già un'altra storia,
   l'invio è rifiutato e ci si ferma (land-fallito), senza forzare;
3. controllo della copia pubblica (tools.controlli_pubblici pr ai/<tema>): «Attesa» si aspetta, rosso si riprova una
   volta. Il controllo parte dalla copia approvata (RADICE), mai dal worktree: un lavoro che cambia i controlli non si
   giudica da solo;
4. prova scritta del verde (verde_pubblico_prova controlla, anche lei dalla copia approvata); se intanto la base si è
   mossa, nuovo giro;
5. `session_sync.sh land`, solo con TEST_CMD mirato (senza, non parte: mai la suite intera).
Esito su stdout: fatto | conflitto | rosso | attesa | land-fallito. Un solo avviso Mac (osascript) a fine lavoro.
Uso: TEST_CMD="<python> -m unittest tests.test_x" python -m tools.land_automatico <tema> [base]
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from tools import notifica_mac

_QUI = Path(__file__).resolve().parent.parent
RADICE = _QUI.parent.parent if _QUI.parent.name == "work" else _QUI
GIRI = 4
ATTESA = 120  # secondi tra due letture quando la copia è ancora in coda
LETTURE = 30  # un'ora di coda per ogni giro
PY = sys.executable


def _git(wt: Path, *args: str, esegui=subprocess.run) -> subprocess.CompletedProcess:
    return esegui(["git", "-C", str(wt), *args], capture_output=True, text=True, check=False)


def rebase(wt: Path, base: str, esegui=subprocess.run) -> tuple[bool, str]:
    """(ok, file in conflitto). In conflitto il rebase è annullato: il worktree resta com'era."""
    _git(wt, "fetch", "--quiet", "origin", base, esegui=esegui)
    if _git(wt, "rebase", f"origin/{base}", esegui=esegui).returncode == 0:
        return True, ""
    file = " ".join(_git(wt, "diff", "--name-only", "--diff-filter=U", esegui=esegui).stdout.split()[:5])
    _git(wt, "rebase", "--abort", esegui=esegui)
    return False, file


def base_ferma(wt: Path, base: str, esegui=subprocess.run) -> bool:
    """La base non si è mossa dall'ultimo rebase: il land pubblicherà proprio il commit provato."""
    _git(wt, "fetch", "--quiet", "origin", base, esegui=esegui)
    return _git(wt, "merge-base", "--is-ancestor", f"origin/{base}", "HEAD", esegui=esegui).returncode == 0


def invia(wt: Path, tema: str, esegui=subprocess.run) -> str:
    """Invio normale (mai forzato) del commit attuale col nome vero ai/<tema>; ritorna il nome del ramo."""
    ramo = f"ai/{tema}"
    r = _git(wt, "push", "--quiet", "origin", f"HEAD:refs/heads/{ramo}", esegui=esegui)
    if r.returncode != 0:
        raise RuntimeError(f"invio su {ramo} non riuscito: {(r.stderr or '').strip()[-200:]}")
    return ramo


def controlla(ramo: str, base: str, wt: Path, esegui=subprocess.run, dormi=time.sleep) -> str:
    """True | Attesa | False dalla copia pubblica: «Attesa» si rilegge dopo un po', un rosso si riprova una volta.

    Il programma dei controlli è quello della copia approvata (cwd=RADICE), non quello che il lavoro porta con sé."""
    rosso = False
    for _ in range(LETTURE):
        r = esegui([PY, "-m", "tools.controlli_pubblici", "pr", ramo, base], capture_output=True, text=True,
                   cwd=str(RADICE), check=False)
        righe = (r.stdout or "").splitlines()
        esito = righe[0] if righe else ""
        if esito == "True":
            return "True"
        if esito == "Attesa":
            dormi(ATTESA)
            continue
        if rosso:
            return "False"
        rosso = True
        dormi(20 * 60)
    return "Attesa"


def verde_scritto(ramo: str, wt: Path, esegui=subprocess.run) -> bool:
    sha = _git(wt, "rev-parse", "HEAD", esegui=esegui).stdout.strip()
    r = esegui([PY, "-m", "tools.verde_pubblico_prova", "controlla", ramo.removeprefix("ai/"), sha,
                str(RADICE)], capture_output=True, text=True, cwd=str(RADICE), check=False)
    return r.returncode == 0


def pubblica(tema: str, wt: Path, esegui=subprocess.run) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "RAMO_BASE"}
    return esegui(["tools/session_sync.sh", "land", tema], capture_output=True, text=True, cwd=str(wt), env=env,
                  check=False)


def lavora(tema: str, base: str = "sviluppo", wt: Path | None = None, esegui=subprocess.run, dormi=time.sleep,
           avvisa=None) -> str:
    wt = wt or RADICE / "work" / tema
    esito, file, gia_detto = "attesa", "", False
    for _ in range(GIRI):
        ok, file = rebase(wt, base, esegui)
        if not ok:
            esito = "conflitto"
            break
        try:
            ramo = invia(wt, tema, esegui)
        except RuntimeError as errore:
            print(errore, file=sys.stderr)
            esito = "land-fallito"
            break
        verde = controlla(ramo, base, wt, esegui, dormi)
        if verde == "False":
            esito = "rosso"
            break
        if verde != "True" or not verde_scritto(ramo, wt, esegui) or not base_ferma(wt, base, esegui):
            esito = "attesa"
            continue
        fatto = pubblica(tema, wt, esegui)
        if fatto.returncode == 0:
            esito = "fatto"
            break
        print((fatto.stdout or "")[-2000:], (fatto.stderr or "")[-2000:], file=sys.stderr)
        esito, gia_detto = "land-fallito", True  # session_sync ha già avvisato, con il motivo vero
        if "conflitto" not in (fatto.stdout or "") + (fatto.stderr or ""):
            break  # test o controlli rossi: un nuovo giro non li cambia
    if avvisa and not (gia_detto and esito == "land-fallito"):
        avvisa(esito, file)
    return esito


MESSAGGI = {
    "fatto": "è su {base}. Arriva in main con la promozione. Tu non devi fare nulla.",
    "conflitto": "NON è su {base}: conflitto vero nei file {file}. Lo sistema Claude, tu non devi fare nulla.",
    "rosso": "NON è su {base}: controlli pubblici rossi. Lo sistema Claude, tu non devi fare nulla.",
    "attesa": "NON è ancora su {base}: la copia pubblica è ancora in coda. È solo attesa, tu non devi fare nulla.",
    "land-fallito": "NON è su {base}: la pubblicazione si è fermata. Lo sistema Claude, tu non devi fare nulla.",
}


def avviso_mac(tema: str, base: str):
    def _avvisa(esito: str, file: str) -> None:
        testo = f"{tema}: " + MESSAGGI.get(esito, esito).format(base=base, file=file or "?")
        comando = ["osascript", "-e", "on run argv", "-e",
                   'display notification (item 1 of argv) with title "Casa: land automatico"',
                   "-e", "end run", testo[:200]]
        try:
            notifica_mac.manda(comando, capture_output=True, check=False, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass
    return _avvisa


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3) or not os.environ.get("TEST_CMD"):
        print(__doc__, file=sys.stderr)
        return 2
    tema, base = argv[1], (argv[2] if len(argv) == 3 else "sviluppo")
    esito = lavora(tema, base, avvisa=avviso_mac(tema, base))
    print(esito)
    return 0 if esito == "fatto" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
