"""Copertura anche per ciò che non è Python: JavaScript dell'Ufficio (templates/**/*.js) e script shell.

JavaScript: le prove sono in tests/js/*.test.js (node:test, programmi caricati in un contesto finto, niente browser).
Il land si ferma se, toccando JavaScript o prove JS:
  - una riga nuova o cambiata che node può eseguire non è eseguita da nessuna prova;
  - la copertura di un file scende sotto quella registrata in tools/copertura_js_base.json (mai peggio di prima).
Script shell (.sh): se ne tocchi uno deve passare `bash -n` ed essere nominato da almeno una prova in tests/.
Se node manca e hai toccato JavaScript, il land si ferma (non passa in silenzio).

    python -m tools.copertura_js [base]       # controllo del land (base predefinita: origin/main)
    python -m tools.copertura_js --aggiorna   # alza la base alle coperture attuali (mai la abbassa)
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
BASE_JSON = Path(__file__).with_name("copertura_js_base.json")
RIFERIMENTO = re.compile(r"^[\w./-]{1,100}$")
E_JS = re.compile(r"^templates/.*\.js$")
E_PROVA_JS = re.compile(r"^tests/js/")
COMMENTO = re.compile(r"^\s*(//|/\*|\*|$)")


def leggi_lcov(testo: str) -> dict[str, dict[int, int]]:
    """{file: {riga: volte eseguita}} dai record lcov, solo per i file di templates/."""
    risultato: dict[str, dict[int, int]] = {}
    corrente = None
    for riga in testo.splitlines():
        if riga.startswith("SF:"):
            nome = riga[3:].strip()
            corrente = risultato.setdefault(nome, {}) if E_JS.match(nome) else None
        elif corrente is not None and riga.startswith("DA:"):
            numero, _, volte = riga[3:].partition(",")
            corrente[int(numero)] = int(volte.split(",")[0])
    return risultato


def percentuale(righe: dict[int, int]) -> float:
    return 100.0 * sum(1 for v in righe.values() if v > 0) / len(righe) if righe else 0.0


def righe_nuove_scoperte(cambiate: dict[str, dict[int, str]], copertura: dict[str, dict[int, int]]) -> list[str]:
    """Righe nuove o cambiate non eseguite: «file:riga». File mai caricato da una prova: conta ogni riga che non è commento."""
    scoperte: list[str] = []
    for file, righe in sorted(cambiate.items()):
        misurate = copertura.get(file)
        for numero, testo in sorted(righe.items()):
            if misurate is None:
                if not COMMENTO.match(testo):
                    scoperte.append(f"{file}:{numero}")
            elif misurate.get(numero) == 0:
                scoperte.append(f"{file}:{numero}")
    return scoperte


def sotto_la_base(copertura: dict[str, dict[int, int]], base: dict[str, float], file_js: list[str]) -> list[str]:
    problemi = []
    for file in file_js:
        attuale = percentuale(copertura.get(file, {}))
        if attuale + 0.01 < base.get(file, 0.0):
            problemi.append(f"{file}: copertura {attuale:.1f}% sotto la base {base[file]:.1f}%")
    return problemi


def misura(radice: Path = RADICE) -> dict[str, dict[int, int]]:
    """Lancia le prove JS con la copertura di node e ne legge il risultato."""
    prove = sorted(str(p) for p in (radice / "tests" / "js").glob("*.test.js"))
    if not prove:
        return {}
    with tempfile.TemporaryDirectory() as cartella:
        destinazione = Path(cartella) / "copertura.lcov"
        # Node gira fuori dal recinto: niente memoria dei programmi già letti, che sta nella cartella
        # provvisoria e chiunque potrebbe averci lasciato qualcosa (K62).
        env = {nome: valore for nome, valore in os.environ.items() if nome != "NODE_COMPILE_CACHE"}
        env["NODE_DISABLE_COMPILE_CACHE"] = "1"
        esito = subprocess.run(["node", "--test", "--experimental-test-coverage", "--test-reporter=lcov",
                                f"--test-reporter-destination={destinazione}", *prove], cwd=radice, capture_output=True,
                               text=True, check=False, env=env)
        if esito.returncode != 0:
            raise RuntimeError("una prova JavaScript è rossa:\n" + (esito.stdout + esito.stderr)[-1500:])
        return leggi_lcov(destinazione.read_text(encoding="utf-8")) if destinazione.exists() else {}


def tutti_i_js(radice: Path = RADICE) -> list[str]:
    return sorted(p.relative_to(radice).as_posix() for p in (radice / "templates").rglob("*.js"))


def problemi_shell(cambiati: list[str], radice: Path = RADICE) -> list[str]:
    problemi = []
    testi = [p.read_text(encoding="utf-8", errors="replace") for p in (radice / "tests").glob("*.py")]
    for file in cambiati:
        if not file.endswith(".sh") or not (radice / file).is_file():
            continue
        if subprocess.run(["bash", "-n", str(radice / file)], capture_output=True, check=False).returncode != 0:
            problemi.append(f"{file}: errore di sintassi (bash -n)")
        if not any(Path(file).name in t or Path(file).stem in t for t in testi):
            problemi.append(f"{file}: nessuna prova in tests/ lo nomina")
    return problemi


def aggiorna(radice: Path = RADICE) -> int:
    copertura = misura(radice)
    vecchia = json.loads(BASE_JSON.read_text(encoding="utf-8")) if BASE_JSON.exists() else {}
    nuova = {f: round(max(percentuale(copertura.get(f, {})), vecchia.get(f, 0.0)), 1) for f in tutti_i_js(radice)}
    BASE_JSON.write_text(json.dumps(nuova, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Base aggiornata: {len(nuova)} file JavaScript.")
    return 0


def main(argv: list[str]) -> int:
    if argv[:1] == ["--aggiorna"]:
        return aggiorna()
    base = argv[0] if argv else "origin/main"
    if not RIFERIMENTO.match(base):
        print(f"riferimento non valido: {base}")
        return 2
    from tools.land_checks import added_lines, git
    cambiati = [r for r in git("diff", "--name-only", "--diff-filter=AMD", f"{base}...HEAD").splitlines() if r]
    problemi = problemi_shell(cambiati)
    js_toccato = [f for f in cambiati if E_JS.match(f) or E_PROVA_JS.match(f)]
    if js_toccato:
        if shutil.which("node") is None:
            problemi.append("hai toccato JavaScript ma `node` non è installato: non posso misurare la copertura")
        else:
            try:
                copertura = misura()
            except RuntimeError as errore:
                problemi.append(str(errore))
            else:
                base_json = json.loads(BASE_JSON.read_text(encoding="utf-8")) if BASE_JSON.exists() else {}
                nuove = {f: r for f, r in added_lines(base).items() if E_JS.match(f)}
                problemi += [f"riga non coperta da nessuna prova JS: {r}" for r in righe_nuove_scoperte(nuove, copertura)]
                problemi += sotto_la_base(copertura, base_json, tutti_i_js())
    if not problemi:
        print("Copertura non Python: ok." if (js_toccato or cambiati) else "Copertura non Python: nulla da controllare.")
        return 0
    print("Copertura non Python NON superata:")
    for riga in problemi:
        print(f"  {riga}")
    print("(Scrivi prove in tests/js/*.test.js; la base si alza con `python -m tools.copertura_js --aggiorna`.)")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
