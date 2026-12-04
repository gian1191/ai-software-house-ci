"""Parte della regola «copertura al 100%»: mutazioni a campione, fatte da noi e non dal progetto.

Il rapporto di copertura di un linguaggio dichiarato lo scrive il progetto: qui invece si rovescia un
confronto o un valore nel codice, si rilanciano le prove e si guarda solo se falliscono. Si lavora su una
copia, così il progetto non resta mai modificato. Per ogni linguaggio le prove devono accorgersi di
almeno il 60% delle mutazioni. Solo libreria standard.
"""
from __future__ import annotations

import io
import os
import random
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import time
import tokenize
import zlib
from itertools import zip_longest
from pathlib import Path
from typing import NamedTuple

QUANTE, SOGLIA = 20, 0.6
TEMPO_TOTALE = 240.0  # secondi: oltre si giudica sul campione già provato (almeno uno per linguaggio)
COLLEGATE = ("node_modules", ".venv", "venv")  # dipendenze: nella copia si collegano, non si copiano
CONTRARI = {"==": "!=", "!=": "==", "===": "!==", "!==": "===", "<": ">=", ">=": "<", ">": "<=", "<=": ">",
            "&&": "||", "||": "&&", "and": "or", "or": "and", "true": "false", "false": "true",
            "True": "False", "False": "True", "-eq": "-ne", "-ne": "-eq", "-lt": "-ge", "-ge": "-lt",
            "-gt": "-le", "-le": "-gt", "-z": "-n", "-n": "-z"}
# I confronti si cercano solo tra spazi: così non si toccano generici, frecce e opzioni.
GENERICO = re.compile(r"(?<= )(?:===|!==|==|!=|<=|>=|<|>)(?= )|&&|\|\||\b(?:true|false|True|False)\b")
SHELL = re.compile(r"(?<= )(?:==|!=|-eq|-ne|-lt|-ge|-gt|-le|-z|-n)(?= )|&&|\|\||\b(?:true|false)\b")
MASCHERA = re.compile(r"\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|//.*|/\*.*?\*/|(?<!\S)#.*")


class Mutazione(NamedTuple):
    nome: str
    riga: int
    colonna: int
    prima: str


class Linguaggio(NamedTuple):
    nome: str
    file: list[str]
    compila: str | None = None  # comando facoltativo: se fallisce, la mutazione non conta


def _punti_python(testo: str) -> list[tuple[int, int, str]]:
    try:
        pezzi = list(tokenize.generate_tokens(io.StringIO(testo).readline))
    except (tokenize.TokenError, SyntaxError):
        return []
    return [(p.start[0], p.start[1], p.string) for p in pezzi
            if p.type in (tokenize.OP, tokenize.NAME) and p.string in CONTRARI and "__name__" not in p.line]


def _punti_testo(testo: str, cerca: re.Pattern) -> list[tuple[int, int, str]]:
    punti = []
    for numero, riga in enumerate(testo.split("\n"), 1):
        if riga.lstrip().startswith(("#", "*", "/*", "//")):
            continue
        pulita = MASCHERA.sub(lambda m: "_" * len(m[0]), riga)
        punti += [(numero, m.start(), m[0]) for m in cerca.finditer(pulita)]
    return punti


def punti(radice: Path, nome: str) -> list[Mutazione]:
    testo = _leggi(radice / nome)
    estensione = Path(nome).suffix.lower()
    if estensione == ".py":
        trovati = _punti_python(testo)
    else:
        trovati = _punti_testo(testo, SHELL if estensione in ("", ".sh", ".bash") else GENERICO)
    return [Mutazione(nome, *p) for p in trovati]


def _leggi(percorso: Path) -> str:
    with open(percorso, encoding="utf-8", errors="surrogateescape", newline="") as aperto:
        return aperto.read()


def _scrivi(percorso: Path, testo: str) -> None:
    with open(percorso, "w", encoding="utf-8", errors="surrogateescape", newline="") as aperto:
        aperto.write(testo)


def muta(testo: str, m: Mutazione) -> str:
    righe = testo.split("\n")
    riga = righe[m.riga - 1]
    righe[m.riga - 1] = riga[:m.colonna] + CONTRARI[m.prima] + riga[m.colonna + len(m.prima):]
    return "\n".join(righe)


def toccati(radice: Path) -> set[str]:
    """File cambiati rispetto al ramo principale: si mutano per primi. Vuoto se git non lo sa dire."""
    def git(*argomenti: str) -> str:
        esito = subprocess.run(["git", *argomenti], cwd=radice, capture_output=True, text=True, check=False)
        return esito.stdout.strip() if esito.returncode == 0 else ""

    base = git("merge-base", "HEAD", "origin/HEAD") or git("merge-base", "HEAD", "origin/main")
    return set(git("diff", "--name-only", "--relative", base or "HEAD").splitlines())


def campione(radice: Path, linguaggi: list[Linguaggio], quante: int = QUANTE) -> list[tuple[Linguaggio, Mutazione]]:
    """A turno tra i linguaggi; la scelta dipende solo dal codice, così rilanciare dà lo stesso esito."""
    cambiati = toccati(radice)
    file_scelte = []
    for linguaggio in linguaggi:
        tutti = [m for nome in linguaggio.file for m in punti(radice, nome)]
        seme = zlib.crc32("".join(_leggi(radice / n) for n in linguaggio.file).encode("utf-8", "surrogateescape"))
        random.Random(seme).shuffle(tutti)
        tutti.sort(key=lambda m: m.nome not in cambiati)
        file_scelte.append([(linguaggio, m) for m in tutti])
    a_turno = [voce for giro in zip_longest(*file_scelte) for voce in giro if voce]
    return a_turno[:quante]


def passa(comandi: list[list[str]], cartella: Path, ambiente: dict, limite: float) -> bool:
    """Vero se tutti i comandi finiscono bene entro il limite; chi lo supera viene ucciso con i suoi figli."""
    scadenza = time.monotonic() + limite
    for comando in comandi:
        try:
            processo = subprocess.Popen(comando, cwd=cartella, env=ambiente, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            return False
        try:
            if processo.wait(max(scadenza - time.monotonic(), 0.1)):
                return False
        except subprocess.TimeoutExpired:
            os.killpg(processo.pid, signal.SIGKILL)
            processo.wait()
            return False
    return True


def _copia(radice: Path, arrivo: Path) -> None:
    shutil.copytree(radice, arrivo, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", *COLLEGATE))
    for nome in COLLEGATE:
        if (radice / nome).is_dir():
            (arrivo / nome).symlink_to((radice / nome).resolve(), target_is_directory=True)


def _compila(m: Mutazione, testo: str, linguaggio: Linguaggio, copia: Path, ambiente: dict) -> bool:
    """Falso se il file mutato non è nemmeno valido: una prova rossa per questo non dimostra niente."""
    if linguaggio.compila:
        return passa([shlex.split(linguaggio.compila)], copia, ambiente, 120)
    if m.nome.endswith(".py"):
        try:
            compile(testo, m.nome, "exec")
        except SyntaxError:
            return False
    return True


def _prova_una(copia: Path, linguaggio: Linguaggio, m: Mutazione, comandi: list[list[str]],
               ambiente: dict, limite: float) -> bool | None:
    """Vero se le prove si accorgono della mutazione, falso se passano lo stesso, None se non conta."""
    percorso = copia / m.nome
    originale = _leggi(percorso)
    mutato = muta(originale, m)
    _scrivi(percorso, mutato)
    try:
        if not _compila(m, mutato, linguaggio, copia, ambiente):
            return None
        return not passa(comandi, copia, ambiente, limite)
    finally:
        _scrivi(percorso, originale)


def giudica(esiti: dict[str, list[tuple[Mutazione, bool]]]) -> list[str]:
    mancanti = []
    for nome, prove in esiti.items():
        vive = [m for m, scoperta in prove if not scoperta]
        if len(prove) - len(vive) >= SOGLIA * len(prove):
            continue
        mancanti.append(f"mutazioni {nome}: le prove si accorgono solo di {len(prove) - len(vive)} su {len(prove)}"
                        f" (ne serve il {SOGLIA:.0%}); aggiungi controlli sui risultati")
        mancanti += [f"{m.nome}:{m.riga}: cambiando «{m.prima}» in «{CONTRARI[m.prima]}» le prove passano lo stesso"
                     for m in vive]
    return mancanti


def verifica(radice: Path, linguaggi: list[Linguaggio], comandi: list[list[str]], prepara: list[list[str]],
             ambiente: dict) -> list[str]:
    """Cosa manca secondo le mutazioni a campione (elenco vuoto: le prove controllano davvero)."""
    scelte = campione(radice, linguaggi)
    if not scelte:
        return []
    with tempfile.TemporaryDirectory() as cartella:
        copia = Path(cartella) / "copia"
        _copia(radice, copia)
        inizio = time.monotonic()
        if not (passa(prepara, copia, ambiente, 600) and passa(comandi, copia, ambiente, 600)):
            return ["mutazioni: le prove non passano su una copia pulita del progetto (percorsi assoluti o file "
                    "esclusi da git?)"]
        limite = 10 + 3 * (time.monotonic() - inizio)
        esiti: dict[str, list[tuple[Mutazione, bool]]] = {}
        for linguaggio, m in scelte:
            if linguaggio.nome in esiti and time.monotonic() - inizio > TEMPO_TOTALE:
                continue
            scoperta = _prova_una(copia, linguaggio, m, comandi, ambiente, limite)
            if scoperta is not None:
                esiti.setdefault(linguaggio.nome, []).append((m, scoperta))
    print(f"mutazioni a campione: {sum(s for p in esiti.values() for _, s in p)} scoperte su "
          f"{sum(map(len, esiti.values()))}")
    return giudica(esiti)
