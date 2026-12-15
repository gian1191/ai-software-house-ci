"""Copia le skill della casa (skills/*.md) tra le skill globali di Claude Code (~/.claude/skills/<nome>/SKILL.md).

Idempotente e leggero: dal frontmatter tiene solo `name` e `description` (K05: niente `allowed-tools`, `hooks`,
`roles` o altri campi che darebbero poteri a una skill in tutte le sessioni), riscrive solo se il contenuto cambia
e non tocca mai le skill globali non nate dalla casa. Le cartelle gestite portano il file `.casa-skill`;
una cartella senza marcatore viene adottata solo se il suo SKILL.md è già identico a quello atteso.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

MARKER = ".casa-skill"
CAMPI_TENUTI = ("name", "description")
ROOT = Path(__file__).resolve().parent.parent


def render(testo: str) -> str | None:
    """Il testo della skill con il frontmatter ridotto ai campi `name` e `description` (con le loro righe rientrate).

    Prima toglie il segno BOM e gli a capo di Windows. Se non è chiaro dove comincia o finisce l'intestazione
    (prima riga non esattamente `---`, altri BOM o spazi davanti, fine mancante, una riga interna che comincia con `---`, un `\\r` rimasto),
    risponde None: quella skill non si copia, perché un altro lettore potrebbe vedere un'intestazione diversa.
    """
    testo = testo.removeprefix("\ufeff").replace("\r\n", "\n")
    if not re.sub(r"^[\s\ufeff]+", "", testo).startswith("---"):  # altri BOM o spazi davanti: non chiara, sotto
        return testo  # niente intestazione: nessun campo da togliere
    if not testo.startswith("---\n"):
        return None
    fine = testo.find("\n---\n", 3)
    if fine == -1 and testo.endswith("\n---"):
        fine = len(testo) - 4
    if fine == -1:
        return None
    righe = testo[4:fine + 1].splitlines(keepends=True)
    if "\r" in testo[:fine] or any(riga.startswith("---") for riga in righe):
        return None
    tenute, tieni = [], False
    for riga in righe:
        if riga[:1] not in (" ", "\t"):  # una riga rientrata continua il campo di prima
            tieni = riga.split(":", 1)[0].strip() in CAMPI_TENUTI
        if tieni:
            tenute.append(riga)
    return "---\n" + "".join(tenute) + testo[fine + 1:]


def sync(sorgente: Path, destinazione: Path) -> dict[str, list[str]]:
    esito: dict[str, list[str]] = {"scritte": [], "invariate": [], "saltate": [], "scartate": [], "rimosse": []}
    nomi = set()
    for src in sorted(sorgente.glob("*.md")):
        voluto = render(src.read_text(encoding="utf-8"))
        if voluto is None:  # intestazione non chiara: non si copia, e una copia vecchia della casa va via
            esito["scartate"].append(src.stem)
            continue
        nomi.add(src.stem)
        cartella = destinazione / src.stem
        file = cartella / "SKILL.md"
        marcata = (cartella / MARKER).exists()
        if cartella.exists() and not marcata:
            if not (file.exists() and file.read_text(encoding="utf-8") == voluto):
                esito["saltate"].append(src.stem)
                continue
        if marcata and file.exists() and file.read_text(encoding="utf-8") == voluto:
            esito["invariate"].append(src.stem)
            continue
        cartella.mkdir(parents=True, exist_ok=True)
        file.write_text(voluto, encoding="utf-8")
        (cartella / MARKER).write_text("gestita da tools/sync_skills_globali.py\n", encoding="utf-8")
        esito["scritte"].append(src.stem)
    if destinazione.exists():
        for cartella in sorted(destinazione.iterdir()):
            if cartella.name not in nomi and (cartella / MARKER).exists():
                for f in cartella.iterdir():
                    f.unlink()
                cartella.rmdir()
                esito["rimosse"].append(cartella.name)
    return esito


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--src", type=Path, default=ROOT / "skills")
    p.add_argument("--dest", type=Path, default=Path.home() / ".claude" / "skills")
    a = p.parse_args(argv)
    e = sync(a.src, a.dest)
    print("Skill globali: " + ", ".join(f"{len(v)} {k}" for k, v in e.items()))
    for nome in e["saltate"]:
        print(f"  saltata {nome}: esiste una skill globale non della casa")
    for nome in e["scartate"]:
        print(f"  scartata {nome}: intestazione non chiara, non copiata")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
