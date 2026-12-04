"""Controllo sugli ordini: i nomi dei file devono avere i trattini bassi, mai gli spazi.

Un nome come «tools/sessioni superate giro.py» (spazi al posto dei trattini bassi) fa
cercare alla casa un modulo che non esiste: il modello inventa funzioni e la sessione
viene bocciata. Qui si trovano e si correggono quei nomi.

Uso dalla riga di comando (esce con 1 se trova spazi):
    python -m tools.ordine_nomi_file <file-ordine> [--correggi]
"""
from __future__ import annotations

import re
import sys

from tools import percorso_sicuro

# cartella/nome con al massimo 3 spazi, che finisce con una estensione di file
NOME_CON_SPAZI = re.compile(
    r"\b(?:tools|tests|templates|docs)/(?:[\w-]+/)*[\w-]+(?: [\w-]+){1,3}\.(?:py|txt|md|json|html|sh)\b"
)


def nomi_con_spazi(testo: str) -> list[str]:
    """Nomi di file citati nel testo che contengono spazi, senza doppioni, nell'ordine di comparsa."""
    return list(dict.fromkeys(NOME_CON_SPAZI.findall(testo)))


def correggi(testo: str) -> str:
    """Stesso testo con gli spazi dei nomi di file cambiati in trattini bassi."""
    return NOME_CON_SPAZI.sub(lambda m: m.group(0).replace(" ", "_"), testo)


def messaggio(testo: str) -> str | None:
    """Frase di rifiuto con la correzione proposta, oppure None se i nomi sono a posto."""
    nomi = nomi_con_spazi(testo)
    if not nomi:
        return None
    elenco = "; ".join(f"«{n}» va scritto «{n.replace(' ', '_')}»" for n in nomi)
    return f"Nei nomi dei file ci sono spazi invece dei trattini bassi: {elenco}."


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print("uso: python -m tools.ordine_nomi_file <file-ordine> [--correggi]")
        return 2
    percorso = percorso_sicuro.dentro(argv[1])
    testo = percorso.read_text(encoding="utf-8")
    frase = messaggio(testo)
    if frase is None:
        return 0
    if "--correggi" in argv[2:]:
        percorso.write_text(correggi(testo), encoding="utf-8")
        print("corretto: " + frase)
        return 0
    print(frase)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
