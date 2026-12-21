"""Il «sì» per entrare in sviluppo: il verde della copia pubblica, letto da un comando e non a memoria (ordine S12).

Uso:
    python -m tools.verde_per_unire <numero della richiesta>

Stampa «sì» (e la riga «verde della copia pubblica: sì (link)» da copiare nella richiesta) oppure «no: motivo».
Esce 0 per «sì», 1 per «no», 2 se non riesce a leggere GitHub o git (resta un «no»). Nel dubbio risponde «no».

Dice «sì» solo se: l'ultimo giro della copia pubblica sul ramo gemello è partito dopo l'ultimo commit della richiesta,
è finito ed è riuscito (prove e Sonar); la sua richiesta nella copia non porta nessun problema nuovo su Sonar (K15,
la stessa misura della porta di main); ogni riga nuova del lavoro unito a sviluppo è eseguita da una prova; nessuna
riga vecchia ha perso la prova che la eseguiva. Non lancia il giro (resta `python -m tools.controlli_pubblici pr
<ramo> sviluppo`, dal Mac) e non scrive su GitHub: legge con `gh api` e misura in cartelle provvisorie, che toglie.
I messaggi di avanzamento della misura vanno sull'uscita degli errori. Pagina: docs/architettura/verde-per-unire.md.
"""
from __future__ import annotations

import ast
import contextlib
import itertools
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

from tools import controlli_pubblici, riferimento_git, sonar_copertura, test_mirati

CASA = Path(__file__).resolve().parent.parent
PRIVATO = controlli_pubblici.REPO_PRIVATO
COPIA = controlli_pubblici.REPO_COPIA
BASE = "sviluppo"
PASSO_SONAR = "Analisi SonarCloud con copertura"  # il nome del passo in .github/workflows/ci.yml (una prova lo guarda)
MASSIMO = 20  # quante voci al massimo in un elenco (prove rosse, righe)
ATTESA_GH = 120
ATTESA_GIT = 600
USO = "Uso: python -m tools.verde_per_unire <numero della richiesta>"
_NUMERO = re.compile(r"[0-9]{1,9}")
_SHA = re.compile(r"[0-9a-f]{40}")
_ROSSA = re.compile(r"\b(?:FAIL|ERROR): \S+ \(([\w.]+)\)")
_TAGLIO = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


class NonLetto(Exception):
    """GitHub o git non hanno dato una risposta utilizzabile: non è un «sì», e si esce con 2."""


@dataclass(frozen=True)
class Richiesta:
    """La richiesta di unione del progetto privato: ramo, ultimo commit, base e ora dell'ultimo commit."""

    numero: int
    ramo: str
    testa: str
    base: str
    ora: datetime


@dataclass(frozen=True)
class Esito:
    si: bool
    motivo: str = ""
    link: str = ""
    letto: bool = True  # falso quando GitHub o git non hanno risposto: il «no» non è una misura


def _elenco(voci: list[str]) -> str:
    resto = len(voci) - MASSIMO
    return ", ".join(voci[:MASSIMO]) + (f" e altre {resto}" if resto > 0 else "")


def _coda(testo: str | None) -> str:
    """La fine di un messaggio di errore, su una riga sola."""
    return " ".join((testo or "").split())[-200:]


def _ora(testo) -> datetime:
    """L'ora scritta da GitHub; senza fuso vale come UTC."""
    try:
        quando = datetime.fromisoformat(testo)
    except (TypeError, ValueError) as errore:
        raise NonLetto(f"GitHub ha dato un'ora che non capisco ({testo!r})") from errore
    return quando if quando.tzinfo else quando.replace(tzinfo=UTC)


# ---------------------------------------------------------------- GitHub, solo in lettura


def _chiedi(esegui, percorso: str) -> str:
    """`gh api <percorso>`: il testo della risposta. Ogni errore diventa NonLetto."""
    try:
        fatto = esegui(["gh", "api", percorso], capture_output=True, text=True, timeout=ATTESA_GH, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        raise NonLetto(f"gh non ha risposto ({type(errore).__name__})") from errore
    if fatto.returncode != 0:
        raise NonLetto(f"GitHub ha dato errore su {percorso}: {_coda(fatto.stderr)}")
    return fatto.stdout


def _json(esegui, percorso: str) -> dict:
    try:
        dati = json.loads(_chiedi(esegui, percorso))
    except ValueError as errore:
        raise NonLetto(f"GitHub ha risposto su {percorso} con un testo che non capisco") from errore
    if not isinstance(dati, dict):
        raise NonLetto(f"GitHub ha risposto su {percorso} con un elenco al posto di una scheda")
    return dati


def richiesta(numero: int, esegui=subprocess.run) -> Richiesta:
    """Legge la richiesta nel progetto privato: ramo, ultimo commit con la sua ora, base."""
    dati = _json(esegui, f"repos/{PRIVATO}/pulls/{int(numero)}")
    try:
        ramo, testa, base = dati["head"]["ref"], dati["head"]["sha"], dati["base"]["ref"]
        if not (isinstance(ramo, str) and isinstance(base, str) and _SHA.fullmatch(testa)):
            raise TypeError("ramo, base o commit non validi")
        quando = _json(esegui, f"repos/{PRIVATO}/commits/{testa}")["commit"]["committer"]["date"]
    except (KeyError, TypeError) as errore:
        raise NonLetto("GitHub ha risposto sulla richiesta senza ramo, base, commit o data leggibili") from errore
    return Richiesta(int(numero), ramo, testa, base, _ora(quando))


def _giri(gemello: str, esegui) -> list[tuple[datetime, int, dict]]:
    """I giri di richiesta della copia pubblica su quel ramo: (ora di creazione, numero, scheda)."""
    ramo = quote(gemello, safe="")
    dati = _json(esegui, f"repos/{COPIA}/actions/runs?branch={ramo}&event=pull_request&per_page=100")
    try:
        nostri = [g for g in dati["workflow_runs"] if g["head_branch"] == gemello and g["event"] == "pull_request"]
        return [(_ora(g["created_at"]), int(g["id"]), g) for g in nostri]
    except (KeyError, TypeError, ValueError) as errore:
        raise NonLetto("GitHub ha risposto sui giri della copia pubblica in un modo che non capisco") from errore


def _lavori(giro: int, esegui) -> list[dict]:
    lavori = _json(esegui, f"repos/{COPIA}/actions/runs/{giro}/jobs?per_page=100").get("jobs")
    if not isinstance(lavori, list) or not all(isinstance(lavoro, dict) for lavoro in lavori):
        raise NonLetto("GitHub ha risposto sui passi del giro in un modo che non capisco")
    return lavori


def _passi(lavoro: dict) -> list[dict]:
    passi = lavoro.get("steps")
    return [p for p in (passi if isinstance(passi, list) else []) if isinstance(p, dict)]


def _perche_rosso(giro: int, esegui) -> str:
    """Le prove rosse lette dal registro dei lavori non riusciti; se non ci sono nomi, i passi falliti."""
    nomi: list[str] = []
    passi: list[str] = []
    try:
        for lavoro in _lavori(giro, esegui):
            if lavoro.get("conclusion") == "success":
                continue
            passi += [str(p.get("name")) for p in _passi(lavoro) if p.get("conclusion") == "failure"]
            nomi += _ROSSA.findall(_chiedi(esegui, f"repos/{COPIA}/actions/jobs/{int(lavoro['id'])}/logs"))
    except (NonLetto, KeyError, TypeError, ValueError):
        return "il registro non si legge"
    if nomi:
        return "prove rosse: " + _elenco(list(dict.fromkeys(nomi)))
    if passi:
        return "passi rossi: " + _elenco(passi)
    return "il registro non dice quale prova è rossa"


def giro_verde(chiesta: Richiesta, esegui=subprocess.run) -> Esito:
    """«sì» solo se l'ultimo giro della copia pubblica è partito dopo l'ultimo commit, è finito ed è riuscito."""
    try:
        gemello = controlli_pubblici.ramo_copia(chiesta.ramo)
    except ValueError:
        return Esito(False, f"il ramo {chiesta.ramo!r} non è ai/<nome> né ai-house/<nome>: "
                            "nella copia pubblica non ha un giro delle prove")
    if chiesta.base != BASE:
        return Esito(False, f"la richiesta va verso {chiesta.base}, non verso {BASE}: questo controllo è per {BASE}")
    giri = _giri(gemello, esegui)
    lancio = f"dal Mac con: python -m tools.controlli_pubblici pr {chiesta.ramo} {BASE}"
    if not giri:
        return Esito(False, f"nessun giro della copia pubblica per questo lavoro. Si lancia {lancio}")
    partito, numero, giro = max(giri, key=lambda g: g[:2])
    link = f"https://github.com/{COPIA}/actions/runs/{numero}"
    if partito <= chiesta.ora:
        return Esito(False, f"giro vecchio: l'ultimo ({link}) è partito prima dell'ultimo commit della richiesta. "
                            f"Ne serve uno nuovo, {lancio}", link)
    if giro.get("status") != "completed":
        return Esito(False, f"giro in corso ({link}): aspetta che finisca, poi rilancia questo comando", link)
    if giro.get("conclusion") != "success":
        return Esito(False, f"giro rosso ({giro.get('conclusion')}): {_perche_rosso(numero, esegui)}. Giro: {link}",
                     link)
    sonar = [p.get("conclusion") for lavoro in _lavori(numero, esegui) for p in _passi(lavoro)
             if p.get("name") == PASSO_SONAR]
    if set(sonar) != {"success"}:
        stato = ", ".join(str(voce or "non finito") for voce in sonar) or "assente"
        return Esito(False, f"le prove del giro sono riuscite ma manca il giudizio di Sonar: il passo «{PASSO_SONAR}» "
                            f"è {stato}. Giro: {link}", link)
    try:  # K15: la stessa misura della porta di main, una segnalazione nuova basta per dire no
        problemi = controlli_pubblici.problemi_del_ramo(gemello, str(giro.get("head_sha") or ""))
    except sonar_copertura.CoperturaNonLetta as errore:
        return Esito(False, f"Sonar non letto: {errore}. Giro: {link}", link, letto=False)
    if problemi:
        return Esito(False, f"{problemi}. Giro: {link}", link)
    return Esito(True, "", link)


# ---------------------------------------------------------------- le righe del lavoro unito a sviluppo


def tagli_del_diff(diff: str) -> dict[str, list[tuple[int, int, int, int]]]:
    """Dal diff senza righe di contorno (-U0): file → tagli (riga vecchia, quante tolte, riga nuova, quante aggiunte).

    Le righe di contenuto di ogni taglio si contano e si saltano: una riga aggiunta che comincia con «++ » non
    viene scambiata per l'inizio di un altro file. I file tolti non compaiono."""
    tagli: dict[str, list[tuple[int, int, int, int]]] = {}
    corrente = None
    corpo = 0
    for riga in diff.splitlines():
        if corpo and riga.startswith(("+", "-")):
            corpo -= 1
        elif riga.startswith("+++ "):
            corrente = riga[6:] if riga.startswith("+++ b/") else None
        elif trovato := _TAGLIO.match(riga):
            taglio = (int(trovato[1]), int(trovato[2] or 1), int(trovato[3]), int(trovato[4] or 1))
            corpo = taglio[1] + taglio[3]
            if corrente:
                tagli.setdefault(corrente, []).append(taglio)
    return tagli


def nuovo_numero(tagli: list[tuple[int, int, int, int]], riga: int) -> int | None:
    """Il numero di adesso di una riga vecchia; None se il lavoro l'ha cambiata o tolta."""
    spostamento = 0
    for inizio, tolte, _, aggiunte in tagli:
        if inizio <= riga < inizio + tolte:
            return None
        if riga >= inizio + max(tolte, 1):  # un'aggiunta pura (tolte = 0) arriva dopo la riga «inizio»
            spostamento += aggiunte - tolte
    return riga + spostamento


def moduli_importati(testo: str) -> set[str]:
    """I file dei moduli che una prova importa, anche dentro le funzioni: «from tools import x» → tools/x.py."""
    try:
        albero = ast.parse(testo)
    except (SyntaxError, ValueError):
        return set()
    nomi: set[str] = set()
    for nodo in ast.walk(albero):
        if isinstance(nodo, ast.Import):
            nomi.update(voce.name for voce in nodo.names)
        elif isinstance(nodo, ast.ImportFrom) and nodo.module and not nodo.level:
            nomi.add(nodo.module)
            nomi.update(f"{nodo.module}.{voce.name}" for voce in nodo.names)
    return {nome.replace(".", "/") + ".py" for nome in nomi}


def perse_in_un_file(nome: str, prima: dict[int, int] | None, dopo: dict[int, int] | None,
                     tagli: list[tuple[int, int, int, int]]) -> list[str]:
    """Le righe che nella base una prova eseguiva e adesso no, come «file:riga» con il numero di adesso.

    `dopo` None vuol dire che adesso nessuna prova esegue il file. Una riga che il lavoro ha cambiato o tolto non
    conta (è una riga nuova, la guarda l'altra misura); una riga che adesso non è più un'istruzione nemmeno."""
    perse = []
    for riga, volte in sorted((prima or {}).items()):
        adesso = nuovo_numero(tagli, riga) if volte > 0 else None
        if adesso is not None and (dopo is None or dopo.get(adesso) == 0):
            perse.append(f"{nome}:{adesso}")
    return perse


def _anche_rosse(comando, **opzioni):
    """Nella base le prove possono essere già rosse (sviluppo rosso): le righe eseguite si contano lo stesso."""
    fatto = subprocess.run(comando, **{**opzioni, "check": False})
    return subprocess.CompletedProcess(fatto.args, 0, fatto.stdout, fatto.stderr)


def _misura_in_copia(cartella: Path, base: str, file: list[str], prove: list[str], esegui=subprocess.run):
    """Le righe eseguite dalle prove dei file, misurate in una copia fatta come quella pubblica.

    None se in quella copia nessuno dei file viaggia: non c'è niente da misurare."""
    with sonar_copertura.copia_pubblica(cartella, base) as copia:
        if not any((copia / nome).is_file() for nome in file):
            return None
        moduli = [m for m in sonar_copertura.prove_dei_file(cartella, [*file, *prove])
                  if (copia / (m.replace(".", "/") + ".py")).is_file()]
        print(f"Righe vecchie nella copia pubblica: {len(file)} file, {len(moduli)} moduli di test ...", flush=True)
        return sonar_copertura.misura_locale(copia, moduli, esegui) if moduli else {}


def righe_vecchie_perse(dopo: Path, prima: Path, base: str) -> str | None:
    """None se nessuna riga vecchia ha perso la sua prova; altrimenti quali (file:riga, numero di adesso).

    `dopo` è il lavoro unito a sviluppo, `prima` è sviluppo. Si guardano i file di codice toccati dal lavoro e i
    moduli importati dalle prove toccate (lette in tutte e due le cartelle: conta anche una prova tolta)."""
    try:
        cambiati = test_mirati.file_cambiati(dopo, base)
        prove = [c for c in cambiati if c.startswith("tests/") and c.endswith(".py")]
        candidati = set(cambiati)
        for prova, cartella in itertools.product(prove, (dopo, prima)):
            with contextlib.suppress(OSError):
                candidati |= moduli_importati((cartella / prova).read_text(encoding="utf-8", errors="replace"))
        file = sorted(c for c in candidati if sonar_copertura.e_misurato(c) and (dopo / c).is_file())
        if not file:
            return None
        adesso = _misura_in_copia(dopo, base, file, prove)
        if adesso is None:
            return None
        allora = _misura_in_copia(prima, base, file, prove, _anche_rosse) or {}
    except (sonar_copertura.CoperturaNonLetta, OSError, ValueError) as errore:
        return str(errore)
    diff = _git_riuscito(dopo, "diff", "-U0", "--no-renames", riferimento_git.sicuro(base), "HEAD", "--", "*.py")
    tagli = tagli_del_diff(diff)
    perse = [voce for nome in file
             for voce in perse_in_un_file(nome, allora.get(nome), adesso.get(nome), tagli.get(nome, []))]
    if not perse:
        return None
    return (f"righe vecchie che una prova eseguiva e adesso nessuna esegue più: {_elenco(perse)}. "
            "Rimetti le prove, poi rilancia")


def _git(cartella: Path, *argomenti: str) -> subprocess.CompletedProcess:
    """git in quella cartella, senza agganci e con un nome fisso (serve solo per l'unione di prova)."""
    comando = ["git", "-c", f"core.hooksPath={os.devnull}", "-c", "user.name=verde-per-unire",
               "-c", "user.email=verde-per-unire@example.invalid", *argomenti]
    try:
        return subprocess.run(comando, cwd=cartella, capture_output=True, text=True, timeout=ATTESA_GIT, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        raise NonLetto(f"git {argomenti[0]} non riuscito ({type(errore).__name__})") from errore


def _git_riuscito(cartella: Path, *argomenti: str) -> str:
    fatto = _git(cartella, *argomenti)
    if fatto.returncode != 0:
        raise NonLetto(f"git {argomenti[0]} non riuscito: {_coda(fatto.stderr or fatto.stdout)}")
    return fatto.stdout.strip()


def _misura_unita(chiesta: Richiesta, casa: Path) -> str | None:
    testa = riferimento_git.sicuro(chiesta.testa)
    rami = [f"+refs/heads/{riferimento_git.sicuro(nome)}:refs/remotes/origin/{nome}"
            for nome in (chiesta.base, chiesta.ramo)]
    _git_riuscito(casa, "fetch", "--quiet", "--no-write-fetch-head", "origin", *rami)
    base = _git_riuscito(casa, "rev-parse", "--verify", f"refs/remotes/origin/{chiesta.base}^{{commit}}")
    unione = _git(casa, "merge-tree", "--write-tree", "--name-only", base, testa)
    righe = unione.stdout.splitlines()
    if unione.returncode == 1 and righe:  # 1 con l'albero stampato: conflitto; i file stanno fino alla riga vuota
        in_conflitto = list(itertools.takewhile(bool, righe[1:]))
        return (f"il lavoro è in conflitto con {chiesta.base}: {_elenco(in_conflitto)}. "
                "Riallinea il ramo, poi serve un giro nuovo")
    if unione.returncode != 0 or not righe:
        raise NonLetto(f"git merge-tree non riuscito: {_coda(unione.stderr or unione.stdout)}")
    unito = _git_riuscito(casa, "commit-tree", righe[0], "-p", base, "-p", testa, "-m", "lavoro unito, solo per misurare")
    appoggio = Path(tempfile.mkdtemp(prefix="verde-per-unire-", dir=sonar_copertura._cartella_per_la_copia()))
    dopo, prima = appoggio / "dopo", appoggio / "prima"
    try:
        _git_riuscito(casa, "worktree", "add", "--detach", str(dopo), unito)
        _git_riuscito(casa, "worktree", "add", "--detach", str(prima), base)
        return sonar_copertura.motivo_diff(dopo, base) or righe_vecchie_perse(dopo, prima, base)
    finally:
        for cartella in (dopo, prima):
            _git(casa, "worktree", "remove", "--force", str(cartella))
        shutil.rmtree(appoggio, ignore_errors=True)


def misura_righe(chiesta: Richiesta, cartella: Path | None = None) -> str | None:
    """None se nel lavoro unito a sviluppo di adesso ogni riga nuova è provata e nessuna riga vecchia ha perso la
    sua prova; altrimenti il motivo, con file:riga. Solleva NonLetto se git non risponde.

    Scarica sviluppo e il ramo, li unisce senza toccare nessun ramo (git merge-tree), apre due cartelle provvisorie
    (il lavoro unito e sviluppo) e le toglie alla fine. Sull'uscita normale non scrive niente."""
    with contextlib.redirect_stdout(sys.stderr):
        return _misura_unita(chiesta, Path(cartella or CASA))


# ---------------------------------------------------------------- la risposta


def esito(numero: int, esegui=subprocess.run, misura=misura_righe) -> Esito:
    """La risposta per una richiesta. Le righe si misurano solo dopo il verde della copia pubblica."""
    try:
        chiesta = richiesta(numero, esegui)
        verde = giro_verde(chiesta, esegui)
        if not verde.si:
            return verde
        motivo = misura(chiesta)
    except NonLetto as errore:
        return Esito(False, f"non riesco a leggere: {errore}", letto=False)
    return Esito(False, motivo, verde.link) if motivo else verde


def main(argv: list[str], esegui=subprocess.run, misura=misura_righe) -> int:
    if len(argv) != 1 or not _NUMERO.fullmatch(argv[0]):
        print(f"no: manca il numero della richiesta. {USO}")
        return 2
    risposta = esito(int(argv[0]), esegui, misura)
    if risposta.si:
        print("sì")
        print(f"verde della copia pubblica: sì ({risposta.link})")
        return 0
    print(f"no: {risposta.motivo}")
    return 1 if risposta.letto else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
