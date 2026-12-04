"""Classifica dei file per righe non coperte dalle prove (dal rapporto Cobertura).

Uso: python -m tools.copertura_classifica [--rapporto coverage-reports/coverage-python.xml] [--quanti 20]
Informativo: esce sempre con 0.
"""
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from tools import percorso_sicuro

RAPPORTO = "coverage-reports/coverage-python.xml"


def misure_per_file(testo_xml: str) -> dict[str, tuple[int, int]]:
    """file -> (righe eseguibili, righe coperte)."""
    risultato: dict[str, tuple[int, int]] = {}
    for classe in ET.fromstring(testo_xml).iter("class"):
        nome = classe.get("filename", "")
        righe = list(classe.iter("line"))
        totale, coperte = risultato.get(nome, (0, 0))
        risultato[nome] = (
            totale + len(righe),
            coperte + sum(1 for r in righe if int(r.get("hits", "0")) > 0),
        )
    return risultato


def classifica(misure: dict[str, tuple[int, int]]) -> list[tuple[str, int, float]]:
    """(file, righe scoperte, percentuale coperta), con più righe scoperte per prime."""
    voci = [
        (nome, totale - coperte, 100.0 if totale == 0 else coperte * 100.0 / totale)
        for nome, (totale, coperte) in misure.items()
    ]
    return sorted((v for v in voci if v[1] > 0), key=lambda v: (-v[1], v[0]))


def totale_percentuale(misure: dict[str, tuple[int, int]]) -> float:
    totale = sum(t for t, _ in misure.values())
    coperte = sum(c for _, c in misure.values())
    return 100.0 if totale == 0 else coperte * 100.0 / totale


def main(argv: list[str]) -> None:
    percorso = percorso_sicuro.dentro(argv[argv.index("--rapporto") + 1] if "--rapporto" in argv else RAPPORTO)
    quanti = int(argv[argv.index("--quanti") + 1]) if "--quanti" in argv else 20
    if not percorso.is_file():
        print(f"Classifica copertura: non misurata (manca {percorso}).")
        return
    misure = misure_per_file(percorso.read_text(encoding="utf-8"))
    print(f"Copertura totale: {totale_percentuale(misure):.1f}%.")
    for nome, scoperte, valore in classifica(misure)[:quanti]:
        print(f"{scoperte:5d} righe scoperte  {valore:5.1f}%  {nome}")


if __name__ == "__main__":
    main(sys.argv[1:])
