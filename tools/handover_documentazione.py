"""Passaggio di consegne quando una PR è bloccata perché manca la documentazione.

L'unione resta bloccata; l'ordine di rifacimento riceve cosa manca e in quali file nuovi scriverlo.
Uso (da allinea-pr.sh, nella cartella degli ordini):
    python -m tools.handover_documentazione manca <base> <cartella-pr>
    python -m tools.handover_documentazione scrivi <numero-pr> <base> <cartella-pr> <file-ordine>
«manca» stampa cosa manca (niente se è tutto a posto). «scrivi» aggiunge il passaggio di consegne all'ordine.
"""
from __future__ import annotations

import sys
from pathlib import Path

from tools import doc_obbligatoria, percorso_sicuro

TITOLO = "PASSAGGIO DI CONSEGNE: DOCUMENTAZIONE (PR {numero})"
DOCUMENTI = (
    ("la documentazione tecnica", "docs/architettura/pr-{numero}-novita.md",
     "per ogni file di codice qui sopra: a cosa serve, quali funzioni cambiano e chi le chiama."),
    ("la guida in parole semplici", "docs/guida/pr-{numero}-novita.md",
     "in poche frasi senza termini tecnici: cosa cambia per chi usa la casa."),
)


def testo(numero: int, file_cambiati: list[str]) -> str:
    """Il passaggio di consegne; stringa vuota se la documentazione non manca."""
    mancano = doc_obbligatoria.manca_documentazione(file_cambiati)
    if not mancano:
        return ""
    righe = [TITOLO.format(numero=numero),
             "L'unione è stata bloccata solo per questo, finché i documenti non ci sono resta bloccata.",
             mancano[0],
             "File di codice cambiati dalla PR:",
             *(f"- {f}" for f in file_cambiati if doc_obbligatoria.e_codice(f)),
             "Oltre al lavoro dell'ordine originale, consegna anche questi documenti, ognuno come FILE nuovo "
             "(blocco FILE con SEARCH vuoto):"]
    for nome, percorso, contenuto in DOCUMENTI:
        if any(nome in frase for frase in mancano):
            righe.append(f"- {percorso.format(numero=numero)} ({nome}): {contenuto}")
    return "\n".join(righe)


def aggiungi(ordine: Path, numero: int, file_cambiati: list[str]) -> bool:
    """Mette il passaggio di consegne subito dopo il primo paragrafo dell'ordine; Falso se non serve o c'è già."""
    nuovo = testo(numero, file_cambiati)
    contenuto = ordine.read_text(encoding="utf-8")
    if not nuovo or TITOLO.format(numero=numero) in contenuto:
        return False
    primo, _, resto = contenuto.partition("\n\n")
    ordine.write_text(f"{primo}\n\n{nuovo}\n\n{resto}", encoding="utf-8")
    return True


def main(argv: list[str]) -> int:
    if len(argv) == 4 and argv[1] == "manca":
        for frase in doc_obbligatoria.manca_documentazione(doc_obbligatoria.file_cambiati_da(argv[2], argv[3])):
            print(frase)
        return 0
    if len(argv) == 6 and argv[1] == "scrivi" and argv[2].isdigit():
        try:
            ordine = percorso_sicuro.dentro(argv[5])
        except ValueError as errore:
            print(errore)
            return 2
        if aggiungi(ordine, int(argv[2]), doc_obbligatoria.file_cambiati_da(argv[3], argv[4])):
            print(f"PR {argv[2]}: passaggio di consegne sulla documentazione aggiunto a {argv[5]}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
