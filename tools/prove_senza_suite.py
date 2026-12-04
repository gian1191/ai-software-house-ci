"""Scelta delle prove per land e promozione: sul Mac mai la suite intera (quella la fa GitHub su sviluppo).

Per ogni file cambiato partono le prove che lo nominano, più i controlli rapidi (tools/prove_di_regola.py):
  - file Python senza prove: ferma tutto e lo dice;
  - altro file (.sh, .txt, .plist...) senza prove: si segnala e si va avanti; i .md si ignorano;
  - oltre MASSIMO prove mirate ne parte solo una parte, almeno una per ogni file finché ci stanno.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from tools import prove_di_regola

MASSIMO = 60


@dataclass
class Scelta:
    moduli: list[str] = field(default_factory=list)  # mirate (entro MASSIMO) e controlli rapidi
    bloccanti: list[str] = field(default_factory=list)  # file Python senza prove
    senza_prove: list[str] = field(default_factory=list)  # altri file senza prove: solo segnalati
    tagliate: int = 0  # prove mirate lasciate a GitHub

    def motivo_blocco(self) -> str | None:
        if not self.bloccanti:
            return None
        return f"file Python senza prove (scrivi una prova che li nomina): {', '.join(self.bloccanti)}"

    def righe(self, pacchetto: str = "tests") -> list[str]:
        """Il rapporto a schermo."""
        elenco = " ".join(f"{pacchetto}.{m}" for m in self.moduli) or "nessuno"
        righe = [f"Test mirati ({len(self.moduli)}): {elenco}"]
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
    tutte = {m for prove in dirette + altre for m in prove}
    mirate = _distribuisci(dirette + altre, MASSIMO)
    regole = set(prove_di_regola.moduli(worktree, cartella))
    scelta.tagliate = len(tutte - set(mirate) - regole)
    scelta.moduli = sorted(set(mirate) | regole)
    return scelta
