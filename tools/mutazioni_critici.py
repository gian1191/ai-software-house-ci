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

import ast
import datetime
import fnmatch
import io
import json
import os
import plistlib
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tokenize
import zlib
from pathlib import Path
from typing import NamedTuple

from tools import ambiente_pulito, ferma_tutto, notifica_esito, recinto

RADICE = Path(__file__).resolve().parent.parent
RAPPORTO = RADICE / "runs" / "mutazioni-critici.json"
ETICHETTA = "com.ai-software-house.mutazioni-critici"
CRITICI = ("tools/rami_protetti.py", "tools/ramo_base.py", "tools/land_checks.py", "tools/promuovi.py",
           "tools/non_rompere.py", "tools/fix_con_prova.py", "tools/sonar_copertura.py", "tools/pulizia_automatica.py")
QUANTE, SOGLIA, LIMITE, LIMITE_BASE = 8, 0.6, 600, 300  # mutazioni per modulo, quota minima scoperta, secondi massimi
ORE_NOTTE = range(0, 7)
ESCLUSE = ("runs", "work", ".venv", "venv", "node_modules", "riferimenti", "skills-sorgenti", "__pycache__")
# i file con le chiavi non finiscono nella copia: lì non servono, e il recinto ne vieta la lettura, così le prove che
# caricano `.env` morivano prima di partire. `.env.example` sta su GitHub e resta.
CHIAVI = (".env", ".env.*", "*.env", *(f"*.{e}" for e in recinto.ESTENSIONI_DELLE_CHIAVI))
CONTRARI = {"==": "!=", "!=": "==", "<": ">=", ">=": "<", ">": "<=", "<=": ">", "and": "or", "or": "and",
            "True": "False", "False": "True", "in": "not in"}
# opzioni dei comandi: le prove li sostituiscono con dei finti, quindi nessuna prova può vedere un cambio lì
OPZIONI = frozenset({"check", "capture_output", "text", "timeout"})
# lo stesso di tools/hooks/copertura_notte.py: launchd parte con un elenco corto e non trova né gli avvisi né `node`
PERCORSO = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
_CADUTA = re.compile(r"^(?:FAIL|ERROR): (\S+) \((\S+)\)", re.MULTILINE)


class Mutazione(NamedTuple):
    modulo: str
    riga: int
    colonna: int
    prima: str


def _opzioni(testo: str) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    """Dove stanno, nel testo, i valori di `check=`, `capture_output=`, `text=`, `timeout=` di una chiamata."""
    try:
        albero = ast.parse(testo)
    except SyntaxError:
        return []
    return [((v.lineno, v.col_offset), (v.end_lineno or v.lineno, v.end_col_offset or v.col_offset))
            for nodo in ast.walk(albero) if isinstance(nodo, ast.Call)
            for v in (k.value for k in nodo.keywords if k.arg in OPZIONI)]


def punti(testo: str, modulo: str) -> list[Mutazione]:
    """I posti dove si può rovesciare qualcosa (solo codice: mai testo, commenti o `__name__`)."""
    try:
        pezzi = list(tokenize.generate_tokens(io.StringIO(testo).readline))
    except (tokenize.TokenError, SyntaxError):
        return []
    escluse = _opzioni(testo)

    def in_un_opzione(p) -> bool:
        qui = (p.start[0], len(p.line[:p.start[1]].encode("utf-8")))  # ast conta in byte
        return any(inizio <= qui < fine for inizio, fine in escluse)

    return [Mutazione(modulo, p.start[0], p.start[1], p.string) for p in pezzi
            if p.type in (tokenize.OP, tokenize.NAME) and p.string in CONTRARI and "__name__" not in p.line
            and not (p.string == "in" and p.line.lstrip().startswith("for ")) and not in_un_opzione(p)]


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


def _lancia(prove: list[str], copia: Path, limite: float) -> subprocess.CompletedProcess:
    """Le prove nel recinto (K46), con l'ambiente pulito e la casa finta come HOME: niente chiavi del computer.
    Se il recinto manca alza recinto.RecintoMancante."""
    with recinto.chiuso([sys.executable, "-m", "unittest", *prove], copia) as dentro:
        # niente .pyc: una mutazione della stessa lunghezza, scritta nello stesso secondo, userebbe il codice vecchio
        return subprocess.run(dentro.argv, cwd=copia, capture_output=True, text=True, errors="replace", check=False,
                              timeout=limite,
                              env={**ambiente_pulito.ambiente(dentro.casa_finta), "PYTHONDONTWRITEBYTECODE": "1"})


def le_prove_passano(prove: list[str], copia: Path, limite: float = LIMITE) -> bool:
    try:
        return _lancia(prove, copia, limite).returncode == 0
    except (subprocess.TimeoutExpired, recinto.RecintoMancante):
        return False


def prove_cadute(uscita: str, massimo: int = 5) -> list[str]:
    """I nomi interi delle prime prove fallite o in errore, dalle righe `FAIL:` e `ERROR:` di unittest."""
    nomi = [dove if dove.endswith("." + nome) else f"{dove}.{nome}" for nome, dove in _CADUTA.findall(uscita)]
    return list(dict.fromkeys(nomi))[:massimo]


def base(prove: list[str], copia: Path, limite: float = LIMITE_BASE) -> tuple[str, list[str]]:
    """Le prove prima di ogni cambio: ("", []) se passano; se no il motivo («rosse», «lente» o «non partite: …»)
    e le prime cadute."""
    try:
        esito = _lancia(prove, copia, limite)
    except subprocess.TimeoutExpired:
        return "lente", []
    except recinto.RecintoMancante as errore:  # K46: senza recinto le prove non partono
        return f"non eseguito: {errore}", []
    if esito.returncode == 0:
        return "", []
    cadute = prove_cadute(esito.stderr)
    if cadute:
        return "rosse", cadute
    # nessuna prova caduta: Python si è fermato prima; l'ultima riga dell'errore dice perché
    ultima = next((r.strip() for r in reversed(esito.stderr.splitlines()) if r.strip()), "nessun errore scritto")
    return f"non partite: codice {esito.returncode}, {ultima[:300]}", []


def _da_non_copiare(cartella: str, nomi: list[str]) -> set[str]:
    """Le cartelle escluse e i file con le chiavi, anche scritti con le maiuscole."""
    chiavi = {n for n in nomi if n.lower() != ".env.example" and any(fnmatch.fnmatch(n.lower(), c) for c in CHIAVI)}
    return chiavi | set(shutil.ignore_patterns(*ESCLUSE)(cartella, nomi))


def copia_repo(radice: Path, arrivo: Path) -> None:
    # `copy` e non `copy2`: i file della copia nascono con la data di adesso. Con la data vecchia il Mac, che ogni notte
    # toglie dalla cartella provvisoria ciò che è fermo da 3 giorni, li cancellava a metà giro (S29)
    shutil.copytree(radice, arrivo, symlinks=True, ignore=_da_non_copiare, copy_function=shutil.copy)


def prova_modulo(copia: Path, modulo: str, giorno: datetime.date, quante: int = QUANTE,
                 limite_base: float = LIMITE_BASE) -> dict:
    """Esito di un modulo: quante mutazioni valide, quante scoperte dalle prove, quali sono sopravvissute."""
    percorso = copia / modulo
    originale = percorso.read_text(encoding="utf-8")
    prove = prove_del(modulo, copia)
    esito: dict = {"provate": 0, "scoperte": 0, "vive": [], "prove": len(prove), "base_rossa": False,
                   "base_motivo": "", "base_prove": [], "righe_scoperte": [], "testi_vivi": []}
    if not prove:
        return esito
    inizio = time.monotonic()
    motivo, cadute = base(prove, copia, limite_base)
    if motivo:  # già rosse o troppo lente senza mutazioni: non si può misurare, ma il rapporto dice perché
        esito.update(base_rossa=True, base_motivo=motivo, base_prove=cadute)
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
            esito["testi_vivi"].append(f"{m.riga}: {originale.split(chr(10))[m.riga - 1].strip()}")
        else:
            esito["scoperte"] += 1
            esito["righe_scoperte"].append(m.riga)
    return esito


def righe_vive(esito: dict) -> set[int]:
    """Le righe del programma dove almeno un cambio è passato: ognuna una volta sola."""
    return {int(v.split(":")[1]) for v in esito.get("vive", [])}


def sotto_soglia(esito: dict) -> bool:
    """Stanotte le prove si accorgono di meno della quota minima di righe (anche: prove mancanti o già rosse)."""
    if not esito["prove"] or esito["base_rossa"]:
        return True
    vive = righe_vive(esito)
    # i rapporti vecchi non hanno le righe scoperte: resta il numero dei cambi
    scoperte = len(set(esito["righe_scoperte"]) - vive) if "righe_scoperte" in esito else esito["scoperte"]
    return scoperte < SOGLIA * (scoperte + len(vive))


def debole(esito: dict, prima: dict | None) -> bool:
    """Vero solo se si ripete: sotto soglia due notti di fila, oppure la stessa riga passa due notti."""
    if prima is None:
        return False
    if set(esito.get("testi_vivi", [])) & set(prima.get("testi_vivi", [])):
        return True
    return sotto_soglia(esito) and sotto_soglia(prima)


def notte_prima(rapporto: Path, giorno: datetime.date) -> dict:
    """Gli esiti di ieri dal rapporto; se il giro di oggi è già stato fatto, quelli di ieri che si era tenuto."""
    try:
        vecchio = json.loads(rapporto.read_text(encoding="utf-8"))
        if vecchio["giorno"] == giorno.isoformat():
            return dict(vecchio.get("prima", {}))
        if vecchio["giorno"] == (giorno - datetime.timedelta(days=1)).isoformat():
            return dict(vecchio["moduli"])
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {}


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
    prima = notte_prima(rapporto, giorno)
    deboli = [m for m, e in esiti.items() if debole(e, prima.get(m))]
    risultato = {"giorno": giorno.isoformat(), "moduli": esiti, "deboli": deboli, "prima": prima}
    rapporto.parent.mkdir(parents=True, exist_ok=True)
    rapporto.write_text(json.dumps(risultato, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return risultato


def _nomi(moduli: list[str]) -> str:
    return ", ".join(Path(m).stem for m in moduli)


def _avviso_base(rosse: list[str], esiti: dict) -> str:
    """Le prime due righe per i pezzi le cui prove non passano già prima dei cambi."""
    prima = next((p for m in rosse for p in esiti[m].get("base_prove", [])), "")
    motivi = [esiti[m].get("base_motivo", "") for m in rosse]
    if all(motivo.startswith("non eseguito") for motivo in motivi):  # K46: il recinto mancava
        perche = "stanotte non sono partite, il recinto mancava"
    elif all(motivo == "lente" for motivo in motivi):
        perche = "stanotte ci hanno messo troppo tempo"
    elif all(motivo.startswith("non partite") for motivo in motivi):
        perche = "stanotte si sono fermate prima di partire"
    else:
        perche = "stanotte erano rosse già prima dei miei cambi"
    coda = f": {prima.rsplit('.', 1)[-1]}" if prima else ""
    return f"Le prove di {_nomi(rosse)} non passano di notte{coda}\nPerché: {perche}"


def _avviso_deboli(deboli: list[str], esiti: dict) -> str:
    """Le prime due righe per i pezzi con prove da rinforzare."""
    righe = sum(len(righe_vive(esiti.get(m, {}))) for m in deboli)
    if righe:
        quante = "1 riga" if righe == 1 else f"{righe} righe"
        perche = f"stanotte ho cambiato apposta {quante} e le prove non se ne sono accorte"
    else:
        perche = f"per {'quel pezzo' if len(deboli) == 1 else 'quei pezzi'} le prove mancano"
    return f"Prove da rinforzare: {_nomi(deboli)}\nPerché: {perche}"


def avvisa(risultato: dict) -> None:
    """Avvisi su tre righe (quale pezzo, perché, cosa fare), solo se serve: uno per le prove che non passano
    già prima dei cambi, uno per quelle da rinforzare."""
    esiti = risultato["moduli"]
    rosse = [m for m in risultato["deboli"] if esiti.get(m, {}).get("base_rossa")]
    deboli = [m for m in risultato["deboli"] if m not in rosse]
    fare = f"Tu: niente, l'elenco è in runs/{RAPPORTO.name}"
    for testo in ([_avviso_base(rosse, esiti)] if rosse else []) + ([_avviso_deboli(deboli, esiti)] if deboli else []):
        notifica_esito.manda("Casa: prove sulle prove", f"{testo}\n{fare}")  # non solleva mai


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
        "EnvironmentVariables": {"PATH": PERCORSO},
        "StandardOutPath": str(casa / "Library" / "Logs" / "ai-software-house-mutazioni.log"),
        "StandardErrorPath": str(casa / "Library" / "Logs" / "ai-software-house-mutazioni.log"),
    }))
    # il Mac tiene in memoria il lavoro già caricato: prima si toglie, poi si rimette, se no resta la versione vecchia
    dominio = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", f"{dominio}/{ETICHETTA}"], check=False, capture_output=True)
    subprocess.run(["launchctl", "bootstrap", dominio, str(percorso)], check=True, capture_output=True)
    return percorso


def base_in_parole(esito: dict) -> str:
    """Per il riassunto a schermo: perché le prove di un pezzo non passano già prima dei cambi."""
    if not esito["base_rossa"]:
        return ""
    cadute = ", ".join(esito.get("base_prove", []))
    return f"  (prove {esito.get('base_motivo') or 'rosse o lente'} già prima dei cambi{': ' + cadute if cadute else ''})"


def main(argv: list[str]) -> int:
    if argv[:1] == ["--installa"]:
        try:
            print(f"Installato: {installa()}")
        except (OSError, subprocess.CalledProcessError) as errore:
            print(f"NON installato: il Mac non ha caricato il lavoro notturno ({errore})")
            return 1
        return 0
    if argv[:1] != ["--forza"] and datetime.datetime.now().hour not in ORE_NOTTE:
        print("Non è notte: niente da fare (usa --forza per lanciarlo ora).")
        return 0
    if ferma := ferma_tutto.motivo():
        print(f"Niente prove stanotte: {ferma}.")
        return 0
    risultato = giro()
    for modulo, e in risultato["moduli"].items():
        giudizio = "  DEBOLE" if modulo in risultato["deboli"] else "  sotto soglia, riguardo domani" if sotto_soglia(e) else ""
        print(f"{modulo:34s} scoperte {e['scoperte']}/{e['provate']}" + giudizio + base_in_parole(e))
        for v in e["vive"]:
            print(f"  passa lo stesso: {v}")
    avvisa(risultato)
    return 1 if risultato["deboli"] else 0  # 1 = qualche modulo ha prove deboli: si vede nel registro del lavoro


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
