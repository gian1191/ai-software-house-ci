"""Controlli di qualità prima di pubblicare su main (usati da tools/session_sync.sh land).

Guardano solo le righe AGGIUNTE dal diff rispetto a origin/main: i difetti già presenti non
bloccano nessuno, quelli nuovi sì. Due gruppi:
  - stile e tipi, come i controlli automatici della casa (ruff con le stesse regole, mypy);
  - regole Sonar più frequenti, cercate a mano sulle righe nuove (Sonar vero gira su SonarCloud
    dopo il push: sonar-scanner non è installato in locale).

    python -m tools.land_checks [base]      # base predefinita: origin/main
    python -P -m tools.land_checks --repo <cartella> [base]   # K04: controllore della casa, lavoro guardato da fuori

Una riga può essere esclusa con il commento `land-ok` (da usare solo con un buon motivo).
Esce con 1 se c'è almeno un problema, con 2 se gli argomenti non vanno.
"""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

from tools import controllo_utf8, dati_privati, fix_con_prova, riferimento_git, workspace
from tools.ramo_base import riferimento

WAIVER = "land-ok"
MYPY_CASA = Path(__file__).resolve().parent / "mypy_casa.ini"  # G17: accanto al controllore, nella copia fidata
LOCAL_HOSTS = ("localhost", "127.0.0.1", "0.0.0.0", "[::1]", "example.", "www.w3.org", "schemas.", "xmlns")
REQUEST_SOURCES = re.compile(r"self\.path|parse_qs|query\[|query\.get|unquote\(|request\.|\.args\.get|\.form\[")
PATH_SINKS = re.compile(r"\bopen\(|\bPath\(|os\.path\.join\(|\.read_text\(|\.read_bytes\(|send_file\(|send_from_directory\(")
PATH_GUARDS = re.compile(r"resolve\(|is_relative_to|commonpath|safe_|check_path|normalize_path|secure_filename")
RE_CALLS = re.compile(r"\bre\.(?:compile|match|search|sub|findall|fullmatch|split|finditer)\(\s*r?(['\"])(.*?)\1")
NESTED_QUANTIFIER = re.compile(r"\([^()+*]*[+*][^()]*\)[+*]|\.\*\.\*|\.\+\.\+")
SHELL_SINGLE_BRACKET = re.compile(r"(?:^|[;&|(]\s*|\b(?:if|elif|while|until)\s+|!\s+)\[ ")


class GitNonLeggibile(RuntimeError):
    """G47: git non è riuscito a dire cosa è cambiato. Non vuol dire «niente di cambiato»: i controlli non hanno guardato."""

    def __init__(self, comando: str, motivo: str) -> None:
        super().__init__(f"{comando}, {motivo}")
        self.comando, self.motivo = comando, motivo


def git(*args: str) -> str:
    """L'uscita di git. Se git non riesce (argomento rifiutato, git che non parte, uscita diversa da 0) alza GitNonLeggibile:
    un testo vuoto vuole dire solo «git ha risposto vuoto»."""
    command: list[str] = []
    for arg in args:
        # «%» serve al formato di `git log` (--format=%B%x00): prima era rifiutato e il controllo dei commit non vedeva niente.
        if not re.match(r"^[\w./:@^~=,+%-]{1,300}$", arg):
            raise GitNonLeggibile(f"git {' '.join(command)}"[:120], f"argomento rifiutato {arg[:60]!r}")
        command.append(arg)
    testo = f"git {' '.join(command)}"[:120]
    try:
        res = workspace.lancia_git(Path.cwd(), *command, text=True, errors="replace")
    except (OSError, workspace.WorkspaceError) as problema:
        raise GitNonLeggibile(testo, f"git non parte: {problema}") from problema
    if res.returncode != 0:
        dettaglio = next((riga.strip() for riga in res.stderr.splitlines() if riga.strip()), "")[:160]
        raise GitNonLeggibile(testo, f"uscita {res.returncode}" + (f": {dettaglio}" if dettaglio else ""))
    return res.stdout


def added_lines(base: str) -> dict[str, dict[int, str]]:
    """{file: {numero riga: testo}} delle righe aggiunte o modificate rispetto a base."""
    result: dict[str, dict[int, str]] = {}
    current, number = None, 0
    for line in git(*riferimento_git.diff_testo("-U0", "--diff-filter=AM", f"{base}...HEAD")).splitlines():
        if line.startswith("+++ "):
            current = riferimento_git.percorso_nuovo(line)
            if current:
                result.setdefault(current, {})
        elif line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            number = int(match.group(1)) if match else 0
        elif current and line.startswith("+"):
            result[current][number] = line[1:]
            number += 1
    return result


def rule_findings(path: str, lines: dict[int, str]) -> list[tuple[str, int, str]]:
    """Regole Sonar note sulle righe nuove di un file: [(file, riga, messaggio)]."""
    found: list[tuple[str, int, str]] = []
    suffix = Path(path).suffix
    is_shell = suffix in (".sh", ".bash") or path.endswith("keep-awake")
    for number, text in lines.items():
        if WAIVER in text or tests_only(path):
            continue
        code = text.split("#", 1)[0] if suffix == ".py" else text
        if suffix in (".py", ".js", ".sh", ".bash", ".html") and re.search(r"http:/{2}(?!" + "|".join(re.escape(h) for h in LOCAL_HOSTS) + ")[\\w.-]+", code):
            found.append((path, number, "indirizzo http:// scritto nel codice: usa https:// (o una variabile di configurazione)"))
        if suffix == ".py":
            if REQUEST_SOURCES.search(code) and PATH_SINKS.search(code) and not PATH_GUARDS.search(code):
                found.append((path, number, "percorso preso dalla richiesta e usato senza controllo: verifica che resti dentro la cartella consentita"))
            for match in RE_CALLS.finditer(code):
                if NESTED_QUANTIFIER.search(match.group(2)):
                    found.append((path, number, "espressione regolare che può diventare lentissima (quantificatori annidati): semplificala"))
        if is_shell and SHELL_SINGLE_BRACKET.search(code):
            found.append((path, number, "in shell usa `[[ ... ]]` al posto di `[ ... ]`"))
    return found


SUBPROCESS_CALLS = {"run", "Popen", "call", "check_call", "check_output"}
VALIDATION_CALLS = {"match", "fullmatch", "search"}


def _is_subprocess_call(node: ast.AST) -> bool:
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in SUBPROCESS_CALLS
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "subprocess")


def _validated_names(function: ast.AST) -> set[str]:
    """Nomi passati a re.match/fullmatch/search o a `x.match(...)` dentro la funzione (controllati con una regex)."""
    names: set[str] = set()
    for node in ast.walk(function):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in VALIDATION_CALLS:
            names.update(a.id for a in node.args if isinstance(a, ast.Name))
    return names


def argument_findings(path: str, lines: dict[int, str]) -> list[tuple[str, int, str]]:
    """Sonar S8705 (iniezione di argomenti): parametro di funzione messo in una lista di subprocess senza regex di controllo."""
    if not path.endswith(".py") or tests_only(path) or not Path(path).exists():
        return []
    try:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError, OSError):
        return []
    found: list[tuple[str, int, str]] = []
    for function in ast.walk(tree):
        if not isinstance(function, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        params = {a.arg for a in function.args.args + function.args.kwonlyargs} - {"self", "cls"}
        controllati = _validated_names(function)
        for node in ast.walk(function):
            if not (isinstance(node, ast.Call) and _is_subprocess_call(node) and node.args and isinstance(node.args[0], ast.List)):
                continue
            if node.lineno not in lines or WAIVER in lines[node.lineno]:
                continue
            for element in node.args[0].elts[1:]:
                if isinstance(element, ast.Name) and element.id in params and element.id not in controllati:
                    found.append((path, node.lineno, f"`{element.id}` arriva da fuori e finisce negli argomenti di un comando senza controllo: "
                                  "validalo con una regex stretta prima (Sonar S8705)"))
    return found


def tests_only(path: str) -> bool:
    return path.startswith("tests/")


def is_note(message: str) -> bool:
    """True se il messaggio dello strumento è una nota informativa (mypy «note: ...»)."""
    return message.lstrip().startswith("note:")


def tool_findings(files: list[str], added: dict[str, dict[int, str]]) -> list[tuple[str, int, str]]:
    """ruff (stesse regole della casa) e mypy sui file Python toccati, tenendo solo le righe nuove."""
    py = [f for f in files if f.endswith(".py") and Path(f).exists()]
    if not py:
        return []
    found: list[tuple[str, int, str]] = []
    commands = [
        ([sys.executable, "-P", "-m", "ruff", "check", "--isolated", "--select", "E9,F63,F7,F82", "--output-format", "concise", *py], "stile"),
    ]
    # G17: le impostazioni di mypy sono quelle della casa: pyproject.toml, setup.cfg e mypy.ini del lavoro non contano.
    if MYPY_CASA.is_file():
        commands.append(([sys.executable, "-P", "-m", "mypy", f"--config-file={MYPY_CASA}", "--no-error-summary",
                          "--cache-dir=/dev/null", *py], "tipi"))
    else:
        found.append((py[0], 0, f"tipi: manca il file delle impostazioni della casa ({MYPY_CASA})"))
    for argv, label in commands:
        res = subprocess.run(argv, capture_output=True, text=True, check=False)
        if "No module named" in res.stderr:
            print(f"  (salto il controllo {label}: strumento non installato)")
            continue
        for line in res.stdout.splitlines():
            match = re.match(r"(.+?):(\d+):(?:\d+:)?\s*(.*)", line)
            if match and is_note(match.group(3)):
                continue  # «note:» di mypy sono informazioni, non difetti: non bloccano
            if match and match.group(1) in added and int(match.group(2)) in added[match.group(1)]:
                if WAIVER not in added[match.group(1)][int(match.group(2))]:
                    found.append((match.group(1), int(match.group(2)), f"{label}: {match.group(3)}"))
    return found


def utf8_findings(files: list[str]) -> list[tuple[str, int, str]]:
    """File toccati con byte non UTF-8 o BOM (riga 0: il problema è del file, non di una riga)."""
    found: list[tuple[str, int, str]] = []
    for path in files:
        motivo = controllo_utf8.problema_file(Path(path))
        if motivo:
            found.append((path, 0, f"codifica: {motivo}"))
    return found


def privacy_findings(added: dict[str, dict[int, str]]) -> list[tuple[str, int, str]]:
    """Dati privati (cartelle di utente vere ecc.) nelle righe nuove: li fermerebbe lo scanner pubblico."""
    found: list[tuple[str, int, str]] = []
    for path, righe in added.items():
        for numero, testo in righe.items():
            for _, categoria, valore in dati_privati.casi(testo, path):
                found.append((path, numero, f"dati privati ({categoria}: {valore}): usa percorsi neutri come /home/u/"))
    return found


def fogli_attributi_cambiati(base: str) -> list[str]:
    """G15: i foglietti «.gitattributes» (a ogni profondità) che il lavoro aggiunge, cambia o toglie.

    Con -z git dà i nomi come sono, senza virgolette: anche un foglietto in una cartella con l'accento si vede."""
    nomi = git("diff", "--name-only", "-z", "--no-renames", f"{base}...HEAD").split("\0")
    return sorted(nome for nome in nomi if Path(nome).name.lower() == ".gitattributes")


MYPY_NEL_CODICE = re.compile(r"^\s*#\s*mypy\s*:", re.IGNORECASE)
TIPI_ZITTITI = "tipi: il controllo non si zittisce dal codice"


def tipi_zittiti(base: str, added: dict[str, dict[int, str]]) -> list[tuple[str, int, str]]:
    """G45: una riga nuova «# mypy: …» in un file Python e un file .pyi nuovo cambiano il controllo dei tipi dal codice
    (per un file intero, o per il modulo accanto). Sono rilievi sempre: qui il commento `land-ok` non vale.
    «# type: ignore» resta com'è."""
    found: list[tuple[str, int, str]] = []
    for path, righe in added.items():
        if path.lower().endswith((".py", ".pyi")):
            found += [(path, numero, f"{TIPI_ZITTITI} (riga «# mypy:» nuova)")
                      for numero, testo in righe.items() if MYPY_NEL_CODICE.match(testo)]
    nuovi = git("diff", "--name-only", "-z", "--no-renames", "--diff-filter=A", f"{base}...HEAD").split("\0")
    found += [(nome, 0, f"{TIPI_ZITTITI} (file .pyi nuovo)") for nome in sorted(nuovi) if nome.lower().endswith(".pyi")]
    return found


def controlla(base: str | None = None) -> int:
    """0 solo se i controlli hanno letto i cambi e non c'è niente da correggere (G47: mai 0 se git non ha risposto)."""
    try:
        return _controlla(base or riferimento())
    except GitNonLeggibile as problema:
        print(f"Controlli di qualità NON superati: non riesco a leggere i cambi ({problema.comando}, {problema.motivo}).")
        print("  Senza sapere cosa è cambiato i controlli non hanno guardato niente: il lavoro non passa.")
        return 1


def _controlla(base: str) -> int:
    fogli = fogli_attributi_cambiati(base)
    if fogli:
        print(f"Controlli di qualità NON superati: il lavoro cambia il foglietto .gitattributes ({', '.join(fogli)}).")
        print("  Con una riga lì dentro un lavoro può nascondere righe o file ai controlli: lo decide una persona, non pubblico.")
        return 1
    added = added_lines(base)
    files = sorted(added)
    zittiti = tipi_zittiti(base, added)  # G45: anche un file .pyi nuovo e vuoto (senza righe nuove) conta
    if not files and not zittiti:
        print("Controlli di qualità: nessun file modificato.")
        return 0
    problems = zittiti + tool_findings(files, added) + utf8_findings(files) + privacy_findings(added)
    messaggi = git("log", "--format=%B%x00", f"{base}..HEAD").split("\x00")
    problems += [("(commit)", 0, f"correzione senza prova in tests/: {t}") for t in fix_con_prova.controlla(messaggi, files)]
    for path in files:
        problems += rule_findings(path, added[path]) + argument_findings(path, added[path])
    if not problems:
        print(f"Controlli di qualità superati su {len(files)} file (stile, tipi, regole Sonar note).")
        return 0
    print("Controlli di qualità NON superati: correggi queste righe nuove, poi rilancia land.")
    for path, number, message in sorted(problems):
        print(f"  {path}:{number}  {message}")
    print(f"(Se una riga è giusta così, aggiungi il commento `{WAIVER}` sulla riga.)")
    return 1


def leggi_argomenti(argv: list[str]) -> tuple[str | None, str | None, str]:
    """(base, cartella di --repo, errore). K04: il controllore della casa guarda il lavoro da fuori con --repo."""
    base: str | None = None
    repo: str | None = None
    resto = list(argv)
    while resto:
        voce = resto.pop(0)
        if voce == "--repo":
            if not resto:
                return None, None, "manca la cartella dopo --repo"
            repo = resto.pop(0)
        elif base is None:
            base = voce
    return base, repo, ""


def main(*argv: str) -> int:
    """`main(base)` o, da riga di comando, con --repo i comandi git e i file letti sono quelli della cartella data.
    Il codice del controllore resta quello da cui si parte (lanciato con `python -P`, non dal lavoro)."""
    base, repo, errore = leggi_argomenti(list(argv))
    if errore:
        print(f"Controlli di qualità: {errore}")
        return 2
    if repo is not None:
        try:
            os.chdir(repo)
        except OSError as problema:
            print(f"Controlli di qualità: non posso entrare in {repo}: {problema}")
            return 2
    return controlla(base)


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
