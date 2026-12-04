"""Copertura per riga degli script shell (bash), senza kcov: le prove Python girano con la traccia di bash (xtrace).

Come funziona: un file BASH_ENV attiva `set -x` in ogni bash lanciato dalle prove e scrive «file:riga» in un registro.
Le righe eseguibili si riconoscono dal testo (si saltano commenti, parole di chiusura come fi/done/esac, testo dentro
virgolette o heredoc, intestazioni di funzione). Una riga che non si può eseguire si esclude con il commento `cov-skip`.
Uno script che bash non può tracciare (zsh) va riscritto in bash oppure messo in ESCLUSI con il motivo.

    python -m tools.copertura_shell                # copertura di ogni script (lancia le prove che lo nominano)
    python -m tools.copertura_shell --controlla [base]   # per il land: righe nuove coperte, file mai sotto la base
    python -m tools.copertura_shell --aggiorna     # alza la base (mai la abbassa)
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
BASE_JSON = Path(__file__).with_name("copertura_shell_base.json")
ESCLUSI: dict[str, str] = {}  # script esclusi dalla misura, con il motivo (oggi nessuno)
SALTA = "cov-skip"
RIFERIMENTO = re.compile(r"^[\w./-]{1,100}$")
SOLO_PAROLE = re.compile(r"^(fi|done|esac|then|else|do|\{|\}|\(|\)|;;|;;&|;&)\s*(;;)?$")
INTESTAZIONE = re.compile(r"^(?:function\s++[\w:.-]++(?:\s*+\(\))?+|[\w:.-]++\s*+\(\))\s*+\{?+\s*+$")
PATTERN_CASE = re.compile(r"^[^\s()|]++(?:\s*+\|\s*+[^\s()|]++)*+\)\s*+(?:;;)?+\s*+$")
HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1")
HOOK = """exec 19>>"${COV_FILE:?}"
set -T
trap 'printf "+@@%s:%s@@\\n" "${BASH_SOURCE[0]}" "$LINENO" >&19' DEBUG
"""


def script_shell(radice: Path = RADICE) -> list[str]:
    trovati = [p.relative_to(radice).as_posix() for p in [*(radice / "tools").rglob("*.sh"), *(radice / "scripts").glob("*.sh")]]
    return sorted(f for f in trovati if f not in ESCLUSI)


def righe_eseguibili(testo: str) -> set[int]:
    """Numeri di riga (da 1) che bash può eseguire, secondo l'euristica descritta sopra."""
    righe: set[int] = set()
    fine_heredoc = None
    virgolette = None
    continua = False
    for numero, riga in enumerate(testo.splitlines(), 1):
        grezza = riga.strip()
        if fine_heredoc is not None:
            if grezza == fine_heredoc:
                fine_heredoc = None
            continue
        if virgolette is not None or continua:
            continua = grezza.endswith("\\")
            virgolette = _aggiorna_virgolette(riga, virgolette)
            continue
        continua = grezza.endswith("\\")
        saltata = (not grezza or grezza.startswith("#") or SALTA in riga or SOLO_PAROLE.match(grezza)
                   or INTESTAZIONE.match(grezza) or PATTERN_CASE.match(grezza))
        trovato = HEREDOC.search(riga)
        if trovato:
            fine_heredoc = trovato.group(2)
        virgolette = _aggiorna_virgolette(riga, None)
        if not saltata:
            righe.add(numero)
    return righe


def _aggiorna_virgolette(riga: str, aperta: str | None) -> str | None:
    """Tiene traccia delle virgolette lasciate aperte a fine riga (stringhe su più righe)."""
    pulita = re.sub(r"\\.", "", riga)
    if aperta is None:
        pulita = pulita.split(" #", 1)[0] if pulita.lstrip().startswith("#") is False else ""
    for carattere in pulita:
        if aperta is None and carattere in "'\"":
            aperta = carattere
        elif aperta == carattere:
            aperta = None
    return aperta


def leggi_traccia(testo: str, radice: Path = RADICE, conosciuti: list[str] | None = None) -> dict[str, set[int]]:
    """Righe eseguite per script. Una copia dello script in una cartella di prova conta per l'originale
    se ne ripete il percorso relativo (es. /tmp/x/tools/keep-awake/install.sh vale tools/keep-awake/install.sh)."""
    conosciuti = conosciuti if conosciuti is not None else script_shell(radice)
    visti: dict[str, set[int]] = {}
    base = str(radice.resolve())
    for m in re.finditer(r"\+@@(.+?):(\d+)@@", testo):
        # Solo testo, senza interrogare il disco: il percorso arriva dal registro della traccia (Sonar S6549).
        percorso = os.path.normpath(os.path.join(base, m.group(1)))
        if percorso.startswith(base + os.sep):
            relativo = Path(percorso[len(base) + 1:]).as_posix()
        else:
            relativo = next((c for c in conosciuti if percorso.endswith("/" + c)), "")
        if relativo:
            visti.setdefault(relativo, set()).add(int(m.group(2)))
    return visti


def prove_che_nominano(script: str, radice: Path = RADICE) -> list[str]:
    nome = Path(script).name
    return sorted(f"tests.{p.stem}" for p in (radice / "tests").glob("test_*.py") if nome in p.read_text(encoding="utf-8", errors="replace"))


def misura(scripts: list[str], radice: Path = RADICE) -> dict[str, set[int]]:
    """Lancia le prove che nominano gli script, con la traccia attiva, e restituisce le righe eseguite."""
    moduli = sorted({m for s in scripts for m in prove_che_nominano(s, radice)})
    if not moduli:
        return {}
    with tempfile.TemporaryDirectory() as cartella:
        hook, registro = Path(cartella) / "hook.sh", Path(cartella) / "traccia.log"
        hook.write_text(HOOK, encoding="utf-8")
        ambiente = {**os.environ, "BASH_ENV": str(hook), "COV_FILE": str(registro)}
        subprocess.run([sys.executable, "-m", "unittest", *moduli], cwd=radice, env=ambiente, capture_output=True, text=True, check=False)
        return leggi_traccia(registro.read_text(encoding="utf-8", errors="replace"), radice) if registro.exists() else {}


def percentuale(script: str, eseguite: dict[str, set[int]], radice: Path = RADICE) -> tuple[float, list[int]]:
    eseguibili = righe_eseguibili((radice / script).read_text(encoding="utf-8", errors="replace"))
    mancano = sorted(eseguibili - eseguite.get(script, set()))
    return (100.0 * (len(eseguibili) - len(mancano)) / len(eseguibili) if eseguibili else 100.0), mancano


def aggiorna(radice: Path = RADICE) -> int:
    scripts = script_shell(radice)
    eseguite = misura(scripts, radice)
    vecchia = json.loads(BASE_JSON.read_text(encoding="utf-8")) if BASE_JSON.exists() else {}
    nuova = {s: round(max(percentuale(s, eseguite, radice)[0], vecchia.get(s, 0.0)), 1) for s in scripts}
    BASE_JSON.write_text(json.dumps(nuova, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Base aggiornata: {len(nuova)} script.")
    return 0


def controlla(base: str) -> int:
    from tools.land_checks import added_lines, git
    cambiati = [r for r in git("diff", "--name-only", "--diff-filter=AMD", f"{base}...HEAD").splitlines() if r]
    toccati = [f for f in script_shell() if f in cambiati]
    if not toccati:
        print("Copertura shell: nessuno script toccato.")
        return 0
    eseguite = misura(toccati)
    basejson = json.loads(BASE_JSON.read_text(encoding="utf-8")) if BASE_JSON.exists() else {}
    nuove = added_lines(base)
    problemi = []
    for script in toccati:
        pct, mancano = percentuale(script, eseguite)
        if pct + 0.01 < basejson.get(script, 0.0):
            problemi.append(f"{script}: copertura {pct:.1f}% sotto la base {basejson[script]:.1f}%")
        problemi += [f"riga non eseguita da nessuna prova: {script}:{n}" for n in mancano if n in nuove.get(script, {})]
    if not problemi:
        print("Copertura shell: ok.")
        return 0
    print("Copertura shell NON superata:")
    for riga in problemi:
        print(f"  {riga}")
    return 1


def main(argv: list[str]) -> int:
    if argv[:1] == ["--aggiorna"]:
        return aggiorna()
    if argv[:1] == ["--controlla"]:
        base = argv[1] if len(argv) > 1 else "origin/main"
        if not RIFERIMENTO.match(base):
            print(f"riferimento non valido: {base}")
            return 2
        return controlla(base)
    scripts = script_shell()
    eseguite = misura(scripts)
    for s in scripts:
        pct, mancano = percentuale(s, eseguite)
        print(f"{s:42s} {pct:5.1f}%  mancano: {mancano[:20]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
