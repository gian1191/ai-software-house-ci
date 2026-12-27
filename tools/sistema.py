"""Lo sportello unico: su che computer siamo, c'è questo comando, dove vanno i registri."""
from __future__ import annotations

import shutil
import sys
from pathlib import Path


def nome(piattaforma: str = sys.platform) -> str:
    """«mac» per darwin, «linux» per linux, altrimenti «altro»."""
    if piattaforma == "darwin":
        return "mac"
    if piattaforma.startswith("linux"):
        return "linux"
    return "altro"


def ha(comando: str) -> bool:
    """Vero se il comando si trova sul computer."""
    return shutil.which(comando) is not None


def cartella_registri(casa_utente: Path | None = None, piattaforma: str = sys.platform) -> Path:
    """Dove mettere i registri: la cartella Logs dentro Library sul Mac, ~/.local/state/ai-software-house/log su Linux. La crea se manca."""
    casa = Path(casa_utente) if casa_utente is not None else Path.home()
    if nome(piattaforma) == "mac":
        cartella = casa / "Library" / "Logs"
    else:
        cartella = casa / ".local" / "state" / "ai-software-house" / "log"
    cartella.mkdir(parents=True, exist_ok=True)
    return cartella


def gestore_servizi(piattaforma: str = sys.platform) -> str:
    """«launchd» sul Mac, «systemd» su Linux se c'è systemctl, altrimenti «nessuno»."""
    sistema = nome(piattaforma)
    if sistema == "mac":
        return "launchd"
    if sistema == "linux" and ha("systemctl"):
        return "systemd"
    return "nessuno"


def main(argomenti: list[str] | None = None) -> int:
    """Per gli script di shell: `python -m tools.sistema gestore` oppure `python -m tools.sistema registri`."""
    argomenti = sys.argv[1:] if argomenti is None else argomenti
    if argomenti not in (["gestore"], ["registri"]):
        print("Uso: python -m tools.sistema gestore | registri", file=sys.stderr)
        return 2
    print(gestore_servizi() if argomenti == ["gestore"] else cartella_registri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
