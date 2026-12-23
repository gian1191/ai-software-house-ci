#!/usr/bin/env python3
"""Crea il house-config.json di un progetto che non ce l'ha.

Parte da house-config.example.json e sostituisce le parti specifiche del progetto con quello
che si riesce a dedurre dalla cartella: nome, descrizione, repository e branch git, comandi di
test, lint e typecheck, chiave Sonar. Quello che non si deduce resta vuoto (null), così il ciclo
lo salta invece di usare i valori dell'esempio, che sono di Pianificatore.

La casa ricorda l'impronta dei fogli creati da lei o approvati da Titolare (orchestrator.py --approva).

Solo libreria standard: lo usa anche scripts/import_project.sh, senza la .venv.

Uso:
    python3 tools/project_config.py <percorso-progetto> [--github-repo owner/nome] [--force]
    python3 tools/project_config.py <percorso-progetto> --controlla   # non scrive: guarda solo se ci si può scrivere
"""

import argparse
import configparser
import copy
import hashlib
import json
import os
import re
import ssl
import subprocess
import sys
import tomllib
import urllib.parse
import urllib.request
from collections.abc import Iterator
from pathlib import Path

HOUSE_DIR = Path(__file__).resolve().parent.parent
EXAMPLE = HOUSE_DIR / "house-config.example.json"
CONFIG_NAME = "house-config.json"
APPROVATI = Path("runs", "fogli-approvati.json")  # nella casa: cartella del progetto → impronta del foglio approvato
sys.path.append(str(HOUSE_DIR / "tools" / "hooks"))
import copertura_notte  # noqa: E402
import copertura_nuovi  # noqa: E402  (la regola dei progetti nuovi)
DEV_BRANCHES = ("sviluppo", "develop", "development", "dev")  # base delle PR, se esistono su origin
# Le voci della configurazione di un deposito che possono far scrivere git in un altro posto (G74e).
VOCI_DA_GUARDARE = (r"^(extensions\.|includeif\.|init\.templatedir$|fsmonitor\.socketdir$|gc\.repackfilterto$|lfs\.storage$"
                    r"|http\.(.*\.)?savecookies$)")
ESTENSIONI_BUONE = {f"extensions.{nome}" for nome in (
    "noop", "noop-v1", "partialclone", "preciousobjects", "worktreeconfig", "objectformat", "compatobjectformat",
    "relativeworktrees", "refstorage\nfiles", "refstorage\nreftable")}
GITHUB_RE = re.compile(r"github\.com[:/]([^/\s]+)/([^/\s]+?)(?:\.git)?/?$")


def _git(project: Path, *args: str) -> str:
    try:
        out = subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return out.stdout.strip() if out.returncode == 0 else ""


def _read_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_toml(path: Path) -> dict:
    try:
        return tomllib.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def github_repo(project: Path) -> str | None:
    match = GITHUB_RE.search(_git(project, "remote", "get-url", "origin"))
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
        try:
            text = (project / name).read_text()
        except OSError:
            continue
        for block in re.split(r"\n\s*\n", text):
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
    text = " ".join(_safe_read(project / f) for f in ("requirements.txt", "requirements-dev.txt", "pyproject.toml"))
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
    except OSError:
        return ""


def _make_targets(project: Path) -> set:
    return set(re.findall(r"(?m)^([A-Za-z][\w-]*)\s*:", _safe_read(project / "Makefile")))


def commands(project: Path) -> dict:
    """Comandi di test, lint e typecheck dedotti dai file del progetto (solo quelli trovati)."""
    package = _read_json(project / "package.json")
    pyproject = _read_toml(project / "pyproject.toml")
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
    text = _safe_read(project / "sonar-project.properties")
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
    package = _read_json(project / "package.json")
    pyproject = _read_toml(project / "pyproject.toml")
    return (package.get("description") or pyproject.get("project", {}).get("description")
            or _readme_description(project))


def infer_config(project: Path, repo: str | None = None) -> dict:
    """La configurazione dell'esempio con le parti del progetto dedotte o azzerate."""
    config = copy.deepcopy(_read_json(EXAMPLE))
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
    """La casa ricorda questo foglio: lo ha scritto lei o Titolare ha detto sì. Se il foglio cambia non vale più."""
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
    voci = _config(file, "--includes", "-z", "--get-regexp", VOCI_DA_GUARDARE)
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

    Si guardano anche i depositi nelle sottocartelle: git, salvando il progetto, aggiorna anche il loro indice."""
    project = project.resolve()
    for cartella, sotto, _ in os.walk(project):
        sotto[:] = [nome for nome in sotto if nome != ".git"]
        if nome := _deposito_fuori(Path(cartella), project):
            return nome
    return None


def controlla(project: Path) -> None:
    """Prima di importare: si ferma se una delle scritture dell'importazione uscirebbe dal progetto (ordine G74e)."""
    nome = CONFIG_NAME if (project / CONFIG_NAME).is_symlink() else git_fuori(project)
    if not nome and copertura_nuovi.e_nuovo(project):
        nome = copertura_nuovi.copia_fuori(project)
    if nome:
        copertura_nuovi.ferma(nome)


def ensure_config(project: Path, repo: str | None = None, force: bool = False) -> dict | None:
    """Scrive <progetto>/house-config.json se manca; restituisce la configurazione scritta, o None."""
    path = project / CONFIG_NAME
    if path.is_symlink():  # anche verso un file che non esiste: scrivendo nascerebbe là
        copertura_nuovi.ferma(CONFIG_NAME)
    if path.exists() and not force:
        return None
    config = infer_config(project, repo)
    if copertura_nuovi.e_nuovo(project):  # progetto senza codice: nasce con la copertura al 100%
        copertura_nuovi.applica(project, config)
        copertura_notte.registra(project)
    contenuto = (json.dumps(config, indent=2, ensure_ascii=False) + "\n").encode()
    path.write_bytes(contenuto)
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
    args = parser.parse_args()
    _load_env(HOUSE_DIR / ".env")
    project = args.project_path.expanduser().resolve()
    if not project.is_dir():
        sys.exit(f"Errore: '{project}' non è una cartella.")
    if args.controlla:
        controlla(project)
        return
    config = ensure_config(project, args.github_repo, args.force)
    if config is None:
        print(f"{CONFIG_NAME} esiste già: lo lascio com'è (non cambia le regole degli aiutanti). "
              "Se chiede cose delicate, al primo lavoro la casa ti dice quali e come dire di sì")
    else:
        print(f"Creato {project / CONFIG_NAME}\n{summary(config)}")


if __name__ == "__main__":
    main()
