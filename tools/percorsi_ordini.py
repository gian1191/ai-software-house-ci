from pathlib import Path

NOME_NUOVO = "ordini-casa"
NOME_VECCHIO = "cotti-ordini"


def cartella_ordini(runs_dir: Path) -> Path:
    """Cartella degli ordini della casa: quella nuova se esiste, altrimenti la vecchia (compatibilità temporanea)."""
    nuova = Path(runs_dir) / NOME_NUOVO
    if nuova.is_dir():
        return nuova
    return Path(runs_dir) / NOME_VECCHIO
