"""Prova scritta del verde sul repo pubblico: senza, `session_sync.sh land` non pubblica (casa e Claude).

`tools.controlli_pubblici pr <ramo> <base>` scrive runs/verde-pubblico/<tema>.ok con lo sha provato quando la copia
pubblica è verde: <ramo> è ai/<tema> per una sessione di Claude, ai-house/<tema> per la casa. `land` e l'hook `land_verde_pubblico` controllano che la prova ci sia e sia
dello stesso commit (un commit nuovo dopo il verde la invalida). Vale solo con l'interruttore acceso
(runs/controlli-pubblici.txt = 1). Uso: python -m tools.verde_pubblico_prova controlla <tema> <sha>
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

TEMA = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")


def file_prova(radice: Path, tema: str) -> Path:
    if not TEMA.fullmatch(tema):
        raise ValueError(f"tema non valido: {tema!r}")
    return Path(radice) / "runs" / "verde-pubblico" / f"{tema}.ok"


def scrivi(radice: Path, tema: str, sha: str) -> Path:
    percorso = file_prova(radice, tema)
    percorso.parent.mkdir(parents=True, exist_ok=True)
    percorso.write_text(sha.strip() + "\n", encoding="utf-8")
    return percorso


def valida(radice: Path, tema: str, sha: str) -> bool:
    try:
        return file_prova(radice, tema).read_text(encoding="utf-8").strip() == sha.strip() != ""
    except (OSError, ValueError):
        return False


def acceso(radice: Path) -> bool:
    try:
        return (Path(radice) / "runs" / "controlli-pubblici.txt").read_text(encoding="utf-8").strip() == "1"
    except OSError:
        return False


def motivo_blocco(radice: Path, tema: str, sha: str) -> str | None:
    """None se si può pubblicare, altrimenti perché no."""
    if not acceso(radice) or valida(radice, tema, sha):
        return None
    return (f"manca il verde sul repo pubblico per '{tema}' al commit {sha[:8]}: lancia "
            f"`.venv/bin/python -m tools.controlli_pubblici pr ai/{tema} <base>` dal Mac con rete (per un lavoro "
            f"della casa il ramo è ai-house/{tema}) e pubblica solo se stampa True")


def main(argv: list[str]) -> int:
    if len(argv) < 4 or argv[1] != "controlla":
        print(__doc__, file=sys.stderr)
        return 2
    # la radice non arriva dalla riga di comando (path traversal): è la casa, anche se si lavora in work/<tema>
    qui = Path(__file__).resolve().parent.parent
    radice = qui.parent.parent if qui.parent.name == "work" else qui
    motivo = motivo_blocco(radice, argv[2], argv[3])
    if motivo:
        print(motivo, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
