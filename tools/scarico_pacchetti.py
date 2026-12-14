"""Lo scarico dei pacchetti: la casa li prende da internet, fuori dal recinto (ordine K40).

Prima l'installazione dei pacchetti era l'unico momento in cui il recinto apriva la rete, e il
codice del progetto poteva approfittarne (un `.pth`, un `sitecustomize.py`, un `pip.conf` nel suo
Python). Ora la casa scarica i pacchetti con i suoi programmi, mai con quelli del lavoro, in una
«scorta» fuori dal lavoro; poi il recinto li installa da lì, a porta chiusa.

- pip: solo pacchetti già pronti (wheel), dal registro ufficiale, senza leggere configurazioni.
- pyproject.toml: le dipendenze dichiarate ([project], anche le opzionali, e [build-system]) diventano
  un foglio come requirements.txt nella scorta, e da lì si scaricano con pip (K63).
- npm: in una copia del solo package.json (e del suo lockfile), senza script, solo dal registro;
  gli archivi finiscono nella memoria di npm dentro la scorta.

`scarica(worktree, file_cambiati, python)` restituisce la scorta, oppure alza `ScaricoNonRiuscito`
con il motivo in parole semplici; se rifiuta o fallisce la scorta non resta sul disco (K64).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

from tools import ambiente_pulito

PYPI = "https://pypi.org/simple/"
NPM_REGISTRO = "https://registry.npmjs.org/"
LOCKFILE_NPM = ("package-lock.json", "npm-shrinkwrap.json")
SECONDI_MASSIMI = 600


class ScaricoNonRiuscito(RuntimeError):
    """I pacchetti non si sono potuti scaricare: il motivo è nel testo."""


def cartella_scorta(worktree: Path) -> Path:
    """La scorta del singolo lavoro: accanto alla sua cartella (runs/<sessione>/), mai dentro."""
    worktree = Path(worktree)
    return worktree.parent / f"{worktree.name}.scorta-pacchetti"


MASSIMO_BYTE = 1_000_000


def copia_del_foglio(scorta: Path, nome: str) -> Path:
    """Dove sta, nella scorta, la copia controllata di un file dei pacchetti del lavoro."""
    return Path(scorta) / "fogli" / nome


def foglio_dei_pacchetti(scorta: Path, nome: str) -> Path:
    """Il foglio che pip riceve per un file dei pacchetti: la copia di requirements*.txt, oppure, per
    pyproject.toml, l'elenco delle sue dipendenze scritto riga per riga (K63)."""
    if Path(nome).name == "pyproject.toml":
        return copia_del_foglio(scorta, f"{nome}.dipendenze.txt")
    return copia_del_foglio(scorta, nome)


def _elenco_di_testi(valore, nome: str, dove: str) -> list[str]:
    if not isinstance(valore, list) or not all(isinstance(voce, str) for voce in valore):
        raise ScaricoNonRiuscito(f"{nome}: «{dove}» deve essere un elenco di nomi di pacchetti tra virgolette")
    return list(valore)


def _tabella(valore, nome: str, dove: str) -> dict:
    if not isinstance(valore, dict):
        raise ScaricoNonRiuscito(f"{nome}: «{dove}» deve essere una sezione [{dove}]")
    return valore


def _nome_normale(testo: str) -> str:
    return re.sub(r"[-_.]+", "-", testo).lower()


def _rimando_a_se_stesso(voce: str, stesso: str) -> bool:
    """Vero solo per «nome» o «nome[extra]», con eventuali condizioni dopo «;», su una riga sola.
    Si legge a pezzi, senza ripetizioni di spazi accostate: un testo fatto apposta non fa perdere
    tempo (K94, Sonar python:S8786)."""
    prima, _, condizioni = voce.partition(";")
    if "\n" in condizioni:
        return False
    nome, extra = prima.strip(), ""
    if nome.endswith("]"):
        nome, aperta, extra = nome[:-1].partition("[")
        if not aperta:
            return False
        nome = nome.rstrip()
    return (re.fullmatch(r"[A-Za-z0-9._-]+", nome) is not None and re.fullmatch(r"[A-Za-z0-9._,\s-]*", extra)
            is not None and _nome_normale(nome) == stesso)


def dipendenze_pyproject(dati: bytes, nome: str = "pyproject.toml") -> tuple[list[str], list[str]]:
    """Le dipendenze dichiarate in pyproject.toml: ([project] dependencies e optional-dependencies,
    [build-system] requires). I rimandi al progetto stesso («nome[extra]») si saltano: sono solo un
    modo di dire «anche le altre opzionali», che ci sono già. Un rimando a se stesso con un indirizzo
    o un percorso («nome @ …») resta, così il controllo lo rifiuta come ogni altro. Alza
    ScaricoNonRiuscito se il file non si legge o le voci non sono elenchi di testi (K63)."""
    import tomllib  # qui e non in cima: i programmi della casa che non leggono pyproject non ne hanno bisogno

    try:
        contenuto = tomllib.loads(dati.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError):
        raise ScaricoNonRiuscito(f"{nome}: non è un file TOML valido") from None
    progetto = _tabella(contenuto.get("project", {}), nome, "project")
    stesso = _nome_normale(str(progetto.get("name", "")))
    dipendenze = _elenco_di_testi(progetto.get("dependencies", []), nome, "project.dependencies")
    opzionali = _tabella(progetto.get("optional-dependencies", {}), nome, "project.optional-dependencies")
    for gruppo, voci in opzionali.items():
        dipendenze += _elenco_di_testi(voci, nome, f"project.optional-dependencies.{gruppo}")
    costruzione = _tabella(contenuto.get("build-system", {}), nome, "build-system")
    per_costruire = _elenco_di_testi(costruzione.get("requires", []), nome, "build-system.requires")
    if stesso:
        dipendenze = [voce for voce in dipendenze if not _rimando_a_se_stesso(voce, stesso)]
    return list(dict.fromkeys(dipendenze)), list(dict.fromkeys(per_costruire))


def leggi_una_volta(worktree: Path, nome: str) -> bytes:
    """I byte di un file del lavoro, letti una volta sola e senza seguire collegamenti, nemmeno nelle
    cartelle di mezzo: un collegamento verso un segreto (.env, chiavi) non si apre mai (K40)."""
    parti = Path(nome).parts
    if not parti or Path(nome).is_absolute() or any(p in ("", ".", "..") for p in parti):
        raise ScaricoNonRiuscito(f"{nome}: percorso non ammesso")
    nofollow = os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    aperti = [os.open(Path(worktree).resolve(), os.O_RDONLY | os.O_DIRECTORY | nofollow)]
    try:
        for cartella in parti[:-1]:
            aperti.append(os.open(cartella, os.O_RDONLY | os.O_DIRECTORY | nofollow, dir_fd=aperti[-1]))
        aperti.append(os.open(parti[-1], os.O_RDONLY | os.O_NONBLOCK | nofollow, dir_fd=aperti[-1]))
        stato = os.fstat(aperti[-1])
        # Un file con più nomi (hard link) può essere un segreto preso da fuori: git ne fa sempre uno solo.
        if not stat.S_ISREG(stato.st_mode) or stato.st_nlink != 1:
            raise ScaricoNonRiuscito(f"{nome}: non è un file normale del progetto (è un collegamento a un altro "
                                     "file): scrivilo come file vero dentro il progetto")
        dati = b""
        while len(dati) <= MASSIMO_BYTE and (pezzo := os.read(aperti[-1], MASSIMO_BYTE + 1 - len(dati))):
            dati += pezzo
    except OSError:
        raise ScaricoNonRiuscito(f"{nome}: non è un file normale del progetto (è un collegamento o sta in una "
                                 "cartella collegata): scrivilo come file vero dentro il progetto") from None
    finally:
        for fd in reversed(aperti):
            os.close(fd)
    if len(dati) > MASSIMO_BYTE:
        raise ScaricoNonRiuscito(f"{nome}: file troppo grande per un elenco di pacchetti")
    return dati


def _dentro(percorso: Path | str, cartella: Path) -> bool:
    for forma in {Path(percorso).absolute(), Path(percorso).resolve()}:
        if forma == cartella or cartella in forma.parents:
            return True
    return False


def _scorta_nuova(worktree: Path) -> Path:
    """Svuota e ricrea la scorta: niente resti di prima (o messi da altri) tra i pacchetti."""
    scorta = cartella_scorta(worktree)
    if scorta.is_symlink() or scorta.is_file():
        scorta.unlink()
    elif scorta.exists():
        shutil.rmtree(scorta)
    scorta.mkdir(mode=0o700)
    if _dentro(scorta, worktree.resolve()):
        raise ScaricoNonRiuscito(f"la scorta dei pacchetti ({scorta}) finirebbe dentro il lavoro")
    return scorta


def versione_python(worktree: Path, python: str | None) -> str | None:
    """La versione del Python del progetto («3.11»), senza mai farlo partire: dal file di testo del
    suo ambiente (pyvenv.cfg); se manca, da quello che il progetto dichiara (K63). None se non dice."""
    return _versione_dell_ambiente(worktree, python) or _versione_dichiarata(worktree)


def _versione_dichiarata(worktree: Path) -> str | None:
    """Prima .python-version (il Python che il progetto usa davvero), poi requires-python di
    pyproject.toml (il più vecchio che accetta). Solo cifre e punti; file letti senza collegamenti."""
    try:
        righe = leggi_una_volta(worktree, ".python-version").decode("ascii").splitlines()
    except (ScaricoNonRiuscito, UnicodeDecodeError):
        righe = []
    for riga in righe:
        riga = riga.strip()
        if riga and not riga.startswith("#"):
            if trovata := re.fullmatch(r"(\d+)\.(\d+)(?:\.\d+)*", riga):
                return f"{trovata.group(1)}.{trovata.group(2)}"
            break
    try:
        import tomllib

        progetto = tomllib.loads(leggi_una_volta(worktree, "pyproject.toml").decode("utf-8")).get("project")
    except (ScaricoNonRiuscito, UnicodeDecodeError, ValueError):
        return None
    return _versione_minima(progetto.get("requires-python") if isinstance(progetto, dict) else None)


def _versione_minima(richiesta) -> str | None:
    """La versione più vecchia che requires-python accetta («>=3.11» → «3.11»), o None. Gli spazi ai
    bordi si tolgono prima, e il segno si legge una volta sola: un testo fatto apposta non fa perdere
    tempo (K94, Sonar python:S8786)."""
    if not isinstance(richiesta, str) or not re.fullmatch(r"[0-9.*<>=!~, ]+", richiesta):
        return None
    for regola in richiesta.split(","):
        if trovata := re.fullmatch(r"(>=|~=|===?)?\s*(\d+)\.(\d+)(?:[.*][0-9.*]*)?", regola.strip()):
            return f"{trovata.group(2)}.{trovata.group(3)}"
    return None


def _versione_dell_ambiente(worktree: Path, python: str | None) -> str | None:
    """Dal pyvenv.cfg dell'ambiente del Python del progetto, se sta nel lavoro."""
    if not python:
        return None
    eseguibile = Path(python) if Path(python).is_absolute() else worktree / python
    if not _dentro(eseguibile, worktree.resolve()):
        return None
    cfg = eseguibile.parent.parent / "pyvenv.cfg"
    try:
        with open(cfg, encoding="utf-8", errors="replace") as file:
            testo = file.read(4096)
    except OSError:
        return None
    trovata = re.search(r"^\s*version(?:_info)?\s*=\s*(\d+)\.(\d+)", testo, re.M)
    return f"{trovata.group(1)}.{trovata.group(2)}" if trovata else None


def _percorsi_della_casa(worktree: Path) -> str:
    """Il PATH senza cartelle relative e senza cartelle del lavoro (niente npm o node del progetto)."""
    lavoro = worktree.resolve()
    parti = [p for p in os.environ.get("PATH", "").split(os.pathsep)
             if p and os.path.isabs(p) and not _dentro(p, lavoro)]
    return os.pathsep.join(dict.fromkeys(parti))


def _programma_della_casa(programma: str | None, worktree: Path, nome: str) -> str:
    if not programma or _dentro(programma, worktree.resolve()):
        raise ScaricoNonRiuscito(f"manca {nome} della casa fuori dal lavoro: i pacchetti non si scaricano "
                                 "con i programmi del progetto")
    return programma


def _gira(argv: list[str], cartella: Path, env: dict, cosa: str) -> None:
    try:
        esito = subprocess.run(argv, cwd=cartella, env=env, capture_output=True, text=True,
                               timeout=SECONDI_MASSIMI)
    except subprocess.TimeoutExpired:
        raise ScaricoNonRiuscito(f"scaricamento dei pacchetti di {cosa} interrotto dopo {SECONDI_MASSIMI} secondi")
    except OSError as errore:
        raise ScaricoNonRiuscito(f"scaricamento dei pacchetti di {cosa} non partito: {errore}")
    if esito.returncode != 0:
        uscita = ((esito.stderr or "") + "\n" + (esito.stdout or "")).strip()[-1500:]
        raise ScaricoNonRiuscito(f"scaricamento dei pacchetti di {cosa} non riuscito: {uscita}")


def comando_pip(requirements: Path, scorta: Path, versione: str | None) -> list[str]:
    """pip della casa: niente configurazioni (-I, --isolated), niente memoria, solo wheel dal registro.
    `requirements` è la copia controllata nella scorta, mai il file del lavoro."""
    python = sys.executable
    argv = [python, "-I", "-m", "pip", "--isolated", "--no-cache-dir", "--disable-pip-version-check",
            "download", "-q", "--only-binary=:all:", "--index-url", PYPI, "-d", str(scorta / "pip")]
    if versione:
        argv += ["--python-version", versione]
    return argv + ["-r", str(requirements)]


def _archivi_fuori_registro(dati) -> str | None:
    """Nel lockfile, il primo archivio che non viene dal registro npm (o un collegamento a una cartella)."""
    if isinstance(dati, dict):
        if dati.get("link") is True:
            return str(dati.get("resolved") or "collegamento a una cartella")
        risolto = dati.get("resolved")
        if isinstance(risolto, str) and not risolto.startswith(NPM_REGISTRO):
            return risolto
        return next((v for v in map(_archivi_fuori_registro, dati.values()) if v), None)
    if isinstance(dati, list):
        return next((v for v in map(_archivi_fuori_registro, dati) if v), None)
    return None


def _copia_npm(worktree: Path, nome: str, dati: bytes, cartella: Path) -> None:
    """Nella copia vanno solo i byte già controllati di package.json e del lockfile (se dal registro),
    letti una volta e senza collegamenti: niente .npmrc del lavoro, niente workspaces (K40)."""
    contenuto = json.loads(dati.decode("utf-8"))
    if isinstance(contenuto, dict) and "workspaces" in contenuto:
        raise ScaricoNonRiuscito(f"{nome}: «workspaces» non è ammesso (npm leggerebbe altri package.json del lavoro)")
    cartella.mkdir(parents=True)
    (cartella / "package.json").write_bytes(dati)
    for lock in LOCKFILE_NPM:
        nome_lock = str(Path(nome).parent / lock) if Path(nome).parent != Path(".") else lock
        try:
            dati_lock = leggi_una_volta(worktree, nome_lock)
        except ScaricoNonRiuscito:
            if not os.path.lexists(Path(worktree) / nome_lock):
                continue
            raise
        try:
            dati_json = json.loads(dati_lock.decode("utf-8"))
        except ValueError:
            raise ScaricoNonRiuscito(f"{nome_lock}: non è un JSON valido") from None
        if fuori := _archivi_fuori_registro(dati_json):
            raise ScaricoNonRiuscito(f"{nome_lock}: «{fuori}» non viene dal registro npm: scarica solo dal registro")
        (cartella / lock).write_bytes(dati_lock)


def comando_npm(npm: str, scorta: Path) -> list[str]:
    """npm della casa: niente script dei pacchetti, niente git, solo il registro, memoria nella scorta."""
    return [npm, "install", "--ignore-scripts", "--git=/usr/bin/false", f"--registry={NPM_REGISTRO}",
            "--cache", str(scorta / "npm"), "--userconfig", str(scorta / "vuoto.npmrc"),
            "--no-audit", "--no-fund"]


def butta_scorta(worktree: Path) -> None:
    """Toglie la scorta del lavoro senza seguire collegamenti: se al suo posto c'è un collegamento (o un
    file) toglie solo quello. Una scorta che finirebbe dentro il lavoro non si tocca (K64)."""
    scorta = cartella_scorta(Path(worktree))
    if scorta.is_symlink():  # togliere un collegamento non tocca mai quello a cui punta
        scorta.unlink()
    elif _dentro(scorta, Path(worktree).resolve()):
        return
    elif scorta.is_file():
        scorta.unlink()
    elif scorta.exists():
        shutil.rmtree(scorta)


def scarica(worktree: Path, file_cambiati: list[str], python: str | None,
            avvisi: list[str] | None = None) -> Path:
    """Scarica nella scorta del lavoro i pacchetti chiesti dai file cambiati (requirements*.txt,
    pyproject.toml, package.json) e restituisce la scorta. Ogni file si legge una volta sola, senza
    collegamenti; si controllano quei byte (dipendenze_non_ammesse) e pip e npm ricevono una copia di
    quei byte nella scorta: un file cambiato nel lavoro intanto non conta (K40). In `avvisi` aggiunge
    le cose da dire a chi guarda (per esempio per quale Python scarica). Se rifiuta o fallisce, la
    scorta si butta: non resta una scorta che non corrisponde più a niente (K64)."""
    try:
        return _scarica(Path(worktree), file_cambiati, python, avvisi if avvisi is not None else [])
    except ScaricoNonRiuscito as errore:
        raise ScaricoNonRiuscito(motivo_e_scorta_buttata(Path(worktree), str(errore))) from errore


def motivo_e_scorta_buttata(worktree: Path, motivo: str) -> str:
    """Butta la scorta e restituisce il motivo del rifiuto. Se la scorta non si toglie (un permesso),
    il rifiuto resta chiaro e lo dice, invece di diventare un errore tecnico (K64)."""
    try:
        butta_scorta(worktree)
    except OSError as problema:
        return f"{motivo}; e non sono riuscito a togliere la scorta vecchia: {problema}"
    return motivo


def _scarica(worktree: Path, file_cambiati: list[str], python: str | None, avvisi: list[str]) -> Path:
    from tools import workspace  # qui e non in cima: workspace usa questo modulo

    letti = {}
    for nome in file_cambiati:
        dati = leggi_una_volta(worktree, nome)
        if motivo := workspace.dipendenze_non_ammesse_nei_dati(worktree, nome, dati):
            raise ScaricoNonRiuscito(motivo)
        letti[nome] = dati
    pip = [n for n in letti if n.endswith(".txt") or Path(n).name == "pyproject.toml"]
    npm = [n for n in letti if Path(n).name == "package.json"]
    _programma_della_casa(sys.executable, worktree, "il Python")
    percorsi = _percorsi_della_casa(worktree)
    programma_npm = _programma_della_casa(shutil.which("npm", path=percorsi), worktree, "npm") if npm else None
    scorta = _scorta_nuova(worktree)
    (scorta / "vuoto.npmrc").write_text("")
    vuota = scorta / "vuota"  # pip gira qui: nessun nome di pacchetto combacia con una cartella
    vuota.mkdir()
    temporanea = scorta / "tmp"  # il recinto la scorta la legge soltanto
    temporanea.mkdir(mode=0o700)
    fogli = []  # i fogli che pip riceve: copie controllate, mai i file del lavoro
    for nome in pip:
        copia = foglio_dei_pacchetti(scorta, nome)
        copia.parent.mkdir(parents=True, exist_ok=True)
        if Path(nome).name != "pyproject.toml":
            copia.write_bytes(letti[nome])
            fogli.append((copia, nome))
            continue
        dipendenze, per_costruire = dipendenze_pyproject(letti[nome], nome)
        copia.write_text("".join(f"{voce.strip()}\n" for voce in dipendenze))
        costruzione = copia_del_foglio(scorta, f"{nome}.costruzione.txt")
        costruzione.write_text("".join(f"{voce.strip()}\n" for voce in per_costruire))
        fogli += [(foglio, nome) for foglio, voci in ((copia, dipendenze), (costruzione, per_costruire)) if voci]
    try:
        with tempfile.TemporaryDirectory(prefix="casa-finta-", dir=scorta) as casa_finta:  # non in TMPDIR
            env = {**ambiente_pulito.ambiente(Path(casa_finta)), "PATH": percorsi,
                   # Una temporanea tutta sua: quella della casa la scrive anche il recinto, e npm ci tiene la
                   # memoria dei programmi di Node, che userebbe senza chiedersi chi l'ha scritta (K40).
                   "TMPDIR": str(temporanea), "TMP": str(temporanea), "TEMP": str(temporanea),
                   "NODE_DISABLE_COMPILE_CACHE": "1"}
            versione = versione_python(worktree, python)
            if fogli and not versione:
                avvisi.append(f"scarico per Python {sys.version_info.major}.{sys.version_info.minor}: "
                              "il progetto non dice la sua")
            for foglio, nome in fogli:
                _gira(comando_pip(foglio, scorta, versione), vuota, env, nome)
            for indice, nome in enumerate(npm):
                copia = scorta / "npm-copie" / str(indice)
                _copia_npm(worktree, nome, letti[nome], copia)
                _gira(comando_npm(programma_npm, scorta), copia, env, nome)
    finally:
        shutil.rmtree(scorta / "npm-copie", ignore_errors=True)
    return scorta
