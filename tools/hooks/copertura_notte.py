#!/usr/bin/env python3
"""Parte della regola «copertura al 100%»: le mutazioni a campione girano solo di notte, sul Mac.

Ogni progetto nato con la regola finisce in runs/progetti-copertura.txt. Di notte, una volta per progetto,
si lancia il controllo con le mutazioni; se fallisce, la casa riparte da sola su quel progetto (modelli
gratuiti). Dopo tre notti sullo stesso commit si scrive anche un avviso. Solo libreria standard.

Uso:  copertura_notte.py            # il giro (fuori dall'orario notturno non fa niente)
      copertura_notte.py --installa # mette il lavoro notturno nel Mac (launchd)
"""
from __future__ import annotations

import datetime
import json
import os
import plistlib
import subprocess
import sys
import tempfile
from pathlib import Path

CASA = Path(__file__).resolve().parents[2]
REGISTRO = CASA / "runs" / "progetti-copertura.txt"
STATO = CASA / "runs" / "copertura-notte.json"
sys.path.append(str(CASA))
from tools import ferma_tutto  # noqa: E402
from tools.percorsi_ordini import cartella_ordini  # noqa: E402

AVVISI = cartella_ordini(CASA / "runs") / "AVVISO-TITOLARE.txt"
ETICHETTA = "com.ai-software-house.mutazioni-notte"
ORE_NOTTE = range(0, 7)  # se il Mac dormiva e launchd recupera di giorno, non si parte
NOTTI_PRIMA_DELL_AVVISO = 3
COMPITO = ("Controllo notturno della copertura fallito. Aggiungi o rafforza le prove finché controllano davvero i "
           "risultati; non escludere righe e non toccare i file della regola. Esito:\n")


def _python() -> str:
    venv = CASA / ".venv" / "bin" / "python"
    return str(venv) if venv.exists() else sys.executable


def registra(progetto: Path, registro: Path = REGISTRO) -> None:
    """Segna un progetto nato con la regola. Le cartelle temporanee (prove) non sono progetti."""
    progetto = progetto.resolve()
    if progetto.is_relative_to(Path(tempfile.gettempdir()).resolve()) or str(progetto) in progetti(registro):
        return
    registro.parent.mkdir(parents=True, exist_ok=True)
    with open(registro, "a", encoding="utf-8") as aperto:
        aperto.write(f"{progetto}\n")


def progetti(registro: Path = REGISTRO) -> list[str]:
    if not registro.is_file():
        return []
    return [r.strip() for r in registro.read_text(encoding="utf-8").splitlines() if r.strip()]


def controlla_progetto(progetto: Path) -> tuple[int, str]:
    # -P: il `tools` della casa non deve essere coperto da quello del progetto
    comando = ["env", f"PYTHONPATH={CASA}", _python(), "-P", "-m", "tools.load_guard", "run", "suite", "--",
               "env", "-u", "PYTHONPATH", _python(), str(CASA / "tools" / "hooks" / "copertura_totale.py"),
               "--mutazioni"]
    try:
        esito = subprocess.run(comando, cwd=progetto, capture_output=True, text=True, timeout=3600, check=False)
    except subprocess.TimeoutExpired:
        return 1, "FAIL: il controllo notturno non è finito entro un'ora."
    return esito.returncode, (esito.stdout + esito.stderr)[-4000:]


def rilancia(progetto: Path, uscita: str) -> None:
    subprocess.run([_python(), str(CASA / "start_house.py"), "--project-path", str(progetto), "--sviluppo", "--free",
                    "--task", COMPITO + uscita], cwd=CASA, check=False)


def _commit(progetto: Path) -> str:
    esito = subprocess.run(["git", "rev-parse", "HEAD"], cwd=progetto, capture_output=True, text=True, check=False)
    return esito.stdout.strip() if esito.returncode == 0 else ""


def _leggi_stato(stato: Path) -> dict:
    try:
        return json.loads(stato.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def giro(adesso=datetime.datetime.now, registro: Path = REGISTRO, stato: Path = STATO, avvisi: Path = AVVISI,
         controllo=controlla_progetto, rilancio=rilancia) -> list[str]:
    """I progetti per cui la casa è stata rilanciata.

    B57: prima si controllano tutti i progetti, poi si rilancia la casa (che può durare ore): un progetto che
    fallisce non fa più saltare la notte a quelli che vengono dopo di lui. Prima di ogni rilancio si guarda l'ora:
    di giorno la casa non parte; il progetto resta segnato nello stato e riprova la notte dopo."""
    memoria, da_rilanciare = _leggi_stato(stato), []
    for nome in progetti(registro):
        ora, progetto = adesso(), Path(nome)
        if ora.hour not in ORE_NOTTE or ferma_tutto.ferma(registro.parent):  # O45: il registro sta in runs/, come l'interruttore
            break
        voce = memoria.get(nome, {})
        if voce.get("data") == ora.date().isoformat() or not (progetto / "house-config.json").is_file():
            continue
        codice, uscita = controllo(progetto)
        commit = _commit(progetto)
        notti = 0 if codice == 0 else 1 + (voce.get("notti", 0) if voce.get("commit") == commit else 0)
        memoria[nome] = {"data": ora.date().isoformat(), "commit": commit, "notti": notti}
        stato.parent.mkdir(parents=True, exist_ok=True)
        stato.write_text(json.dumps(memoria, indent=2) + "\n", encoding="utf-8")
        print(f"{ora:%F %T} {nome}: {'ok' if codice == 0 else f'fallito (notte {notti})'}", flush=True)
        if codice == 0:
            continue
        if notti == NOTTI_PRIMA_DELL_AVVISO:
            avvisi.parent.mkdir(parents=True, exist_ok=True)
            with open(avvisi, "a", encoding="utf-8") as aperto:
                aperto.write(f"{ora:%F}: {nome} fallisce il controllo notturno da {notti} notti sullo stesso "
                             "commit: forse il lavoro della casa aspetta di essere unito.\n")
        da_rilanciare.append((nome, progetto, uscita))
    rilanciati = []
    for nome, progetto, uscita in da_rilanciare:
        if ferma := ferma_tutto.motivo(registro.parent):
            print(f"{adesso():%F %T} {nome}: non rilancio, {ferma}", flush=True)
            continue
        if adesso().hour not in ORE_NOTTE:  # B57: la casa di prima può essere finita di giorno
            print(f"{adesso():%F %T} {nome}: è giorno, la casa ripartirà la notte prossima", flush=True)
            continue
        rilancio(progetto, uscita)
        rilanciati.append(nome)
    return rilanciati


def installa(agenti: Path | None = None, lancia=subprocess.run) -> Path:
    agenti = agenti or Path.home() / "Library" / "LaunchAgents"
    agenti.mkdir(parents=True, exist_ok=True)
    arrivo = agenti / f"{ETICHETTA}.plist"
    registro = str(Path.home() / "Library" / "Logs" / "ai-software-house-mutazioni-notte.log")
    with open(arrivo, "wb") as aperto:
        plistlib.dump({"Label": ETICHETTA, "ProgramArguments": [_python(), str(Path(__file__).resolve())],
                       "WorkingDirectory": str(CASA), "StartCalendarInterval": {"Hour": 1, "Minute": 30},
                       "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"},
                       "StandardOutPath": registro, "StandardErrorPath": registro}, aperto)
    dominio = f"gui/{os.getuid()}"
    lancia(["launchctl", "bootout", f"{dominio}/{ETICHETTA}"], capture_output=True, check=False)
    lancia(["launchctl", "bootstrap", dominio, str(arrivo)], check=True)
    return arrivo


def main(argv: list[str]) -> int:
    if argv == ["--installa"]:
        try:
            print(f"Installato: {installa()}")
        except (OSError, subprocess.CalledProcessError) as errore:
            print(f"Installazione non riuscita: {errore}")
            return 1
        return 0
    if ferma := ferma_tutto.motivo(REGISTRO.parent):
        print(f"Stanotte non controllo niente: {ferma}.")
        return 0
    giro()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
