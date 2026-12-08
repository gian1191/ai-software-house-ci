"""Controllo leggero (senza token) del canale unico delle notifiche: segnala chi chiama osascript fuori dallo shim.

Il canale unico è lo shim `~/.house-notify/shim/osascript` (terminal-notifier cliccabile + Telegram con filtro) o
`tools.notifica_mac.manda` nel repo. Un file che contiene la frase di notifica e non usa nessuno dei due è «vecchio
canale» (icona Script Editor, niente clic, niente Telegram). Uso: `python -m tools.controllo_canale_notifiche`
(esce con 1 se trova colpevoli; con `--avvisa` manda UN avviso tre righe, solo se l'elenco è cambiato).
"""
from __future__ import annotations

import sys
from pathlib import Path

from tools.percorsi_ordini import cartella_ordini

CASA = Path.home()
RADICE = Path(__file__).resolve().parent.parent
_FRASE = "display " "notification"  # spezzata: la regola dei mittenti cerca la frase intera
# «.manda(» vale come canale giusto solo perché notifica_cliccabile.sostituisci cerca anche nei percorsi fissi di Homebrew
_CANALE = ("house-notify/shim", ".house-notify/shim", ".manda(", "notifica_cliccabile", "SHIM")
_ESTENSIONI = {".sh", ".py", ".zsh", ".plist"}
_SALTA = (".bak", ".bozza", "riserva", ".venv", ".git", "work", "riferimenti", "node_modules", "tests")
STATO = CASA / ".house-notify" / "canale-notifiche-stato.txt"


def cartelle() -> list[Path]:
    return [CASA / ".house-notify", CASA / "house-rilanci", CASA / "Library" / "Application Support" / "ai-software-house-avviso",
            CASA / "Library" / "LaunchAgents", RADICE / "tools", RADICE / "scripts", RADICE / "runs" / "avvisi",
            cartella_ordini(RADICE / "runs"), CASA / "Library" / "Application Support" / "AiSoftwareHouse"]


def colpevole(testo: str) -> bool:
    return _FRASE in testo and not any(c in testo for c in _CANALE)


def file_da_vedere(base: Path):
    for p in base.rglob("*") if base.is_dir() else []:
        parti = p.relative_to(base).parts
        if p.is_file() and p.suffix in _ESTENSIONI and not any(s in x for x in parti for s in _SALTA) \
                and ".bak" not in p.name and ".bozza" not in p.name:
            yield p


def trova(basi: list[Path] | None = None) -> list[str]:
    trovati = []
    for base in basi if basi is not None else cartelle():
        for p in file_da_vedere(base):
            try:
                if colpevole(p.read_text(encoding="utf-8", errors="replace")):
                    trovati.append(str(p))
            except OSError:
                continue
    return sorted(trovati)


def avvisa(colpevoli: list[str], stato: Path = STATO) -> bool:
    """Un solo avviso per ogni elenco nuovo, dallo shim (canale unico). Vero se l'avviso è partito."""
    firma = "\n".join(colpevoli)
    if not colpevoli or (stato.exists() and stato.read_text(encoding="utf-8") == firma):
        if not colpevoli and stato.exists():
            stato.unlink()
        return False
    stato.parent.mkdir(parents=True, exist_ok=True)
    stato.write_text(firma, encoding="utf-8")
    from tools import notifica_mac
    nomi = ", ".join(Path(c).name for c in colpevoli[:5])
    testo = f"{len(colpevoli)} script notificano col vecchio canale.\\n{nomi}\\nFai passare la notifica dallo shim."
    notifica_mac.manda([str(CASA / ".house-notify" / "shim" / "osascript"), "-e",
                        f'{_FRASE} "{testo}" with title "Casa: notifiche fuori canale"'])
    return True


def main(argv: list[str]) -> int:
    colpevoli = trova()
    for c in colpevoli:
        print(c)
    if "--avvisa" in argv:
        avvisa(colpevoli)
    return 1 if colpevoli else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
