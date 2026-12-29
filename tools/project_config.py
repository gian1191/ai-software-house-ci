#!/usr/bin/env python3
"""Crea il house-config.json di un progetto che non ce l'ha.

Parte da house-config.example.json e sostituisce le parti specifiche del progetto con quello
che si riesce a dedurre dalla cartella: nome, descrizione, repository e branch git, comandi di
test, lint e typecheck, chiave Sonar. Quello che non si deduce resta vuoto (null), così il ciclo
lo salta invece di usare i valori dell'esempio, che sono di Pianificatore.

La casa ricorda l'impronta dei fogli approvati da Titolare (orchestrator.py --approva) e di quelli creati da lei per un progetto
che non ne aveva, se l'esempio è quello conosciuto. Un foglio rifatto con --force aspetta il suo sì.

Solo libreria standard: lo usa anche scripts/import_project.sh, senza la .venv.

Uso:
    python3 tools/project_config.py <percorso-progetto> [--github-repo owner/nome] [--force]
    python3 tools/project_config.py <percorso-progetto> --controlla   # non scrive: guarda solo se ci si può scrivere
    python3 tools/project_config.py <percorso-progetto> --metti-da-parte   # toglie a git agganci e voci non conosciute
"""

import argparse
import configparser
import contextlib
import hashlib
import ipaddress
import itertools
import json
import os
import re
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.parse
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple, NoReturn

HOUSE_DIR = Path(__file__).resolve().parent.parent
EXAMPLE = HOUSE_DIR / "house-config.example.json"
# K95h: l'impronta dell'esempio vero, che non chiede niente di delicato. Un foglio copiato da un esempio diverso non nasce
# approvato. Chi cambia l'esempio lo rilegge voce per voce, lo dice nella richiesta e solo dopo scrive qui l'impronta nuova.
ESEMPIO_CONOSCIUTO = "d5a8b149671d9ed949c3df5be29735b25edc9f19357c51b6d724b943634a627d"
CONFIG_NAME = "house-config.json"
APPROVATI = Path("runs", "fogli-approvati.json")  # nella casa: cartella del progetto → impronta del foglio approvato
sys.path += [str(HOUSE_DIR / "tools" / "hooks"), str(HOUSE_DIR)]
import copertura_notte  # noqa: E402
import copertura_nuovi  # noqa: E402  (la regola dei progetti nuovi)
from tools import workspace  # noqa: E402  (la porta protetta di git; anche lui usa solo la libreria standard)
DEV_BRANCHES = ("sviluppo", "develop", "development", "dev")  # base delle PR, se esistono su origin
# Le voci della configurazione di un deposito che possono far scrivere git in un altro posto (G74e).
VOCI_DA_GUARDARE = (r"^(extensions\.|includeif\.|init\.templatedir$|fsmonitor\.socketdir$|gc\.repackfilterto$|lfs\.storage$"
                    r"|http\.(.*\.)?savecookies$)")
ESTENSIONI_BUONE = {f"extensions.{nome}" for nome in (
    "noop", "noop-v1", "partialclone", "preciousobjects", "worktreeconfig", "objectformat", "compatobjectformat",
    "relativeworktrees", "refstorage\nfiles", "refstorage\nreftable")}
# Un progetto di altri porta anche la sua configurazione di git, e git può farne partire dei programmi (G74g). Restano dove
# sono solo le voci di questo elenco: dicono com'è fatto il deposito, dove sta su GitHub, chi firma. Tutte le altre, anche
# quelle che git inventerà domani, si mettono da parte. Prima di aggiungerne una: non è un programma né un percorso?
VOCI_BUONE = re.compile("|".join((
    r"core\.(repositoryformatversion|filemode|bare|worktree|logallrefupdates|ignorecase|precomposeunicode|symlinks|autocrlf|eol"
    r"|safecrlf|quotepath|longpaths|sparsecheckout|sparsecheckoutcone|untrackedcache|commitgraph|multipackindex)",
    r"extensions\..+",  # passate prima da _voce_fuori, che ferma quelle sconosciute
    r"remote\..+\.(url|pushurl|fetch|tagopt|prune|promisor|partialclonefilter|gh-resolved)|remote\.pushdefault",
    r"branch\..+\.(remote|merge|rebase|pushremote|description|gh-merge-base|vscode-merge-base|github-pr-owner-number)",
    r"submodule\..+\.(url|active|branch|ignore)|submodule\.active",
    r"user\.(name|email|signingkey|useconfigonly)|commit\.gpgsign|tag\.gpgsign|gpg\.format",
    r"pull\.(rebase|ff)|push\.(default|autosetupremote)|fetch\.prune|merge\.ff|init\.defaultbranch|rerere\.(enabled|autoupdate)",
    r"gc\.auto|maintenance\.(auto|strategy)|index\.(sparse|version|threads|skiphash)|feature\.manyfiles|log\.showroot",
    r"http\.(.+\.)?(postbuffer|version)|advice\..+|color\.ui|lfs\.repositoryformatversion|lfs\..+\.(access|locksverify)",
    r"gitflow\.(branch|prefix)\..+")), re.DOTALL)
# Senza queste git salverebbe i file in un altro modo (una cosa cifrata finirebbe in chiaro): non si tolgono, ci si ferma.
VOCI_CHE_CAMBIANO_I_FILE = re.compile(r"filter\..+|core\.(excludesfile|attributesfile)", re.DOTALL)
PERCHE_CAMBIA_I_FILE = (
    "Dice a git di passare i file da un programma, o quali file saltare. Io quel programma non lo faccio partire, e "
    "senza la voce i file verrebbero salvati in un altro modo (per esempio in chiaro invece che cifrati). Se il "
    "progetto è tuo e usi i file grandi di git, lancia «git lfs install» e togli la voce; negli altri casi non toglierla.")
DA_PARTE = "messo-da-parte-"  # in «.git»: la cartella con quello che è stato tolto, da rivedere con calma
Voci = list[tuple[str, str | None]]  # nome e valore; None quando nel foglio c'è solo il nome
GITHUB_RE = re.compile(r"github\.com[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$")


def _chiedi_a_git(project: Path, *args: str) -> subprocess.CompletedProcess | None:
    """La risposta di git, byte per byte; None se git non parte o non risponde in tempo."""
    try:
        return workspace.lancia_git(project, *args, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None


def _git(project: Path, *args: str) -> str:
    out = _chiedi_a_git(project, *args)
    return os.fsdecode(out.stdout).strip() if out and out.returncode == 0 else ""


def _del_progetto(project: Path, nome: str) -> str:
    """Il testo di un file del progetto; vuoto se manca o se è un collegamento che porta fuori, o dentro «.git».

    Quello che si legge qui può finire nel foglio, e con il foglio su GitHub."""
    radice, vero = project.resolve(), (project / nome).resolve()
    if not vero.is_file() or not vero.is_relative_to(radice) or ".git" in map(str.lower, vero.relative_to(radice).parts):
        return ""
    return _safe_read(vero)


def _json(testo: str) -> dict:
    try:
        data = json.loads(testo)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _read_json(path: Path) -> dict:
    return _json(_safe_read(path))


def _toml(testo: str) -> dict:
    try:
        return tomllib.loads(testo)
    except ValueError:
        return {}


def github_repo(project: Path) -> str | None:
    # Dice solo l'indirizzo, senza andare in rete, e conosce quelli abbreviati nella configurazione di git del computer.
    match = GITHUB_RE.search(_git(project, "ls-remote", "--get-url", "origin"))
    return f"{match.group(1)}/{match.group(2)}" if match else None


def base_branch(project: Path) -> str | None:
    """Il ramo di sviluppo se esiste su origin, altrimenti il ramo principale di origin o quello corrente."""
    remote = {line.strip().removeprefix("origin/") for line in
              _git(project, "branch", "-r", "--format=%(refname:short)").splitlines()}
    for name in DEV_BRANCHES:
        if name in remote:
            return name
    head = _git(project, "symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    return head.removeprefix("origin/") or _git(project, "branch", "--show-current") or None


def _readme_description(project: Path) -> str:
    for name in ("README.md", "LEGGIMI.md", "README"):
        for block in re.split(r"\n\s*\n", _del_progetto(project, name)):
            line = " ".join(block.split())
            if line and not line.startswith(("#", "!", "[", "<", "```", "|", "-", "*")):
                return line[:300]
    return ""


def _node_runner(project: Path) -> str:
    if (project / "pnpm-lock.yaml").exists():
        return "pnpm"
    if (project / "yarn.lock").exists():
        return "yarn"
    if (project / "bun.lockb").exists() or (project / "bun.lock").exists():
        return "bun"
    return "npm"


def _script(runner: str, name: str) -> str:
    return f"{runner} test" if name == "test" else f"{runner} run {name}"


def _first_script(scripts: dict, runner: str, names: tuple) -> str | None:
    return next((_script(runner, n) for n in names if n in scripts), None)


def _python_commands(project: Path, pyproject: dict) -> dict:
    tools = pyproject.get("tool", {})
    text = " ".join(_del_progetto(project, f) for f in ("requirements.txt", "requirements-dev.txt", "pyproject.toml"))
    cmds: dict = {}
    if not (project / "tests").is_dir() and not (project / "test").is_dir() and any(project.glob("test_*.py")):
        cmds["test"] = "python -m pytest" if "pytest" in text else "python -m unittest discover -p 'test_*.py'"
    elif (project / "tests").is_dir() or (project / "test").is_dir():
        uses_pytest = ("pytest" in tools or (project / "pytest.ini").exists()
                       or (project / "conftest.py").exists() or "pytest" in text)
        folder = "tests" if (project / "tests").is_dir() else "test"
        cmds["test"] = "python -m pytest" if uses_pytest else f"python -m unittest discover -s {folder}"
    if "ruff" in tools or (project / "ruff.toml").exists() or (project / ".ruff.toml").exists():
        cmds["lint"] = "ruff check ."
    elif (project / ".flake8").exists():
        cmds["lint"] = "flake8"
    if "mypy" in tools or (project / "mypy.ini").exists():
        cmds["typecheck"] = "mypy ."
    elif "pyright" in tools or (project / "pyrightconfig.json").exists():
        cmds["typecheck"] = "pyright"
    return cmds


def _safe_read(path: Path) -> str:
    try:
        return path.read_text()
    except (OSError, UnicodeDecodeError):
        return ""


def _make_targets(project: Path) -> set:
    return set(re.findall(r"(?m)^([A-Za-z][\w-]*)\s*:", _del_progetto(project, "Makefile")))


def commands(project: Path) -> dict:
    """Comandi di test, lint e typecheck dedotti dai file del progetto (solo quelli trovati)."""
    package = _json(_del_progetto(project, "package.json"))
    pyproject = _toml(_del_progetto(project, "pyproject.toml"))
    found: dict = {}
    if package:
        scripts, runner = package.get("scripts") or {}, _node_runner(project)
        found = {"test": _first_script(scripts, runner, ("verifica", "verify", "test")),
                 "lint": _first_script(scripts, runner, ("lint",)),
                 "typecheck": _first_script(scripts, runner, ("typecheck", "type-check", "tsc"))}
        if not found["lint"] and (any(project.glob("eslint.config.*")) or any(project.glob(".eslintrc*"))):
            found["lint"] = "npx eslint ."
        if not found["typecheck"] and (project / "tsconfig.json").exists():
            found["typecheck"] = "npx tsc --noEmit"
    elif pyproject or (project / "requirements.txt").exists() or (project / "setup.py").exists():
        found = _python_commands(project, pyproject)
    elif (project / "go.mod").exists():
        found = {"test": "go test ./...", "lint": "go vet ./..."}
    elif (project / "Cargo.toml").exists():
        found = {"test": "cargo test", "lint": "cargo clippy -- -D warnings"}
    targets = _make_targets(project)
    for name in ("test", "lint", "typecheck"):
        if not found.get(name) and name in targets:
            found[name] = f"make {name}"
    return {k: v for k, v in found.items() if v}


def _sonar_get(endpoint: str, params: dict) -> dict | None:
    """Risposta JSON di SonarCloud (sola lettura) o None se manca il token o la rete."""
    token = os.getenv("SONAR_TOKEN")
    if not token:
        return None
    base = os.getenv("SONAR_HOST_URL", "https://sonarcloud.io").rstrip("/")
    request = urllib.request.Request(f"{base}/api/{endpoint}?{urllib.parse.urlencode(params)}",
                                     headers={"Authorization": f"Bearer {token}"})
    try:
        import certifi  # nella .venv con requests: il Python di python.org non ha certificati suoi
        context = ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        context = ssl.create_default_context()
    try:
        with urllib.request.urlopen(request, timeout=10, context=context) as response:
            return json.loads(response.read()) if response.status == 200 else None
    except (OSError, ValueError):
        return None


def sonar_lookup(project: Path, repo: str | None) -> tuple[str | None, str | None]:
    """(sonar.projectKey, spiegazione in italiano di cosa manca se la chiave non c'è)."""
    text = _del_progetto(project, "sonar-project.properties")
    if text:
        parser = configparser.ConfigParser()
        parser.read_string("[s]\n" + text)
        if key := parser["s"].get("sonar.projectKey"):
            return key, None
    if not repo:
        return None, "il progetto non ha un repository GitHub (origin): crealo e collegalo, poi importalo su SonarCloud"
    if not os.getenv("SONAR_TOKEN"):
        return None, "SONAR_TOKEN manca nel .env della casa, quindi non posso cercare il progetto su SonarCloud"
    owner, name = repo.split("/", 1)
    # SonarCloud dà ai repository importati da GitHub la chiave owner_nome (maiuscole come su GitHub,
    # ma l'URL di origin può averle diverse): si prova la chiave esatta, poi quella in minuscolo.
    for key in dict.fromkeys((f"{owner}_{name}", f"{owner}_{name}".lower())):
        if _sonar_get("components/show", {"component": key}):
            return key, None
    found = _sonar_get("components/search", {"qualifiers": "TRK", "q": name, "organization": owner})
    for component in (found or {}).get("components", []):
        if component.get("key", "").lower() == f"{owner}_{name}".lower():
            return component["key"], None
    return None, (f"il repository {repo} non è ancora su SonarCloud: apri sonarcloud.io, "
                  f"'+' > 'Analyze new project', scegli {name} e importalo")


def sonar_key(project: Path, repo: str | None) -> str | None:
    """sonar.projectKey di sonar-project.properties, oppure owner_nome se SonarCloud lo conosce."""
    return sonar_lookup(project, repo)[0]


def description(project: Path) -> str:
    package = _json(_del_progetto(project, "package.json"))
    pyproject = _toml(_del_progetto(project, "pyproject.toml"))
    return (package.get("description") or pyproject.get("project", {}).get("description")
            or _readme_description(project))


def infer_config(project: Path, repo: str | None = None, esempio: str | None = None) -> dict:
    """La configurazione dell'esempio (`esempio`: il suo testo, se è già stato letto) con le parti del progetto dedotte o azzerate."""
    config = _json(_safe_read(EXAMPLE) if esempio is None else esempio)
    cmds = commands(project)
    branch = base_branch(project)
    repo = repo or github_repo(project)
    config["project"] = {"name": project.name, "description": description(project)}
    config.setdefault("workflow", {})["protected_paths"] = []
    config.setdefault("tests", {})["command"] = cmds.get("test")
    config["checks"] = {"lint": cmds.get("lint"), "typecheck": cmds.get("typecheck")}
    key, why = sonar_lookup(project, repo)
    config.setdefault("sonar", {}).update({"project_key": key, "branch": branch})
    if key:
        config["sonar"].pop("note", None)
    else:
        config["sonar"]["note"] = why
    config.setdefault("mobile", {}).update({"enabled": False, "bundle_id": None, "deep_link": None, "setup_js": None})
    config.setdefault("github", {}).update({"enabled": False, "repo": repo, "base_branch": branch})
    if "anthropic" in config.get("models", {}):
        config["models"]["anthropic"]["enabled"] = False  # Claude è a pagamento: lo accende solo l'utente
    return config


def fogli_approvati(casa: Path) -> dict:
    return _read_json(casa / APPROVATI)


def impronta(contenuto: bytes) -> str:
    return hashlib.sha256(contenuto).hexdigest()


def segna_approvato(project: Path, contenuto: bytes, casa: Path) -> None:
    """La casa ricorda questo foglio: Titolare ha detto sì, o lo ha scritto lei dall'esempio conosciuto. Se il foglio cambia
    non vale più."""
    ricordo = casa / APPROVATI
    ricordo.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = ricordo.with_name(f"{ricordo.name}.{os.getpid()}")
    voci = {**fogli_approvati(casa), str(project.resolve()): impronta(contenuto)}
    provvisorio.write_text(json.dumps(voci, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(provvisorio, ricordo)


def _percorso_in(file: Path, base: Path, segno: str = "") -> Path | None:
    """Il percorso scritto in un foglietto di git, letto come lo legge git: byte per byte, fino al primo zero."""
    try:
        testo = os.fsdecode(file.read_bytes()).removeprefix(segno).rstrip("\r\n").split("\0")[0]
    except OSError:
        return None
    return (base / testo).resolve() if testo else None


def _stesso_posto(uno: Path | None, altro: Path) -> bool:
    return uno is not None and uno.exists() and uno.samefile(altro)


def _config(file: Path, *domanda: str) -> str:
    """Una domanda a un foglio di configurazione di git, fatta da fuori: un deposito rovinato non cambia la risposta."""
    return _git(Path(file.anchor), "config", "-f", str(file), *domanda)


def _riconosce(deposito: Path, project: Path) -> bool:
    """Un deposito fuori dal progetto è davvero il suo (worktree o sottomodulo) solo se è lui a indicare il progetto."""
    if _stesso_posto(_percorso_in(deposito / "gitdir", deposito), project / ".git"):
        return True
    scritte = (_config(deposito / nome, "core.worktree") for nome in ("config", "config.worktree"))
    return any(_stesso_posto(deposito / cartella, project) for cartella in scritte if cartella)


def _collegamento_buono(percorso: Path, arrivo: Path, project: Path, deposito: Path, comune: Path) -> bool:
    """Passano solo due collegamenti: HEAD verso un ramo, e in «hooks» quelli verso un file di questo progetto.

    Tutti gli altri no, nemmeno dentro «.git»: git, scrivendo in un file, ne cambierebbe un altro già controllato."""
    if percorso in (deposito / "HEAD", comune / "HEAD"):
        return arrivo.is_relative_to(comune / "refs" / "heads")
    dentro = arrivo.is_relative_to(project) or (comune.name == ".git" and arrivo.is_relative_to(comune.parent))
    return percorso.parent == comune / "hooks" and dentro and not arrivo.is_dir()


def _collegamenti(radice: Path, chiuse: list[OSError]) -> Iterator[Path]:
    """Tutti i collegamenti sotto questa cartella; in `chiuse` le cartelle che non si lasciano leggere."""
    for cartella, sotto, file in os.walk(radice, onerror=chiuse.append):
        if Path(cartella) == radice:  # quello messo da parte nessuno lo usa più, e git non ci scrive
            sotto[:] = [nome for nome in sotto if not nome.startswith(DA_PARTE)]
        yield from (percorso for nome in sotto + file if (percorso := Path(cartella, nome)).is_symlink())


def _collegamento_fuori(project: Path, deposito: Path, comune: Path) -> str | None:
    """Il primo collegamento che esce dalle cartelle dei dati di git, o la prima cartella che non si lascia leggere."""
    chiuse: list[OSError] = []
    for percorso in (p for radice in {deposito, comune} for p in _collegamenti(radice, chiuse)):
        if not _collegamento_buono(percorso, percorso.resolve(), project, deposito, comune):
            return os.path.relpath(percorso, project)
    illeggibili = [str(e.filename) for e in chiuse if not isinstance(e, (FileNotFoundError, NotADirectoryError))]
    return os.path.relpath(illeggibili[0], project) if illeggibili else None


def _voce_fuori(file: Path) -> bool:
    """La configurazione del deposito fa tenere a git dei dati in un altro posto, o forse sì e non lo sappiamo dire.

    Le «extensions» cambiano dove stanno i dati: passano solo quelle conosciute, le nuove di domani no."""
    if not os.path.lexists(file):  # quasi tutte le cartelle di un progetto non hanno un deposito: niente domanda a git
        return False
    risposta = _chiedi_a_git(Path(file.anchor), "config", "-f", str(file), "--includes", "-z", "--get-regexp", VOCI_DA_GUARDARE)
    if risposta is None:  # «non lo so» non vuol dire «nessuna»
        return True
    voci = os.fsdecode(risposta.stdout)
    return any(voce not in ESTENSIONI_BUONE and voce.partition("\n")[0] not in ESTENSIONI_BUONE
               for voce in voci.split("\0") if voce)


def _deposito(cartella: Path, project: Path) -> Path | None:
    """Dove git tiene i dati di questa cartella: il suo «.git», o il posto che «.git» indica e che indica lei.

    None: il «.git» porta da un'altra parte. Se in una sottocartella indica un posto che non c'è, git non ci scrive."""
    segno = cartella / ".git"
    if segno.is_symlink():
        return None
    indicato = _percorso_in(segno, cartella, "gitdir: ") if segno.is_file() else None
    if indicato is None or (cartella != project and not indicato.exists()):
        return segno
    return indicato if _riconosce(indicato, cartella) else None


def _deposito_fuori(cartella: Path, project: Path) -> str | None:
    """Come git_fuori, per il solo «.git» di questa cartella del progetto."""
    deposito = _deposito(cartella, project)
    if deposito is None:
        return os.path.relpath(cartella / ".git", project)
    comune = _percorso_in(deposito / "commondir", deposito) or deposito
    # I dati in comune con un altro deposito ce li ha solo una worktree: tutti e due dentro il progetto o tutti e due fuori.
    worktree = (deposito != cartella / ".git" and deposito.parent == comune / "worktrees"
                and deposito.is_relative_to(project) == comune.is_relative_to(project))
    segno = deposito / "commondir"  # un file con due nomi cambia quando git scrive nell'altro
    if os.path.lexists(segno) and not (worktree and segno.lstat().st_nlink == 1):
        return os.path.relpath(segno, project)
    for file in (comune / "config", deposito / "config", deposito / "config.worktree"):
        if _voce_fuori(file):
            return os.path.relpath(file, project)
    return _collegamento_fuori(project, deposito, comune)


def git_fuori(project: Path) -> str | None:
    """Il nome della cosa, in un «.git», che manderebbe le scritture di git in un posto che non è di questo progetto.

    Si guardano anche i depositi nelle sottocartelle: git, salvando il progetto, aggiorna anche il loro indice.
    Una cartella che non si lascia elencare non si salta in silenzio: git, se il nome lo sa già, ci entra lo stesso."""
    project = project.resolve()
    chiuse: list[OSError] = []
    for cartella, sotto, _ in os.walk(project, onerror=chiuse.append):
        sotto[:] = [nome for nome in sotto if nome != ".git"]
        if nome := _deposito_fuori(Path(cartella), project):
            return nome
    return os.path.relpath(str(chiuse[0].filename), project) if chiuse else None


def _ferma_se_chiusa(project: Path) -> None:
    """Quello che non riesco a guardare non lo do per buono: una cartella che non si lascia elencare ferma, e lo dice chiaro."""
    chiuse: list[OSError] = []
    for _ in os.walk(project, onerror=chiuse.append):
        pass
    if chiuse:
        sys.exit(f"Errore: nel progetto c'è una cartella dove non riesco a guardare dentro: "
                 f"{os.path.relpath(str(chiuse[0].filename), project)!r}. Git, se la conosce già, ci entra lo stesso, e io "
                 "non so cosa ci troverebbe. Mi fermo senza scrivere niente. Se il progetto è tuo, dalle i permessi di "
                 "lettura (chmod -R u+rX sulla cartella) e rilancia.")


def _voci(file: Path) -> Voci | None:
    """Tutte le voci di un foglio di configurazione, con quelle dei file che include; None se git non le sa dire."""
    risposta = _chiedi_a_git(Path(file.anchor), "config", "-f", str(file), "--includes", "-z", "--list")
    if risposta is None or risposta.returncode:
        return None
    pezzi = (voce.partition("\n") for voce in os.fsdecode(risposta.stdout).split("\0")[:-1])
    return [(nome, valore if segno else None) for nome, segno, valore in pezzi]


def _cartella_del_computer(indirizzo: str, project: Path) -> Path | None:
    """La cartella di questo computer a cui porta l'indirizzo; None se porta su un altro computer."""
    schema, segno, resto = indirizzo.partition("://")
    if segno and schema != "file":
        return None
    if not segno and ":" in indirizzo.partition("/")[0]:  # «git@github.com:tizio/progetto»
        return None
    return (project / (urllib.parse.unquote(resto) if segno else indirizzo)).resolve()


def _si_lascia_prendere(nome: str) -> bool:
    """Il nome, o il numero, porta a questo computer: una presa si lascia mettere solo sui numeri che sono suoi (G104).

    Un nome che non porta da nessuna parte non porta nemmeno qui: neanche git ci arriverebbe."""
    nome = nome.lower().rstrip(".")
    with contextlib.suppress(ValueError):
        nome = str(getattr(ipaddress.ip_address(nome), "ipv4_mapped", None) or nome)  # «::ffff:192.0.2.7» è «192.0.2.7»
    try:
        arrivi = socket.getaddrinfo(nome, 0, type=socket.SOCK_DGRAM)
    except (OSError, ValueError):
        return False
    for famiglia, tipo, _, _, posto in arrivi:
        with contextlib.suppress(OSError), socket.socket(famiglia, tipo) as presa:
            presa.bind(posto)
            return True
    return False


def _e_questo_computer(nome: str) -> bool:
    """Il nome, o il numero, di un computer si riconosce già da come è scritto: è quello di questo (G74h)."""
    nome, mio = nome.lower().rstrip("."), socket.gethostname().lower().removesuffix(".local")
    if nome in ("localhost", "ip6-localhost", "ip6-loopback") or nome.endswith(".localhost") or nome.removesuffix(".local") == mio:
        return True
    try:
        numero = ipaddress.ip_address(nome)
    except ValueError:
        try:
            return socket.inet_aton(nome)[0] in (0, 127)  # «127.1» e gli altri modi corti di scriverlo
        except (OSError, ValueError):
            return False
    return numero.is_loopback or numero.is_unspecified


def _nomi(indirizzo: str) -> Iterator[tuple[str, str]]:
    """Chi entra e in quale computer, per ogni modo di leggere un indirizzo di rete. Niente se è una cartella."""
    schema, segno, resto = indirizzo.partition("://")
    if schema == "file" or not segno and ":" not in indirizzo.partition("/")[0]:
        return
    # Chi lo legge può sciogliere i «%6c» prima o dopo aver diviso l'indirizzo, e fermare il nome a «/» o anche a «?» e «#»:
    # basta che uno solo di questi modi porti qui.
    testo = resto if segno else indirizzo
    for uno, fine in itertools.product((testo, urllib.parse.unquote(testo)), ("/", "[/?#]")):
        chi, _, posto = re.split(fine, uno)[0].rpartition("@")
        fra_quadre = re.match(r"\[([^\]]*)\]", posto)  # «[::1]:22», e per ssh anche «[nome:22]:cartella»
        nome = urllib.parse.unquote(fra_quadre[1] if fra_quadre else posto)
        yield urllib.parse.unquote(chi), nome if fra_quadre and nome.count(":") > 1 else nome.partition(":")[0]


def _nome_per_ssh(chi: str, nome: str) -> str:
    """Il computer a cui ssh va davvero: un nome può essere un soprannome scritto da Titolare nel suo foglio di ssh.

    «ssh -G» legge solo quel foglio e non si collega. Se non sa rispondere vale il nome com'è."""
    if not re.fullmatch(r"\w[\w.:-]*", nome) or not re.fullmatch(r"[\w.-]*", chi):
        return nome
    try:
        risposta = subprocess.run(["ssh", "-G", "--", f"{chi}@{nome}" if chi else nome], stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, errors="replace", timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return nome
    trovato = re.search(r"^hostname (\S+)$", risposta.stdout, re.MULTILINE)
    return trovato[1] if trovato and risposta.returncode == 0 else nome


def _torna_qui(indirizzo: str) -> bool:
    """Un indirizzo di rete che esce dal computer e ci rientra: chi lo riceve è un deposito di qui, agganci compresi."""
    if any(_e_questo_computer(nome) for _, nome in _nomi(indirizzo)):
        return True
    # Dove porta un nome lo dice il computer, non chi l'ha scritto (G104): prima git, che può riscrivere l'indirizzo come vuole
    # Titolare («insteadOf» nella sua configurazione, letta fuori dal progetto), poi ssh, poi l'elenco dei nomi.
    detto = _chiedi_a_git(Path(os.sep), "ls-remote", "--get-url", "--", indirizzo) if any(_nomi(indirizzo)) else None
    vero = os.fsdecode(detto.stdout).rstrip("\n") if detto and detto.returncode == 0 else indirizzo
    schema, segno, _ = vero.partition("://")
    con_ssh = not segno or "ssh" in schema.lower()
    arrivi = {_nome_per_ssh(chi, nome) if con_ssh else nome for chi, nome in set(_nomi(vero))}
    return any(_e_questo_computer(nome) or _si_lascia_prendere(nome) for nome in arrivi)


def _porta_nel_progetto(indirizzo: str, project: Path) -> bool:
    """L'indirizzo fa partire un programma («nome::…») o è un deposito arrivato con il progetto, agganci compresi."""
    if re.match(r"[\w+.-]*::", indirizzo):
        return True
    arrivo = _cartella_del_computer(indirizzo, project)
    return arrivo is not None and any(posto.exists() and posto.samefile(project) for posto in (arrivo, *arrivo.parents))


def _perche_no(nome: str, valore: str | None, project: Path, pubblica: bool) -> str | None:
    """Il motivo per cui questa voce ferma l'importazione, o None. Queste non si possono mettere da parte in silenzio."""
    if VOCI_CHE_CAMBIANO_I_FILE.fullmatch(nome):
        return PERCHE_CAMBIA_I_FILE
    if re.fullmatch(r"remote\..+\.(url|pushurl)", nome, re.DOTALL) and _porta_nel_progetto(valore or "", project):
        return ("Manda i salvataggi a un programma o a un deposito arrivato con il progetto. Se il progetto è tuo, "
                "scrivi lì l'indirizzo di GitHub.")
    if not pubblica or nome not in ("remote.origin.url", "remote.origin.pushurl"):
        return None
    dove = valore if _torna_qui(valore or "") else _cartella_del_computer(valore or "", project)
    if dove:
        # scelta di Titolare (24/12/2026): mai, nemmeno chiedendo
        return (f"Dice di pubblicare in una cartella di questo computer ({str(dove)!r}), e io lì non scrivo mai. Se il progetto è "
                "tuo, scrivi lì l'indirizzo di GitHub; oppure rilancia con --no-github, e la copia in quella cartella la fai tu a mano.")
    return None


def _ferma_voce(nome: str, file: str, perche: str) -> NoReturn:
    sys.exit(f"Errore: nella configurazione di git del progetto ({file!r}) c'è una cosa che non accetto: {nome!r}. {perche} "
             "Mi fermo senza scrivere niente.")


def _con_due_nomi(deposito: Path) -> Path | None:
    """Un file di git con un secondo nome (hard link): scrivendo in uno git cambierebbe l'altro, già controllato.

    Gli oggetti no: non si riscrivono mai, e «git clone» fa apposta a dargli due nomi."""
    for cartella, sotto, file in os.walk(deposito):
        if Path(cartella) == deposito:
            sotto[:] = [nome for nome in sotto if nome not in ("objects", "lfs", "modules")]
        for nome in file:
            if (percorso := Path(cartella, nome)).lstat().st_nlink > 1:
                return percorso
    return None


class DaTogliere(NamedTuple):
    """Cosa, nel «.git» del progetto, git farebbe partire o userebbe da solo."""

    deposito: Path
    fogli: dict[Path, bytes]  # i fogli da riscrivere, già scritti con le sole voci che restano
    tolte: list[str]
    agganci: list[Path]


def _leggi_foglio(file: Path, project: Path) -> tuple[str, Voci]:
    """Come chiamare questo foglio parlando a Titolare, e le sue voci. Si ferma se git non le sa dire."""
    detto, voci = os.path.relpath(file, project), _voci(file)
    if voci is None:
        _ferma_voce("tutto il foglio", detto, "Git non riesce a leggerlo, o ci mette troppo.")
    return detto, voci


def _guarda_foglio(file: Path, project: Path, suo: bool, pubblica: bool) -> tuple[bytes, list[str]]:
    """Il foglio riscritto con le sole voci che restano, e i nomi delle altre. Si ferma se una non si può mettere da parte."""
    detto, voci = _leggi_foglio(file, project)
    for nome, valore in voci:
        if perche := _perche_no(nome, valore, project, pubblica):
            _ferma_voce(nome, detto, perche)
    tolte = [nome for nome, _ in voci if not VOCI_BUONE.fullmatch(nome)]
    if tolte and not suo:
        _ferma_voce(tolte[0], detto, "Non la conosco, e il foglio è di un deposito fuori dal progetto: non lo cambio. "
                                     "Se il progetto è tuo, importa la cartella principale di quel deposito.")
    restano = [(nome, valore) for nome, valore in voci if VOCI_BUONE.fullmatch(nome)]
    riscritto = _foglio_di_git(restano)
    if tolte and not _si_rilegge_uguale(riscritto, restano):
        _ferma_voce("tutto il foglio", detto, "Non riesco a riscriverlo uguale.")
    return riscritto, tolte


def _dove_sta(cartella: Path, project: Path) -> tuple[Path, Path]:
    """Il deposito di questa cartella, e quello dove stanno i dati in comune (un altro solo per una cartella di lavoro in più)."""
    deposito = _deposito(cartella, project) or cartella / ".git"
    return deposito, _percorso_in(deposito / "commondir", deposito) or deposito


def _da_togliere(project: Path, pubblica: bool = False) -> DaTogliere:
    """Guarda il «.git» del progetto. Si ferma se trova una cosa che non si può mettere da parte.

    `pubblica`: dopo l'importazione si spinge, quindi conta anche dove."""
    deposito, comune = _dove_sta(project, project)
    suo = comune.is_relative_to(project)  # se no è una cartella di lavoro in più di un altro deposito: quello non si tocca
    if suo and (doppio := _con_due_nomi(comune)):
        copertura_nuovi.ferma(os.path.relpath(doppio, project))
    fogli: dict[Path, bytes] = {}
    tolte: list[str] = []
    for file in filter(os.path.lexists, (comune / "config", deposito / "config.worktree")):
        riscritto, via = _guarda_foglio(file, project, suo, pubblica)
        if via:
            fogli[file] = riscritto
            tolte += via
    for vecchia in (comune / "remotes", comune / "branches"):
        if vecchia.is_dir() and any(vecchia.iterdir()):
            _ferma_voce(vecchia.name, os.path.relpath(vecchia, project), "È un modo vecchio di scrivere gli indirizzi. Se il "
                                                                          "progetto è tuo, scrivili con «git remote add» e togli la cartella.")
    ganci = comune / "hooks"  # quelli di un deposito fuori restano dove sono: lo script li spegne
    agganci = sorted(p for p in ganci.iterdir() if p.suffix != ".sample") if suo and ganci.is_dir() else []
    return DaTogliere(comune, fogli, tolte, agganci)


def _guarda_foglio_dentro(file: Path, project: Path, cartella: Path, deposito: Path) -> None:
    """Un foglio del deposito che sta in `cartella`. Tre cose fermano: una voce sconosciuta, un «core.worktree» che manda git a
    lavorare in un'altra cartella (che nessuno ha guardato), e i pezzi mancanti da prendere in un deposito del progetto."""
    detto, voci = _leggi_foglio(file, project)
    # In una cartella di lavoro in più git non segue il «core.worktree» del foglio comune, se non con «worktreeConfig».
    seguito = file.parent == deposito or any(nome == "extensions.worktreeconfig" for nome, _ in voci)
    for nome, valore in voci:
        if seguito and nome == "core.worktree" and not _stesso_posto(deposito / (valore or ""), cartella):
            _ferma_voce(nome, detto, "Fa lavorare git in un'altra cartella, che io non ho guardato. Se il progetto è tuo, togli "
                                     "la voce e rilancia.")
    if any(nome == "extensions.partialclone" or nome.endswith(".promisor") for nome, _ in voci):
        for nome, valore in voci:  # deposito scaricato a metà: git va a prendere da quell'indirizzo i pezzi che mancano
            if re.fullmatch(r"remote\..+\.url", nome, re.DOTALL) and _porta_nel_progetto(
                    str(_cartella_del_computer(valore or "", cartella) or valore), project):
                _ferma_voce(nome, detto, "Fa prendere a git i pezzi che mancano da un deposito arrivato con il progetto. Se il "
                                         "progetto è tuo, scrivi lì l'indirizzo di GitHub.")
    for nome in (nome for nome, _ in voci if not VOCI_BUONE.fullmatch(nome)):
        _ferma_voce(nome, detto, PERCHE_CAMBIA_I_FILE if VOCI_CHE_CAMBIANO_I_FILE.fullmatch(nome) else
                    "È di un deposito in una sottocartella: git ci entra per salvare il progetto, e io quella voce non la "
                    "conosco. Se il progetto è tuo, togli la voce, rilancia, e a importazione finita rimettila.")


def _guarda_sottocartelle(project: Path) -> None:
    """Seconda difesa. La prima è nello script: «git add» e «git rm» i depositi delle sottocartelle li saltano, e git non ci
    entra. Se un giorno ci entrasse, lì seguirebbe la LORO configurazione: i filtri nessuna difesa dello script li spegne.
    Quindi stesso elenco di voci buone, ma lì non si mette da parte niente: ci si ferma.

    Da quei depositi non si spinge. Un indirizzo conta in un caso solo: quando git ci andrebbe a prendere i pezzi mancanti."""
    gia_visto = _dove_sta(project, project)[1] / "config"  # anche una cartella di lavoro dentro il progetto usa quello
    for cartella, sotto, _ in os.walk(project):
        sotto[:] = [nome for nome in sotto if nome != ".git"]
        if Path(cartella) == project or not os.path.lexists(os.path.join(cartella, ".git")):
            continue
        deposito, comune = _dove_sta(Path(cartella), project)
        for file in filter(os.path.lexists, (comune / "config", deposito / "config.worktree")):
            if not _stesso_posto(file, gia_visto):
                _guarda_foglio_dentro(file, project, Path(cartella), deposito)


def _foglio_di_git(voci: Voci) -> bytes:
    """Le voci scritte come le legge git, una per una."""
    righe = []
    for nome, valore in voci:
        sezione, _, resto = nome.partition(".")
        sotto, punto, chiave = resto.rpartition(".")
        titolo = re.sub(r'(["\\])', r"\\\1", sotto)
        righe.append(f'[{sezione} "{titolo}"]' if punto else f"[{sezione}]")
        scritto = re.sub(r'(["\\])', r"\\\1", valore or "").replace("\n", "\\n").replace("\t", "\\t").replace("\b", "\\b")
        righe.append(f"\t{chiave}" if valore is None else f'\t{chiave} = "{scritto}"')
    return os.fsencode("\n".join(righe) + "\n")


def _si_rilegge_uguale(foglio: bytes, voci: Voci) -> bool:
    with tempfile.TemporaryDirectory() as cartella:
        prova = Path(cartella, "config")
        prova.write_bytes(foglio)
        return _voci(prova) == voci


def _primi(nomi: list[str]) -> str:
    return ", ".join(repr(nome) for nome in nomi[:10]) + (f" e altri {len(nomi) - 10}" if len(nomi) > 10 else "")


def metti_da_parte(project: Path) -> str:
    """Toglie a git gli agganci e le voci che la casa non conosce: vanno in una cartella dentro «.git», niente si cancella.

    Restituisce il racconto per Titolare, vuoto se non c'era niente da togliere."""
    project = project.resolve()
    trovato = _da_togliere(project)
    if not trovato.fogli and not trovato.agganci:
        return ""
    cartella = Path(tempfile.mkdtemp(prefix=f"{DA_PARTE}{time.strftime('%Y%m%d-%H%M%S')}-", dir=trovato.deposito))
    nuovo = cartella / "nuovo"
    for file, riscritto in trovato.fogli.items():
        nuovo.write_bytes(riscritto)
        nuovo.chmod(file.stat().st_mode & 0o777)
        os.replace(file, cartella / file.name)
        os.replace(nuovo, file)
    (cartella / "hooks").mkdir()
    for aggancio in trovato.agganci:
        os.replace(aggancio, cartella / "hooks" / aggancio.name)
    righe = ["Il progetto porta con sé cose che git userebbe o farebbe partire da solo. Non le uso: le ho messe da parte."]
    if trovato.tolte:
        righe.append(f"- impostazioni di git: {_primi(list(dict.fromkeys(trovato.tolte)))}")
    if trovato.agganci:
        righe.append(f"- programmi agganciati a git: {_primi([p.name for p in trovato.agganci])}")
    righe.append(f"Non ho cancellato niente: sono in '{os.path.relpath(cartella, project)}'. Se il progetto è tuo e ti fidi, "
                 "a importazione finita puoi rimetterle dov'erano, in '.git'.\n")
    return "\n".join(righe)


def controlla(project: Path, pubblica: bool = False) -> None:
    """Prima di importare: si ferma se una scrittura uscirebbe dal progetto (G74e) o se git ne userebbe un programma (G74g)."""
    _ferma_se_chiusa(project.resolve())
    nome = CONFIG_NAME if (project / CONFIG_NAME).is_symlink() else git_fuori(project)
    elenco = project / ".gitignore"  # qui l'importazione aggiunge righe: con due nomi cambierebbe anche l'altro file
    if not nome and elenco.is_file() and elenco.stat().st_nlink > 1:
        nome = elenco.name
    nuovo = not nome and copertura_nuovi.e_nuovo(project)
    if nuovo:
        nome = copertura_nuovi.copia_fuori(project)
    if nome:
        copertura_nuovi.ferma(nome)
    if nuovo:
        copertura_nuovi.da_copiare(project)  # K98a: un modello ritoccato ferma tutto adesso, prima di toccare il progetto
    _da_togliere(project.resolve(), pubblica)
    _guarda_sottocartelle(project.resolve())


def ensure_config(project: Path, repo: str | None = None, force: bool = False) -> dict | None:
    """Scrive <progetto>/house-config.json se manca; restituisce la configurazione scritta, o None.

    Il foglio nasce approvato solo se il progetto non ne aveva uno e l'esempio è quello conosciuto (K95h)."""
    path = project / CONFIG_NAME
    if path.is_symlink():  # anche verso un file che non esiste: scrivendo nascerebbe là
        copertura_nuovi.ferma(CONFIG_NAME)
    if path.exists() and not force:
        return None
    esempio = _safe_read(EXAMPLE)  # una lettura sola: si giudica proprio il testo che si copia
    config = infer_config(project, repo, esempio)
    if copertura_nuovi.e_nuovo(project):  # progetto senza codice: nasce con la copertura al 100%
        copertura_nuovi.applica(project, config)
        copertura_notte.registra(project)
    contenuto = (json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode()
    path.write_bytes(contenuto)
    if not force and impronta(esempio.encode()) == ESEMPIO_CONOSCIUTO:
        segna_approvato(project, contenuto, HOUSE_DIR)
    return config


def summary(config: dict) -> str:
    rows = [("Nome", config["project"]["name"]), ("Descrizione", config["project"]["description"]),
            ("Test", config["tests"]["command"]), ("Lint", config["checks"]["lint"]),
            ("Typecheck", config["checks"]["typecheck"]), ("Repository", config["github"]["repo"]),
            ("Branch base", config["github"]["base_branch"]), ("Sonar", config["sonar"]["project_key"])]
    return "\n".join(f"   {label}: {value or '— (non trovato)'}" for label, value in rows)


def _load_env(path: Path):
    """Le variabili del .env della house (es. SONAR_TOKEN), senza python-dotenv."""
    for line in _safe_read(path).splitlines():
        name, sep, value = line.partition("=")
        if sep and not name.strip().startswith("#"):
            os.environ.setdefault(name.strip().removeprefix("export "), value.strip().strip("'\""))


def main():
    parser = argparse.ArgumentParser(description="Crea house-config.json deducendolo dal progetto")
    parser.add_argument("project_path", type=Path)
    parser.add_argument("--github-repo", help="owner/nome, se origin non esiste ancora")
    parser.add_argument("--force", action="store_true", help="Sovrascrive un house-config.json esistente")
    parser.add_argument("--controlla", action="store_true", help="Non scrive: dice solo se una scrittura uscirebbe")
    parser.add_argument("--pubblica", action="store_true", help="Con --controlla: poi si spinge, quindi guarda anche dove")
    parser.add_argument("--metti-da-parte", action="store_true", help="Toglie a git agganci e voci non conosciute, senza cancellarli")
    args = parser.parse_args()
    _load_env(HOUSE_DIR / ".env")
    project = args.project_path.expanduser().resolve()
    if not project.is_dir():
        sys.exit(f"Errore: '{project}' non è una cartella.")
    if args.controlla:
        controlla(project, args.pubblica)
        return
    if args.metti_da_parte:
        print(metti_da_parte(project), end="")
        return
    config = ensure_config(project, args.github_repo, args.force)
    if config is None:
        print(f"{CONFIG_NAME} esiste già: lo lascio com'è (non cambia le regole degli aiutanti). "
              "Se chiede cose delicate, al primo lavoro la casa ti dice quali e come dire di sì")
    else:
        print(f"Creato {project / CONFIG_NAME}\n{summary(config)}")


if __name__ == "__main__":
    main()
