"""Copertura delle sole righe nuove o cambiate rispetto a un ramo di base.

Uso: python -m tools.copertura_righe_nuove [--base origin/main] [--rapporto coverage-reports/coverage-python.xml]
                                          [--soglia 100] [--blocca]
Informativo: esce sempre con 0, a meno di --blocca (allora esce con 1 se la percentuale è sotto la soglia).
"""
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from tools import percorso_sicuro, riferimento_git

RAPPORTO = "coverage-reports/coverage-python.xml"
INTESTAZIONE = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")


def righe_nuove(diff: str) -> dict[str, set[int]]:
    """Dal diff con zero righe di contorno (-U0): file -> numeri delle righe aggiunte o cambiate."""
    risultato: dict[str, set[int]] = {}
    file_corrente = None
    for riga in diff.splitlines():
        if riga.startswith("+++ "):
            nome = riga[4:].strip()
            file_corrente = nome[2:] if nome.startswith("b/") else None
            continue
        trovato = INTESTAZIONE.match(riga)
        if trovato and file_corrente:
            inizio = int(trovato.group(1))
            quante = int(trovato.group(2)) if trovato.group(2) is not None else 1
            if quante:
                risultato.setdefault(file_corrente, set()).update(range(inizio, inizio + quante))
    return risultato


def righe_misurate(testo_xml: str) -> dict[str, dict[int, int]]:
    """Dal rapporto Cobertura: file -> {numero riga: quante volte eseguita} (solo righe eseguibili)."""
    radice = ET.fromstring(testo_xml)
    misure: dict[str, dict[int, int]] = {}
    for classe in radice.iter("class"):
        nome = classe.get("filename", "")
        righe = misure.setdefault(nome, {})
        for riga in classe.iter("line"):
            righe[int(riga.get("number", "0"))] = int(riga.get("hits", "0"))
    return misure


def calcola(
    nuove: dict[str, set[int]], misure: dict[str, dict[int, int]]
) -> tuple[int, int, list[str]]:
    """(righe eseguibili nuove, quante coperte, elenco «file:riga» delle scoperte)."""
    totale = 0
    coperte = 0
    scoperte: list[str] = []
    for nome, numeri in sorted(nuove.items()):
        misurate = misure.get(nome)
        if not misurate:
            continue
        for numero in sorted(numeri):
            if numero not in misurate:
                continue
            totale += 1
            if misurate[numero] > 0:
                coperte += 1
            else:
                scoperte.append(f"{nome}:{numero}")
    return totale, coperte, scoperte


def percentuale(totale: int, coperte: int) -> float:
    return 100.0 if totale == 0 else coperte * 100.0 / totale


def diff_rispetto(base: str) -> str:
    risultato = subprocess.run(
        ["git", *riferimento_git.diff_testo("-U0", riferimento_git.sicuro(base), "--", "*.py")],
        capture_output=True, text=True, errors="replace", check=False,
    )
    return risultato.stdout


def _opzione(argv: list[str], nome: str, predefinito: str) -> str:
    return argv[argv.index(nome) + 1] if nome in argv and argv.index(nome) + 1 < len(argv) else predefinito


def main(argv: list[str]) -> int:
    base = _opzione(argv, "--base", "origin/main")
    percorso = percorso_sicuro.dentro(_opzione(argv, "--rapporto", RAPPORTO))
    soglia = float(_opzione(argv, "--soglia", "100"))
    if not percorso.is_file():
        print(f"Copertura righe nuove: non misurata (manca {percorso}).")
        return 0
    nuove = {n: r for n, r in righe_nuove(diff_rispetto(base)).items() if not n.startswith("tests/")}
    totale, coperte, scoperte = calcola(nuove, righe_misurate(percorso.read_text(encoding="utf-8")))
    valore = percentuale(totale, coperte)
    print(f"Copertura righe nuove: {valore:.1f}% ({coperte} su {totale} righe eseguibili nuove).")
    for voce in scoperte[:50]:
        print(f"  non coperta: {voce}")
    return 1 if "--blocca" in argv and valore < soglia else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
