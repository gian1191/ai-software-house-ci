"""Copia le skill della casa (skills/*.md) tra le skill globali di Claude Code (~/.claude/skills/<nome>/SKILL.md).

Idempotente e leggero: toglie la riga `roles:` dal frontmatter, riscrive solo se il contenuto cambia
e non tocca mai le skill globali non nate dalla casa. Le cartelle gestite portano il file `.casa-skill`;
una cartella senza marcatore viene adottata solo se il suo SKILL.md è già identico a quello atteso.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

MARKER = ".casa-skill"
ROOT = Path(__file__).resolve().parent.parent


def render(testo: str) -> str:
    """Il testo della skill senza la riga `roles:` del frontmatter."""
    if not testo.startswith("---\n"):
        return testo
    fine = testo.find("\n---", 4)
    if fine == -1:
        return testo
    testa = re.sub(r"^roles:.*\n?", "", testo[4:fine + 1], flags=re.M)
    return "---\n" + testa + testo[fine + 1:]


def sync(sorgente: Path, destinazione: Path) -> dict[str, list[str]]:
    esito: dict[str, list[str]] = {"scritte": [], "invariate": [], "saltate": [], "rimosse": []}
    nomi = set()
    for src in sorted(sorgente.glob("*.md")):
        nomi.add(src.stem)
        voluto = render(src.read_text(encoding="utf-8"))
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
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
