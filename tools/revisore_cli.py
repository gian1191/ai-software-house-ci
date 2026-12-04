"""CLI per il revisore: lancia una revisione manuale."""
import argparse
import subprocess
import sys
from pathlib import Path

from tools.revisore_revisiona import revisiona
from tools.revisore_stato import scrivi_stato


def radice_repo() -> str:
    """Restituisce la radice assoluta del repository git."""
    risultato = subprocess.run(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        capture_output=True,
        text=True,
        check=True,
    )
    git_common_dir = risultato.stdout.strip()
    return str(Path(git_common_dir).parent)


def _leggi_richiesta_da_file(percorso: str) -> str:
    """Legge il contenuto di un file, validando che il percorso sia sicuro."""
    path = Path(percorso)
    # Risolve il percorso per evitare traversal
    try:
        path = path.resolve(strict=True)
    except (FileNotFoundError, OSError):
        raise RuntimeError(f"File richiesta non trovato: {percorso}")
    return path.read_text(encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Lancia una revisione manuale")
    parser.add_argument("tema", help="Nome del tema/ramo da revisionare")
    parser.add_argument(
        "--richiesta",
        required=True,
        help="Testo della richiesta originale, o @percorso per leggere da file",
    )
    args = parser.parse_args(argv)

    richiesta = args.richiesta
    if richiesta.startswith("@"):
        percorso_file = richiesta[1:]
        try:
            richiesta = _leggi_richiesta_da_file(percorso_file)
        except RuntimeError as e:
            print(f"Revisione non fatta: {e}", file=sys.stderr)
            return 1

    radice = radice_repo()
    cartella_lavoro = Path(radice) / "work" / args.tema
    if not cartella_lavoro.exists():
        cartella_lavoro = None
    else:
        cartella_lavoro = str(cartella_lavoro)

    scrivi_stato(radice, args.tema, "in corso")
    try:
        approvato, feedback = revisiona(radice, args.tema, richiesta, cartella_lavoro=cartella_lavoro)
    except RuntimeError as e:
        print(f"Revisione non fatta: {e}", file=sys.stderr)
        return 1

    scrivi_stato(radice, args.tema, "approvata" if approvato else "bocciata", feedback)
    if approvato:
        print("Revisione approvata e firmata.")
        return 0
    else:
        print(f"Revisione NON approvata: {feedback}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
