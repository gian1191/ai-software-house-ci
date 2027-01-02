"""Area di lavoro isolata del Developer_Agent.

Ogni sessione lavora in un `git worktree` dentro ~/Ai-Software-House/runs/<sessione>/,
su un branch suo creato dal ramo base aggiornato: la cartella del progetto dell'utente
non viene mai toccata. Qui vivono anche:

    repo_map / build_code_context   i file e i pezzi di codice che il Developer deve vedere
    parse_edits / apply_edits       le modifiche SEARCH/REPLACE proposte dal modello
    run_tests                       il comando di test del progetto (es. npm test)
    find_secrets                    possibili segreti nelle righe aggiunte dal Developer
    commit_all / changed_files      il commit locale e l'elenco dei file da pubblicare
    serve_directory                 server web locale sul worktree, per provarlo nel simulatore
"""

import ast
import difflib
import errno
import fnmatch
import functools
import importlib.util
import itertools
import json
import logging
import os
import re
import shlex
import subprocess
import sys
import threading
import unicodedata
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Any

from tools import load_guard, modifica_per_ancora, modifica_per_funzione, riscrittura_sicura, sovrascrivibile
from tools import file_nuovo_sessione, ricrea_cartella_lavoro
from tools import ambiente_pulito, cache_controlli, recinto, riferimento_git, scarico_pacchetti
from tools.risposta_file_intero import leggi_file_interi

# Percorsi che un modello non deve mai modificare: CI con i secret, configurazione di
# Sonar e della house, metadati git, e gli attrezzi con cui il suo lavoro viene giudicato
# (abilità, hook, controlli, revisione). Chi deve cambiarli lo fa a mano, dichiarandolo.
# Si aggiungono altri pattern con workflow.protected_paths.
DEFAULT_PROTECTED = [".git/*", ".github/*", "sonar-project.properties", "house-config.json",
                     # B87: con una riga («*.py -diff») questo foglio nasconde il codice ai controlli che leggono il diff.
                     ".gitattributes", "*/.gitattributes",
                     ".claude/*", ".env", ".env.*",
                     "skills/*", "tools/hooks/*", "tools/git-hooks/*", "tools/land_checks.py",
                     "tools/session_sync.sh", "tools/test_mirati*.py", "tools/non_rompere.py",
                     "tools/land_automatico.py", "tools/controlli_pubblici.py", "tools/revisione_*.py",
                     "tools/revisore*.py", "tools/sync_skills_globali.py", "tools/produzione_manifesto.txt",
                     ".sonarcloud.properties",
                     # K17: anche gli attrezzi che fanno rispettare il lucchetto, e la guardia dell'ufficio.
                     "tools/workspace.py", "tools/uscita_protetta.py", "tools/ambiente_pulito.py",
                     "tools/exit_criteria.py", "tools/file_vietati.py", "orchestrator.py",
                     "tests/test_office_ux_nonperdita.py",
                     # G17: l'elenco scritto delle prove di regola tolte per scelta lo decide una persona.
                     "tests/prove_di_regola_tolte.txt",
                     # G29: chi sceglie quali lavori vanno al Revisore e alla pubblicazione, e chi misura le righe nuove.
                     "tools/rami_locali.py", "tools/rami_locali_pubblica.sh", "tools/ramo_base.py",
                     "tools/ramo_in_main.py", "tools/unioni_automatiche.sh", "tools/sonar_copertura.py",
                     # G57b: mette la copia del lucchetto dei rami fuori dai file del progetto (la lancia la casa).
                     "tools/install_git_hooks.sh",
                     # K30: Python li carica prima del land automatico: un lavoro non deve poterli cambiare.
                     "tools/__init__.py", "tools/notifica_mac.py",
                     # G74f: tiene il ricordo dei sì di Titolare ai fogli dei progetti.
                     "tools/project_config.py",
                     # O47: quali modelli possono vedere il codice di un cliente, e quali progetti non lo sono.
                     "tools/modelli_ammessi.json", "tools/modelli_ammessi.py",
                     # O41: il programma che riconosce il sì di Titolare per main, e chi lo installa.
                     "tools/portiere_si*.py", "tests/test_portiere_si*.py",
                     # K95h: da questo esempio nasce il foglio dei progetti che non ne hanno uno.
                     "house-config.example.json",
                     # K98a: da questi nascono le impostazioni di Claude e i controlli dei progetti nuovi, e i lavori del Mac.
                     "templates/progetto_nuovo/*", "tools/*.plist.esempio", "docs/*.plist.esempio",
                     "tools/pulizia_tutta_installa.sh",
                     # K30 (controllore PR 830): in cima al progetto un file col nome di un modulo di Python
                     # (json.py, subprocess.py…) verrebbe caricato al posto di quello vero, prima di ogni controllo.
                     *(modello for nome in sorted(sys.stdlib_module_names)
                       for modello in (f"{nome}.py", f"{nome}.pyc", f"{nome}.so", f"{nome}.*.so", f"{nome}/__init__.*"))]
# G53: i programmi che un guardiano (tools/hooks) o un controllo protetto carica o lancia mentre lavora. Python li
# esegue prima che il guardiano risponda: se si potessero cambiare, il lucchetto sul guardiano non servirebbe.
# L'elenco non si tiene a memoria: tests/test_guardiani_import_protetti.py lo confronta con gli import veri e
# diventa rossa se ne manca uno. Le eccezioni, ognuna con il suo motivo, sono scritte in quella prova.
PROGRAMMI_DEI_GUARDIANI = tuple(f"tools/{nome}.py" for nome in """
    avviso_attesa cache_controlli ci_attesa ci_verde comandi_distruttivi_regola controllo_utf8 copertura_js
    copertura_prove copertura_righe_nuove copertura_shell copia_accesa dati_privati doc_costanti doc_obbligatoria
    doc_prima_della_pr ferma_tutto fila_precedenza fila_scadenze file_nuovo_sessione fix_con_prova giri_da_oracle
    land_senza_rifare
    limite_claude limite_tempo load_guard manca_iphone misura_rotta modifica_per_ancora modifica_per_funzione notifica_cliccabile
    notifica_esito ordine_da_eseguire ordine_nomi_file ordine_semplice pacchetti_difetti percorsi
    percorsi_ordini percorso_sicuro pr_aperte pr_solo_vuoti promozione_avviso promozione_ci
    promozione_elenco promozione_passi promozione_pubblica promozione_verifica promuovi prove_di_regola
    prove_senza_suite pubblico_giro pubblico_scanner push_unico qa_verdetto rami_protetti ramo_cervello
    recinto revisioni_web ricrea_cartella_lavoro riferimento_git riscrittura_sicura risposta_file_intero
    safe_shell scarico_pacchetti sistema sonar_dopo_land sonar_duplicazione sonar_gate_condizioni sonar_main
    sonar_segnalazioni sovrascrivibile
    spazio_disco stima_coda telegram_notifica telegram_testi tetto_pr titoli_pubblici unione_giudizio usi_simboli
    verde_pubblico_prova
""".split())
# Un guardiano mette la cima del progetto fra i posti dove Python cerca: lì un file con uno di questi nomi
# verrebbe caricato al posto di quello vero (che sta in tools/hooks o fra i pacchetti installati).
NOMI_RISERVATI_IN_CIMA = ("certifi", "comune", "copertura_mutazioni", "copertura_notte", "copertura_nuovi", "copertura_shell",
                          "copertura_totale", "coverage", "cryptography", "documentazione", "dotenv", "js", "jwt", "lucchetto_fuori",
                          "pyodide", "requests", "tetto_pr_aperte", "workers")
DEFAULT_PROTECTED += [*PROGRAMMI_DEI_GUARDIANI, *(f"{nome}.py" for nome in NOMI_RISERVATI_IN_CIMA)]
# Accanto a «x.py» Python preferisce «x/__init__.py» o la libreria «x.so»: per ogni programma protetto lo sono anche loro.
DEFAULT_PROTECTED += [modello.removesuffix(".py") + finale for modello in DEFAULT_PROTECTED
                      if modello.endswith(".py") and modello.removesuffix(".py") not in sys.stdlib_module_names
                      for finale in (".pyc", ".so", ".*.so", "/__init__.*")]
# Nessuna eccezione (7/12/2026, ordine K01): prima ci.yml e sonar-project.properties si
# potevano scrivere, così un aiutante poteva cambiare le regole con cui viene giudicato.
ECCEZIONI_PROTETTI: frozenset[str] = frozenset()

log = logging.getLogger(__name__)


class WorkspaceError(RuntimeError):
    """Errore di git o del file system, non del codice scritto dal modello."""


class GitTroppoLungo(WorkspaceError, OSError):
    """Il computer non fa partire git perché il comando è troppo lungo. È anche un OSError: chi sa già che cosa fare
    quando git non parte fa la stessa cosa."""


# B86: la casa lancia git da sé, fuori dal recinto, sulle cartelle dove hanno scritto i modelli. Git, mentre
# legge una cartella, può eseguire programmi scritti nella sua configurazione (fsmonitor, ganci, pager).
# Perciò ogni git della casa parte senza ganci, senza la configurazione dell'utente e senza le chiavi della casa.
OPZIONI_GIT_SICURE = ("-c", "core.fsmonitor=", "-c", f"core.hooksPath={os.devnull}", "-c", "core.pager=cat",
                      "-c", f"core.attributesFile={os.devnull}",  # B87: nemmeno il foglio personale degli attributi
                      # Un deposito nascosto finito lo stesso nell'indice: «status» e «diff» non ci entrano, così
                      # non eseguono niente di quello che ha nella sua configurazione (filtri compresi).
                      "-c", "diff.ignoreSubmodules=all",
                      # G74h: nemmeno scaricando o cambiando ramo git entra nei depositi delle sottocartelle.
                      "-c", "submodule.recurse=false")
# G74h: le sole strade per arrivare a un altro deposito. Un indirizzo «nome::…» farebbe partire un programma.
STRADE_DI_GIT = "file:git:http:https:ssh"
# Le sole variabili che servono a git: dove sono i programmi, la lingua, la cartella provvisoria, chi firma.
VOCI_PER_GIT = ("PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "LC_MESSAGES", "TMPDIR", "TZ", "USER", "LOGNAME",
                "GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_AUTHOR_DATE",
                "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "GIT_COMMITTER_DATE")
# Questi parlano con GitHub: senza la configurazione dell'utente non troverebbero le credenziali.
COMANDI_GIT_DI_RETE = frozenset({"fetch", "pull", "push", "ls-remote", "clone"})
# Questi salvano: prima si guarda che nel lavoro non ci sia un «.git» nascosto.
COMANDI_GIT_CHE_SALVANO = frozenset({"add", "commit"})
# Questi scrivono i file del progetto e poi salvano, tutto nello stesso git. Alla fine git farebbe le sue pulizie, e lì
# rilegge la configurazione: un foglio appena arrivato con l'unione la casa non l'ha ancora letto. Senza pulizie non
# parte niente; le fa il git dopo, quando i nomi del foglio nuovo sono già coperti.
COMANDI_GIT_CHE_UNISCONO = frozenset({"merge", "pull", "rebase", "cherry-pick", "revert", "am"})
SENZA_PULIZIE = ("-c", "maintenance.auto=false")
# Questi scrivono i file uno alla volta, o un salvataggio alla volta. In un deposito scaricato a metà git va a prendere i pezzi
# che mancano mentre scrive, con un altro git che rilegge la configurazione: anche qui un foglio appena arrivato la casa non
# l'ha letto. Solo se il progetto richiama altri fogli, questi restano senza rete. Chi cambia ramo («switch», «worktree add»)
# o unisce una volta sola prende tutti i pezzi prima di scrivere, e poi non rilegge niente.
COMANDI_GIT_CHE_SCRIVONO_A_PEZZI = frozenset({"checkout", "restore", "rebase", "cherry-pick", "revert", "am"})
# Questi, per mostrare le differenze, possono far partire un programma scelto dal progetto: si chiede di non farlo.
COMANDI_GIT_CHE_MOSTRANO = frozenset({"diff", "log", "show"})
# E questi entrerebbero nei depositi delle sottocartelle, se il progetto lo chiede per uno di loro («submodule.<nome>.ignore»
# vince su diff.ignoreSubmodules). Solo l'opzione scritta nel comando vince su tutto. «status» dice ancora se un
# sottomodulo è andato avanti: per saperlo non ci entra.
SENZA_SOTTODEPOSITI = {**dict.fromkeys(COMANDI_GIT_CHE_MOSTRANO, "all"), "status": "dirty"}
# G74h: un progetto può scrivere nella sua configurazione dei programmi, con nomi scelti da lui: non basta un elenco fisso
# di opzioni. Prima di ogni git si leggono i nomi delle voci del progetto, e quelle di questo elenco si coprono con un valore
# che non fa partire niente: come se il progetto non le avesse scritte. Le voci del computer di Titolare restano.
# Prima di aggiungere una voce: con quel valore git fa quello che farebbe senza? E il nome scelto dal progetto può essere vuoto.
UNISCI_COME_SEMPRE = "git merge-file --marker-size=%L %A %O %B"  # l'unione normale di git, con i segni dei conflitti
VOCI_SPENTE = tuple((re.compile(nome, re.DOTALL), valori) for nome, valori in (
    (r"(hook\..*)\.(command|event)", {r"\1.enabled": "false"}),
    # Senza il suo filtro un file verrebbe salvato in un altro modo (per esempio in chiaro): con «required» git si ferma.
    (r"(filter\..*)\.(clean|smudge|process)", {r"\1.clean": "", r"\1.smudge": "", r"\1.process": "", r"\1.required": "true"}),
    (r"merge\..*\.driver", {r"\g<0>": UNISCI_COME_SEMPRE}),
    (r"core\.sshcommand", {r"\g<0>": "ssh"}),
    (r"core\.askpass", {r"\g<0>": ""}),
    (r"(core|sequence)\.editor", {r"\g<0>": ":"}),
    (r"core\.alternaterefscommand", {r"\g<0>": ":"}),
    (r"gpg\.(openpgp\.)?program", {r"\g<0>": "gpg"}),
    (r"gpg\.x509\.program", {r"\g<0>": "gpgsm"}),
    (r"gpg\.ssh\.program", {r"\g<0>": "ssh-keygen"}),
    (r"gpg\.ssh\.defaultkeycommand", {r"\g<0>": "false"}),
    (r"gc\.(recentobjectshook|repackfilterto)", {"gc.auto": "0", "maintenance.auto": "false"}),
))
PROGRAMMA_LONTANO = re.compile(r"remote\..*\.(uploadpack|receivepack)", re.DOTALL)
DEL_PROGETTO = ("local", "worktree")  # da dove viene una voce, detto da git: il deposito, o una sua cartella di lavoro
MASSIMO_FOGLI = 100  # fogli di configurazione richiamati uno dall'altro: di più, li ha scritti qualcuno per confondere
RICHIAMO = re.compile(r"include(if\..*)?\.path", re.DOTALL)  # un foglio che ne richiama un altro
TROPPO_LUNGO = ("git non parte: il comando è troppo lungo per questo computer. Succede se la configurazione di git del progetto ha "
                "moltissime voci, o un nome lunghissimo, che la casa deve coprire: toglile dal «.git/config» del progetto. "
                "Oppure i file sono troppi in una volta sola")
FILTRO_FERMO = re.compile(r"(clean|smudge) filter '?.*'? failed")  # la frase di git
FILTRO_SPENTO = (". Questo progetto fa passare i suoi file da un programma scritto nella sua configurazione, e la casa quel programma "
                 "non lo fa partire. Se sono i file grandi di git (git-lfs): «git lfs install», poi togli le voci «filter» dal "
                 "«.git/config» del progetto. Negli altri casi (per esempio i file cifrati) su questo progetto la casa non può lavorare")
CHI_SA_LE_CHIAVI = re.compile(r"credential\.(.*\.)?helper", re.DOTALL)  # tante voci: una vuota le toglie tutte


def _posto_del_comando(args: tuple[str, ...]) -> int:
    """Dove sta il comando git vero (diff, commit…), saltate le opzioni «-c chiave=valore» messe davanti."""
    salta = False
    for posto, voce in enumerate(args):
        if salta:
            salta = False
        elif voce == "-c":
            salta = True
        elif not voce.startswith("-"):
            return posto
    return len(args)


def _sottocomando(args: tuple[str, ...]) -> str:
    return "".join(args[(posto := _posto_del_comando(args)):posto + 1])


def git_sicuro(*args: str) -> tuple[list[str], dict[str, str]]:
    """Comando e ambiente con cui la casa lancia git: l'unico punto dove si decide come (B86)."""
    if _sottocomando(args) in COMANDI_GIT_DI_RETE:
        ambiente = dict(os.environ)
    else:
        ambiente = {nome: os.environ[nome] for nome in VOCI_PER_GIT if nome in os.environ}
        ambiente.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    ambiente["GIT_TERMINAL_PROMPT"] = "0"
    ambiente["GIT_ALLOW_PROTOCOL"] = os.environ.get("GIT_ALLOW_PROTOCOL", STRADE_DI_GIT)
    comando = _sottocomando(args)
    if comando in SENZA_SOTTODEPOSITI:
        dopo = _posto_del_comando(args) + 1
        niente = ("--no-ext-diff", "--no-textconv") if comando in COMANDI_GIT_CHE_MOSTRANO else ()
        args = (*args[:dopo], f"--ignore-submodules={SENZA_SOTTODEPOSITI[comando]}", *niente, *args[dopo:])
    senza_pulizie = SENZA_PULIZIE if comando in COMANDI_GIT_CHE_UNISCONO else ()
    return ["git", *OPZIONI_GIT_SICURE, *senza_pulizie, *args], ambiente


ChiediAGit = Callable[[list[str]], subprocess.CompletedProcess]  # una domanda a git, con cartella, ambiente e tempo già scelti


def _voci_di_git(chiedi: ChiediAGit, *domanda: str) -> list[list[str]] | subprocess.CompletedProcess:
    """Le voci che git risponde a «config --list», ognuna come [da dove viene, nome, valore]; la risposta di git se dice di no."""
    comando, _ = git_sicuro("config", *domanda, "-z", "--show-scope", "--list")
    risposta = chiedi(comando)
    if risposta.returncode:
        return risposta
    pezzi = os.fsdecode(risposta.stdout).split("\0")
    return [[da_dove, *voce.partition("\n")[::2]] for da_dove, voce in zip(pezzi[::2], pezzi[1::2], strict=False)]


def _nomi_nel_foglio(chiedi: ChiediAGit, file: str, visti: set[str]) -> set[str]:
    """I nomi scritti in un foglio di configurazione e in tutti quelli che richiama, anche solo a certe condizioni."""
    if file in visti:
        return set()
    if len(visti) >= MASSIMO_FOGLI:
        raise WorkspaceError(f"la configurazione di git del progetto richiama più di {MASSIMO_FOGLI} fogli: la casa non li segue tutti")
    visti.add(file)
    voci = _voci_di_git(chiedi, "-f", file, "--no-includes")
    if isinstance(voci, subprocess.CompletedProcess):
        return set()  # git non lo sa leggere: se gli servisse si fermerebbe
    nomi = {nome for _, nome, _ in voci}
    for nome in sorted(filter(RICHIAMO.fullmatch, nomi)):
        # Dove porta lo dice git («~», «%(prefix)»…). E il percorso non si accorcia: «l/..» può portare altrove, se «l» è un collegamento.
        comando, _ = git_sicuro("config", "-f", file, "--no-includes", "-z", "--type=path", "--get-all", nome)
        sciolti = os.fsdecode(chiedi(comando).stdout).split("\0")[:-1]
        # Anche com'è scritto: un richiamo non conosce tutti i modi che conosce «--type=path» («:(optional)…», git nuovo).
        for altro in dict.fromkeys([*sciolti, *(valore for _, uno, valore in voci if uno == nome)]):
            nomi |= _nomi_nel_foglio(chiedi, os.path.join(os.path.dirname(file), altro), visti)
    return nomi


def _nomi_del_progetto(chiedi: ChiediAGit, voci: list[list[str]]) -> set[str]:
    """I nomi di tutte le voci scritte nella configurazione di questo progetto."""
    nomi = {nome for da_dove, nome, _ in voci if da_dove in DEL_PROGETTO}
    if any(nome.startswith("includeif.") or nome == "extensions.worktreeconfig" for nome in nomi):
        # Un foglio richiamato «solo se…», o quello di un'altra cartella di lavoro dello stesso deposito, adesso può non
        # valere, e valere per il git che questo git lancia un attimo dopo in un'altra cartella: si leggono tutti.
        comando, _ = git_sicuro("rev-parse", "--path-format=absolute", "--git-common-dir")
        comune = Path(os.fsdecode(chiedi(comando).stdout).rstrip("\n"))
        visti: set[str] = set()
        delle_cartelle = (comune / "config.worktree", *comune.glob("worktrees/*/config.worktree"))
        for foglio in delle_cartelle:
            # «git worktree add» copia questo foglio nella cartella nuova: lì un percorso relativo porta in un altro posto.
            fogli = _voci_di_git(chiedi, "-f", str(foglio), "--no-includes")
            if isinstance(fogli, list) and any(RICHIAMO.fullmatch(nome) and not valore.startswith(("/", "~", "%(prefix)/"))
                                               for _, nome, valore in fogli):
                raise WorkspaceError("il foglio «config.worktree» del progetto ne richiama un altro con un percorso che non è "
                                     "intero: in una cartella nuova porterebbe altrove. Scrivi il percorso intero, o togli il richiamo")
        for foglio in (comune / "config", *delle_cartelle):
            nomi |= _nomi_nel_foglio(chiedi, str(foglio), visti)
    return nomi


def _coperture(del_progetto: set[str], del_computer: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Le voci da aggiungere perché quelle del progetto non facciano partire niente; quelle del computer tornano a valere."""
    valori_del_computer = dict(del_computer)  # se una voce c'è più volte vale l'ultima, come per git
    coperte = []
    for nome, (modello, valori) in itertools.product(sorted(del_progetto), VOCI_SPENTE):
        if trovato := modello.fullmatch(nome):
            chiavi = {trovato.expand(chiave): valore for chiave, valore in valori.items()}
            coperte += [(chiave, valori_del_computer.get(chiave, valore)) for chiave, valore in chiavi.items()]
    if any(map(CHI_SA_LE_CHIAVI.fullmatch, del_progetto)):
        coperte += [("credential.helper", ""), *(voce for voce in del_computer if CHI_SA_LE_CHIAVI.fullmatch(voce[0]))]
    return coperte


def _spegni_i_programmi(cwd: Path, ambiente: dict[str, str], comando: str,
                        tempo: float | None) -> subprocess.CompletedProcess | None:
    """Aggiunge all'ambiente di git quello che copre le voci del progetto che sono programmi (VOCI_SPENTE).

    Dall'ambiente e non con «-c»: così un nome può contenere «=», e la difesa arriva anche ai git che git lancia da solo.
    Se git non sa dire le voci ritorna la sua risposta: chi chiama si ferma lì, senza lanciare niente alla cieca.
    tempo: i secondi che chi chiama è disposto ad aspettare valgono anche per queste domande."""
    chiedi = functools.partial(subprocess.run, cwd=cwd, capture_output=True, env=ambiente, timeout=tempo)
    voci = _voci_di_git(chiedi)
    if isinstance(voci, subprocess.CompletedProcess):
        return voci
    try:
        del_progetto = _nomi_del_progetto(chiedi, voci)
    except WorkspaceError as no:
        return subprocess.CompletedProcess([], 128, b"", str(no).encode())
    coperte = _coperture(del_progetto, [(nome, valore) for da_dove, nome, valore in voci if da_dove not in DEL_PROGETTO])
    # Per queste due git tiene la prima voce che legge, non l'ultima: non si coprono con un'altra voce.
    if "core.gitproxy" in del_progetto:
        ambiente["GIT_PROXY_COMMAND"] = ""
    richiama = comando in COMANDI_GIT_CHE_SCRIVONO_A_PEZZI and any(map(RICHIAMO.fullmatch, del_progetto))
    if richiama or any(map(PROGRAMMA_LONTANO.fullmatch, del_progetto)):  # GitHub non la usa mai: si resta senza rete, e git lo dice
        ambiente["GIT_ALLOW_PROTOCOL"] = "nessuna"
    prima = int(ambiente.get("GIT_CONFIG_COUNT") or 0)
    for posto, (nome, valore) in enumerate(coperte, prima):
        ambiente.update({f"GIT_CONFIG_KEY_{posto}": nome, f"GIT_CONFIG_VALUE_{posto}": valore})
    ambiente["GIT_CONFIG_COUNT"] = str(prima + len(coperte))
    return None


def lancia_git(cwd: Path, *args: str, voci: dict[str, str] | None = None, **opzioni: Any) -> subprocess.CompletedProcess:
    """Lancia git come dice git_sicuro e ne cattura l'uscita (in byte; testo con text=True).

    voci: variabili da aggiungere per questa sola chiamata (per esempio GIT_INDEX_FILE, un indice provvisorio).
    G38: è la strada di tutti gli attrezzi che guardano un lavoro (tests/test_git_sicuro_regola.py).
    """
    comando, ambiente = git_sicuro(*args)
    ambiente.update(voci or {})
    try:
        if no := _spegni_i_programmi(cwd, ambiente, _sottocomando(args), opzioni.get("timeout")):
            testo = opzioni.get("text") or opzioni.get("encoding") or opzioni.get("errors")
            return subprocess.CompletedProcess(comando, no.returncode, *(
                uscita.decode("utf-8", "replace") if testo else uscita for uscita in (no.stdout, no.stderr)))
        return subprocess.run(comando, cwd=cwd, capture_output=True, env=ambiente, **opzioni)
    except OSError as errore:
        if errore.errno == errno.E2BIG:
            raise GitTroppoLungo(TROPPO_LUNGO) from errore
        raise


def git_annidati(worktree: Path) -> list[str]:
    """Le cartelle, i file e i link di nome «.git» dentro il lavoro, escluso quello vero in cima.

    Il confronto ignora le maiuscole: sul Mac «.GIT» e «.git» sono lo stesso nome.
    """
    trovati: list[str] = []
    for giro, (cartella, sotto, file) in enumerate(os.walk(worktree)):
        nascosti = [nome for nome in (*sotto, *file) if nome.lower() == ".git"]
        if giro:
            trovati += [os.path.relpath(os.path.join(cartella, nome), worktree) for nome in nascosti]
        sotto[:] = [nome for nome in sotto if nome not in nascosti]
    return sorted(trovati)


def ferma_git_annidati(worktree: Path) -> None:
    """WorkspaceError se nel lavoro c'è un «.git» nascosto: git, entrandoci, eseguirebbe quello che c'è scritto."""
    trovati = git_annidati(worktree)
    if trovati:
        raise WorkspaceError("nella cartella di lavoro c'è un «.git» nascosto (" + ", ".join(trovati[:5]) + "): git "
                             "ne eseguirebbe la configurazione fuori dal recinto. Il lavoro non viene salvato: "
                             "quel «.git» va tolto prima di continuare")


# Così l'indice di git segna una cartella che è un deposito a sé, e non un insieme di file.
MODO_DEPOSITO = b"160000 "


def _depositi(worktree: Path, *elenco: str) -> set[str]:
    """Le cartelle segnate come deposito a sé in un elenco di git (indice o salvataggio), chiesto con -z."""
    return _nomi_dei_depositi(lancia_git(worktree, *elenco).stdout)


def _nomi_dei_depositi(elenco: bytes) -> set[str]:
    return {voce.partition(b"\t")[2].decode("utf-8", "surrogateescape") for voce in elenco.split(b"\0")
            if voce.startswith(MODO_DEPOSITO)}


def tutto_salvato(worktree: Path) -> bool:
    """Vero se in questa cartella non c'è niente da salvare; se git non sa rispondere è falso.

    «status» con le difese non entra nei depositi delle sottocartelle, quindi non dice se lì dentro è rimasto un lavoro non
    salvato. Chi poi toglie la cartella deve saperlo: si chiede a ognuno di loro, da solo e con le stesse difese."""
    try:
        # «--untracked-files» scritto qui: se no il progetto può chiedere a git di non dire dei file nuovi.
        stato = lancia_git(worktree, "status", "--porcelain", "--untracked-files=normal")
        if stato.returncode or stato.stdout.strip():
            return False
        conosciuti = lancia_git(worktree, "ls-files", "-s", "-z")
        depositi = _nomi_dei_depositi(conosciuti.stdout)
        # «./»: il «.git» di questa sottocartella è rotto, e git sta rispondendo per il deposito di sopra. Non è un sì.
        return conosciuti.returncode == 0 and "./" not in depositi and all(
            tutto_salvato(worktree / nome) for nome in depositi if os.path.lexists(worktree / nome / ".git"))
    except OSError:
        return False


def depositi_nuovi(worktree: Path) -> list[str]:
    """I depositi a sé che stanno per essere salvati e che il progetto non aveva (né qui né nella base che si unisce)."""
    noti = (_depositi(worktree, "ls-tree", "-r", "-z", "HEAD")
            | _depositi(worktree, "ls-tree", "-r", "-z", "MERGE_HEAD"))
    return sorted(_depositi(worktree, "ls-files", "-s", "-z") - noti)


def ferma_depositi_nuovi(worktree: Path) -> None:
    """WorkspaceError se nell'indice è entrato un deposito nuovo: lo toglie dall'indice e non lascia salvare.

    Fra il controllo sul «.git» nascosto e «git add» passa un attimo: un programma lasciato acceso può
    far comparire la cartella proprio lì. Qui si guarda quello che git sta davvero per salvare.
    """
    nuovi = depositi_nuovi(worktree)
    if nuovi:
        lancia_git(worktree, "update-index", "--force-remove", "--", *nuovi)
        raise WorkspaceError("fra i file da salvare è comparso un deposito git nascosto (" + ", ".join(nuovi[:5])
                             + "): il lavoro non viene salvato. Quella cartella va tolta prima di continuare")


# B87: un foglio .gitattributes («*.py -diff») o un byte zero fanno dire a git «Binary files … differ» al posto
# delle righe. Per un'immagine va bene; per un file di testo vuol dire che i controlli non vedono niente.
BINARIO_INIZIO, BINARIO_FINE = "Binary files ", " differ"
# G39: si legge come testo tutto, anche i file senza estensione, tranne questi, che sono davvero binari.
# Un disegno .svg è testo, e non c'è.
ESTENSIONI_BINARIE = (
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".heic", ".ico", ".icns", ".bmp", ".tif", ".tiff",  # immagini
    ".woff", ".woff2", ".ttf", ".otf", ".eot",  # caratteri di stampa
    ".zip", ".gz", ".tgz", ".bz2", ".xz", ".7z", ".rar", ".tar", ".whl", ".jar", ".docx", ".xlsx", ".pptx",  # archivi
    ".mp3", ".m4a", ".wav", ".ogg", ".mp4", ".mov", ".webm",  # suoni e filmati
    ".pdf", ".pyc", ".so", ".dylib", ".dll", ".exe", ".wasm")  # documenti chiusi e programmi già tradotti
# G39b: .psd, .npy, .bin e .sqlite non sono in elenco per scelta. Chi è in elenco non viene più letto da chi cerca le
# chiavi, e lì dentro una chiave può stare scritta in chiaro. Se sono troppo grandi il messaggio dice cosa fare.
MASSIMO_COME_TESTO = 5_000_000  # byte: un file più grande non si legge, e i controlli lo dicono (rosso)
# G39b: file di dati che al collaudatore si raccontano in una riga sola: il loro contenuto è illeggibile.
# Serve solo per il testo da rileggere: chi cerca le chiavi li legge lo stesso.
ESTENSIONI_DATI = (".db", ".db3", ".sqlite", ".sqlite3", ".dat", ".bin", ".npy", ".psd", ".ds_store", ".coverage")
DATI_POCHI = 1000  # caratteri di diff: fin qui un file di dati si mostra com'è, non dà fastidio
FILE_TOLTO = "deleted file mode "
ESEGUIBILE_RE = re.compile(r"(?m)^(?:new file mode|new mode|index \S+) 100755$")  # nel diff: il file si può eseguire
INDICE_RE = re.compile(r"(?m)^index [0-9a-f]+\.\.([0-9a-f]+)")  # nel diff di un file: com'era e com'è il contenuto


def _nome_dal_titolo(titolo: str) -> str | None:
    """Il nome del file dalla riga «diff --git a/x b/x»; None se i due nomi sono diversi (un file rinominato).

    I due nomi sono uguali, quindi le due metà della riga sono lunghe uguali: funziona con qualunque nome."""
    nomi = titolo.removeprefix("diff --git ")
    meta = len(nomi) // 2
    primo, secondo = nomi[:meta], nomi[meta + 1:]
    return _nome_in_patch(secondo) if primo and primo.replace("a/", "b/", 1) == secondo else None


def _file_nascosto(nomi: str, titolo: str, tolto: bool) -> tuple[str, bool] | None:
    """Il file di una riga «Binary files a/x and b/x differ» (nomi: la parte in mezzo) e se quel nome è sicuro.

    None se è davvero binario. G39b: se un nome contiene « and » non si capisce dove finisce il primo e comincia il
    secondo: si potrebbe leggere un altro file al posto di quello vero. In quel caso il nome non è sicuro, le righe
    non si cercano e il controllo resta rosso."""
    vecchio, _, nuovo = nomi.rpartition(" and ")
    nome = _nome_in_patch(vecchio if nuovo == "/dev/null" else nuovo)
    # Un file può chiamarsi «x.png and /dev/null»: sembra un'immagine tolta. Vale solo se git dice che è tolta.
    if nome.lower().endswith(ESTENSIONI_BINARIE) and (tolto or nuovo != "/dev/null"):
        return None
    if nomi.count(" and ") == 1:
        return nome, True
    vero = _nome_dal_titolo(titolo)
    # In una rinomina i due nomi sono diversi e il titolo può ingannare: è certo solo il nome di un file tolto.
    return vero or nomi, tolto and nome == vero


def _file_nascosti(diff: str) -> list[tuple[str, bool]]:
    """Come codice_nascosto, ma per ogni file dice anche se il nome è sicuro (vedi _file_nascosto)."""
    nascosti: dict[str, bool] = {}
    tolto, titolo = False, ""
    for riga in diff.split("\n"):
        riga = riga.removesuffix("\r")  # a capo di Windows
        if riga.startswith("diff --git "):
            tolto, titolo = False, riga
        elif riga.startswith(FILE_TOLTO):
            tolto = True
        elif riga.startswith("rename to "):
            titolo = ""  # due nomi diversi: dal titolo non se ne ricava uno, si mostra la riga di git com'è
        elif riga.startswith(BINARIO_INIZIO) and riga.endswith(BINARIO_FINE):
            trovato = _file_nascosto(riga[len(BINARIO_INIZIO):-len(BINARIO_FINE)], titolo, tolto)
            if trovato:
                nascosti.setdefault(*trovato)
    return list(nascosti.items())


def codice_nascosto(diff: str) -> list[str]:
    """I file di testo che in un diff compaiono solo come «Binary files … differ», senza le loro righe.

    G39: di testo è ogni file che non ha una delle ESTENSIONI_BINARIE.

    K84 bis: le righe finiscono solo con «\\n», come per git. Con splitlines() un carattere invisibile dentro una
    riga del file («\\x0c», «\\r», «\\x85»…) poteva far nascere un finto «Binary files» con il nome di un altro
    file, e _diff_leggibile metteva al posto del file cattivo il diff dell'altro: il file cattivo spariva.
    """
    return [nome for nome, _ in _file_nascosti(diff)]


def _cosa_fare(sicuro: bool) -> str:
    """Per un file di cui non si vedono le righe: il motivo probabile e che cosa fare, in parole semplici."""
    if sicuro:
        return (f"se supera {MASSIMO_COME_TESTO} byte, toglilo dal lavoro: un file così grande lo aggiunge a mano una "
                "persona; se è piccolo, guarda .gitattributes")
    return "nel nome c'è « and », la parola con cui git separa due nomi: rinomina il file senza quella parola"


def _righe_come_testo(cwd: Path, args: tuple[str, ...], nome: str) -> str | None:
    """Lo stesso diff, per un file solo e letto come testo (--text); None se git non lo dà."""
    prima = args[:args.index("--")] if "--" in args else args
    res = lancia_git(cwd, *prima, "--text", "--", f":(top,literal){nome}")
    testo = res.stdout.decode("utf-8", "replace")
    return testo if res.returncode == 0 and testo.startswith("diff --git ") else None


def _troppo_grande(cwd: Path, pezzo: str) -> bool:
    """Vero se il contenuto nuovo del file (la riga «index» del suo diff) supera MASSIMO_COME_TESTO.

    Un file tolto non ha contenuto nuovo, e di uno non ancora salvato git non sa la grandezza: quelli si leggono.
    """
    indice = INDICE_RE.search(pezzo)
    misura = lancia_git(cwd, "cat-file", "-s", indice[1], text=True).stdout.strip() if indice else ""
    return int(misura or 0) > MASSIMO_COME_TESTO


def _diff_leggibile(cwd: Path, args: tuple[str, ...], diff: str) -> str:
    """Il diff con le righe vere dei file di testo che git aveva nascosto; gli altri file restano come sono.

    Se un file è troppo grande, o se per un file le righe non si riescono ad avere, la riga «Binary files» resta: chi legge il diff
    (find_secrets, review_diff) la riconosce e fallisce.
    """
    pezzi = re.split(r"(?m)^(?=diff --git )", diff)
    for posto, pezzo in enumerate(pezzi):
        nascosti = _file_nascosti(pezzo)
        if len(nascosti) == 1 and nascosti[0][1] and not _troppo_grande(cwd, pezzo):
            pezzi[posto] = _righe_come_testo(cwd, args, nascosti[0][0]) or pezzo
    return "".join(pezzi)


def _diff_con_a_capo_veri(cwd: Path, args: tuple[str, ...], input: str | None) -> subprocess.CompletedProcess:
    """Il diff letto come lo scrive git: una riga finisce solo con «\\n» (o «\\r\\n», che diventa «\\n» come prima).

    K84: letto con text=True, Python trasforma ogni «\\r» da solo in un a capo: una riga del file
    diventerebbe due righe del diff, e chi conta le righe dei pezzi (find_secrets) perderebbe il conto.
    """
    res = lancia_git(cwd, *args, input=None if input is None else input.encode("utf-8"))
    res.stdout = res.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    res.stderr = res.stderr.decode("utf-8", "replace")
    return res


def _ferma_unione_con_un_git_comparso(worktree: Path) -> None:
    """Dopo un'unione: se mentre git lavorava è comparso un «.git» nascosto, annulla l'unione e si ferma.

    Come per «add», fra il controllo di prima e il comando passa un attimo. Git non mette mai un «.git» in una
    sottocartella: se adesso c'è, l'ha messo qualcun altro. Annullare si può: per farlo git non ci entra."""
    try:
        ferma_git_annidati(worktree)
    except WorkspaceError:
        lancia_git(worktree, "merge", "--abort")
        raise


def git(cwd: Path, *args: str, check: bool = True, input: str | None = None) -> str:
    comando = _sottocomando(args)
    unisce = comando == "merge" and "--abort" not in args
    if comando in COMANDI_GIT_CHE_SALVANO or unisce:  # unendo, git ci entra come con «add»
        ferma_git_annidati(cwd)
    if comando == "commit":
        ferma_depositi_nuovi(cwd)
    if comando == "diff":
        res = _diff_con_a_capo_veri(cwd, args, input)
    else:
        res = lancia_git(cwd, *args, text=True, input=input)
    if comando == "add":
        ferma_depositi_nuovi(cwd)  # appena entrato nell'indice: fuori subito, prima che un altro git lo guardi
    if unisce:
        _ferma_unione_con_un_git_comparso(cwd)
    if check and res.returncode != 0:
        motivo = res.stderr.strip() or res.stdout.strip()
        raise WorkspaceError(f"git {' '.join(args[:3])}: {motivo}{FILTRO_SPENTO if FILTRO_FERMO.search(motivo) else ''}")
    return _diff_leggibile(cwd, args, res.stdout) if comando == "diff" else res.stdout


def local_git_branch(project_path: Path) -> str | None:
    res = lancia_git(project_path, "rev-parse", "--abbrev-ref", "HEAD", text=True)
    ramo = res.stdout.strip() if res.returncode == 0 else ""
    if ramo == "cartella-condivisa":  # la cartella condivisa segue main con un nome suo (tools/session_sync.sh)
        return "main"
    return ramo if ramo and ramo != "HEAD" else None


# --- Worktree ---------------------------------------------------------------------------

def prepare_worktree(project_path: Path, worktree: Path, branch: str, base_branch: str | None) -> dict:
    """Crea (o riusa) il worktree della sessione sul ramo base appena scaricato da origin.

    Restituisce il ramo base usato e lo sha di partenza, che è anche quello da cui nasce
    il branch su GitHub: così i commit locali e quelli remoti hanno lo stesso genitore.
    """
    base_branch = base_branch or local_git_branch(project_path) or "main"
    if (worktree / ".git").exists() and not ricrea_cartella_lavoro.sana(worktree, branch, lancia_git):
        # Il file .git c'è ma la cartella è rotta o sul ramo di un'altra sessione: la si mette da parte e si ricrea.
        ricrea_cartella_lavoro.ricrea(project_path, worktree, branch, lancia_git)
    if (worktree / ".git").exists():
        # Sessione ripresa dopo un'interruzione: il worktree c'è già.
        base = git(worktree, "rev-parse", "--verify", "--quiet", f"origin/{base_branch}", check=False).strip()
        base_sha = git(worktree, "merge-base", "HEAD", base or base_branch).strip()
        return {"base": base_branch, "base_sha": base_sha, "reused": True}

    base_ref = base_branch
    has_origin = lancia_git(project_path, "remote", "get-url", "origin").returncode == 0
    if has_origin:
        fetched = lancia_git(project_path, "fetch", "--quiet", "origin", base_branch, text=True)
        if fetched.returncode == 0:
            base_ref = f"origin/{base_branch}"
    base_sha = git(project_path, "rev-parse", f"{base_ref}^{{commit}}").strip()
    worktree.parent.mkdir(parents=True, exist_ok=True)
    git(project_path, "worktree", "add", "--quiet", "-B", branch, str(worktree), base_sha)
    return {"base": base_branch, "base_sha": base_sha, "reused": False}


def remove_worktree(project_path: Path, worktree: Path, forza: bool = False) -> str:
    """Toglie la cartella di lavoro. Senza forza git rifiuta se ci sono file non salvati.

    Ritorna "" se l'ha tolta, altrimenti il motivo del rifiuto (la cartella resta).
    """
    res = lancia_git(project_path, "worktree", "remove", *(["--force"] if forza else []), str(worktree), text=True)
    if res.returncode == 0:
        return ""
    return f"git worktree remove non riuscito: {(res.stderr or res.stdout).strip()}"


def sha_su_github(project_path: Path, ramo: str) -> str | None:
    """Il commit del ramo su GitHub adesso, non il ricordo locale origin/<ramo>.

    "" se lì il ramo non c'è (più); None se GitHub non risponde.
    """
    try:
        res = lancia_git(project_path, "ls-remote", "origin", f"refs/heads/{ramo}", text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if res.returncode != 0:
        return None
    return res.stdout.split("\t", 1)[0].strip()


def file_non_salvati(worktree: Path) -> list[str] | None:
    """I file nuovi o cambiati e non ancora salvati in un commit (gli ignorati no); None se git non risponde."""
    try:
        res = lancia_git(worktree, "status", "--porcelain", "--untracked-files=all", text=True)
    except OSError:
        return None
    if res.returncode != 0:
        return None
    return [riga[3:] for riga in res.stdout.splitlines() if riga.strip()]


# --- Contesto per il Developer -----------------------------------------------------------

def repo_map(worktree: Path, limit: int = 400) -> list[dict]:
    """File versionati con la loro dimensione: è la mappa che il modello usa per scegliere."""
    files = []
    for path in git(worktree, "ls-files").splitlines()[:limit]:
        full = worktree / path
        if full.is_file():
            files.append({"path": path, "bytes": full.stat().st_size})
    return files


def _windows(lines: list[str], keywords: list[str], radius: int) -> list[tuple[int, int]]:
    hits = [i for i, line in enumerate(lines)
            if any(k.lower() in line.lower() for k in keywords)]
    spans: list[tuple[int, int]] = []
    for i in hits:
        start, end = max(0, i - radius), min(len(lines), i + radius + 1)
        if spans and start <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(spans[-1][1], end))
        else:
            spans.append((start, end))
    return spans


MAX_DEFINITION_LINES = 250  # oltre, una funzione si mostra a finestre come il resto


def python_definitions(text: str) -> list[tuple[int, int]]:
    """Righe (inizio, fine esclusa, da 0) di funzioni e metodi di un file Python, decoratori compresi."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    spans = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.end_lineno:
            start = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1
            spans.append((start, node.end_lineno))
    return sorted(spans)


def _innermost(spans: list[tuple[int, int]], line: int) -> tuple[int, int] | None:
    inside = [s for s in spans if s[0] <= line < s[1] and s[1] - s[0] <= MAX_DEFINITION_LINES]
    return min(inside, key=lambda s: s[1] - s[0]) if inside else None


def _definition_windows(lines: list[str], text: str, keywords: list[str], radius: int) -> list[tuple[int, int]]:
    """Come _windows, ma ogni riga trovata dentro una funzione porta la funzione intera.

    Con i soli pezzi di 60 righe il Developer scriveva SEARCH su codice che non aveva visto:
    37 blocchi su 37 falliti su orchestrator.py. Una funzione intera la può copiare alla lettera.
    """
    defs = python_definitions(text)
    spans = []
    for a, b in _windows(lines, keywords, 0):
        found = _innermost(defs, a)
        spans.append(found or (max(0, a - radius), min(len(lines), b + radius)))
    merged: list[tuple[int, int]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def _span_score(lines: list[str], keywords: list[str]) -> int:
    text = "".join(lines).lower()
    named = sum(10 for k in keywords if re.search(rf"\b(def|class|function)\s+{re.escape(k.lower())}\b", text))
    return named + sum(text.count(k.lower()) for k in keywords)


def build_code_context(worktree: Path, files: list[str], keywords: list[str], budget: int = 24000,
                       whole_file_limit: int = 12000, radius: int = 30) -> str:
    """Testo con i file scelti: interi se piccoli, altrimenti i pezzi intorno alle parole chiave.

    I pezzi sono copiati alla lettera (niente numeri di riga dentro), perché il modello li
    deve poter riusare nei blocchi SEARCH.
    """
    keywords = [k for k in keywords if len(k) >= 3]
    parts, used = [], 0
    for path in files:
        full = worktree / path
        if not full.is_file():
            continue
        if path.lower().endswith(".pdf"):
            from tools.to_markdown import pdf_to_markdown
            text = pdf_to_markdown(full)
            if text is None:
                parts.append(f"### FILE {path}\n[PDF non leggibile: manca docling o pypdf]")
                continue
        else:
            try:
                text = full.read_text()
            except UnicodeDecodeError:
                continue
        if len(text) <= whole_file_limit:
            block = f"### FILE {path} (intero)\n{text}"
        else:
            lines = text.splitlines(keepends=True)
            find = _definition_windows if path.endswith(".py") else (lambda ls, _t, kw, r: _windows(ls, kw, r))
            spans = find(lines, text, keywords, radius) or [(0, min(len(lines), 2 * radius))]
            header = (f"### FILE {path} ({len(lines)} righe, solo le parti pertinenti)\n"
                      f"Indice del file (riga: contenuto):\n{file_outline(text)}\n\n")
            # Prima i pezzi con più parole chiave (una funzione che si chiama come una parola
            # chiave vale di più): così il budget non finisce su righe che le citano di passaggio.
            chosen: list[tuple[int, str]] = []
            room = budget - used - len(header)
            for a, b in sorted(spans, key=lambda sp: -_span_score(lines[sp[0]:sp[1]], keywords)):
                piece = f"--- righe {a + 1}-{b} di {len(lines)} ---\n{''.join(lines[a:b])}"
                if chosen and len(piece) > room:
                    continue
                chosen.append((a, piece))
                room -= len(piece)
            block = header + "\n".join(piece for _, piece in sorted(chosen))
        room = budget - used
        if room <= 500:
            break
        if len(block) > room:
            block = block[:room] + "\n[... contesto troncato per stare nel budget ...]"
        parts.append(block)
        used += len(block)
    return "\n\n".join(parts)


OUTLINE_RE = re.compile(
    r"^\s*(?:export\s+)?(?:async\s+)?function\s*\*?\s*[\w$]+"          # function nome(
    r"|^\s*(?:export\s+)?class\s+[\w$]+"                                # class Nome
    r"|^\s*(?:const|let|var)\s+[\w$]+\s*=\s*(?:async\s*)?(?:function|\([^)]*\)\s*=>|[\w$]+\s*=>)"
    r"|^\s*def\s+\w+|^\s*class\s+\w+.*:"                                # Python
    r"|^#{1,4}\s"                                                        # titoli Markdown
    r"|<(?:section|main|nav|header|footer|dialog|template|script|style)\b[^>]*\bid=\"[^\"]+\""
    r"|^\s*/\*\s*=+"                                                     # /* ===== BLOCCO
)


def file_outline(text: str, limit: int = 60) -> str:
    """Indice di un file grande: definizioni e sezioni con il numero di riga.

    Serve al Developer per orientarsi e chiedere le righe che non vede (LEGGI / CERCA).
    """
    entries = [f"{n}: {line.strip()[:100]}" for n, line in enumerate(text.splitlines(), 1)
               if OUTLINE_RE.search(line)]
    if len(entries) > limit:  # campione uniforme, così l'indice copre tutto il file
        step = len(entries) / limit
        entries = [entries[int(i * step)] for i in range(limit)]
    return "\n".join(entries)


READ_RE = re.compile(r"^LEGGI:\s{0,20}`?([^\s`]{1,200})`?\s{1,20}righe?\s{1,20}(\d+)\s{0,20}-\s{0,20}(\d+)", re.M | re.I)
SEARCH_RE = re.compile(r"^CERCA:\s{0,20}`?([^\s`:]{1,200})`?\s{0,20}:\s{0,20}(.{1,500})$", re.M | re.I)
RUN_RE = re.compile(r"^RUN:\s{0,20}`?(.{1,300}?)`?\s{0,20}$", re.M | re.I)


def read_requests(reply: str | None) -> list[tuple]:
    """Richieste di altro codice del Developer: ("read", path, da, a), ("search", path, testo) o ("run", comando)."""
    if not reply:
        return []
    reads = [("read", m[1], int(m[2]), int(m[3])) for m in READ_RE.finditer(reply)]
    searches = [("search", m[1], m[2].strip().strip("`\"'")) for m in SEARCH_RE.finditer(reply)]
    runs = [("run", m[1].strip()) for m in RUN_RE.finditer(reply)]
    return reads + searches + runs


def fulfil_requests(worktree: Path, requests: list[tuple], max_lines: int = 200,
                    budget: int = 16000) -> str:
    """Testo con le righe chieste dal Developer, copiate alla lettera."""
    parts = []
    for req in requests:
        if req[0] == "run":
            from tools.safe_shell import run_allowed
            res = run_allowed(worktree, req[1])
            parts.append(f"### RUN {req[1]}\n{res['output']}")
            continue
        try:
            path = normalize_path(req[1], worktree)
        except ValueError as err:
            parts.append(f"### {req[1]}: {err}")
            continue
        full = worktree / path
        if check_path(path, []) or not full.is_file():
            parts.append(f"### {path}: file non trovato")
            continue
        lines = full.read_text(errors="replace").splitlines(keepends=True)
        if req[0] == "read":
            start, end = max(1, req[2]), min(len(lines), req[3], max(1, req[2]) + max_lines - 1)
            parts.append(f"### FILE {path} righe {start}-{end}\n{''.join(lines[start - 1:end])}")
        else:
            spans = _windows(lines, [req[2]], 15)[:4]
            if not spans:
                parts.append(f"### {path}: '{req[2]}' non compare nel file")
            for a, b in spans:
                parts.append(f"### FILE {path} righe {a + 1}-{b} (cerca '{req[2]}')\n{''.join(lines[a:b])}")
    text = "\n\n".join(parts)
    return text if len(text) <= budget else text[:budget] + "\n[... troncato ...]"


def keyword_fallback(task: str, files: list[dict], limit: int = 5) -> list[str]:
    """Se il modello non sceglie i file, si prendono quelli che citano le parole del task."""
    words = {w.lower() for w in re.findall(r"[A-Za-zÀ-ÿ_]{4,}", task)}
    scored = sorted(files, key=lambda f: -sum(w in f["path"].lower() for w in words))
    return [f["path"] for f in scored[:limit]]


# --- Modifiche del Developer -------------------------------------------------------------

EDIT_RE = re.compile(
    r"^FILE:\s*`?(?P<path>[^\n`]+?)`?\s*\n(?:```[^\n]*\n)?<<<<<<< SEARCH\n(?P<search>.*?)^=======\n"
    r"(?P<replace>.*?)^>>>>>>> REPLACE",
    re.S | re.M,
)


@dataclass
class Edit:
    path: str
    search: str
    replace: str
    funzione: str = ""    # blocco FUNZIONE: nome della funzione o classe da sostituire (replace = testo nuovo intero)
    ancora: str = ""      # blocco ANCORA: riga di riferimento (replace = testo nuovo)
    posizione: str = ""   # per ANCORA: DOPO, PRIMA o SOSTITUISCI


# Un marcatore dentro SEARCH o REPLACE vuol dire un blocco chiuso male (per esempio "REPLACE" al
# posto di ">>>>>>> REPLACE"): la regex inghiottirebbe i blocchi seguenti dentro il codice.
STRAY_MARKER_RE = re.compile(r"^(?:<<<<<<< SEARCH|>>>>>>> REPLACE)\s*$", re.M)


def parse_edits(reply: str | None, rejected: list[str] | None = None) -> list[Edit]:
    """Blocchi FILE / SEARCH / REPLACE della risposta; quelli malformati finiscono in rejected."""
    if not reply:
        return []
    trovati: list[tuple[int, Edit]] = []
    for m in EDIT_RE.finditer(reply):
        path = m["path"].strip()
        if STRAY_MARKER_RE.search(m["search"]) or STRAY_MARKER_RE.search(m["replace"]):
            if rejected is not None:
                rejected.append(f"in {path} un blocco è chiuso male e contiene i marcatori di altri blocchi: "
                                "chiudi ogni blocco con una riga '>>>>>>> REPLACE' e rimandali separati")
            continue
        trovati.append((m.start(), Edit(path, m["search"], m["replace"])))
    trovati += _blocchi_funzione_ancora(reply, rejected)
    if not trovati:  # nessun blocco SEARCH/REPLACE: si accettano i file interi in blocchi di codice
        trovati = [(i, Edit(p, "", c)) for i, (p, c) in enumerate(leggi_file_interi(reply))]
    return [edit for _, edit in sorted(trovati, key=lambda t: t[0])]


FINE_BLOCCO = ">>>>>>> FINE"
POSIZIONI = ("DOPO", "PRIMA", "SOSTITUISCI")


def _blocchi_funzione_ancora(reply: str, rejected: list[str] | None) -> list[tuple[int, Edit]]:
    """Blocchi FILE / FUNZIONE: nome / testo / >>>>>>> FINE e FILE / ANCORA: riga / DOPO: / testo / >>>>>>> FINE."""
    righe = reply.split("\n")
    inizi = [0]
    for r in righe:
        inizi.append(inizi[-1] + len(r) + 1)
    trovati: list[tuple[int, Edit]] = []
    percorso, pos_file = "", 0
    i = 0
    while i < len(righe):
        riga = righe[i].strip()
        if riga == "<<<<<<< SEARCH":  # dentro un blocco SEARCH/REPLACE non si cerca niente
            while i < len(righe) and righe[i].strip() != ">>>>>>> REPLACE":
                i += 1
        elif riga.startswith("FILE:"):
            percorso, pos_file = riga[5:].strip().strip("`"), inizi[i]
        elif riga.startswith(("FUNZIONE:", "ANCORA:")) and percorso:
            tipo, _, valore = riga.partition(":")
            valore, posizione = valore.strip(), ""
            j = i + 1
            if tipo == "ANCORA":
                prossima = righe[j].strip() if j < len(righe) else ""
                nome_pos = prossima.partition(":")[0]
                if nome_pos not in POSIZIONI:
                    if rejected is not None:
                        rejected.append(f"in {percorso} il blocco ANCORA non ha la riga DOPO:, PRIMA: o SOSTITUISCI:")
                    i += 1
                    continue
                posizione = nome_pos
                resto = prossima.partition(":")[2].strip()
                j += 1
                corpo = [resto] if resto else []
            else:
                corpo = []
            while j < len(righe) and righe[j].strip() != FINE_BLOCCO:
                corpo.append(righe[j])
                j += 1
            if j >= len(righe):
                if rejected is not None:
                    rejected.append(f"in {percorso} il blocco {tipo} non è chiuso: finisci ogni blocco con una riga '{FINE_BLOCCO}'")
                break
            testo = "\n".join(corpo).strip("\n") + "\n"
            edit = Edit(percorso, "", testo, funzione=valore if tipo == "FUNZIONE" else "",
                        ancora=valore if tipo == "ANCORA" else "", posizione=posizione)
            trovati.append((pos_file, edit))
            i = j
        i += 1
    return trovati


def cut_incomplete_block(reply: str | None) -> tuple[str, bool]:
    """Toglie dalla risposta l'ultimo blocco lasciato a metà; True se ce n'era uno.

    Un modello che arriva al limite di token si ferma dentro un blocco: senza chiusura la
    regex non lo vede, e senza taglio il pezzo si incollerebbe al blocco ripetuto dopo.
    """
    if not reply:
        return "", False
    start = reply.rfind("<<<<<<< SEARCH")
    if start == -1 or reply.rfind(">>>>>>> REPLACE") > start:
        return reply, False
    head = reply[:start]
    file_line = head.rfind("FILE:")
    cut = file_line if file_line != -1 and ">>>>>>> REPLACE" not in head[file_line:] else start
    return reply[:cut].rstrip() + "\n", True


def salvage_new_file(reply: str | None, tail_lines: int = 12) -> tuple[str, str, str] | None:
    """Se l'ultimo blocco è un file NUOVO (SEARCH vuoto) interrotto a metà, tiene le righe già scritte.

    Restituisce (risposta con il blocco chiuso, percorso, ultime righe) oppure None. L'ultima riga si butta
    perché può essere tagliata a metà; il pezzo mancante lo scrive il blocco successivo, che si aggiunge in coda.
    """
    if not reply:
        return None
    start = reply.rfind("<<<<<<< SEARCH")
    if start == -1 or reply.rfind(">>>>>>> REPLACE") > start:
        return None
    sep = reply.find("\n=======", start)
    if sep == -1 or reply[start + len("<<<<<<< SEARCH"):sep].strip():
        return None  # il SEARCH non è vuoto: non è un file nuovo
    file_line = reply.rfind("FILE:", 0, start)
    if file_line == -1:
        return None
    path = reply[file_line + len("FILE:"):reply.find("\n", file_line)].strip().strip("`")
    body = reply[sep + len("\n=======\n"):]
    lines = body.split("\n")
    if len(lines) < 12:
        return None  # troppo poco per valere la pena di salvarlo
    kept = "\n".join(lines[:-1]).rstrip("\n") + "\n"
    closed = reply[:sep] + "\n=======\n" + kept + ">>>>>>> REPLACE\n"
    return closed, path, "\n".join(kept.rstrip("\n").split("\n")[-tail_lines:])


def extract_diff(reply: str) -> str:
    match = re.search(r"```diff\n(.*?)```", reply, re.S)
    return match.group(1) if match else ""


WRONG_FORMAT_RE = re.compile(r"COMMAND:|<function_calls>|<invoke\b|<tool_call>", re.I)
PATH_TOKEN_RE = re.compile(r"/?[\w.\-]{1,200}(?:/[\w.\-]{1,200}){0,30}\.\w+")


def wrong_format(reply: str) -> bool:
    """True se la risposta usa chiamate di tool o comandi che il sistema non riconosce."""
    return bool(WRONG_FORMAT_RE.search(reply or ""))


def normalize_path(path: str, worktree: Path) -> str:
    """Percorso relativo alla radice del progetto.

    Un percorso assoluto dentro il worktree diventa relativo; uno assoluto o relativo che esce
    dal progetto (es. /mnt/data/x.py, ../x, a/../../x) è rifiutato con ValueError.
    """
    raw = path.strip()
    root = worktree.resolve()
    if not raw.startswith("/"):
        parts: list[str] = []
        for part in raw.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if not parts:
                    raise ValueError(f"percorso fuori dal progetto: {raw}. Usa percorsi relativi alla "
                                     f"radice del progetto ({root}) senza uscire con ..")
                parts.pop()
            else:
                parts.append(part)
        relative = "/".join(parts)
    else:
        relative = _relativo_assoluto(raw, worktree, root)
    if relative in ("", "."):
        raise ValueError(f"percorso vuoto o uguale alla radice del progetto: {raw!r}. Indica un file")
    _senza_link(relative, root)
    return relative


def _relativo_assoluto(raw: str, worktree: Path, root: Path) -> str:
    """Un percorso assoluto letto così com'è, senza seguire i link che contiene."""
    pulito = Path(os.path.normpath(raw))
    for radice in (root, worktree.absolute()):
        try:
            return pulito.relative_to(radice).as_posix()
        except ValueError:
            continue
    try:  # la radice stessa passa da un link (es. /tmp e /private/tmp sul Mac): si segue solo quello
        return (Path(os.path.realpath(pulito.parent)) / pulito.name).relative_to(root).as_posix()
    except ValueError:
        raise ValueError(f"percorso assoluto fuori dal progetto: {raw}. Usa percorsi relativi alla "
                         f"radice del progetto ({root})") from None


def _senza_link(relative: str, root: Path) -> None:
    """ValueError se il percorso attraversa un link simbolico o finisce fuori dalla radice (K09)."""
    corrente = root
    for parte in PurePosixPath(relative).parts:
        corrente = corrente / parte
        if corrente.is_symlink():
            raise ValueError(f"percorso con link simbolico: {relative}. I collegamenti verso altre cartelle "
                             "non sono ammessi")
    try:
        (root / relative).resolve().relative_to(root)
    except ValueError:
        raise ValueError(f"percorso con link simbolico: {relative} porta fuori dal progetto") from None


def guess_requests(reply: str, worktree: Path, limit: int = 3) -> list[tuple]:
    """Richieste di lettura per i file esistenti del progetto nominati in una risposta sbagliata."""
    found: list[str] = []
    for token in PATH_TOKEN_RE.findall(reply or ""):
        try:
            rel = normalize_path(token, worktree)
        except ValueError:
            continue
        if rel not in found and not check_path(rel, []) and (worktree / rel).is_file():
            found.append(rel)
    return [("read", p, 1, 200) for p in found[:limit]]


def project_header(worktree: Path, files: list[dict], selected: list[str]) -> str:
    """Percorso reale del progetto, file rilevanti e un esempio del formato delle modifiche."""
    root = worktree.resolve()
    example = selected[0] if selected else (files[0]["path"] if files else "percorso/file.py")
    others = [f["path"] for f in files if f["path"] not in selected][:60]
    return (
        f"\n\nPercorso reale del progetto: {root}\n"
        "Tutti i percorsi sono relativi a questa radice. Non inventare percorsi assoluti "
        "(/mnt/data, /workspace, ...) e non usare COMMAND:, <function_calls>, <invoke> o "
        "<tool_call>: non hai tool, rispondi solo con testo.\n"
        f"File rilevanti (il contenuto è sotto): {', '.join(selected) or 'nessuno'}\n"
        f"Altri file del progetto: {', '.join(others) or 'nessuno'}\n\n"
        "Formato obbligatorio delle modifiche, esempio:\n"
        f"FILE: {example}\n"
        "<<<<<<< SEARCH\n"
        "riga esatta copiata dal codice mostrato\n"
        "=======\n"
        "riga nuova\n"
        ">>>>>>> REPLACE\n"
        "Blocchi brevi, al massimo 120 righe ciascuno: una risposta troppo lunga viene tagliata. "
        "Un file nuovo grande si scrive in più blocchi o in più cicli."
    )


@functools.lru_cache(maxsize=8192)
def _letti(nome: str) -> tuple[str, str]:
    """Il nome in minuscolo, e come lo legge il disco del Mac: lì due modi di scrivere la stessa lettera sono lo stesso file."""
    piatto = unicodedata.normalize("NFD", unicodedata.normalize("NFD", nome).casefold())
    return nome.lower(), piatto


def _combacia(nome: str, modello: str) -> bool:
    return fnmatch.fnmatchcase(nome, modello) or fnmatch.fnmatchcase(nome + "/", modello)


def check_path(path: str, protected: list[str]) -> str | None:
    """Motivo per cui il percorso non si può toccare, oppure None."""
    p = PurePosixPath(path)
    if p.is_absolute() or ".." in p.parts or not path.strip():
        return f"percorso non ammesso: {path}"
    if any(".git" in _letti(parte) for parte in p.parts):
        # B86: un «.git» più in basso è un secondo deposito, e git ne esegue la configurazione quando la casa salva.
        return f"percorso protetto (.git, a ogni profondità): {path}"
    if path in ECCEZIONI_PROTETTI:
        return None
    # Sul Mac «TOOLS/x.py» e «tools/x.py» sono lo stesso file. Basta che combaci una delle due letture del nome:
    # la seconda può solo fermare qualcosa in più, mai liberare quello che la prima ferma.
    basso, piatto = _letti(path)
    for pattern in protected:
        minuscolo, modello = _letti(pattern)
        uguali = piatto == basso and modello == minuscolo  # quasi sempre: la seconda lettura non direbbe niente di nuovo
        if _combacia(basso, minuscolo) or (not uguali and _combacia(piatto, modello)):
            return f"percorso protetto ({pattern}): {path}"
    return None


def _replace_once(text: str, search: str, replace: str) -> str | None:
    count = text.count(search)
    if count == 1:
        return text.replace(search, replace, 1)
    if count > 1:
        raise ValueError(f"il blocco SEARCH compare {count} volte: aggiungi righe di contesto")
    # Seconda possibilità: stesse righe ma con spazi diversi a fine riga.
    norm = lambda s: "\n".join(line.rstrip() for line in s.splitlines())  # noqa: E731
    lines, wanted = text.splitlines(keepends=True), norm(search).splitlines()
    n = len(wanted)
    matches = [i for i in range(len(lines) - n + 1)
               if [line.rstrip() for line in lines[i:i + n]] == wanted]
    if len(matches) == 1:
        i = matches[0]
        tail = "\n" if replace and not replace.endswith("\n") else ""
        return "".join(lines[:i]) + replace + tail + "".join(lines[i + n:])
    if len(matches) > 1:
        return None
    # Terza possibilità: stesse righe con rientri diversi, poi righe quasi uguali. I modelli
    # gratuiti scrivono spesso il codice come lo ricordano, non come è: si accetta solo un
    # unico punto chiaramente più simile degli altri, e il REPLACE prende il rientro del file.
    found = _loose_match(lines, search) or _fuzzy_match(lines, search)
    if found is None:
        return None
    start, end = found
    body = _reindent(replace, search, lines[start])
    return "".join(lines[:start]) + body + "".join(lines[end:])


FUZZY_MIN_RATIO = 0.9   # somiglianza minima tra SEARCH e codice reale
FUZZY_MARGIN = 0.05     # vantaggio minimo sul secondo candidato che non si sovrappone
FUZZY_SHORT_RATIO = 0.95  # SEARCH di 1-2 righe: serve una somiglianza quasi perfetta
FUZZY_SHORT_MARGIN = 0.1


def _trimmed(search: str) -> list[str]:
    wanted = [line.strip() for line in search.splitlines()]
    while wanted and not wanted[0]:
        wanted.pop(0)
    while wanted and not wanted[-1]:
        wanted.pop()
    return wanted


def _loose_match(lines: list[str], search: str) -> tuple[int, int] | None:
    wanted = _trimmed(search)
    n = len(wanted)
    if not n:
        return None
    hits = [i for i in range(len(lines) - n + 1) if [line.strip() for line in lines[i:i + n]] == wanted]
    return (hits[0], hits[0] + n) if len(hits) == 1 else None


def _fuzzy_match(lines: list[str], search: str) -> tuple[int, int] | None:
    wanted = _trimmed(search)
    n = len(wanted)
    if n < 1:
        return None
    short = n < 3  # poche righe: troppo facile confondersi, soglie più severe
    min_ratio = FUZZY_SHORT_RATIO if short else FUZZY_MIN_RATIO
    margin = FUZZY_SHORT_MARGIN if short else FUZZY_MARGIN
    target = "\n".join(wanted)
    stripped = [line.strip() for line in lines]
    scored = []
    for size in (n - 1, n, n + 1):
        for i in range(len(lines) - size + 1):
            matcher = difflib.SequenceMatcher(None, target, "\n".join(stripped[i:i + size]), autojunk=False)
            if matcher.real_quick_ratio() >= min_ratio and matcher.quick_ratio() >= min_ratio:
                scored.append((matcher.ratio(), i, i + size))
    if not scored:
        return None
    scored.sort(reverse=True)
    best, start, end = scored[0]
    rivals = [r for r, s, e in scored[1:] if e <= start or s >= end]
    if best < min_ratio or (rivals and rivals[0] > best - margin):
        return None
    return start, end


def _indent(line: str) -> str:
    return line[:len(line) - len(line.lstrip())]


def _reindent(replace: str, search: str, first_real_line: str) -> str:
    """Sposta il REPLACE dal rientro usato nel SEARCH a quello vero del file."""
    first = next((line for line in search.splitlines() if line.strip()), "")
    old, new = _indent(first), _indent(first_real_line.rstrip("\n"))
    out = []
    for line in replace.splitlines():
        if not line.strip():
            out.append("")
        elif line.startswith(old):
            out.append(new + line[len(old):])
        else:
            out.append(new + line.lstrip())
    return "\n".join(out) + ("\n" if out else "")


def outline_of(text: str, limit: int = 60) -> str:
    """Indice delle definizioni del file, quando il SEARCH cita codice che nel file non esiste."""
    heads = [f"{i}: {line.strip()}" for i, line in enumerate(text.splitlines(), 1)
             if re.match(r"\s*(def |class |function |async def |export |const [A-Za-z_]+ = \()", line)
             or re.match(r"\s*[.#]?[\w-]+\s*\{\s*$", line)][:limit]
    if not heads:
        return ""
    return ("\nQuel codice nel file non c'è. Ecco le parti che esistono davvero (numero riga: testo); "
            "scegli un ancoraggio di 2-4 righe da qui:\n" + "\n".join(heads))


def closest_snippet(text: str, search: str, margin: int = 3, python: bool = False) -> str:
    """Il pezzo di file più simile al blocco SEARCH sbagliato, da rimandare al Developer.

    Così al giro dopo copia le righe vere invece di indovinarle di nuovo.
    """
    wanted = [line.strip() for line in search.splitlines() if line.strip()]
    if not wanted:
        return ""
    anchor = max(wanted, key=len)
    lines = text.splitlines()
    stripped = [line.strip() for line in lines]
    hits = [i for i, line in enumerate(stripped) if line == anchor]
    if not hits:
        close = difflib.get_close_matches(anchor, stripped, n=1, cutoff=0.6)
        hits = [stripped.index(close[0])] if close else []
    if not hits:
        return outline_of(text)
    offset = next(i for i, line in enumerate(wanted) if line == anchor)
    start = max(0, hits[0] - offset - margin)
    end = min(len(lines), start + len(wanted) + 2 * margin)
    if python and (whole := _innermost(python_definitions(text), hits[0])):
        start, end = whole  # la funzione intera: il Developer riscrive il SEARCH su codice visto davvero
    return ("\nIl codice reale più simile è questo (copialo esattamente nel SEARCH):\n"
            + "\n".join(lines[start:end]))


class _Pending(dict):
    """Testo dei file in memoria, più quali sono stati scritti da un blocco a SEARCH vuoto in questa risposta."""

    def __init__(self) -> None:
        super().__init__()
        self.created: set[str] = set()

    def copy(self) -> "_Pending":  # type: ignore[override]
        clone = _Pending()
        clone.update(self)
        clone.created = set(self.created)
        return clone


def _apply_one(worktree: Path, edit: Edit, protected: list[str], pending: dict[str, str],
               base: str | None = None) -> None:
    """Applica una modifica a pending (testo dei file in memoria), ValueError se non si può.

    base: la base vera della sessione (base_sha); senza, un file che esiste non si riscrive da zero (B99).
    """
    edit.path = normalize_path(edit.path, worktree)
    reason = check_path(edit.path, protected)
    if reason:
        raise ValueError(reason)
    full = worktree / edit.path
    current = pending.get(edit.path)
    if current is None:
        current = full.read_text() if full.is_file() else None
    if edit.funzione or edit.ancora:
        _apply_funzione_ancora(edit, current, pending)
        return
    if not edit.search.strip():
        created = getattr(pending, "created", None)
        if created is not None and edit.path in created and current is not None:
            # secondo pezzo di un file diviso in più blocchi: si aggiunge in coda, non sostituisce il primo
            first = [r for r in edit.replace.splitlines() if r.strip()][:3]
            if (len(first) == 3 and [r for r in current.splitlines() if r.strip()][:3] == first) \
                    or riscrittura_sicura.e_ripartenza(current, edit.replace):
                pending[edit.path] = edit.replace  # il modello è ripartito dall'inizio: vale la sua nuova versione
            else:
                pending[edit.path] = current + edit.replace
            return
        if (current is not None and current.strip() and not sovrascrivibile.si_puo_riscrivere(edit.path, current)
                and not file_nuovo_sessione.creato_dalla_sessione(worktree, edit.path, base)):
            raise ValueError(f"{edit.path} esiste già: usa un blocco SEARCH con il testo da sostituire")
        pending[edit.path] = edit.replace
        if created is not None:
            created.add(edit.path)
        return
    if current is None:
        raise ValueError(f"{edit.path} non esiste (forse la modifica precedente è stata annullata perché rompeva i test): "
                         "scrivilo di nuovo PER INTERO con un solo blocco FILE / SEARCH vuoto / REPLACE con il contenuto completo")
    updated = _replace_once(current, edit.search, edit.replace)
    if updated is None:
        raise ValueError(f"in {edit.path} il blocco SEARCH non corrisponde al codice:\n{edit.search[:400]}"
                         + closest_snippet(current, edit.search, python=edit.path.endswith(".py")))
    pending[edit.path] = updated


def _apply_funzione_ancora(edit: Edit, current: str | None, pending: dict[str, str]) -> None:
    """Blocchi FUNZIONE e ANCORA: la casa trova da sola il punto da cambiare."""
    if edit.funzione:
        base = current or ""
        if current is None and not edit.path.endswith(".py"):
            raise ValueError(f"{edit.path} non esiste: per un file nuovo usa un blocco SEARCH vuoto con il file intero")
        if not edit.path.endswith(".py"):
            raise ValueError(f"{edit.path} non è Python: il blocco FUNZIONE vale solo per i file .py, usa ANCORA o SEARCH")
        updated = modifica_per_funzione.applica(base, edit.funzione, edit.replace)
        if updated is None:
            raise ValueError(f"in {edit.path} il blocco FUNZIONE {edit.funzione} dà un codice Python non valido: "
                             "riscrivi la funzione intera e corretta")
        pending[edit.path] = updated
        return
    if current is None:
        raise ValueError(f"{edit.path} non esiste: per un file nuovo usa un blocco SEARCH vuoto con il file intero")
    if edit.posizione == "SOSTITUISCI":
        updated = modifica_per_ancora.sostituisci_riga(current, edit.ancora, edit.replace)
    else:
        updated = modifica_per_ancora.inserisci(current, edit.ancora, edit.replace, dopo=edit.posizione != "PRIMA")
    if updated is None:
        raise ValueError(f"in {edit.path}: {modifica_per_ancora.messaggio(current, edit.ancora)}")
    pending[edit.path] = updated


def _write(worktree: Path, pending: dict[str, str]) -> list[str]:
    """Scrive tutte le voci o nessuna, sempre sul percorso controllato e mai fuori dal progetto (K09, S13)."""
    radice = worktree.resolve()
    pronti: list[tuple[Path, str]] = []
    for path, text in pending.items():  # K09: un link comparso dopo i controlli non deve far scrivere fuori dal progetto
        pieno = (radice / normalize_path(path, worktree)).resolve()
        if not pieno.is_relative_to(radice):
            raise ValueError(f"percorso fuori dal progetto: {path}. Usa percorsi relativi alla radice ({radice})")
        pronti.append((pieno, text))
    for pieno, text in pronti:
        pieno.parent.mkdir(parents=True, exist_ok=True)
        pieno.write_text(text)
    return sorted(pending)


def apply_edits(worktree: Path, edits: list[Edit], protected: list[str], base: str | None = None) -> list[str]:
    """Applica tutte le modifiche o nessuna. Restituisce i file cambiati, ValueError se fallisce."""
    pending = _Pending()
    for edit in edits:
        _apply_one(worktree, edit, protected, pending, base)
    return _write(worktree, pending)


def apply_edits_partial(worktree: Path, edits: list[Edit], protected: list[str],
                        base: str | None = None) -> tuple[list[str], list[str]]:
    """Applica i blocchi validi anche se altri sbagliano: (file cambiati, errori dei blocchi scartati).

    Un modello gratuito sbaglia spesso un SEARCH su cinque: buttare anche gli altri quattro
    fa perdere il ciclo intero. I blocchi scartati tornano al Developer con il codice vero.
    """
    pending = _Pending()
    errors = []
    for edit in edits:
        attempt = pending.copy()
        try:
            _apply_one(worktree, edit, protected, attempt, base)
        except ValueError as err:
            msg = str(err)
            if edit.path not in msg:  # «compare N volte» non cita il file: senza, il ripiego non sa quale riscrivere
                msg = f"in {edit.path}: {msg}"
            errors.append(msg)
            continue
        pending = attempt
    return _write(worktree, pending), errors


def apply_rewrites(worktree: Path, edits: list[Edit], paths: set[str], protected: list[str]) -> list[str]:
    """Sostituisce per intero i file in paths con i blocchi a SEARCH vuoto (ultima risorsa dopo SEARCH sbagliati)."""
    pending: dict[str, str] = {}
    for edit in edits:
        edit.path = normalize_path(edit.path, worktree)
        if edit.path not in paths or edit.search.strip() or not edit.replace.strip() or edit.funzione or edit.ancora:
            continue
        reason = check_path(edit.path, protected)
        if reason:
            raise ValueError(reason)
        pending[edit.path] = pending.get(edit.path, "") + edit.replace
    return _write(worktree, pending)


_NOME_PATCH = r'"(?:[^"\\]|\\.)*"'  # un nome che git ha scritto tra virgolette, con i codici \NNN
PATCH_VIETATA_RE = re.compile(r"^(?:(?:new file |old |new |deleted file )?mode 120000|index \S+ 120000"
                              r"|(?:rename|copy) (?:from|to) )")
PATCH_RIGA_FILE_RE = re.compile(rf"^(?:---|\+\+\+) ({_NOME_PATCH}|\S+)")
PATCH_DIFF_GIT_RE = re.compile(rf"^diff --git ({_NOME_PATCH}|a/.*?) ({_NOME_PATCH}|b/.*)$")


def _nome_in_patch(nome: str) -> str:
    """Il nome vero di un file in una patch: tolte le virgolette e i codici, e il prefisso a/ o b/."""
    if nome.startswith('"') and nome.endswith('"') and len(nome) > 1:
        nome = nome[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape") \
            .encode("latin-1").decode("utf-8", "replace")
    return nome[2:] if nome[:2] in ("a/", "b/") else nome


def _percorsi_patch(patch: str) -> set[str]:
    """I file nominati nella patch, ValueError per link simbolici, rinomine e copie (K09)."""
    paths: set[str] = set()
    for line in patch.splitlines():
        if PATCH_VIETATA_RE.match(line):
            motivo = "link simbolico" if "120000" in line else "rinomina o copia di file"
            raise ValueError(f"patch non ammessa ({motivo}): {line.strip()}. Scrivi il contenuto dei file")
        if match := PATCH_DIFF_GIT_RE.match(line):
            paths.update(_nome_in_patch(n) for n in match.groups())
        elif (match := PATCH_RIGA_FILE_RE.match(line)) and match.group(1) != "/dev/null":
            paths.add(_nome_in_patch(match.group(1)))
    return paths


def apply_diff(worktree: Path, patch: str, protected: list[str]) -> list[str]:
    """Riserva per i modelli che rispondono comunque con un diff unificato."""
    paths = _percorsi_patch(patch)
    for path in paths:
        reason = check_path(path, protected)
        if reason:
            raise ValueError(reason)
        normalize_path(path, worktree)
    res = lancia_git(worktree, "apply", "--whitespace=nowarn", "-", input=patch, text=True)
    if res.returncode != 0:
        raise ValueError(f"la patch non si applica: {res.stderr.strip()}")
    return sorted(paths)


# --- Test e commit -----------------------------------------------------------------------

AUTO_CHECK_TOOLS = {"python": {"lint": "ruff", "typecheck": "mypy"},
                    "js": {"lint": "eslint", "typecheck": "tsc"}}


def _project_language(worktree: Path) -> str | None:
    if (worktree / "package.json").exists():
        return "js"
    if any(any(worktree.glob(pattern)) for pattern in ("*.py", "*/*.py")):
        return "python"
    return None


def auto_check(worktree: Path, name: str) -> dict:
    """Controllo di stile ("lint") o dei tipi ("typecheck") che la casa porta da sé quando il
    progetto non ne configura uno. Minimo e non invasivo: nessun file scritto nel progetto, le
    regole sono passate da riga di comando e cercano solo errori veri, non questioni di gusto.

    Restituisce {"command", "tool"} se può girare, altrimenti {"missing": strumento mancante o None}.
    """
    language = _project_language(worktree)
    if language is None:
        return {"missing": None}
    tool = AUTO_CHECK_TOOLS.get(language, {}).get(name)
    if not tool:
        return {"missing": None}
    if language == "python":
        if importlib.util.find_spec(tool) is None:
            return {"missing": tool}
        py = shlex.quote(sys.executable)
        if name == "lint":  # errori di sintassi, nomi non definiti, confronti sbagliati
            return {"tool": tool, "command": f"{py} -m ruff check --isolated --no-cache --select E9,F63,F7,F82 "
                                             "--exclude .venv,venv,node_modules ."}
        # La memoria comune di mypy nel recinto si legge soltanto (K43): mypy lavora su una copia
        # nella cartella provvisoria del comando, che se ne va con lei.
        comune = shlex.quote(str(cache_controlli.cartella_cache('mypy')))
        return {"tool": tool, "command": f'cp -R {comune} "$TMPDIR/mypy" 2>/dev/null; '
                                         f"{py} -m mypy --ignore-missing-imports --no-error-summary "
                                         '--cache-dir="$TMPDIR/mypy" '
                                         "--exclude '(^|/)(\\.?venv|node_modules|riferimenti)/' ."}
    binary = worktree / "node_modules" / ".bin" / tool
    if not binary.exists():
        return {"missing": tool}
    if name == "lint":
        return {"tool": tool, "command": f"{shlex.quote(str(binary))} --no-config-lookup --rule no-dupe-keys:error "
                                         "--rule no-unreachable:error --rule no-func-assign:error ."}
    if (worktree / "tsconfig.json").exists():
        return {"tool": tool, "command": f"{shlex.quote(str(binary))} --noEmit"}
    if git(worktree, "ls-files", "*.ts", "*.tsx", check=False).strip():
        return {"tool": tool, "command": f"{shlex.quote(str(binary))} --noEmit --skipLibCheck --target es2022 "
                                         "--moduleResolution bundler --module esnext --jsx preserve "
                                         "$(git ls-files '*.ts' '*.tsx')"}
    return {"missing": None}


class Installazione(str):
    """Un comando che installa le dipendenze, preparato dalla casa (install_command). Nel recinto
    non ha la rete: installa dalla scorta che la casa ha scaricato da fuori, e il recinto può
    leggerla (K40)."""

    scorta: Path | None

    def __new__(cls, testo: str, scorta: Path | None = None):
        comando = super().__new__(cls, testo)
        comando.scorta = scorta
        return comando


def run_tests(worktree: Path, command: str | None, timeout: int = 600, tail: int = 3000) -> dict:
    if not command:
        return {"passed": True, "skipped": "nessun comando di test trovato per questo progetto (tests.command in house-config.json)"}
    try:
        # Il codice dei modelli gira nel recinto: niente rete, niente chiavi, scrive solo qui e nella
        # sua cartella provvisoria, buttata alla fine (K03, K43). Una suite alla volta sul Mac.
        # Nemmeno l'installazione ha la rete: legge solo la scorta scaricata dalla casa (K40).
        with recinto.chiuso(command, worktree, scorta=getattr(command, "scorta", None)) as dentro, \
                load_guard.slot("suite", label="test del progetto"):
            # Solo lo stretto necessario: niente chiavi segrete, HOME finta e vuota.
            res = subprocess.run(dentro.argv, cwd=worktree, capture_output=True, text=True,
                                 timeout=timeout, env=ambiente_pulito.ambiente(dentro.casa_finta))
    except recinto.RecintoMancante as errore:
        return {"passed": False, "command": command, "exit_code": None, "output": str(errore)}
    except subprocess.TimeoutExpired:
        return {"passed": False, "command": command, "exit_code": None,
                "output": f"Test interrotti dopo {timeout} secondi."}
    # G39b: senza i byte zero che le prove hanno stampato: questo testo va nell'archivio, che li rifiuta (vedi reset_to).
    output = (res.stdout + ("\n" + res.stderr if res.stderr.strip() else "")).replace("\0", "").strip()
    output = ambiente_pulito.copri(output)  # S33: una prova che cade non scrive una password vera
    report = {"passed": res.returncode == 0, "command": command, "exit_code": res.returncode,
              "output": output[-tail:]}
    if res.returncode != 0:
        report["failures"] = extract_test_failures(output)
    return report


SUMMARY_RE = re.compile(r"^(?:Ran \d+ tests?|OK\b|FAILED\b|=+ .*(?:passed|failed|error).* =+$|"
                        r"short test summary|Tests?:\s+\d+|Test Suites?:)")


def extract_test_failures(output: str, limit: int = 4000) -> str:
    """Dall'output dei test, le parti che servono: nome dei test falliti, traceback, errori di
    import e riepilogo. Il resto (log dei modelli, punti di avanzamento) copriva l'errore: con
    la sola coda dell'output né il Developer né il QA vedevano quale test falliva e perché."""
    lines = output.splitlines()
    keep: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith(("ERROR: ", "FAIL: ")) or re.match(r"^_{3,} .+ _{3,}$", line):
            # blocco unittest/pytest: dal titolo fino al prossimo separatore o al prossimo titolo
            block = [line]
            i += 1
            while i < len(lines) and not lines[i].startswith(("ERROR: ", "FAIL: ", "Ran ")) \
                    and not re.match(r"^(?:_{3,} .+ _{3,}|=+ .* =+)$", lines[i]):
                if not re.match(r"^[-=]{20,}$", lines[i]):
                    block.append(lines[i])
                i += 1
            keep.append("\n".join(block[:40]))
            continue
        if SUMMARY_RE.match(line.strip()) or re.match(r"^(?:ImportError|ModuleNotFoundError|SyntaxError)\b", line):
            keep.append(line)
        i += 1
    if not keep:
        keep = lines[-30:]
    text = "\n".join(dict.fromkeys(keep))
    return text if len(text) <= limit else text[:limit // 2] + "\n[...]\n" + text[-limit // 2:]


def _nomi_cambiati(worktree: Path, since: str) -> list[str] | None:
    """I nomi veri dei file cambiati. Con -z git non li traduce in codici fra virgolette («"perch\\303\\251.py"»).

    None se git non riesce a dare l'elenco: non vuol dire «nessun file cambiato», e chi chiede lo deve dire."""
    res = lancia_git(worktree, "diff", "--name-only", "-z", since, "HEAD")
    if res.returncode:
        return None
    return [nome for nome in res.stdout.decode("utf-8", "surrogateescape").split("\0") if nome]


def _nome_da_mostrare(nome: str) -> str:
    """Il nome com'è, se si legge bene; se ha un a capo o segni che non si vedono, fra apici e con i loro codici."""
    return nome if nome.isprintable() else ascii(nome)


def _riga_per_i_dati(worktree: Path, nome: str, pezzo: str) -> str | None:
    """Una riga sola al posto del diff illeggibile di un file di dati; None se le righe si devono mostrare (G39b).

    Nel dubbio si mostrano. Servono un'estensione da file di dati e un byte zero già nella prima riga: così un testo o
    un programma normale con l'estensione cambiata si vede ancora. Non basta contro chi lo fa apposta: dopo una prima
    riga con un byte zero possono esserci comandi. Per questo la riga avvisa, e dice se il file si può eseguire."""
    if len(pezzo) <= DATI_POCHI or "\0" not in pezzo or not nome.lower().endswith(ESTENSIONI_DATI):
        return None
    if pezzo.split("\n", 2)[1].startswith(FILE_TOLTO):
        return f"{_nome_da_mostrare(nome)}: file di dati, tolto\n"
    indice = INDICE_RE.search(pezzo)
    dati = lancia_git(worktree, "cat-file", "blob", indice[1]).stdout if indice else b""
    if b"\0" not in dati.partition(b"\n")[0]:
        return None
    return (f"{_nome_da_mostrare(nome)}: file di dati, {len(dati)} byte. Il contenuto non si legge e qui non è "
            "mostrato: se il codice lo esegue, è un problema da segnalare"
            + (". ATTENZIONE: ha il permesso di essere eseguito\n" if ESEGUIBILE_RE.search(pezzo) else "\n"))


def review_diff(worktree: Path, since: str, budget: int = 20000) -> str:
    """Diff per il QA: prima l'elenco di tutti i file cambiati, poi i diff file per file finché
    c'è spazio. Mai un file tagliato a metà: un diff troncato faceva credere al QA che
    mancassero file che invece c'erano.

    G39b: ogni nome si chiede a git com'è scritto davvero (accenti, spazi, «:» o «*» compresi). Un file di cui non
    arrivano le righe non sparisce mai in silenzio: il testo lo dice."""
    ferma_git_annidati(worktree)
    stat = git(worktree, "diff", "--stat", since, "HEAD", check=False).rstrip()
    parts, skipped, used = [], [], 0
    nomi = _nomi_cambiati(worktree, since)
    muti = ["tutti (git non dà nemmeno l'elenco)"] if nomi is None else []
    for path in nomi or []:
        piece = git(worktree, "diff", since, "HEAD", "--", f":(top,literal){path}", check=False)
        if not piece:
            muti.append(_nome_da_mostrare(path))
            continue
        piece = _riga_per_i_dati(worktree, path, piece) or piece.replace("\0", "")  # G39: vedi reset_to
        if used + len(piece) > budget:
            skipped.append(_nome_da_mostrare(path))
            continue
        parts.append(piece)
        used += len(piece)
    if nascosti := _file_nascosti("".join(parts)):
        raise WorkspaceError("il QA non può giudicare un file che non vede. Git non mostra le righe di: "
                             + "; ".join(f"{_nome_da_mostrare(nome)} ({_cosa_fare(sicuro)})" for nome, sicuro in nascosti))
    text = f"File cambiati (tutti):\n{stat}\n\n```diff\n{''.join(parts)}```"
    if skipped:
        text += ("\n\nEsistono e sono cambiati, ma il diff non entra nello spazio: "
                 + ", ".join(skipped) + ". Non considerarli mancanti.")
    if muti:
        text += ("\n\nATTENZIONE: questi file sono cambiati, ma git non riesce a mostrare le loro righe: "
                 + ", ".join(muti) + ". Nessuno le ha rilette: segnalalo come problema, non darle per buone.")
    return text


TEST_PATH_RE = re.compile(r"(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]*$|_test\.\w+$|\.(test|spec)\.\w+$")


def is_test_path(path: str) -> bool:
    return bool(TEST_PATH_RE.search(path))


def missing_tests(worktree: Path, since: str) -> bool:
    """True se dalla base è cambiato codice ma nessun file di test."""
    names = git(worktree, "diff", "--name-only", since, "HEAD", check=False).splitlines()
    code = [n for n in names if re.search(r"\.(py|js|jsx|ts|tsx|swift|kt|go|rb)$", n) and not is_test_path(n)]
    return bool(code) and not any(is_test_path(n) for n in names)


def _top_level_names(tree: ast.Module) -> set[str] | None:
    """Nomi definiti in cima a un modulo; None se usa trucchi che li nascondono (import *, __getattr__)."""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name == "__getattr__":
                return None
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                if alias.name == "*":
                    return None
                names.add((alias.asname or alias.name).split(".")[0])
        else:
            for target in ast.walk(node):
                if isinstance(target, ast.Name) and isinstance(target.ctx, ast.Store):
                    names.add(target.id)
    return names


def static_problems(worktree: Path, since: str) -> list[str]:
    """Errori che i test possono non vedere, nei .py cambiati: sintassi e funzioni chiamate su un
    modulo del progetto che non le definisce (workspace.reset_to mai scritta, approvata dal QA)."""
    problems = []
    names = git(worktree, "diff", "--name-only", since, "HEAD", check=False).splitlines()
    for name in [n for n in names if n.endswith(".py") and (worktree / n).is_file()]:
        try:
            tree = ast.parse((worktree / name).read_text(), filename=name)
        except SyntaxError as err:
            problems.append(f"{name}:{err.lineno}: errore di sintassi: {err.msg}")
            continue
        local: dict[str, Path] = {}
        for node in ast.walk(tree):
            modules = []
            if isinstance(node, ast.Import):
                modules = [(a.asname or a.name, a.name) for a in node.names if "." not in a.name or a.asname]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                modules = [(a.asname or a.name, f"{node.module}.{a.name}" if node.module else a.name)
                           for a in node.names]
            for alias, dotted in modules:
                path = worktree / (dotted.replace(".", "/") + ".py")
                if path.is_file():
                    local[alias] = path
        cache: dict[Path, set[str] | None] = {}
        for node in ast.walk(tree):
            if (isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Load)
                    and isinstance(node.value, ast.Name) and node.value.id in local):
                path = local[node.value.id]
                if path not in cache:
                    try:
                        cache[path] = _top_level_names(ast.parse(path.read_text()))
                    except SyntaxError:
                        cache[path] = None
                defined = cache[path]
                if defined is not None and node.attr not in defined:
                    problems.append(f"{name}:{node.lineno}: {node.value.id}.{node.attr} non esiste in "
                                    f"{path.relative_to(worktree)}: scrivila o usa una funzione esistente")
    return sorted(set(problems))


_OPZIONE_AMMESSA_PIP = ("--hash=",)
PYPI = "https://pypi.org/simple/"
NPM_REGISTRO = "https://registry.npmjs.org/"
_DIPENDENZE_NPM = ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies", "overrides")


_NOME_PIP = r"[A-Za-z0-9][A-Za-z0-9._-]*"
_VERSIONE_PIP = r"(?:===|==|>=|<=|~=|!=|>|<)\s*[A-Za-z0-9.*+!-]+"
# Solo «nome[extra] versioni ; condizioni --hash=...»: tutto il resto (file:, cartelle, archivi,
# indirizzi, opzioni) pip potrebbe prenderlo come un pacchetto da costruire (K03).
RIGA_PIP_AMMESSA = re.compile(
    rf"(?P<nome>{_NOME_PIP})\s*(?:\[\s*{_NOME_PIP}(?:\s*,\s*{_NOME_PIP})*\s*\])?"
    rf"\s*(?:{_VERSIONE_PIP}(?:\s*,\s*{_VERSIONE_PIP})*)?"
    r"\s*(?:;[A-Za-z0-9_.'\" <>=!~(),-]+)?"
    r"(?:\s+--hash=[A-Za-z0-9]+:[0-9a-fA-F]+)*")
ARCHIVI_PIP = (".whl", ".zip", ".tar", ".tar.gz", ".tgz", ".tar.bz2", ".tbz", ".tar.xz", ".txz", ".tlz",
               ".tar.lz", ".tar.lzma")


def _riga_pip_non_ammessa(riga: str, cartelle: tuple[Path, ...] = ()) -> bool:
    """Vero se la riga non è solo nome, extra, versioni, condizioni e --hash, se il nome sembra un
    archivio o se esiste come file o cartella dove gira pip (lo prenderebbe come percorso)."""
    trovata = RIGA_PIP_AMMESSA.fullmatch(riga)
    # pip divide la riga sugli spazi e da un pezzo che inizia con «-» in poi legge opzioni (--no-binary...).
    opzioni = any(pezzo.startswith("-") and not pezzo.startswith(_OPZIONE_AMMESSA_PIP) for pezzo in riga.split())
    if not trovata or opzioni:
        return True
    nome = trovata.group("nome")
    return nome.lower().endswith(ARCHIVI_PIP) or any((cartella / nome).exists() for cartella in cartelle)


def _codifica_pip_non_ammessa(dati: bytes) -> str | None:
    """pip legge i requirements a modo suo (toglie il BOM, capisce UTF-16 e «# coding: ...»): un file
    che non è testo semplice potrebbe dire a pip cose che questo controllo non vede (K03)."""
    if any(b not in b"\t\n\r" and not 0x20 <= b <= 0x7e for b in dati):
        return "contiene caratteri invisibili o non semplici (BOM, UTF-16, accenti)"
    if any(re.search(r"coding[:=]", riga) for riga in dati.decode("ascii").splitlines()[:2]):
        return "dichiara una codifica («coding:») nelle prime righe"
    return None


def _versione_npm_non_ammessa(valore) -> bool:
    """Una dipendenza npm che non viene dal registro: git+, github:, utente/repo, file:, link:, http(s):."""
    if isinstance(valore, dict):
        return any(_versione_npm_non_ammessa(v) for v in valore.values())
    if not isinstance(valore, str):
        return True
    testo = valore.strip()
    if testo.startswith("npm:"):  # alias verso un altro pacchetto del registro: npm:nome@versione
        nome, _, versione = testo[4:].lstrip("@").partition("@")
        return not nome or _versione_npm_non_ammessa(versione)
    return ":" in testo or "/" in testo or testo.startswith((".", "~/"))


def dipendenze_non_ammesse(worktree: Path, changed: list[str]) -> str | None:
    """Perché i file delle dipendenze non si possono installare, oppure None. Con opzioni o indirizzi
    al posto dei nomi, pip e npm farebbero girare codice dei pacchetti (K03). Ogni file si legge
    una volta sola e senza seguire collegamenti: un collegamento a un segreto non si apre (K40)."""
    for name in changed:
        try:
            dati = scarico_pacchetti.leggi_una_volta(worktree, name)
        except scarico_pacchetti.ScaricoNonRiuscito as errore:
            return str(errore)
        if motivo := dipendenze_non_ammesse_nei_dati(worktree, name, dati):
            return motivo
    return None


def dipendenze_non_ammesse_nei_dati(worktree: Path, name: str, dati: bytes) -> str | None:
    """Il controllo di dipendenze_non_ammesse sui byte già letti di un file (K40: si controlla
    proprio quello che poi si scarica, non il file del lavoro che può cambiare)."""
    path = worktree / name
    if path.name.endswith(".txt"):
        if motivo := _codifica_pip_non_ammessa(dati):
            return f"{name}: {motivo}. Scrivi il file in testo semplice (solo lettere senza accenti, numeri e segni)"
        testo = dati.decode("ascii")
        if "\\" in testo:
            return f"{name}: contiene «\\» (righe spezzate): scrivi ogni pacchetto su una riga sola"
        for riga in testo.splitlines():
            riga = re.sub(r"(^|\s)#.*", "", riga).strip()
            if riga and _riga_pip_non_ammessa(riga, (worktree, path.parent)):
                return (f"{name}: riga non ammessa «{riga}». Scrivi solo nomi e versioni dei pacchetti "
                        "(niente opzioni, indirizzi, percorsi o git)")
    elif path.name == "pyproject.toml":
        try:
            dipendenze, per_costruire = scarico_pacchetti.dipendenze_pyproject(dati, name)
        except scarico_pacchetti.ScaricoNonRiuscito as errore:
            return str(errore)
        for voce in dipendenze + per_costruire:
            # Ogni voce diventa una riga del foglio di pip: niente a capo o caratteri strani (K63). «\» e «#»
            # li rifiuta già _riga_pip_non_ammessa, come ogni segno che non serve a nome e versione.
            if (any(not " " <= carattere <= "~" for carattere in voce)
                    or _riga_pip_non_ammessa(voce.strip(), (worktree, path.parent))):
                return (f"{name}: dipendenza non ammessa «{voce.encode('unicode_escape').decode('ascii')}». "
                        "Scrivi solo nomi e versioni dei pacchetti (niente opzioni, indirizzi, percorsi o git)")
    elif path.name == "package.json":
        try:
            contenuto = json.loads(dati.decode("utf-8"))
        except ValueError:
            return f"{name}: non è un JSON valido"
        for sezione in _DIPENDENZE_NPM:
            for pacchetto, versione in (contenuto.get(sezione) or {}).items() if isinstance(contenuto, dict) else ():
                if _versione_npm_non_ammessa(versione):
                    return (f"{name}: la dipendenza «{pacchetto}» in {sezione} non viene dal registro npm "
                            "(git, github, file, link o indirizzo): usa un nome e una versione del registro")
    return None


def _rifiuto(motivo: str) -> str:
    """Un comando che non installa niente: dice solo perché, ed esce con errore."""
    return f"printf '%s\\n' {shlex.quote(motivo)} >&2; exit 1"


# Programmi che installano a modo loro: leggono il loro file di blocco, ignorano PIP_* e vanno su
# internet. La casa non sa preparare la scorta per loro: meglio dirlo subito (K63).
INSTALLATORI_SCONOSCIUTI = ("uv", "uvx", "poetry")


def _installatore_sconosciuto(comando: str) -> str | None:
    """Il primo programma di INSTALLATORI_SCONOSCIUTI che il comando scritto a mano fa partire, anche
    come «python -m poetry» o con il percorso intero. Guarda il primo nome di ogni pezzo del comando."""
    for pezzo in re.split(r"&&|\|\||[;&|()\n]", comando):
        parole = [p for p in pezzo.split() if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=\S*", p)]
        if len(parole) > 2 and PurePosixPath(parole[0]).name.startswith("python") and parole[1] == "-m":
            parole = parole[2:]
        if parole and (nome := PurePosixPath(parole[0].strip("'\"")).name) in INSTALLATORI_SCONOSCIUTI:
            return nome
    return None


def _rifiuto_e_scorta_buttata(worktree: Path, motivo: str) -> str:
    """Il rifiuto, e la scorta di un giro precedente non resta: non corrisponde più a niente (K64)."""
    return _rifiuto(scarico_pacchetti.motivo_e_scorta_buttata(worktree, motivo))


def _verso_la_scorta(scorta: Path) -> str:
    """Per un comando scritto a mano (tests.install): pip e npm prendono i pacchetti solo dalla scorta."""
    voci = {"PIP_NO_INDEX": "1", "PIP_FIND_LINKS": str(scorta / "pip"), "PIP_ONLY_BINARY": ":all:",
            "npm_config_offline": "true", "npm_config_cache": str(scorta / "npm"),
            "npm_config_ignore_scripts": "true"}
    return "export " + " ".join(f"{nome}={shlex.quote(valore)}" for nome, valore in voci.items()) + "; "


def install_command(worktree: Path, since: str, tests_cfg: dict) -> str | None:
    """Comando che installa le dipendenze cambiate da `since`, oppure None se non serve.

    Senza, un requirements.txt nuovo fa fallire i test con ModuleNotFoundError: un errore che
    il Developer non può correggere, e i cicli finiscono a vuoto.

    I pacchetti li scarica qui la casa, fuori dal recinto (scarico_pacchetti); il comando che
    restituisce gira nel recinto e installa solo da quella scorta, senza rete (K40).
    """
    names = git(worktree, "diff", "--name-only", since, "HEAD", check=False).splitlines()
    changed = [n for n in names if (worktree / n).is_file() and (
        re.fullmatch(r"requirements[\w.-]*\.txt", PurePosixPath(n).name)
        or PurePosixPath(n).name in ("pyproject.toml", "package.json"))]
    if not changed:
        return None
    if motivo := dipendenze_non_ammesse(worktree, changed):
        # Niente scaricamento e niente installazione: il comando dice solo perché (K03, K40).
        return _rifiuto_e_scorta_buttata(worktree, motivo)
    words = shlex.split(tests_cfg.get("command") or "")
    python = words[0] if words and PurePosixPath(words[0]).name.startswith("python") else ""
    a_mano = tests_cfg.get("install")
    if a_mano and (programma := _installatore_sconosciuto(a_mano)):
        # Niente tentativi con la rete: si dice perché, con parole chiare (K63).
        return _rifiuto_e_scorta_buttata(worktree, (
            f"non so preparare i pacchetti per questo progetto: il comando di installazione usa «{programma}», "
            "che sceglie i pacchetti dal suo file di blocco e li prende da internet. Elenca i pacchetti in "
            "requirements.txt o in pyproject.toml e installali con pip"))
    da_scaricare = [n for n in changed if PurePosixPath(n).name == "package.json"
                    or ((n.endswith(".txt") or PurePosixPath(n).name == "pyproject.toml") and (python or a_mano))]
    if not da_scaricare and not a_mano:
        return None
    avvisi: list[str] = []
    try:
        scorta = scarico_pacchetti.scarica(worktree, da_scaricare, python or None, avvisi)
    except scarico_pacchetti.ScaricoNonRiuscito as errore:
        return _rifiuto(str(errore))
    # Gli avvisi dello scarico (per quale Python) si leggono in testa all'uscita dell'installazione.
    prima = "".join(f"printf '%s\\n' {shlex.quote(avviso)} >&2; " for avviso in avvisi)
    if a_mano:
        return Installazione(prima + _verso_la_scorta(scorta) + a_mano, scorta)
    commands = []
    for name in da_scaricare:
        path = PurePosixPath(name)
        if path.name.endswith(".txt") or path.name == "pyproject.toml":
            # Solo dalla scorta (niente indice, niente rete) e solo pacchetti già pronti (wheel).
            # -r: la copia controllata nella scorta, non il file del lavoro (K40).
            commands.append(f"{shlex.quote(python)} -m pip install -q --isolated --no-index "
                            f"--find-links {shlex.quote(str(scorta / 'pip'))} --only-binary=:all: "
                            f"-r {shlex.quote(str(scarico_pacchetti.foglio_dei_pacchetti(scorta, name)))}")
        else:
            # Solo dalla memoria di npm scaricata nella scorta; niente script, niente git (K03, K40).
            # La scorta nel recinto si legge e basta, e npm senza lockfile scrive nella sua memoria:
            # la si copia nella provvisoria del comando (K43, l'unica che il recinto lascia scrivere) e
            # la si toglie alla fine. La cartella si nomina: il mktemp del Mac non guarda TMPDIR.
            commands.append(f"(cd {shlex.quote(str(path.parent))} && m=$(mktemp -d \"${{TMPDIR:-/tmp}}/npm.XXXXXX\") && "
                            f"cp -R {shlex.quote(str(scorta / 'npm'))} \"$m/npm\" && "
                            f"npm install --offline --cache \"$m/npm\" --ignore-scripts "
                            f"--git=/usr/bin/false --registry={NPM_REGISTRO} --no-audit --no-fund; "
                            "e=$?; [ -n \"$m\" ] && rm -rf \"$m\"; exit $e)")
    return Installazione(prima + " && ".join(commands), scorta)


def reset_to(worktree: Path, sha: str) -> str:
    """Riporta il worktree della sessione al commit sha e restituisce il diff annullato.

    G39: senza i byte zero, che da quando si leggono tutti i file come testo possono arrivare fin qui. Questo testo
    finisce nell'archivio della casa (PostgreSQL), che li rifiuta: la sessione si fermerebbe con un errore."""
    undone = git(worktree, "diff", sha, "HEAD", check=False)
    git(worktree, "reset", "--hard", "--quiet", sha)
    return undone.replace("\0", "")


UNITTEST_FAIL_RE = re.compile(r"^(?:ERROR|FAIL): (\w+) \(([\w.]+)\)", re.M)
PYTEST_FAIL_RE = re.compile(r"^(?:FAILED|ERROR) ([\w./-]+\.py)(?:::\w+)*::(\w+)", re.M)


def _file_at(worktree: Path, sha: str, path: str) -> str | None:
    res = lancia_git(worktree, "show", f"{sha}:{path}", text=True)
    return res.stdout if res.returncode == 0 else None


def only_new_tests_fail(worktree: Path, green: str, output: str) -> bool:
    """True se tutti i test falliti sono nuovi, cioè non esistevano nel commit verde.

    Un test appena scritto che fallisce è lavoro in corso, non un test rotto: annullare il ciclo
    buttava via anche i test buoni e il Developer ripartiva da zero a ogni ciclo. Se non si
    riesce a capire quali test falliscono, si risponde False (meglio annullare che rompere).
    """
    names = {PurePosixPath(n).stem: n for n in git(worktree, "ls-tree", "-r", "--name-only", green,
                                                   check=False).splitlines() if n.endswith(".py")}
    failing = []
    for method, dotted in UNITTEST_FAIL_RE.findall(output):
        parts = dotted.split(".")
        if dotted.startswith("unittest.loader._FailedTest"):
            failing.append((names.get(method), None))  # modulo di test che non si importa più
        else:
            module = next((p for p in parts if p in names), None)
            failing.append((names.get(module) if module else None, method))
    failing += [(path, test) for path, test in PYTEST_FAIL_RE.findall(output)]
    if not failing:
        return False
    for path, test in failing:
        old = _file_at(worktree, green, path) if path else None
        if old is not None and (test is None or re.search(rf"def {re.escape(test)}\b", old)):
            return False  # esisteva già nel commit verde: è un test rotto davvero
    return True


def is_ancestor(worktree: Path, older: str, newer: str) -> bool:
    return lancia_git(worktree, "merge-base", "--is-ancestor", older, newer).returncode == 0


def commit_all(worktree: Path, message: str, protected: list[str] | None = None) -> str | None:
    """Commit locale di tutto ciò che è cambiato; None se non c'è niente da salvare.

    Prima si chiede a git l'elenco vero dei file cambiati: un file protetto torna com'era (K17),
    da qualunque strada sia stato cambiato (rinomina, nome strano, prove che lo riscrivono).
    `protected` aggiunge pattern a DEFAULT_PROTECTED, non li sostituisce.
    Con un «.git» nascosto nel lavoro non si salva niente (B86).
    """
    from tools import uscita_protetta
    ferma_git_annidati(worktree)
    for _ in range(2):  # sul Mac togliere un nome strano può togliere anche il file vero: il secondo passaggio lo rimette
        toccati = uscita_protetta.protetti_toccati(uscita_protetta.cambiati(worktree),
                                                   DEFAULT_PROTECTED + list(protected or []))
        for frase in uscita_protetta.rimetti(worktree, toccati):
            log.warning(frase)
            print(f"   ↩️  {frase}")
    git(worktree, "add", "-A")
    if not git(worktree, "status", "--porcelain").strip():
        return None
    identity = [] if git(worktree, "config", "user.email", check=False).strip() else [
        "-c", "user.name=Ai-Software-House", "-c", "user.email=ai-house@localhost"]
    git(worktree, *identity, "commit", "--quiet", "-m", message)
    return git(worktree, "rev-parse", "HEAD").strip()


# Chiavi riconoscibili dal prefisso, e assegnazioni di valori lunghi a nomi da segreto.
# B96: tutte le forme di chiave che il progetto usa. Il primo gruppo, se c'è, è il segreto; senza gruppo è tutto.
# Le più precise prima: una riga si segnala una volta sola, con il primo tipo che combacia.
SECRET_PATTERNS = [
    ("chiave privata", re.compile(r"-----BEGIN (?:[A-Z0-9]{1,20} ){0,3}PRIVATE KEY-----")),
    ("chiave Anthropic", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("chiave OpenAI o simile", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("token GitHub", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}|\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("token Sonar", re.compile(r"\bsq[pua]_[A-Za-z0-9]{30,}")),
    ("token Telegram", re.compile(r"(?<![\w:])\d{6,12}:[A-Za-z0-9_-]{35}(?![\w-])")),
    ("chiave AWS", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("chiave Google", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("indirizzo con dentro un segreto", re.compile(
        r"\b[A-Za-z][A-Za-z0-9+.-]{1,20}://[^\s:/@\"'`]{1,100}:([^\s/@\"'`]{3,200})@")),
    ("intestazione Bearer", re.compile(r"\bBearer\s{1,5}([A-Za-z0-9_.=+/-]{16,400})")),
    # G39b: si parte dalla parola, non dalle lettere che ha davanti: trova le stesse chiavi e non rilegge 60 volte la riga.
    ("valore assegnato a un nome da segreto", re.compile(
        r"(?i)(?:api[_-]?key|secret|password|passwd|token)[\w.-]{0,60}[\"']?\s{0,20}[:=]\s{0,20}[\"']([^\"'\s]{16,200})[\"']")),
    # Righe di .env e di shell senza virgolette: nome in maiuscolo, valore con almeno una cifra fino a fine riga.
    ("valore senza virgolette dato a un nome da segreto", re.compile(
        r"(?<![\w.])(?:export\s{1,5})?[A-Z][A-Z0-9_]{0,60}(?:API_?KEY|SECRET|PASSWORD|PASSWD|TOKEN)[A-Z0-9_]{0,60}"
        r"\s{0,5}=\s{0,5}((?=[A-Za-z0-9_./+:=-]{0,200}\d)[A-Za-z0-9_./+:=-]{16,200})\s{0,20}(?:#.{0,500})?$")),
]
# Valori finti tipici di esempi e documentazione.
# {nome} è un segnaposto di una f-string o di un modello (es. f"postgresql://{user}:{password}@…"), non una chiave.
PLACEHOLDER_RE = re.compile(r"(?i)x{4,}|\*{4,}|\.{3}|<|\$\{|\{[^{}]{1,60}\}|your|example|esempio|changeme|placeholder")


# G39b: una riga più lunga di così (caratteri) non si esamina e il controllo è rosso: non può tenere ferma la casa.
MASSIMO_RIGA = 1_000_000
RIGA_TROPPO_LUNGA = (f"riga con più di {MASSIMO_RIGA} caratteri: non si può controllare, può nascondere una chiave. "
                     "Va divisa in righe più corte, o il file va tolto dal lavoro")


def _chiavi_vere(riga: str, forma: re.Pattern[str]) -> Iterator[tuple[int, int]]:
    """Dove comincia e dove finisce ogni chiave vera di questa forma nella riga: tutte, non solo la prima (G39c).

    Un valore finto da esempio si salta, ma si guarda anche quello che gli sta dentro o attaccato
    (per esempio un commento in fondo alla riga)."""
    da = 0
    while trovato := forma.search(riga, da):
        gruppo = trovato.lastindex or 0
        inizio, fine = trovato.span(gruppo)
        finti = list(PLACEHOLDER_RE.finditer(riga, inizio, fine))
        if not finti:
            yield inizio, fine
            da = fine
        else:  # senza gruppo si riparte dopo l'ultimo pezzo finto: prima ogni risultato lo avrebbe ancora dentro
            da = inizio if gruppo else finti[-1].end()


def _tipo_segreto(riga: str) -> str | None:
    """Il tipo della prima chiave vera nella riga, o None (i valori finti da esempio non contano).

    G39: i byte zero non si vedono e si saltano: messi in mezzo a una chiave (o fra tutte le lettere, come nei testi
    a due byte di Windows) la spezzerebbero."""
    riga = riga.replace("\0", "")
    if len(riga) > MASSIMO_RIGA:
        return RIGA_TROPPO_LUNGA
    for kind, pattern in SECRET_PATTERNS:
        if next(_chiavi_vere(riga, pattern), None):
            return kind
    return None


def find_secrets_testo(testo: str, nome: str = "registro") -> list[dict]:
    """B96: chiavi in un testo che non è un diff (il registro delle prove che va nel testo della richiesta).

    Ogni riga si guarda per intero; il risultato ha il nome del testo, la riga e il tipo, mai il valore."""
    return [{"file": nome, "line": numero, "kind": kind}
            for numero, riga in enumerate((testo or "").split("\n"), 1) if (kind := _tipo_segreto(riga))]


def copri_segreti(testo: str) -> str:
    """B96: il testo con ogni chiave coperta: restano i primi 4 caratteri e «…». Il resto non cambia."""
    righe = (testo or "").split("\n")
    for _, pattern in SECRET_PATTERNS:
        righe = [_copri_riga(riga, pattern) for riga in righe]
    return "\n".join(righe)


def _copri_riga(riga: str, forma: re.Pattern[str]) -> str:
    """La riga con ogni chiave vera di questa forma coperta."""
    pezzi, arrivato = [], 0
    for inizio, fine in _chiavi_vere(riga, forma):
        pezzi += [riga[arrivato:inizio], riga[inizio:fine][:4], "…"]
        arrivato = fine
    return "".join(pezzi) + riga[arrivato:]


def find_secrets(diff: str, words: list[str] | None = None) -> list[dict]:
    """Possibili segreti nelle righe aggiunte di un diff unificato: file, riga e tipo, mai il valore.

    Args:
        diff: Diff unificato da analizzare.
        words: Lista opzionale di parole riservate (nomi clienti, argomenti sensibili).
               Se fornita, ogni riga aggiunta che contiene una di queste parole (case-insensitive)
               viene segnalata con tipo "parola riservata". La parola non appare nel risultato.
               Default None -> comportamento invariato (solo rilevamento secrets/chiavi).
    """
    found, path, line_no = [], None, 0
    for nascosto, sicuro in _file_nascosti(diff):  # B87: righe che non si vedono non si possono dire pulite
        found.append({"file": nascosto, "line": 0, "kind": "file che git non mostra: le righe nuove non si possono "
                      f"leggere. Che cosa fare: {_cosa_fare(sicuro)}"})
    words_lower = [w.lower() for w in words] if words else []
    for path, line_no, line in _righe_aggiunte(diff):
        if line is None:
            found.append({"file": path or "(file sconosciuto)", "line": line_no, "kind": DIFF_NON_LEGGIBILE})
            continue
        if kind := _tipo_segreto(line[1:]):
            found.append({"file": path, "line": line_no, "kind": kind})
        if words_lower:
            line_lower = line[1:].replace("\0", "").lower()
            for w in words_lower:
                if w in line_lower:
                    found.append({"file": path, "line": line_no, "kind": "parola riservata"})
                    break
    return found


# K84: «@@ -1,3 +1,4 @@»: quante righe del file vecchio e del nuovo ha il pezzo (senza numero vuol dire 1).
PEZZO_RE = re.compile(r"^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
DIFF_NON_LEGGIBILE = "diff non leggibile: una riga non torna con il conto del pezzo, le righe dopo potrebbero sfuggire"


def _righe_aggiunte(diff: str) -> Iterator[tuple[str | None, int, str | None]]:
    """(file, numero di riga, riga) per ogni riga aggiunta di un diff unificato, con il file giusto.

    K84: «+++ » vale come inizio di un file solo fuori dai pezzi «@@», contando le righe che ogni pezzo dichiara.
    Dentro un pezzo una riga aggiunta «++ x» (nel diff «+++ x») o tolta «-- x» («--- x») resta una riga del file.
    Le righe finiscono solo con «\\n», come per git: «\\r», «\\x0c», «\\x85» e simili restano dentro la riga.
    Una riga che non torna con il conto (o un pezzo che non si sa contare) non si salta in silenzio:
    esce con riga None, e chi legge la segnala.
    """
    path, line_no, vecchie, nuove = None, 0, 0, 0
    righe = diff.split("\n")
    for line in righe[:-1] if diff.endswith("\n") else righe:  # dopo l'ultimo a capo non c'è una riga
        if vecchie > 0 or nuove > 0:
            if line.startswith("\\"):
                continue
            if line[:1] in ("+", "-", " ", ""):
                vecchie -= line[:1] != "+"
                nuove -= line[:1] != "-"
                if line.startswith("+"):
                    yield path, line_no, line if path else None  # un file tolto non aggiunge righe
                    line_no += 1
                elif not line.startswith("-"):
                    line_no += 1
                continue
            yield path, line_no, None
            vecchie = nuove = 0
        if line.startswith("+++ "):
            path = riferimento_git.percorso_nuovo(line)  # K80: anche «+++ "b/perch\303\251.py"» e nomi con spazio
        elif pezzo := PEZZO_RE.match(line):
            vecchie, line_no, nuove = int(pezzo[1] or 1), int(pezzo[2]), int(pezzo[3] or 1)
        elif line.startswith("@@"):
            yield path, line_no, None
        elif line.startswith(("+", "-", " ")) and not line.startswith("--- "):
            yield path, line_no, None  # fuori dai pezzi git scrive solo intestazioni
            if line.startswith("+") and path:
                yield path, line_no, line
                line_no += 1
    if nuove > 0:  # il diff finisce prima delle righe nuove che il pezzo dichiara: tagliato
        yield path, line_no, None


def changed_files(worktree: Path, since: str) -> list[dict]:
    """File cambiati da `since` a HEAD, con modo git e contenuto in byte (None se cancellati)."""
    ferma_git_annidati(worktree)
    files: list[dict[str, str | bytes | None]] = []
    for line in git(worktree, "diff", "--name-status", "--no-renames", since, "HEAD").splitlines():
        status, path = line.split("\t", 1)
        if status.startswith("D"):
            files.append({"path": path, "mode": "100644", "content": None})
            continue
        mode = git(worktree, "ls-tree", "HEAD", "--", path).split(" ", 1)[0] or "100644"
        files.append({"path": path, "mode": mode, "content": (worktree / path).read_bytes()
                      if mode != "120000" else os.readlink(worktree / path).encode()})
    return files


# --- Server web per il simulatore ---------------------------------------------------------

class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # niente righe di log per ogni file servito
        pass


def serve_directory(path: Path) -> tuple[ThreadingHTTPServer, int]:
    """Serve `path` su 127.0.0.1 con una porta libera; il simulatore iOS raggiunge il Mac su localhost.

    Restituisce il server (da chiudere con .shutdown()) e la porta.
    """
    handler = functools.partial(_QuietHandler, directory=str(path))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]
