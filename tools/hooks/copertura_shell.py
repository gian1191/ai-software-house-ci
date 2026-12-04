"""Parte della regola «copertura al 100%»: righe eseguite degli script shell, senza strumenti esterni.

Ogni bash non interattiva legge il file indicato da BASH_ENV: lì mettiamo una trap DEBUG che annota
«cartella, file, riga» di ogni comando eseguito (funziona anche con la bash 3.2 del Mac).
Solo libreria standard.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

TRAP = """set -T
__COP_DA="$PWD"
trap '[ -n "${BASH_SOURCE:-}" ] && printf "%s\\t%s\\t%s\\n" "$__COP_DA" "$BASH_SOURCE" "$LINENO" >> "$COPERTURA_SHELL_LOG"' DEBUG
"""
SOLO_STRUTTURA = {"then", "else", "fi", "do", "done", "esac", "{", "}", "(", ")", ";;", "in", ";&", ";;&"}
INIZIO_FUNZIONE = re.compile(r"(function +)?[\w:.-]+ *\(\) *\{?")
HEREDOC = re.compile(r"(?<!<)<<(?!<)-? *\\?[\"']?([A-Za-z_]\w*)")
CHIUSURA = re.compile(r"(done|fi|esac|\}|\))(?![\w])[^;&|]*")


def ambiente(cartella: Path) -> dict[str, str]:
    """Variabili da aggiungere alle prove perché ogni script bash lanciato venga misurato."""
    trap = cartella / "trap.sh"
    trap.write_text(TRAP, encoding="utf-8")
    return {"BASH_ENV": str(trap), "COPERTURA_SHELL_LOG": str(cartella / "shell.log")}


def _stato(riga: str, virgolette: str, aperte: int) -> tuple[str, int, str]:
    """(virgoletta ancora aperta, parentesi di `$(` e `=(` aperte, riga senza commento)."""
    i, fine = 0, len(riga)
    while i < fine:
        c = riga[i]
        if c == "\\" and virgolette != "'":
            i += 2
            continue
        if virgolette:
            virgolette = "" if c == virgolette else virgolette
        elif c in "\"'":
            virgolette = c
        elif c == "#" and (i == 0 or riga[i - 1] in " \t;"):
            fine = i
            break
        elif c == "(" and (aperte or (i and riga[i - 1] in "$=")):
            aperte += 1
        elif c == ")" and aperte:
            aperte -= 1
        i += 1
    return virgolette, aperte, riga[:fine]


def _e_comando(testo: str, in_case: bool) -> bool:
    if in_case:  # «modello)» davanti a un comando, o da solo
        modello = re.match(r"\(?[^()$`]*\)", testo)
        if modello:
            testo = testo[modello.end():].strip()
    if not testo or testo in SOLO_STRUTTURA or INIZIO_FUNZIONE.fullmatch(testo):
        return False
    return not CHIUSURA.fullmatch(testo)


def comandi(testo: str) -> list[list[int]]:
    """Righe eseguibili, a gruppi: un comando su più righe è un gruppo, coperto se ne è eseguita una."""
    gruppi: list[list[int]] = []
    gruppo: list[int] = []
    pezzi: list[str] = []
    virgolette, aperte, profondita_case, fine_testo = "", 0, 0, ""
    for numero, riga in enumerate(testo.splitlines(), 1):
        if fine_testo:  # corpo di un here-document: fa parte del comando che lo apre
            gruppi[-1].append(numero)
            fine_testo = "" if riga.strip() == fine_testo else fine_testo
            continue
        virgolette, aperte, pulita = _stato(riga, virgolette, aperte)
        if not gruppo and not pulita.strip():
            continue
        gruppo.append(numero)
        pezzi.append(pulita.strip().removesuffix("\\"))
        if virgolette or aperte or re.search(r"(\\|\||&&)$", pulita.rstrip()):
            continue
        intero = " ".join(pezzi).strip()
        if intero == "esac" or intero.startswith("esac "):
            profondita_case = max(0, profondita_case - 1)
        if _e_comando(intero, profondita_case > 0):
            gruppi.append(gruppo)
            documento = HEREDOC.search(intero)
            fine_testo = documento[1] if documento else ""
        if re.match(r"case\b.*\bin$", intero):
            profondita_case += 1
        gruppo, pezzi = [], []
    if gruppo:
        gruppi.append(gruppo)
    return gruppi


def dentro(percorso: str, basi: tuple[str, ...]) -> str:
    """Percorso relativo al progetto, o vuoto se è fuori. Solo testo: il percorso arriva da un registro,
    quindi non si interroga il disco."""
    for base in basi:
        pulito = os.path.normpath(os.path.join(base, percorso))
        if pulito.startswith(base + os.sep):
            return Path(pulito[len(base) + 1:]).as_posix()
    return ""


def eseguite(log: Path, radice: Path) -> dict[str, set[int]]:
    """{file relativo alla radice: righe eseguite} dal registro della trap."""
    risultato: dict[str, set[int]] = {}
    if not log.exists():
        return risultato
    basi = (os.path.abspath(radice), os.path.realpath(radice))
    for voce in log.read_text(encoding="utf-8", errors="replace").splitlines():
        parti = voce.split("\t")
        if len(parti) != 3 or not parti[2].isdigit():
            continue
        nome = dentro(os.path.join(parti[0], parti[1]), basi)
        if nome:
            risultato.setdefault(nome, set()).add(int(parti[2]))
    return risultato


def scoperte(radice: Path, file_sh: list[str], viste: dict[str, set[int]]) -> list[str]:
    """«file:riga» di ogni comando mai eseguito dalle prove."""
    mancanti = []
    for nome in file_sh:
        righe = viste.get(nome, set())
        testo = (radice / nome).read_text(encoding="utf-8", errors="replace")
        mancanti += [f"{nome}:{g[0]}" for g in comandi(testo) if not righe.intersection(g)]
    return mancanti
