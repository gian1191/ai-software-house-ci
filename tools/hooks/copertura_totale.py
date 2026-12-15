#!/usr/bin/env python3
"""Regola dei progetti nuovi: copertura delle righe al 100%, per qualsiasi linguaggio.

Si lancia dalla radice del progetto: la casa lo usa come comando di test, GitHub come controllo, e con
`--hook` fa da hook di Claude che ferma `git push`. Solo libreria standard (più `coverage` e `node`).

- Python, JavaScript semplice e shell si misurano da soli. Prove: test_*.py in tests/ (unittest),
  *.test.js/.mjs/.cjs (node:test), *.test.sh.
- Qualsiasi altro linguaggio (TypeScript, Go, Swift, Rust, uno nato domani) è ammesso: nel file
  copertura.json si dichiara il comando che lancia le prove e scrive un rapporto lcov:
  {"misure": [{"estensioni": [".ts", ".tsx"], "prepara": "npm install",
               "comando": "npx vitest run --coverage --coverage.reporter=lcov", "lcov": "coverage/lcov.info",
               "compila": "npx tsc --noEmit"}]}
Con --mutazioni (lo fa il giro di notte, copertura_notte.py), raggiunto il 100% si rovesciano a campione
confronti e valori: le prove devono fallire.
Uscita: 0 tutto a posto; 1 una prova è rossa; 3 prove verdi ma copertura sotto il 100% (o non dichiarata).
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlparse

sys.path.append(str(Path(__file__).resolve().parent))
import copertura_mutazioni  # noqa: E402
import copertura_shell  # noqa: E402  (sta accanto a questo file, anche nella copia dentro il progetto)


def _per_node_della_copia(env):
    """Le stesse due cose di `per_node` della casa, scritte qui per la copia dentro un progetto (G44): una copia di
    `env` senza NODE_COMPILE_CACHE e con NODE_DISABLE_COMPILE_CACHE=1. Così la protezione la mettiamo noi, non
    chi lancia il controllo."""
    pulito = {nome: valore for nome, valore in env.items() if nome != "NODE_COMPILE_CACHE"}
    pulito["NODE_DISABLE_COMPILE_CACHE"] = "1"
    return pulito


def _funzione_per_node():
    """`per_node` di tools/ambiente_pulito.py: l'ambiente di Node senza la memoria della cartella provvisoria (G14).

    Si carica solo nella casa, dove questo file sta in tools/hooks/ e la funzione una cartella sopra. La copia
    dentro un progetto (tools/copertura_totale.py) non ce l'ha: lì la cartella sopra è quella del progetto, il cui
    codice non si carica mai qui dentro, e si usa `_per_node_della_copia`, scritta in questo file."""
    qui = Path(__file__).resolve().parent
    file = qui.parent / "ambiente_pulito.py"
    if qui.name != "hooks" or not file.is_file():
        return _per_node_della_copia
    spec = importlib.util.spec_from_file_location("ambiente_pulito_della_casa", file)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo.per_node


per_node = _funzione_per_node()

ROSSO, SOTTO = 1, 3
DICHIARAZIONI = "copertura.json"
SALTATE = {".git", "node_modules", ".venv", "venv", "__pycache__"}
CARTELLE_PROVE = {"tests", "test", "__tests__", "spec"}
PY, JS, SHELL = {".py"}, {".js", ".mjs", ".cjs"}, {".sh", ".bash"}
PAGINE = {".html", ".htm"}
# Tutto ciò che non è in questo elenco è codice, e va misurato.
NON_CODICE = set("""md txt rst adoc json jsonl yml yaml toml ini cfg conf lock xml csv tsv svg png jpg jpeg gif webp
ico icns pdf docx xlsx pptx woff woff2 ttf otf mp3 mp4 mov wav css scss less sass plist env example properties map
snap db sqlite sqlite3 webmanifest zip gz mod sum sql pbxproj xcworkspacedata xcscheme storyboard xib entitlements
strings xcstrings gradle sln csproj log pem crt po mo bin parquet""".split())
PROPRI = {"tools/copertura_totale.py", "tools/copertura_shell.py", "tools/copertura_mutazioni.py"}
CONFIGURAZIONE = re.compile(r"[^/]+\.config\.[cm]?[jt]s|.*\.d\.[cm]?ts")


def file_del_progetto(radice: Path) -> list[str]:
    """I file che git conosce o aggiungerebbe; fuori da un repository, tutti quelli della cartella."""
    esito = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=radice,
                           capture_output=True, text=True, check=False)
    if esito.returncode == 0:
        nomi = [n for n in esito.stdout.split("\0") if n]
    else:
        nomi = [p.relative_to(radice).as_posix() for p in radice.rglob("*")]
    return sorted(n for n in set(nomi) if not SALTATE.intersection(Path(n).parts) and (radice / n).is_file())


def tipo(radice: Path, nome: str) -> str:
    """Estensione del file di codice; vuoto se non è codice. Gli script senza estensione si leggono dalla prima riga."""
    estensione = Path(nome).suffix.lower()
    if estensione:
        return "" if estensione[1:] in NON_CODICE else estensione
    with open(radice / nome, "rb") as aperto:
        prima = aperto.readline(200)
    if not prima.startswith(b"#!"):
        return ""
    return ".sh" if re.search(rb"[/ ](ba)?sh\b", prima) else "(script senza estensione)"


def e_prova(nome: str) -> bool:
    percorso = Path(nome)
    if any(c in CARTELLE_PROVE or c.endswith("Tests") for c in percorso.parts[:-1]):
        return True
    return bool(re.search(r"(\.test|\.spec|_test|Tests?)$", percorso.stem))


class _Script(HTMLParser):
    """Cerca JavaScript scritto dentro la pagina: lì le prove non lo misurano."""

    def __init__(self) -> None:
        super().__init__()
        self.dentro = False
        self.trovato = False

    def handle_starttag(self, tag, attrs):
        valori = dict(attrs)
        genere = (valori.get("type") or "").lower()
        self.dentro = tag == "script" and "src" not in valori and not genere.endswith(("json", "importmap"))

    def handle_endtag(self, tag):
        self.dentro = False

    def handle_data(self, data):
        self.trovato = self.trovato or (self.dentro and bool(data.strip()))


def vie_di_fuga(radice: Path, sorgenti: dict[str, str]) -> list[str]:
    """Modi di far sfuggire del codice alla misura."""
    problemi = []
    for nome, genere in sorgenti.items():
        if genere in PAGINE:
            pagina = _Script()
            pagina.feed((radice / nome).read_text(encoding="utf-8", errors="replace"))
            if pagina.trovato:
                problemi.append(f"{nome}: JavaScript dentro la pagina; spostalo in un file a parte e collaudalo")
        elif genere in JS and "node:coverage" in (radice / nome).read_text(encoding="utf-8", errors="replace"):
            problemi.append(f"{nome}: togli i commenti che escludono righe dalla copertura (node:coverage)")
    return problemi


def _lancia(comando: list[str], radice: Path, ambiente: dict) -> tuple[bool, str]:
    try:
        esito = subprocess.run(comando, cwd=radice, env=ambiente, capture_output=True, text=True, check=False)
    except OSError as errore:
        print(f"non riesco a lanciare {comando[0]}: {errore}")
        return False, ""
    uscita = esito.stdout + esito.stderr
    print(uscita, end="", flush=True)
    return esito.returncode == 0, uscita


def prova_python(radice: Path, prove: list[str], sorgenti: list[str], tmp: Path, ambiente: dict) -> tuple[bool, list[str]]:
    """(prove verdi, cosa manca al 100%)."""
    if not prove:
        return True, [f"{n}: nessuna prova Python in tests/" for n in sorgenti]
    unittest = ["-m", "unittest", "discover", "-s", "tests"]
    if not sorgenti:
        return _lancia([sys.executable, *unittest], radice, ambiente)[0], []
    base = radice.resolve().as_posix()
    saltare = [f"{base}/{d}/*" for d in ("tests", "node_modules", ".venv", "venv")] + [f"{base}/{p}" for p in sorted(PROPRI)]
    regole = tmp / "coveragerc"
    regole.write_text(f"[run]\nsource = {base}\npatch = subprocess\ndata_file = {tmp / 'dati'}\nomit =\n    "
                      + "\n    ".join(saltare)
                      + "\n[report]\ninclude_namespace_packages = true\nfail_under = 100\nshow_missing = true\n"
                        "skip_covered = true\nexclude_lines =\n    if __name__ == .__main__.:\n", encoding="utf-8")
    copertura = [sys.executable, "-m", "coverage"]
    verdi, _ = _lancia([*copertura, "run", f"--rcfile={regole}", *unittest], radice, ambiente)
    if not verdi:
        return False, []
    _lancia([*copertura, "combine", f"--rcfile={regole}"], radice, ambiente)
    completa, rapporto = _lancia([*copertura, "report", f"--rcfile={regole}"], radice, ambiente)
    if completa:
        return True, []
    righe = [r for r in rapporto.splitlines() if "%" in r]
    return True, righe or [f"coverage non ha dato il rapporto: {rapporto.strip()[-300:]}"]


def scoperte_lcov(lcov: str, radice: Path, sorgenti: list[str]) -> list[str]:
    """Cosa manca al 100% secondo un rapporto lcov: file assenti, senza righe o con righe mai eseguite."""
    basi = (os.path.abspath(radice), os.path.realpath(radice))
    misurate: dict[str, dict[int, int]] = {}
    corrente = None
    for riga in lcov.splitlines():
        if riga.startswith("SF:"):
            nome = copertura_shell.dentro(riga[3:].strip(), basi)
            corrente = misurate.setdefault(nome, {}) if nome else None
        elif corrente is not None and riga.startswith("DA:"):
            numero, volte = riga[3:].split(",")[:2]
            corrente[int(numero)] = max(int(volte), corrente.get(int(numero), 0))
    mancanti = []
    for nome in sorgenti:
        righe = misurate.get(nome)
        if not righe:
            mancanti.append(f"{nome}: nessuna prova lo misura")
        elif zero := [str(n) for n, volte in sorted(righe.items()) if volte == 0]:
            mancanti.append(f"{nome}: righe non eseguite {', '.join(zero[:20])}")
    return mancanti


def caricati_da_node(registro: Path, radice: Path) -> set[str]:
    """I file del progetto che node ha caricato, dal registro grezzo di V8 (NODE_V8_COVERAGE). Il rapporto lcov
    non basta: node vi toglie da solo i file delle cartelle test/, anche quelli caricati dalle prove."""
    basi = (os.path.abspath(radice), os.path.realpath(radice))
    caricati = set()
    for file in sorted(registro.glob("*.json")):
        try:
            voci = json.loads(file.read_text(encoding="utf-8", errors="replace"))["result"]
        except (ValueError, KeyError, TypeError):
            continue
        indirizzi = [urlparse(str(voce.get("url", ""))) for voce in voci]
        caricati |= {copertura_shell.dentro(unquote(u.path), basi) for u in indirizzi if u.scheme == "file"}
    return caricati - {""}


def prova_js(radice: Path, prove: list[str], sorgenti: list[str], tmp: Path, ambiente: dict) -> tuple[bool, list[str]]:
    if not prove:
        return True, [f"{n}: nessuna prova JavaScript (*.test.js)" for n in sorgenti]
    node = shutil.which("node", path=ambiente.get("PATH"))
    if node is None:
        print("node non è installato: non posso lanciare le prove JavaScript")
        return False, []
    lcov = tmp / "js.lcov"
    verdi, _ = _lancia([node, "--test", "--experimental-test-coverage", "--test-reporter=spec",
                        "--test-reporter-destination=stdout", "--test-reporter=lcov",
                        f"--test-reporter-destination={lcov}", *prove], radice, ambiente)
    if not verdi:
        return False, []
    return True, scoperte_lcov(lcov.read_text(encoding="utf-8") if lcov.exists() else "", radice, sorgenti)


def dichiarate(radice: Path) -> tuple[list[dict], list[str]]:
    """(misure di copertura.json, errori). Python e shell non si possono ridefinire."""
    percorso = radice / DICHIARAZIONI
    if not percorso.exists():
        return [], []
    try:
        misure = json.loads(percorso.read_text(encoding="utf-8"))["misure"]
        for misura in misure:
            misura["estensioni"] = {e.lower() for e in misura["estensioni"]} - PY - SHELL
            if not (misura["comando"].strip() and misura["lcov"].strip()):
                raise ValueError("comando o lcov vuoto")
    except (ValueError, KeyError, TypeError, AttributeError) as errore:
        return [], [f"{DICHIARAZIONI} non valido: {errore!r}"]
    return misure, []


def prova_dichiarata(radice: Path, misura: dict, sorgenti: list[str], ambiente: dict) -> tuple[bool, list[str]]:
    base = os.path.abspath(radice)
    destinazione = os.path.normpath(os.path.join(base, misura["lcov"]))
    if not destinazione.startswith(base + os.sep):  # il rapporto si cancella e si rilegge: mai fuori dal progetto
        return True, [f"{DICHIARAZIONI}: il rapporto {misura['lcov']} deve stare dentro il progetto"]
    rapporto = Path(destinazione)
    rapporto.unlink(missing_ok=True)  # un rapporto vecchio non vale
    for passo in (misura.get("prepara"), misura["comando"]):
        if passo and not _lancia(shlex.split(passo), radice, ambiente)[0]:
            return False, []
    if not rapporto.is_file():
        return True, [f"{misura['comando']}: non ha scritto il rapporto {misura['lcov']}"]
    return True, scoperte_lcov(rapporto.read_text(encoding="utf-8", errors="replace"), radice, sorgenti)


def mutazioni(radice: Path, sorgenti: dict[str, str], misure: list[dict], prove: tuple[list[str], list[str], list[str]],
              ambiente: dict) -> list[str]:
    """A copertura raggiunta: le prove devono accorgersi di piccole modifiche fatte apposta al codice."""
    py_prove, js_prove, sh_prove = prove
    altrove = set().union(*(m["estensioni"] for m in misure))
    linguaggi = [copertura_mutazioni.Linguaggio(nome, [n for n, t in sorgenti.items() if t in estensioni - altrove])
                 for nome, estensioni in (("Python", PY), ("JavaScript", JS), ("shell", SHELL))]
    comandi = [[sys.executable, "-m", "unittest", "discover", "-s", "tests"]] if py_prove else []
    if js_prove:
        comandi.append([shutil.which("node", path=ambiente.get("PATH")) or "node", "--test", *js_prove])
    comandi += [["bash", n] for n in sh_prove]
    prepara = []
    for misura in misure:
        suoi = [n for n, t in sorgenti.items() if t in misura["estensioni"]]
        if suoi:
            linguaggi.append(copertura_mutazioni.Linguaggio(", ".join(sorted(misura["estensioni"])), suoi,
                                                            misura.get("compila")))
            comandi.append(shlex.split(misura["comando"]))
            prepara += [shlex.split(misura["prepara"])] if misura.get("prepara") else []
    pulito = per_node({**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    return copertura_mutazioni.verifica(radice, [x for x in linguaggi if x.file], comandi, prepara, pulito)


def controlla(radice: Path, con_mutazioni: bool = False) -> tuple[int, list[str]]:
    """Lancia tutte le prove e restituisce (codice di uscita, cosa manca)."""
    nomi = [n for n in file_del_progetto(radice) if n not in PROPRI]
    tipi = {n: t for n in nomi if (t := tipo(radice, n))}
    prove = [n for n in tipi if e_prova(n)]
    sorgenti = {n: t for n, t in tipi.items() if n not in prove and not CONFIGURAZIONE.fullmatch(n)}
    misure, mancanti = dichiarate(radice)
    altrove = set().union(*(m["estensioni"] for m in misure))

    def di(elenco, estensioni: set[str]) -> list[str]:
        return [n for n in elenco if tipi[n] in estensioni - altrove]

    py_prove = [n for n in di(prove, PY) if Path(n).parts[0] == "tests" and Path(n).name.startswith("test")]
    js_prove = [n for n in di(prove, JS) if Path(n).stem.endswith(".test")]
    sh_prove = [n for n in di(prove, SHELL) if Path(n).stem.endswith(".test")]
    with tempfile.TemporaryDirectory() as cartella:
        tmp = Path(cartella)
        ambiente = per_node({**os.environ, **copertura_shell.ambiente(tmp), "PYTHONDONTWRITEBYTECODE": "1",
                             "NODE_V8_COVERAGE": str(tmp / "v8")})
        esiti = [prova_python(radice, py_prove, di(sorgenti, PY), tmp, ambiente),
                 prova_js(radice, js_prove, di(sorgenti, JS), tmp, ambiente)]
        for misura in misure:
            suoi = [n for n, t in sorgenti.items() if t in misura["estensioni"]]
            if suoi:
                esiti.append(prova_dichiarata(radice, misura, suoi, ambiente))
        esiti += [(_lancia(["bash", n], radice, ambiente)[0], []) for n in sh_prove]
        if not all(verdi for verdi, _ in esiti):
            return ROSSO, []
        mancanti += [voce for _, voci in esiti for voce in voci]
        viste = copertura_shell.eseguite(Path(ambiente["COPERTURA_SHELL_LOG"]), radice)
        mancanti += [f"{r}: comando shell mai eseguito dalle prove (lancialo con bash)"
                     for r in copertura_shell.scoperte(radice, di(sorgenti, SHELL), viste)]
        # B57: JavaScript e shell che sembrano prove (cartella test/, …Test.js) ma che nessun comando lancia non
        # sono né provati né misurati. Un file di aiuto che le prove caricano (node) o eseguono (bash) va bene.
        # Python no: coverage misura tutto fuori da tests/.
        lanciate = set(js_prove + sh_prove) | caricati_da_node(tmp / "v8", radice) | set(viste)
    note = PY | JS | SHELL | PAGINE | altrove
    mancanti += [f"{n}: linguaggio {t} senza misura; dichiarala in {DICHIARAZIONI} (comando e rapporto lcov)"
                 for n, t in sorgenti.items() if t not in note]
    mancanti += vie_di_fuga(radice, sorgenti)
    mancanti += [f"{n}: prova mai lanciata: rinominala *.test{Path(n).suffix} oppure spostala"
                 for n in di(prove, JS | SHELL) if n not in lanciate]
    if con_mutazioni and not mancanti:
        mancanti = mutazioni(radice, sorgenti, misure, (py_prove, js_prove, sh_prove), ambiente)
    return (SOTTO, mancanti) if mancanti else (0, [])


def riepilogo(codice: int, mancanti: list[str]) -> str:
    """Comincia con «FAIL: »: è ciò che la casa rimanda al Developer."""
    if codice == 0:
        return "Copertura al 100%: ok."
    if codice == ROSSO:
        return "FAIL: almeno una prova è rossa: la copertura si misura quando sono tutte verdi."
    righe = ["FAIL: copertura al 100% non raggiunta (le prove sono verdi, mancano prove o misure)",
             f"Vietato escludere righe. Linguaggi diversi da Python, JavaScript e shell: {DICHIARAZIONI}.",
             *(f"  {voce}" for voce in mancanti[:30])]
    if len(mancanti) > 30:
        righe.append(f"  … e altre {len(mancanti) - 30}")
    return "\n".join(righe)


def hook(testo: str, radice: Path) -> tuple[int, str]:
    """Hook PreToolUse di Claude nel progetto: `git push` passa solo con la copertura al 100%."""
    try:
        comando = str(json.loads(testo)["tool_input"]["command"])
    except (ValueError, KeyError, TypeError):
        return 0, ""
    if not re.search(r"\bgit\b[^;&|\n]*\bpush\b", comando):
        return 0, ""
    with redirect_stdout(io.StringIO()):
        codice, mancanti = controlla(radice)
    return (2, riepilogo(codice, mancanti)) if codice else (0, "")


def main(argv: list[str]) -> int:
    if argv[:1] == ["--hook"]:
        codice, messaggio = hook(sys.stdin.read(), Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd()))
        if messaggio:
            print(messaggio, file=sys.stderr)
        return codice
    codice, mancanti = controlla(Path.cwd(), argv == ["--mutazioni"])
    print("\n" + riepilogo(codice, mancanti))
    return codice


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
