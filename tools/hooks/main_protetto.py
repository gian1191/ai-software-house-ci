#!/usr/bin/env python3
"""Hook PreToolUse (Bash): niente push forzati, niente scritture dirette su main, niente PR che partono da main."""
import ast
import os
import re
import shlex
import sys
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

PROTETTI = ("main", "master", "cartella-condivisa")  # l'ultimo è il ramo della cartella condivisa
# K61: i rami che non si cancellano e i pezzi di nome da togliere stanno in un posto solo, tools/ramo_base.py e
# tools/rami_protetti.py. Quei due file non sono protetti, questo sì: per questo il gancio li LEGGE COME TESTO e non
# li esegue mai (un import farebbe girare dentro il gancio ogni riga del file, anche una che lo spegne), la copia di
# scorta qui sotto vale sempre, e i due file possono solo AGGIUNGERE rami e pezzi di nome, mai toglierne. Un nome è
# protetto se lo è pulito in uno dei due modi (solo scorta, o scorta più progetto). tests/test_rete_rami_protetti.py
# tiene la scorta uguale, nome per nome, agli elenchi veri, così non si dimentica di aggiornarla.
_SCORTA_NON_CANCELLABILI = ("main", "master", "HEAD", "sviluppo", "cartella-condivisa")
_SCORTA_PREFISSI = ("refs/heads/", "refs/remotes/", "remotes/", "origin/", "heads/", "/")
_RADICE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_MASSIMO = 200_000  # byte: un file più grande non si legge, resta la scorta


def _testi_nel_file(relativo, nome):
    """I testi assegnati a `nome` in un file del progetto del gancio (mai della cartella di lavoro); () se non si può.

    Il file si legge con `ast` e si prende solo un elenco di testi non vuoti scritto per esteso: nessuna riga del file
    viene eseguita. Qualunque cosa non vada (file che manca, che non è un file, troppo grande, rotto, un valore che
    non è un elenco di testi) lascia solo la scorta: il gancio non deve mai fermarsi all'avvio."""
    try:
        percorso = os.path.join(_RADICE, *relativo.split("/"))
        if not os.path.isfile(percorso):  # niente cartelle, code (fifo) o dispositivi: si leggerebbero all'infinito
            return ()
        with open(percorso, "rb") as file:
            testo = file.read(_MASSIMO + 1)
        trovati = []
        for nodo in ast.parse(testo).body if len(testo) <= _MASSIMO else ():
            if isinstance(nodo, ast.Assign) and any(isinstance(t, ast.Name) and t.id == nome for t in nodo.targets):
                valore = ast.literal_eval(nodo.value)
                if not isinstance(valore, (tuple, list)) or not all(isinstance(v, str) and v.strip() for v in valore):
                    return ()
                trovati.extend(v.lower() for v in valore)
        return tuple(trovati)
    except Exception:  # nel dubbio la scorta: il gancio non deve mai aprirsi
        return ()


# confrontati con il nome già in minuscolo: prima la scorta, poi quelli che il progetto aggiunge
NON_CANCELLABILI = tuple(dict.fromkeys((*(n.lower() for n in _SCORTA_NON_CANCELLABILI),
                                        *_testi_nel_file("tools/ramo_base.py", "PROTETTI"))))
_PREFISSI_PROGETTO = tuple(dict.fromkeys((*_SCORTA_PREFISSI, *_testi_nel_file("tools/rami_protetti.py", "_PREFISSI"))))


def _nome_semplice(ramo, prefissi):
    """Come tools/rami_protetti.nome_semplice: toglie i pezzi in ciclo, senza badare alle maiuscole."""
    nome = (ramo or "").strip()
    cambiato = True
    while cambiato:
        cambiato = False
        for prefisso in prefissi:
            if nome.lower().startswith(prefisso):
                nome, cambiato = nome[len(prefisso):].strip(), True
    return nome


MOTIVO_CANCELLA = "Mai cancellare main o sviluppo, per nessun motivo."
MOTIVO_FORZA = "Mai forzare un push."
MOTIVO_TUTTI = ("Mai pubblicare tutti i rami insieme (--mirror, --prune, --all, l'asterisco) e mai cambiare "
                "le impostazioni di git che decidono cosa fa il push (remote, push, alias, branch, url, include, "
                "extensions.worktreeConfig), in nessun file dove git le legge (.git/config, .git/config.worktree, "
                "~/.gitconfig, ~/.config/git/config, /etc/gitconfig) e nemmeno con git config -e: "
                "possono sparire main e sviluppo. Pubblica solo il tuo ramo, per nome.")
MOTIVO_GANCI = ("Mai saltare o spegnere il lucchetto di git: niente --no-verify, niente core.hooksPath, niente file "
                "scritti, spostati o cancellati in tools/git-hooks/ o .git/hooks/ da un comando. Le modifiche vere al "
                "lucchetto passano da una richiesta di unione.")
MOTIVO_CHIARO = ("Scrivi il comando in chiaro, senza variabili e senza comandi annidati: questo invio (o questa "
                 "scrittura nelle impostazioni o nei ganci di git) ha un pezzo che il guardiano non sa leggere "
                 "($, apici inversi, *, ?, [, {, xargs, find -exec, virgolette non chiuse, troppi comandi uno "
                 "dentro l'altro). Riscritto in una riga semplice, passa.")
MOTIVO_BASE = ("Mai usare i comandi di base di git che scrivono i rami (send-pack, update-ref, fast-import, "
               "subtree push, branch -f/-m) su main o sviluppo. Pubblica il tuo ramo con git push, per nome.")
MOTIVO_MAIN = "Mai scrivere direttamente su main: usa il tuo ramo e tools/session_sync.sh land."
MOTIVO_PR = ("Mai aprire una PR che parte da main: resta poi attaccata a ogni thread, anche dopo l'unione. "
             "Per portare main in sviluppo c'è tools/promozione_allinea.py; altrimenti parti da un ramo tuo.")


def _pr_da_protetto(parole, ramo):
    """`gh pr create` con testa main (scritta, o sottintesa perché si è su main) e la stessa cosa via `gh api`."""
    if len(parole) < 3 or os.path.basename(parole[0]) != "gh":
        return False
    crea = parole[1:3] == ["pr", "create"]
    api = parole[1] == "api" and any(re.search(r"repos/[^/]+/[^/]+/pulls$", p) for p in parole)
    if not (crea or api):
        return False
    testa = None
    for i, parola in enumerate(parole):
        if crea and parola in ("--head", "-H") and i + 1 < len(parole):
            testa = parole[i + 1]
        elif crea and parola.startswith(("--head=", "-H")) and len(parola) > 2:
            testa = parola.removeprefix("--head=").removeprefix("-H").removeprefix("=")
        elif api and "head=" in parola:
            testa = parola.split("head=", 1)[1]
    if testa is None:
        return crea and ramo in PROTETTI
    return testa.split(":")[-1] in PROTETTI


def _punta_a_protetto(argomento):
    """K58: anche `HEAD:heads/main`, `x:/main` e `x:HEADS/Main` scrivono in main."""
    return _tra(argomento, PROTETTI)


def _nomi_ramo(argomento):
    """I nomi semplici, minuscoli: «heads/main», «/main», «HEADS/Main» diventano «main» (K57: git completa da solo).

    Due puliture, con i soli pezzi di scorta e con quelli in più del progetto: basta che una dia un ramo protetto.
    Così un pezzo aggiunto al progetto (per esempio «ma», che farebbe di «main» un «in») non nasconde niente."""
    pezzo = argomento.split(":")[-1]
    return {_nome_semplice(pezzo, _SCORTA_PREFISSI).lower(), _nome_semplice(pezzo, _PREFISSI_PROGETTO).lower()}


def _tra(argomento, elenco):
    """Vero se una delle due puliture del nome dà un ramo dell'elenco."""
    return any(nome in elenco for nome in _nomi_ramo(argomento))


def _corta(parola):
    """Un gruppo di lettere corte con un solo trattino: `-qd` vale `-q -d`."""
    return re.fullmatch(r"-[A-Za-z0-9]+", parola) is not None


def _inizio_di(parola, intera, minimo):
    """`--del` è l'inizio di `--delete`: git accetta le forme accorciate. Il valore dopo `=` non conta."""
    nome = parola.split("=", 1)[0]
    return len(nome) >= len(minimo) and nome.startswith(minimo) and intera.startswith(nome)


def _ha_cancella(opzioni, branch=False):
    """K58: `--delete` e ogni suo inizio da `--d`, o una lettera `d` tra le corte (per `git branch` anche `D`)."""
    lettere = "dD" if branch else "d"
    return any(_inizio_di(o, "--delete", "--d") or (_corta(o) and any(c in o[1:] for c in lettere))
               for o in opzioni)


def _ha_forza(opzioni):
    """K58: ogni `--force…` (anche `--force-with…`, `--force-if-includes`), ogni inizio da `--for`, una `f` tra le corte."""
    return any(o.startswith("--force") or _inizio_di(o, "--force", "--for") or (_corta(o) and "f" in o[1:])
               for o in opzioni)


def _cancella_protetto(resto):
    """`git push origin --delete sviluppo`, `git push origin :sviluppo`, `git branch -D sviluppo`."""
    if resto[0] == "push":
        parole = [p for p in resto[1:] if not p.startswith("-")][1:]
        con_delete = _ha_cancella(resto[1:])
        return any(_tra(p, NON_CANCELLABILI) and (con_delete or p.startswith(":")) for p in parole)
    if resto[0] == "branch" and _ha_cancella(resto[1:], branch=True):
        return any(_tra(p, NON_CANCELLABILI) for p in resto[1:] if not p.startswith("-"))
    return False


# minimi bassi: nel dubbio si blocca (PR 847: `--mi` per git è già `--mirror`)
_TUTTI = (("--mirror", "--m"), ("--prune", "--pr"), ("--all", "--al"), ("--branches", "--b"))
_RIF_API = re.compile(r"repos/[^/]+/[^/]+/(?:git/refs/heads/(?P<rif>.+)|branches/(?P<prot>.+)/protection)$", re.I)
# opzioni di git che vogliono un valore staccato: `git --git-dir .git push …` (PR 847)
_GIT_CON_VALORE = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env",
                   "--attr-source", "--list-cmds")
# PR 847: per famiglia, non caso per caso. Queste impostazioni cambiano cosa fa `git push`.
# K66: anche `extensions.worktreeConfig`, che fa leggere a git un file in più (.git/config.worktree)
_CHIAVE_TUTTI = re.compile(r"(remote|push|alias|branch|url|include|includeif)\.|extensions\.worktreeconfig\b", re.I)
# K68: la chiave che dice a git dove sta il lucchetto
_CHIAVE_GANCI = re.compile(r"core\.hookspath\b", re.I)
_CONFIG_TOGLIE = ("--unset", "--unset-all", "unset", "--remove-section", "remove-section")
_CONFIG_LEGGE = ("--get", "--get-all", "--get-regexp", "--get-urlmatch", "get", "-l", "--list", "list",
                 *_CONFIG_TOGLIE)
_CONFIG_SCRIVE = ("set", "--add", "--replace-all", "--rename-section", "rename-section")
_CONFIG_CON_VALORE = ("--file", "-f", "--blob", "--type", "--default", "--comment", "--value")
# Terzo controllo PR 847: `.git/config` scritto a mano in qualunque forma di percorso.
_CARTELLA_GIT = re.compile(r"(^|[/\s\"'(])\.git(/|$|[\s\"')])|git-dir|git-common-dir|GIT_DIR", re.I)
_NOME_CONFIG = re.compile(r"(^|[/\s\"'=])config(\.worktree)?($|[\s\"');])")
# K66: i file di impostazioni fuori dal progetto: ~/.gitconfig, ~/.config/git/config, /etc/gitconfig
_FILE_CONFIG_FUORI = re.compile(r"(^|[/\s\"'=~])(\.?gitconfig|git/config)($|[\s\"');])")
_SCRITTURE = re.compile(r"\d*>>?\|?(?P<rr>.*)|\btee\b(?P<tee>.*)|\bdd\b.*\bof=(?P<dd>\S*)|\b(sed|perl)\b.*\s-i\S*(?P<si>.*)"
                        r"|\b(cp|mv|ln|install|truncate)\b(?P<cp>.*)")
# comandi di base che scrivono i rami senza passare da `git push`
_BASE_SEMPRE = ("send-pack", "http-push", "fast-import")


def _percorso_pulito(testo):
    """`.git//config` e `./.git/./config` diventano `.git/config`."""
    testo = re.sub(r"/(\./)+", "/", testo)
    return re.sub(r"/{2,}", "/", testo)


def _scrive_config(pezzo, dentro_git):
    """Una scrittura il cui bersaglio è `config` dentro `.git` (o dopo `cd .git`); leggere `.git/config` resta libero."""
    for trovato in _SCRITTURE.finditer(_percorso_pulito(pezzo)):
        bersaglio = next((v for v in trovato.groupdict().values() if v is not None), "")
        if trovato.group("cp") is not None:
            bersaglio = (bersaglio.split() or [""])[-1]
        if (_NOME_CONFIG.search(bersaglio) and (dentro_git or _CARTELLA_GIT.search(bersaglio))
                or _FILE_CONFIG_FUORI.search(bersaglio)):
            return True
    return False


def _entra_in_git(cartella):
    """`cd .git`, `cd ../../.git`, `cd "$(git rev-parse --git-dir)"`."""
    return _CARTELLA_GIT.search(_percorso_pulito(cartella).rstrip("/")) is not None


def _base_su_protetto(resto):
    """`git send-pack`, `http-push`, `fast-import`, `subtree push`: sempre. `update-ref`, `symbolic-ref` e
    `branch -f/-m/-c` solo se toccano main o sviluppo."""
    comando, argomenti = resto[0], resto[1:]
    if comando in _BASE_SEMPRE or (comando == "subtree" and "push" in argomenti):
        return True
    # «HEAD» scritto così è il commit attuale, non un ramo: `git branch -f ai/x HEAD` resta libero (K61)
    nomina = any(_tra(p, NON_CANCELLABILI) for p in argomenti if not p.startswith("-") and p != "HEAD")
    if comando in ("update-ref", "symbolic-ref"):
        return nomina or "--stdin" in argomenti
    if comando == "branch":
        sposta = any(o.startswith("--force") or _inizio_di(o, "--force", "--for") or _inizio_di(o, "--move", "--mo")
                     or _inizio_di(o, "--copy", "--cop") or (_corta(o) and any(c in o[1:] for c in "fmMcC"))
                     for o in argomenti)
        return sposta and nomina
    return False


def _indirizzo_api(parola):
    """L'indirizzo come lo vede GitHub: `%2F` decodificato, senza `#…`, `?…` e barre finali (PR 847)."""
    prima = None
    while prima != parola:
        prima, parola = parola, unquote(parola)
    return re.split(r"[#?]", parola, maxsplit=1)[0].rstrip("/")


def _config_tutti(valori):
    """`-c remote.origin.push=:sviluppo` o `remote.origin.mirror=true`: `git push origin` cancella o fa un mirror."""
    return any(_CHIAVE_TUTTI.match(v.removeprefix("--config-env=")) for v in valori)


def _config_ganci(valori):
    """K68: `-c core.hooksPath=/dev/null` o `--config-env=core.hooksPath=X`: il push salta il lucchetto."""
    return any(_CHIAVE_GANCI.match(v.removeprefix("--config-env=")) for v in valori)


def _tocca_ganci(parola):
    """La chiave `core.hooksPath`, o tutta la sezione `core` (togliendola sparisce anche lei)."""
    return _CHIAVE_GANCI.match(parola) is not None or parola.lower() == "core"


def _git_config(resto):
    """`git config alias.p '…'`, `config set push.default …`, `--add remote.origin.push …`: scrivere è vietato.
    Leggere (`git config remote.origin.push`, `--get`) e togliere (`--unset`) restano liberi, tranne togliere
    `core.hooksPath` (K68). `git config -e` è sempre vietato (K66): l'editor può scrivere qualunque cosa.
    Ritorna il motivo, o None."""
    if resto[0] != "config":
        return None
    if any(p in ("-e", "edit") or _inizio_di(p, "--edit", "--ed") for p in resto[1:]):
        return MOTIVO_TUTTI
    if any(p in _CONFIG_LEGGE for p in resto[1:]):
        toglie = any(p in _CONFIG_TOGLIE for p in resto[1:])
        return MOTIVO_GANCI if toglie and any(_tocca_ganci(p) for p in resto[1:] if not p.startswith("-")) else None
    argomenti, salta = [], False
    for p in resto[1:]:
        if salta:
            salta = False
        elif p in _CONFIG_CON_VALORE:
            salta = True
        elif not p.startswith("-") and p not in _CONFIG_SCRIVE:
            argomenti.append(p)
    scrive = len(argomenti) >= 2 or any(p in _CONFIG_SCRIVE for p in resto[1:])
    if scrive and any(_tocca_ganci(p) for p in argomenti):
        return MOTIVO_GANCI
    return MOTIVO_TUTTI if scrive and any(_CHIAVE_TUTTI.match(p) for p in argomenti) else None


def _remote_mirror(resto):
    """`git remote add --mirror=push o2 …`: poi un semplice `git push o2` è un mirror."""
    return resto[0] == "remote" and any(_inizio_di(p, "--mirror", "--m") for p in resto[1:])


def _variabili_config(parole):
    """`GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.origin.push …` o `GIT_CONFIG_PARAMETERS=…`, anche dopo `export`/`env`."""
    return any(re.match(r"GIT_CONFIG\w*=", p) for p in parole)


def _tutti_i_rami(opzioni, refspec):
    """K59: `--mirror`, `--prune`, `--all`, `--branches` (anche accorciati), un `*` o una destinazione vuota."""
    return (any(_inizio_di(o, intera, minimo) for o in opzioni for intera, minimo in _TUTTI)
            or any("*" in p or "" in _nomi_ramo(p) for p in refspec))


def _gh_api_protetto(parole):
    """K59: `gh api -X DELETE|PATCH …/git/refs/heads/main` e `-X DELETE …/branches/sviluppo/protection`."""
    if len(parole) < 2 or os.path.basename(parole[0]) != "gh" or parole[1] != "api":
        return None
    metodo, indirizzi = "", []
    for i, parola in enumerate(parole[2:], start=2):
        if parola in ("-X", "--method") and i + 1 < len(parole):
            metodo = parole[i + 1]
        elif parola.startswith(("-X", "--method=")):
            metodo = parola.removeprefix("--method=").removeprefix("-X").removeprefix("=")
        trovato = _RIF_API.search(_indirizzo_api(parola))
        if trovato:
            indirizzi.append(trovato)
    metodo = metodo.upper()
    for trovato in indirizzi:
        if trovato.group("rif") is not None and _tra(trovato.group("rif"), NON_CANCELLABILI):
            if metodo == "DELETE":
                return MOTIVO_CANCELLA
            if metodo == "PATCH":
                return MOTIVO_FORZA
        if trovato.group("prot") is not None and metodo == "DELETE" and _tra(trovato.group("prot"), NON_CANCELLABILI):
            return MOTIVO_CANCELLA
    return None


def _segmento(parole, ramo, ramo_di):
    if "session_sync.sh" in " ".join(parole[:2]):
        return None
    if _variabili_config(parole):
        return ("blocca", MOTIVO_TUTTI)
    if _pr_da_protetto(parole, ramo):
        return ("blocca", MOTIVO_PR)
    motivo_api = _gh_api_protetto(parole)
    if motivo_api:
        return ("blocca", motivo_api)
    if not parole or parole[0] != "git":
        return None
    resto, valori = parole[1:], []
    while resto and resto[0].startswith("-"):  # git -C cartella ...
        if resto[0] == "-C" and len(resto) > 1 and ramo_di:
            ramo = ramo_di(resto[1])
        if resto[0] in _GIT_CON_VALORE:
            valori.extend(resto[1:2])
            resto = resto[2:]
        else:
            valori.append(resto[0].removeprefix("-c"))
            resto = resto[1:]
    if not resto:
        return None
    if _config_ganci(valori):
        return ("blocca", MOTIVO_GANCI)
    motivo_config = _git_config(resto)
    if motivo_config:
        return ("blocca", motivo_config)
    if _config_tutti(valori) or _remote_mirror(resto):
        return ("blocca", MOTIVO_TUTTI)
    if _cancella_protetto(resto):
        return ("blocca", MOTIVO_CANCELLA)
    if _base_su_protetto(resto):
        return ("blocca", MOTIVO_BASE)
    if resto[0] == "commit":
        return ("blocca", MOTIVO_MAIN) if ramo in PROTETTI else None
    if resto[0] != "push":
        return None
    opzioni = [p for p in resto[1:] if p.startswith("-")]
    altri = [p for p in resto[1:] if not p.startswith("-")]
    if _ha_forza(opzioni) or any(p.startswith("+") for p in altri):
        return ("blocca", MOTIVO_FORZA)
    refspec = altri[1:]
    if _tutti_i_rami(opzioni, refspec):
        return ("blocca", MOTIVO_TUTTI)
    if any(_inizio_di(o, "--no-verify", "--no-v") for o in opzioni):  # K68: git accetta anche `--no-v`
        return ("blocca", MOTIVO_GANCI)
    if _ha_cancella(opzioni):
        return None
    if any(_punta_a_protetto(p) for p in refspec) or (not refspec and ramo in PROTETTI):
        return ("blocca", MOTIVO_MAIN)
    return None


def _testi_incorporati(comando):
    """Divide i blocchi `<<EOF ... EOF` dal resto: ritorna (comando senza blocchi, testi dei blocchi).

    I blocchi sono testo, non comandi; K67: se li legge una shell o un altro linguaggio, si giudicano anche loro."""
    righe, corpi, fine = [], [], None
    for riga in (comando or "").split("\n"):
        if fine is None:
            righe.append(riga)
            trovato = re.search(r"<<-?\s*['\"]?([A-Za-z_]\w*)['\"]?", riga)
            fine = trovato.group(1) if trovato else None
            if fine:
                corpi.append([])
        elif riga.strip() == fine:
            fine = None
        else:
            corpi[-1].append(riga)
    return "\n".join(righe), ["\n".join(c) for c in corpi]


def _senza_testi_incorporati(comando):
    """Toglie i blocchi `<<EOF ... EOF`: sono testo, non comandi."""
    return _testi_incorporati(comando)[0]


# ---------------------------------------------------------------------------------------------------------------
# K67: il guardiano legge il comando come un testo. Prima lo pulisce dalle stranezze semplici (virgolette in mezzo
# alle parole, parole davanti al comando, percorso del programma, maiuscole, redirezioni attaccate, separatori), poi
# rilegge come comandi a sé i pezzi annidati (`sh -c`, `eval`, `$(…)`, apici inversi, `env -S`, `find -exec`,
# `xargs`, testi passati a una shell) e, se resta un pezzo che non sa leggere in un invio o in una scrittura delle
# impostazioni o dei ganci di git, si ferma e chiede di scriverlo in chiaro. Questa lettura si aggiunge a quella di
# prima, che resta com'era: basta che una delle due fermi il comando.
# ---------------------------------------------------------------------------------------------------------------
_PROFONDITA = 6  # comandi uno dentro l'altro: oltre, nel dubbio fermo
_PUNTEGGIATURA = "();<>|&\n"
_DINAMICO = re.compile(r"[$`*?\[{]")
_SEGNAPOSTO = "$__annidato{}__"
_ASSEGNA = re.compile(r"[A-Za-z_]\w*=", re.S)
_VARIABILE = re.compile(r"\$\{(\w+)\}|\$(\w+)")
# le variabili che vengono dall'ambiente e non dal comando: si sa dove puntano
_AMBIENTE = {"HOME": "~", "XDG_CONFIG_HOME": "~/.config", "TMPDIR": "/tmp/"}
# parole che stanno davanti al comando vero, e quelle che aprono o chiudono un blocco
_DAVANTI = {"env", "command", "nohup", "exec", "time", "!", "builtin", "nice", "sudo", "timeout", "then", "do",
            "else", "elif", "if", "while", "until", "{", "}", "fi", "done", "export", "local", "declare", "readonly",
            "typeset"}
_DAVANTI_CON_VALORE = {"-u", "-C", "-P", "-n", "-g", "-s", "-k", "--unset", "--chdir", "--signal", "--kill-after",
                       "--adjustment", "--user", "--group"}
_SHELL = {"sh", "bash", "zsh", "dash", "ksh"}
_INTERPRETE = re.compile(r"(python|pypy|perl|ruby|node|nodejs)[\d.]*|osascript")
_OPZIONE_CODICE = re.compile(r"-[A-Za-z]*[ceE]|--eval|--print|-p")
_CODICE_GANCI = re.compile(r"git-hooks|\.git\b.{0,200}?\bhooks\b|hookspath", re.I | re.S)
_CODICE_CONFIG = re.compile(r"gitconfig|config\.worktree|git/config|\.git\b.{0,200}?\bconfig\b", re.I | re.S)
# i sottocomandi di git che scrivono i rami o le impostazioni
_SOTTO_INVIO = {"push", "send-pack", "http-push"}
_SOTTO_PERICOLOSI = _SOTTO_INVIO | {"config", "update-ref", "symbolic-ref", "branch", "fast-import", "api"}
_PAROLE_PERICOLOSE = re.compile(r"\b(" + "|".join(sorted(_SOTTO_PERICOLOSI)) + r"|hooks|gitconfig)\b")
# dove git legge le impostazioni (K66) e dove sta il lucchetto (K68), come percorsi
_FILE_CONFIG = re.compile(r"(^|/)\.git/(worktrees/[^/]+/)?config(\.worktree)?$|(^|/)\.?gitconfig$|(^|/)git/config$")
_CONFIG_DENTRO_GIT = re.compile(r"(\./)?(worktrees/[^/]+/)?config(\.worktree)?")
_FILE_GANCI = re.compile(r"(^|/)(git-hooks|\.git/hooks)(/|$)")
_GANCI_DENTRO_GIT = re.compile(r"(\./)?hooks(/|$)")
_NOME_GANCIO = re.compile(r"(^|/)((pre|post)-[a-z-]+|applypatch-msg|commit-msg|update|fsmonitor-watchman|"
                          r"push-to-checkout|reference-transaction|sendemail-validate|prepare-commit-msg)$")
# esempi per i percorsi che contengono un pezzo che il guardiano non sa leggere: se il percorso PUÒ essere uno di
# questi, nel dubbio fermo
_ESEMPI_CONFIG = (".git/config", "../.git/config", "/a/.git/config", ".git/config.worktree",
                  ".git/worktrees/w/config.worktree", "/a/.git/worktrees/w/config.worktree", "~/.gitconfig",
                  "/u/.gitconfig", ".gitconfig", "~/.config/git/config", "/u/.config/git/config", "/etc/gitconfig")
_ESEMPI_GANCI = ("tools/git-hooks/pre-push", "/a/tools/git-hooks/pre-push", "../tools/git-hooks/pre-push",
                 ".git/hooks/pre-push", "/a/.git/hooks/pre-push", "tools/git-hooks", ".git/hooks")
_PEZZO_DINAMICO = re.compile(r"\$\{[^}]*\}?|\$\w*|`|\*|\{[^}]*\}?|\[[^\]]*\]?|\?")
# comandi che scrivono un file: dove sta il bersaglio
_SCRIVE_ULTIMO = {"cp", "ln", "install", "rsync", "ditto"}
_SCRIVE_TUTTI = {"tee", "truncate"}
_TOCCA_GANCI = {"rm", "unlink", "rmdir", "shred", "chmod", "chown", "chflags", "mv"}


def _chiusura(testo, inizio):
    """Dove finisce `$(…)` (contando le parentesi) o `` `…` ``; la fine del testo se non si chiude."""
    if testo[inizio] == "`":
        fine = testo.find("`", inizio + 1)
        return fine if fine >= 0 else len(testo)
    livello = 0
    for j in range(inizio + 1, len(testo)):
        if testo[j] == "(":
            livello += 1
        elif testo[j] == ")":
            livello -= 1
            if livello == 0:
                return j
    return len(testo)


def _annidati(testo):
    """Toglie `$(…)` e gli apici inversi (non quelli tra apici semplici): ritorna (testo con un segnaposto al loro
    posto, comandi che c'erano dentro). Il segnaposto comincia con `$`: per il guardiano è un pezzo da non fidarsi."""
    fuori, dentro, i, singolo, doppio = [], [], 0, False, False
    while i < len(testo):
        c = testo[i]
        if c == "\\" and not singolo:
            fuori.append(testo[i:i + 2])
            i += 2
            continue
        if c == "'" and not doppio:
            singolo = not singolo
        elif c == '"' and not singolo:
            doppio = not doppio
        elif not singolo and (testo.startswith("$(", i) or c == "`"):
            fine = _chiusura(testo, i)
            dentro.append(testo[i + (2 if c == "$" else 1):fine])
            fuori.append(_SEGNAPOSTO.format(len(dentro) - 1))
            i = fine + 1
            continue
        fuori.append(c)
        i += 1
    return "".join(fuori), dentro


def _gettoni(testo):
    """Le parole del comando come le vede la shell: virgolette e barre rovesce tolte, `;` `&` `|` `(` `)` `<` `>` e
    gli a capo staccati dalle parole anche quando sono attaccati (`sviluppo>/dev/null`)."""
    lettore = shlex.shlex(testo, posix=True, punctuation_chars=_PUNTEGGIATURA)
    lettore.whitespace, lettore.whitespace_split, lettore.commenters = " \t\r", True, ""
    return list(lettore)


def _nuovo_segmento(da_pipe):
    return {"parole": [], "scritture": [], "ingressi": [], "testo_incorporato": False, "da_pipe": da_pipe}


def _segmenti(testo):
    """Il comando pulito, a pezzi: le parole, i file scritti con `>`, i testi dati in ingresso (`<<<`, `<<`)."""
    gettoni, segmenti = _gettoni(testo), []
    attuale, i = _nuovo_segmento(False), 0
    while i < len(gettoni):
        g = gettoni[i]
        if not g or any(c not in _PUNTEGGIATURA for c in g):
            attuale["parole"].append(g)
            i += 1
            continue
        if ("<" in g or ">" in g) and "(" not in g and ")" not in g:
            prossimo = gettoni[i + 1] if i + 1 < len(gettoni) else ""
            if attuale["parole"] and attuale["parole"][-1].isdigit():
                attuale["parole"].pop()  # `2>`: il numero è il canale, non una parola del comando
            if ">" in g and not (g.endswith("&") and (prossimo.isdigit() or prossimo == "-")):
                attuale["scritture"].append(prossimo)
            elif g == "<<<":
                attuale["ingressi"].append(prossimo)
            elif "<<" in g:
                attuale["testo_incorporato"] = True
            i += 2
            continue
        segmenti.append(attuale)
        attuale = _nuovo_segmento(g in ("|", "|&"))
        i += 1
    segmenti.append(attuale)
    return segmenti


def _risolvi(parola, variabili, annidati):
    """Mette al posto di `$NOME` quello che il comando stesso ci ha scritto (`D=.git`), dove punta una variabile
    dell'ambiente (`$HOME`) o, per `$(mktemp …)`, una cartella provvisoria. Il resto resta com'è."""
    def sostituisci(trovato):
        nome = trovato.group(1) or trovato.group(2)
        if nome in variabili:
            return variabili[nome]
        if nome in _AMBIENTE:
            return _AMBIENTE[nome]
        numero = re.fullmatch(r"__annidato(\d+)__", nome)
        if numero and "mktemp" in annidati[int(numero.group(1))]:
            return "/tmp/provvisoria"
        return trovato.group(0)

    for _ in range(3):
        parola = _VARIABILE.sub(sostituisci, parola)
    return parola


def _come_regex(percorso):
    """`$D/config` diventa `.*/config`, `c?nfig` diventa `c.nfig`: cosa PUÒ essere il percorso."""
    pezzi, ultimo = [], 0
    for trovato in _PEZZO_DINAMICO.finditer(percorso):
        pezzi.append(re.escape(percorso[ultimo:trovato.start()]))
        pezzi.append("." if trovato.group() == "?" or trovato.group().startswith("[") else ".*")
        ultimo = trovato.end()
    pezzi.append(re.escape(percorso[ultimo:]))
    return "".join(pezzi)


def _giudica_bersaglio(bersaglio, dove, config=True):
    """Il motivo per fermare una scrittura (o, con `config` falso, una cancellazione o uno spostamento) di
    `bersaglio`, o None. Le impostazioni di git contano solo per le scritture, i ganci sempre. `dove` dice se la
    cartella di lavoro è dentro `.git` o tra i ganci: True, False o "forse" (dopo un `cd` a una variabile)."""
    percorso = _percorso_pulito(bersaglio)
    if _DINAMICO.search(percorso):
        regola = _come_regex(percorso)
        esempi = _ESEMPI_GANCI + (("hooks/pre-push", "hooks") if dove["git"] else ())
        esempi += ("pre-push",) if dove["ganci"] else ()
        if config:
            esempi += _ESEMPI_CONFIG + (("config", "config.worktree") if dove["git"] else ())
        return MOTIVO_CHIARO if any(re.fullmatch(regola, e) for e in esempi) else None
    if config and _FILE_CONFIG.search(percorso):
        return MOTIVO_TUTTI
    if config and dove["git"] and _CONFIG_DENTRO_GIT.fullmatch(percorso):
        return MOTIVO_TUTTI if dove["git"] is True else MOTIVO_CHIARO
    if _FILE_GANCI.search(percorso):
        return MOTIVO_GANCI
    if dove["git"] and _GANCI_DENTRO_GIT.match(percorso):
        return MOTIVO_GANCI if dove["git"] is True else MOTIVO_CHIARO
    if dove["ganci"] is True and not percorso.startswith(("/", "~", "..")):
        return MOTIVO_GANCI
    if dove["ganci"] and _NOME_GANCIO.search(percorso):
        return MOTIVO_CHIARO
    return None


def _senza_davanti(parole, stato):
    """Toglie le parole davanti al comando vero (`env`, `command`, `NOME=valore`, `then`, …): ritorna le parole che
    restano e i comandi di `env -S`. Le assegnazioni `NOME=valore` si ricordano in `stato["variabili"]`."""
    interni, i = [], 0
    while i < len(parole):
        parola = parole[i]
        if _ASSEGNA.match(parola):
            nome, valore = parola.split("=", 1)
            stato["variabili"][nome] = valore
            i += 1
            continue
        nome = os.path.basename(parola).lower()
        if nome not in _DAVANTI:
            break
        i += 1
        while i < len(parole) and parole[i].startswith("-") and parole[i] != "-":
            opzione = parole[i]
            if opzione in ("-S", "--split-string") and i + 1 < len(parole):
                interni.append(parole[i + 1])
            elif opzione.startswith("--split-string="):
                interni.append(opzione.split("=", 1)[1])
            i += 2 if opzione in _DAVANTI_CON_VALORE or opzione in ("-S", "--split-string") else 1
        if nome == "timeout" and i < len(parole):
            i += 1  # la durata
    return parole[i:], interni


def _opzioni_e_resto(argomenti, con_valore):
    """Salta le opzioni (e i loro valori) davanti: ritorna (opzioni, posizione della prima parola che non lo è)."""
    opzioni, i = [], 0
    while i < len(argomenti) and argomenti[i].startswith("-") and argomenti[i] != "-":
        opzioni.append(argomenti[i])
        i += 2 if argomenti[i] in con_valore else 1
    return opzioni, i


def _comando_della_shell(argomenti):
    """`sh -c 'testo'`, `bash -lc 'testo'`, `bash -o pipefail -c 'testo'`: il testo, o None."""
    con_c, i = False, 0
    while i < len(argomenti):
        parola = argomenti[i]
        if parola in ("-o", "+o"):
            i += 2
            continue
        if not parola.startswith(("-", "+")):
            return parola if con_c else None
        con_c = con_c or ("c" in parola[1:] and not parola.startswith("--"))
        i += 1
    return None


def _codice_vietato(argomenti, testi):
    """K67: codice in riga (`python3 -c`, `perl -e`, `node --eval`, un testo `<<EOF`) che nomina un file di
    impostazioni di git o i ganci."""
    codici = list(testi)
    for i, parola in enumerate(argomenti):
        if _OPZIONE_CODICE.fullmatch(parola) and i + 1 < len(argomenti):
            codici.append(argomenti[i + 1])
        elif parola.startswith(("--eval=", "--print=")):
            codici.append(parola.split("=", 1)[1])
    for codice in codici:
        if _CODICE_GANCI.search(codice):
            return MOTIVO_GANCI
        if _CODICE_CONFIG.search(codice):
            return MOTIVO_TUTTI
    return None


def _bersagli(nome, argomenti):
    """I file che il comando scrive (impostazioni e ganci) e quelli che tocca soltanto (solo ganci)."""
    nomi = [p for p in argomenti if not p.startswith("-")]
    scritti, toccati = [], []
    if nome in _SCRIVE_TUTTI:
        scritti = nomi
    elif nome in _SCRIVE_ULTIMO or nome == "mv":
        scritti = nomi[-1:]
    elif nome == "dd":
        scritti = [p[3:] for p in argomenti if p.startswith("of=")]
    elif nome in ("sed", "perl", "gsed") and any(
            p.startswith("--in-place") or (re.fullmatch(r"-[A-Za-z]*i\S*", p) is not None) for p in argomenti):
        scritti = nomi
    if nome in _TOCCA_GANCI:
        toccati = nomi
    elif nome == "git" and argomenti[:1] in (["rm"], ["mv"]):
        toccati = [p for p in argomenti[1:] if not p.startswith("-")]
    return scritti, toccati


def _giudica_git(argomenti, da_xargs):
    """K67: un invio o una scrittura di impostazioni con un pezzo che il guardiano non sa leggere."""
    _, inizio = _opzioni_e_resto(argomenti, _GIT_CON_VALORE)
    if inizio >= len(argomenti):
        return None
    sotto = argomenti[inizio].lower()
    if da_xargs and sotto in _SOTTO_PERICOLOSI:
        return MOTIVO_CHIARO
    if sotto in _SOTTO_INVIO and any(_DINAMICO.search(p) for p in argomenti):
        return MOTIVO_CHIARO
    if sotto == "config" and not any(p in _CONFIG_LEGGE for p in argomenti[inizio + 1:]):
        _, chiave = _opzioni_e_resto(argomenti[inizio + 1:], _CONFIG_CON_VALORE)
        resto = argomenti[inizio + 1 + chiave:]
        if resto and _DINAMICO.search(resto[0]):
            return MOTIVO_CHIARO
    return None


def _giudica_gh(argomenti, da_xargs):
    """K67: `gh api` che scrive (un metodo diverso da GET, o dei campi) verso un indirizzo che non si sa leggere."""
    if not argomenti or argomenti[0] != "api":
        return None
    metodo, campi, indirizzo, i = "GET", False, None, 1
    while i < len(argomenti):
        parola = argomenti[i]
        if parola in ("-X", "--method") and i + 1 < len(argomenti):
            metodo, i = argomenti[i + 1], i + 2
            continue
        if parola.startswith(("-X", "--method=")):
            metodo = parola.removeprefix("--method=").removeprefix("-X")
        elif parola in ("-f", "-F", "--field", "--raw-field", "--input", "-H", "--header", "-q", "--jq", "-t",
                        "--template", "-p", "--preview", "--hostname", "--cache"):
            campi = campi or parola in ("-f", "-F", "--field", "--raw-field", "--input")
            i += 2
            continue
        elif not parola.startswith("-") and indirizzo is None:
            indirizzo = parola
        i += 1
    if metodo.upper() == "GET" and not campi:
        return None
    if da_xargs or _DINAMICO.search(metodo):
        return MOTIVO_CHIARO
    indirizzo = (indirizzo or "").replace("{owner}", "").replace("{repo}", "")
    return MOTIVO_CHIARO if _DINAMICO.search(indirizzo) else None


def _primo_fermo(comandi, stato, profondita):
    """Giudica ogni comando annidato con le stesse regole: il primo che si ferma, o None."""
    for comando in comandi:
        risultato = _decidi(comando, stato, profondita + 1)
        if risultato:
            return risultato
    return None


def _cambia_cartella(argomenti, stato):
    """`cd` e `pushd`: ricorda se la cartella è dentro `.git` o tra i ganci ("forse" se è una variabile)."""
    _, inizio = _opzioni_e_resto(argomenti, ())
    cartella = _risolvi(argomenti[inizio] if inizio < len(argomenti) else "~", stato["variabili"], stato["annidati"])
    if _DINAMICO.search(cartella):
        stato["dove"] = {"git": "forse", "ganci": "forse"}
        return
    ganci = _FILE_GANCI.search(cartella) is not None or (
        stato["dove"]["git"] is True and _GANCI_DENTRO_GIT.match(cartella) is not None)  # `cd .git && cd hooks`
    stato["dove"] = {"git": _entra_in_git(cartella), "ganci": ganci}
    if stato["ramo_di"]:
        stato["ramo"] = stato["ramo_di"](cartella)


def _testi_annidati(nome, argomenti, testi):
    """I testi che il comando esegue come comandi: `sh -c`, i testi dati a una shell, `eval`, `alias`."""
    if nome in _SHELL:
        dentro = _comando_della_shell(argomenti)
        return [dentro] if dentro is not None else testi
    if nome == "eval":
        return [" ".join(argomenti)]
    if nome == "alias":
        return [p.split("=", 1)[1] for p in argomenti if "=" in p]
    return []


def _comandi_lanciati(nome, argomenti):
    """I comandi che `xargs` e `find -exec` lanciano con nomi che il guardiano non vede."""
    if nome == "xargs":
        _, inizio = _opzioni_e_resto(argomenti, ("-I", "-n", "-L", "-P", "-s", "-E", "-d", "-J", "-R", "-S"))
        return [argomenti[inizio:]]
    if nome != "find":
        return []
    lanciati = []
    for i, parola in enumerate(argomenti):
        if parola in ("-exec", "-execdir", "-ok", "-okdir"):
            fine = next((j for j in range(i + 1, len(argomenti)) if argomenti[j] in (";", "+")), len(argomenti))
            lanciati.append(argomenti[i + 1:fine])
    return lanciati


def _motivo_del_comando(nome, argomenti, testi, stato, da_xargs):
    """Codice in riga, file scritti o toccati, invii e `gh api` che non si sanno leggere: il motivo, o None."""
    motivo = _codice_vietato(argomenti, testi) if _INTERPRETE.fullmatch(nome) else None
    scritti, toccati = _bersagli(nome, argomenti)
    for bersaglio, config in [*((b, True) for b in scritti), *((b, False) for b in toccati)]:
        motivo = motivo or _giudica_bersaglio(_risolvi(bersaglio, stato["variabili"], stato["annidati"]),
                                              stato["dove"], config)
    if nome == "git":
        motivo = motivo or _giudica_git(argomenti, da_xargs)
    elif nome == "gh":
        motivo = motivo or _giudica_gh(argomenti, da_xargs)
    return motivo


def _giudica_pulito(segmento, stato, profondita, da_xargs=False):
    """Giudica un pezzo del comando pulito: ritorna ("blocca", motivo) o None."""
    if _variabili_config(segmento["parole"]):
        return ("blocca", MOTIVO_TUTTI)
    parole, interni = _senza_davanti(segmento["parole"], stato)
    risultato = _primo_fermo(interni, stato, profondita)
    for bersaglio in segmento["scritture"]:
        motivo = _giudica_bersaglio(_risolvi(bersaglio, stato["variabili"], stato["annidati"]), stato["dove"])
        risultato = risultato or (("blocca", motivo) if motivo else None)
    if risultato or not parole:
        return risultato
    nome, argomenti = os.path.basename(parole[0]).lower(), parole[1:]
    if _DINAMICO.search(parole[0]) and any(p.lower() in _SOTTO_PERICOLOSI for p in argomenti):
        return ("blocca", MOTIVO_CHIARO)
    if nome in ("cd", "pushd"):
        return _cambia_cartella(argomenti, stato)
    testi = list(segmento["ingressi"]) + (stato["corpi"] if segmento["testo_incorporato"] else [])
    if segmento["da_pipe"] and stato["prima"]:
        testi.append(" ".join(stato["prima"]))
    risultato = _primo_fermo(_testi_annidati(nome, argomenti, testi), stato, profondita)
    for lanciato in _comandi_lanciati(nome, argomenti):
        risultato = risultato or _giudica_pulito({**_nuovo_segmento(False), "parole": lanciato}, stato,
                                                 profondita + 1, True)
    if risultato or nome in ("xargs", "find"):
        return risultato
    motivo = _motivo_del_comando(nome, argomenti, testi, stato, da_xargs)
    if motivo:
        return ("blocca", motivo)
    if nome == "git":  # `git PUSH`: git sul Mac accetta anche il sottocomando in maiuscolo
        _, inizio = _opzioni_e_resto(argomenti, _GIT_CON_VALORE)
        argomenti = [*argomenti[:inizio], *(p.lower() for p in argomenti[inizio:inizio + 1]), *argomenti[inizio + 1:]]
    return _segmento([nome, *argomenti], stato["ramo"], stato["ramo_di"])


def _decidi(comando, stato, profondita):
    """La lettura pulita (K67), anche dei comandi annidati, con lo stesso `stato` (variabili, cartella, ramo)."""
    if profondita > _PROFONDITA:
        return ("blocca", MOTIVO_CHIARO)
    senza_blocchi, corpi = _testi_incorporati(comando)
    stato["corpi"] = stato["corpi"] + corpi
    testo, dentro = _annidati(senza_blocchi)
    for interno in dentro:
        risultato = _decidi(interno, stato, profondita + 1)
        if risultato:
            return risultato
    stato["annidati"] = stato["annidati"] + dentro
    base = len(stato["annidati"]) - len(dentro)
    testo = re.sub(r"\$__annidato(\d+)__", lambda m: _SEGNAPOSTO.format(base + int(m.group(1))), testo)
    try:
        segmenti = _segmenti(testo)
    except ValueError:  # virgolette che non si chiudono: la shell non lo lancerebbe, ma nel dubbio
        pulito = re.sub(r"[\"'\\]", "", testo).lower()
        return ("blocca", MOTIVO_CHIARO) if _PAROLE_PERICOLOSE.search(pulito) else None
    for segmento in segmenti:  # prima le variabili: `B=x; …` vale per i pezzi dopo
        _senza_davanti(segmento["parole"], {"variabili": stato["variabili"]})
    for segmento in segmenti:
        risultato = _giudica_pulito(segmento, stato, profondita)
        stato["prima"] = segmento["parole"]
        if risultato:
            return risultato
    return None


def decidi(comando, ramo_corrente, ramo_di=None):
    """`ramo_di(cartella)` dà il ramo di una cartella: serve per `cd x && git commit` e `git -C x`."""
    ramo, dentro_git = ramo_corrente, False
    for pezzo in re.split(r"&&|\|\||;|\||\n", _senza_testi_incorporati(comando)):
        try:
            parole = shlex.split(pezzo)
        except ValueError:
            parole = pezzo.split()
        if _scrive_config(pezzo, dentro_git):
            return ("blocca", MOTIVO_TUTTI)
        if len(parole) == 2 and parole[0] == "cd":
            dentro_git = _entra_in_git(parole[1])
            if ramo_di:
                ramo = ramo_di(parole[1])
        risultato = _segmento(parole, ramo, ramo_di)
        if risultato:
            return risultato
    stato = {"variabili": {}, "annidati": [], "corpi": [], "prima": [], "ramo": ramo_corrente, "ramo_di": ramo_di,
             "dove": {"git": False, "ganci": False}}
    return _decidi(comando or "", stato, 0)


def _forse_interessa(comando):
    """Vale la pena leggerlo: nomina git, gh o i ganci (anche con virgolette in mezzo), o ha un pezzo variabile."""
    pulito = re.sub(r"[\"'\\]", "", comando).lower()
    return any(p in pulito for p in ("git", "gh", "hook")) or _DINAMICO.search(comando) is not None


def da_evento(evento):
    comando = comune.campo(evento, "command")
    if not _forse_interessa(comando):
        return None
    cwd = evento.get("cwd") or "."

    def ramo_di(cartella):
        return comune.git(os.path.join(cwd, os.path.expanduser(cartella)), "rev-parse", "--abbrev-ref", "HEAD")

    return decidi(comando, ramo_di("."), ramo_di)


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
