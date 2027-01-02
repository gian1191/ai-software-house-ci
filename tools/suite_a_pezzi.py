"""La prova intera di notte su main, divisa in pezzi (S38).

Si prova il main di origin com'è alla partenza, in una copia di lavoro a parte, con gli stessi fogli di
`python -m unittest discover -s tests`. Ogni pezzo passa da tools/load_guard col posto «suite» e il limite di
sempre; fra un pezzo e l'altro il posto resta libero quanto basta perché chi è in fila (una pubblicazione) passi.
L'esito va in runs/suite-su-main.txt solo alla fine: VERDE o ROSSO se tutti i pezzi sono finiti, altrimenti
«non finita», che tools/main_rosso.py non legge. Fra le 02:15 e la fine delle prove sulle prove non partono pezzi.

    python -m tools.suite_a_pezzi              la prova di stanotte
    python -m tools.suite_a_pezzi --installa   sul Mac, ogni sera alle 22:30
"""
# I moduli di `tools` si importano dentro le funzioni: lanciato come «pezzo», questo foglio deve lasciare che le
# prove importino i `tools` della copia di main, non quelli della casa.
from __future__ import annotations

import datetime
import fcntl
import importlib.util
import os
import plistlib
import re
import subprocess
import sys
import tempfile
import time
import unittest
import warnings
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
ETICHETTA = "com.ai-software-house.suite-su-main"
FOGLI_PER_PEZZO = 25
_FINE = re.compile(r"^PEZZO-FINITO fogli=(\d+) prove=(\d+) (verde|rosso)$", re.MULTILINE)


def fogli(radice: Path) -> list[str]:
    """Tutti i fogli di prova, come percorsi dalla cima del progetto."""
    return sorted(p.relative_to(radice).as_posix() for p in (radice / "tests").rglob("test*.py"))


def pezzi(elenco: list[str], quanti: int = FOGLI_PER_PEZZO) -> list[list[str]]:
    return [elenco[i:i + quanti] for i in range(0, len(elenco), quanti)]


def prova_pezzo(elenco: list[str]) -> int:
    """Le prove di questi fogli, caricate come le carica la scoperta intera; l'ultima riga dice che è finito."""
    sys.path[0] = os.getcwd()
    # notifica_mac.sotto_prova() riconosce le prove da qui: senza, le prove mandano avvisi veri
    sys.modules["__main__"].__spec__ = importlib.util.find_spec("unittest.__main__")
    cima = Path("tests")
    suite = unittest.TestSuite()
    for foglio in map(Path, elenco):
        suite.addTests(unittest.TestLoader().discover(
            str(foglio.parent), pattern=foglio.name, top_level_dir=None if foglio.parent == cima else str(cima)))
    if not sys.warnoptions:
        warnings.simplefilter("default")
    esito = unittest.TextTestRunner(warnings=None if sys.warnoptions else "default").run(suite)
    colore = "verde" if esito.wasSuccessful() else "rosso"
    sys.stderr.flush()
    print(f"\nPEZZO-FINITO fogli={len(elenco)} prove={esito.testsRun} {colore}", flush=True)
    return 0 if esito.wasSuccessful() else 1


def esito_del_pezzo(fatto: subprocess.CompletedProcess, quanti: int) -> str | None:
    """«verde», «rosso», oppure None: il pezzo non è arrivato in fondo."""
    righe = (fatto.stdout or "").strip().splitlines()
    trovato = _FINE.match(righe[-1]) if righe else None
    if not trovato or int(trovato[1]) != quanti or fatto.returncode != (0 if trovato[3] == "verde" else 1):
        return None
    return trovato[3]


def aspetta_le_prove_sulle_prove(casa: Path, adesso=datetime.datetime.now, dormi=time.sleep) -> None:
    """Dalle 02:15 aspetta il rapporto di stanotte di tools/mutazioni_critici (al massimo fino alle 05:00)."""
    rapporto = casa / "runs" / "mutazioni-critici.json"
    while rapporto.is_file():
        ora = adesso()
        inizio = ora.replace(hour=2, minute=15, second=0, microsecond=0)
        if not inizio <= ora < ora.replace(hour=5, minute=0, second=0, microsecond=0):
            return
        if rapporto.stat().st_mtime >= inizio.replace(minute=30).timestamp():
            return
        dormi(300)


def _lancia(argv: list[str], cartella: Path) -> subprocess.CompletedProcess:
    from tools import ambiente_pulito
    fatto = subprocess.run([sys.executable, *argv], cwd=cartella, capture_output=True, text=True,
                           errors="replace", check=False, env=ambiente_pulito.per_prove())
    fatto.stdout, fatto.stderr = ambiente_pulito.copri(fatto.stdout), ambiente_pulito.copri(fatto.stderr)  # S33
    return fatto


def _avvisa(testo: str) -> None:
    from tools import notifica_esito
    notifica_esito.manda("Casa: prove di notte", testo)


def notte(casa: Path = RADICE, quanti: int = FOGLI_PER_PEZZO, lancia=_lancia, dormi=time.sleep,
          aspetta_notte=aspetta_le_prove_sulle_prove, avvisa=_avvisa) -> int:
    """0 verde, 1 rosso, 2 non finita."""
    from tools import ferma_tutto
    if ferma := ferma_tutto.motivo(casa / "runs"):
        print(f"La prova di notte non parte: {ferma}.", flush=True)
        return 2
    (casa / "runs").mkdir(exist_ok=True)
    with open(casa / "runs" / "suite-su-main.lock", "a", encoding="utf-8") as lucchetto:
        try:
            fcntl.flock(lucchetto, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("C'è già una prova di notte in corso.", flush=True)
            return 2
        return _notte(casa, quanti, lancia, dormi, aspetta_notte, avvisa)


def _notte(casa, quanti, lancia, dormi, aspetta_notte, avvisa) -> int:
    from tools import ferma_tutto, load_guard, workspace

    def git(*args: str) -> subprocess.CompletedProcess:
        return workspace.lancia_git(casa, *args, text=True, timeout=600)

    git("fetch", "--quiet", "origin", "main")  # se la rete manca si prova l'ultimo main conosciuto
    letto = git("rev-parse", "--verify", "origin/main")
    sha = letto.stdout.strip()
    registro = casa / "runs" / "suite-su-main.log"
    registro.write_text("", encoding="utf-8")

    def scrivi(testo: str) -> None:
        with open(registro, "a", encoding="utf-8") as f:
            f.write(testo + "\n")

    with tempfile.TemporaryDirectory(prefix="suite-su-main-") as tmp:
        copia = Path(tmp) / "main"
        aperta = git("worktree", "add", "--quiet", "--detach", str(copia), sha) if letto.returncode == 0 else letto
        if aperta.returncode != 0:
            scrivi(aperta.stderr)
            avvisa("La prova di notte non è partita\nPerché: non riesco ad aprire main\nTu: niente, il registro è in "
                   f"runs/{registro.name}")
            return 2
        try:
            tutti = fogli(copia)
            gruppi = pezzi(tutti, quanti)
            colori: list[str | None] = []
            ferma = ""
            for numero, gruppo in enumerate(gruppi, 1):
                if numero > 1:
                    dormi(3 * load_guard.CHECK_EVERY)  # chi è in fila guarda ogni CHECK_EVERY: passa lui
                aspetta_notte(casa)
                if ferma := ferma_tutto.motivo(casa / "runs"):
                    scrivi(f"Mi fermo prima del pezzo {numero}: {ferma}.")
                    break
                fatto = lancia(["-m", "tools.load_guard", "run", "suite", "--", sys.executable,
                                str(Path(__file__).resolve()), "pezzo", *gruppo], copia)
                intatta = workspace.lancia_git(copia, "diff", "--quiet", "HEAD", "--", "tests", timeout=600)
                colori.append(esito_del_pezzo(fatto, len(gruppo)) if intatta.returncode == 0 else None)
                scrivi(f"=== pezzo {numero} di {len(gruppi)}: {colori[-1] or 'non finito'} "
                       f"(uscita {fatto.returncode})\n{fatto.stdout}\n{fatto.stderr}")
        finally:
            git("worktree", "remove", "--force", str(copia))

    finiti = sum(1 for c in colori if c)
    scrivi(f"Finiti {finiti} pezzi su {len(gruppi)}, rossi {colori.count('rosso')}, fogli {len(tutti)}.")
    if not gruppi or finiti != len(gruppi):
        parola, codice = "non finita", 2
    else:
        parola, codice = ("ROSSO", 1) if "rosso" in colori else ("VERDE", 0)
    ora = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(casa / "runs" / "suite-su-main.txt", "a", encoding="utf-8") as f:
        f.write(f"{ora} main {sha[:8]}: suite {parola} (log: {registro})\n")
    if codice:
        perche = ("hai premuto «Ferma tutto»" if ferma
                  else f"{len(gruppi) - finiti} pezzi su {len(gruppi)} non sono finiti" if codice == 2
                  else f"{colori.count('rosso')} pezzi su {len(gruppi)} hanno prove rosse")
        avvisa(f"La prova di notte di main è {parola.lower()}\nPerché: {perche}\nTu: niente, il registro è in "
               f"runs/{registro.name}")
    return codice


def installa(radice: Path = RADICE, casa: Path | None = None) -> Path:
    """Mette la prova di notte nel Mac, ogni sera alle 22:30. Altrove non fa niente e lo dice."""
    from tools import sistema
    if sistema.gestore_servizi() != "launchd":
        raise OSError("la prova di notte si installa solo sul Mac")
    casa = casa or Path.home()
    percorso = casa / "Library" / "LaunchAgents" / f"{ETICHETTA}.plist"  # solo-mac: ok
    percorso.parent.mkdir(parents=True, exist_ok=True)
    venv = radice / ".venv" / "bin" / "python"
    diario = str(casa / "Library" / "Logs" / "ai-software-house-suite-su-main.log")
    percorso.write_bytes(plistlib.dumps({
        "Label": ETICHETTA, "ProgramArguments": [str(venv if venv.exists() else sys.executable), "-m",
                                                 "tools.suite_a_pezzi"],
        "WorkingDirectory": str(radice), "StartCalendarInterval": {"Hour": 22, "Minute": 30},
        "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"},  # solo-mac: ok
        "StandardOutPath": diario, "StandardErrorPath": diario,
    }))
    dominio = f"gui/{os.getuid()}"
    _spegni_il_vecchio(percorso.parent, dominio)
    subprocess.run(["launchctl", "bootout", f"{dominio}/{ETICHETTA}"], check=False, capture_output=True)  # solo-mac: ok
    subprocess.run(["launchctl", "bootstrap", dominio, str(percorso)], check=True, capture_output=True)  # solo-mac: ok
    return percorso


def _comando_del_lavoro(foglio: Path) -> tuple[str, str] | None:
    """(comando, etichetta) di un lavoro del Mac; None per un foglio di altri che non si legge."""
    try:
        dati = plistlib.loads(foglio.read_bytes())
        return " ".join(dati["ProgramArguments"]), str(dati["Label"])
    except Exception:  # noqa: BLE001 - non è affare nostro
        return None


def _spegni_il_vecchio(agenti: Path, dominio: str) -> None:
    """Il lavoro che lanciava suite-su-main.sh si spegne (il foglio resta, col nome che finisce in «.spento»)."""
    for foglio in agenti.glob("*.plist"):
        comando, etichetta = _comando_del_lavoro(foglio) or ("", "")
        if "suite-su-main.sh" in comando:
            subprocess.run(["launchctl", "bootout", f"{dominio}/{etichetta}"], check=False, capture_output=True)  # solo-mac: ok
            foglio.rename(foglio.with_suffix(".plist.spento"))


def main(argv: list[str]) -> int:
    if argv[:1] == ["pezzo"]:
        return prova_pezzo(argv[1:])
    if argv == ["--installa"]:
        print(f"Installato: {installa()}")
        return 0
    if argv:
        print(__doc__)
        return 2
    return notte()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
