"""Mette più programmi della pagina in un pacco solo (U02).

Sul telefono 15 richieste separate potevano perdersi a metà e la pagina partiva a pezzi:
con un pacco solo o arriva tutto, o non arriva niente e il browser riprova tutto.
"""

import hashlib
from pathlib import Path

SEPARATORE = b"\n;\n"


def _nome_sicuro(nome: str) -> bool:
    """Solo un nome di file semplice dentro la cartella: niente sottocartelle, niente `..`, niente file nascosti."""
    return bool(nome) and "/" not in nome and "\\" not in nome and ".." not in nome and not nome.startswith(".")


def unisci(cartella: Path, nomi) -> bytes:
    """I file `nomi` di `cartella`, nell'ordine dato, separati da `\\n;\\n`.

    Rifiuta (ValueError) nomi con `/`, `\\`, `..`, vuoti o nascosti e i link simbolici;
    un file che non c'è dà FileNotFoundError.
    """
    cartella = Path(cartella)
    pezzi = []
    for nome in nomi:
        if not _nome_sicuro(nome):
            raise ValueError(f"nome non permesso: {nome!r}")
        file = cartella / nome
        if file.is_symlink():
            raise ValueError(f"link simbolico non permesso: {nome!r}")
        if not file.is_file():
            raise FileNotFoundError(nome)
        pezzi.append(file.read_bytes())
    return SEPARATORE.join(pezzi)


def impronta(dati: bytes) -> str:
    """Impronta corta (16 cifre di sha256): cambia appena cambia un pezzo del pacco."""
    return hashlib.sha256(dati).hexdigest()[:16]
