"""Pulizia delle sessioni superate: di base mostra soltanto; con --esegui le mette nel cestino (mai cancellate)."""

from __future__ import annotations

import argparse
import subprocess
import time
from pathlib import Path

from tools import pulizia_automatica, sessioni_scartate, sessioni_superate, sessioni_superate_giro
from tools.percorsi_ordini import cartella_ordini


def passo(runs_dir: Path, oggi: str, applica: bool = False, sommari=None, in_main=None, sostituite=None,
          esegui=subprocess.run, registra=None) -> list[str]:
    """Righe «Toglierei/Tolgo la sessione X: motivo.» e «Tengo la sessione X: motivo.»; il registro solo con applica."""
    if sommari is None:
        from tools.visual_office import Office
        ufficio = Office(runs_dir)
        ufficio.scan()
        sommari = ufficio.summaries()
    if in_main is None:
        def in_main(nome: str) -> bool:
            return sessioni_superate.in_main_git(nome, esegui)
    if sostituite is None:
        sostituite = sessioni_scartate.elenco(cartella_ordini(runs_dir) / "sessioni-sostituite.txt")
    esito = sessioni_superate_giro.giro(runs_dir, sommari, in_main, sostituite, adesso=oggi, applica=applica, esegui=esegui)
    righe: list[str] = []
    for voce in esito["da_togliere"]:
        nome, motivo = voce["session"], voce["motivo"]
        if not applica:
            righe.append(f"Toglierei la sessione {nome}: {motivo}.")
        elif nome in esito["spostate"]:
            righe.append(f"Tolgo la sessione {nome}: {motivo}.")
        else:
            righe.append(f"Non ho potuto togliere la sessione {nome}: {motivo}.")
    for voce in esito["restano"]:
        righe.append(f"Tengo la sessione {voce['session']}: {voce['motivo']}.")
    if applica and righe:
        (registra or (lambda r: pulizia_automatica.registra(runs_dir.parent, r)))(righe)
    return righe


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sessioni superate nel cestino")
    parser.add_argument("--esegui", action="store_true", help="Le sposta davvero nel cestino")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    righe = passo(args.cwd.resolve() / "runs", time.strftime("%Y%m%d"), applica=args.esegui)
    print("\n".join(righe) if righe else "Niente da togliere.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
