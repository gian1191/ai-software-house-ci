"""L'elenco dei guardiani (hook) è uno solo: `.claude/settings.json`. Le altre due copie si rigenerano da lì.

Le copie sono: il foglio di esempio `tools/hooks/settings.esempio.json` e il blocco tra due segni nella pagina
`docs/architettura/03-moduli-tools.md`. Uso:
    python -m tools.guardiani_elenco            riscrive le due copie
    python -m tools.guardiani_elenco --controlla   esce con 1 se una copia è vecchia o un guardiano non parte
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

FOGLIO = ".claude/settings.json"
ESEMPIO = "tools/hooks/settings.esempio.json"
PAGINA = "docs/architettura/03-moduli-tools.md"
INIZIO = "<!-- guardiani:inizio -->"
FINE = "<!-- guardiani:fine -->"
STRUMENTI = frozenset({
    "Bash", "Edit", "Write", "NotebookEdit", "Read", "Glob", "Grep", "Agent", "Task",
    "ScheduleWakeup", "CronCreate", "Monitor", "WebFetch", "WebSearch",
})
EVENTO_INNOCUO = {"hook_event_name": "Stop", "tool_name": "Read", "tool_input": {}, "session_id": "prova"}
_PERCORSO = re.compile(r"tools/hooks/([\w-]+)\.py")


def carica(radice: Path) -> dict:
    return json.loads((Path(radice) / FOGLIO).read_text(encoding="utf-8"))


def voci(foglio: dict):
    """Tutte le voci (evento, matcher, comando) del foglio, nell'ordine in cui sono scritte."""
    for evento, gruppi in foglio.get("hooks", {}).items():
        for gruppo in gruppi:
            for hook in gruppo.get("hooks", []):
                yield evento, gruppo.get("matcher"), hook["command"]


def nome_guardiano(comando: str) -> str | None:
    trovato = _PERCORSO.search(comando)
    return trovato.group(1) if trovato else None


def nomi(foglio: dict) -> list[str]:
    """I guardiani nominati nel foglio, senza ripetizioni, nell'ordine."""
    visti: dict[str, None] = {}
    for _evento, _matcher, comando in voci(foglio):
        nome = nome_guardiano(comando)
        if nome:
            visti.setdefault(nome)
    return list(visti)


def esempio_da(foglio: dict) -> dict:
    """Lo stesso foglio con percorsi generici e senza il salto silenzioso se il file manca.

    Il tempo massimo e la voce che ferma (G52c) restano: chi copia l'esempio deve avere le stesse difese."""
    uscita: dict[str, list] = {}
    for evento, gruppi in foglio.get("hooks", {}).items():
        nuovi = []
        for gruppo in gruppi:
            nuovo = {k: v for k, v in gruppo.items() if k != "hooks"}
            nuovo["hooks"] = [
                {"type": "command", "command": f'python3 "$CLAUDE_PROJECT_DIR"/tools/hooks/{nome_guardiano(h["command"])}.py',
                 **{k: h[k] for k in ("timeout", "onFailure") if k in h}}
                for h in gruppo.get("hooks", [])
            ]
            nuovi.append(nuovo)
        uscita[evento] = nuovi
    return {"hooks": uscita}


def testo_esempio(foglio: dict) -> str:
    return json.dumps(esempio_da(foglio), indent=2, ensure_ascii=False) + "\n"


def testo_blocco(foglio: dict) -> str:
    righe = ", ".join(f"`{n}`" for n in nomi(foglio))
    return f"{INIZIO}\nGli script registrati sono {len(nomi(foglio))}: {righe}.\n{FINE}"


def nomi_in_pagina(testo: str) -> list[str]:
    blocco = testo.split(INIZIO, 1)[-1].split(FINE, 1)[0] if INIZIO in testo and FINE in testo else ""
    return re.findall(r"`([\w-]+)`", blocco)


def con_blocco(testo: str, foglio: dict) -> str:
    if INIZIO not in testo or FINE not in testo:
        return testo
    prima, resto = testo.split(INIZIO, 1)
    dopo = resto.split(FINE, 1)[1]
    return prima + testo_blocco(foglio) + dopo


def file_mancanti(radice: Path, foglio: dict | None = None) -> list[str]:
    """Un comando che punta a un file che non c'è: il comando lo lascia passare, qui no."""
    radice = Path(radice)
    foglio = foglio or carica(radice)
    return [f"{n}: manca tools/hooks/{n}.py" for n in nomi(foglio) if not (radice / "tools" / "hooks" / f"{n}.py").is_file()]


def matcher_senza_strumenti(foglio: dict) -> list[str]:
    problemi = []
    for evento, matcher, comando in voci(foglio):
        if matcher is None:
            continue
        pezzi = matcher.split("|")
        if not any(p in STRUMENTI or p.startswith("mcp__") for p in pezzi):
            problemi.append(f"{nome_guardiano(comando)}: il matcher «{matcher}» ({evento}) non nomina nessuno strumento che esiste")
    return problemi


def non_partono(radice: Path, foglio: dict | None = None) -> list[str]:
    """Lancia ogni comando come processo con un evento innocuo: deve uscire con 0 e senza errori scritti."""
    radice = Path(radice)
    foglio = foglio or carica(radice)
    ambiente = {**os.environ, "CLAUDE_PROJECT_DIR": str(radice), "PYTHONDONTWRITEBYTECODE": "1",
                "PULIZIA_SOLO_ELENCO": "1"}  # la pulizia automatica solo elenca, non toglie nulla
    problemi = []
    with tempfile.TemporaryDirectory() as vuota:
        for evento, _matcher, comando in voci(foglio):
            evento_json = json.dumps({**EVENTO_INNOCUO, "hook_event_name": evento, "cwd": vuota})
            try:
                fatto = subprocess.run(["sh", "-c", comando], input=evento_json, capture_output=True, text=True,
                                       cwd=vuota, env=ambiente, timeout=60)
            except subprocess.TimeoutExpired:
                problemi.append(f"{nome_guardiano(comando)}: non risponde entro 60 secondi")
                continue
            if fatto.returncode != 0 or "Traceback" in fatto.stderr:
                problemi.append(f"{nome_guardiano(comando)}: esce con {fatto.returncode} {fatto.stderr.strip()[-200:]}")
    return problemi


def _differenze(percorso: Path, foglio: dict) -> str:
    """«(manca x; in più y)»: i guardiani che la copia non ha o ha di troppo."""
    if not percorso.is_file():
        return " (file assente)"
    testo = percorso.read_text(encoding="utf-8")
    if percorso.suffix == ".json":
        try:
            qui = nomi(json.loads(testo))
        except ValueError:
            qui = []
    else:
        qui = nomi_in_pagina(testo)
    vero = nomi(foglio)
    manca = [n for n in vero if n not in qui]
    inpiu = [n for n in qui if n not in vero]
    return f" (manca: {', '.join(manca) or '-'}; in più: {', '.join(inpiu) or '-'})"


def disallineati(radice: Path) -> list[str]:
    radice = Path(radice)
    foglio = carica(radice)
    problemi = list(file_mancanti(radice, foglio))
    esempio = radice / ESEMPIO
    if not esempio.is_file() or esempio.read_text(encoding="utf-8") != testo_esempio(foglio):
        problemi.append(f"{ESEMPIO} non è uguale a {FOGLIO}{_differenze(esempio, foglio)}: lancia python -m tools.guardiani_elenco")
    pagina = radice / PAGINA
    if not pagina.is_file() and (radice / "docs" / "architettura").is_dir():
        problemi.append(f"{PAGINA} non c'è, ma la cartella docs/architettura sì")
    elif pagina.is_file() and nomi_in_pagina(pagina.read_text(encoding="utf-8")) != nomi(foglio):
        problemi.append(f"{PAGINA} non nomina gli stessi guardiani di {FOGLIO}{_differenze(pagina, foglio)}: lancia python -m tools.guardiani_elenco")
    return problemi + matcher_senza_strumenti(foglio)


def riscrivi(radice: Path) -> None:
    radice = Path(radice)
    foglio = carica(radice)
    (radice / ESEMPIO).write_text(testo_esempio(foglio), encoding="utf-8")
    pagina = radice / PAGINA
    if pagina.is_file():
        pagina.write_text(con_blocco(pagina.read_text(encoding="utf-8"), foglio), encoding="utf-8")


def main(argv: list[str], radice: Path | None = None) -> int:
    radice = radice or Path.cwd()
    if "--controlla" not in argv:
        riscrivi(radice)
        return 0
    problemi = disallineati(radice) + non_partono(radice)
    for riga in problemi:
        print(riga)
    return 1 if problemi else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
