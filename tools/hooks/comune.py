"""Parti in comune degli hook di Claude Code: lettura dell'evento, risposta, comandi git.

Qui sta anche la lettura dei programmi che ne lanciano un altro (`sudo`, `env`, …), usata da più guardiani.

Ogni hook ha una funzione `da_evento(evento)` che ritorna None (via libera) oppure
(azione, motivo) con azione 'blocca', 'chiedi', 'avvisa' o 'consegna' (nota per Claude, non blocca). Qui si trasforma in risposta.
"""
import json
import os
import re
import select
import shlex
import signal
import subprocess
import sys
import time
from contextlib import suppress

# G52c: quanto può pensarci un guardiano che protegge. Per Claude Code un guardiano scaduto è un «sì», quindi il
# «no» lo dice lui, prima. È scritto qui e basta: nessuna variabile, file o evento lo cambia. Il tempo massimo in
# .claude/settings.json deve restare più lungo (tests/test_guardiano_fuori_tempo.py).
SECONDI = 8


def rispondi(evento, risultato):
    """Ritorna (codice_uscita, testo_stdout, testo_stderr) per l'evento e il risultato dell'hook."""
    if not risultato:
        return 0, "", ""
    azione, motivo = risultato
    if azione == "avvisa":
        return 0, json.dumps({"systemMessage": motivo}, ensure_ascii=False), ""
    if azione == "consegna":
        # Avviso che legge Claude (additionalContext) e una riga per chi guarda lo schermo. Non blocca niente.
        risposta = {"systemMessage": "Sessione lunga: Claude prepara il biglietto di consegna.",
                    "hookSpecificOutput": {"hookEventName": evento or "UserPromptSubmit", "additionalContext": motivo}}
        return 0, json.dumps(risposta, ensure_ascii=False), ""
    if evento == "Stop":
        if azione == "blocca":
            return 0, json.dumps({"decision": "block", "reason": motivo}, ensure_ascii=False), ""
        return 0, "", ""
    if azione == "blocca":
        return 2, "", motivo
    if azione == "chiedi":
        risposta = {"hookSpecificOutput": {
            "hookEventName": evento or "PreToolUse",
            "permissionDecision": "ask",
            "permissionDecisionReason": motivo,
        }}
        return 0, json.dumps(risposta, ensure_ascii=False), ""
    return 0, "", ""


def riferimento():
    """Ramo remoto dove la casa pubblica (origin/main oppure origin/sviluppo): stessa regola di tools/ramo_base.py."""
    nome = os.environ.get("RAMO_BASE", "").strip()
    if not nome and "unittest" not in sys.modules:  # le prove non leggono l'interruttore reale
        try:
            radice = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                                    capture_output=True, text=True, timeout=10, check=False).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            radice = ""
        try:
            nome = open(os.path.join(os.path.dirname(radice), "runs", "ramo-base.txt"), encoding="utf-8").read().strip() if radice else ""
        except OSError:
            nome = ""
    return "origin/" + (nome if re.match(r"^[A-Za-z0-9][A-Za-z0-9/_-]*$", nome) else "main")


def git(cwd, *argomenti, timeout=10):
    """Uscita di git come testo, vuota in caso di errore."""
    try:
        r = subprocess.run(["git", "-C", cwd or ".", *argomenti], capture_output=True,
                           text=True, timeout=timeout)
    except Exception:
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


NEL_DUBBIO = ("passa", "blocca")


def _nome():
    return os.path.splitext(os.path.basename(sys.argv[0] if sys.argv else ""))[0] or "senza nome"


def fermo(tipo_errore):
    """La frase di un guardiano che protegge e non è riuscito a controllare: nome e tipo d'errore, mai l'evento."""
    return (f"Il guardiano {_nome()} non è riuscito a controllare ({tipo_errore}): per sicurezza fermo. "
            "Riprova, e se continua dillo a Titolare.")


def fuori_tempo():
    """La frase di un guardiano che protegge e non ha finito in tempo."""
    return (f"Il guardiano {_nome()} non ha finito in {SECONDI} secondi: per sicurezza fermo. Il comando o il testo è "
            "troppo lungo da giudicare: accorcialo o spezzalo in pezzi più piccoli. Se è già corto riprova, e se "
            "continua dillo a Titolare.")


def _giudizio(da_evento):
    """(codice_uscita, testo_stdout, testo_stderr) per l'evento che arriva da stdin."""
    evento = json.load(sys.stdin)
    if not isinstance(evento, dict):
        raise ValueError
    return rispondi(evento.get("hook_event_name"), da_evento(evento))


def _giudica_nel_tubo(da_evento, scrittura):
    """Il processo che giudica: scrive la risposta nel tubo e si spegne, qualunque cosa succeda.

    La sveglia qui serve solo se chi aspetta è stato ucciso: senza, un conto infinito girerebbe da solo per sempre.
    Con il gesto di partenza (SIG_DFL) è il sistema a spegnere il processo, anche in mezzo a un conto senza pause.
    """
    risposta = [2, "", fermo("SystemExit")]  # vale se il guardiano esce da solo: chi non risponde non dice «sì»
    try:
        signal.signal(signal.SIGALRM, signal.SIG_DFL)
        signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGALRM])
        signal.setitimer(signal.ITIMER_REAL, SECONDI + 1)
        risposta = _giudizio(da_evento)
    except Exception as errore:
        risposta = [2, "", fermo(type(errore).__name__)]
    finally:
        with suppress(Exception), os.fdopen(scrittura, "wb") as tubo:
            tubo.write(json.dumps(risposta).encode("ascii"))
        os._exit(0)


def _leggi(lettura):
    """Quello che arriva dal tubo fino alla fine, oppure None se passano SECONDI."""
    scadenza = time.monotonic() + SECONDI
    pezzi = []
    while select.select([lettura], [], [], max(0, scadenza - time.monotonic()))[0]:
        pezzo = os.read(lettura, 65536)
        if not pezzo:
            return b"".join(pezzi)
        pezzi.append(pezzo)
    return None


def _entro_il_tempo(da_evento):
    """Come `_giudizio`, ma giudica un processo figlio e qui si guarda l'orologio.

    Un orologio nello stesso processo non basta: mentre Python è dentro un conto senza pause (un'espressione
    regolare lentissima, per esempio) non esegue nient'altro. Da un altro processo invece si può sempre fermare.
    """
    lettura, scrittura = os.pipe()
    figlio = os.fork()
    if figlio == 0:
        os.close(lettura)
        _giudica_nel_tubo(da_evento, scrittura)
    os.close(scrittura)
    try:
        risposta = _leggi(lettura)
    finally:
        os.close(lettura)
        with suppress(OSError):  # se l'ha già raccolto il sistema non c'è più niente da fermare
            os.kill(figlio, signal.SIGKILL)
            os.waitpid(figlio, 0)
    if risposta is None:
        return 2, "", fuori_tempo()
    if not risposta:
        raise ChildProcessError  # il figlio è caduto senza rispondere
    return json.loads(risposta)


def esegui(da_evento, nel_dubbio="passa"):
    """Legge l'evento da stdin, chiama `da_evento` e risponde.

    Se qualcosa si rompe: con `nel_dubbio="passa"` via libera (i guardiani che danno solo consigli); con
    `"blocca"` uscita 2 e la frase di `fermo` (i guardiani che proteggono), e uscita 2 anche se il guardiano non
    finisce in SECONDI (G52c). Un evento che il guardiano lascia passare senza errori passa in tutti e due i casi.
    """
    if nel_dubbio not in NEL_DUBBIO:
        raise ValueError(f"nel_dubbio deve essere uno di {NEL_DUBBIO}")
    try:
        codice, out, err = (_entro_il_tempo if nel_dubbio == "blocca" else _giudizio)(da_evento)
    except Exception as errore:
        if nel_dubbio == "blocca":
            print(fermo(type(errore).__name__), file=sys.stderr)
            sys.exit(2)
        sys.exit(0)
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(codice)


def campo(evento, nome):
    """Valore di un campo di tool_input, testo vuoto se manca."""
    dati = evento.get("tool_input")
    valore = dati.get(nome) if isinstance(dati, dict) else None
    return valore if isinstance(valore, str) else ""


def stato_dir():
    """Cartella dove gli hook ricordano cose fra un evento e l'altro."""
    cartella = os.environ.get("HOOK_STATO") or os.path.expanduser("~/.claude/hook-stato")
    os.makedirs(cartella, exist_ok=True)
    return cartella


# I comandi che ne lanciano un altro (G57c, spostati qui da main_protetto con G57e: li leggono due guardiani).
_ASSEGNA = re.compile(r"[A-Za-z_]\w*=")
DAVANTI = {"env", "command", "nohup", "exec", "time", "!", "builtin", "nice", "sudo", "timeout", "then", "do",
           "else", "elif", "if", "while", "until", "{", "}", "fi", "done", "export", "local", "declare", "readonly",
           "typeset", "busybox"}
# Le opzioni con un valore dei programmi che ne lanciano un altro: (lettere, nomi lunghi, quelle che scelgono la cartella).
# `-n` vuole un numero per nice e niente per sudo: con un elenco solo per tutti la parola dopo si perdeva
LANCIATORI = {
    "env": ("uCSPa", ("--unset", "--chdir", "--split-string", "--argv0"), ("C", "--chdir")),
    "sudo": ("CDghpRrtTUu", ("--close-from", "--chdir", "--group", "--host", "--prompt", "--chroot", "--role", "--type",
                             "--command-timeout", "--other-user", "--user"), ("D", "--chdir")),
    "doas": ("aCu", (), ()), "nice": ("n", ("--adjustment",), ()), "timeout": ("ks", ("--kill-after", "--signal"), ()),
    "exec": ("a", (), ()), "time": ("fo", ("--format", "--output"), ()),
}


def _opzione_del_lanciatore(nome, parola):
    """(opzione, valore attaccato) se `parola` è un'opzione con un valore di `sudo`, `env`, …, anche unita ad altre
    (`-iC x`), accorciata (`--ch x`) o con il valore attaccato (`-Cx`, `--chdir=x`); altrimenti None."""
    lettere, lunghe, _ = LANCIATORI.get(nome, ("", (), ()))
    if parola.startswith("--"):
        scritta, _, valore = parola.partition("=")
        return next(((lunga, valore) for lunga in lunghe if len(scritta) > 2 and lunga.startswith(scritta)), None)
    trovata = re.fullmatch(rf"-[^{lettere}]*([{lettere}])(.*)", parola, re.S) if lettere else None
    return trovata and trovata.groups()


def _salta_le_opzioni(nome, parole, i):
    """Le opzioni di `nome` da `parole[i]` in poi: (dove finiscono, le cartelle che scelgono). Il testo di `env -S` prende il
    suo posto dentro `parole`."""
    cartelle = []
    while i < len(parole) and parole[i].startswith("-") and parole[i] != "-":
        opzione, valore = _opzione_del_lanciatore(nome, parole[i]) or ("", "")
        i += 1
        if opzione and not valore:
            valore, i = "".join(parole[i:i + 1]), i + 1
        if opzione and opzione in LANCIATORI[nome][2]:
            cartelle.append(valore)
        if nome == "env" and opzione in ("S", "--split-string"):
            with suppress(ValueError):  # un apice che non si chiude
                parole[i:i] = shlex.split(valore)
    return i, cartelle


def passa_il_lanciatore(parole, i):
    """Se `parole[i]` è un'assegnazione o un programma che lancia il comando scritto dopo (`sudo`, `env`, …): (dove comincia
    quello che c'è dopo le sue opzioni, le cartelle che sceglie con `env -C x`, `sudo -D x`). None se non lancia niente."""
    if i >= len(parole):
        return None
    nome = os.path.basename(parole[i]).lower()
    if not (_ASSEGNA.match(parole[i]) or nome in DAVANTI or nome in LANCIATORI):
        return None
    i, cartelle = _salta_le_opzioni(nome, parole, i + 1)
    return i + (nome == "timeout"), cartelle  # `timeout`: anche la durata
