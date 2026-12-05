#!/usr/bin/env python3
"""Prove sulle prove, solo di notte: nei moduli critici si rovescia un confronto e si guarda se le prove se ne accorgono.

Si lavora su una copia del repo (mai sul checkout vero). Per ogni modulo critico si provano alcune mutazioni
(un `==` diventa `!=`, un `and` diventa `or`...) e si rilanciano solo le prove che nominano quel modulo: se
passano lo stesso, la prova non controlla quella riga. Ogni notte la scelta cambia. Nessun modello, solo libreria
standard.

Uso:  python -m tools.mutazioni_critici             # il giro (fuori dall'orario notturno non fa niente)
      python -m tools.mutazioni_critici --forza     # il giro subito
      python -m tools.mutazioni_critici --installa  # mette il lavoro notturno nel Mac (launchd)
"""
from __future__ import annotations

import datetime
import io
import json
import os
import plistlib
import random
import shutil
import subprocess
import sys
import tempfile
import time
import tokenize
import zlib
from pathlib import Path
from typing import NamedTuple

from tools import notifica_mac

RADICE = Path(__file__).resolve().parent.parent
RAPPORTO = RADICE / "runs" / "mutazioni-critici.json"
ETICHETTA = "com.ai-software-house.mutazioni-critici"
CRITICI = ("tools/rami_protetti.py", "tools/ramo_base.py", "tools/land_checks.py", "tools/promuovi.py",
           "tools/non_rompere.py", "tools/fix_con_prova.py", "tools/sonar_copertura.py", "tools/pulizia_automatica.py")
QUANTE, SOGLIA, LIMITE, LIMITE_BASE = 8, 0.6, 600, 300  # mutazioni per modulo, quota minima scoperta, secondi massimi
ORE_NOTTE = range(0, 7)
ESCLUSE = ("runs", "work", ".venv", "venv", "node_modules", "riferimenti", "skills-sorgenti", "__pycache__")
CONTRARI = {"==": "!=", "!=": "==", "<": ">=", ">=": "<", ">": "<=", "<=": ">", "and": "or", "or": "and",
            "True": "False", "False": "True", "in": "not in"}


class Mutazione(NamedTuple):
    modulo: str
    riga: int
    colonna: int
    prima: str


def punti(testo: str, modulo: str) -> list[Mutazione]:
    """I posti dove si può rovesciare qualcosa (solo codice: mai testo, commenti o `__name__`)."""
    try:
        pezzi = list(tokenize.generate_tokens(io.StringIO(testo).readline))
    except (tokenize.TokenError, SyntaxError):
        return []
    return [Mutazione(modulo, p.start[0], p.start[1], p.string) for p in pezzi
            if p.type in (tokenize.OP, tokenize.NAME) and p.string in CONTRARI and "__name__" not in p.line
            and not (p.string == "in" and p.line.lstrip().startswith("for "))]


def muta(testo: str, m: Mutazione) -> str:
    righe = testo.split("\n")
    riga = righe[m.riga - 1]
    righe[m.riga - 1] = riga[:m.colonna] + CONTRARI[m.prima] + riga[m.colonna + len(m.prima):]
    return "\n".join(righe)


def campione(testo: str, modulo: str, giorno: datetime.date, quante: int = QUANTE) -> list[Mutazione]:
    """Una scelta che cambia ogni giorno e, in un giorno, resta la stessa se il codice non cambia."""
    tutti = punti(testo, modulo)
    random.Random(zlib.crc32(testo.encode("utf-8")) + giorno.toordinal()).shuffle(tutti)
    return tutti[:quante]


def prove_del(modulo: str, radice: Path) -> list[str]:
    nome = Path(modulo).stem
    return sorted(f"tests.{p.stem}" for p in (radice / "tests").glob("test_*.py")
                  if nome in p.read_text(encoding="utf-8", errors="replace"))


def le_prove_passano(prove: list[str], copia: Path, limite: float = LIMITE) -> bool:
    try:
        # niente .pyc: una mutazione della stessa lunghezza, scritta nello stesso secondo, userebbe il codice vecchio
        esito = subprocess.run([sys.executable, "-m", "unittest", *prove], cwd=copia, capture_output=True, check=False,
                               timeout=limite, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    except subprocess.TimeoutExpired:
        return False
    return esito.returncode == 0


def copia_repo(radice: Path, arrivo: Path) -> None:
    shutil.copytree(radice, arrivo, symlinks=True, ignore=shutil.ignore_patterns(*ESCLUSE))


def prova_modulo(copia: Path, modulo: str, giorno: datetime.date, quante: int = QUANTE) -> dict:
    """Esito di un modulo: quante mutazioni valide, quante scoperte dalle prove, quali sono sopravvissute."""
    percorso = copia / modulo
    originale = percorso.read_text(encoding="utf-8")
    prove = prove_del(modulo, copia)
    esito: dict = {"provate": 0, "scoperte": 0, "vive": [], "prove": len(prove), "base_rossa": False}
    if not prove:
        return esito
    inizio = time.monotonic()
    if not le_prove_passano(prove, copia, LIMITE_BASE):
        esito["base_rossa"] = True  # già rosse o troppo lente senza mutazioni: non si può misurare
        return esito
    limite = 10 + 3 * (time.monotonic() - inizio)  # una mutazione può far girare il codice all'infinito
    for m in campione(originale, modulo, giorno, quante):
        mutato = muta(originale, m)
        try:
            compile(mutato, modulo, "exec")
        except SyntaxError:
            continue
        percorso.write_text(mutato, encoding="utf-8")
        try:
            passano = le_prove_passano(prove, copia, limite)
        finally:
            percorso.write_text(originale, encoding="utf-8")
        esito["provate"] += 1
        if passano:
            esito["vive"].append(f"{modulo}:{m.riga}: «{m.prima}» → «{CONTRARI[m.prima]}»")
        else:
            esito["scoperte"] += 1
    return esito


def debole(esito: dict) -> bool:
    """Vero se le prove si accorgono di meno della quota minima (nessuna prova o prove già rosse = debole)."""
    if not esito["prove"] or esito["base_rossa"]:
        return True
    return esito["scoperte"] < SOGLIA * esito["provate"]


def giro(radice: Path = RADICE, giorno: datetime.date | None = None, moduli: tuple[str, ...] = CRITICI,
         rapporto: Path = RAPPORTO) -> dict:
    giorno = giorno or datetime.date.today()
    esiti = {}
    with tempfile.TemporaryDirectory() as cartella:
        copia = Path(cartella) / "copia"
        copia_repo(radice, copia)
        for modulo in moduli:
            if (copia / modulo).is_file():
                esiti[modulo] = prova_modulo(copia, modulo, giorno)
    deboli = [m for m, e in esiti.items() if debole(e)]
    risultato = {"giorno": giorno.isoformat(), "moduli": esiti, "deboli": deboli}
    rapporto.parent.mkdir(parents=True, exist_ok=True)
    rapporto.write_text(json.dumps(risultato, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return risultato


def avvisa(risultato: dict) -> None:
    """Notifica del Mac se qualche modulo critico ha prove che non controllano (niente se osascript manca)."""
    if not risultato["deboli"]:
        return
    testo = f"Prove deboli in {len(risultato['deboli'])} moduli critici: vedi runs/mutazioni-critici.json"
    try:
        notifica_mac.manda(["osascript", "-e", f'display notification "{testo}" with title "Casa: prove sulle prove"'],
                           check=False, capture_output=True)
    except OSError:
        pass


def installa(radice: Path = RADICE, casa: Path | None = None) -> Path:
    """Mette il giro nel Mac alle 02:30 ogni notte; se il Mac dormiva e launchd recupera di giorno, non parte."""
    casa = casa or Path.home()
    percorso = casa / "Library" / "LaunchAgents" / f"{ETICHETTA}.plist"
    percorso.parent.mkdir(parents=True, exist_ok=True)
    venv = radice / ".venv" / "bin" / "python"
    comando = [str(venv if venv.exists() else sys.executable), "-m", "tools.mutazioni_critici"]
    percorso.write_bytes(plistlib.dumps({
        "Label": ETICHETTA, "ProgramArguments": comando, "WorkingDirectory": str(radice),
        "StartCalendarInterval": {"Hour": 2, "Minute": 30},
        "StandardOutPath": str(casa / "Library" / "Logs" / "ai-software-house-mutazioni.log"),
        "StandardErrorPath": str(casa / "Library" / "Logs" / "ai-software-house-mutazioni.log"),
    }))
    subprocess.run(["launchctl", "load", "-w", str(percorso)], check=False, capture_output=True)
    return percorso


def main(argv: list[str]) -> int:
    if argv[:1] == ["--installa"]:
        print(f"Installato: {installa()}")
        return 0
    if argv[:1] != ["--forza"] and datetime.datetime.now().hour not in ORE_NOTTE:
        print("Non è notte: niente da fare (usa --forza per lanciarlo ora).")
        return 0
    risultato = giro()
    for modulo, e in risultato["moduli"].items():
        print(f"{modulo:34s} scoperte {e['scoperte']}/{e['provate']}" + ("  DEBOLE" if debole(e) else "")
              + ("  (prove rosse o lente senza mutazioni)" if e["base_rossa"] else ""))
        for v in e["vive"]:
            print(f"  passa lo stesso: {v}")
    avvisa(risultato)
    return 1 if risultato["deboli"] else 0  # 1 = qualche modulo ha prove deboli: si vede nel registro del lavoro


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
