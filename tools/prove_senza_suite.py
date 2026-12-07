"""Scelta delle prove per land e promozione: sul Mac mai la suite intera (quella la fa GitHub su sviluppo).

Per ogni file cambiato partono le prove che lo nominano, più i controlli rapidi (tools/prove_di_regola.py);
se resta posto, anche le prove dei moduli che importano il file cambiato (chi lo usa può rompersi con lui):
  - file Python senza prove: ferma tutto e lo dice;
  - altro file (.sh, .txt, .plist...) senza prove: si segnala e si va avanti; i .md si ignorano;
  - oltre MASSIMO prove mirate ne parte solo una parte, almeno una per ogni file finché ci stanno.
"""
from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from tools import prove_di_regola

MASSIMO = 60
CARTELLE_SALTATE = {".git", ".venv", "venv", "node_modules", "runs", "work", "__pycache__"}
SENZA_NOME = {"__init__.py", "__main__.py"}  # come vicini darebbero «tools» o «__main__», parole che hanno quasi tutte le prove


@dataclass
class Scelta:
    moduli: list[str] = field(default_factory=list)  # mirate (entro MASSIMO) e controlli rapidi
    bloccanti: list[str] = field(default_factory=list)  # file Python senza prove
    senza_prove: list[str] = field(default_factory=list)  # altri file senza prove: solo segnalati
    tagliate: int = 0  # prove mirate lasciate a GitHub
    dai_vicini: list[str] = field(default_factory=list)  # prove scelte perché nominano chi importa il file
    illeggibili: list[str] = field(default_factory=list)  # file .py saltati nella ricerca dei vicini

    def motivo_blocco(self) -> str | None:
        if not self.bloccanti:
            return None
        return f"file Python senza prove (scrivi una prova che li nomina): {', '.join(self.bloccanti)}"

    def righe(self, pacchetto: str = "tests") -> list[str]:
        """Il rapporto a schermo."""
        elenco = " ".join(f"{pacchetto}.{m}" for m in self.moduli) or "nessuno"
        righe = [f"Test mirati ({len(self.moduli)}): {elenco}"]
        if self.dai_vicini:
            righe.append(f"Prove di chi lo usa ({len(self.dai_vicini)}): {', '.join(self.dai_vicini)}")
        if self.illeggibili:
            righe.append(f"File saltati perché non si leggono: {', '.join(self.illeggibili)}")
        if self.tagliate:
            righe.append(f"Prove scelte solo in parte: {self.tagliate} lasciate a GitHub (limite {MASSIMO}).")
        if self.senza_prove:
            righe.append(f"Senza prove (non fermano): {', '.join(self.senza_prove)}")
        if motivo := self.motivo_blocco():
            righe.append(f"ATTENZIONE: {motivo}")
        return righe


def _nomi(percorso: Path) -> list[str]:
    """Le parole con cui una prova può nominare il file."""
    if percorso.name == "__init__.py":
        return [percorso.parent.name or "__init__"]
    if percorso.suffix == ".py":
        return [percorso.stem]
    nomi = [percorso.name]
    if re.search(r"[_.-]", percorso.stem.strip(".")):  # nome abbastanza preciso anche senza estensione
        nomi.append(percorso.stem)
    return nomi


def _prove_del_file(cartella: str, percorso: str, testi: dict[str, str]) -> list[str]:
    p = Path(percorso)
    if p.parent.as_posix() == cartella and p.name.startswith("test_") and p.suffix == ".py":
        return [p.stem] if p.stem in testi else []  # una prova tolta non si lancia
    parole = re.compile("|".join(rf"(?<!\w){re.escape(n)}(?!\w)" for n in _nomi(p)))
    return [nome for nome, testo in testi.items() if parole.search(testo)]


def _nome_modulo(percorso: Path) -> str:
    parti = list(percorso.with_suffix("").parts)
    if parti and parti[-1] == "__init__":
        parti.pop()
    return ".".join(parti)


def _importati(testo: str) -> set[str]:
    """I moduli che un file importa (`import a.b`, `from a import b` dà `a` e `a.b`)."""
    try:
        albero = ast.parse(testo)
    except (SyntaxError, ValueError):
        return set()
    nomi: set[str] = set()
    for nodo in ast.walk(albero):
        if isinstance(nodo, ast.Import):
            nomi.update(a.name for a in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and not nodo.level:
            nomi.add(nodo.module)
            nomi.update(f"{nodo.module}.{a.name}" for a in nodo.names)
    return nomi


def _indice_import(worktree: Path, cartella: str, saltati: list[str] | None = None) -> dict[str, set[str]]:
    """Per ogni file Python del progetto (prove escluse), i moduli che importa. Chi non si legge finisce in `saltati`."""
    indice: dict[str, set[str]] = {}
    for radice, dirs, files in os.walk(worktree):
        dirs[:] = sorted(d for d in dirs if d not in CARTELLE_SALTATE and not d.startswith("."))
        base = Path(radice)
        if base == worktree / cartella:
            dirs[:] = []
            continue
        for nome in sorted(files):
            if nome.endswith(".py"):
                file = base / nome
                relativo = file.relative_to(worktree).as_posix()
                try:
                    testo = file.read_text(encoding="utf-8", errors="replace")
                except OSError:  # collegamento rotto, permessi: non deve fermare la scelta
                    if saltati is not None:
                        saltati.append(relativo)
                    continue
                indice[relativo] = _importati(testo)
    return indice


def importatori(worktree: Path, percorso: str, cartella: str = "tests",
                indice: dict[str, set[str]] | None = None) -> list[str]:
    """I file del progetto che importano `percorso` (anche per nome corto dalla stessa cartella, come gli hook)."""
    p = Path(percorso)
    if p.suffix != ".py":
        return []
    indice = _indice_import(worktree, cartella) if indice is None else indice
    nome, corto = _nome_modulo(p), p.stem if p.name != "__init__.py" else p.parent.name
    return [file for file, importati in sorted(indice.items())
            if file != p.as_posix() and (nome in importati
                                         or (Path(file).parent == p.parent and corto in importati))]


def _distribuisci(per_file: list[list[str]], massimo: int) -> list[str]:
    """Un giro per file alla volta, finché si arriva al massimo: nessun file resta senza se c'è posto."""
    scelti: list[str] = []
    for giro in range(max(map(len, per_file), default=0)):
        for prove in per_file:
            if giro < len(prove) and prove[giro] not in scelti and len(scelti) < massimo:
                scelti.append(prove[giro])
    return scelti


def scegli(worktree: Path, cambiati: list[str], cartella: str = "tests") -> Scelta:
    testi = {t.stem: t.read_text(encoding="utf-8", errors="replace")
             for t in sorted((worktree / cartella).glob("test_*.py"))}
    scelta = Scelta()
    dirette: list[list[str]] = []  # prove cambiate: passano per prime
    altre: list[list[str]] = []
    for percorso in cambiati:
        if percorso.endswith(".md"):
            continue
        file = worktree / percorso
        if file.name == "__init__.py" and file.is_file() and not file.read_text(errors="replace").strip():
            continue
        trovate = _prove_del_file(cartella, percorso, testi)
        if trovate:
            (dirette if trovate == [Path(percorso).stem] else altre).append(trovate)
        elif percorso.endswith(".py") and file.is_file():
            scelta.bloccanti.append(percorso)
        else:
            scelta.senza_prove.append(percorso)
    vicine = _prove_dei_vicini(worktree, cambiati, cartella, testi, scelta.illeggibili)
    tutte = {m for prove in dirette + altre + vicine for m in prove}
    mirate = _distribuisci(dirette + altre, MASSIMO)
    gia = set(mirate)
    scelta.dai_vicini = _distribuisci([[m for m in prove if m not in gia] for prove in vicine],
                                      MASSIMO - len(mirate))
    regole = set(prove_di_regola.moduli(worktree, cartella))
    scelta.tagliate = len(tutte - set(mirate) - set(scelta.dai_vicini) - regole)
    scelta.moduli = sorted(set(mirate) | set(scelta.dai_vicini) | regole)
    return scelta


def _prove_dei_vicini(worktree: Path, cambiati: list[str], cartella: str, testi: dict[str, str],
                      saltati: list[str]) -> list[list[str]]:
    """Le prove dei moduli che importano i file Python cambiati (prove escluse): una lista per ogni vicino,
    con davanti la prova che porta il suo nome (test_<vicino>), così la scelta fa il giro fra i vicini."""
    def vuoto(c: str) -> bool:
        file = worktree / c
        return file.name == "__init__.py" and file.is_file() and not file.read_text(errors="replace").strip()

    codice = [c for c in cambiati if c.endswith(".py") and Path(c).parts[:1] != (cartella,) and not vuoto(c)]
    if not codice:
        return []
    indice = _indice_import(worktree, cartella, saltati)
    parole = {nome: set(re.findall(r"\w+", testo)) for nome, testo in testi.items()}  # più veloce di una regex per file
    vicini = dict.fromkeys(chi for percorso in codice for chi in importatori(worktree, percorso, cartella, indice)
                           if Path(chi).name not in SENZA_NOME)
    vicine = []
    for chi in vicini:
        nome = Path(chi).stem
        prove = [prova for prova, dentro in parole.items() if nome in dentro]
        proprie = [p for p in prove if p == f"test_{nome}"]
        vicine.append(proprie + [p for p in prove if p not in proprie])
    return vicine
