"""Documentazione obbligatoria prima di aprire la PR: se manca, il lavoro torna al Developer.

Vale solo per i progetti che hanno le due cartelle dei documenti (docs/architettura e docs/guida).
Le regole sono quelle di `tools/doc_obbligatoria.py`, le stesse dell'unione: qui si chiedono subito.
"""

from __future__ import annotations

from pathlib import Path

from tools import doc_obbligatoria

CARTELLE = ("docs/architettura", "docs/guida")
CONTENUTI = {
    "docs/architettura": "per ogni file di codice cambiato: a cosa serve, quali funzioni cambiano e chi le chiama.",
    "docs/guida": "in poche frasi senza termini tecnici: cosa cambia per chi usa la casa.",
}


def feedback(worktree: Path, base: str) -> str | None:
    """None se i documenti ci sono o non servono; altrimenti cosa deve consegnare il Developer."""
    if not all((Path(worktree) / cartella).is_dir() for cartella in CARTELLE):
        return None
    cambiati = doc_obbligatoria.file_cambiati_da(base, str(worktree))
    mancano = doc_obbligatoria.manca_documentazione(cambiati)
    if not mancano:
        return None
    nome = Path(worktree).resolve().parent.name.lower()
    righe = [mancano[0], "La PR non si apre finché i documenti non ci sono. File di codice cambiati:",
             *(f"- {f}" for f in cambiati if doc_obbligatoria.e_codice(f)),
             "Consegna ogni documento mancante come FILE nuovo (blocco FILE con SEARCH vuoto), "
             "senza togliere le modifiche al codice:"]
    righe += [f"- {cartella}/{nome}-novita.md: {testo}" for cartella, testo in CONTENUTI.items()
              if any(cartella + "/" in frase for frase in mancano)]
    return "\n".join(righe)
