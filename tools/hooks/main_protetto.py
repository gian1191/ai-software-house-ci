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
                "le impostazioni di git che decidono cosa fa il push (remote, push, alias, branch, url, include): "
                "possono sparire main e sviluppo. Pubblica solo il tuo ramo, per nome.")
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
_CHIAVE_TUTTI = re.compile(r"(remote|push|alias|branch|url|include|includeif)\.", re.I)
_CONFIG_LEGGE = ("--get", "--get-all", "--get-regexp", "--get-urlmatch", "get", "-l", "--list", "list",
                 "--unset", "--unset-all", "unset", "--remove-section", "remove-section")
_CONFIG_SCRIVE = ("set", "--add", "--replace-all", "--rename-section", "rename-section")
_CONFIG_CON_VALORE = ("--file", "-f", "--blob", "--type", "--default", "--comment", "--value")
# Terzo controllo PR 847: `.git/config` scritto a mano in qualunque forma di percorso.
_CARTELLA_GIT = re.compile(r"(^|[/\s\"'(])\.git(/|$|[\s\"')])|git-dir|git-common-dir|GIT_DIR", re.I)
_NOME_CONFIG = re.compile(r"(^|[/\s\"'=])config($|[\s\"');])")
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
        if _NOME_CONFIG.search(bersaglio) and (dentro_git or _CARTELLA_GIT.search(bersaglio)):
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


def _git_config_tutti(resto):
    """`git config alias.p '…'`, `config set push.default …`, `--add remote.origin.push …`: scrivere è vietato.
    Leggere (`git config remote.origin.push`, `--get`) e togliere (`--unset`) restano liberi."""
    if resto[0] != "config" or any(p in _CONFIG_LEGGE for p in resto[1:]):
        return False
    if any(p in ("-e", "--edit", "edit") for p in resto[1:]):  # l'editor può scrivere qualunque cosa
        return True
    argomenti, salta = [], False
    for p in resto[1:]:
        if salta:
            salta = False
        elif p in _CONFIG_CON_VALORE:
            salta = True
        elif not p.startswith("-") and p not in _CONFIG_SCRIVE:
            argomenti.append(p)
    scrive = len(argomenti) >= 2 or any(p in _CONFIG_SCRIVE for p in resto[1:])
    return scrive and any(_CHIAVE_TUTTI.match(p) for p in argomenti)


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
    if _config_tutti(valori) or _git_config_tutti(resto) or _remote_mirror(resto):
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
    if _ha_cancella(opzioni):
        return None
    if any(_punta_a_protetto(p) for p in refspec) or (not refspec and ramo in PROTETTI):
        return ("blocca", MOTIVO_MAIN)
    return None


def _senza_testi_incorporati(comando):
    """Toglie i blocchi `<<EOF ... EOF`: sono testo, non comandi."""
    righe, fine = [], None
    for riga in (comando or "").split("\n"):
        if fine is None:
            righe.append(riga)
            trovato = re.search(r"<<-?\s*['\"]?([A-Za-z_]\w*)['\"]?", riga)
            fine = trovato.group(1) if trovato else None
        elif riga.strip() == fine:
            fine = None
    return "\n".join(righe)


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
    return None


def da_evento(evento):
    comando = comune.campo(evento, "command")
    if "git" not in comando and "gh " not in comando:
        return None
    cwd = evento.get("cwd") or "."

    def ramo_di(cartella):
        return comune.git(os.path.join(cwd, os.path.expanduser(cartella)), "rev-parse", "--abbrev-ref", "HEAD")

    return decidi(comando, ramo_di("."), ramo_di)


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
