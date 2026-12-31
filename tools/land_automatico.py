"""Land automatico: rebase, invio col nome vero, verde pubblico e land, senza che un thread Claude ci metta le mani.

Il controllo sulla copia pubblica è legato al commit esatto: se un altro lavoro entra su sviluppo mentre si aspetta,
il rebase cambia il commit e il verde va rifatto. Qui si fa da soli, fino a 4 giri:
1. rebase del worktree su origin/<base> (conflitto vero: ci si ferma e si dice quali file);
2. invio normale (mai forzato) col nome vero ai/<tema>: niente rami gemelli. Se l'invio è rifiutato perché
   sviluppo si è mosso e su GitHub c'è ancora il commit mandato da questo stesso avvio, senza richieste di unione
   aperte, il ramo si toglie e si rimanda (K31); in ogni altro caso ci si ferma (land-fallito), senza forzare;
3. controllo della copia pubblica (tools.controlli_pubblici pr ai/<tema>): «Attesa» si aspetta, rosso si riprova una
   volta. Il controllo parte dalla copia approvata (RADICE), mai dal worktree: un lavoro che cambia i controlli non si
   giudica da solo;
4. prova scritta del verde (verde_pubblico_prova controlla, anche lei dalla copia approvata); se intanto la base si è
   mossa, nuovo giro;
5. G55: con il controllo della firma acceso (runs/revisione-land.txt) il Revisore della casa rivede il lavoro e lo
   firma, come nelle altre due strade (rami locali, unione delle richieste); senza firma ci si ferma (land-fallito);
6. `session_sync.sh land`, solo con TEST_CMD mirato (senza, non parte: mai la suite intera).
Esito su stdout: fatto | conflitto | rosso | attesa | land-fallito. Un solo avviso Mac (osascript) a fine lavoro.
Un solo avvio per tema alla volta (K38): il secondo risponde subito «attesa» e non tocca niente.
Uso, sempre dalla cartella della casa, mai dal worktree (da lì Python caricherebbe i file del lavoro stesso):
    cd <casa> && TEST_CMD="<python> -m unittest tests.test_x" python -m tools.land_automatico <tema> [base]
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from tools import notifica_mac

_QUI = Path(__file__).resolve().parent.parent
RADICE = _QUI.parent.parent if _QUI.parent.name == "work" else _QUI
GIRI = 4
ATTESA = 120  # secondi tra due letture quando la copia è ancora in coda
LETTURE = 30  # un'ora di coda per ogni giro
PY = sys.executable


def _git(wt: Path, *args: str, esegui=subprocess.run) -> subprocess.CompletedProcess:
    return esegui(["git", "-C", str(wt), *args], capture_output=True, text=True, check=False)


def rebase(wt: Path, base: str, esegui=subprocess.run) -> tuple[bool, str]:
    """(ok, file in conflitto). In conflitto il rebase è annullato: il worktree resta com'era."""
    _git(wt, "fetch", "--quiet", "origin", base, esegui=esegui)
    if _git(wt, "rebase", f"origin/{base}", esegui=esegui).returncode == 0:
        return True, ""
    file = " ".join(_git(wt, "diff", "--name-only", "--diff-filter=U", esegui=esegui).stdout.split()[:5])
    _git(wt, "rebase", "--abort", esegui=esegui)
    return False, file


def base_ferma(wt: Path, base: str, esegui=subprocess.run) -> bool:
    """La base non si è mossa dall'ultimo rebase: il land pubblicherà proprio il commit provato."""
    _git(wt, "fetch", "--quiet", "origin", base, esegui=esegui)
    return _git(wt, "merge-base", "--is-ancestor", f"origin/{base}", "HEAD", esegui=esegui).returncode == 0


def _richiesta_aperta(wt: Path, ramo: str, esegui=subprocess.run) -> bool:
    """Vero se c'è una richiesta di unione aperta che parte da `ramo`, o se gh non sa dirlo (nel dubbio: sì).

    gh guarda sempre il progetto privato (K36): senza -R sceglierebbe da solo, e potrebbe guardare quello sbagliato."""
    from tools.controlli_pubblici import REPO_PRIVATO  # qui, non in cima: prima del controllo di K30 niente in più

    r = esegui(["gh", "pr", "list", "--head", ramo, "--state", "open", "--json", "number", "-R", REPO_PRIVATO],
               capture_output=True, text=True, cwd=str(wt), check=False)
    if r.returncode != 0:
        return True
    try:
        return bool(json.loads(r.stdout or "[]"))
    except ValueError:
        return True


def _remoto(wt: Path, ramo: str, esegui=subprocess.run) -> str | None:
    """Il numero (sha) di `ramo` su GitHub; "" se il ramo non c'è, None se git non sa dirlo."""
    r = _git(wt, "ls-remote", "origin", f"refs/heads/{ramo}", esegui=esegui)
    if r.returncode != 0:
        return None
    parti = (r.stdout or "").split()
    return parti[0] if parti else ""


class CambiatoDaUnAltro(RuntimeError):
    """Su GitHub il ramo non ha più il commit mandato da questo avvio: qualcun altro l'ha cambiato (K36)."""


def togli_se_mio(wt: Path, ramo: str, mio: str, esegui=subprocess.run) -> bool:
    """K31: toglie il ramo remoto solo se ha ancora il commit mandato da noi in questo avvio e nessuna richiesta
    di unione aperta parte da lì. Una cancellazione normale, mai un invio forzato. Vero se l'ha tolto.

    Se su GitHub c'è un altro commit, lo dice con CambiatoDaUnAltro (K36): rimandare il lavoro non basterebbe.
    Un ramo protetto (main, sviluppo...) non si tocca mai: la guardia vera risponde prima di ogni altra cosa (S10)."""
    from tools import rami_protetti  # qui, non in cima: prima del controllo di K30 niente in più

    if not mio or rami_protetti.protetto(ramo):
        return False
    remoto = _remoto(wt, ramo, esegui)
    if remoto is not None and remoto != mio:
        raise CambiatoDaUnAltro(ramo)
    if remoto is None or _richiesta_aperta(wt, ramo, esegui):
        return False
    adesso = _remoto(wt, ramo, esegui)  # K38: si rilegge subito prima di cancellare, dopo la domanda a gh
    if adesso is not None and adesso != mio:
        raise CambiatoDaUnAltro(ramo)
    if adesso != mio:
        return False
    # K57: nome intero come nella lettura, così git non deve indovinare quale ramo si intende
    return _git(wt, "push", "--quiet", "origin", "--delete", f"refs/heads/{ramo}", esegui=esegui).returncode == 0


MOSSO = "sviluppo si è mosso: il lavoro va rimandato"
CAMBIATO = "su GitHub il ramo {ramo} l'ha cambiato un altro: va guardato a mano"
TOLTO = "il ramo {ramo} su GitHub è stato tolto e non rimandato: il lavoro è nella cartella work/{tema}"


def spiega_rifiuto(testo: str) -> str:
    """K32: il perché vero di un invio rifiutato, in italiano semplice (git mette la causa prima dei consigli)."""
    if "non-fast-forward" in testo or "fetch first" in testo:
        return MOSSO
    if "protected branch" in testo or "GH006" in testo:
        return "GitHub protegge questo ramo: qui non si può scrivere"
    if "Authentication failed" in testo or "could not read Username" in testo:
        return "GitHub non riconosce la chiave: va rifatto l'accesso"
    for riga in testo.splitlines():
        if "rejected" in riga or "error:" in riga:
            return riga.strip()
    return testo.strip()[-200:]


class InvioRifiutato(RuntimeError):
    """Invio rifiutato: `frase` va nell'avviso, il testo intero di git resta nel messaggio (registro)."""

    def __init__(self, ramo: str, testo: str, frase: str = ""):
        self.frase = frase or spiega_rifiuto(testo)
        super().__init__(f"invio su {ramo} non riuscito: {self.frase} | git: {testo.strip()}")


def invia(wt: Path, tema: str, esegui=subprocess.run, mio: str = "") -> str:
    """Invio normale (mai forzato) del commit attuale col nome vero ai/<tema>; ritorna il nome del ramo.

    `mio` è il commit che questo stesso avvio ha già mandato su quel nome: se l'invio è rifiutato perché nel
    frattempo sviluppo si è mosso, quel ramo si toglie e si rimanda (K31). In ogni altro caso ci si ferma.
    K36: se su GitHub il ramo l'ha cambiato un altro lo si dice; se è stato tolto e il nuovo invio fallisce si
    riprova una volta sola, poi si dice che su GitHub non c'è più e che il lavoro è nella sua cartella."""
    ramo = f"ai/{tema}"

    def manda() -> subprocess.CompletedProcess:
        return _git(wt, "push", "--quiet", "origin", f"HEAD:refs/heads/{ramo}", esegui=esegui)

    r = manda()
    if r.returncode == 0 or spiega_rifiuto(r.stderr or "") != MOSSO:
        if r.returncode != 0:
            raise InvioRifiutato(ramo, r.stderr or "")
        return ramo
    try:
        tolto = togli_se_mio(wt, ramo, mio, esegui)
    except CambiatoDaUnAltro:
        raise InvioRifiutato(ramo, r.stderr or "", CAMBIATO.format(ramo=ramo)) from None
    if not tolto:
        raise InvioRifiutato(ramo, r.stderr or "")
    for _ in range(2):  # il nuovo invio, più un solo nuovo tentativo
        r = manda()
        if r.returncode == 0:
            return ramo
    raise InvioRifiutato(ramo, r.stderr or "", TOLTO.format(ramo=ramo, tema=tema))


def controlla(ramo: str, base: str, wt: Path, esegui=subprocess.run, dormi=time.sleep) -> str:
    """True | Attesa | False dalla copia pubblica: «Attesa» si rilegge dopo un po', un rosso si riprova una volta.

    Il programma dei controlli è quello della copia approvata (cwd=RADICE), non quello che il lavoro porta con sé."""
    rosso = False
    for _ in range(LETTURE):
        r = esegui([PY, "-m", "tools.controlli_pubblici", "pr", ramo, base], capture_output=True, text=True,
                   cwd=str(RADICE), check=False)
        righe = (r.stdout or "").splitlines()
        esito = righe[0] if righe else ""
        if esito == "True":
            return "True"
        if esito == "Attesa":
            dormi(ATTESA)
            continue
        if rosso:
            return "False"
        rosso = True
        dormi(20 * 60)
    return "Attesa"


def verde_scritto(ramo: str, wt: Path, esegui=subprocess.run) -> bool:
    sha = _git(wt, "rev-parse", "HEAD", esegui=esegui).stdout.strip()
    r = esegui([PY, "-m", "tools.verde_pubblico_prova", "controlla", ramo.removeprefix("ai/"), sha,
                str(RADICE)], capture_output=True, text=True, cwd=str(RADICE), check=False)
    return r.returncode == 0


INTERRUTTORE_FIRMA = Path("runs") / "revisione-land.txt"  # lo stesso che legge session_sync.sh land (B32, K95)
NON_FIRMATO = "il Revisore non ha firmato il lavoro e il controllo della firma è acceso"


def firma_accesa() -> bool:
    """G55: l'interruttore della firma, letto come session_sync.sh (K95 nota 4): si tengono solo i caratteri visibili
    semplici, maiuscole e spazi non contano. Solo «acceso» accende; ogni altra parola, o un foglio che non si legge,
    vale spento (e session_sync.sh lo dice nel suo registro)."""
    try:
        testo = (RADICE / INTERRUTTORE_FIRMA).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return "".join(c for c in testo if "!" <= c <= "~").lower() == "acceso"


def firma(tema: str, esegui=subprocess.run) -> bool:
    """G55: come le altre due strade, il Revisore della casa (RADICE, python -P, mai la copia del lavoro) rivede
    work/<tema> e scrive il suo foglio firmato prima del land. Vero se ha approvato.

    Gira senza REVISORE_CHIAVE di chi lancia: firma con la chiave della casa, la stessa che il land verifica (K95)."""
    env = {k: v for k, v in os.environ.items() if k not in ("REVISORE_CHIAVE", "PYTHONPATH")}
    env["PYTHONPATH"] = str(RADICE)
    r = esegui([PY, "-P", "-m", "tools.revisore_cli", tema, "--richiesta", f"Pubblicazione automatica di {tema}"],
               capture_output=True, text=True, cwd=str(RADICE), env=env, check=False)
    if r.returncode != 0:
        print((r.stdout or "")[-2000:], (r.stderr or "")[-2000:], file=sys.stderr)
    return r.returncode == 0


def pubblica(tema: str, wt: Path, esegui=subprocess.run) -> subprocess.CompletedProcess:
    env = {k: v for k, v in os.environ.items() if k != "RAMO_BASE"}
    # K04: lo script di land è quello della radice (la casa), non quello del worktree: il lavoro non sceglie il suo cancello.
    return esegui([str(RADICE / "tools" / "session_sync.sh"), "land", tema], capture_output=True, text=True, cwd=str(wt),
                  env=env, check=False)


def lavora(tema: str, base: str = "sviluppo", wt: Path | None = None, esegui=subprocess.run, dormi=time.sleep,
           avvisa=None) -> str:
    wt = wt or RADICE / "work" / tema
    esito, file, gia_detto, mio = "attesa", "", False, ""
    for _ in range(GIRI):
        ok, file = rebase(wt, base, esegui)
        if not ok:
            esito = "conflitto"
            break
        try:
            ramo = invia(wt, tema, esegui, mio)
            mio = _git(wt, "rev-parse", "HEAD", esegui=esegui).stdout.strip()
        except RuntimeError as errore:
            print(errore, file=sys.stderr)
            esito, file = "land-fallito", getattr(errore, "frase", "")
            break
        verde = controlla(ramo, base, wt, esegui, dormi)
        if verde == "False":
            esito = "rosso"
            break
        if verde != "True" or not verde_scritto(ramo, wt, esegui) or not base_ferma(wt, base, esegui):
            esito = "attesa"
            continue
        if firma_accesa() and not firma(tema, esegui):  # G55: sul commit che sta per essere pubblicato
            esito, file = "land-fallito", NON_FIRMATO
            break
        fatto = pubblica(tema, wt, esegui)
        if fatto.returncode == 0:
            esito = "fatto"
            break
        print((fatto.stdout or "")[-2000:], (fatto.stderr or "")[-2000:], file=sys.stderr)
        esito, gia_detto = "land-fallito", True  # session_sync ha già avvisato, con il motivo vero
        if "conflitto" not in (fatto.stdout or "") + (fatto.stderr or ""):
            break  # test o controlli rossi: un nuovo giro non li cambia
    if avvisa and not (gia_detto and esito == "land-fallito"):
        avvisa(esito, file)
    return esito


MESSAGGI = {
    "fatto": "è su {base}. Arriva in main con la promozione. Tu non devi fare nulla.",
    "conflitto": "NON è su {base}: conflitto vero nei file {file}. Lo sistema Claude, tu non devi fare nulla.",
    "rosso": "NON è su {base}: controlli pubblici rossi. Lo sistema Claude, tu non devi fare nulla.",
    "attesa": "NON è ancora su {base}: la copia pubblica è ancora in coda. È solo attesa, tu non devi fare nulla.",
    "land-fallito": ("NON è su {base}: la pubblicazione si è fermata{motivo}. Lo sistema Claude, "
                     "tu non devi fare nulla."),
}


def avviso_mac(tema: str, base: str):
    def _avvisa(esito: str, file: str) -> None:
        motivo = f" ({file})" if file and esito == "land-fallito" else ""
        testo = f"{tema}: " + MESSAGGI.get(esito, esito).format(base=base, file=file or "?", motivo=motivo)
        comando = ["osascript", "-e", "on run argv", "-e",
                   'display notification (item 1 of argv) with title "Casa: land automatico"',
                   "-e", "end run", testo[:200]]
        try:
            notifica_mac.manda(comando, capture_output=True, check=False, timeout=30)
        except (OSError, subprocess.SubprocessError):
            pass
    return _avvisa


def da_un_worktree(qui: Path | None = None, cartella: Path | None = None) -> Path | None:
    """La cartella della casa se il programma è partito da un worktree (work/<tema>), altrimenti None (K30).

    Da lì Python carica i file del lavoro (tools/__init__.py, tools/notifica_mac.py…): un lavoro potrebbe fingere
    controlli e verde. Conta sia da dove è stato caricato il programma, sia la cartella in cui si trova chi lo lancia."""
    qui = Path(qui or _QUI)
    if qui.parent.name == "work":
        return qui.parent.parent
    cartella = Path(cartella or Path.cwd()).resolve()
    return qui if cartella.is_relative_to(qui / "work") else None


class NonSoDove(RuntimeError):
    """git non ha saputo dire se il programma è stato caricato dalla cartella della casa o da un worktree (K39)."""


# Variabili che farebbero rispondere git su un'altra cartella da quella chiesta con -C.
_GIT_ALTROVE = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE")


def worktree_per_git(qui: Path | None = None) -> Path | None:
    """K39: la cartella della casa se il programma è stato caricato da un worktree, ovunque sia; None se no.

    Non guarda i nomi delle cartelle: chiede a git. In un worktree --git-dir (la sua cartella git) e
    --git-common-dir (quella condivisa, della casa) sono diverse; nella cartella principale sono la stessa.
    Se git non risponde alza NonSoDove: meglio fermarsi che partire senza sapere da dove."""
    qui = Path(qui or _QUI)
    env = {k: v for k, v in os.environ.items() if k not in _GIT_ALTROVE}
    try:
        r = subprocess.run(["git", "-C", str(qui), "rev-parse", "--git-dir", "--git-common-dir"],
                           capture_output=True, text=True, env=env, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        raise NonSoDove(str(errore)) from errore
    righe = (r.stdout or "").splitlines()
    if r.returncode != 0 or len(righe) != 2:
        raise NonSoDove((r.stderr or "").strip()[-200:])
    propria, comune = ((qui / riga).resolve() for riga in righe)
    return None if propria == comune else comune.parent


TEMA = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")  # come tema_ok di session_sync.sh: niente barre né «..»


@contextlib.contextmanager
def una_alla_volta(tema: str):
    """K38: il cartello «occupato» per `tema` (runs/land-automatico/<tema>.lock nella cartella della casa).

    Vero se l'ha preso questo avvio, falso se ce l'ha già un altro. È un lucchetto del sistema (flock, c'è sul Mac e
    su Linux): si libera da solo quando il programma finisce, anche se muore, quindi niente da pulire a mano."""
    cartella = RADICE / "runs" / "land-automatico"
    cartella.mkdir(parents=True, exist_ok=True)
    with open(cartella / f"{tema}.lock", "a", encoding="utf-8") as cartello:
        try:
            fcntl.flock(cartello, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(cartello, fcntl.LOCK_UN)


def main(argv: list[str]) -> int:
    casa = da_un_worktree()  # prima difesa (K30): il nome work/ e la cartella di chi lancia
    if casa is None:
        try:
            casa = worktree_per_git()  # K39: lo chiede a git, così vale anche fuori da work/
        except NonSoDove as errore:
            print(f"non so dove mi trovo: git non sa dire se questa è la cartella della casa ({errore}). "
                  "Non parto.", file=sys.stderr)
            return 2
    if casa is not None:
        tema = argv[1] if len(argv) > 1 else "<tema>"
        print(f"lanciami dalla cartella della casa: cd {casa} && python -m tools.land_automatico {tema}",
              file=sys.stderr)
        return 2
    if len(argv) not in (2, 3) or not os.environ.get("TEST_CMD"):
        print(__doc__, file=sys.stderr)
        return 2
    from tools import ferma_tutto  # qui, non in cima: prima del controllo di K30 niente in più
    if fermo := ferma_tutto.motivo():
        print(f"non pubblico niente: {fermo}", file=sys.stderr)
        return 1
    tema, base = argv[1], (argv[2] if len(argv) == 3 else "sviluppo")
    if not TEMA.fullmatch(tema):
        print(f"tema non valido (usa lettere, numeri, - _ .): {tema!r}", file=sys.stderr)
        return 2
    with una_alla_volta(tema) as mio:
        if not mio:
            print(f"c'è già una pubblicazione in corso per {tema}", file=sys.stderr)
            print("attesa")
            return 1
        esito = lavora(tema, base, avvisa=avviso_mac(tema, base))
    print(esito)
    return 0 if esito == "fatto" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
