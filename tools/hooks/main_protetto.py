#!/usr/bin/env python3
"""Hook PreToolUse (Bash): niente push forzati, niente scritture dirette su main, niente PR che partono da main."""
import ast
import codecs
import contextlib
import fnmatch
import functools
import glob
import itertools
import math
import os
import posixpath
import re
import shlex
import sys
import tempfile
from collections import Counter, deque
from functools import lru_cache
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune
import lucchetto_fuori

PROTETTI = ("main", "master", "cartella-condivisa")  # l'ultimo è il ramo della cartella condivisa
# K61: i rami che non si cancellano e i pezzi di nome da togliere stanno in un posto solo, tools/ramo_base.py e
# tools/rami_protetti.py. Quei due file non sono protetti, questo sì: per questo il gancio li LEGGE COME TESTO e non
# li esegue mai (un import farebbe girare dentro il gancio ogni riga del file, anche una che lo spegne), la copia di
# scorta qui sotto vale sempre, e i due file possono solo AGGIUNGERE rami e pezzi di nome, mai toglierne. Un nome è
# protetto se lo è pulito in uno dei due modi (solo scorta, o scorta più progetto). tests/test_rete_rami_protetti.py
# tiene la scorta uguale, nome per nome, agli elenchi veri, così non si dimentica di aggiornarla.
_SCORTA_NON_CANCELLABILI = ("main", "master", "HEAD", "sviluppo", "cartella-condivisa", "cervello")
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
# K70: i rami dove non si scrive con un invio diretto. È la stessa lista (scorta più tools/ramo_base.PROTETTI): «HEAD»
# non è un ramo, è il ramo corrente, e si guarda a parte.
_PRINCIPALI = tuple(n for n in NON_CANCELLABILI if n != "head")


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
MOTIVO_GANCI = ("Mai saltare o spegnere il lucchetto di git: niente --no-verify, niente core.hooksPath, niente "
                "include.path tolto, niente file scritti, spostati o cancellati in tools/git-hooks/ o .git/hooks/ da un "
                "comando. Le modifiche vere al lucchetto passano da una richiesta di unione.")
MOTIVO_COPIA_FUORI = ("La copia del lucchetto di git fuori dai file del progetto (.git/hooks/casa) la mette e la toglie solo "
                      "Titolare, dal Terminale: mai una sessione. Se serve, chiedilo a lui e dagli la riga pronta. "
                      "Se è solo un testo, scrivilo in un file con lo strumento di scrittura.")
MOTIVO_GANCI_VECCHI = ("Mai rimettere una versione vecchia del lucchetto di git: niente checkout, restore, reset, stash, "
                       "apply e simili su tools/git-hooks/, nemmeno prendendo da un altro commit tutta la cartella che lo "
                       "contiene (., tools). Se ti serve un altro file, scrivi per esteso solo il suo nome; se ti trovi "
                       "nella cartella del lucchetto, torna prima in quella del progetto. Le modifiche vere al "
                       "lucchetto passano da una richiesta di unione.")
MOTIVO_SENZA_NOMI = ("Questo comando cancella o cambia quello che trova, senza scriverne i nomi, e da questa cartella può prendere "
                     "anche il lucchetto di git (tools/git-hooks). Scrivi per esteso i nomi dei file, oppure aggiungi un filtro sul "
                     "nome (find . -name '*.pyc' -delete) o parti da una cartella che non lo contiene. Le modifiche vere al "
                     "lucchetto passano da una richiesta di unione.")
MOTIVO_CHIARO = ("Scrivi il comando in chiaro, senza variabili e senza comandi annidati: questo invio (o questa "
                 "scrittura nelle impostazioni o nei ganci di git) ha un pezzo che il guardiano non sa leggere "
                 "($, apici inversi, *, ?, [, {, xargs, find -exec, virgolette non chiuse, troppi comandi uno "
                 "dentro l'altro). Riscritto in una riga semplice, con i nomi dei file per esteso, passa.")
# G80f
MOTIVO_INTRECCIATO = ("Il guardiano non riesce a leggere questo comando fino in fondo: ha troppi pezzi uno dentro l'altro, o una "
                      "variabile che riprende sé stessa. Non vuol dire che è vietato: nel dubbio si ferma. Dividilo in due o tre "
                      "comandi semplici, con i valori scritti per esteso, e passa.")
MOTIVO_CARTELLA = ("Prima di questo commit (o di questo invio) c'è un cambio di cartella che il guardiano non sa leggere: potrebbe "
                   "portare dove si lavora su main o su sviluppo, e nel dubbio si ferma. Scrivi il nome della cartella per esteso "
                   "(cd /percorso/intero), senza variabili, senza $(…) e senza asterischi, e passa. Se la cartella la crea o la "
                   "sposta questo stesso comando, fallo prima, da solo; poi lancia il commit in un altro comando.")
MOTIVO_PASSI = ("Questo comando si sposta su un ramo principale (o su uno che il guardiano non sa leggere), o cambia il deposito di git, "
                "e poi salva, unisce o invia: quel lavoro potrebbe finire in main o in sviluppo senza controlli, e nel dubbio si ferma. "
                "Scrivi per esteso il nome del tuo ramo e unisci i passi con && (git checkout ai/nome && git commit), oppure fai prima "
                "il cambio, da solo, e il resto in un altro comando.")
MOTIVO_BASE = ("Mai usare i comandi di base di git che scrivono i rami (send-pack, update-ref, fast-import, "
               "subtree push, branch -f/-m) su main o sviluppo. Pubblica il tuo ramo con git push, per nome.")
# K70: anche gli invii «gentili», che aggiungono lavoro in cima, e le unioni chieste a GitHub dalla riga di comando
MOTIVO_MAIN = ("In sviluppo e main si entra con una richiesta di unione e i tre sì (S12), o con la promozione: mai con "
               "un invio, un commit o un'unione diretti. Lavora sul tuo ramo, pubblicalo per nome "
               "(git push origin ai/<tema>) e apri una richiesta di unione: la unisce python -m tools.unione_pr.")
MOTIVO_RETE = ("Questo comando contiene un programma che esegue un testo come comando (una shell, eval, xargs, "
               "python, perl, …) e, da qualche parte, un comando di git vietato. Il guardiano non sa dire se quel testo "
               "diventa davvero un comando: nel dubbio si ferma. Se è solo un testo (un messaggio, una nota), scrivilo "
               "in un file con lo strumento di scrittura, non dentro il comando.")
# G81, nota 1 del giudizio della richiesta 988: quando la rete ferma un invio in un ramo principale, l'avviso lo dice
MOTIVO_RETE_MAIN = ("Questo comando contiene un programma che esegue un testo come comando (una shell, eval, xargs, "
                    "watch, un comando di git che ne fa partire un altro, …) e, dentro, un invio diretto in un ramo "
                    "principale. " + MOTIVO_MAIN)
MOTIVO_PROGRAMMA = ("Mai scrivere nelle impostazioni di git un programma da far partire (core.editor, core.pager, "
                    "sequence.editor, core.sshCommand, diff.external, credential.helper, …): git lo farebbe partire "
                    "più tardi, da solo, e il guardiano non lo vedrebbe. Se serve davvero, lo fa Titolare a mano.")
MOTIVO_LUCCHETTO_TESTO = ("Questo comando nomina il lucchetto di git (no-verify, hooksPath, git-hooks) e ha anche una "
                          "barra |, un < o un pezzo che può far diventare comando un testo (read, ., source, eval, $x). "
                          "Nel dubbio il guardiano si ferma. Per leggere un file del lucchetto usa lo strumento di "
                          "lettura, oppure scrivi il comando senza barra e senza <.")
MOTIVO_GIT_SENZA_NOME = ("Dopo git (o gh) il nome del comando (push, config, pr merge, …) arriva da un testo ($(…), "
                         "apici inversi, $x, \"$@\"), è scritto a pezzi che la shell ricompone ({…}, *, ?, […], o "
                         "$ e apici inversi in mezzo alla parola) o arriva da xargs git senza nome: il guardiano non "
                         "sa cosa farà il comando e si ferma. "
                         "Scrivi il comando per intero, per esempio git push origin ai/x.")
MOTIVO_GITHUB = ("Mai cancellare, rinominare o spostare main e sviluppo, cambiarne la protezione, cambiare il ramo "
                 "principale o cancellare, rinominare, archiviare il progetto passando da GitHub (gh api, graphql, "
                 "gh repo). Queste cose le decide Titolare e le fa lui, a mano. Leggere resta libero.")
# G77: chi può vedere il progetto
MOTIVO_PUBBLICO = ("Mai cambiare chi può vedere il progetto: la sua visibilità (da privato a pubblico o il contrario), le "
                   "pagine pubbliche, i collaboratori, le chiavi, gli avvisi verso altri siti, il proprietario, le copie "
                   "pubbliche; e mai aggiungere una chiave, un indirizzo di posta o una persona al suo account. È una scelta che "
                   "fa solo Titolare, dal sito di GitHub. Leggere resta libero. Un progetto nuovo nasce solo privato, e va scritto "
                   "(gh repo create --private, oppure -F private=true).")
MOTIVO_CHIAVE = ("Usa gh api, così il guardiano può leggere la richiesta: niente curl, wget, http o codice di un altro "
                "linguaggio che scrivono su api.github.com, e mai gh auth token dentro un comando (la chiave di GitHub non si passa a mano).")
MOTIVO_PR = ("Mai aprire una PR che parte da main: resta poi attaccata a ogni thread, anche dopo l'unione. "
             "Per portare main in sviluppo c'è tools/promozione_allinea.py; altrimenti parti da un ramo tuo.")
# G86: le scorciatoie di gh, come quelle di git (git config alias.*)
MOTIVO_SCORCIATOIA = ("Mai creare o importare una scorciatoia di gh (gh alias set, anche --shell, gh alias import): "
                      "dopo, un nome corto può unire una richiesta o cambiare un lucchetto senza che il guardiano lo "
                      "riconosca. È come git config alias.*, che è già fermo. Guardare (gh alias list) e cancellare "
                      "(gh alias delete) restano liberi; se una scorciatoia serve davvero, la crea Titolare a mano.")
# G85: una variabile senza virgolette nelle opzioni di git prima del sottocomando (o in -R/--repo di gh)
MOTIVO_VIRGOLETTE = ("Metti la variabile fra virgolette: senza, la shell la spezza in più parole, e una può diventare "
                     "il nome del comando. Scrivi git -C \"$DIR\" log, non git -C $DIR log (e gh pr -R \"$R\"). "
                     "Prima di git e gh niente $=X, ${=X}, \"$@\", \"${A[@]}\", setopt shwordsplit, set -y o "
                     "emulate sh: chiedono alla shell di spezzare la variabile anche fra virgolette.")
# rilettura del 21/12: il nome del programma arriva da un testo e il sottocomando pure
MOTIVO_NOME_DA_TESTO = ("Il nome del programma arriva da una variabile o da un $(…) (per esempio $PY) e subito dopo, al "
                        "posto del sottocomando, c'è un'altra variabile, un $(…) o degli apici inversi: se il programma "
                        "fosse git o gh, il guardiano non saprebbe che cosa fa. Scrivi il programma in chiaro "
                        "(python3 x.py, .venv/bin/python \"$S/x.py\"), oppure metti il valore fra virgolette doppie "
                        "insieme a un pezzo fisso con una barra (\"$PY\" \"$S/x.py\").")
# G91: un valore che la shell di fuori mette dentro un testo che un esecutore rilegge come comando
MOTIVO_RILETTO = ("Questo comando dà a un programma che rilegge un testo come comando (bash -c, sh -c, eval, watch, "
                  "python -c, git rebase --exec, …) un testo con git o gh e, dentro, una variabile, un $(…) o degli "
                  "apici inversi che la shell di fuori apre prima: il valore diventa parte del comando e può scriverne "
                  "un altro. Scrivi il testo fra apici semplici e la variabile fra virgolette doppie dentro "
                  "(bash -c 'git -C \"$DIR\" status'), o lancia git direttamente, senza bash -c.")
# G91b: lo stesso, quando il testo arriva alla shell da un'altra strada: la barra |, un blocco <<EOF, il punto
MOTIVO_RILETTO_STRADA = ("Questo comando dà a una shell (con la barra |, con un blocco <<EOF senza apici, con "
                         ". <(…)) un testo con git o gh e, dentro, una variabile, un $(…) o degli apici inversi che "
                         "la shell di fuori apre prima: il valore diventa parte del comando e può scriverne un altro. "
                         "Lancia git direttamente (git -C \"$DIR\" status), o scrivi il blocco con gli apici "
                         "(<<'EOF').")
# G96b: un nome corto della shell (alias) che vale dentro un testo riletto (eval, bash -c, source, una shell)
MOTIVO_NOME_CORTO = ("Mai creare un nome corto della shell (alias, anche BASH_ALIASES o aliases[…]) che nomina git o "
                     "gh, o un nome corto qualsiasi insieme a un programma che rilegge un testo come comando (eval, "
                     "bash -c, source, una shell, expand_aliases): lì il nome corto vale e il guardiano non vede che "
                     "dietro c'è git o gh. Scrivi il programma per intero (git push …), senza alias.")
# G96a: git o gh non sono la prima parola: davanti ce n'è un'altra, che potrebbe lanciarli
NOTA_DAVANTI = (" (Il guardiano ha trovato git o gh, o una parola che può diventarlo, più avanti nel comando: quello "
                "che c'è davanti potrebbe lanciarlo, e nel dubbio si ferma. "
                "Se è solo un testo da stampare o da cercare, scrivilo tutto fra virgolette.)")
# G80c: una variabile con più valori scritti nel comando
NOTA_VALORI = (" (Una variabile di questo comando può avere più di un valore, o riceverne uno che la shell non tiene: il "
               "guardiano li prova tutti, e con uno di questi il comando è vietato. Scrivi il valore al posto della "
               "variabile, oppure dividi il lavoro in due comandi.)")


# G96c: il programma sorvegliato chiamato con un nome diverso
MOTIVO_ALTRO_NOME = ("Mai dare a git o gh un altro nome: niente tabella dei programmi della shell (hash, BASH_CMDS, "
                     "commands), niente collegamento, copia o installazione del programma (ln, cp, mv, install, cat > …), "
                     "nemmeno passando da un altro programma. Con un nome diverso il guardiano non lo riconosce più. "
                     "Usa git e gh con il loro nome. Se volevi copiare un'altra cosa, scrivi per intero che cosa copi, "
                     "in un comando a parte che non nomina git o gh.")
MOTIVO_NOMI_ACCESI = ("Questo comando accende i nomi corti della shell (expand_aliases, bash -i, --posix) e nomina git o gh: "
                      "lì un nome corto può nascondere git o gh. Togli quell'opzione, oppure lancia git o gh "
                      "direttamente, senza un'altra shell.")
MOTIVO_AVVIO = ("Questo comando sceglie un file di avvio per una shell (BASH_ENV, ENV, ZDOTDIR, --rcfile, --init-file) e "
                "le dà un testo da eseguire: il guardiano non può leggere dentro quel file, che può dare a git un altro "
                "nome. Lancia il comando senza il file di avvio.")

# G91c: le strade più lunghe
MOTIVO_GIRO_LUNGO = ("Questo comando scrive un testo con git o gh e, dentro, una variabile, un $(…) o degli apici inversi che la "
                     "shell apre prima, e poi quel testo può arrivare a un programma che lo esegue (passando da un'altra "
                     "variabile, da un file, da trap, da un altro linguaggio): il valore può scriverne un altro. Lancia git "
                     "direttamente (git -C \"$DIR\" status), senza passare da un testo.")
MOTIVO_NOMI_OSCURI = ("Il nome del programma e quello del comando non si leggono (arrivano da una variabile, da $1, da un elenco), e "
                      "quello che c'è dopo è un invio in un ramo principale o un'unione. Scrivi il comando per intero, per "
                      "esempio git push origin ai/x.")


class _ForseMain(str):
    """G80f: il ramo di una cartella che non si sa quale sia: può essere `main`."""


def _ramo_certo(ramo):
    return "" if isinstance(ramo, _ForseMain) else ramo


def _motivo_del_ramo(ramo):
    return MOTIVO_CARTELLA if isinstance(ramo, _ForseMain) else MOTIVO_MAIN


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


def _punta_a_protetto(argomento, ramo):
    """K58: anche `HEAD:heads/main`, `x:/main` e `x:HEADS/Main` scrivono in main. K70: anche in sviluppo, con la
    lista unica dei rami principali; `HEAD` (o `@`) come destinazione è il ramo corrente."""
    destinazione = argomento.split(":")[-1]
    if destinazione.strip() in ("HEAD", "@"):
        destinazione = ramo or ""
    return _tra(destinazione, _PRINCIPALI)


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
# K69: il progetto si chiama anche per numero, `repositories/<numero>`, al posto di `repos/<a>/<b>`
_PROGETTO = r"(?:^|/)(?:repos/[^/]+/[^/]+|repositories/\d+)"
_RIF_API = re.compile(_PROGETTO + r"/git/refs?/(?:heads/)?(?P<rif>.+)$", re.I)
_RAMO_API = re.compile(_PROGETTO + r"/branches/(?P<ramo>.+?)/(?P<cosa>rename|protection)(?P<sotto>/.*)?$", re.I)
_PROGETTO_API = re.compile(_PROGETTO + r"$", re.I)
_GRAPHQL_API = re.compile(r"(?:^|/)graphql$", re.I)
# i campi che cambiano il ramo principale, il nome del progetto o lo archiviano (come gh repo edit, rename, archive)
_CAMPI_PROGETTO = {"default_branch", "name", "archived"}
# G77: i campi del progetto, e gli indirizzi sotto il progetto, che decidono chi lo vede
_CAMPI_VISIBILI = {"private", "visibility", "allow_forking"}
_ESPONE_API = re.compile(_PROGETTO + r"/(?:pages(?:/.+)?|keys|hooks(?:/.+)?|collaborators/[^/]+|invitations/[^/]+|transfer|generate)$"
                         r"|(?:^|/)(?:teams?/[^/]+/repos/[^/]+/[^/]+|installations/[^/]+/repositories/[^/]+"
                         r"|codespaces/[^/]+/publish"
                         # K99a: le chiavi e la posta dell'account, che aprono tutti i progetti; le persone di un'organizzazione
                         r"|user/(?:keys|gpg_keys|ssh_signing_keys|emails)|org(?:s|anizations)/[^/]+/(?:invitations|(?:memberships|outside_collaborators)/[^/]+)"
                         r"|teams?/[^/]+/member(?:ship)?s/[^/]+)$", re.I)
_NUOVO_API = re.compile(r"(?:^|/)(?P<di>user|org(?:s|anizations)/[^/]+)/repos$", re.I)  # K99a: qui nasce un progetto
_ESPONE_GRAPHQL = re.compile(r"visibility|updateTeamsRepository|cloneTemplateRepository", re.I)
_GRAPHQL_VIETATE = re.compile(r"\b(deleteRef|updateRefs?|deleteRepository|updateBranchProtectionRule"
                              r"|deleteBranchProtectionRule)\b", re.I)
# opzioni di git che vogliono un valore staccato: `git --git-dir .git push …` (PR 847)
_GIT_CON_VALORE = ("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--super-prefix", "--config-env",
                   "--attr-source", "--list-cmds")
# PR 847: per famiglia, non caso per caso. Queste impostazioni cambiano cosa fa `git push`.
# K66: anche `extensions.worktreeConfig`, che fa leggere a git un file in più (.git/config.worktree)
_CHIAVE_TUTTI = re.compile(r"(remote|push|alias|branch|url|include|includeif)\.|extensions\.worktreeconfig\b", re.I)
# K71: le sole due chiavi aperte dentro le famiglie vietate, per nome esatto. Non cambiano dove va un invio:
# `push.autoSetupRemote` pubblica il ramo nuovo con lo stesso nome, `branch.<nome>.description` è solo una nota.
_CHIAVI_APERTE = re.compile(r"push\.autosetupremote|branch\..+\.description", re.I)
# K68: la chiave che dice a git dove sta il lucchetto
_CHIAVE_GANCI = re.compile(r"core\.hookspath\b", re.I)
# G81: le impostazioni che nominano un programma che git fa partire da solo (con una shell, quasi sempre)
_CHIAVE_PROGRAMMA = re.compile(
    r"core\.(pager|editor|sshcommand|askpass|fsmonitor|gitproxy|alternaterefscommand)|sequence\.editor|pager\..+"
    r"|diff\.(external|.+\.(command|textconv))|(difftool|mergetool)\..+\.(cmd|path)|merge\..+\.driver"
    r"|filter\..+\.(clean|smudge|process)|credential\.(.+\.)?helper|gpg\.(.+\.)?program|interactive\.difffilter"
    r"|uploadpack\.packobjectshook|sendemail\.(.+\.)?(tocmd|cccmd|headercmd|smtpserver)|web\.browser"
    r"|(browser|man|guitool|trailer)\..+\.(cmd|command|path)|instaweb\.httpd|submodule\..+\.update|hook\..+", re.I)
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


def _senza_messaggio(pezzo, parole):
    """K71: in `git commit` e `git tag` il testo dopo `-m`, `--message`, `-F`, `--file` è un messaggio, non una
    scrittura: non si giudica. Le parole si rimettono insieme senza il messaggio; le redirezioni vere (`> .git/config`)
    restano, e quelle attaccate al messaggio senza virgolette (`-mx>.git/config`) le ferma la lettura pulita (K67).
    Un messaggio con `$` o apici inversi resta: lì dentro la shell esegue dei comandi."""
    if parole[:1] != ["git"]:
        return pezzo
    _, inizio = _opzioni_e_resto(parole[1:], _GIT_CON_VALORE)
    if inizio + 1 >= len(parole) or parole[inizio + 1] not in ("commit", "tag"):
        return pezzo
    tenute, i = parole[:inizio + 2], inizio + 2
    while i < len(parole):
        parola, valore, passi = parole[i], None, 1
        prossima = parole[i + 1] if i + 1 < len(parole) else ""
        if parola.startswith(("--message=", "--file=")):
            valore = parola.split("=", 1)[1]
        elif parola in ("--message", "--file"):
            valore, passi = prossima, 2
        elif _corta(parola) and any(c in parola for c in "mF"):
            posto = min(parola.index(c) for c in "mF" if c in parola)
            valore = parola[posto + 1:]
            if not valore:
                valore, passi = prossima, 2
        if valore is None or re.search(r"[$`]", valore):
            tenute.append(parola)
            i += 1
            continue
        tenute.append(parola.split("=", 1)[0] if parola.startswith("--") else parola[:2])
        i += passi
    return " ".join(tenute)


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
        return any(_tra(p, NON_CANCELLABILI) for p in _rami_scritti(argomenti) if p != "HEAD")
    return False


def _rami_scritti(argomenti):
    """K71: i rami che `git branch -f/-c/-C/-m/-M` scrive. `-f` scrive il primo nome (il secondo è da dove parte),
    `-c` l'ultimo (copia: quello di partenza resta com'è). `-m` sposta: il ramo di partenza sparisce, quindi contano
    tutti e due i nomi. Con un nome solo, `-c` e `-m` partono dal ramo corrente e scrivono quel nome.
    G102: si legge anche senza i valori staccati delle opzioni (`-C ai/y main --sort refname`), e contano tutte e due le letture."""
    return [*_rami_scritti_letti(argomenti), *_rami_scritti_letti(_senza_valori(argomenti, _RAMO_CON_VALORE))]


def _rami_scritti_letti(argomenti):
    nomi = [p for p in argomenti if not p.startswith("-")]

    def con(intera, minimo, lettere):
        return any(_inizio_di(o, intera, minimo) or (_corta(o) and any(c in o[1:] for c in lettere))
                   for o in argomenti)

    if con("--move", "--mo", "mM"):
        return nomi
    if con("--copy", "--cop", "cC"):
        return nomi[-1:]
    if con("--force", "--for", "f") or any(o.startswith("--force") for o in argomenti):
        return nomi[:1]
    return []


def _indirizzo_api(parola):
    """L'indirizzo come lo vede GitHub: `%2F` decodificato, senza `#…`, `?…` e barre finali (PR 847)."""
    prima = None
    while prima != parola:
        prima, parola = parola, unquote(parola)
    return re.split(r"[#?]", parola, maxsplit=1)[0].rstrip("/")


def _chiave_vietata(testo):
    """Una chiave delle famiglie vietate (anche scritta `chiave=valore`), tranne le due aperte da K71."""
    return _CHIAVE_TUTTI.match(testo) is not None and _CHIAVI_APERTE.fullmatch(testo.split("=", 1)[0]) is None


def _config_tutti(valori):
    """`-c remote.origin.push=:sviluppo` o `remote.origin.mirror=true`: `git push origin` cancella o fa un mirror."""
    return any(_chiave_vietata(v.removeprefix("--config-env=")) for v in valori)


def _config_ganci(valori):
    """K68: `-c core.hooksPath=/dev/null` o `--config-env=core.hooksPath=X`: il push salta il lucchetto."""
    return any(_CHIAVE_GANCI.match(v.removeprefix("--config-env=")) for v in valori)


def _tocca_ganci(parola):
    """La chiave `core.hooksPath`, o tutta la sezione `core` (togliendola sparisce anche lei)."""
    return _CHIAVE_GANCI.match(parola) is not None or parola.lower() == "core"


def _git_config(resto):
    """`git config alias.p '…'`, `config set push.default …`, `--add remote.origin.push …`: scrivere è vietato.
    Leggere (`git config remote.origin.push`, `--get`) e togliere (`--unset`) restano liberi, tranne togliere
    `core.hooksPath` (K68) o `include.path` (G57b). `git config -e` è sempre vietato (K66): l'editor può scrivere qualunque cosa. Anche
    con le lettere corte unite: git legge `-ze` come `-z -e`.
    Ritorna il motivo, o None."""
    if resto[0] != "config":
        return None
    if any(p in ("-e", "edit") or _inizio_di(p, "--edit", "--ed") or (_corta(p) and "e" in p[1:]) for p in resto[1:]):
        return MOTIVO_TUTTI
    if any(p in _CONFIG_LEGGE for p in resto[1:]):
        toglie = any(p in _CONFIG_TOGLIE for p in resto[1:])
        # G57b: la riga `include.path` accende la copia del lucchetto fuori dal progetto: toglierla la spegne
        return MOTIVO_GANCI if toglie and any(_tocca_ganci(p) or p.lower() in ("include", "include.path")
                                              for p in resto[1:] if not p.startswith("-")) else None
    argomenti, salta = [], False
    for p in resto[1:]:
        if salta:
            salta = False
        elif p in _CONFIG_CON_VALORE:
            salta = True
        elif not p.startswith("-") and p not in _CONFIG_SCRIVE:
            argomenti.append(p)
    scrive = len(argomenti) >= 2 or any(p in _CONFIG_SCRIVE for p in resto[1:])
    if scrive and any(_tocca_ganci(p) or p.lower() == "include" for p in argomenti):  # anche `--rename-section include x`
        return MOTIVO_GANCI
    if scrive and argomenti and _CHIAVE_PROGRAMMA.fullmatch(argomenti[0].split("=", 1)[0]):
        return MOTIVO_PROGRAMMA  # G81: git farebbe partire quel programma più tardi, senza il guardiano
    # K71: solo la chiave scritta (la prima parola) può essere una delle due aperte; rinominare sezioni mai
    rinomina = any(p in ("--rename-section", "rename-section") for p in resto[1:])
    vietata = [_chiave_vietata(p) if i == 0 and not rinomina else _CHIAVE_TUTTI.match(p) is not None
               for i, p in enumerate(argomenti)]
    return MOTIVO_TUTTI if scrive and any(vietata) else None


def _remote_mirror(resto):
    """`git remote add --mirror=push o2 …`: poi un semplice `git push o2` è un mirror."""
    return resto[0] == "remote" and any(_inizio_di(p, "--mirror", "--m") for p in resto[1:])


def _variabili_config(parole):
    """`GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=remote.origin.push …` o `GIT_CONFIG_PARAMETERS=…`, anche dopo `export`/`env`."""
    return any(re.match(r"GIT_CONFIG\w*=", p) for p in parole)


def _sotto_ai(spec):
    """K71: la destinazione dell'invio resta tra i rami `ai/`: `refs/heads/ai/…` scritto per intero (con l'asterisco
    git vuole il nome intero), oppure `ai/…` senza asterisco, che git completa in `refs/heads/ai/…`.
    Giudizio ter: una destinazione con `..` non è mai sotto `ai/` (`refs/heads/ai/../main` esce dalla cartella)."""
    destinazione = spec.split(":")[-1]
    if ".." in destinazione:
        return False
    if "*" in destinazione:
        return destinazione.startswith("refs/heads/ai/")
    return destinazione.startswith(("refs/heads/ai/", "ai/"))


def _tutti_i_rami(opzioni, refspec):
    """K59: `--mirror`, `--prune`, `--all`, `--branches` (anche accorciati), un `*` o una destinazione vuota.
    K71: `--prune` e l'asterisco sono liberi quando c'è almeno un nome e ogni destinazione resta sotto `refs/heads/ai/`.
    Giudizio ter: l'asterisco non è mai libero con la sinistra vuota (`:refs/heads/ai/*`) o con `--delete`/`-d`:
    lì resta fermo come su `sviluppo`."""
    if any(_inizio_di(o, intera, minimo) for o in opzioni for intera, minimo in _TUTTI if intera != "--prune"):
        return True
    if any("*" in p for p in refspec) and (_ha_cancella(opzioni) or any(p.startswith(":") for p in refspec)):
        return True
    if any(_inizio_di(o, "--prune", "--pr") for o in opzioni) or any("*" in p for p in refspec):
        return not refspec or not all(_sotto_ai(p) for p in refspec)
    return any("" in _nomi_ramo(p) for p in refspec)


def _stella_sicura(parola, stella_nuda=True):
    """K71: un `*` in un invio che resta sotto `refs/heads/ai/` (e senza altri pezzi che non si sanno leggere), solo
    nel caso stretto di `_stella_libera`: lì la shell non lo tocca e lo legge git. Senza apici lo allarga la shell
    con i nomi dei file della cartella, e un nome di file può contenere i due punti (`refs/heads/ai/x:main`)."""
    return (not stella_nuda and "*" in parola and not _DINAMICO.search(parola.replace("*", ""))
            and _sotto_ai(parola))


# una parola scritta tutta fra apici: `'…'` senza altri apici dentro, o `"…"` senza apici, `$`, apici inversi, `\`, `!`
_PAROLA_TRA_APICI = re.compile(r"'[^']*'|\"[^\"$`\\!]*\"")


def _stella_libera(comando):
    """Giudizio bis della PR 979: il caso stretto in cui l'asterisco di un invio è libero. Il comando è una riga sola,
    non ha nessun `#` (un commento può ingannare chi conta gli apici) e ogni parola con un `*` o con un apice è
    scritta tutta fra apici. Niente conto degli apici: in ogni altro caso l'asterisco è fermo."""
    if not comando or "\n" in comando or "\r" in comando or "#" in comando:
        return False
    return all(_PAROLA_TRA_APICI.fullmatch(parola) for parola in re.split(r"[ \t]+", comando)
               if "*" in parola or "'" in parola or '"' in parola)


def _gh_api_protetto(parole):
    """K59: `gh api -X DELETE|PATCH …/git/refs/heads/main` e `-X DELETE …/branches/sviluppo/protection`.

    K69: ogni richiesta che scrive (un metodo diverso da GET, o dei campi) verso i riferimenti di un ramo principale,
    il suo nome (`…/rename`) o la sua protezione (anche gli indirizzi sotto), anche con `repositories/<numero>` al
    posto di `repos/<a>/<b>`; verso il progetto quando cambia il ramo principale (`default_branch`) o fa quello che
    fanno `gh repo delete`, `rename`, `archive`; e `gh api graphql` con le richieste che fanno le stesse cose."""
    if len(parole) < 2 or os.path.basename(parole[0]).lower() != "gh" or parole[1] != "api":
        return None
    metodo, campi, ingresso, indirizzi = _richiesta_api(parole[2:])
    if any(_GRAPHQL_API.search(a) for a in indirizzi):
        return _graphql_vietato(campi, ingresso)
    if not _scrive(metodo):
        return None
    chiavi = {_chiave_del_campo(testo) for _, testo in campi}
    for indirizzo in indirizzi:
        rif, ramo = _RIF_API.search(indirizzo), _RAMO_API.search(indirizzo)
        if rif and _tra(rif.group("rif"), NON_CANCELLABILI):
            return {"DELETE": MOTIVO_CANCELLA, "PATCH": MOTIVO_FORZA}.get(metodo, MOTIVO_GITHUB)
        if ramo and _tra(ramo.group("ramo"), NON_CANCELLABILI):
            togli_protezione = metodo == "DELETE" and ramo.group("cosa").lower() == "protection" and not ramo.group("sotto")
            return MOTIVO_CANCELLA if togli_protezione else MOTIVO_GITHUB
        if _PROGETTO_API.search(indirizzo) and (metodo == "DELETE" or ingresso or chiavi & _CAMPI_PROGETTO):
            return MOTIVO_GITHUB
    return None


def _graphql_vietato(campi, ingresso):
    """K69: le richieste graphql che cancellano o spostano i rami, la loro protezione o il progetto. Se il testo viene da
    un file (`--input`, `-F query=@file`) non si sa cosa chiede: nel dubbio ferma."""
    if ingresso or any(nome in ("-F", "--field") and testo.partition("=")[2].startswith("@") for nome, testo in campi):
        return MOTIVO_GITHUB
    testo = " ".join(t for _, t in campi)
    if _GRAPHQL_VIETATE.search(testo):
        return MOTIVO_GITHUB
    if re.search(r"\bcreateRef\b", testo, re.I) and any(_tra(p, _PRINCIPALI) for p in re.findall(r"[\w./-]+", testo)):
        return MOTIVO_GITHUB
    return None


def _gh_repo(parole):
    """K69: `gh repo delete`, `rename`, `archive` e `edit --default-branch`: sempre fermi."""
    if len(parole) < 3 or os.path.basename(parole[0]).lower() != "gh" or parole[1] != "repo":
        return None
    sotto = next((p for p in parole[2:] if not p.startswith("-")), "")
    if sotto in ("delete", "rename", "archive"):
        return MOTIVO_GITHUB
    if sotto == "edit" and any(p == "--default-branch" or p.startswith("--default-branch=") for p in parole[2:]):
        return MOTIVO_GITHUB
    return None


def _espone_il_progetto(parole):
    """G77: `gh api` e `gh repo` quando cambiano chi può vedere il progetto. Togliere (DELETE) una chiave, un collaboratore
    o le pagine non mostra niente a nessuno e resta libero, come le letture."""
    if len(parole) < 3 or os.path.basename(parole[0]).lower() != "gh":
        return False
    if parole[1] == "repo":
        return _gh_repo_espone([p.split("=", 1)[0].lower() for p in parole[2:]])
    if parole[1] in ("ssh-key", "gpg-key"):  # K99a: una chiave dell'account apre tutti i progetti
        return "add" in parole[2:]
    if parole[1] != "api":
        return False
    metodo, campi, _, indirizzi = _richiesta_api(parole[2:])
    if any(_GRAPHQL_API.search(a) for a in indirizzi):  # tutte le parole: la rete di sicurezza taglia la domanda a ogni spazio
        domanda = " ".join(parole[2:])
        return bool(re.search(r"\bmutation\b", domanda, re.I) and _ESPONE_GRAPHQL.search(domanda))
    if not _scrive(metodo):
        return False
    chiavi = {_chiave_del_campo(testo) for _, testo in campi} | _chiavi_nell_indirizzo(parole[2:])
    return any(metodo != "DELETE" and _ESPONE_API.search(a) or _PROGETTO_API.search(a) and chiavi & _CAMPI_VISIBILI
               for a in indirizzi)


def _gh_repo_espone(nomi):
    """G77: `gh repo edit --visibility …` e `--allow-forking`; una chiave nuova (`deploy-key add`); un progetto nuovo che nasce
    aperto (`create` o `new`, con `--public` o `--internal`)."""
    scritti = {*nomi}  # si guardano tutti e tre i gesti: una di queste parole può essere solo un titolo (`-t new`)
    return bool("edit" in scritti and scritti & {"--visibility", "--allow-forking"}
                or scritti & {"create", "new"} and scritti & {"--public", "--internal"}
                or {"deploy-key", "add"} <= scritti)


def _chiave_del_campo(testo):
    """`Private=false` è `private`, `source[branch]=x` è `source`."""
    return testo.split("=", 1)[0].split("[", 1)[0].strip().lower()


def _chiavi_nell_indirizzo(argomenti):
    """G77: i campi scritti nell'indirizzo, dopo il punto di domanda (`repos/a/b?private=false`)."""
    return {_chiave_del_campo(unquote(campo)) for parola in argomenti if "?" in parola
            for campo in parola.split("?", 1)[1].split("&")}


def _metodo_scrive(valore):
    return _scrive(valore.strip().upper())


def _curl_scrive(argomenti):
    """`curl -X DELETE`, `-sSX PATCH`, `--request=PUT`, `-d`, `--data…`, `--json`, `-F`, `--form…`, `-T`, `-K`."""
    for i, parola in enumerate(argomenti):
        prossima = argomenti[i + 1] if i + 1 < len(argomenti) else ""
        parola = parola.replace("--expand-", "--", 1)  # K99a: `--expand-data` è `--data`; e curl capisce i nomi accorciati
        if _inizio_di(parola, "--request", "--req") and _metodo_scrive(parola.split("=", 1)[1] if "=" in parola else prossima):
            return True
        if parola.startswith(("--dat", "--js", "--form", "--up", "--conf")):
            return True
        if parola.startswith("-") and not parola.startswith("--"):
            lettere = parola[1:]
            prima, x, dopo = lettere.partition("X")
            if any(c in prima for c in "dFTK") or (x and _metodo_scrive(dopo or prossima)):
                return True
    return False


def _wget_scrive(argomenti):
    """`wget --method=DELETE`, `--method DELETE`, `--post-data`, `--post-file`, `--body-data`, `--body-file`, `-e`."""
    for i, parola in enumerate(argomenti):
        prossima = argomenti[i + 1] if i + 1 < len(argomenti) else ""
        if _inizio_di(parola, "--method", "--me") and _metodo_scrive(parola.split("=", 1)[1] if "=" in parola else prossima):
            return True  # K99a: wget capisce i nomi accorciati
        if parola.startswith(("--post-", "--body-", "--exe", "--conf", "-e")):
            return True
    return False


def _httpie_scrive(argomenti):
    """`http DELETE …`, `http PATCH …`, o un dato (`nome=valore`, `nome:=1`, `nome@file`; `nome==valore` è una lettura)."""
    for parola in argomenti:
        opzione = parola.split("=", 1)[0]  # G77: anche `--raw='{…}'`
        if parola.upper() in ("DELETE", "PATCH", "PUT", "POST") or opzione in ("-f", "--form", "--raw", "--multipart"):
            return True
        if not parola.startswith("-") and "github" not in parola.lower() and re.search(r"(?<!=)=(?!=)|@", parola):
            return True
    return False


_SCRITTURE_WEB = {"curl": _curl_scrive, "wget": _wget_scrive, "http": _httpie_scrive, "https": _httpie_scrive,
                  "xh": _httpie_scrive, "xhs": _httpie_scrive}


def _github_senza_gh(parole):
    """K69: `curl`, `wget`, `http` che scrivono su api.github.com, e `gh auth token` (la chiave messa in un comando)."""
    if not parole:
        return None
    nome = os.path.basename(parole[0]).lower()
    if nome == "gh" and [p for p in parole[1:] if not p.startswith("-")][:2] == ["auth", "token"]:
        return MOTIVO_CHIAVE
    verso_github = any("github" in _indirizzo_api(p).lower() for p in parole[1:])
    return MOTIVO_CHIAVE if nome in _SCRITTURE_WEB and verso_github and _SCRITTURE_WEB[nome](parole[1:]) else None


def _chiede_la_chiave(comando):
    """K69: `gh auth token` in qualunque punto del comando, anche tra virgolette o con spazi in più."""
    for testo in (re.sub(r"[\"'\\]", "", comando), _senza_virgolette(comando).replace("_", " ")):
        if re.search(r"(?<![\w.-])gh\s+auth\s+token(?![\w-])", testo):
            return True
    return False


# K70: le opzioni di `gh api` che prendono un valore, divise per cosa sono; le altre lettere corte sono interruttori
_GH_API_METODO = ("-X", "--method")
_GH_API_CAMPO = ("-f", "-F", "--field", "--raw-field")
_GH_API_ALTRO = ("-H", "--header", "-q", "--jq", "-t", "--template", "-p", "--preview", "--hostname", "--cache")
_LETTERE_CON_VALORE = "XfFHqtp"
_UNIONE_API = re.compile(r"(?:^|/)(?:repos/[^/]+/[^/]+|repositories/\d+)/pulls/\d+/merge$", re.I)
_UNIONE_GRAPHQL = re.compile(r"mergePullRequest|enablePullRequestAutoMerge", re.I)


def _opzione_gh(parola, prossima):
    """Una parola di `gh api` che comincia con `-`: (che cosa è, nome, valore, quante parole usa). Come le legge gh: `-X PUT`,
    `-XPUT`, `--method=PUT`, `-fkey=v`, e le lettere corte unite (`-iX PUT`: la prima che vuole un valore prende il resto
    della parola, o la parola dopo)."""
    nome, uguale, valore = parola.partition("=")
    if parola.startswith("--"):
        tipo = ("metodo" if nome in _GH_API_METODO else "campo" if nome in _GH_API_CAMPO else
                "ingresso" if nome == "--input" else "altro" if nome in _GH_API_ALTRO else None)
        if tipo is None:
            return None, nome, "", 1
        return (tipo, nome, valore, 1) if uguale else (tipo, nome, prossima or "", 2)
    for i, lettera in enumerate(parola[1:], start=2):
        if lettera in _LETTERE_CON_VALORE:
            tipo = "metodo" if lettera == "X" else "campo" if lettera in "fF" else "altro"
            resto = parola[i:].removeprefix("=")
            return (tipo, "-" + lettera, resto, 1) if resto else (tipo, "-" + lettera, prossima or "", 2)
    return None, parola, "", 1


# K99a: lettere corte di `gh api` che sono interruttori, con il loro valore: in `-i=t` la `t` non è un'opzione
_INTERRUTTORE_CON_VALORE = re.compile(rf"(-[^-={_LETTERE_CON_VALORE}]+)=.+", re.S)


# i comandi veri di gh (`gh help reference`) che cambiano qualcosa: solo per questi vale la lettura qui sotto
_GH_CONOSCIUTI = {"api", "alias", "attestation", "auth", "cache", "codespace", "cs", "config", "extension", "extensions", "ext", "gist",
                  "gpg-key", "issue", "label", "org", "pr", "project", "release", "repo", "rs", "ruleset", "run", "secret", "ssh-key",
                  "variable", "workflow"}


def _porta_via_la_parola_dopo(opzione):
    return "=" not in opzione and (opzione.startswith("--") or len(opzione) == 2)


def _gh_come_lo_legge(parole):
    """K99a: le parole di un comando di gh come le mette in fila gh: prima il nome del comando, poi le opzioni scritte davanti o in
    mezzo (`gh --help=false repo edit`, `gh -X PUT api …`: gh le dà al comando). Per trovare il nome gh crede che un'opzione
    senza `=` (una lunga, o una lettera sola) si porti via la parola dopo. Questa lettura si aggiunge a quella com'è scritto."""
    if not parole or os.path.basename(parole[0]).lower() != "gh":
        return parole
    nomi, davanti, i = [], [], 1
    while i < len(parole) and len(nomi) < 2 and parole[i] != "--":
        parola, i = parole[i], i + 1
        if parola and not parola.startswith("-"):
            nomi.append(parola)
            if not _gh_famiglia(parola):
                break
            continue
        davanti.append(parola)
        if _porta_via_la_parola_dopo(parola):
            davanti += parole[i:i + 1]
            i += 1
    if not nomi or nomi[0] not in _GH_CONOSCIUTI:  # `$PY -m unittest tests $X`: `$PY` non si legge, ma non è gh
        return parole
    lette = [parole[0], *nomi, *davanti, *parole[i:]]
    return [_INTERRUTTORE_CON_VALORE.sub(r"\1", p) for p in lette] if nomi == ["api"] else lette


def _richiesta_api(argomenti):
    """`gh api …`: (metodo in maiuscolo, campi [(opzione, testo)], c'è --input, indirizzi). Senza metodo scritto gh
    usa POST se ci sono campi o --input, altrimenti GET. Gli indirizzi sono tutte le parole che non sono opzioni né
    valori, puliti come li vede GitHub (`%2F`, barra finale)."""
    metodo, campi, ingresso, indirizzi, i = None, [], False, [], 0
    while i < len(argomenti):
        parola = argomenti[i]
        if not parola.startswith("-") or parola == "-":
            indirizzi.append(_percorso_pulito(_indirizzo_api(parola)))
            i += 1
            continue
        prossima = argomenti[i + 1] if i + 1 < len(argomenti) else None
        tipo, nome, valore, passi = _opzione_gh(parola, prossima)
        if tipo == "metodo":
            metodo = valore
        elif tipo == "campo":
            campi.append((nome, valore))
        elif tipo == "ingresso":
            ingresso = True
        i += passi
    indirizzi += [posixpath.normpath(a) for a in indirizzi if "/." in a]  # K99a: `repos/a/b/x/..` e `repos/a/b/.`, nel dubbio, sono `repos/a/b`
    if metodo is None:
        metodo = "POST" if campi or ingresso else "GET"
    return metodo.strip().upper(), campi, ingresso, indirizzi


def _scrive(metodo):
    return metodo not in ("GET", "HEAD")


def _gh_unisce(parole):
    """K70: `gh pr merge` (anche con `-R x` in mezzo), `gh api -X PUT …/pulls/<n>/merge` e la stessa cosa scritta in
    graphql. Dal comando non si sa verso quale ramo va la richiesta: le nostre vanno tutte in sviluppo o in main, e
    per questo ogni unione chiesta dalla riga di comando si ferma. L'attrezzo ufficiale la chiede dal suo codice."""
    if len(parole) < 3 or os.path.basename(parole[0]).lower() != "gh":
        return False
    nomi, i = [], 1
    while i < len(parole) and len(nomi) < 2:
        if parole[i] in ("-R", "--repo"):
            i += 2
            continue
        if not parole[i].startswith("-"):
            nomi.append(parole[i])
        i += 1
    if nomi == ["pr", "merge"]:
        return True
    if parole[1] != "api":
        return False
    metodo, campi, _, indirizzi = _richiesta_api(parole[2:])
    if _scrive(metodo) and any(_UNIONE_API.search(a) for a in indirizzi):
        return True
    graphql = any(re.search(r"(?:^|/)graphql$", a, re.I) for a in indirizzi)
    return graphql and any(_UNIONE_GRAPHQL.search(testo) for _, testo in campi)


def _graffe(parola):
    """G82: le parole che la shell ricava da `parola` allargando le graffe con la virgola (`{a,b}`), al massimo
    `_TETTO_GRAFFE`; None se sono di più o se c'è una sequenza (`{a..z}`): nel dubbio non si sa leggere."""
    if _SEQUENZA.search(parola):
        return None
    fatte, da_fare = [], [parola]
    while da_fare:
        parola = da_fare.pop()
        trovato = _GRAFFE.search(parola)
        if not trovato:
            fatte.append(parola)
        else:
            da_fare += [parola[:trovato.start()] + pezzo + parola[trovato.end():] for pezzo in trovato.group(1).split(",")]
        if len(fatte) + len(da_fare) > _TETTO_GRAFFE:
            return None
    return fatte


def _graffe_della_shell(parola):
    """G80c: come `_graffe`, ma nell'ordine della shell e anche con le graffe una dentro l'altra: `{x,{git,push}}` sono tre
    parole. Una sequenza (`{1..3}`), una variabile (`${X}`) e una graffa senza virgola o che non si chiude restano come
    sono. None se le parole sono più di `_TETTO_GRAFFE`, o se le graffe sono troppe per leggerle."""
    if parola.count("{") > _TETTO_ANNIDATE:
        return None
    for trovato in re.finditer(r"(?<!\$)\{", parola):
        virgole, fine = _virgole_e_fine(parola, trovato.start())
        if fine is None or not virgole:
            continue
        tagli = [trovato.start(), *virgole, fine]
        pezzi = [_graffe_della_shell(parola[a + 1:b]) for a, b in zip(tagli, tagli[1:])]
        dopo = _graffe_della_shell(parola[fine + 1:])
        if dopo is None or None in pezzi or sum(map(len, pezzi)) * len(dopo) > _TETTO_GRAFFE:
            return None
        return [parola[:tagli[0]] + pezzo + coda for alternative in pezzi for pezzo in alternative for coda in dopo]
    return [parola]


def _virgole_e_fine(parola, inizio):
    """G80c: per la graffa aperta in `inizio`, dove sono le sue virgole (non quelle delle graffe di dentro) e dove si chiude
    (None se non si chiude)."""
    virgole, livello = [], 0
    for i in range(inizio, len(parola)):
        livello += {"{": 1, "}": -1}.get(parola[i], 0)
        if livello == 0:
            return virgole, i
        if livello == 1 and parola[i] == ",":
            virgole.append(i)
    return virgole, None


def _nome_ricomposto(nome):
    """G82: il nome del programma ha un pezzo che la shell allarga (`{…}`, `*`, `?`, `[…]`) e, allargato, può dare
    git o gh (`{git,push}`, `g{i,}t`, `[g]it` con un file `git` nella cartella): la shell ricompone il comando."""
    if not _ALLARGA.search(nome):
        return False
    parole = _graffe(nome)
    return parole is None or any(fnmatch.fnmatchcase(programma, os.path.basename(parola).lower())
                                 for parola in parole for programma in ("git", "gh"))


def _opzione_ricomposta(parola, valore):
    """G82: un'opzione di git prima del sottocomando che la shell ricompone. In un valore (`-C {.,push}`) contano
    graffe e caratteri jolly, ma non le graffe di una variabile: `-C "${DIR}"` resta libero, come `-C "$DIR"`.
    G82 bis: nel nome dell'opzione (`-C$X`, `--no-pager$X`) conta anche `$`: git non accetta un valore attaccato,
    e quello che la variabile aggiunge diventa un'altra parola, magari il sottocomando."""
    if valore:
        return bool(_ALLARGA.search(_VARIABILE_GRAFFE.sub("", parola)))
    nome, uguale, resto = parola.partition("=")
    return bool(_RICOMPONE.search(nome) or _ALLARGA.search(_VARIABILE_GRAFFE.sub("", uguale + resto)))


def _sotto_ricomposto(parola):
    """G82 bis: la parola del sottocomando (di git o di gh) ha un pezzo che la shell fa sparire, riempie o allarga.
    Un `$` o un apice inverso all'inizio (`git $C`) lo guardano già la lettura pulita, che legge il valore scritto
    nel comando e dà il motivo giusto, e `_GIT_SENZA_NOME`: qui conta quello in mezzo alla parola."""
    return bool(_ALLARGA.search(parola) or _RICOMPONE.search(parola[1:]))


def _sotto_gh_ricomposto(argomenti):
    """G82 bis: il nome del comando di gh (una parola, `gh api`, o due per i gruppi, `gh pr merge`) ha un pezzo che la
    shell ricompone. Le opzioni prima (`gh pr -R o/r merge`) si saltano, ma il loro nome non deve cambiare."""
    nomi, i = [], 0
    while i < len(argomenti) and len(nomi) < 2:
        parola = argomenti[i]
        if parola.startswith("-") and parola != "-":
            if _RICOMPONE.search(parola.partition("=")[0]):
                return True
            i += 2 if parola in _GH_CON_VALORE else 1
            continue
        nomi.append(parola)
        i += 1
        if not _gh_famiglia(parola):  # G86: `PR` (gh non lo accetta) vale come famiglia: dalla parte sicura
            break
    # per gh conta anche il segno all'inizio (`gh pr $(echo merge)`): non c'è un'altra regola che lo guardi
    return any(_RICOMPONE.search(n) for n in nomi)


# G85: dove la shell finisce un comando (`;`, `&`, `|`, a capo) e dove finisce solo una parola (`<`, `>`, parentesi)
_FINE_COMANDO = ";&|\n"
_FINE_PAROLA = "<>()"
# G85: la shell spezza una variabile anche fra virgolette doppie: "$@", "${A[@]}", "${!P@}" e, in zsh, "$=X",
# "${=X}", "${(f)X}" (i segni fra parentesi)
_SPEZZA_SEMPRE = re.compile(r"\$\{[=@(]|\$[=@]|\[@\]|\$\{![^}@]*@")
# G85: chiedere a zsh di spezzare ogni variabile: setopt shwordsplit (anche sh_word_split, set -o, unsetopt no…),
# set -y o setopt -y, emulate sh o ksh. Il testo è già senza virgolette, in minuscolo e senza `_`; niente `\b` davanti:
# la parola può stare attaccata a un'opzione (`git grep -Oemulate\ sh…`). Le ripetizioni non si sovrappongono
# (regola S8786 di Sonar): `[^}@]*@`, `[^\Wy]*y` (la `y` ovunque nel gruppo: `set -yx` vale come `set -y`)
_SPEZZA_TUTTO = re.compile(r"shwordsplit|set(?:opt)?\s+(?:[-+]\w+\s+)*-[^\Wy]*y|emulate(?:\s+-\S+)*\s+k?sh\b")
_GIT_O_GH = re.compile(r"(?<![\w.-])(git|gh)(?![\w.-])", re.I)


def _parole_grezze(testo):
    """G85: le parole del testo come le divide la shell, con le virgolette ancora dentro (la lettura pulita le
    toglie, e dopo non si sa più se una variabile era fra virgolette). `;`, `&`, `|` e a capo sono parole a sé, così
    si vede dove finisce un comando; `<`, `>` e le parentesi finiscono solo la parola. Le barre rovesce si tengono.
    G85 punti 8 e 9: un flusso (`<(…)`, `>(…)`) lascia la parola `<(` (o `>(`), così si vede che il valore di
    un'opzione arriva da un altro comando."""
    parole, parola, dentro, i = [], "", None, 0
    while i < len(testo):
        c = testo[i]
        if c == "\\" and dentro != "'":
            parola, i = parola + testo[i:i + 2], i + 2
            continue
        if dentro is None and c in "<>" and testo[i + 1:i + 2] == "(":
            parole += [parola, c + "("] if parola else [c + "("]
            parola, i = "", i + 2
            continue
        if dentro is None and (c.isspace() or c in _FINE_COMANDO + _FINE_PAROLA):
            parole += [parola] if parola else []
            parole += [c] if c in _FINE_COMANDO else []
            parola, i = "", i + 1
            continue
        if dentro is None and c in "\"'":
            dentro = c
        elif c == dentro:
            dentro = None
        parola, i = parola + c, i + 1
    return parole + [parola] if parola else parole


def _si_spezza(parola):
    """G85: la shell spezza la parola in più parole. Fuori dalle virgolette basta un `$` o un apice inverso (anche
    dopo una barra rovescia: nel dubbio); fra virgolette doppie solo le forme di `_SPEZZA_SEMPRE`. Fra virgolette
    semplici niente: lì la shell non tocca nulla. Un flusso (`<(`, vedi `_parole_grezze`) arriva da un altro comando:
    nel dubbio, come una variabile."""
    if parola in ("<(", ">("):
        return True
    fuori, doppie, dentro, i = [], [], None, 0
    while i < len(parola):
        c = parola[i]
        if c == "\\" and dentro != "'":
            (fuori if dentro is None else doppie).append(parola[i + 1:i + 2])
            i += 2
            continue
        if dentro is None and c in "\"'":
            dentro = c
        elif c == dentro:
            dentro = None
        elif dentro is None:
            fuori.append(c)
        elif dentro == '"':
            doppie.append(c)
        i += 1
    return bool(re.search(r"[$`]", "".join(fuori)) or _SPEZZA_SEMPRE.search("".join(doppie)))


def _opzioni_git_spezzate(parole):
    """G85: un'opzione di git prima del sottocomando (il nome, o il valore staccato di `-C`, `-c`, `--git-dir`, …)
    che la shell spezza: la seconda parola può diventare il sottocomando (`-C $X` con X='. push')."""
    i = 0
    while i < len(parole) and parole[i] not in _FINE_COMANDO:
        nome = _senza_virgolette(parole[i])
        if not nome.startswith("-") or nome == "-":
            return False
        valore = [p for p in parole[i + 1:i + 2] if p not in _FINE_COMANDO] if nome in _GIT_CON_VALORE else []
        if any(_si_spezza(p) for p in (parole[i], *valore)):
            return True
        i += 1 + len(valore)
    return False


def _progetto_gh_spezzato(parole):
    """G85: in gh, il valore di `-R`/`--repo` (staccato, con `=` o attaccato) prima della fine del nome del comando
    che la shell spezza: `gh pr -R $Y 5 --merge` con Y='o/r merge' diventa `gh pr -R o/r merge 5 --merge`."""
    nomi, i = 0, 0
    while i < len(parole) and parole[i] not in _FINE_COMANDO and nomi < 2:
        nome = _senza_virgolette(parole[i])
        if not nome.startswith("-") or nome == "-":
            if nomi == 0 and not _gh_famiglia(nome):
                return False
            nomi, i = nomi + 1, i + 1
            continue
        chiave = nome.partition("=")[0]
        progetto = chiave in _GH_CON_VALORE or (chiave.startswith("-R") and not chiave.startswith("--"))
        valore = [p for p in parole[i + 1:i + 2] if p not in _FINE_COMANDO] if nome in _GH_CON_VALORE else []
        if progetto and any(_si_spezza(p) for p in (parole[i], *valore)):
            return True
        i += 1 + len(valore)
    return False


def _spezzata_da(parole, programmi=None):
    """G85: dopo la parola `git` o `gh` (`parole[0]`), una variabile che la shell spezza dove conta. G96: con
    `programmi` si dice quale programma può essere `parole[0]` (tutti e due, se arriva da un testo)."""
    programmi = programmi or (os.path.basename(_senza_virgolette(parole[0])).lower(),)
    return any(_opzioni_git_spezzate(parole[1:]) if programma == "git" else
               _progetto_gh_spezzato(parole[1:]) or _valore_gh_spezzato(parole[1:])
               for programma in programmi)


def _valore_gh_spezzato(parole):
    """K99a: `gh api -X PATCH repos/a/b -f description=$D`: senza virgolette il valore può portare con sé un'altra opzione. Conta
    dove un'opzione in più fa danni (vedi `_delicato`) e in `gh repo create`; non in graphql, e nell'indirizzo solo se ci sono dei
    campi: `gh api repos/$R` si usa ogni giorno."""
    parole = list(itertools.takewhile(lambda p: p not in _FINE_COMANDO, parole))
    spezzate = {_senza_virgolette(p) for p in parole if re.search("[$`(]", p) and _si_spezza(p)}
    if not spezzate:
        return False
    lette = _gh_come_lo_legge(["gh", *map(_senza_virgolette, parole)])[1:]
    if lette[:1] != ["api"]:
        return lette[:2] in (["repo", "create"], ["repo", "new"])
    _, campi, _, indirizzi = _richiesta_api(lette[1:])
    if any(map(_GRAPHQL_API.search, indirizzi)):
        return False
    nell_indirizzo = {p for p in spezzate if _percorso_pulito(_indirizzo_api(p)) in indirizzi}
    return bool(nell_indirizzo and campi) or any(  # con dei campi era già fermo: `-X GET` da solo non basta a liberarlo
        p in spezzate - nell_indirizzo and _delicato(lette[:i + 1], lette[i + 1:]) for i, p in enumerate(lette))


def _programmi_possibili(parola):
    """G96 punto 5.2: quale dei due programmi sorvegliati può essere la parola: quello scritto (`git`, `"/usr/bin/gh"`)
    o, se la parola arriva da un testo (`$G`, `${G:-git}`, `"$(echo git)"`, apici rovesciati, `$'…'`), tutti e due:
    nel dubbio. Fra apici semplici il `$` è solo testo."""
    nome = os.path.basename(_senza_virgolette(parola)).lower()
    if nome in ("git", "gh"):
        return (nome,)
    return ("git", "gh") if re.search(r"[$`]", re.sub(r"'[^']*'", "", parola)) else ()


def _variabile_spezzata(comando, tutte=False):
    """G85: nel comando, un git o un gh con una variabile che la shell spezza in più parole (vedi `_spezzata_da`).
    Si legge il testo grezzo, prima che le virgolette spariscano. Senza `tutte` contano i git e i gh che sono parole
    del comando (anche `"git"`, `g''it`, `/usr/bin/git`, dopo `do`, `env`, `sudo`, …), non quelli dentro un testo
    fra virgolette (un messaggio). Con `tutte` (la rete di sicurezza, quando c'è un esecutore) conta ogni git e gh,
    anche dentro un testo: può diventare un comando, e lì si legge da capo, come lo leggerebbe la shell di dentro.
    G85 punti 8 e 9: con `tutte` si rilegge anche ogni testo come lo riceve il programma di dentro, cioè con le
    virgolette di fuori tolte (`bash -c '"git" -C $X …'`, `g\\it`, `eval git -C '$X' …`), fino a `_PROFONDITA_TESTI`."""
    if _spezzata_nelle_parole(_parole_grezze(comando)):
        return True
    if not tutte:
        return False
    riletti = _tutti_i_riletti(comando)
    return riletti is None or any(_spezzata_nel_testo(testo) for testo in (comando, *riletti))


_TETTO_NOMI = 500_000  # G80d: parole rilette da ogni nome che può essere git o gh: oltre, nel dubbio fermo


def _nomi_possibili(parole):
    """G96 punto 5.2: da quali parole può cominciare un git o un gh, e quale dei due. G80d: None se rileggere tutto quello
    che hanno dopo costa troppo."""
    nomi = [(i, programmi) for i, programmi in enumerate(map(_programmi_possibili, parole)) if programmi]
    return nomi if sum(len(parole) - i for i, _ in nomi) <= _TETTO_NOMI else None


def _spezzata_nelle_parole(parole):
    """G85: una parola che è git o gh seguita da una variabile spezzata. G96 punto 5.2: conta anche una parola che
    arriva da un testo (vedi `_programmi_possibili`)."""
    nomi = _nomi_possibili(parole)
    return nomi is None or any(_spezzata_da(parole[i:], programmi) for i, programmi in nomi)


def _spezzata_nel_testo(testo):
    """G85: ogni git e gh del testo, ovunque stia, letto da lì in avanti."""
    return (_spezzata_nelle_parole(_parole_grezze(testo))
            or any(_spezzata_da(_parole_grezze(testo[trovato.start():])) for trovato in _GIT_O_GH.finditer(testo)))


# Rilettura del 21/12 (G96 punto 5.2): le parole che lasciano la parola dopo al posto del programma: parole chiave
# della shell, e programmi che fanno partire la parola dopo (con le loro opzioni e i loro valori)
_PAROLE_CHIAVE = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time"}
_FANNO_PARTIRE = {"command", "builtin", "exec", "env", "noglob", "nocorrect", "nice", "nohup", "sudo", "doas",
                  "eval", "watch", "xargs", "stdbuf", "timeout", "caffeinate"}  # solo-mac: ok


def _al_posto_del_programma(parole):
    """Rilettura del 21/12: gli indici delle parole che la shell userebbe come nome del programma: la prima di ogni
    comando, dopo gli assegnamenti (`X=1`), le parole chiave (`then`, `do`, `!`) e i programmi che fanno partire la
    parola dopo (`command`, `env -u A`, `nice -n 5`, `timeout 5`)."""
    inizio, prefisso, dopo_opzione = True, False, False
    for i, parola in enumerate(parole):
        if parola in _FINE_COMANDO:
            inizio, prefisso, dopo_opzione = True, False, False
            continue
        if not inizio or parola in _PAROLE_CHIAVE or re.match(r"\w+(\[[^]]*\])?\+?=", parola):
            continue
        if prefisso and (parola.startswith("-") or re.fullmatch(r"\d+(\.\d+)?[smhd]?", parola)
                         or (dopo_opzione and not re.search(r"[$`]", parola))):
            dopo_opzione = parola.startswith("-") and "=" not in parola
            continue
        yield i
        prefisso, dopo_opzione = os.path.basename(_senza_virgolette(parola)).lower() in _FANNO_PARTIRE, False
        inizio = prefisso


# i gruppi di gh: il nome del comando sono due parole (`gh pr merge`)
_GH_GRUPPI = {"pr", "issue", "repo", "release", "run", "workflow", "secret", "variable", "gist", "label", "project",
              "cache", "codespace", "auth", "config", "extension", "alias", "ssh-key", "gpg-key", "org", "ruleset",
              "search", "attestation", "agent-task", "PR"}


def _sotto_da_un_testo(parole):
    """Rilettura del 21/12 (G96 punto 5.2, porta vecchia): la parola al posto del programma arriva da un testo (`$G`,
    `"$(echo git)"`: può essere git o gh) e al posto del sottocomando c'è un pezzo che si apre (`$X`, `"$X"`, `$(…)`,
    apici rovesciati): come dopo `git` scritto in chiaro (`git $X`), non si sa cosa farà il comando. Le opzioni prima
    del sottocomando si saltano, con il loro valore; per gh conta anche la seconda parola di un gruppo (`pr $X`)."""
    for i in _al_posto_del_programma(parole):
        if _programmi_possibili(parole[i]) != ("git", "gh") or not _si_apre_fuori(parole[i]):
            continue
        nomi = _nomi_del_comando(parole, i)
        if any(_si_apre_fuori(nome) and not _percorso_fra_virgolette(nome) for nome in nomi):
            return True
    return False


# K98c: un rinvio con il suo file: `2>/dev/null`, `>&1`, `{n}< f`, `<<< "$X"`; non un flusso (`<(…)`)
_RINVIO_INTERO = re.compile(r"""(?P<resta>\\.|'[^']*'|"(?:[^"\\]|\\.)*")|(?:(?<![^\s;&|()])(?:\{\w+\}|\d+))?(?:&>>?|<<[<-]?|>[>|!&]|<[>&]|[<>](?!\())"""
                            r"""\s*(?:\\.|'[^']*'|"(?:[^"\\]|\\.)*"|\$\([^()]*\)|`[^`]*`|[^\s;&|<>()"'`\\])*""", re.S)


def _nome_da_un_testo(testo):
    """Il testo ha un comando con il programma e il nome del comando che arrivano da un testo (vedi `_sotto_da_un_testo`)? K98c:
    si guarda anche senza i rinvii, che la shell toglie: il loro file sembrerebbe il nome del comando (`$G 2>/dev/null $P`)."""
    senza = _RINVIO_INTERO.sub(lambda trovato: trovato["resta"] or " ", testo) if re.search("[<>]", testo) else testo
    return any(_sotto_da_un_testo(_parole_grezze(letto)) for letto in dict.fromkeys((testo, senza)))


def _nomi_del_comando(parole, i):
    """Rilettura del 21/12: dopo il programma `parole[i]`, le parole del nome del comando: le opzioni prima si saltano,
    con il loro valore (`-C x`, `-R o/r`); una parola sola, o due se la prima è un gruppo di gh (`pr merge`)."""
    nomi, j = [], i + 1
    while j < len(parole) and parole[j] not in _FINE_COMANDO and len(nomi) < 2:
        nome = _senza_virgolette(parole[j])
        if nome.startswith("-") and nome != "-":
            j += 2 if nome in _GIT_CON_VALORE or nome in _GH_CON_VALORE else 1
            continue
        nomi.append(parole[j])
        j += 1
        if nome not in _GH_GRUPPI:
            break
    return nomi


def _percorso_fra_virgolette(parola):
    """Rilettura del 21/12: la parola resta una parola sola (ogni pezzo che si apre sta fra virgolette doppie, così la
    shell non la spezza) e ha una barra scritta fuori dai pezzi che si aprono: non può essere il nome di un comando di
    git o gh (`"$S/x.py"`, `"$D"/f`)."""
    dentro, fissi, i = None, "", 0
    while i < len(parola):
        c = parola[i]
        if c == "\\" and dentro != "'":
            fissi, i = fissi + parola[i + 1:i + 2], i + 2
        elif dentro != "'" and c in "$`":
            i = _fine_del_pezzo(parola, i) if dentro == '"' else None
            if i is None:
                return False
        else:
            dentro, fisso = _dopo_il_segno(dentro, c)
            fissi, i = fissi + fisso, i + 1
    return "/" in fissi


def _dopo_il_segno(dentro, c):
    """Rilettura del 21/12: dopo il segno `c`, fra quali virgolette si è (None, `'` o `"`) e il testo fisso che
    resta (le virgolette non restano)."""
    if dentro is None and c in "\"'":
        return c, ""
    if c == dentro:
        return None, ""
    return dentro, c


def _fine_del_pezzo(parola, i):
    """Rilettura del 21/12: dove finisce il pezzo che si apre in `parola[i]` (`$X`, `${…}`, `$(…)`, apici inversi);
    None se non si chiude."""
    if parola[i] == "`":
        fine = parola.find("`", i + 1)
        return None if fine < 0 else fine + 1
    if parola[i + 1:i + 2] in ("{", "("):
        apre, chiude, livello = parola[i + 1], "}" if parola[i + 1] == "{" else ")", 0
        for j in range(i + 1, len(parola)):
            livello += {apre: 1, chiude: -1}.get(parola[j], 0)
            if livello == 0:
                return j + 1
        return None
    nome = re.match(r"[A-Za-z_]\w*|[0-9#?@*!$-]", parola[i + 1:])
    return i + 1 + (nome.end() if nome else 0)

# G85 punti 8 e 9: quante volte si toglie un giro di virgolette (`bash -c "python3 -c '…'"` sono due giri)
_PROFONDITA_TESTI = 4
# G85 punto 9: i programmi che rimettono insieme le loro parole e le rileggono come un comando (`eval git -C '$X'`)
_RILEGGONO = {"eval", "watch"}


def _ansi_c(testo):
    """`$'…'` di bash e zsh: le sequenze con la barra (`\\x67` è `g`) diventano lettere; nel dubbio resta com'è."""
    try:
        return codecs.decode(testo, "unicode_escape")
    except (UnicodeDecodeError, ValueError):
        return testo


def _fra_doppie(testo, i):
    """Da `testo[i]` (dopo un `"`) fino al `"` che chiude: il contenuto come lo vede la shell (la barra toglie se
    stessa solo davanti a `$`, apice inverso, `"`, barra e a capo) e dove riprendere."""
    pezzi = []
    while i < len(testo) and testo[i] != '"':
        if testo[i] == "\\" and testo[i + 1:i + 2] in ('$', '`', '"', "\\", "\n"):
            pezzi.append("" if testo[i + 1] == "\n" else testo[i + 1])
            i += 2
            continue
        pezzi.append(testo[i])
        i += 1
    return "".join(pezzi), i + 1


def _un_giro_di_virgolette(testo):
    """G85 punti 8 e 9: le parole del testo con un giro di virgolette tolto, come le riceve il programma che le legge
    (`bash -c`, `eval`, un codice in riga). `;`, `&`, `|` e a capo restano parole a sé; `<`, `>` e le parentesi
    finiscono la parola."""
    parole, parola, i = [], [], 0
    while i < len(testo):
        c = testo[i]
        if c == "\\":
            parola.append("" if testo[i + 1:i + 2] == "\n" else testo[i + 1:i + 2])
            i += 2
        elif c == "'" or (c == "$" and testo.startswith("$'", i)):
            inizio = i + (2 if c == "$" else 1)
            fine = testo.find("'", inizio)
            fine = len(testo) if fine < 0 else fine
            parola.append(_ansi_c(testo[inizio:fine]) if c == "$" else testo[inizio:fine])
            i = fine + 1
        elif c == '"':
            dentro, i = _fra_doppie(testo, i + 1)
            parola.append(dentro)
        elif c.isspace() or c in _FINE_COMANDO + _FINE_PAROLA:
            parole += ["".join(parola)] if parola else []
            parole += [c] if c in _FINE_COMANDO else []
            parola, i = [], i + 1
        else:
            parola.append(c)
            i += 1
    return parole + ["".join(parola)] if parola else parole


def _testi_riletti(testo):
    """G85 punti 8 e 9: i testi che un programma di dentro può rileggere come comandi: ogni parola che, tolto un giro
    di virgolette, ha uno spazio e nomina git o gh, e quello che segue `eval` e `watch`, rimesso insieme.
    G96 punto 5.2: anche un testo con uno spazio e un pezzo che si apre (`$`, apici rovesciati): il nome del
    programma può arrivare da lì (`export G=git; bash -c '$G -C $X …'`)."""
    parole = _un_giro_di_virgolette(testo)
    testi = [p for p in parole if re.search(r"\s", p) and (_GIT_O_GH.search(re.sub(r"[\"'\\]", "", p))
                                                          or re.search(r"[$`]", p))]
    for i, parola in enumerate(parole):
        if os.path.basename(parola).lower() in _RILEGGONO:
            fine = next((j for j in range(i + 1, len(parole)) if parole[j] in _FINE_COMANDO), len(parole))
            testi.append(" ".join(parole[i + 1:fine]))
    return [t for t in dict.fromkeys(testi) if t != testo]


def _tutti_i_riletti(testo):
    """G85 punti 8 e 9: i testi riletti, un giro di virgolette alla volta, fino a `_PROFONDITA_TESTI` giri. Se sono
    più di `_LUNGHEZZA` caratteri in tutto, o c'è ancora un giro dopo l'ultimo, ritorna None: nel dubbio fermo."""
    trovati, giro = [], [testo]
    for _ in range(_PROFONDITA_TESTI):
        giro = [t for t in dict.fromkeys(t for g in giro for t in _testi_riletti(g)) if t not in trovati]
        trovati += giro
        if sum(map(len, trovati)) > _LUNGHEZZA:
            return None
    return None if any(_testi_riletti(g) for g in giro) else trovati


def _spezza_a_richiesta(comando):
    """G85: il comando ha git o gh e chiede alla shell di spezzare le variabili anche dove di solito non lo fa:
    zsh con `$=X`, `${=X}` (anche fra virgolette), `setopt shwordsplit`, `set -y`, `emulate sh`."""
    pulito = re.sub(r"[\"'\\]", "", comando)
    if not _GIT_O_GH.search(pulito):
        return False
    return bool(re.search(r"\$\{?=", comando) or _SPEZZA_TUTTO.search(pulito.lower().replace("_", "")))


def _gh_crea_scorciatoia(argomenti):
    """G86: `gh alias set …` (anche `--shell`) o `gh alias import …`: crea o importa una scorciatoia di gh. Le
    opzioni prima del nome si saltano, come in `_sotto_gh_ricomposto`."""
    nomi, i = [], 0
    while i < len(argomenti) and len(nomi) < 2:
        parola = argomenti[i]
        if parola.startswith("-"):
            i += 2 if parola in _GH_CON_VALORE else 1
            continue
        nomi.append(parola)
        i += 1
    return nomi in (["alias", "set"], ["alias", "import"])


# G80f: le opzioni di `git merge` e `git pull` che vogliono un valore staccato (`-m testo`, anche `-qm testo`). Dopo la prima
# lettera che prende un valore, il resto della parola è già il valore (`-Xours`); `-S` e `-r` lo vogliono solo attaccato
_UNIONE_CON_VALORE = re.compile(r"-(?:(?![mFsXoSr])[a-zA-Z])*[mFsXo]|--(?:message|file|strategy|strategy-option|into-name|cleanup|"
                                r"upload-pack|server-option|depth|deepen|shallow-since|shallow-exclude|refmap|negotiation-tip)")


def _unisce_sul_posto(resto, ramo):
    """G80f: `git merge x` e `git pull origin x` portano un altro lavoro nel ramo dove ci si trova (sì di Titolare, 28/12/2026:
    su main si fermano). Aggiornare il ramo con la sua copia di GitHub, o annullare un'unione, resta libero."""
    if resto[0] not in ("merge", "pull"):
        return False
    nomi, salta = [], False
    for parola in resto[1:]:
        if not salta and (parola == "-" or not parola.startswith("-")):  # `-`: il ramo di prima
            nomi.append(parola)
        salta = not salta and _UNIONE_CON_VALORE.fullmatch(parola) is not None
    suoi = {ramo, "main"} if ramo == "cartella-condivisa" else {ramo}  # quel ramo segue `origin/main`
    if resto[0] == "pull":  # il primo nome è il deposito
        return bool(nomi) and (nomi[0] != "origin" or not {nome.removeprefix("refs/heads/") for nome in nomi[1:]} <= suoi)
    suoi = {"@{u}", "@{upstream}", *(f"{dove}{suo}" for suo in suoi for dove in ("origin/", "refs/remotes/origin/"))}
    return "--continue" in resto or not suoi.issuperset(nomi)


# ---------------------------------------------------------------------------------------------------------------
# G102: gli altri modi di cambiare a mano un ramo principale sul computer (scelta di Titolare). Vale la regola delle unioni:
# aggiornarlo con la sua copia di GitHub, o annullare un lavoro a metà, resta libero.
# ---------------------------------------------------------------------------------------------------------------
_RISCRIVONO = {"cherry-pick", "revert", "am", "subtree", "filter-branch", "filter-repo", "history", "replay", "citool", "quiltimport"}
_ANNULLANO = {"--abort", "--quit", "--show-current-patch"}
_SENZA_EFFETTO = {"-q", "--quiet", "-v", "--verbose", "--stat", "--no-stat", "-n", "--autostash", "--no-autostash"}  # di `git rebase`
_REBASE_CON_VALORE = {"--onto", "-X", "-s", "-x", "--exec", "--strategy", "--strategy-option", "--empty", "--whitespace"}
_PRENDE_CON_VALORE = {"-j", "--jobs", "--depth", "--deepen", "--shallow-since", "--shallow-exclude", "-o", "--server-option", "--upload-pack",
                      "--negotiation-tip", "--filter", "-X", "-s", "--strategy", "--strategy-option"}
_RAMO_CON_VALORE = {"-u", "--set-upstream-to", "--sort", "--format"}
_TAG_CON_VALORE = {"-m", "-F", "-u", "--message", "--file", "--local-user", "--cleanup", "--trailer", "--sort", "--format"}
_NON_E_UN_RAMO = re.compile(r"\..*|.*/\..*|.*/")  # `.`, `./a.md`, `docs/`: git non accetta un ramo con quel nome
_ELENCA_I_RAMI = re.compile(r"-[abce-km-tv-zA-CE-Z]*[ldDu].*|--(?:(?:no-)?(?:con|mer)|p|l|d|set|uns|ed|sh).*")


def _copie_di(ramo):
    """I modi di scrivere la copia di GitHub di un ramo principale. `cartella-condivisa` segue `origin/main`."""
    suoi = {ramo, "main"} if ramo == "cartella-condivisa" else {ramo}
    return {f"{dove}{suo}" for suo in suoi for dove in ("origin/", "refs/remotes/origin/")}


def _senza_valori(argomenti, con_valore):
    """Le parole, senza il valore staccato di un'opzione (`-m testo`, anche `-am testo`, `--mess testo`). Il vecchio `--set-upstream` di
    `git branch` è un'opzione intera, senza valore."""
    lettere = "".join(opzione[1] for opzione in con_valore if len(opzione) == 2)
    restano, salta = [], False
    for parola in argomenti:
        if not salta:
            restano.append(parola)
        accorciata = len(parola) > 3 and parola.startswith("--") and parola != "--set-upstream" and any(opzione.startswith(parola) for opzione in con_valore)
        salta = not salta and (parola in con_valore or accorciata or re.fullmatch(f"-(?:(?![{lettere}])[a-zA-Z])*[{lettere}]", parola) is not None)
    return restano


def _nomi_senza_valori(argomenti, con_valore):
    """Le parole che non sono opzioni né il valore staccato di un'opzione. `-` è il ramo di prima."""
    return [parola for parola in _senza_valori(argomenti, con_valore) if parola == "-" or not parola.startswith("-")]


def _un_principale(nome):
    """Il ramo principale che si chiama così (`main`, `heads/main`, `refs/heads/Main`), o None."""
    corto = re.sub(r"^(?:refs/)?heads/", "", nome.lower())
    return corto if corto in PROTETTI else None


def _finge_una_copia(nome):
    """Un ramo o un'etichetta che si chiama come la copia di GitHub di un ramo principale: git prenderebbe quello al suo posto."""
    corto = re.sub(r"^(?:refs/)?(?:heads|tags)/", "", nome.lower())
    return re.sub(r"^(?:refs/)?(?:remotes/)?origin/", "", corto) in PROTETTI and "origin/" in corto


def _riscrive_sul_posto(resto, ramo):
    """Stando su un ramo principale: un comando che lo riscrive, lo sposta o ci mette un lavoro di altri."""
    sotto, *argomenti = resto
    if sotto in _RISCRIVONO:
        ordine = _nomi_senza_valori(argomenti, {"-P", "--prefix", "-m", "--message", "-b", "--branch"})[:1]
        solo_divide = sotto == "subtree" and ordine == ["split"] and not any(parola.startswith("--rej") for parola in argomenti)
        return not solo_divide and not (argomenti and _ANNULLANO.issuperset(argomenti))
    if sotto == "rebase":
        nomi = _nomi_senza_valori(argomenti, _REBASE_CON_VALORE)
        nomi = [nome for nome in nomi if not _NON_SI_LEGGE.match(nome)]  # `$X` può non essere niente
        return len(nomi) < 2 and not _aggiorna_con_rebase(argomenti, ramo)  # con due nomi lavora sul secondo: `_cambia_da_fuori`
    return sotto == "reset" and _sposta_con_reset(argomenti, ramo)


def _aggiorna_con_rebase(argomenti, ramo):
    """`git rebase`, `git rebase origin/main`: come `git pull --rebase`. O solo annulla."""
    return _ANNULLANO.issuperset(argomenti) or _SENZA_EFFETTO.union(_copie_di(ramo), {"@{u}", "@{upstream}", ramo}).issuperset(argomenti)


def _sposta_con_reset(argomenti, ramo):
    """`git reset ai/y` porta il ramo in un altro punto. Con dei file (`git reset HEAD a.md`, `git reset -- a.md`) no. Un nome solo può
    essere un file o un ramo: nel dubbio è un ramo."""
    taglio = argomenti.index("--") if "--" in argomenti else len(argomenti)
    nomi = [parola for parola in argomenti[:taglio] if not parola.startswith("-")]
    file = [parola for parola in (*nomi[1:], *argomenti[taglio + 1:]) if not _NON_SI_LEGGE.match(parola)]  # `$X` può non essere niente
    restano = {"HEAD", "@", "@{u}", "@{upstream}", *_copie_di(ramo)}
    return not file and any(nome not in restano and not _NON_E_UN_RAMO.fullmatch(nome) for nome in nomi)


def _cambia_da_fuori(resto, ramo):
    """Un comando che nomina un ramo principale e lo cambia, o fa credere a git che un altro ramo sia la sua copia."""
    sotto, *argomenti = resto
    giudica = _DA_FUORI.get(sotto)
    return giudica is not None and giudica(argomenti, ramo or "")


def _rebase_da_fuori(argomenti, _ramo):
    """`git rebase x main` lavora su main, da dovunque parta. Con `--root` non c'è il primo nome."""
    nomi = _nomi_senza_valori(argomenti, _REBASE_CON_VALORE)
    return any(_un_principale(nome) and not _aggiorna_con_rebase(argomenti, nome) for nome in nomi[not any(parola.startswith("--ro") for parola in argomenti):])


def _prende_da_fuori(argomenti, ramo):
    """`git fetch . ai/y:main`, `git pull origin ai/y:main`, `git fetch origin ai/y:refs/remotes/origin/main`."""
    if any(parola.startswith("--std") for parola in argomenti):
        return True
    deposito, *coppie = _nomi_senza_valori(argomenti, _PRENDE_CON_VALORE | {"--refmap"}) or [""]
    coppie += [prossima for parola, prossima in zip(argomenti, argomenti[1:]) if parola.startswith("--refm") and "=" not in parola]
    coppie += [parola.partition("=")[2] for parola in argomenti if parola.startswith("--refm") and "=" in parola]
    if ramo in PROTETTI and any(parola.startswith("--set-u") for parola in argomenti):  # dopo, `git pull` prende da lì
        suoi = {copia.removeprefix("origin/") for copia in _copie_di(ramo)}
        if deposito != "origin" or not suoi.issuperset(coppia.removeprefix("refs/heads/") for coppia in coppie):
            return True
    return any(":" in coppia and _scrive_un_principale(deposito, *coppia.removeprefix("+").split(":", 1)) for coppia in coppie)


def _scrive_un_principale(deposito, da, verso):
    """La coppia `da:verso` cambia un ramo principale, o la sua copia, con qualcosa che non è lui."""
    if _finge_una_copia(verso) and not re.match(r"(?:refs/)?remotes/", verso.lower()):
        return True
    intero = verso.lower() if verso.startswith("refs/") else f"refs/{verso.lower()}" if re.match(r"(?:heads|remotes)/", verso) else f"refs/heads/{verso.lower()}"
    for ramo in PROTETTI:
        if not any(fnmatch.fnmatchcase(f"{dove}{ramo}", intero) for dove in ("refs/heads/", "refs/remotes/origin/")):
            continue
        nudo = re.sub(r"^refs/(?:heads|remotes/origin)/", "", intero)
        suoi = {nudo, "main"} if nudo == "cartella-condivisa" else {nudo}
        if not ((deposito == "origin" and da.removeprefix("refs/heads/") in suoi) or (deposito == "." and da in _copie_di(ramo))):
            return True
    return False


def _rami_da_fuori(argomenti, ramo):
    """`git branch -u origin/ai/y` (dopo, `git pull` prende da lì) e `git branch origin/main ai/y`."""
    nomi, libere = _nomi_senza_valori(argomenti, _RAMO_CON_VALORE), _senza_valori(argomenti, _RAMO_CON_VALORE)
    copie = []
    for parola, prossima in zip(argomenti, (*argomenti[1:], "")):
        segue = re.fullmatch(r"-[a-zA-Z]*u(.*)|--set-u[a-z-]*(?:=(.*))?", parola)
        if segue:
            copie.append(segue[1] or segue[2] or prossima)
    di = _un_principale((nomi or [ramo])[0])
    if copie and di is not None and not _copie_di(di).issuperset(copie):
        return True
    return not any(map(_ELENCA_I_RAMI.fullmatch, libere)) and any(map(_finge_una_copia, (*nomi[:1], *_rami_scritti(argomenti))))


def _etichetta_da_fuori(argomenti, _ramo):
    """`git tag origin/main ai/y`."""
    elenca = any(re.fullmatch(r"-[ldv].*|--(?:(?:no-)?(?:con|mer)|p|li|d|v).*", parola) for parola in _senza_valori(argomenti, _TAG_CON_VALORE))
    return not elenca and any(map(_finge_una_copia, _nomi_senza_valori(argomenti, _TAG_CON_VALORE)[:1]))


def _nome_da_fuori(argomenti, _ramo):
    """`git update-ref refs/tags/origin/main ai/y`, e lo stesso con `symbolic-ref`."""
    return any(map(_finge_una_copia, _nomi_senza_valori(argomenti, {"-m"})[:1]))


def _crea_da_fuori(argomenti, _ramo):
    """`git checkout -b origin/main`, `git switch -c origin/main`."""
    return any(map(_finge_una_copia, _ramo_creato(argomenti)))


def _cartella_da_fuori(argomenti, _ramo):
    """`git worktree add -B main ../wt ai/y` fa ricominciare main da un'altra parte."""
    da = "".join(_nomi_senza_valori(argomenti, {"-b", "-B", "--reason"})[2:3])  # dopo `add` e la cartella
    for parola, prossima in zip(argomenti, (*argomenti[1:], "")):
        crea = re.fullmatch(r"-[a-zA-Z]*([bB])(.*)", parola)
        nome = (crea[2] or prossima) if crea else ""
        if _finge_una_copia(nome) or (crea and crea[1] == "B" and _un_principale(nome) and da not in _copie_di(_un_principale(nome))):
            return True
    return False


def _invia_e_segue(argomenti, ramo):
    """`git push -u origin HEAD:ai/y` stando su main: l'invio è permesso, ma dopo main segue `ai/y`."""
    coppie = [parola.removeprefix("+").split(":", 1) for parola in argomenti if ":" in parola and not parola.startswith("-")]
    if any(_finge_una_copia(verso) for _, verso in coppie):
        return True
    segue = any(re.fullmatch(r"-[a-tv-zA-Z]*u[a-zA-Z]*|--set-u.*", parola) for parola in argomenti)
    return segue and any(_un_principale(ramo if da in ("HEAD", "@") else da) and not _un_principale(verso) for da, verso in coppie)


def _storia_da_fuori(argomenti, _ramo):
    """`git filter-branch`, `git filter-repo`: tutti i rami insieme, o un ramo principale per nome."""
    return any(parola in ("--all", "--branches") or _un_principale(parola) for parola in argomenti)


def _divide_da_fuori(argomenti, _ramo):
    """`git subtree split -b main`."""
    return any(_un_principale(re.sub(r"^(?:-b|--branch=)", "", parola)) for parola in argomenti)


_DA_FUORI = {"rebase": _rebase_da_fuori, "fetch": _prende_da_fuori, "pull": _prende_da_fuori, "branch": _rami_da_fuori, "tag": _etichetta_da_fuori,
             "checkout": _crea_da_fuori, "switch": _crea_da_fuori, "worktree": _cartella_da_fuori, "push": _invia_e_segue,
             "filter-branch": _storia_da_fuori, "filter-repo": _storia_da_fuori, "subtree": _divide_da_fuori,
             "update-ref": _nome_da_fuori, "symbolic-ref": _nome_da_fuori}


def _gh_scarica_in_un_principale(parole):
    """`gh pr checkout 5 -b main` mette quel lavoro in main."""
    dopo = 3 if parole[:3] == ["gh", "pr", "checkout"] else 2 if parole[:2] == ["gh", "co"] else 0  # `gh co`: la scorciatoia di serie
    scelti = _valori_delle_opzioni(parole[dopo:] if dopo else [], ("--branch",), "b", "")
    return any(_un_principale(nome) or _finge_una_copia(nome) for nome in scelti)


def _ramo_detto_a_git(argomenti, ramo, ramo_di):
    """Il ramo dove lavora git con le sue opzioni: `git -C cartella …`. G101: ogni `-C` parte da quello prima, e vale anche
    `--git-dir`."""
    sopra, i, depositi = "", 0, []
    while i < len(argomenti) and argomenti[i].startswith("-"):
        nome, _, valore = argomenti[i].partition("=")
        valore = valore or "".join(argomenti[i + 1:i + 2])
        if argomenti[i] == "-C" and i + 1 < len(argomenti):
            sopra = os.path.join(sopra, valore)
            ramo = _piu_delicato(map(ramo_di, dict.fromkeys((valore, sopra))))
        elif nome == "--git-dir":
            depositi.append(valore)  # git lo cerca dopo aver seguito tutti i `-C`, anche quelli scritti dopo
        i += 2 if argomenti[i] in _GIT_CON_VALORE else 1
    return _piu_delicato((ramo, *(ramo_di(os.path.join(sopra, deposito)) for deposito in depositi)))


# ---------------------------------------------------------------------------------------------------------------
# G105: un comando è fatto di passi, e un passo può cambiare il ramo dove lavorano quelli dopo. Il ramo che dà git è quello di
# prima che il comando parta: qui si ricorda dove il comando può essersi spostato, e i passi dopo si giudicano anche lì. Un ramo
# che non si legge vale come uno principale. È una lettura in più: può solo fermare.
# ---------------------------------------------------------------------------------------------------------------
_NON_SI_LEGGE = re.compile(r"[$`*?\[{\0-\3]")
_CREA_UN_RAMO = re.compile(r"-[a-zA-Z]*[bBcC](.*)", re.S)
_CREA_PER_ESTESO = ("--orphan", "--create", "--force-create")
_GIT_NOTI = frozenset("""add am apply archive bisect blame branch bundle cat-file check-ignore checkout checkout-index cherry cherry-pick clean clone
    commit commit-graph commit-tree config count-objects describe diff diff-files diff-index diff-tree difftool fast-export fast-import
    fetch for-each-ref format-patch fsck gc grep hash-object help init lfs log ls-files ls-remote ls-tree maintenance merge merge-base
    merge-file merge-tree mv name-rev notes pack-refs prune pull push range-diff read-tree rebase reflog remote repack replace rerere
    reset restore rev-list rev-parse revert rm send-pack shortlog show show-branch show-ref sparse-checkout stash status stripspace
    submodule subtree switch symbolic-ref tag update-index update-ref var verify-commit verify-tag version whatchanged worktree
    write-tree""".split())
_RAMO_IGNOTO = "?"  # il ramo dove si arriva non si sa


@functools.lru_cache(maxsize=1024)
def _forse_principale(nome):
    """G105: il ramo principale che questo nome può essere, `?` se non si legge per intero, None se è un altro."""
    oscuro = _NON_SI_LEGGE.search(nome)
    inizio = (nome[:oscuro.start()] if oscuro else nome).lower()
    corto = re.sub(r"^(?:refs/)?heads/", "", inizio)
    if not oscuro:
        return corto if corto in (*_PRINCIPALI, *PROTETTI) else _RAMO_IGNOTO if re.fullmatch(r"-|@\{-\d+\}", nome) else None
    if nome.startswith("@{-"):
        return _RAMO_IGNOTO
    return _RAMO_IGNOTO if any(ramo.startswith(corto) for ramo in (*_PRINCIPALI, *PROTETTI, "refs/heads/", "heads/")) else None


def _primo_principale(nomi):
    return next(filter(None, map(_forse_principale, nomi)), None)


def _nome_del_ramo_creato(parola, prossima):
    """G105: il nome che `-b nome`, `-Bnome`, `--create=nome`, … danno al ramo nuovo (`$` se manca); None se non è una di quelle."""
    if not parola.startswith("--"):
        corto = _CREA_UN_RAMO.fullmatch(parola)
        return (corto[1] or prossima) if corto else None
    lungo, uguale, valore = parola.partition("=")
    if len(lungo) > 3 and any(intera.startswith(lungo) for intera in _CREA_PER_ESTESO):
        return valore if uguale else prossima
    return None


def _ramo_creato(argomenti):
    """G105: i nomi dei rami che `git checkout` o `git switch` creano; nessuno se passano su uno che c'è."""
    nomi = map(_nome_del_ramo_creato, argomenti, (*argomenti[1:], "$"))
    return [nome for nome in nomi if nome is not None]


def _arriva_con_checkout(sotto, argomenti):
    """G105: il ramo principale dove possono portare `git checkout …` e `git switch …`."""
    taglio = argomenti.index("--") if "--" in argomenti else len(argomenti)
    davanti = argomenti[:taglio]
    creati = _ramo_creato(davanti)
    if creati:
        return _primo_principale(creati)
    if argomenti[taglio + 1:] or "--detach" in davanti or "-d" in davanti:  # dei file, o nessun ramo
        return None
    nomi = [parola for parola in davanti if parola == "-" or not parola.startswith("-")]
    if sotto == "checkout" and sum(not _NON_SI_LEGGE.search(nome) for nome in nomi) > 1 and not any(p.startswith("--conf") for p in davanti):
        return None  # `git checkout main a.md`: dei file presi da lì
    if any(parola.startswith("--track") or (_corta(parola) and "t" in parola) for parola in davanti):
        nomi += [re.sub(r"^(?:refs/)?(?:remotes/)?[^/]+/", "", nome) for nome in nomi]
    return _primo_principale(nomi) if nomi else _RAMO_IGNOTO  # senza nomi: può darlo un altro programma (`xargs git checkout`)


def _arriva_con_rebase(argomenti):
    """G105: `git rebase base ramo` passa prima su quel ramo."""
    nomi, salta = [], False
    for parola in argomenti:
        if not salta and not parola.startswith("-"):
            nomi.append(parola)
        salta = not salta and parola in ("--onto", "-X", "-s", "-x", "--exec", "--strategy", "--strategy-option")
    return _forse_principale(nomi[1]) if len(nomi) > 1 else None


def _rifa_un_principale(parole):
    """G105: `git checkout -B main`, `git switch -C main`: come `git branch -f main`, il ramo ricomincia da qui. Farlo ricominciare dalla
    sua copia di GitHub (`git checkout -B main origin/main`) resta libero."""
    sotto, *argomenti = _opzioni_e_resto_di_git(parole[1:]) or [""]
    lettera = {"checkout": "B", "switch": "C"}.get(sotto.lower())
    da_capo = lettera and any((_corta(parola) and lettera in parola) or _inizio_di(parola, "--force-create", "--force-c") for parola in argomenti)
    nomi = {ramo for ramo in map(_forse_principale, _ramo_creato(argomenti) if da_capo else ()) if ramo not in (None, _RAMO_IGNOTO)}
    return any(argomenti[-1] not in (f"origin/{ramo}", f"refs/remotes/origin/{ramo}") for ramo in nomi)


def _dopo_un_ordine(argomenti, ordine):
    """G105: `git stash branch nome`, `git bisect reset nome`."""
    nomi = [parola for parola in argomenti if not parola.startswith("-")]
    return _primo_principale(nomi[1:2]) if nomi[:1] == [ordine] else None


def _arriva_con_branch(argomenti):
    """G105: `git branch -M nome`: il ramo di adesso prende quel nome."""
    sposta = any(_inizio_di(parola, "--move", "--mo") or (_corta(parola) and "m" in parola.lower()) for parola in argomenti)
    return _primo_principale([parola for parola in argomenti if not parola.startswith("-")][-1:]) if sposta else None


def _arriva_con_symbolic_ref(argomenti):
    """G105: `git symbolic-ref HEAD nome`."""
    return _primo_principale([parola for parola in argomenti if not parola.startswith("-")][1:2])


def _arriva_con_init(argomenti):
    """G105: `git init --separate-git-dir x`: il deposito di qui diventa un altro."""
    return _RAMO_IGNOTO if any(parola.startswith("--sep") for parola in argomenti) else None


_CHI_SPOSTA = {"checkout": functools.partial(_arriva_con_checkout, "checkout"), "switch": functools.partial(_arriva_con_checkout, "switch"),
               "rebase": _arriva_con_rebase, "symbolic-ref": _arriva_con_symbolic_ref, "branch": _arriva_con_branch,
               "stash": functools.partial(_dopo_un_ordine, ordine="branch"), "bisect": functools.partial(_dopo_un_ordine, ordine="reset"),
               "init": _arriva_con_init}


def _dove_porta(parole):
    """G105: il ramo principale dove questo comando può portare chi viene dopo, `?` se non si sa, None se non sposta."""
    if parole[0] == "gh":
        if parole[1:3] != ["pr", "checkout"]:
            return None
        scelti = _valori_delle_opzioni(parole[3:], ("--branch",), "b", "")
        return _primo_principale(scelti) if scelti else _RAMO_IGNOTO
    sotto, *argomenti = _opzioni_e_resto_di_git(parole[1:]) or [""]
    sotto = sotto.lower()
    if sotto in _CHI_SPOSTA:
        return _CHI_SPOSTA[sotto](argomenti)
    # una scorciatoia: `git co main`
    return _primo_principale(parola for parola in argomenti if not parola.startswith("-")) if sotto and sotto not in _GIT_NOTI else None


# quello che si può fare prima di quando è scritto, o più volte: lì l'ordine delle parole non dice niente
_FUORI_ORDINE = re.compile(r"(?<![\w./-])(?:for|while|until|select|repeat|foreach|function|trap|alias|coproc)(?![\w./-])|\(\s*\)|\$\(|`|[<>]\(|"
                           r"(?<![&<>])&(?![&>])")


_DIPENDONO_DAL_RAMO = {"commit", "merge", "pull", "push", "branch", "rebase", "reset", "fetch", *_RISCRIVONO}


class _Passi:
    """G105: dove può essere arrivato il comando mentre lo si legge, un passo dopo l'altro."""

    def __init__(self):
        self.comando, self.dove, self.fuori_ordine = "", None, False
        self.senza_ordine = self.semplice = self.deposito = None
        self.in_tutto = (set(), [])
        self.da_capo()

    def comincia(self, comando, dove):
        """Un comando nuovo."""
        self.comando, self.dove = comando, dove
        self.fuori_ordine = _FUORI_ORDINE.search(re.sub(r"[\"'\\]", "", comando)) is not None
        self.senza_ordine = self.semplice = self.deposito = None  # si calcolano solo quando servono
        self.in_tutto = (set(_rami_in_un_elenco(comando)), [])  # i rami e i salvataggi trovati in tutte le letture
        self.da_capo()

    def da_capo(self):
        """Una lettura nuova dello stesso comando."""
        self.rami, self.salvati = set(), []

    def giudica(self, parole):
        """Il fermo di un comando semplice di git o gh dopo i passi già letti, o None."""
        sotto = "".join(_opzioni_e_resto_di_git(parole[1:])[:1]).lower() if parole[0] == "git" else ""
        if sotto in _CHI_SPOSTA and _rifa_un_principale(parole):
            return ("blocca", MOTIVO_BASE)
        porta = None if sotto in _DIPENDONO_DAL_RAMO.difference(_CHI_SPOSTA) else _dove_porta(parole)
        if porta:
            self.rami.add(porta)
            self.in_tutto[0].add(porta)
            return self._fermo(self.salvati, {porta}) if self.fuori_ordine else None
        if sotto and sotto not in _DIPENDONO_DAL_RAMO:  # gli altri comandi di git si giudicano uguale su ogni ramo
            return None
        if self.senza_ordine is not False and not self.salvati and _segmento.__wrapped__(parole, "main", None):  # ne basta uno
            self._ricorda(parole)
        return self._fermo([parole], self.rami) or self._su_un_altro_deposito(parole)

    def _ricorda(self, parole):
        """Un salvataggio che può venire dopo un passo scritto più avanti."""
        if self.senza_ordine is None:
            self.senza_ordine = self.fuori_ordine or _ha_esecutore(self.comando)
        if self.senza_ordine:
            self.salvati.append(parole)
            self.in_tutto[1].append(parole)

    def alla_fine(self):
        """Il passo letto in un modo e il salvataggio in un altro: conta solo dove l'ordine non si sa."""
        rami, salvati = self.in_tutto
        return self._fermo(salvati, rami) if rami else None

    def _fermo(self, comandi, rami):
        rami = {"main" if ramo == _RAMO_IGNOTO else ramo for ramo in rami}
        if not any(_segmento.__wrapped__(parole, ramo, None) for ramo in rami for parole in comandi):
            return None
        if self.semplice is None:
            self.semplice = _passi_sicuri(self.comando, self.dove)
        return None if self.semplice else ("blocca", MOTIVO_PASSI)

    def _su_un_altro_deposito(self, parole):
        if self.deposito is False or not _segmento.__wrapped__(parole, "main", None):
            return None
        if self.deposito is None:
            self.deposito = _cambia_il_deposito(self.comando, self.dove)
        return ("blocca", MOTIVO_PASSI) if self.deposito else None


def _rami_in_un_elenco(comando):
    """G105: `['git', 'checkout', 'main']` in un codice: i rami principali dove porta."""
    if not re.search(r"git[\"']\s*,", comando):
        return
    pulito = re.sub(r"[\"'\\()\[\]{},]", " ", _FRA_DUE_PAROLE.sub(" ", comando))
    for dopo in dict.fromkeys(re.findall(r"\bgit\b(?=([^;|&\n]{0,200}))", pulito)):
        parole = ["git", *dopo.split()]
        porta = _dove_porta(parole) if len(parole) > 1 else None
        if porta:
            yield porta


_PASSI = _Passi()


def _con_i_passi(giudica):
    """G105: il giudizio di un comando semplice, e poi quello dello stesso comando dopo i passi che lo precedono."""
    @functools.wraps(giudica)
    def insieme(parole, ramo, ramo_di):
        return giudica(parole, ramo, ramo_di) or _dopo_i_passi(parole)

    return insieme


def _dopo_i_passi(parole):
    """G105: il giudizio di un comando semplice sul ramo dove può averlo portato quello che viene prima."""
    lette = _gh_come_lo_legge(parole) if parole and parole[0] != "git" else parole
    return _PASSI.giudica(lette) if len(lette or ()) > 1 and lette[0] in ("git", "gh") else None


# G105: i comandi che, stando su un ramo principale, non lo cambiano e non ne lanciano altri
_INNOCUI = {"echo", "printf", "ls", "cat", "head", "tail", "wc", "grep", "pwd", "true", ":", "sleep", "date", "test", "[", "sort", "uniq", "cut", "tr", "diff"}
_NEI_PASSI = re.compile(r"\b(?:checkout|switch|symbolic-ref|rebase|bisect|branch|co|sw)\b", re.I)
_APRONO_O_CHIUDONO = {**dict.fromkeys(("if", "for", "while", "until", "case", "select", "repeat", "foreach", "{"), 1),
                      **dict.fromkeys(("fi", "done", "esac", "end", "}"), -1)}
_CAMBIANO_LE_REGOLE = {"trap", "alias", "coproc", "function", "source", ".", "eval", "exec", "enable", "setopt", "shopt", "unset"}


def _passi_sicuri(comando, dove):
    """G105: vero se il comando è fatto di passi semplici, tutti leggibili, e quando salva non è mai su un ramo principale:
    `git checkout main && git pull && git checkout -b ai/x && git commit`. In ogni altro caso falso."""
    incollato = _righe_incollate(comando)
    try:
        return all(_PassiSemplici(_senza_commenti(testo, certi), dove).sicuri() for certi in (True, False) for testo in _senza_testi_incorporati(incollato))
    except (ValueError, RecursionError, _TroppoLungo):
        return False


_COMINCIA_UN_TESTO = re.compile(r"cat ?<<-?(['\"]?)(\w+)\1")


def _e_solo_un_testo(interno):
    """G105: `git commit -m "$(cat <<'EOF' … EOF)"`: un messaggio, che nessuno lancia."""
    prima, *righe = interno.strip().split("\n")
    comincia = _COMINCIA_UN_TESTO.fullmatch(prima.strip())
    dove = [i for i, riga in enumerate(righe) if riga.strip() == comincia[2]] if comincia else []
    return dove == [len(righe) - 1] and (comincia[1] != "" or not re.search(r"[$`]", interno))


class _PassiSemplici:
    """G105: segue i passi di un comando semplice. `sul_principale`: vero, falso, o `"catena"`: si è tornati su un ramo di lavoro,
    ma vale solo finché i comandi dopo sono uniti con `&&`."""

    def __init__(self, testo, dove):
        self.testo, self.dentro = _annidati(testo)
        self.nominate = Counter(re.findall(r"(?<![\w$])\w+", self.testo.replace("${", "$")))  # quante volte un nome è scritto senza `$`
        self.segmenti, self.dove = _segmenti(self.testo), dove or {}
        self.valori, self.sul_principale, self.aperti, self.si_ferma = {}, False, 0, False
        self.insieme = []  # i comandi uniti da `|`: partono tutti nello stesso momento
        self.toccati = set()  # i rami nominati da chi può cancellarli o rinominarli
        self.spostamenti, self.uniti = 0, True  # quante volte ha cambiato ramo, e se da allora è una fila sola di `&&`

    def sicuri(self):
        dentro = [interno for interno in self.dentro if not _e_solo_un_testo(interno)]
        if any(_NEI_PASSI.search(interno) or _ha_esecutore(interno) for interno in dentro) or "()" in self.testo.replace(" ", ""):
            return False
        return all(self._un_passo(segmento) for segmento in self.segmenti)

    def _un_passo(self, segmento):
        """Falso se da qui in poi non si è più sicuri."""
        segno = segmento["segno"].strip("\n")
        parole = [re.sub(r"\$(?:(\w+)|\{(\w+)\})", lambda m: self.valori.get(m[1] or m[2], m[0]), parola) for parola in segmento["parole"]]
        self.aperti += segno.count("(") - segno.count(")") + sum(_APRONO_O_CHIUDONO.get(parola, 0) for parola in parole[:1])
        if re.search(r"(?<!&)&(?!&)", segmento["poi"]) or (parole and self._non_si_segue(parole, segmento)):
            return False
        if not parole:
            return not segmento["scritture"] and not self._un_gruppo_nella_fila(segno, segmento["poi"])
        poi = segmento["poi"].strip("\n")
        self._segui_la_catena(segno, parole, poi)
        di_sicuro = segno in ("", ";") and poi in ("", ";", "&&")  # parte sempre, e nella shell di qui
        if self.sul_principale is True and _SEGNAPOSTO_TROVA.search(" ".join((*parole, *segmento["scritture"]))):
            return False
        if self._mentre_un_altro_lavora(segno, parole):
            return False
        if parole[0] == "set":
            self.si_ferma = parole[1:] in (["-e"], ["-eu"], ["-euo", "pipefail"]) and not self.aperti and di_sicuro
            return self.si_ferma
        if self._assegna(parole, di_sicuro):
            return True
        return self._di_git(parole, segmento, segno) if parole[0] in ("git", "gh") else self._di_un_altro(parole)

    @staticmethod
    def _un_gruppo_nella_fila(segno, poi):
        """G102: un gruppo fra parentesi unito da `|` ad altri comandi: partono insieme, e non si segue."""
        return ("(" in poi and "|" in segno) or (")" in segno and poi in ("|", "|&"))

    def _mentre_un_altro_lavora(self, segno, parole):
        """`git switch main | git pull`: non si sa chi arriva prima. Con `| tail -1` non cambia niente."""
        self.insieme = [*(self.insieme if segno in ("|", "|&") else ()), *(["".join(parole[1:2])] if parole[0] not in _INNOCUI else ())]
        return len(self.insieme) > 1 and not {"checkout", "switch"}.isdisjoint(self.insieme)

    def _non_si_segue(self, parole, segmento):
        """Un comando che ne lancia altri, o che cambia le regole della shell."""
        legge = segmento["ingressi"] or segmento["testo_incorporato"] or segmento["da_pipe"] or segmento["letti"]
        return parole[0] in _CAMBIANO_LE_REGOLE or _DINAMICO.search(parole[0]) is not None or (_e_esecutore(parole[0]) and bool(legge))

    def _di_un_altro(self, parole):
        """Un programma che non è git: sul ramo principale va bene solo se non può salvare niente."""
        if _NEI_PASSI.search(" ".join(parole)) and parole[0] not in _INNOCUI:
            return False
        return self.sul_principale is not True or parole[0] in (*_INNOCUI, "exit", "return")

    def _segui_la_catena(self, segno, parole, poi):
        if segno != "&&":
            self.uniti = False
        if self.sul_principale != "catena" or segno in ("&&", "|", "|&"):
            return
        # `git checkout ai/x || exit 1`: se si va avanti, il cambio è riuscito
        self.sul_principale = segno != "||" or parole not in (["exit"], ["exit", "1"]) or poi not in ("", ";", "&&", "||")

    def _assegna(self, parole, di_sicuro):
        """`B=ai/x` da solo: il valore si sa solo se è scritto una volta, per esteso e fuori dai blocchi."""
        if not all(map(_ASSEGNA.match, parole)):
            return False
        for parola in parole:
            nome, _, valore = parola.partition("=")
            if di_sicuro and re.fullmatch(r"[\w./-]+", valore) and self.nominate[nome] == 1 and not self.aperti and nome not in _AMBIENTE:
                self.valori[nome] = valore
        return True

    def _di_git(self, parole, segmento, segno):
        if _git_esegue(" ".join(parole)) and parole[1:2] != ["commit"]:
            return False
        if parole[0] == "git" and parole[1:2] and (parole[1] in ("checkout", "switch") or _dove_porta(parole)):
            return self._cambia_ramo(parole, segmento, segno)
        if _dove_porta(parole):
            return False
        if parole[1] in ("branch", "update-ref"):
            self.toccati.update(parola.removeprefix("refs/heads/") for parola in parole[2:])
        if parole[1].startswith("-") or (parole[1] in ("push", "fetch") and any(":" in parola or parola.startswith("-") for parola in parole[2:])):
            self.toccati.add("$")  # G102: può aver tolto un ramo, e non si sa quale
        # stando sul ramo principale: solo comandi scritti per esteso, che lì sono permessi
        fermo = self.sul_principale is True and (parole[1].startswith("-") or (parole[0] == "git" and parole[1] not in _GIT_NOTI)
                                                 or _segmento.__wrapped__(parole, "main", None))
        return not fermo

    def _un_ramo_di_lavoro(self, parole):
        """Passa di sicuro su un ramo di lavoro, e non prende un file che si chiama così (`git checkout a.md`)."""
        nomi = [parola for parola in parole[2:] if not parola.startswith("-")]
        if parole[1] == "switch" or _ramo_creato(parole[2:]):
            return True
        qui = _partenza(self.dove)
        if len(nomi) != 1 or not nomi[0].startswith("ai/") or {"--", "-p", "--patch"}.intersection(parole) or not qui:
            return False
        # un file con quel nome può nascere mentre il comando gira: conta che il ramo ci sia già, e che nessuno l'abbia toccato
        return (not os.path.exists(os.path.join(qui, nomi[0])) and nomi[0] not in self.toccati and "$" not in "".join(self.toccati)
                and comune.git(qui, "rev-parse", "--verify", "-q", f"refs/heads/{nomi[0]}") != "")

    def _cambia_ramo(self, parole, segmento, segno):
        """`git checkout …` e `git switch …`, scritti da soli e fuori dai blocchi."""
        porta = _dove_porta(parole)
        torna = parole[2:] == ["-"] and self.spostamenti == 1 and self.uniti and segno == "&&"
        if self.aperti or {"-h", "--help"}.intersection(parole) or parole[1] not in ("checkout", "switch") or (porta == _RAMO_IGNOTO and not torna):
            return False
        if not porta and not self._un_ramo_di_lavoro(parole):  # dei file, o un ramo o un salvataggio con un altro nome: `-` non si sa più dove porta
            self.spostamenti += 1
            return True
        self.uniti = self.uniti or not self.spostamenti
        self.spostamenti += 1
        if porta and not torna:
            self.sul_principale = True
            return True
        return not self.sul_principale or self._torna_a_lavorare(segmento["poi"].strip("\n"), segno)

    def _torna_a_lavorare(self, poi, segno):
        """Da un ramo principale a uno di lavoro: vale se quello che viene dopo parte solo quando il cambio è riuscito."""
        si_ferma_qui = self.si_ferma and poi in (";", "") and segno in (";", "")  # in una fila di `&&` `set -e` non sempre ferma
        self.sul_principale = False if si_ferma_qui else "catena"
        return segno not in ("||", "|", "|&") and (si_ferma_qui or poi in ("&&", "||"))


# G105: quello che dice a git su quale ramo si è, e di quale deposito è una cartella
_DEPOSITO = re.compile(r"(?:^|[\s/=\"'(:,>])\.g(?:it)?(?=[*?\[]|/?(?:[\s\"'),;}]|$)|/+(?:\.|HEAD|commondir|gitdir|worktrees|refs|packed-refs|[$`*?\[{]))", re.I)
_TESTA = re.compile(r"(?:^|[\s/=\"'>])HEAD(?=[\s\"'),;]|$)|\bref:\s*refs/|\bgitdir:")
_LEGGONO = {"cat", "ls", "head", "tail", "grep", "egrep", "fgrep", "rg", "wc", "test", "[", "[[", "stat", "file", "du", "diff", "cmp", "cd", "pushd", "git",
            "gh", "echo", "printf", "print", "less", "od", "md5sum", "sha256sum", "readlink", "realpath", "basename", "dirname", "tree"}
_SALTANO = re.compile(r"--exclude(?:-dir)?(?:=|\s+)\S+|(?:!|-not)\s+-(?:path|name)\s+\S+|-(?:path|name)\s+\S+\s+-prune")


def _pezzi_alla_buona(testo):
    """G105: i comandi semplici di un testo, tagliato a ogni segno e senza virgolette: le parole e i file scritti. Anche senza le parole
    davanti che stampano o lanciano il resto (`echo cp a b | sh`, `eval cp a b`)."""
    pezzi = [(pezzo.split(), re.findall(r">\s*(\S+)", pezzo)) for pezzo in _FINE_DI_UN_COMANDO.split(re.sub(r"[\"'\\]", "", testo))]
    dopo = [list(itertools.dropwhile(lambda p: p in _STAMPANO or p.startswith("-") or _e_esecutore(p), parole)) for parole, _ in pezzi]
    return pezzi + [(parole, []) for parole in dopo]


def _cambia_il_deposito(comando, dove):
    """G105: il comando può mettere qui un altro deposito di git, o cambiare quello che c'è: dopo, il ramo non è più quello che dà
    git adesso."""
    letture, pezzi = [_annidati(testo) for testo in _senza_testi_incorporati(_righe_incollate(comando))], []
    for testo in (testo for fuori, dentro in letture for testo in (fuori, *dentro)):
        try:
            pezzi += [(segmento["parole"], segmento["scritture"]) for segmento in _segmenti(testo)]
        except ValueError:  # un apice che non si chiude
            pezzi += _pezzi_alla_buona(testo)
    if _ha_esecutore(comando):  # un testo fra apici può essere un comando
        pezzi += _pezzi_alla_buona(comando)
    valori = dict(parola.split("=", 1) for parole, _ in pezzi for parola in parole if _ASSEGNA.match(parola))
    pezzi += [tuple([_risolvi(parola, valori, []) for parola in elenco] for elenco in pezzo) for pezzo in pezzi if valori]
    nomina = any(_DEPOSITO.search(_SALTANO.sub(" ", " ".join((*parole, *scritture)))) for parole, scritture in pezzi if parole[:1] != ["git"])
    chiesto = "rev-parse" in comando and re.search(r"--(?:absolute-)?git-", comando) is not None
    return any(_tocca_il_deposito(parole, scritture, nomina or chiesto, dove) for parole, scritture in pezzi)


def _tocca_il_deposito(parole, scritture, nomina, dove):
    """G105: un pezzo solo: scrive in un file del deposito, o copia una cartella che ne ha uno. `nomina`: il deposito è nominato da
    qualche parte nel comando, e un percorso che non si legge può essere quello."""
    if any(_DEPOSITO.search(file) or _TESTA.search(file) or (nomina and _NON_SI_LEGGE.search(file)) for file in scritture):
        return True
    if parole[:1] in (["["], ["[["], ["test"]):
        return False
    parole, _ = _senza_davanti(parole, {"variabili": {}})
    nome = os.path.basename(parole[0]).lower() if parole else ""
    fino = next((i for i, parola in enumerate(parole) if os.path.basename(parola) in ("git", "gh")), len(parole))  # `x git push origin HEAD`
    testo = _SALTANO.sub(" ", " ".join(parole[1:fino]))
    if not nome or (nome in _LEGGONO and not _NON_SI_LEGGE.search(nome)) or (nome == "find" and not re.search(r"-(?:exec|ok|delete)", testo)):
        return False
    if _DEPOSITO.search(testo) or _TESTA.search(testo) or (nomina and (nome == "xargs" or _NON_SI_LEGGE.search(testo))):
        return True
    copiano = [i for i, parola in enumerate(parole[:fino]) if os.path.basename(parola).lower() in _LA_RIEMPIONO | _LA_COPIANO | _LA_SPOSTANO][:1]
    return any(_copia_un_deposito(os.path.basename(parole[i]).lower(), _SALTANO.sub(" ", " ".join(parole[i + 1:fino])).split(), dove) for i in copiano)


def _copia_un_deposito(nome, argomenti, dove):
    """G105: `cp -r altro/. .`, `rsync -a altro/ .`: la cartella copiata ha un deposito, o non si sa, e arriva dove ce n'è uno."""
    nomi = [parola for parola in argomenti if not parola.startswith("-")]
    archivio = nome in ("tar", "bsdtar", "gtar", "cpio", "pax")
    oscuri = any(map(_NON_SI_LEGGE.search, nomi[:-1])) and (nome in _LA_SPOSTANO or any(map(_CON_TUTTO_DENTRO.match, argomenti)))
    if not archivio and nome not in _LA_RIEMPIONO and not oscuri and not _CON_I_NASCOSTI.search(" " + " ".join(argomenti)):
        return False
    return (archivio or _puo_avere_un_deposito(nomi[-1:], dove)) and _puo_avere_un_deposito(nomi if archivio else nomi[:-1], dove)


def _puo_avere_un_deposito(cartelle, dove):
    """G105: una di queste cartelle ha un deposito di git, o non si sa (non si legge, o adesso non c'è)."""
    base = _partenza(dove or {}) or "."
    for cartella in cartelle:
        intera = os.path.join(base, os.path.expanduser(cartella))
        if _NON_SI_LEGGE.search(cartella) or os.path.exists(os.path.join(intera, ".git")) or (cartella.endswith(("/", "/.")) and not os.path.isdir(intera)):
            return True
    return False


@_con_i_passi
def _segmento(parole, ramo, ramo_di):
    if "session_sync.sh" in " ".join(parole[:2]):
        return None
    if parole and _nome_ricomposto(parole[0]):  # G82: il nome del programma scritto a pezzi
        return ("blocca", MOTIVO_CHIARO)
    if parole and os.path.basename(parole[0]) == "gh" and _sotto_gh_ricomposto(parole[1:]):  # G82 bis
        return ("blocca", MOTIVO_GIT_SENZA_NOME)
    if parole and os.path.basename(parole[0]) == "gh" and _gh_crea_scorciatoia(parole[1:]):  # G86
        return ("blocca", MOTIVO_SCORCIATOIA)
    if _variabili_config(parole):
        return ("blocca", MOTIVO_TUTTI)
    if _pr_da_protetto(parole, _ramo_certo(ramo)):
        return ("blocca", MOTIVO_PR)
    if _gh_unisce(parole) or _gh_scarica_in_un_principale(parole):
        return ("blocca", MOTIVO_MAIN)
    if _espone_il_progetto(parole):  # G77
        return ("blocca", MOTIVO_PUBBLICO)
    motivo_api = _gh_api_protetto(parole) or _gh_repo(parole) or _github_senza_gh(parole)
    if motivo_api:
        return ("blocca", motivo_api)
    if not parole or parole[0] != "git":
        lette = _gh_come_lo_legge(parole)  # K99a: un comando di gh si giudica anche come lo legge gh
        return _segmento(lette, ramo, ramo_di) if lette != parole else None
    resto, valori, ricomposta = parole[1:], [], False
    ramo = _ramo_detto_a_git(resto, ramo, ramo_di) if ramo_di else ramo
    while resto and resto[0].startswith("-"):  # git -C cartella ...
        ricomposta = ricomposta or _opzione_ricomposta(resto[0], False)
        if resto[0] in _GIT_CON_VALORE:
            ricomposta = ricomposta or any(_opzione_ricomposta(v, True) for v in resto[1:2])
            valori.extend(resto[1:2])
            resto = resto[2:]
        else:
            valori.append(resto[0].removeprefix("-c"))
            resto = resto[1:]
    if not resto:
        return None
    # G82: il nome del sottocomando (o un'opzione prima, `-C {.,push}`) scritto a pezzi che la shell ricompone;
    # G82 bis: nel sottocomando anche `$` e apici inversi in mezzo alla parola (`pu$()sh`, `pu"$Z"sh`)
    if ricomposta or _sotto_ricomposto(resto[0]):
        return ("blocca", MOTIVO_GIT_SENZA_NOME)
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
    if ramo in PROTETTI and (resto[0] == "commit" or _unisce_sul_posto(resto, ramo) or _riscrive_sul_posto(resto, ramo)):
        return ("blocca", _motivo_del_ramo(ramo))
    if _cambia_da_fuori(resto, ramo):  # G102: su qualunque ramo ci si trovi
        return ("blocca", MOTIVO_MAIN)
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
    # K70: un invio verso un ramo principale è fermo anche quando non cancella e non forza
    if any(_punta_a_protetto(p, ramo) for p in refspec) or (not refspec and _tra(ramo or "", _PRINCIPALI)):
        return ("blocca", _motivo_del_ramo(ramo))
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


# ---------------------------------------------------------------------------------------------------------------
# G80b: dove comincia e dove finisce un testo incorporato, letto come lo legge la shell. `_testi_incorporati` cerca
# `<<nome` con una ricerca sul testo: resta com'era, e basta che una delle due letture fermi il comando. Questa
# lettura salta un pezzo solo quando è sicura che sia testo: l'inizio vale dove la shell lo legge davvero (non in un
# commento, fra apici, dietro una barra o in un conto) e la parola di fine è tutta la parola, senza i suoi apici. Dove
# non capisce si ferma, e da lì in poi non salta più niente.
# ---------------------------------------------------------------------------------------------------------------
_TOLTO = ".tolto."  # la parola di fine di un blocco già tolto: chi rilegge il resto non deve cercarne la fine
_APRE = {'"': "doppie", "`": "rovesci", "$((": "conto", "((": "conto", "$(": "comando", "<(": "comando",
         ">(": "comando", "(": "tonda", "${": "graffa", "$[": "quadra", "[": "quadra"}
_CHIUDE = {"doppie": '"', "rovesci": "`", "conto": "))", "comando": ")", "tonda": ")", "graffa": "}", "quadra": "]",
           "nel conto": ")", "modello": ")", "elenco": ")", "argomento": ")", "testo": None}
# fra virgolette, in un valore o in un conto aprono qualcosa solo `$`, gli apici rovesci, le virgolette e questi segni
_APRE_DENTRO = {"graffa": ("<(", ">("), "quadra": ("[",)}
_COMINCIA = {"then", "do", "else", "elif", "if", "while", "until", "!", "{", "time"}  # dopo, comincia un comando
_ELENCO = re.compile(r"[A-Za-z_]\w*\+?=")  # `x=(…)`: le parentesi di un elenco
# i segni che lì dentro le shell leggono in modi diversi: in un modello sono testo, in un elenco sono un errore (e bash
# riprende dalla riga dopo). `cat x=(…)` per zsh è un modello e per bash un elenco
_STRANI = {"modello": "#<>", "elenco": ";&|<>(", "argomento": "#;&|<>("}
_A_CAPO_DENTRO = "\\\n"  # la barra a fine riga: la shell incolla le due righe
# `$$` è un pezzo solo (il numero del processo): la parentesi di `$$(` non apre niente
_DOLLARO = (r"\\.", r"\$\$", r"\$\(\(", r"\$\(", r"\$\{", r"\$\[")  # quello che si legge allo stesso modo quasi ovunque
_FRA_APICI = (r"'[^']*'", r"\$'(?:[^'\\]|\\.)*'")


def _pezzi(*forme):
    """La ricerca di un pezzo per volta: la prima forma che va bene o, se nessuna va bene, un segno solo."""
    return re.compile("|".join((*forme, ".")), re.S)


# un pezzo per volta, diverso a seconda di dove siamo: nel comando, fra virgolette, in `${…}`, in un conto
_PEZZI_DEL_COMANDO = _pezzi(*_DOLLARO, *_FRA_APICI, "<<<+", "<<-?", r"[<>]\(", r"\(\(", r"[^\\'\"`$()#\n \t;&|<>]+")
_PEZZI_DENTRO = {
    "doppie": _pezzi(*_DOLLARO, r"[^\\\"`$]+"),
    "graffa": _pezzi(*_DOLLARO, _FRA_APICI[1], r"[<>]\(", r"[^\\\"'`$}<>]+"),
    "conto": _pezzi(*_DOLLARO, r"\)\)", r"[^\\\"'`$()]+"),
    "nel conto": _pezzi(*_DOLLARO, r"[^\\\"'`$()]+"),
    "quadra": _pezzi(*_DOLLARO, r"[^\\\"'`$\[\]]+"),
    "testo": _pezzi(*_DOLLARO, r"[^\\`$]+"),  # G80a: dentro un testo incorporato apici e virgolette sono solo segni
}
# quello che la shell esegue in un testo incorporato; `${ comando; }` e `${|comando;}` sono di ksh e del bash nuovo
_ESEGUE = re.compile(r"\$\(|`|\$\{[\s|]")
_ESEGUE_NEL_TESTO = re.compile(_ESEGUE.pattern + r"|\$\{[^}]*[<>]\(")  # G80f: `${X#<(ls)}`: bash lo lancia anche lì
_UN_TESTO = re.compile(r"(?<!<)(?:<<|<<<<+|<\\\n<)(?!<)")  # un segno che può aprire un testo incorporato
# `<((`: bash prova prima a leggere un conto e poi rilegge, e allora un testo incorporato lì dentro finisce alla prima
# parentesi e non alla sua parola di fine
_DUE_TONDE = re.compile(r"[<>]\(\(")
_INIZIO_DI_UN_TESTO = re.compile(r"<<-?[ \t]*")
_PAROLA_DI_FINE = re.compile(r"(?:\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"|[^ \t\n;&|<>()'\"\\])+", re.S)

# una parola di fine che non tutte le shell leggono allo stesso modo: con un `$` o un apice rovescio, con
# una graffa che chiude in fondo, con un cancelletto o una riga che continua all'inizio
_FINE_STRANA = re.compile(r"[$`]|\}$|^#|^\\\n")


_NEL_VALORE_NON_APRE = re.compile(r"[<>=]\(|<<")  # G80f


class _NonSiCapisce(Exception):
    """La lettura dei testi incorporati ha trovato un pezzo che shell diverse leggono in modi diversi."""


def _parola_senza_apici(parola):
    """La parola di fine come la confronta la shell: senza gli apici, le virgolette e le barre che la circondano."""
    def pulita(trovato):
        pezzo = trovato.group()
        if pezzo[0] == "'":
            return pezzo[1:-1]
        if pezzo[0] == '"':
            return re.sub(r"\\([$`\"\\])", r"\1", pezzo[1:-1])
        return pezzo[1:]

    return re.sub(r"\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"", pulita, parola, flags=re.S)


class _LettoreDiBlocchi:
    """Legge un comando un pezzo alla volta e segna i testi incorporati. `tagli` sono i pezzi da togliere, `blocchi`
    le terne (riga del comando, parola di fine com'è scritta, testo), `dubbio` il punto da cui la lettura non è più
    sicura (None se lo è sempre).

    G80a: con `dove` uguale a "testo" legge l'interno di un testo incorporato, dove la shell esegue solo `$(…)` e gli
    apici rovesci: i pezzi che li contengono finiscono in `eseguiti`. `inserti` sono gli stessi pezzi scritti come
    comandi, da mettere davanti alla riga che ha annunciato il testo; `resti` quello che lì dentro non si capisce.

    G80d: con `presto` un testo dentro `$(…)` finisce già alla riga che comincia con la parola di fine e ha una parentesi
    chiusa, come per il bash nuovo; se è None finisce solo alla riga uguale (zsh e dash). `finisce_prima` dice se una riga
    così c'è."""

    def __init__(self, testo, dove="comando", profondita=0, dentro=True, presto=False):
        self.testo, self.i = testo, 0
        self.riga, self.righe = 0, []  # dove comincia la riga; e com'era nei comandi che hanno questo dentro
        self.profondita, self.dentro = profondita, dentro  # testi uno dentro l'altro; se si leggono anche quelli
        self.comincia = 0  # dove comincia il pezzo eseguito di un testo
        self.eseguiti, self.inserti, self.commenti, self.resti = [], [], [], []
        self.spaiati = []  # i pezzi eseguiti che non si chiudono: ognuno si legge da solo
        self.eseguite, self.riletti, self.troppo = 0, 0, False  # quanto è lungo quello che si esegue nei testi; se è troppo
        self.pila, self.attese = [dove], [[]]  # dove siamo, e per ogni comando i testi che aspettano l'a capo
        # le virgolette aperte in ogni comando; gli apici rovesci aperti
        self.virgolette, self.rovesci = [int(dove == "testo")], 0
        self.conto = 0  # dove si è aperto l'ultimo conto che non sta dentro un altro
        self.aperto, self.chiuso = 0, ""  # dove si è aperto l'apice rovescio; che cosa si è chiuso per ultimo
        self.prove, self.casi = [False], [0]  # per ogni comando: se siamo in `[[ … ]]`, e quanti `case` sono aperti
        self.nei_casi = False  # se si legge anche un `case` dentro `$(…)`: solo per cercare dove si chiude
        self.parola, self.indice = False, 0  # dentro una parola; le quadre aperte nell'indice di un elenco (`a[1`)
        self.capo, self.nome = True, ""  # qui può cominciare un comando; la parola appena letta, se è un pezzo solo
        # 1 all'inizio del comando, 2 dove la shell accetta ancora un valore (`x=1 y[2]=3 …`), 0 dopo; e com'era
        # quando è cominciata questa parola
        self.valori = self.qui = 1
        self.tagli, self.blocchi, self.dubbio = [], [], None
        self.presto, self.finisce_prima = presto, False
        self.flussi = True  # G80f: se in `${…}` un `<(` apre un comando (bash, senza virgolette) o è solo testo
        self.nel_valore = False  # se in un valore si è già visto uno di quei segni
        self.vuoti = []  # G80f: i segni che lì sono solo testo, e che chi rilegge potrebbe prendere per veri
        self.finto = None  # G80f: dove comincia un conto che forse non lo è

    def leggi(self):
        try:
            while self.i < len(self.testo):
                self._un_pezzo()
            if len(self.pila) > 1 and (self.pila[0] == "testo" or "conto" in self.pila):
                raise _NonSiCapisce  # nel testo c'è un `$(` che non si chiude, o un conto che forse non lo era
        except _NonSiCapisce:  # un testo annunciato e non ancora finito è già nel dubbio
            self._dubita(min([self.i, *(inizio for attesi in self.attese for inizio, _, _ in attesi)]))
            if self.pila[0] == "testo":
                self._dubita(self.comincia)
            if "conto" in self.pila:  # forse non era un conto (`$((cat <<EOF …`): il dubbio comincia lì
                self._dubita(self.conto)
                self.finto = self.conto
            if self.dentro and _UN_TESTO.search(self.testo, self.dubbio):  # può essere un testo che la shell apre
                self._scrivi_i_comandi(_pezzi_nel_dubbio(self.testo, self.dubbio, self.i), (*self.righe, self.riga)[0])
        return self

    def chiusura(self, inizio):
        """G80a: dove finisce il `$(…)`, `<(…)` o `>(…)` che comincia a `inizio`, come lo cerca la shell: una parentesi
        fra apici, in un commento o dopo il modello di un `case` non lo chiude. None se non si capisce."""
        self.i, self.nei_casi = inizio, True
        try:
            self._un_pezzo()
            while len(self.pila) > 1 and self.i < len(self.testo):
                self._un_pezzo()
        except _NonSiCapisce:
            return None
        return self.i - 1 if len(self.pila) == 1 else None

    def _dubita(self, dove):
        self.dubbio = dove if self.dubbio is None else min(self.dubbio, dove)

    def _un_pezzo(self):
        dove = self.pila[-1]
        pezzo = _PEZZI_DENTRO.get(dove, _PEZZI_DEL_COMANDO).match(self.testo, self.i).group()
        if "`" in pezzo and self.rovesci and (dove != "rovesci" or pezzo != "`"):
            raise _NonSiCapisce  # un apice rovescio dentro un altro: apre o chiude?
        if pezzo == ")" and dove in ("comando", "tonda") and self.nei_casi and self.casi[-1]:
            self._parola(pezzo)  # `case x in a) …`: finisce il modello, e comincia un comando
        elif pezzo == _CHIUDE[dove] and len(self.pila) > 1:
            self._chiudi(pezzo)
        elif dove == "testo":
            self._nel_testo(pezzo)
        elif dove in _PEZZI_DENTRO:
            self._dentro(dove, pezzo)
        else:
            self._nel_comando(pezzo)

    def _apri(self, pezzo, dove=None):
        if _DUE_TONDE.match(self.testo, self.i):
            raise _NonSiCapisce
        dove = dove or _APRE[pezzo]
        self.conto = self.i if dove == "conto" and "conto" not in self.pila else self.conto
        self.pila.append(dove)
        if dove in ("comando", "rovesci"):
            self.attese.append([])
            self.virgolette.append(0)
            self.prove.append(False)
            self.casi.append(0)
            self.righe.append(self.riga)
        self.virgolette[-1] += dove == "doppie"
        self.rovesci += dove == "rovesci"
        self.aperto = self.i if dove == "rovesci" else self.aperto
        self.i += len(pezzo)
        self.parola, self.capo, self.valori = False, True, 1

    def _chiudi(self, pezzo):
        dove = self.chiuso = self.pila.pop()
        self.virgolette[-1] -= dove == "doppie"
        self.rovesci -= dove == "rovesci"
        if dove in ("comando", "rovesci"):
            if self.attese[-1] and not (self.presto and dove == "comando"):
                raise _NonSiCapisce  # `$(cat <<EOF)`: il testo viene dopo, e non tutte le shell lo cercano lì
            aspettano = self.attese.pop()
            self.attese[-1] += aspettano  # G80d: per il bash nuovo quel testo comincia alla prossima riga
            self.virgolette.pop()
            self.prove.pop()
            self.casi.pop()
            self.riga = self.righe.pop()  # `echo "$(ls⏎)" <<EOF`: la riga di fuori è cominciata prima
        self.i += len(pezzo)
        if self.pila == ["testo"]:
            pezzi, da = [], self.comincia
            for inizio, fine, al_posto in sorted(vuoto for vuoto in self.vuoti if vuoto[0] >= self.comincia):
                pezzi += [self.testo[da:inizio], al_posto]
                da = fine
            self.eseguiti.append("".join([*pezzi, self.testo[da:self.i]]))
        self.parola = dove != "tonda"  # `(ls)# x` è un commento, `$(ls)# x` no
        self.capo, self.nome = self.testo.startswith("()", self.i - 2), ""  # dopo `f()` comincia un comando
        self.valori = 2

    def _nel_testo(self, pezzo):
        """G80a: nel testo incorporato aprono qualcosa solo il dollaro e gli apici rovesci."""
        if pezzo in _APRE and pezzo[0] in "$`":
            self.comincia = self.i
            self._apri(pezzo)
        else:
            self.i += len(pezzo)

    def _dentro(self, dove, pezzo):
        """Fra virgolette, in `${…}` o in un conto: nessun `<<` apre un testo."""
        if self._solo_testo(dove, pezzo):
            return
        if pezzo == "'" and dove != "doppie":
            fine = self.testo.find("'", self.i + 1)
            if dove != "graffa" or self.virgolette[-1] or fine < 0 or (self.rovesci and "`" in self.testo[self.i:fine]):
                raise _NonSiCapisce  # lì dentro un apice da solo vale in un modo o nell'altro, secondo la shell
            self.i = fine + 1
        elif pezzo == ")" and dove == "conto":
            raise _NonSiCapisce  # `$((ls); …)`: non era un conto
        elif pezzo == "(" and dove in ("conto", "nel conto"):
            self._apri(pezzo, "nel conto")
        elif pezzo in _APRE_DENTRO.get(dove, ()) or (pezzo in _APRE and pezzo[0] in "$`\""):
            self._apri(pezzo)
        else:
            self.i += len(pezzo)

    def _solo_testo(self, dove, pezzo):
        """G80f: in un valore `${…}` letto come testo un `<(` e un `<<` non aprono niente: si tolgono, così non li apre nemmeno chi
        rilegge. Vero se il pezzo è già stato letto."""
        if self.flussi or dove not in ("doppie", "graffa") or "graffa" not in self.pila:
            return False
        if dove == "graffa" and pezzo == "<" and self.testo.startswith("<<", self.i):
            pezzo = "<<"
        segni = list(_NEL_VALORE_NON_APRE.finditer(pezzo))
        self.nel_valore = self.nel_valore or bool(segni)
        if (self.virgolette[-1] or self.nel_valore) and "'" in pezzo:  # fra virgolette, e in zsh dopo quei segni, è un segno e basta
            segni += re.finditer("'", pezzo)
        self.vuoti += [(self.i + m.start(), self.i + m.end(), "  ") for m in segni]
        self.i += len(pezzo) if segni else 0
        return bool(segni)

    def _tonda(self, pezzo):
        """Una parentesi è di un comando solo dove un comando può cominciare. Dentro una parola, in `[[ … ]]` e in
        un `case` è un modello (`@(a|b)`), dopo `x=` è un elenco."""
        if self.pila[-1] == "modello":
            self._apri(pezzo, "modello")
        elif self.capo and not (self.parola or self.prove[-1] or self.casi[-1]):
            self._apri(pezzo)
        elif self.parola and _ELENCO.fullmatch(self.nome):
            self._apri(pezzo, "elenco" if self.qui == 1 else "argomento")
        elif self.parola and self.testo[self.i - 1] in "=\n":
            raise _NonSiCapisce  # `x[1]=(…)` per bash è un errore, e la riga dopo parte
        else:
            self._apri(pezzo, "modello")

    def _parentesi_strane(self, pezzo):
        """Un segno, o un a capo con un testo che aspetta, che in queste parentesi non si sa come leggere."""
        dove = self.pila[-1]
        if pezzo == "\n":
            return dove in ("modello", "argomento") and self.attese[-1]
        return pezzo[0] in _STRANI.get(dove, "")

    def _nel_comando(self, pezzo):
        if self._parentesi_strane(pezzo):
            raise _NonSiCapisce
        if pezzo == "\n":
            self._a_capo()
        elif pezzo == "#":
            self._cancelletto()
        elif pezzo.startswith("<<"):
            self._minori(pezzo)
        elif pezzo == "(" or (pezzo == "((" and self.parola):  # `@((a|b))`: due parentesi, non un conto
            self._tonda("(")
        elif pezzo in _APRE and pezzo != "[":
            self._apri(pezzo)
        elif pezzo in "'\"":
            raise _NonSiCapisce  # un apice che non si chiude
        else:
            self._parola(pezzo)

    def _parola(self, pezzo):
        """Un pezzo di parola, uno spazio o un segno che separa."""
        if pezzo == "case" and len(self.attese) > 1 and not self.nei_casi:
            raise _NonSiCapisce  # `$(case x in a) …`: quella parentesi non chiude il comando
        if pezzo == "<" and self.testo.startswith(_A_CAPO_DENTRO + "<", self.i + 1):
            raise _NonSiCapisce
        if pezzo[0] == "[" and self.testo.endswith(_A_CAPO_DENTRO, 0, self.i):
            raise _NonSiCapisce  # `x\\` e a capo `[1`, o `[\\` e a capo `[`
        if pezzo != _A_CAPO_DENTRO:
            self._segna_la_parola(pezzo)
        self.i += len(pezzo)
        apre = pezzo[0] != "[" or self.pila[-1] == "elenco"
        for segno in pezzo:
            if segno == "[" and (apre or self.indice):
                self.indice += 1
            elif segno == "]" and self.indice:
                self.indice -= 1

    def _prove_e_casi(self, parola):
        """Con questa parola comincia o finisce un `[[ … ]]` o un `case`?"""
        if parola in ("[[", "]]"):
            self.prove[-1] = parola == "[["
        elif parola == "case" and self.qui:
            self.casi[-1] += 1
        elif parola == "esac" and self.qui == 1 and self.pila[-1] != "modello":  # non in `case x in (esac) …`
            self.casi[-1] -= 1

    def _segna_la_parola(self, pezzo):
        """Dopo questo pezzo siamo dentro una parola? Può cominciare un comando?"""
        self.nome = self._parola_fin_qui(pezzo)
        self._prove_e_casi(self.nome)
        if pezzo in ";&|)":  # non dopo `>|` e `>&`
            self.capo = self.testo[max(0, self.i - 1):self.i] not in ("<", ">")
            self.valori = 1
        elif pezzo in "<>":
            self.capo, self.valori = False, 2
        else:
            self.capo = self.capo and (pezzo in " \t" or (pezzo in _COMINCIA and not self.parola))
            if self.valori == 1 and not (self.capo or self.parola or pezzo in " \t"):
                self.valori = 2 if "=" in pezzo or "[" in pezzo else 0  # dopo una parola che non è un valore, argomenti
        self.parola = pezzo[0] not in " \t;&|<>)"

    def _parola_fin_qui(self, pezzo):
        """La parola che finisce con questo pezzo, anche se è su due righe; vuota se è fatta di pezzi diversi."""
        if not self.parola:
            self.qui = self.valori
            return pezzo
        due_righe = self.nome and self.testo.endswith(_A_CAPO_DENTRO, 0, self.i)
        return self.nome + pezzo if due_righe else ""

    def _cancelletto(self):
        """Un `#` comincia un commento, ma non dentro una parola. Attaccato a questi segni è un commento o una parola
        secondo la shell e secondo il posto: `>#`, `{#`, `((1))#`, `x=(a)#`, `f()#`, `@(a)#`, e `&!#` di zsh."""
        fine = self.i
        while fine > 1 and self.testo.startswith(_A_CAPO_DENTRO, fine - 2):
            fine -= 2
        prima = self.testo[max(0, fine - 2):fine]
        incerti = ("{",) if self.chiuso == "comando" else ("{", ")")  # `$(a)#` è una parola per tutte
        if prima[-1:] in ("<", ">") or (self.parola and (prima[-1:] in incerti or prima == "&!")):
            raise _NonSiCapisce
        if self.parola:
            self.i += 1
            return
        fini = [self.testo.find(c, self.i) for c in ("\n`" if self.rovesci else "\n")]
        inizio, self.i = self.i, min((fine for fine in fini if fine >= 0), default=len(self.testo))
        if self.rovesci and "\\" in self.testo[self.aperto:self.i]:
            raise _NonSiCapisce  # `x=\\$[1 # …]` fra apici rovesci: tolte le barre può essere un conto
        self.commenti.append((inizio, self.i, ""))

    def _minori(self, segno):
        """`<<` e `<<-` aprono un testo; `<<<` no: dà una parola sola."""
        inizio, self.parola = self.i, False
        if segno == "<<<":
            self.i += 3
            return
        if not self.flussi and "graffa" in self.pila:
            self.vuoti.append((inizio, inizio + len(segno), "  "))
            self.i += len(segno)
            return
        trovata = _PAROLA_DI_FINE.match(self.testo, _INIZIO_DI_UN_TESTO.match(self.testo, inizio).end())
        if self.indice or not trovata:
            raise _NonSiCapisce
        parola, dopo = trovata.group(), trovata.end()
        if parola != _TOLTO:
            if _FINE_STRANA.search(parola) or self.testo.startswith("(", dopo):
                raise _NonSiCapisce  # le shell la leggono in modi diversi
            self.attese[-1].append((inizio, segno == "<<-", parola.replace(_A_CAPO_DENTRO, "")))
        elif f"\n{_TOLTO}" in self.testo:
            raise _NonSiCapisce  # qualcuno imita la parola di un testo già tolto
        self.i, self.parola = dopo, True

    def _a_capo(self):
        """Alla fine della riga cominciano i testi che la riga ha annunciato, uno dopo l'altro."""
        if self.indice and self.valori:
            raise _NonSiCapisce  # `x[1` e a capo: per bash l'indice continua
        riga, self.parola, self.indice = self.testo[self.riga:self.i], False, 0
        self.capo, self.valori = True, 1
        self.i += 1
        fine_parole = self.i
        attesi = self.attese[-1]
        while attesi:
            (inizio, trattino, parola), corpo = attesi[0], self.i
            fine, self.i = self._fine_del_testo(corpo, trattino, parola)
            self._togli_l_annuncio(inizio)
            self.blocchi.append((riga, parola, self.testo[corpo:fine].removesuffix("\n")))
            if self.dentro and not re.search(r"[\"'\\]", parola):
                self._leggi_un_testo(self.testo[corpo:fine])
            attesi.pop(0)
            if self.presto and self.testo[self.i - 1] != "\n":
                for altro in attesi:  # G80d: finito a metà della riga: il resto è un comando, e l'altro testo comincia dopo
                    self._togli_l_annuncio(altro[0])
                break
        if self.i > fine_parole:
            self.tagli.append((fine_parole, self.i, ""))
        self.riga = self.i

    def _togli_l_annuncio(self, inizio):
        """Al posto di `<<EOF` va una parola che non annuncia niente."""
        nome = _PAROLA_DI_FINE.match(self.testo, _INIZIO_DI_UN_TESTO.match(self.testo, inizio).end())
        self.tagli.append((inizio, nome.end(), f"<<{_TOLTO}"))

    def _leggi_un_testo(self, testo):
        """G80a: quello che la shell esegue dentro un testo incorporato con la parola di fine senza apici. Si scrive come
        un comando prima della riga che lo annuncia (`: $(…)`), e da lì si giudica con tutte le regole. Un testo dentro
        l'altro si legge allo stesso modo; se sono più di `_PROFONDITA`, o troppo lunghi, è `troppo`: ci si ferma."""
        if not _ESEGUE_NEL_TESTO.search(testo):
            return
        interno = _LettoreDiBlocchi(testo, "testo", dentro=False)
        interno.flussi = self.flussi
        interno.leggi()
        self.nel_valore = self.nel_valore or interno.nel_valore or bool(interno.vuoti)
        pezzi = list(filter(_ESEGUE_NEL_TESTO.search, interno.eseguiti))
        if interno.dubbio is not None:
            self.resti.append(testo[interno.dubbio:])
            pezzi += _pezzi_nel_dubbio(testo, interno.dubbio, interno.i)
        self._scrivi_i_comandi(pezzi, self.riga)

    def _scrivi_i_comandi(self, pezzi, riga):
        """G80a: i pezzi eseguiti di un testo diventano comandi, scritti prima della riga che lo annuncia."""
        # in un testo incorporato la shell non spezza in parole quello che torna: `date -u` fra apici rovesci si legge
        # come fra virgolette, se dentro non ci sono altri apici
        comandi = [f': "{pezzo}"\n' if re.fullmatch(r"`[^\"'\\\n]*`", pezzo) else f": {pezzo}\n" for pezzo in pezzi]
        self.eseguite += sum(map(len, comandi))
        annidati = any("<<" in pezzo for pezzo in comandi)
        self.troppo = self.troppo or self.eseguite > _LUNGHEZZA or (annidati and self.profondita >= _PROFONDITA)
        if self.troppo:
            return
        # un pezzo che non si chiude nasconderebbe quelli scritti dopo: si legge da solo
        interi = [comando for comando in comandi if _si_chiude(comando)]
        self.spaiati += [comando for comando in comandi if comando not in interi]  # `<<` qui non c'è mai
        if interi:
            self.inserti.append((riga, riga, "".join(map(self._con_i_testi_dentro, interi))))

    def _con_i_testi_dentro(self, comando):
        """G80a: un comando scritto dentro un testo incorporato può avere un altro testo incorporato."""
        if "<<" not in comando:
            return comando
        lettore = _LettoreDiBlocchi(comando, profondita=self.profondita + 1, presto=self.presto).leggi()
        self.finisce_prima = self.finisce_prima or lettore.finisce_prima
        self.resti += lettore.resti_dubbi()
        self.spaiati += lettore.spaiati
        self.troppo = self.troppo or lettore.troppo
        return lettore.con_i_comandi()

    def _fine_del_testo(self, corpo, trattino, parola):
        """Dove finisce il testo che comincia a `corpo`: ritorna (inizio della riga di fine, da dove si riprende)."""
        fine, incolla = _parola_senza_apici(parola), not re.search(r"[\"'\\]", parola)
        annidato = len(self.attese) > 1
        if annidato and not fine:
            raise _NonSiCapisce  # `<<''` dentro `$(…)`: bash non aspetta una riga vuota
        inizio, limite = corpo, self._limite_del_testo(corpo)
        while inizio < limite:
            riga, dopo = self._riga_del_testo(inizio, limite, incolla)
            riga = riga.lstrip("\t") if trattino else riga
            if riga == fine:
                if _A_CAPO_DENTRO in self.testo[inizio:dopo]:  # `EO\\` e a capo `F`: per dash e ksh non è la fine
                    self._forse_continua(dopo, incolla)
                return inizio, dopo
            qui = annidato and self._finisce_qui(riga, fine)
            if qui:
                punto = self.testo.find(qui, inizio, dopo)
                if punto < 0:  # la riga di fine è fatta di due righe incollate
                    raise _NonSiCapisce
                self._dubita(punto + len(fine))  # `EOF)` dentro `$(…)`: bash finisce qui, zsh no
                self._forse_continua(punto + len(fine), incolla)
                return inizio, punto + len(fine)
            inizio = dopo
        raise _NonSiCapisce  # la riga di fine non arriva: quello che viene dopo si guarda, non si salta

    def _finisce_qui(self, riga, fine):
        """G80d: la riga comincia con la parola di fine e ha una parentesi chiusa: se il testo dentro `$(…)` finisce qui, il
        segno da cercare; se no niente."""
        prima = riga.startswith(fine) and ")" in riga[len(fine):]
        self.finisce_prima = self.finisce_prima or prima
        if self.presto:
            return fine if prima else ""
        return fine + ")" if self.presto is False and riga.startswith(fine + ")") else ""

    def _forse_continua(self, seguito, si_apre):
        """G80a: per una shell il testo finisce qui, per un'altra quello che segue è ancora testo, e lo apre."""
        self.riletti += len(self.testo) - seguito  # G80d: ogni volta si rilegge tutto il resto
        self.troppo = self.troppo or self.riletti > _RILETTI
        if self.dentro and si_apre and not self.troppo:
            self._scrivi_i_comandi(_pezzi_nel_dubbio(self.testo, seguito, seguito), (*self.righe, self.riga)[0])

    def _limite_del_testo(self, corpo):
        """Fin dove si cerca la riga di fine. Dentro gli apici rovesci solo fino a quello che chiude: la shell lo cerca
        prima di leggere quello che c'è dentro, e lì una barra vale in un altro modo."""
        if not self.rovesci:
            return len(self.testo)
        chiude = self.testo.find("`", corpo)
        limite = chiude if chiude >= 0 else len(self.testo)
        if "\\" in self.testo[min(self.riga, self.aperto):limite]:
            raise _NonSiCapisce
        return limite

    def _riga_del_testo(self, inizio, limite, incolla):
        """Una riga del testo e dove comincia la prossima. Con la parola di fine senza apici la shell incolla le righe
        che finiscono con una barra."""
        pezzi = []
        while True:
            a_capo = self.testo.find("\n", inizio, limite)
            fine = a_capo if a_capo >= 0 else limite
            riga = self.testo[inizio:fine]
            inizio = min(fine + 1, limite)
            if not incolla or a_capo < 0 or (len(riga) - len(riga.rstrip("\\"))) % 2 == 0:
                return "".join([*pezzi, riga]), inizio
            pezzi.append(riga[:-1])

    def senza_blocchi(self, altri=()):
        """Il comando senza i testi; la parola di fine di quelli tolti cambia (`<<.tolto.`). `altri` sono altri tagli."""
        pezzi, da = [], 0
        for inizio, fine, al_posto in sorted([*self.tagli, *self.vuoti, *altri]):
            pezzi += [self.testo[da:inizio], al_posto]
            da = fine
        return "".join([*pezzi, self.testo[da:]])

    def con_i_comandi(self, commenti=True):
        """G80a: il comando senza i testi, ma con i comandi che la shell esegue dentro quei testi."""
        return self.senza_blocchi([*self.inserti, *(() if commenti else self.commenti)])

    def resti_dubbi(self):
        """Quello che viene dopo un punto non capito: il comando, se lì c'è ancora un `<<` che può aprire un testo, e i
        pezzi dei testi incorporati che la shell può eseguire."""
        resto = "" if self.dubbio is None else self.testo[self.dubbio:]
        return self.resti + ([resto] if _UN_TESTO.search(resto) else [])


# un testo con la parola di fine che comincia con il dollaro (`<<$X`), fino alla sua riga di fine
_TESTO_COL_DOLLARO = re.compile(r"<<-?[ \t]*(\$\w+)[ \t]*\n(?:.*\n)*?\t*\1(?=\n)")


def _si_chiude(comando):
    """G80a: ogni apice e ogni parentesi aperti nel comando si chiudono lì dentro."""
    lettore = _LettoreDiBlocchi(comando, dentro=False).leggi()
    return lettore.dubbio is None and len(lettore.pila) == 1


def _pezzi_nel_dubbio(testo, inizio, dubbio):
    """G80a: i pezzi che la shell può eseguire in un testo incorporato da `inizio` in poi, dove il lettore non capisce più:
    ogni apice rovescio fino al prossimo, e ogni `$(` fino a dove si chiude o, se non si sa (un altro testo),
    fino in fondo. `dubbio` è dove si è fermato: se lì c'è un altro testo, quello che ha dentro si guarda a parte."""
    segni = [m for m in re.finditer(r"\\.|" + _ESEGUE.pattern, testo[inizio:], re.S) if m.group()[0] != "\\"]
    rovesci = [inizio + m.start() for m in segni if m.group() == "`"]
    pezzi = [testo[da:a + 1] for da, a in zip(rovesci, rovesci[1:])]
    if len(rovesci) % 2 and testo[rovesci[-1] + 1:].strip():  # G80d: l'ultimo non si chiude: ksh lancia lo stesso quello che c'è dopo
        pezzi.append(f"{testo[rovesci[-1]:]}\n`")
    altro = _TESTO_COL_DOLLARO.match(testo, dubbio)
    for da in (inizio + m.start() for m in segni if m.group() != "`"):
        if sum(map(len, pezzi)) > _LUNGHEZZA:
            break  # sono già troppi: chi li riceve si ferma
        fine = _LettoreDiBlocchi(testo, dentro=False).chiusura(da)
        if fine is not None:
            pezzi.append(testo[da:fine + 1])
        elif altro and da < dubbio:
            pezzi.append(testo[da:dubbio] + testo[altro.end():])
        else:
            pezzi.append(testo[da:])
    for pezzo in [pezzo for pezzo in pezzi if _UN_TESTO.search(pezzo)]:
        if pezzo[0] == "`":  # un testo fra apici rovesci: la shell prima toglie le barre, poi legge
            pezzi += _pezzi_senza_barre(pezzo[1:-1])
        # un altro testo lì dentro si legge in due modi: tolto (un suo apostrofo non deve nascondere il comando dopo), e
        # con le sue righe lette come comandi; i suoi pezzi sono già in elenco
        pezzi += _senza_testi_dentro(pezzo)
    return [_UN_TESTO.sub("< ", pezzo) for pezzo in dict.fromkeys(pezzi)]


def _pezzi_senza_barre(testo):
    """G80d: i pezzi di un testo fra apici rovesci, tolte le barre, e il testo stesso, senza altri testi dentro."""
    if "\\" not in testo:
        return []
    pulito = _senza_barre(testo)
    return [*_pezzi_nel_dubbio(pulito, 0, 0), *(f"$( {senza}\n)" for senza in _senza_testi_dentro(pulito))]


def _senza_testi_dentro(pezzo):
    """G80d: il pezzo senza i testi che ha dentro, letto anche sapendo che in `case x in a) …` la parentesi non chiude."""
    letture = []
    for nei_casi in (False, True):
        lettore = _LettoreDiBlocchi(pezzo, dentro=False)
        lettore.nei_casi = nei_casi
        letture.append(lettore.leggi().senza_blocchi())
    return dict.fromkeys(letture)


def _senza_barre(testo, fra_virgolette=False):
    """G80a: il testo fra due apici rovesci come lo legge la shell, che prima toglie la barra davanti a `$`, a un apice
    rovescio e a un'altra barra (e, fra virgolette, davanti alle virgolette)."""
    return re.sub(r"\\([$`\\\"])" if fra_virgolette else r"\\([$`\\])", r"\1", testo)


@lru_cache(maxsize=64)
def _blocchi_della_shell(comando):
    """G80b: la lettura dei testi incorporati come la fa la shell (una volta sola per ogni testo)."""
    return _LettoreDiBlocchi(comando).leggi()


def _letture_dei_blocchi(comando):
    """G80b: i modi di togliere i testi incorporati da un comando, come terne (comando senza testi, testi, solo prima):
    quello di prima (`solo prima` è vero), per G80a quello con i comandi che la shell esegue dentro i testi e, per
    ultimo, quello della shell. Basta che uno solo fermi il comando."""
    comando = comando or ""
    prima = _testi_incorporati(comando)
    if "<<" not in comando:
        return [(*prima, False)]
    lettore = _blocchi_della_shell(comando)
    corpi = [corpo for _, _, corpo in lettore.blocchi]
    con_i_comandi = [(lettore.con_i_comandi(), corpi, False)] if lettore.inserti else []
    da_soli = [(spaiato, corpi, False) for spaiato in dict.fromkeys(lettore.spaiati)]
    return [(*prima, True), *da_soli, *con_i_comandi, (lettore.senza_blocchi(), corpi, False)]


class _LettoreDelMac:
    """G80d: il comando come lo divide il bash vecchio del Mac (3.2). Per cercare dove finisce un `$(…)` conta solo parentesi e
    apici: non sa che lì dentro può esserci un testo incorporato, e una parentesi del testo può chiuderlo prima o dopo.
    `letto()` è lo stesso comando, scritto in modo che anche le altre letture lo dividano così; `diverso` dice se cambia
    qualcosa."""

    def __init__(self, testo, commenti, vuoti=False, dove="comando", profondita=0):
        # `commenti`: se dentro `$(…)` un `#` nasconde il resto della riga. G80f: None = solo fuori dalle virgolette
        self.testo, self.commenti = testo, commenti
        self.vuoti = vuoti  # se togliere quello che c'è in un `$(…)` diviso a metà di un testo: conta quello che viene dopo
        self.profondita, self.diverso = profondita, False
        self.i, self.fuori = 0, []
        self.pila = [dove]
        # per ogni `$(…)` aperto: da dove comincia in `fuori`, le parentesi aperte, il testo che aspetta, se ha letto un
        # commento che può spostarne la fine
        self.gruppi = []
        self.inizi = [0]  # dove comincia nel testo ogni `$(…)` aperto
        self.attesi = []  # i testi annunciati dai comandi fuori da ogni `$(…)`
        self.tolti = []  # G80f: i comandi tolti con `vuoti`

    def leggi(self):
        if self.profondita > _PROFONDITA + 1:  # il primo testo è già dentro il comando
            raise _NonSiCapisce
        while self.i < len(self.testo):
            dove = self.pila[-1]
            pezzo = _PEZZI_DEL_MAC[dove].match(self.testo, self.i).group()
            self.i += len(pezzo)
            self.fuori.append(pezzo)
            if pezzo == _CHIUDE_IL_MAC.get(dove):
                self.pila.pop()
            elif len(pezzo) > 1 and pezzo[0] == "`":
                self._fra_rovesci(pezzo)
            elif dove == "gruppo":
                self._nel_gruppo(pezzo)
            elif dove == "comando":
                self._nel_comando(pezzo)
            else:
                self._apri(pezzo)
        return self

    def letto(self):
        return "".join(self.fuori)

    def letture(self):
        """G80f: il comando letto così. Se `vuoti` ha tolto più comandi, anche con ognuno rimesso in fondo da solo: nella lettura
        intera uno che non torna nasconde gli altri."""
        letto, tolti = self.letto(), self.tolti if len(self.tolti) > 1 else ()
        return [letto, *(f"{letto}\n: $({tolto}\n)" for tolto in tolti[:_CONTI_FINTI])]

    def _dentro(self, testo, dove="comando"):
        return _LettoreDelMac(testo, self.commenti, dove=dove, profondita=self.profondita + 1).leggi()

    def _apri(self, pezzo):
        if pezzo in _APRE_IL_MAC:
            self.pila.append(_APRE_IL_MAC[pezzo])
            if self.pila[-1] == "gruppo":
                self.gruppi.append([len(self.fuori) - 1, 1, [], False])
                self.inizi.append(self.i - len(pezzo))

    def _fra_rovesci(self, pezzo):
        """Un comando fra apici rovesci si divide per conto suo, dopo aver tolto le barre. Se cambia si scrive `$(…)`."""
        if "<<" not in pezzo:
            return
        interno = self._dentro(_senza_barre(pezzo[1:-1], self.pila[-1] == "doppie"))
        if interno.diverso:
            self.fuori[-1], self.diverso = f"$({interno.letto()}\n)", True

    def _salta(self, fine):
        self.fuori.append(self.testo[self.i:fine])
        self.i = fine

    def _fine_della_riga(self):
        fine = self.testo.find("\n", self.i)
        return fine if fine >= 0 else len(self.testo)

    def _commento(self, pezzo):
        prima = self.testo[max(0, self.i - 2):self.i - 1]
        return pezzo == "#" and (not prima or prima in " \t\n;&|(")

    def _annuncio(self):
        """Dopo `<<`: la parola di fine del testo che comincia alla prossima riga, se la riga vuole i tab tolti, la parola com'è
        scritta e (dentro `$(…)`) quante parentesi sono aperte quando comincia il testo."""
        trovata = _PAROLA_DI_FINE.match(self.testo, _SPAZI.match(self.testo, self.i).end())
        in_un_conto = any(self.inizi[-1] <= inizio < self.i < fine for inizio, fine in (_conti(self.testo) or {}).items())
        if in_un_conto or not trovata:  # `$((1 << 4))`: lì `<<` è un segno del conto
            return None
        atteso = [_parola_senza_apici(trovata.group()), self.fuori[-1] == "<<-", trovata.group(), None]
        self._salta(trovata.end())
        return atteso

    def _riga_di_fine(self, atteso):
        """La riga che comincia qui è quella di fine?"""
        riga = self.testo[self.i:self._fine_della_riga()]
        return (riga.lstrip("\t") if atteso[1] else riga) == atteso[0]

    def _nel_comando(self, pezzo):
        if self._commento(pezzo):
            self._salta(self._fine_della_riga())
        elif pezzo in ("<<", "<<-"):
            self.attesi += filter(None, [self._annuncio()])
        elif pezzo == "\n":
            while self.attesi:
                self._salta_il_testo(self.attesi.pop(0))
        else:
            self._apri(pezzo)

    def _salta_il_testo(self, atteso):
        """Un testo incorporato fuori da ogni `$(…)`: lì anche il bash vecchio lo riconosce. Se la riga di fine manca (il
        `$(…)` si è chiuso prima) la shell si accontenta: qui si aggiunge."""
        inizio = self.i
        while self.i < len(self.testo) and not self._riga_di_fine(atteso):
            self.i = min(self._fine_della_riga() + 1, len(self.testo))
        self.fuori.append(self.testo[inizio:self.i])
        self._apri_il_testo(atteso, len(self.fuori) - 1)
        if self.i >= len(self.testo):
            self.fuori.append(f"\n{atteso[0]}\n")
        self._salta(min(self._fine_della_riga() + 1, len(self.testo)))

    def _nel_gruppo(self, pezzo):
        """Dentro `$(…)`: contano le parentesi e gli apici, anche quelli scritti in un testo incorporato."""
        gruppo = self.gruppi[-1]
        if pezzo == "\n":
            self._riga_nel_gruppo(gruppo)
        elif pezzo in ("<<", "<<-") and not any(atteso[3] is not None for atteso in gruppo[2]):
            gruppo[2] += filter(None, [self._annuncio()])
        elif self._commento(pezzo):
            self._commento_nel_gruppo(gruppo)
        elif pezzo == '"':
            self.pila.append("doppie")
        elif pezzo in ("(", ")"):
            gruppo[1] += 1 if pezzo == "(" else -1
            if gruppo[2] and gruppo[2][0][3] is not None and gruppo[1] < gruppo[2][0][3]:
                gruppo[2][0][3] = -1  # si è chiuso il comando che aspettava il testo: una riga di fine più avanti non è la sua
            if not gruppo[1]:
                self._chiudi_il_gruppo()

    def _commento_nel_gruppo(self, gruppo):
        """Il bash vecchio legge anche i commenti: una parentesi o un apostrofo scritti lì spostano la fine del `$(…)`."""
        if self.commenti is True or (self.commenti is None and "doppie" not in self.pila):
            self._salta(self._fine_della_riga())
        else:
            gruppo[3] = True

    def _riga_nel_gruppo(self, gruppo):
        """Un a capo dentro `$(…)`: se qui comincia o finisce un testo, le parentesi aperte devono essere le stesse."""
        aperte, atteso = gruppo[1], next(iter(gruppo[2]), None)
        if atteso and atteso[3] is None:
            atteso[3:] = [aperte, len(self.fuori)]
        # una parola di fine con una parentesi (`<<'E)'`) chiude anche il `$(…)`: si legge come il resto
        if atteso and atteso[3] == aperte and not re.search(r"[()]", atteso[0]) and self._riga_di_fine(atteso):
            del gruppo[2][0]
            self._apri_il_testo(atteso, atteso[4])
            self._salta(self._fine_della_riga())

    def _apri_il_testo(self, atteso, da):
        """Quello che la shell esegue in un testo incorporato si divide allo stesso modo; `da` è dove comincia in `fuori`."""
        if re.search(r"[\"'\\]", atteso[2]):
            return
        interno = self._dentro("".join(self.fuori[da:]), "testo")
        if interno.diverso:
            self.fuori[da:], self.diverso = [interno.letto()], True

    def _chiudi_il_gruppo(self):
        da, _, atteso, commento = self.gruppi.pop()
        self.pila.pop()
        self.inizi.pop()
        if atteso or commento:  # il testo non è finito, o è finito con altre parentesi aperte
            interno = self._dentro("".join(self.fuori[da + 1:-1]))
            self.tolti += [interno.letto()] if self.vuoti else []
            self.fuori[da + 1:], self.diverso = ["\n)" if self.vuoti else f"{interno.letto()}\n)"], True


# G80d: un pezzo per volta come lo legge il bash 3.2: fra virgolette, in un `$(…)`, in un valore…
_SPAZI = re.compile(r"[ \t]*")
_APRE_IL_MAC = {"$(": "gruppo", "<(": "gruppo", ">(": "gruppo", '"': "doppie", "${": "graffa", "$[": "quadra"}
_CHIUDE_IL_MAC = {"doppie": '"', "graffa": "}", "quadra": "]"}
_COMUNI_AL_MAC = (r"\\.", r"`(?:[^`\\]|\\.)*`", r"\$[({\[]")
_PEZZI_DEL_MAC = {
    "comando": _pezzi(*_COMUNI_AL_MAC, *_FRA_APICI, "<<<+", "<<-?", r"[<>]\(", r"[^\\'\"`$#\n<>]+"),
    "gruppo": _pezzi(*_COMUNI_AL_MAC[:2], *_FRA_APICI, "<<<+", "<<-?", r"[^\\'\"`$#\n<()]+"),
    "doppie": _pezzi(*_COMUNI_AL_MAC, r"[^\\\"`$]+"),
    "graffa": _pezzi(*_COMUNI_AL_MAC, *_FRA_APICI, r"[^\\'\"`$}]+"),
    "quadra": _pezzi(*_COMUNI_AL_MAC, r"[^\\\"`$\]]+"),
    "testo": _pezzi(*_COMUNI_AL_MAC, r"[^\\`$]+"),
}


_FINE_DUBBIA = re.compile(r"<<|(?<![^ \t\n;&|(])#[^\n]*[\"'`()\\]")  # solo con questi le shell possono non essere d'accordo
_CANCELLETTO = re.compile(r"(?<![^ \t();&|<>])#")  # a inizio parola


def _con_il_commento(comando):
    """G80d: `$((1 # $(cat <<E`, `$[1 # …`, `a[1 # …`: per una shell quel `#` è nel conto, per un'altra nasconde il resto della
    riga: allora il testo incorporato non comincia, e quello che c'è scritto parte."""
    if not re.search(r"\[|\(\(", comando):
        return comando
    righe = comando.split("\n")
    for i, riga in enumerate(righe):
        segni = [trovato.start() for trovato in _CANCELLETTO.finditer(riga) if "<<" in riga[trovato.end():]]
        righe[i] = riga[:segni[-1]] if segni else riga
    return "\n".join(righe)


_FORSE_NEL_VALORE = re.compile(r"\$\{[^}]*(?:[<>=]\(|'|\$\{)")  # G80f: un segno che in un valore può essere solo testo
_CONTI_FINTI = 20  # G80f: quanti conti che non lo sono si rileggono: oltre, nel dubbio fermo


@lru_cache(maxsize=64)
def _lettore_dei_valori(comando):
    """G80f: il lettore di `_coi_valori_come_testo`; None se in questo comando non cambia niente."""
    if not _FORSE_NEL_VALORE.search(comando):
        return None
    lettore = _LettoreDiBlocchi(comando)
    lettore.flussi = False
    lettore.leggi()
    return lettore if lettore.troppo or lettore.nel_valore or lettore.vuoti else None


def _coi_valori_come_testo(comando):
    """G80f: `"${X:-<(…)}"`: fra virgolette per ogni shell, e senza virgolette per molte, lì `<(` è solo testo: non comincia un
    comando, e un `<<` che lo segue non annuncia niente. Quello che c'è scritto si guarda tutto. None se i testi sono troppi."""
    lettore = _lettore_dei_valori(comando)
    if lettore is None or lettore.troppo:
        return None if lettore else []
    return [lettore.con_i_comandi(), *lettore.spaiati]


_VALORI_CHIUSI_PRIMA = 5  # G80f: quanti se ne rileggono: oltre, nel dubbio fermo


def _coi_valori_chiusi_prima(comando):
    """G80f: `"${X:-$(cat <<E` e poi, nel testo, una graffa: per il bash vecchio del Mac quella graffa chiude il valore, e le
    righe dopo sono comandi. Il comando senza quel valore, una lettura per ognuno. None se sono troppi."""
    letture, apre = [], comando.find("${")
    while apre >= 0 and (chiude := comando.find("}", apre)) >= 0:
        dentro = re.search(r"\$\(|`", valore := comando[apre:chiude])
        if dentro and "\n" in valore[dentro.end():]:
            letture.append(comando[:apre] + comando[chiude + 1:])
        if len(letture) > _VALORI_CHIUSI_PRIMA:
            return None
        apre = comando.find("${", chiude)
    return letture


def _senza_conti_finti(comando):
    """G80f: `$((ls) | sort)` non è un conto: sono due parentesi. Scritte staccate (`$( (ls) | sort)`) le legge così anche chi
    altrimenti si fermerebbe al dubbio. None se sono troppi."""
    if "((" not in comando:
        return []
    finto, letto = _blocchi_della_shell(comando).finto, comando
    for _ in range(_CONTI_FINTI):
        if finto is None:
            return [letto] if letto != comando else []
        dopo = finto + (2 if letto[finto] == "$" else 1)
        letto = f"{letto[:dopo]} {letto[dopo:]}"
        finto = _LettoreDiBlocchi(letto, dentro=False).leggi().finto
    return None


@lru_cache(maxsize=64)
def _dove_finisce_prima(comando):
    """G80d: i modi in più di leggere un comando che ha un testo incorporato dentro `$(…)`: per una shell quel testo può finire
    prima o dopo di dove lo cerca `_blocchi_della_shell`, e quello che viene dopo parte. Il bash nuovo si ferma alla riga che
    comincia con la parola di fine e ha una parentesi chiusa, zsh e dash solo a quella uguale; il bash del Mac alla prima
    parentesi che non torna; per ksh e dash il testo può non cominciare. None se i testi uno dentro l'altro sono troppi."""
    altre = [_senza_conti_finti(comando), _coi_valori_come_testo(comando), _coi_valori_chiusi_prima(comando)]  # G80f
    if None in altre:
        return None
    altre = [lettura for letture in altre for lettura in letture]
    if not _FINE_DUBBIA.search(comando):
        return altre
    if _blocchi_della_shell(comando).troppo:
        return None
    try:
        mac = [_LettoreDelMac(comando, commenti, vuoti).leggi() for commenti in (True, None, False) for vuoti in (False, True)]
    except _NonSiCapisce:
        return None
    letture = [*dict.fromkeys(lettura for lettore in mac if lettore.diverso for lettura in lettore.letture()), _con_il_commento(comando), *altre]
    if _blocchi_della_shell(comando).finisce_prima:
        altri = [_LettoreDiBlocchi(comando, presto=presto).leggi() for presto in (True, None)]
        if any(lettore.troppo for lettore in altri):
            return None
        letture += [lettore.con_i_comandi() for lettore in altri]
    letture += [tradotto for lettura in letture for tradotto in _tradotti_senza_blocchi(lettura)]  # `$'l\'altro'` dopo un testo
    return [lettura for lettura in dict.fromkeys(letture) if not comando.startswith(lettura)]


def _senza_testi_incorporati(comando):
    """Il comando senza i blocchi `<<EOF ... EOF`, che sono testo e non comandi: uno per ogni modo di leggerli."""
    return [senza for senza, _, _ in _letture_dei_blocchi(comando)]


# G80a: i comandi di gh che possono unire, cancellare o cambiare un progetto
_GH_CHE_SCRIVE = re.compile(r"\bgh\b[^\n]*\b(?:merge|repo|alias)\b")


def _dopo_un_blocco_dubbio(comando):
    """G80b: non si capisce dove finisce un testo incorporato, e nel pezzo che viene dopo c'è una parola che cambia i
    rami, le impostazioni o i ganci di git: nel dubbio fermo, come per le virgolette che non si chiudono."""
    if "<<" not in comando:
        return None
    if _blocchi_della_shell(comando).troppo:
        return ("blocca", MOTIVO_CHIARO)
    resto = re.sub(r"[\"'\\]", "", "\n".join(_blocchi_della_shell(comando).resti_dubbi())).lower()
    return ("blocca", MOTIVO_CHIARO) if _PAROLE_PERICOLOSE.search(resto) or _GH_CHE_SCRIVE.search(resto) else None


# ---------------------------------------------------------------------------------------------------------------
# K67: il guardiano legge il comando come un testo. Prima lo pulisce dalle stranezze semplici (virgolette in mezzo
# alle parole, parole davanti al comando, percorso del programma, maiuscole, redirezioni attaccate, separatori), poi
# rilegge come comandi a sé i pezzi annidati (`sh -c`, `eval`, `$(…)`, apici inversi, `env -S`, `find -exec`,
# `xargs`, testi passati a una shell) e, se resta un pezzo che non sa leggere in un invio o in una scrittura delle
# impostazioni o dei ganci di git, si ferma e chiede di scriverlo in chiaro. Questa lettura si aggiunge a quella di
# prima, che resta com'era: basta che una delle due fermi il comando.
# ---------------------------------------------------------------------------------------------------------------
_PROFONDITA = 6  # comandi uno dentro l'altro: oltre, nel dubbio fermo
_LUNGHEZZA = 20000  # un comando riletto con i valori delle variabili: oltre, nel dubbio fermo
_RILETTI = 10 * _LUNGHEZZA  # G80d: quanto si rilegge in tutto dopo le righe di fine dubbie: oltre, nel dubbio fermo
_PUNTEGGIATURA = "();<>|&\n"
_DINAMICO = re.compile(r"[$`*?\[{]")
_SEGNAPOSTO = "$__annidato{}__"
_SEGNAPOSTO_TROVA = re.compile(r"\$__annidato(\d+)__")
# dove una shell legge i comandi dall'ingresso (la barra `|`)
_INGRESSO = ("-", "/dev/stdin", "/dev/fd/0", "/proc/self/fd/0")
_ASSEGNA = re.compile(r"[A-Za-z_]\w*=", re.S)
_VARIABILE = re.compile(r"\$\{(\w+)\}|\$(\w+)")
# le variabili che vengono dall'ambiente e non dal comando: si sa dove puntano
_AMBIENTE = {"HOME": "~", "XDG_CONFIG_HOME": "~/.config"}  # `$TMPDIR`: la cartella provvisoria vera, vedi _risolvi
# parole che stanno davanti al comando vero, e quelle che aprono o chiudono un blocco
_DAVANTI = comune.DAVANTI
_DAVANTI_CON_VALORE = {"-u", "-C", "-P", "-n", "-g", "-s", "-k", "--unset", "--chdir", "--signal", "--kill-after",
                       "--adjustment", "--user", "--group"}
_SHELL = {"sh", "bash", "zsh", "dash", "ksh"}
# secondo controllo della PR 964: tutte le shell, anche quelle del Mac fuori dall'elenco (`csh`, `tcsh`) e i nomi
# con il numero (`ksh93`, `bash5.2`)
_NOME_SHELL = re.compile(r"(?:ba|z|da|k|c|tc|a|mk|y|rba|pdk|ok|po)?sh[\d.]*|fish[\d.]*")
# opzioni di una shell che prendono un valore: il valore non è il file da eseguire
_SHELL_CON_VALORE = ("-o", "+o", "-O", "+O", "--rcfile", "--init-file")
# programmi che eseguono un testo come comando: con uno di questi nel comando vale la rete di sicurezza
_ESECUTORI = {"eval", "source", "xargs", "script", "expect", "parallel", "watch", "su", "sudo"}
_INGRESSO_NEL_TESTO = re.compile(r"/dev/+(\./+)*(stdin|fd/)|/proc/[^\s]*fd")
_RETE_GIT = re.compile(r"(?<![\w.-])(git|gh)(?![\w.-])[^;&|\n<>]*")
# G81: la stessa ricerca senza consumare il testo: un secondo `git` nello stesso pezzo si trova anche lui
_RETE_GIT_DENTRO = re.compile(r"(?<![\w.-])(?=((?:git|gh)(?![\w.-])[^;&|\n<>]*))")
# G81: le variabili dell'ambiente che nominano un programma che git (o il suo impaginatore) fa partire
_AMBIENTE_PROGRAMMA = {"GIT_EDITOR", "GIT_SEQUENCE_EDITOR", "GIT_PAGER", "PAGER", "EDITOR", "VISUAL",
                       "GIT_SSH_COMMAND", "GIT_SSH", "GIT_EXTERNAL_DIFF", "GIT_ASKPASS", "SSH_ASKPASS",
                       "GIT_PROXY_COMMAND", "LESSOPEN", "LESSCLOSE"}
_ASSEGNA_PROGRAMMA = re.compile(r"(?<![\w$])(" + "|".join(sorted(_AMBIENTE_PROGRAMMA)) + r")=")
# G81: i sottocomandi di git con un'opzione che vuole un comando da far partire: (opzioni lunghe, lettere corte,
# lettere che vogliono il valore attaccato). `bisect run` e `submodule foreach` a parte: il comando è tutto il resto.
_OPZIONI_PROGRAMMA = {
    "rebase": (("--exec",), "x", ""),
    "difftool": (("--extcmd",), "x", ""),
    "fetch": (("--upload-pack",), "", ""),
    "pull": (("--upload-pack",), "", ""),
    "clone": (("--upload-pack",), "u", ""),
    "ls-remote": (("--upload-pack",), "", ""),
    "push": (("--receive-pack", "--exec"), "", ""),
    "archive": (("--exec",), "", ""),
    "send-email": (("--to-cmd", "--cc-cmd", "--header-cmd", "--smtp-server"), "", ""),
    "grep": (("--open-files-in-pager",), "", "O"),
    "instaweb": (("--httpd", "--browser"), "db", ""),
    "filter-branch": (("--setup", "--env-filter", "--tree-filter", "--index-filter", "--parent-filter",
                       "--msg-filter", "--commit-filter", "--tag-name-filter"), "", ""),
}
_TESTO_IGNOTO = "$__programma_ignoto__"  # un programma che arriva dall'ambiente: non si sa leggere
_SPEGNE_LUCCHETTO = re.compile(r"no-veri|hookspath|git-hooks", re.I)  # git accetta `--no-veri` per `--no-verify`
# `||` non è una barra: dopo `||` conta solo un testo eseguito (`|| $x`, `|| . f`), come dopo `;`
_TESTO_IN_COMANDO = re.compile(r"(?<!\|)\|(?!\|)|<|(?:^|[;&(){}\n]|\|\||\b(?:do|then|else)\s)\s*(?:(?:command|builtin)\s+)*(?:(?:read|awk|source|eval|trap|\.)(?:\s|$)|\$)")
# `git` con le sue opzioni (quelle con un valore a parte: `-C x`, `-c a=b`, `--git-dir x`, …)
_GIT_E_OPZIONI = (r"(?<![\w.-])git(?:\s+(?:(?:-[Cc]|--(?:git-dir|work-tree|namespace|config-env))\s+\S+"
                  r"|--?(?!(?:[Cc]|-(?:git-dir|work-tree|namespace|config-env))\s)[\w-]+(?:=\S+)?))*")
# il nome del comando di git arriva da un testo (`git $(…)`, `` git `…` ``, `git "$@"`) o da `xargs git` senza nome
_GIT_SENZA_NOME = re.compile(_GIT_E_OPZIONI + r"\s+[\"']?[$`]"
                             r"|\bxargs\b[^;&|\n]*?" + _GIT_E_OPZIONI + r"(?:\s*(?:$|[;&|)\n])|\s+(?![a-z-]))",
                             re.I)
_INTERPRETE = re.compile(r"(python|pypy|perl|ruby|node|nodejs)[\d.]*|osascript")  # solo-mac: ok
_OPZIONE_CODICE = re.compile(r"-[A-Za-z]*[ceE]|--eval|--print|-p")
_CODICE_GANCI = re.compile(r"git-hooks|\.git\b.{0,200}?\bhooks\b|hookspath", re.I | re.S)
# K71: il nome intero dell'ultimo pezzo: `.git/config.txt` e `config.json` non sono il file di git
_CODICE_CONFIG = re.compile(r"gitconfig(?![\w.-])|config\.worktree(?![\w.-])|git/config(?![\w.-])"
                            r"|\.git\b.{0,200}?\bconfig(?:\.worktree)?(?![\w.-])", re.I | re.S)
# G57c: i nomi che bastano quando ci si trova già nella cartella dei ganci o in quella di git
_CODICE_DENTRO_I_GANCI = re.compile(r"pre-push", re.I)
# G57d: nella cartella del lucchetto non serve nominarlo: `for f in os.listdir(): os.remove(f)`
_CODICE_CHE_CANCELLA = re.compile(r"\b(?:remove(?:dirs)?|unlink(?:Sync)?|rmtree|rmdir|rm(?:_rf?|Sync)?|File\.delete|(?:os|shutil)\.(?:replace|move)|"
                                  r"renames?(?:Sync)?|truncate(?:Sync)?|write_(?:text|bytes)|writeFile(?:Sync)?|system|popen|subprocess|"
                                  r"spawn|exec\w*)\b", re.I)
_CODICE_DENTRO_GIT = re.compile(r"\bhooks/|\bconfig(?:\.worktree)?\b", re.I)
# i sottocomandi di git che scrivono i rami o le impostazioni
_SOTTO_INVIO = {"push", "send-pack", "http-push"}
_SOTTO_PERICOLOSI = _SOTTO_INVIO | {"config", "update-ref", "symbolic-ref", "branch", "fast-import", "api"}
_PAROLE_PERICOLOSE = re.compile(r"\b(" + "|".join(sorted(_SOTTO_PERICOLOSI)) + r"|hooks|gitconfig)\b")
# G82: i segni che la shell allarga in una parola (graffe e caratteri jolly) e i nomi che non vanno ricomposti
_ALLARGA = re.compile(r"[{*?\[]")
_GRAFFE = re.compile(r"\{([^{},]*,[^{}]*)\}")  # le graffe più interne con una virgola: `{a,b}`
_SEQUENZA = re.compile(r"\{[^{}.]*(?:\.[^{}.]+)*\.\.[^{}]*\}")  # `{a..z}`, `{1..9..2}` (G90: letti una volta sola)
_TETTO_GRAFFE = 256
_TETTO_ANNIDATE = 40  # G80c: graffe in una parola sola
_COMINCIA_UN_NOME = re.compile(r"(?:.*/)?(?:git|gh|gi|g)")
# G82 bis: nella parola del sottocomando contano anche `$` e gli apici inversi: la shell fa sparire o riempie quel
# pezzo e ricompone la parola (`pu$()sh` diventa push). `${DIR}` sono le graffe di una variabile, non da allargare
_RICOMPONE = re.compile(r"[{*?\[$`]")
_VARIABILE_GRAFFE = re.compile(r"\$\{\w+\}")
# i comandi di gh che hanno un sottocomando (`gh pr merge`, `gh repo delete`): lì il nome sono due parole.
# G86, regola severa: si elencano i pochi comandi di UNA parola sola (`gh help reference` li dà senza «### gh <nome>
# <sotto>»), e ogni altra prima parola vale come famiglia: una famiglia nuova di gh (`event`), un altro nome, una
# scorciatoia o un'estensione si leggono con due parole, dalla parte sicura
_GH_SEMPLICI = {"api", "browse", "co", "completion", "copilot", "help", "licenses", "status", "version"}


def _gh_famiglia(nome):
    """G86: la prima parola dopo `gh` è una famiglia (il nome del comando sono due parole) se non è uno dei comandi
    di una parola sola."""
    return nome not in _GH_SEMPLICI


_GH_CON_VALORE = ("-R", "--repo")
# dove git legge le impostazioni (K66) e dove sta il lucchetto (K68), come percorsi
_FILE_CONFIG = re.compile(r"(^|/)\.git/(worktrees/[^/]+/)?config(\.worktree)?$|(^|/)\.?gitconfig$|(^|/)git/config$",
                          re.I)  # G57: sul Mac `.GIT/CONFIG` e `TOOLS/GIT-HOOKS` sono gli stessi file: qui non contano
_CONFIG_DENTRO_GIT = re.compile(r"(\./)?(worktrees/[^/]+/)?config(\.worktree)?", re.I)
_FILE_GANCI = re.compile(r"(^|/)(git-hooks|\.git/hooks)(/|$)", re.I)
_GANCI_DENTRO_GIT = re.compile(r"(\./)?hooks(/|$)", re.I)
_DENTRO_GIT = re.compile(r"(^|/)\.git(/|$)", re.I)  # G57c: la cartella da cui parte il comando
_NOME_GANCIO = re.compile(r"(^|/)((pre|post)-[a-z-]+|applypatch-msg|commit-msg|update|fsmonitor-watchman|"
                          r"push-to-checkout|reference-transaction|sendemail-validate|prepare-commit-msg)$", re.I)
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
# G57: altri programmi che scrivono un file con il nome scritto in un'opzione: (opzioni lunghe, lettere corte)
_USCITE = {
    **dict.fromkeys(("patch", "gpatch"), (("--output", "--directory", "--reject-file"), "odr")),
    **dict.fromkeys(("cp", "mv", "ln", "install", "gcp", "gmv", "gln", "ginstall"), (("--target-directory",), "t")),
    **dict.fromkeys(("tar", "gtar", "bsdtar"), (("--directory", "--cd"), "C")),
    "sort": (("--output",), "o"), "shuf": (("--output",), "o"), "curl": (("--output", "--output-dir"), "o"),
    "wget": (("--output-document", "--output-file", "--directory-prefix"), "OoP"),
}
_USCITE_DI_GIT = {"archive": (("--output",), "o"), "format-patch": (("--output", "--output-directory"), "o")}
# G57: programmi che cambiano il file che si nomina, dovunque sia scritto, e quelli che scrivono dove ci si trova
_CAMBIANO_IL_FILE = {"patch", "gpatch", "ed", "red", "ex", "vi", "vim", "nvim", "unzip", "cpio", "sponge", "setfacl", "chgrp"}
_SCRIVONO_QUI = {"patch", "gpatch", "tar", "gtar", "bsdtar", "unzip", "cpio", "curl", "wget"}
_PATCH_CON_VALORE = ("-i", "-p", "-d", "-F", "-D", "-o", "-r", "-B", "-Y", "-z", "-V", "-g", "--input", "--strip",
                     "--directory", "--fuzz", "--ifdef", "--output", "--reject-file", "--prefix", "--suffix")
# G57: i comandi di git che possono nominare il lucchetto senza cambiarlo (leggono, salvano, o prendono nomi di rami).
# Tutti gli altri (checkout, restore, reset, stash, apply, un nome nuovo, una scorciatoia) no
_GIT_NON_RIMETTONO = set("""add stage commit status show diff log blame annotate grep cat-file ls-files ls-tree rev-parse
    rev-list hash-object shortlog whatchanged diff-tree diff-index diff-files range-diff merge-base merge-tree
    name-rev describe check-ignore check-attr for-each-ref show-ref archive format-patch branch tag switch fetch pull push
    merge rebase cherry-pick revert remote notes reflog help""".split())
# quelli che cambiano i file della cartella dove ci si trova, anche senza nominarli
_GIT_CAMBIANO_QUI = {"checkout", "restore", "reset", "stash", "apply", "am", "clean", "checkout-index", "read-tree",
                     "update-index", "merge-file"}
_SENZA_PERCORSI = ("-b", "-B", "--orphan", "--hard", "--soft", "--keep", "--merge")  # qui git non accetta dei file
_VERSIONE_DI_OGGI = ("head", "@")  # il commit su cui si lavora: il lucchetto che contiene è quello di adesso
# `:(top,icase)x`, `:/x`, `:!x`: i segni che git accetta davanti a un percorso
_SEGNI_DEL_PERCORSO = re.compile(r":(?:\(([^)]*)\)|([/!^]*):?)")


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


_FINO_AL_ROVESCIO = re.compile(r"(?:[^\\`]|\\.)*", re.S)


def _chiusura_della_shell(testo, inizio):
    """G80a: come `_chiusura`, ma una parentesi fra apici, dietro una barra, in un commento o in un `case` non conta. Se non si
    capisce dove finisce, si guarda tutto quello che viene dopo. Un apice rovescio dietro una barra ne apre un altro più
    interno: non chiude."""
    if testo[inizio] == "`":
        return _FINO_AL_ROVESCIO.match(testo, inizio + 1).end()
    fine = _chiusura(testo, inizio)
    if not re.search(r"[\"'`\\#]|\bcase\b", testo[inizio:fine]):
        return fine
    della_shell = _LettoreDiBlocchi(testo, dentro=False).chiusura(inizio)
    return len(testo) if della_shell is None else della_shell


class _Flusso(str):
    """Il comando dentro `<(…)` o `>(…)`: al suo posto la shell mette un nome di file come `/dev/fd/63`."""


class _Conto(str):
    """G80c: un conto, `$((…))`: quello che ha dentro non è un comando (i `$(…)` che contiene sì)."""


_FORMA_DI_CONTO = re.compile(r"\([^;&\"'`\\\n#]*\)")


def _e_un_conto(interno):
    """G80c: vero se l'interno di `$(…)` è un conto e basta: una parentesi sola, aperta all'inizio e chiusa in fondo, senza
    niente che possa separare due comandi. Nel dubbio no: `$((a); (b))` sono comandi."""
    return _FORMA_DI_CONTO.fullmatch(interno) is not None and _chiusura("$" + interno, 0) == len(interno)


def _segna_conto(segno, interno):
    """G80c: l'interno di `$(…)` come `_Conto`, se lo è. Fra apici inversi un conto non c'è."""
    return _Conto(interno) if segno == "$" and _e_un_conto(interno) else interno


# G80d: dove comincia un conto: `$((`, `((`, `$[`, l'indice di `a[…]=`, di `a=([…]=` e di `${a[…]}`, la parte dopo i due
# punti di `${a:…}`, anche con un segno al posto del nome (`${@:…}`) o con un indice (`${a[0]:…}`)
_APRE_UN_CONTO = re.compile(r"\$?\(\(|\$\[|(?<=[\w\s(\]])\[|\$\{[#!]?(?:\w+|[@*?$!#-])(?:\[[^][\n]{0,40}\])?:(?![-=+?])")
_FATICA = 200_000  # quanti segni si possono rileggere, oltre a nove volte il testo, per cercare i conti
_CHIUDE_UN_CONTO = {"(": ")", "[": "]", ":": "}"}
_PEZZO_DI_CONTO = _pezzi(r"\\.", r"\$\((?!\()", r"[^\\$`()\[\]{}]+")


def _chiusura_con_i_casi(testo, inizio):
    """G80f: come `_chiusura`, ma la parentesi di `case x in x)` non conta."""
    return _chiusura(_coi_casi_in_bianco(testo), inizio)


@lru_cache(maxsize=8)
def _coi_casi_in_bianco(testo):
    return _MODELLO.sub(lambda m: re.sub(r"\($", " ", m[1]) + " " * (m.end() - m.end(1)), testo) if "case" in testo else testo


class _TroppiConti(Exception):
    """G80d: troppi conti aperti uno dentro l'altro per cercare dove finisce ognuno."""


@lru_cache(maxsize=64)
def _conti(testo):
    """G80d: dove comincia e dove finisce ogni conto del testo che ha un segno che altrove nasconde quello che segue (un
    cancelletto, un apostrofo o un testo incorporato). `((ls) | sort)` non è un conto: sono due parentesi. None se cercarli
    costa troppo."""
    if not re.search("[#']|<<", testo):
        return {}
    conti, ultimi, resta = {}, {segno: testo.rfind(chiude) for segno, chiude in _CHIUDE_UN_CONTO.items()}, _FATICA + 9 * len(testo)
    for apre in _APRE_UN_CONTO.finditer(testo):
        if ultimi[apre.group()[-1]] < apre.end():
            continue
        try:
            # se non capisce un comando scritto lì dentro conta le parentesi
            for chiusura in (_chiusura_della_shell, _chiusura, _chiusura_con_i_casi):
                fine, resta = _fine_di_un_conto(testo, apre, chiusura, resta)
                if fine:
                    break
        except _TroppiConti:
            return None
        if fine and re.search("[#']|<<", testo[apre.start():fine]):
            conti[apre.start()] = fine
    return conti


def _fine_del_conto(testo, inizio):
    """G80d: dove finisce il conto che comincia a `inizio`, se c'è (vedi `_conti`)."""
    return (_conti(testo) or {}).get(inizio)


def _fine_di_un_conto(testo, apre, chiusura, resta):
    """G80d: (dove finisce il conto, o None se non lo è; quanta fatica resta). Lì dentro un `#` non comincia un commento, e per
    molte shell un apostrofo è un segno come gli altri."""
    segno, livello, i = apre.group()[-1], 0, apre.end()
    chiude = _CHIUDE_UN_CONTO[segno]
    while i < len(testo):
        pezzo, prima = _PEZZO_DI_CONTO.match(testo, i).group(), i
        if pezzo == chiude and not livello:
            return _se_e_un_conto(testo, apre, i), resta
        livello += {segno: 1, chiude: -1}.get(pezzo, 0)
        i = chiusura(testo, i) + 1 if pezzo in ("$(", "`") else i + len(pezzo)
        resta -= i - prima + 5
        if resta < 0:
            raise _TroppiConti
    return None, resta


def _comandi_del_conto(conto):
    """G80d: i comandi che la shell può lanciare in un conto: ogni `$(…)` e ogni testo fra apici rovesci."""
    comandi, fuori_da = [], 0
    for trovato in re.finditer(r"\\.|\$\(|`", conto, re.S):
        inizio, segno = trovato.start(), trovato.group()
        if segno[0] == "\\" or inizio < fuori_da:
            continue
        fuori_da = _chiusura_della_shell(conto, inizio)
        interno = conto[trovato.end():fuori_da]
        if interno.startswith("("):  # G80f: un conto in un conto: anche i comandi scritti lì dentro si guardano uno per uno
            fuori_da = trovato.end()
        comandi += dict.fromkeys((interno, _senza_barre(interno) if segno == "`" else interno))
    return comandi


def _se_e_un_conto(testo, apre, chiude):
    """G80d: il segno in `chiude` chiude davvero un conto aperto con `apre`? Ritorna dove si riprende, o None."""
    segni, prima = apre.group(), testo[apre.start() - 1:apre.start()]
    if segni.endswith("("):
        return chiude + 2 if testo.startswith("))", chiude) else None
    if segni != "[" or re.match(r"\+?=", testo[chiude + 1:chiude + 3]):
        return chiude + 1
    # un indice letto (`${a[…]}`): conta solo se lancia un comando; `[ -f x ]` e `*.[ch]` no
    return chiude + 1 if prima.strip(" \t\n(") and re.search(r"\$\(|`", testo[apre.end():chiude]) else None


def _annidati(testo, chiusura=_chiusura):
    """Toglie `$(…)`, gli apici inversi, `<(…)` e `>(…)` (non quelli tra apici): ritorna (testo con un segnaposto al
    loro posto, comandi che c'erano dentro). Il segnaposto comincia con `$`: per il guardiano è un pezzo da non
    fidarsi."""
    fuori, dentro, i, singolo, doppio = [], [], 0, False, False
    della_shell = chiusura is not _chiusura  # G80a: la lettura nuova; quella di prima resta com'era
    while i < len(testo):
        c = testo[i]
        conto = della_shell and not singolo and _conto_che_comincia(testo, i)
        if conto:  # G80d: `((i <<= 1))` da solo è un conto e basta: non lancia quello che c'è scritto
            fuori.append("x=" * (c == "(") + _SEGNAPOSTO.format(len(dentro)))
            dentro += [_Conto(conto[2:]), *_comandi_del_conto(conto[1:])]
            i += len(conto)
            continue
        if not singolo and (c == "\\" or (della_shell and testo.startswith("$$", i))):
            fuori.append(testo[i:i + 2])
            i += 2
            continue
        if c == "'" and not doppio:
            singolo = not singolo
        elif c == '"' and not singolo:
            doppio = not doppio
        elif not singolo and (testo.startswith("$(", i) or c == "`" or (
                not doppio and testo.startswith(("<(", ">("), i))):
            fine = chiusura(testo, i)
            interno = testo[i + (1 if c == "`" else 2):fine]
            # `tee >(sh)`: quello che sta dentro `>(…)` legge da un altro comando, come dopo una barra
            interno = _segna_conto(c, interno)
            dentro.append(_Flusso(f"cat | {interno}" if c == ">" else interno) if c in "<>" else interno)
            fuori.append(_SEGNAPOSTO.format(len(dentro) - 1))
            if della_shell and c == "`":
                dentro += _altri_modi_fra_rovesci(interno, doppio)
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
    return {"parole": [], "scritture": [], "ingressi": [], "testo_incorporato": False, "da_pipe": da_pipe,
            "letti": [], "zitto": False,  # G96c: i file letti con `<`; vero se la stampa si butta via (`>/dev/null`)
            "riga": [], "fino": 0, "prima_della_barra": None, "segno": "", "poi": ""}  # G57d, vedi `_prossimo_segmento`


def _segna_il_canale(segmento, segno, canale, file):
    """G96c: `< file` è un file letto; `> /dev/null` butta via la stampa del comando."""
    segmento["letti"] += [file] if segno == "<" else []
    if segno.endswith("&") and not re.fullmatch(r"[012]-?|-", file):  # G80e: `<&9`, `<&$Z`: se il canale non è aperto il comando non parte
        segmento["canale_dubbio"] = True
    segmento["zitto"] = segmento["zitto"] or (">" in segno and canale == "1" and file == "/dev/null")


# G57d: `\\(`, `\\)` e `\\;`, da soli fra due spazi, sono parole per `find` e non segni della shell
_SEGNI_DI_FIND = {"(": "\x02a", ")": "\x02c", ";": "\x02p"}
_SEGNI_LETTI = {segno: scritto for scritto, segno in _SEGNI_DI_FIND.items()}
_PAROLA_CON_APICI = re.compile(r"\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"", re.S)


def _con_i_segni_di_find(testo):
    """G57d: il testo con un segnaposto dove una parentesi o un punto e virgola è una parola di `find`."""
    def segna(trovato):
        intorno = testo[max(trovato.start() - 1, 0):trovato.start()] + testo[trovato.end():trovato.end() + 1]
        return trovato.group() if intorno.strip() else _SEGNI_DI_FIND.get(trovato.group().strip("\\'\""), trovato.group())

    return _PAROLA_CON_APICI.sub(segna, testo) if "find" in testo else testo


def _e_una_parola(gettone):
    """Una parola del comando, non un segno della shell né (G57d) una parentesi di `find`."""
    return gettone not in _SEGNI_LETTI and (not gettone or any(c not in _PUNTEGGIATURA for c in gettone))


def _prossimo_segmento(attuale, segno):
    """Il pezzo che comincia dopo `segno`. G57d: `riga` sono le parole del comando semplice per intero, anche quando una
    parentesi di `find` lo divide in più pezzi, e `fino` dove finisce questo pezzo; `prima_della_barra` è la riga che gli passa
    i nomi con `|`, insieme a quella prima ancora; `segno` e `poi` i segni che ha davanti e dopo."""
    attuale["fino"] = len(attuale["riga"])
    prossimo = _nuovo_segmento(segno in ("|", "|&"))
    if segno not in _SEGNI_LETTI:
        attuale["poi"] = prossimo["segno"] = segno
    if segno in _SEGNI_LETTI:
        attuale["riga"].append(_SEGNI_LETTI[segno])
        prossimo.update(riga=attuale["riga"], prima_della_barra=attuale["prima_della_barra"])
    elif "|" in segno and "||" not in segno:
        prossimo["prima_della_barra"] = (attuale["riga"], attuale["prima_della_barra"])
    return prossimo


def _segmenti(testo):
    """Il comando pulito, a pezzi: le parole, i file scritti con `>`, i testi dati in ingresso (`<<<`, `<<`)."""
    gettoni, segmenti = _gettoni(_con_i_segni_di_find(testo)), []
    attuale, i = _nuovo_segmento(False), 0
    while i < len(gettoni):
        g = gettoni[i]
        if _e_una_parola(g):
            attuale["parole"].append(g)
            attuale["riga"].append(g)
            i += 1
            continue
        if ("<" in g or ">" in g) and "(" not in g and ")" not in g:
            prossimo = gettoni[i + 1] if i + 1 < len(gettoni) else ""
            canale = "1"
            if attuale["parole"] and attuale["parole"][-1].isdigit():
                canale = attuale["parole"].pop()  # `2>`: il numero è il canale, non una parola del comando
                attuale["riga"].pop()
            _segna_il_canale(attuale, g, canale, prossimo)
            if ">" in g and not (g.endswith("&") and (prossimo.isdigit() or prossimo == "-")):
                attuale["scritture"].append(prossimo)
            elif g == "<<<":
                attuale["ingressi"].append(prossimo)
            elif "<<" in g:
                attuale["testo_incorporato"] = True
            i += 2
            continue
        segmenti.append(attuale)
        attuale = _prossimo_segmento(attuale, g)
        i += 1
    _prossimo_segmento(attuale, "")
    segmenti.append(attuale)
    return segmenti


class _TroppoLungo(Exception):
    """G80d: una parola che con i valori delle variabili diventa lunghissima. La prende `_giudizi`, e il comando è fermo."""


def _risolvi(parola, variabili, annidati, flussi=True):
    """Mette al posto di `$NOME` quello che il comando stesso ci ha scritto (`D=.git`), dove punta una variabile
    dell'ambiente (`$HOME`), per `$(mktemp …)` una cartella provvisoria e, con `flussi`, per `<(…)` e `>(…)` il file
    che la shell ci mette. Il resto resta com'è. G80d: se con i valori la parola diventa lunghissima ci si
    ferma: con `X=$X$X` scritto tante volte non si finirebbe mai."""
    def sostituisci(trovato):
        nome = trovato.group(1) or trovato.group(2)
        if nome in variabili:
            return variabili[nome]
        if nome in _AMBIENTE:
            return _AMBIENTE[nome]
        if nome == "TMPDIR":
            return tempfile.gettempdir()
        numero = re.fullmatch(r"__annidato(\d+)__", nome)
        if numero and int(numero.group(1)) >= len(annidati):  # un segnaposto che non viene da questo comando
            return trovato.group(0)
        if numero and flussi and isinstance(annidati[int(numero.group(1))], _Flusso):
            return "/dev/fd/63"
        if numero and "mktemp" in annidati[int(numero.group(1))]:
            return os.path.join(tempfile.gettempdir(), "provvisoria")
        return trovato.group(0)

    for _ in range(3):
        parola = _tilde_in_variabile(parola, variabili)
        _se_ci_sta(parola, sostituisci)
        parola = _VARIABILE.sub(sostituisci, parola)
    return parola


def _se_ci_sta(parola, sostituisci):
    """G80d: si ferma se la parola, con i valori al loro posto, diventa lunghissima."""
    if sum(len(sostituisci(trovato)) for trovato in _VARIABILE.finditer(parola)) > 10 * _LUNGHEZZA:
        raise _TroppoLungo


_TILDE_DI_CARTELLA = re.compile(r"~([+-]?\d+|[+-]|[A-Za-z_]\w*)(?=/|$)")
_CARTELLE_DELLA_TILDE = {"+": "PWD", "-": "OLDPWD"}


def _tilde_in_variabile(parola, variabili):
    """G57d: `~+` (la cartella di adesso), `~-` (quella di prima) e `~1` (una messa da parte con `pushd`) scritte come la
    variabile che dice la stessa cosa: un pezzo che non si legge. In zsh `~D` è il valore di `$D`."""
    trovato = _TILDE_DI_CARTELLA.match(parola)
    if not trovato:
        return parola
    nome = trovato.group(1)
    if nome[0].isalpha() or nome[0] == "_":
        return "${" + nome + "}" + parola[trovato.end():] if nome in variabili else parola
    return "${" + _CARTELLE_DELLA_TILDE.get(nome, "DIRSTACK") + "}" + parola[trovato.end():]


def _come_regex(percorso):
    """`$D/config` diventa `.*/config`, `c?nfig` diventa `c.nfig`: cosa PUÒ essere il percorso. G57: i pezzi attaccati
    (`$A$A$A`, `*?*`) diventano uno solo, che dice la stessa cosa: tanti `.*` in fila non finivano mai."""
    def unito(trovato):
        uno = trovato.group().count("\1")
        return f".{{{uno}}}" + (".*" if "\0" in trovato.group() else "")

    segnato = _PEZZO_DINAMICO.sub(lambda m: "\1" if m.group()[0] in "?[" else "\0", re.sub("[\0\1]", "", percorso))
    return "".join(re.escape(p) if p[:1] not in ("\0", "\1") else re.sub("[\0\1]+", unito, p)
                   for p in re.split("([\0\1]+)", segnato))


def _visto_da_qui(percorso, dove):
    """G57c: lo stesso percorso scritto partendo dalla cartella dove ci si trova, e senza la barra in fondo (`*/g*/`)."""
    altri = [percorso.rstrip("/")] if _DINAMICO.search(percorso) else []
    if dove.get("qui") and not percorso.startswith(("/", "~", "$")):
        intero = _unisci(dove["qui"], percorso)
        # con un pezzo che non si legge: `g*/pre-push` da `tools` è `tools/g*/pre-push`
        altri.append(re.sub(r".*/(?=(?:tools|\.git)/)", "", intero, flags=re.I) if _DINAMICO.search(percorso) else intero)
    return altri


def _unisci(cartella, percorso):
    """G57c: dove porta `percorso` partendo da `cartella`; None se la cartella non si sa."""
    if percorso.startswith(("/", "~")):
        return os.path.normpath(percorso)
    return None if cartella is None else os.path.normpath(os.path.join(cartella, percorso))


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
        # G57: `$PWD/tools/git-hooks`: il lucchetto è scritto, davanti c'è solo un pezzo che non si sa leggere
        return MOTIVO_CHIARO if any((_FILE_GANCI.search(percorso), *(re.fullmatch(regola, e, re.I) for e in esempi))) else None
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


def _giudica_file(bersaglio, dove, config=True):
    """G57c: come `_giudica_bersaglio`; se si sa in quale cartella ci si trova (`dove["qui"]`), il file si giudica anche con il
    suo percorso intero."""
    letture = (bersaglio, *_visto_da_qui(bersaglio, dove))
    return next(filter(None, (_giudica_bersaglio(p, dove, config) for p in letture)), None)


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


def _e_shell(nome):
    """`sh`, `bash`, `zsh`, `csh`, `tcsh`, `fish`, `ksh93`, …: il nome (già senza percorso e in minuscolo) è una shell."""
    return nome in _SHELL or _NOME_SHELL.fullmatch(nome) is not None


def _e_esecutore(parola):
    """Una parola che esegue un testo come comando: una shell, `eval`, `xargs`, un interprete, `/dev/stdin`."""
    nome = os.path.basename(parola).lower()
    return (_e_shell(nome) or nome in _ESECUTORI or _INTERPRETE.fullmatch(nome) is not None
            or _INGRESSO_NEL_TESTO.search(parola) is not None)


def _programmi_nelle_impostazioni(opzioni, parole):
    """G81: i programmi scritti nelle impostazioni passate a git sulla riga (`-c core.pager=…`, `--config-env=…`)."""
    testi = []
    for i, parola in enumerate(opzioni):
        prossima = parole[i + 1] if i + 1 < len(parole) else ""
        if parola == "-c" or parola.startswith("-c") and "=" in parola:
            chiave, uguale, valore = (prossima if parola == "-c" else parola[2:]).partition("=")
            if uguale and _CHIAVE_PROGRAMMA.fullmatch(chiave):
                testi.append(valore.removeprefix("!"))
        elif parola == "--config-env" or parola.startswith("--config-env="):
            chiave = (prossima if parola == "--config-env" else parola.split("=", 1)[1]).split("=", 1)[0]
            if _CHIAVE_PROGRAMMA.fullmatch(chiave):
                testi.append(_TESTO_IGNOTO)
    return testi


def _valori_delle_opzioni(argomenti, lunghe, corte, attaccate):
    """G81: i valori delle opzioni che vogliono un comando. Anche le forme accorciate (`--exe`), con `=` o staccate,
    e le lettere corte unite (`-ix cmd`, `-xcmd`): nel dubbio si prende il valore."""
    valori = []
    for i, parola in enumerate(argomenti):
        prossima = argomenti[i + 1] if i + 1 < len(argomenti) else ""
        if parola.startswith("--"):
            nome, uguale, valore = parola.partition("=")
            if len(nome) >= 3 and any(intera.startswith(nome) for intera in lunghe):
                valori.append(valore if uguale else prossima)
        elif re.fullmatch(r"-[A-Za-z].*", parola, re.S):
            for j, lettera in enumerate(parola[1:], start=2):
                if lettera in corte or (lettera in attaccate and parola[j:]):
                    valori.append(parola[j:] or prossima)
                    break
    return valori


def _testi_di_git(argomenti):
    """G81: i testi che git fa partire come comandi: le opzioni che vogliono un comando (`rebase --exec`, `difftool -x`,
    `filter-branch --tree-filter`, …), `bisect run …`, `submodule foreach …` e i programmi delle impostazioni passate
    sulla riga. `argomenti` sono le parole dopo `git`."""
    _, inizio = _opzioni_e_resto(argomenti, _GIT_CON_VALORE)
    testi = _programmi_nelle_impostazioni(argomenti[:inizio], argomenti)
    if inizio >= len(argomenti):
        return testi
    sotto, resto = argomenti[inizio].lower(), argomenti[inizio + 1:]
    if sotto == "bisect" and resto[:1] == ["run"]:
        testi.append(shlex.join(resto[1:]))
    elif sotto == "submodule" and "foreach" in resto:
        dopo = resto[resto.index("foreach") + 1:]
        _, salta = _opzioni_e_resto(dopo, ())
        testi.append(" ".join(dopo[salta:]))
    elif sotto in _OPZIONI_PROGRAMMA:
        testi += _valori_delle_opzioni(resto, *_OPZIONI_PROGRAMMA[sotto])
    return testi


def _pezzi_git(testo):
    """G81: ogni pezzo che comincia con `git` o `gh`, fino al separatore, anche quando sta dentro un altro pezzo
    (`git rebase -x git push …` dà due pezzi: il secondo si giudica da solo)."""
    return [trovato.group(1) for trovato in _RETE_GIT_DENTRO.finditer(testo)]


def _git_esegue(pulito):
    """G81: nel testo (virgolette tolte) git fa partire un altro comando, o un programma scritto nell'ambiente."""
    if _ASSEGNA_PROGRAMMA.search(pulito):
        return True
    return any(parole[0] == "git" and _testi_di_git(parole[1:])
               for parole in (pezzo.split() for pezzo in _pezzi_git(pulito)))


def _ha_esecutore(testo):
    """Vero se nel testo (virgolette e barre rovesce tolte) c'è una parola che esegue un testo come comando.
    G81: vale anche un comando di git che ne fa partire un altro (`rebase --exec`, `-c core.pager=…`, …)."""
    pulito = re.sub(r"[\"'\\]", "", testo or "")
    return any(_e_esecutore(p) for p in re.split(r"[\s;|&()<>`$={}]+", pulito) if p) or _git_esegue(pulito)


def _comando_della_shell(argomenti):
    """`sh -c 'testo'`, `bash -lc 'testo'`, `bash -o pipefail -c 'testo'`: il testo, o None."""
    con_c, i = False, 0
    while i < len(argomenti):
        parola = argomenti[i]
        if parola in _SHELL_CON_VALORE:
            i += 2
            continue
        if not parola.startswith(("-", "+")):
            return parola if con_c else None
        con_c = con_c or ("c" in parola[1:] and not parola.startswith("--"))
        i += 1
    return None


def _script_della_shell(argomenti):
    """`bash x.sh`: il file che la shell esegue; None se legge i comandi dall'ingresso (`bash`, `bash -s …`)."""
    i = 0
    while i < len(argomenti):
        parola = argomenti[i]
        if parola in _SHELL_CON_VALORE:
            i += 2
            continue
        if parola == "--":
            return argomenti[i + 1] if i + 1 < len(argomenti) else None
        if parola == "-" or not parola.startswith(("-", "+")):
            return parola
        if not parola.startswith("--") and "s" in parola[1:]:
            return None
        i += 1
    return None


def _legge_comandi(nome, argomenti):
    """Il file che `bash`, `source` o `.` eseguono: `-` se li legge dall'ingresso (la barra `|`), None se il comando
    non esegue un file (`sh -c 'testo'`, ogni altro comando)."""
    if nome in ("source", "."):
        script = argomenti[0] if argomenti else None
    elif _e_shell(nome) and _comando_della_shell(argomenti) is None:
        script = _script_della_shell(argomenti) or "-"
    else:
        return None
    return "-" if script in _INGRESSO else script


def _esegue_l_ingresso(nome, argomenti):
    """Secondo controllo della PR 964: la shell (o `source`) può eseguire il testo che riceve dalla barra, da `<<EOF`
    o da `<<<`. Vero per ogni shell senza `-c`, qualunque cosa venga dopo il suo nome (`bash /dev/./stdin`,
    `bash -O extglob`, `bash x.sh`), e per `sh -c` il cui comando esegue a sua volta un testo (`sh -c sh`)."""
    if nome in ("source", "."):
        return True
    if not _e_shell(nome):
        return False
    dentro = _comando_della_shell(argomenti)
    return dentro is None or _ha_esecutore(dentro)


def _senza_escape(testo):
    """`\\n` e `\\t` si sanno leggere; ogni altra barra rovescia (`\\x75`, `\\165`) no: None."""
    testo = testo.replace("\\n", "\n").replace("\\t", "\t")
    return None if "\\" in testo else testo


def _stampa_printf(argomenti):
    """Quello che stampa `printf formato valori…` con `%s`, `%b` e `%%`; None se c'è altro (`%d`, `-v NOME`)."""
    if argomenti[:1] == ["--"]:
        argomenti = argomenti[1:]
    if not argomenti or argomenti[0].startswith("-"):
        return None
    pezzi, valori = re.split(r"(%%|%[sb]|%)", argomenti[0]), argomenti[1:]
    if "%" in pezzi:
        return None
    stampa, usati, segnaposti = [], 0, sum(p in ("%s", "%b") for p in pezzi)
    while True:
        for pezzo in pezzi:
            if pezzo in ("%s", "%b"):
                valore = valori[usati] if usati < len(valori) else ""
                usati += 1
                pezzo = _senza_escape(valore) if pezzo == "%b" else valore
            else:
                pezzo = "%" if pezzo == "%%" else _senza_escape(pezzo)
            if pezzo is None:
                return None
            stampa.append(pezzo)
        if not segnaposti or usati >= len(valori):  # printf ripete il formato finché ci sono valori
            return "".join(stampa)


def _stampa(parole):
    """Quello che stampano `echo` e `printf`: è il testo che una shell riceve dalla barra `|` o da `$(…)`. None per
    ogni altro comando (`cat file`, `curl`, un blocco tra parentesi): quel testo non si sa leggere."""
    parole, _ = _senza_davanti(list(parole), {"variabili": {}})
    nome = os.path.basename(parole[0]).lower() if parole else ""
    if nome == "printf":
        return _stampa_printf(parole[1:])
    if nome != "echo":
        return None
    inizio = 1
    while inizio < len(parole) and re.fullmatch(r"-[neE]+", parole[inizio]):
        inizio += 1
    return _senza_escape(" ".join(parole[inizio:]))


def _stampa_annidata(indice, stato):
    """Quello che stampa il comando annidato numero `indice` (`$(echo …)`); None se non si sa leggere."""
    if indice >= len(stato["annidati"]):
        return None
    comando = stato["annidati"][indice]
    try:
        segmenti = [] if re.search(r"\$\(|`|[<>]\(", comando) else _segmenti(comando)
    except ValueError:
        segmenti = []
    return _stampa(segmenti[0]["parole"]) if len(segmenti) == 1 else None


def _con_le_stampe(testo, stato):
    """Mette al posto di ogni `$(…)` già tolto quello che stampa; None se uno non si sa leggere (o se la stampa
    contiene a sua volta un segnaposto)."""
    stampe = [_stampa_annidata(int(n), stato) for n in _SEGNAPOSTO_TROVA.findall(testo)]
    if None in stampe:
        return None
    testo = _SEGNAPOSTO_TROVA.sub(lambda _: stampe.pop(0), testo)
    return None if stampe or _SEGNAPOSTO_TROVA.search(testo) else testo


_DOLLARO_CON_LA_BARRA = re.compile(r"\\([$`])")


def _esegui_testo(testo, stato, profondita):
    """Un testo che una shell esegue come comando (`sh -c`, `eval`, la barra `|`, `bash <(…)`): al posto delle
    variabili scritte nel comando e di `$(…)` si mette il loro valore, poi si giudica con le stesse regole. Dentro,
    un comando che è una variabile che non si conosce si ferma: può essere qualunque cosa."""
    scritto = _da_distendere(testo, stato)
    testo = _con_le_stampe(_risolvi(testo, stato["variabili"], stato["annidati"], False), stato)
    if testo is None:
        return ("blocca", MOTIVO_CHIARO)
    prima, stato["eseguito"] = stato.get("eseguito", False), True
    parole, stato["solo_parole"] = stato.get("solo_parole", False), False
    copia = _copia_dello_stato(stato)
    try:
        # G80f: `eval "echo \\"\\$(…)\\""`: fra virgolette la barra davanti al dollaro la toglie già la prima shell
        altri = dict.fromkeys(filter(None, (scritto, _DOLLARO_CON_LA_BARRA.sub(r"\1", testo))))
        return (_decidi(testo, stato, profondita + 1)
                or _primo_fermo([altro for altro in altri if altro != testo], copia, profondita))
    finally:
        stato["eseguito"], stato["solo_parole"] = prima, parole


def _da_distendere(testo, stato):
    """G80c: il testo con le sue variabili ancora al loro posto (`eval '$C'`), se una arriva senza virgolette: messo nel
    testo, il suo valore diventerebbe un altro comando (vedi `_parole_distese`). Altrimenti None."""
    nude = stato.get("fra_apici", set()) | stato.get("nude", set())
    return _con_le_stampe(testo, stato) if nude & _nomi_in(testo) else None


def _espansa_fra_virgolette(parola, stato):
    """G80e: `trap 'rm -f $t ${x:-}' EXIT`: di `parola` cambiano solo espansioni che stanno sempre fra virgolette."""
    cambiano = _nomi_in(parola) & set(stato["variabili"])
    return "espansioni" in stato and bool(cambiano) and cambiano <= set(stato["espansioni"]) - stato["nude"]


def _file_ignoto(percorso, stato):
    """G80e: in un testo fra virgolette spezzato qui (vedi `_parole_lette`) un file di cui non si sa niente (`rm -f $t`) non ferma:
    da solo, `trap 'rm -f $t' EXIT` è libero."""
    return stato.get("fra_virgolette", False) and _solo_una_variabile(percorso)


def _giudica_una_scrittura(percorso, stato):
    """Il motivo per fermare chi scrive in `percorso`, o None."""
    return None if _file_ignoto(percorso, stato) else _giudica_file(percorso, stato["dove"])


def _parole_lette(parole, stato, profondita):
    """`C='git push …'; $C`: una parola con una variabile scritta nel comando diventa il suo valore, e la shell la
    spezza in più parole. Se cambia qualcosa, si giudica di nuovo il comando con i valori; `$(…)` come nome del
    comando diventa quello che stampa. Ritorna ("blocca", motivo), "uguale" se non c'è niente da rileggere, o None."""
    if "espansioni" in stato and _lancia_una_stampa(parole, stato):
        return ("blocca", MOTIVO_CHIARO)
    risolte = [_risolvi(p, stato["variabili"], stato["annidati"]) for p in parole]
    cambiate = [r != p and (i == 0 or any(c.isspace() for c in r)) for i, (p, r) in enumerate(zip(parole, risolte))]
    if _SEGNAPOSTO_TROVA.fullmatch(risolte[0]):
        risolte[0] = _con_le_stampe(risolte[0], stato)
        if risolte[0] is None:
            return ("blocca", MOTIVO_CHIARO)
        cambiate[0] = True
    elif stato.get("eseguito") and _VARIABILE.search(risolte[0]):
        return ("blocca", MOTIVO_CHIARO)
    if not any(cambiate):
        return "uguale"
    # senza virgolette la shell spezza il valore in più parole, con le virgolette no: si giudicano tutte e due
    spezzate = " ".join(r if cambiata else shlex.quote(r) for r, cambiata in zip(risolte, cambiate))
    if len(spezzate) > _LUNGHEZZA:  # `C='$C $C'; $C`: il testo cresce a ogni giro
        return ("blocca", MOTIVO_CHIARO)
    intere = " ".join([risolte[0] if cambiate[0] else shlex.quote(risolte[0]), *map(shlex.quote, risolte[1:])])
    prima, stato["solo_parole"] = stato.get("solo_parole", False), True  # G80c: vedi `_valori_del_comando`
    fuori = stato.get("fra_virgolette", False)
    stato["fra_virgolette"] = fuori or any(cambiata and _espansa_fra_virgolette(p, stato) for p, cambiata in zip(parole, cambiate))
    try:
        return _decidi(spezzate, stato, profondita + 1) or _decidi(intere, stato, profondita + 1)
    finally:
        stato["solo_parole"], stato["fra_virgolette"] = prima, fuori


def _lancia_una_stampa(parole, stato):
    """G80e: il comando, o il testo dato a `eval`, `sh -c` e `source`, è `${C:-ls}`, e C è quello che stampa un comando che non si
    calcola: come `$C`. Cercare un programma (`$(command -v python3)`) non conta."""
    lanciano = parole[0] in ("eval", "source", ".") or _e_shell(os.path.basename(parole[0]))
    for i, trovata in enumerate(map(_VARIABILE.fullmatch, parole if lanciano else parole[:1])):
        letta = stato["espansioni"].get(trovata[1]) if trovata else None
        if letta is None or (i == 0 and trovata[1] not in stato["nude"]) or letta["segno"].strip(":") == "+":
            continue
        if any(_stampa_ignota(valore, stato) for valore in stato["scritti"].get(letta["nome"], ())):
            return True
    return False


def _stampa_ignota(valore, stato):
    """G80e: il valore è quello che stampa un comando che non si calcola, e che non cerca solo un programma."""
    numero = _SEGNAPOSTO_TROVA.fullmatch(valore or "")
    comando = "".join(stato["annidati"][int(numero[1]):][:1]) if numero else ""
    return numero is not None and not _CERCA_UN_PROGRAMMA.fullmatch(comando) and _con_le_stampe(valore, stato) is None


def _parole_distese(parole, stato):
    """G80c: le parole come le riceve il programma quando la variabile, o il `$(…)`, è senza virgolette (`nude`): dentro il
    valore un a capo è uno spazio, e un punto e virgola, un cancelletto o un apice sono lettere come le altre. None se così
    non cambia niente, o se il testo è già fatto con i valori: la shell non li rilegge."""
    if "nude" not in stato or stato.get("solo_parole"):
        return None
    distese, spezza = [], False
    for parola in parole:
        valore = _risolvi(parola, stato["variabili"], stato["annidati"])
        if not stato["nude"] & _nomi_in(parola):
            distese.append(valore)
            continue
        valore = _con_le_stampe(valore, stato) or valore
        spezza = spezza or _DA_SPEZZARE.search(valore) is not None
        # `;;` da solo: una parola qualunque
        distese += ["x" if all(c in _PUNTEGGIATURA for c in pezzo) else pezzo for pezzo in valore.split()]
    return " ".join(map(shlex.quote, distese)) if spezza else None


def _con_i_valori_distesi(testo, copia, stato, profondita):
    """G80c: giudica in più il comando con le `_parole_distese`, su una copia dello stato di prima. Un `cd` fatto così porta
    in un posto possibile in più."""
    if testo is None:
        return None
    copia["solo_parole"] = True
    risultato = _decidi(testo, copia, profondita + 1)
    if "posti" in stato:
        stato["posti"] = stato["posti"] + [posto for posto in copia["posti"] if posto not in stato["posti"]]
    return risultato


def _codice_vietato(argomenti, testi, dove):
    """K67: codice in riga (`python3 -c`, `perl -e`, `node --eval`, un testo `<<EOF`) che nomina un file di
    impostazioni di git o i ganci. G57c: anche con il nome solo, se ci si trova già nella loro cartella."""
    codici = list(testi)
    for i, parola in enumerate(argomenti):
        if _OPZIONE_CODICE.fullmatch(parola) and i + 1 < len(argomenti):
            codici.append(argomenti[i + 1])
        elif parola.startswith(("--eval=", "--print=")):
            codici.append(parola.split("=", 1)[1])
    ganci = [_CODICE_GANCI, *([_CODICE_DENTRO_I_GANCI] if dove["ganci"] else [])]
    impostazioni = [_CODICE_CONFIG, *([_CODICE_DENTRO_GIT] if dove["git"] is True else [])]
    senza_nomi = [_CODICE_CHE_CANCELLA] if dove["ganci"] is True else []  # G57d
    for codice in codici:
        for motivo, regole in ((MOTIVO_GANCI, ganci), (MOTIVO_TUTTI, impostazioni), (MOTIVO_SENZA_NOMI, senza_nomi)):
            if any(regola.search(codice) for regola in regole):
                return motivo
    return None


_API_NEL_CODICE = re.compile(r"api\.github\.com", re.I)
# un modo di scrivere: il metodo come testo, la funzione che porta il suo nome, un corpo passato alla funzione
_SCRIVE_NEL_CODICE = re.compile(r"[\"'](?:PATCH|PUT|POST|DELETE)[\"']|\b(?:PATCH|PUT|POST|DELETE)\s*=>|\.(?:patch|put|post|delete)\s*\("
                                r"|HTTP::(?:Patch|Put|Post|Delete)\b|[(,{]\s*[\"']?(?:data|json|body|content)[\"']?\s*[=:](?!=)", re.I)


def _codice_a_github(nome, argomenti, testi):
    """K99a: un altro linguaggio che scrive su api.github.com senza passare da gh (`python3 -c`, `node -e`, un testo `<<E`)."""
    codice = "\n".join((*argomenti, *testi)) if _INTERPRETE.fullmatch(nome) or _ALTRI_LINGUAGGI.fullmatch(nome) else ""
    return MOTIVO_CHIAVE if _API_NEL_CODICE.search(codice) and _SCRIVE_NEL_CODICE.search(codice) else None


def _motivo_dall_ingresso(nome, argomenti, segmento):
    """K99a: `… | http api.github.com/x`: httpie manda quello che riceve dalla barra, da `<` o da `<<E`, e il metodo diventa POST.
    `unbuffer gh repo edit` dà un terminale a gh, che fa le domande."""
    if nome == "unbuffer":
        return MOTIVO_PUBBLICO if _SENZA_OPZIONI.search(" ".join(argomenti)) else None
    riceve = segmento["da_pipe"] or segmento["ingressi"] or segmento["letti"] or segmento["testo_incorporato"]
    legge = {"--ignore-stdin", "-I", "GET", "HEAD"} & set(argomenti)
    scrive = nome in ("http", "https", "xh", "xhs") and riceve and not legge
    return MOTIVO_CHIAVE if scrive and any("github" in _indirizzo_api(p).lower() for p in argomenti) else None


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
    elif nome in ("sed", "perl", "gsed", "ruby") and any(
            p.startswith("--in-place") or (re.fullmatch(r"-[A-Za-hj-z]*i\S*", p) is not None) for p in argomenti):
        scritti = nomi
    if nome in _TOCCA_GANCI:
        toccati = nomi
    elif nome in ("patch", "gpatch"):
        toccati = _file_di_patch(argomenti)
    elif nome == "git" and argomenti[:1] in (["rm"], ["mv"]):
        toccati = [p for p in argomenti[1:] if not p.startswith("-")]
    return scritti, toccati


def _altri_bersagli(nome, argomenti):
    """G57: gli altri file che il comando può scrivere: quelli scritti in un'opzione (`sort -o`, `cp -t`, `git diff
    --output=…`), quelli che cambia un programma come `patch` o `ed`, la cartella dove ci si trova, e la copia di una
    cartella `git-hooks` messa dentro `tools`."""
    nomi = [p for p in argomenti if not p.startswith("-")]
    altri = nomi if nome in _CAMBIANO_IL_FILE else []
    if nome == "git":
        _, inizio = _opzioni_e_resto(argomenti, _GIT_CON_VALORE)
        sotto = "".join(argomenti[inizio:inizio + 1]).lower()
        return _valori_delle_opzioni(argomenti[inizio + 1:], *_USCITE_DI_GIT.get(sotto, (("--output",), "")), "")
    if nome in _USCITE:
        altri = altri + _valori_delle_opzioni(argomenti, *_USCITE[nome], "")
    if nome.endswith("tar") and (re.match(r"[A-Za-z]*x", "".join(argomenti[:1]))
                                 or any(re.match(r"-[A-Za-z]*x|--(?:ex|ge)", p) for p in argomenti)):
        altri = altri + nomi
    if nome in _SCRIVE_ULTIMO or nome == "mv":
        copie = [f"{nomi[-1]}/{os.path.basename(p.rstrip('/'))}" for p in nomi[:-1]]
        altri = altri + [c for c in copie if re.search(r"(^|/)tools/+git-hooks$", c, re.I)]
    return altri + (["."] if nome in _SCRIVONO_QUI else [])


def _file_di_patch(argomenti):
    """G57: il file che `patch` cambia: la prima parola che non è un'opzione né il suo valore."""
    nomi = [p for prima, p in zip(["", *argomenti], argomenti) if not p.startswith("-") and prima not in _PATCH_CON_VALORE]
    return nomi[:1]


def _solo_una_variabile(percorso):
    """G57: il percorso è tutto un pezzo che non si sa leggere (`$F`, `$D/$F`): non dice niente del lucchetto."""
    return _DINAMICO.search(percorso) is not None and not _PEZZO_DINAMICO.sub("", percorso).strip("./")


def _percorso_di_git(parola):
    """G57: la parola senza i segni che git accetta davanti a un percorso (`:/x`, `:(icase)x`) e senza le barre rovesce;
    None se è un percorso da saltare (`:!x`)."""
    trovato = _SEGNI_DEL_PERCORSO.match(parola)
    if not trovato:
        return parola.replace("\\", "")
    lunghi, corti = trovato.group(1) or "", trovato.group(2) or ""
    return None if "exclude" in lunghi or re.search(r"[!^]", corti) else parola[trovato.end():].replace("\\", "")


_JOLLY = re.compile(r"[*?\[]")
_POSTI_DEL_LUCCHETTO = ("tools", "tools/git-hooks", "tools/git-hooks/pre-push", "git-hooks", "git-hooks/pre-push")


def _puo_coprire(percorso):
    """G57c: un percorso con un pezzo che non si legge (`tool?`, `*/`, `[t]ools`, `../g*`) può essere la cartella del
    lucchetto o una che lo contiene. Uno che comincia con una cartella vera (`/x/t*`) si guarda sul disco."""
    if not _DINAMICO.search(percorso):  # `$D/../tools`
        return _copre_i_ganci(percorso)
    percorso = os.path.expanduser(_percorso_pulito(percorso).rstrip("/"))
    regola = _come_regex(re.sub(r"^(?:\.{1,2}/)+", "", percorso))
    radice = percorso[:_DINAMICO.search(percorso).start()].rpartition("/")[0]
    veri = [os.path.join(r, p) for r in (radice, _RADICE) for p in _POSTI_DEL_LUCCHETTO if r.startswith("/")]
    veri = [p for p in veri if os.path.exists(p)]
    return any(re.fullmatch(regola, posto, re.I) for posto in ("/a/tools", *_POSTI_DEL_LUCCHETTO, *veri))


def _copre_i_ganci(percorso):
    """G57: una cartella che contiene il lucchetto: tutto il progetto (`.`, `..`, niente) o `tools` (anche `$PWD/tools`)."""
    if _DINAMICO.search(percorso):
        if _solo_una_variabile(percorso) and not _JOLLY.search(percorso):
            return False
        return any(_puo_coprire(p) for p in (percorso, os.path.normpath(percorso)))
    intero = os.path.expanduser(percorso)
    if intero.startswith("/"):
        return any(os.path.isdir(os.path.join(intero, *pezzi)) for pezzi in (("tools", "git-hooks"), ("git-hooks",)))
    return re.fullmatch(r"(?:\.\./)*(?:\.{1,2}|tools)", os.path.normpath(percorso), re.I) is not None


def _dove_lavora_git(globali, stato):
    """G57: la cartella di lavoro dopo `git -C x`, `--work-tree=x` o `GIT_WORK_TREE=x`, scritta come `stato["dove"]`."""
    dove = stato["dove"]
    cartelle = [_risolvi(stato["variabili"].get("GIT_WORK_TREE", "."), stato["variabili"], stato["annidati"])]
    for prima, parola in zip(["", *globali], globali):
        cartelle += [parola] if prima in ("-C", "--work-tree") else []
        cartelle += [parola.split("=", 1)[1]] if parola.startswith("--work-tree=") else []
    for cartella in cartelle:
        if _FILE_GANCI.search(_percorso_pulito(cartella)):
            dove = {"git": False, "ganci": True}
        elif _DINAMICO.search(cartella):
            dove = {**dove, "ganci": dove["ganci"] or "forse"}
        elif os.path.normpath(cartella) != ".":
            dove = {"git": False, "ganci": False}
    qui = stato["dove"].get("qui")
    for cartella in cartelle:
        qui = None if _DINAMICO.search(cartella) else _unisci(qui, cartella)
    return _con_il_posto(dove, qui, stato["dove"])


# G80f: le cartelle dove ci si può trovare, scritte partendo da quella della sessione (None: non si sa), quelle di prima (`cd -`)
# e tutte quelle dove si è passati
_VIE = ("vie", "vie_prima", "viste")
_SENZA_VIE = {"vie": (".",), "vie_prima": (".",), "viste": ()}  # G80e: finché non c'è un `cd`


def _con_il_posto(dove, qui, prima):
    """G57c: `dove` con la cartella in cui ci si trova davvero (`qui`, None se non si sa): se è del lucchetto o di git conta
    anche lei. `passati` ricorda in quali delle due si è già stati, `prima` compresa; `veniva` la cartella di prima."""
    ganci, git = (qui is not None and regola.search(qui) is not None for regola in (_FILE_GANCI, _DENTRO_GIT))
    return {"git": git or dove["git"], "ganci": ganci or dove["ganci"], "qui": qui, "veniva": prima.get("qui"),
            # G57d: il lucchetto è qui, o in una cartella dentro; e la cartella da cui la sessione è partita
            "sopra": qui is None or bool(_lucchetto_sotto(qui, (qui, prima.get("inizio")))), "inizio": prima.get("inizio") or qui,
            "passati": {*prima.get("passati", ()), *(k for k in ("git", "ganci") if prima[k] is True)},
            **{k: prima[k] for k in (*_VIE, "partenza") if k in prima}}


def _da_dove_parte(cartella):
    """G57c: la cartella da cui parte la sessione (`cwd` dell'evento), scritta come `stato["dove"]`. Se non arriva può essere
    anche quella del lucchetto."""
    if not cartella:
        return {"git": "forse", "ganci": "forse", "qui": None}
    altrove = {"git": False, "ganci": False}
    intera = os.path.realpath(cartella)
    return {**_con_il_posto(_con_il_posto(altrove, os.path.normpath(cartella), altrove), intera, altrove), "partenza": intera}


def _nomina_i_ganci(parole, dove):
    """G57: una delle parole è un file del lucchetto, anche dentro un'opzione (`--directory=…`) o dopo una virgola
    (`--cacheinfo modo,sha,file`)."""
    pezzi = [pezzo for p in parole for pezzo in (p.split("=", 1)[-1] if p.startswith("-") else p).split(",")]
    percorsi = [_percorso_pulito(p) for p in map(_percorso_di_git, pezzi) if p]
    return any(_FILE_GANCI.search(p) or (dove["ganci"] and os.path.basename(p).lower() == "pre-push") for p in percorsi)


def _presi_da_un_commit(sotto, resto, da_xargs):
    """G57: (commit, percorsi) di `git checkout <commit> -- file`, `git restore -s <commit> file`, `git reset <commit> --
    file`; il commit è None se non c'è. Con un nome solo e senza `--` è un ramo, o un file preso da dove si lavora già."""
    ignoti = ["$__percorsi__"] if da_xargs or any(_inizio_di(p, "--pathspec-from-file", "--pathspec-fr") for p in resto) else []
    taglio = resto.index("--") if "--" in resto else len(resto)
    prima, dopo = [p for p in resto[:taglio] if not p.startswith("-")], resto[taglio + 1:]
    if sotto == "restore":
        commit = _valori_delle_opzioni(resto[:taglio], ("--source",), "s", "")
        for scritto in set(commit) & set(prima):
            prima.remove(scritto)  # `-s <commit>` staccato: non è un file
        return "".join(commit[-1:]) or None, prima + dopo + ignoti
    if any(p in _SENZA_PERCORSI for p in resto[:taglio]):
        return None, []
    if not prima and da_xargs and taglio == len(resto):  # `… | xargs git checkout`: arriva tutto da fuori
        return "$__commit__", ignoti
    return "".join(prima[:1]) or None, prima[1:] + dopo + ignoti


def _senza_il_messaggio_di_stash(resto):
    """G57c: `git stash push -m "testo" -- file`: il testo del messaggio non è un file."""
    if resto[:1] != ["push"]:
        return resto
    tenute, i = [], 0
    while i < len(resto) and resto[i] != "--":
        messaggio = resto[i] in ("-m", "--message")
        tenute += [] if messaggio or resto[i].startswith("--message=") else [resto[i]]
        i += 2 if messaggio else 1
    return tenute + resto[i:]


def _rimette_i_ganci(argomenti, stato, da_xargs):
    """G57: un comando di git che rimette, toglie o nasconde una versione del lucchetto. Se il lucchetto è nominato si ferma
    sempre, tranne nei comandi che non lo cambiano; se si prende da un altro commit, anche quando il percorso lo contiene
    (`.`, `tools`) o non si sa leggere (`$F`, `tools/*`)."""
    argomenti = [_risolvi(p, stato["variabili"], stato["annidati"]) for p in argomenti]
    _, inizio = _opzioni_e_resto(argomenti, _GIT_CON_VALORE)
    sotto, resto = "".join(argomenti[inizio:inizio + 1]).lower(), argomenti[inizio + 1:]
    if not sotto or sotto in _GIT_NON_RIMETTONO:
        return None
    if stato.get("piu_avanti") and sotto not in _INTERNI.split():  # `"$X" != tools/git-hooks`: forse non è nemmeno git
        return None
    dove = _dove_lavora_git(argomenti[:inizio], stato)
    if sotto == "stash":
        resto = _senza_il_messaggio_di_stash(resto)
    if sotto == "config":  # qui conta solo il file delle impostazioni scritto a mano, non un valore
        resto = _valori_delle_opzioni(resto, ("--file",), "f", "")
    if _nomina_i_ganci(resto, dove) or (dove["ganci"] is True and sotto in _GIT_CAMBIANO_QUI):
        return MOTIVO_GANCI_VECCHI
    commit, percorsi = _presi_da_un_commit(sotto, resto, da_xargs) if sotto in ("checkout", "restore", "reset") else (None, [])
    if commit is None or commit.lower() in _VERSIONE_DI_OGGI:
        return None
    puliti = [p for p in map(_percorso_di_git, percorsi) if p is not None]
    # con soli percorsi da saltare (`':!docs'`) git prende tutto il resto
    if percorsi and not puliti:
        return MOTIVO_GANCI_VECCHI
    motivo = next(filter(None, (_giudica_file(p, dove, False) for p in puliti)), None)
    return motivo or (MOTIVO_GANCI_VECCHI if any(map(_copre_i_ganci, puliti)) else None)


def _giudica_git(argomenti, da_xargs, stella_nuda=True):
    """K67: un invio o una scrittura di impostazioni con un pezzo che il guardiano non sa leggere."""
    opzioni, inizio = _opzioni_e_resto(argomenti, _GIT_CON_VALORE)
    if "--shallow-file" in opzioni:  # G59: opzione interna di git, che nessuno scrive: il suo valore nasconde il nome del comando
        return MOTIVO_GIT_SENZA_NOME
    if inizio >= len(argomenti):
        return None
    sotto = argomenti[inizio].lower()
    if da_xargs and sotto in _SOTTO_PERICOLOSI:
        return MOTIVO_CHIARO
    if sotto in _SOTTO_INVIO and any(_DINAMICO.search(p) and not _stella_sicura(p, stella_nuda)
                                     for p in argomenti):
        return MOTIVO_CHIARO
    if sotto == "config" and not any(p in _CONFIG_LEGGE for p in argomenti[inizio + 1:]):
        _, chiave = _opzioni_e_resto(argomenti[inizio + 1:], _CONFIG_CON_VALORE)
        resto = argomenti[inizio + 1 + chiave:]
        if resto and _DINAMICO.search(resto[0]):
            return MOTIVO_CHIARO
    return None


def _gh_oscuro(argomenti, da_xargs, continua=False):
    """K99a: un comando di gh con un pezzo che il guardiano non sa leggere, com'è scritto e come lo legge gh: il motivo, o None."""
    lette = _gh_come_lo_legge(["gh", *argomenti])[1:]
    for letti in [argomenti] if lette == argomenti else [argomenti, lette]:
        motivo = (None if continua else _manca_privato(letti, da_xargs)) or _giudica_gh(letti, da_xargs)
        if motivo:
            return motivo
    return None


def _manca_privato(argomenti, da_xargs):
    """K99a: un progetto che nasce senza che si legga `--private` (o `private=true`): il motivo, o None."""
    if argomenti[:1] == ["repo"]:
        return MOTIVO_CHIARO if _repo_con_una_parola_oscura(argomenti, da_xargs) else None
    return MOTIVO_PUBBLICO if argomenti[:1] == ["api"] and _nasce_aperto(argomenti) else None


def _giudica_gh(argomenti, da_xargs):
    """K67: `gh api` che scrive (un metodo diverso da GET, o dei campi) verso un indirizzo che non si sa leggere. G77: anche un
    `gh repo edit` con un pezzo che non si legge, o un campo del progetto senza il nome in chiaro: può essere la visibilità.
    Il giro qui sotto conosce solo le opzioni staccate; `_richiesta_api` anche `-Fx=y`, `--field=x=y`, `--input=f`, `-iX PUT`.
    Valgono tutte e due le letture."""
    if argomenti[:1] == ["repo"] and "edit" in argomenti and (da_xargs or any(map(_OPZIONE_OSCURA.search, argomenti))):
        return MOTIVO_CHIARO
    if not argomenti or argomenti[0] != "api":
        return None
    if _una_parola_di_troppo(argomenti, da_xargs):
        return MOTIVO_CHIARO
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
    metodo_letto, campi_letti, _, indirizzi = _richiesta_api(argomenti[1:])
    # K99a: con `-X GET` scritto anche i campi sono una lettura (`-f state=open`); dalla barra può arrivare un altro metodo
    lettura = not campi or (campi_letti and not da_xargs)
    if metodo.upper() == "GET" and lettura and not _scrive(metodo_letto):
        return None
    pezzi = [metodo, metodo_letto, *(re.sub(r"\{(?:owner|repo)\}", "", a) for a in (indirizzo or "", *indirizzi[:1]))]
    oscuro = da_xargs or any(map(_DINAMICO.search, pezzi)) or _campo_oscuro(campi_letti, indirizzi)
    return MOTIVO_CHIARO if oscuro else None


# G77: una parola che può diventare un'opzione: ha una variabile o una graffa, o è un'opzione con un carattere jolly
_OPZIONE_OSCURA = re.compile(r"[$`{]|^-.*[*?\[]")


def _campo_oscuro(campi, indirizzi):
    """G77: un campo mandato al progetto (K99a: o a uno che nasce) con il nome che non si legge (`-f "$X"`, `-f "$X=false"`)."""
    return (any(_PROGETTO_API.search(a) or _NUOVO_API.search(a) for a in indirizzi)
            and any(_DINAMICO.search(_chiave_del_campo(testo)) for _, testo in campi))


def _nasce_aperto(argomenti):
    """K99a: `gh api user/repos` crea un progetto, e per GitHub è pubblico se non c'è scritto che è privato. Con `--input` non si
    sa. In un'organizzazione vale anche `visibility=private`."""
    metodo, campi, ingresso, indirizzi = _richiesta_api(argomenti[1:])
    nuovo = next(filter(None, map(_NUOVO_API.search, indirizzi)), None)
    if not nuovo or metodo == "DELETE" or not _scrive(metodo):
        return False
    detti = {(_chiave_del_campo(testo), testo.partition("=")[2]) for _, testo in campi}
    chiusi = {("private", "true"), *([] if nuovo["di"].lower() == "user" else [("visibility", "private")])}
    aperti = {(chiave, valore) for chiave, valore in detti if chiave in _CAMPI_VISIBILI} - chiusi
    return bool(ingresso or aperti or not detti & chiusi)


# K99a: al posto di una parola che non si legge ci possono essere queste: chi le ha accanto resta libero?
_PEGGIO = ("-X", "PATCH", "-f", "private=false", "-f", "query=mutation visibility")


def _delicato(prima, dopo):
    """K99a: `gh api` con delle opzioni in più fra le parole di `prima` e quelle di `dopo` può fare danni? Dipende dall'indirizzo: il
    progetto, le sue chiavi, i rami principali, … Un pezzo che non si legge può essere un nome, un progetto o tutto l'indirizzo."""
    letture = [[re.sub(rf"^(?:{_PEZZO_DINAMICO.pattern})", "repos/a/b", p) for p in pezzo] for pezzo in (prima, dopo)]
    return any(_segmento(["gh", *(_PEZZO_DINAMICO.sub(valore, p) for p in davanti), *_PEGGIO,
                          *(_PEZZO_DINAMICO.sub(valore, p) for p in dietro)], None, None)
               for valore in ("x", "a/b", "3") for davanti, dietro in ((prima, dopo), letture))


_LETTERA_OSCURA = re.compile(rf"-[^-={_LETTERE_CON_VALORE}]*[$`]")  # `-$X`, `-i$X`: la lettera che non si legge


def _parole_di_gh_api(argomenti):
    """K99a: dove stanno, in un comando `gh api`, gli indirizzi e le opzioni con il nome che non si legge (`--$X`, `-$X`)."""
    posti, oscure, i = [], [], 1
    while i < len(argomenti):
        parola, passi = argomenti[i], 1
        if not parola.startswith("-") or parola == "-":
            posti.append(i)
        elif _LETTERA_OSCURA.match(parola):
            oscure.append(i)
        else:
            tipo, nome, _, passi = _opzione_gh(parola, "")
            oscure += [i] if tipo is None and _OPZIONE_OSCURA.search(nome) else []
        i += passi
    return posti, oscure


def _una_parola_di_troppo(argomenti, da_xargs):
    """K99a: `gh api` vuole un indirizzo solo. Una seconda parola che non si legge (`$X`), un'opzione con il nome che non si legge
    o quello che `xargs` aggiunge in fondo può essere un'opzione: fermo se lì può fare danni."""
    posti, oscure = _parole_di_gh_api(argomenti)
    graphql = any(_GRAPHQL_API.search(argomenti[posto]) for posto in posti)
    if len(posti) == 2 or (posti[2:] and not graphql):  # tagliata a ogni spazio, una domanda ha tante parole con il `$`
        si_apre = re.compile(r"^[$`]" if graphql else r"[$`]")  # una graffa la allarga un'altra lettura
        oscure += [posto for posto in posti if si_apre.search(argomenti[posto])]
    if posti and _in_fondo(argomenti, da_xargs):
        oscure.append(len(argomenti))
    return len(oscure) > 20 or any(_delicato(argomenti[:posto], argomenti[posto + 1:]) for posto in oscure)


def _in_fondo(argomenti, da_xargs):
    """K99a: `xargs` aggiunge le sue parole in fondo, se non c'è scritto dove metterle (`-I{}`)."""
    return da_xargs and not any("$__xargs__" in p or "{}" in p for p in argomenti)


# K99a: le opzioni di `gh repo create` e `gh repo deploy-key` che prendono un valore
_REPO_CON_VALORE = ("-d", "--description", "-g", "--gitignore", "-h", "--homepage", "-l", "--license", "-r", "--remote", "-s", "--source",
                    "-t", "--team", "--title", "-p", "--template", "-R", "--repo")


def _repo_con_una_parola_oscura(argomenti, da_xargs):
    """K99a: in `gh repo create` una parola che non si legge può essere `--public`: libera solo se è il nome, l'unico, e c'è scritto
    `--private`. In `gh repo deploy-key` il gesto (`add`, `list`) deve essere scritto."""
    nomi, opzioni, i = [], [], 2
    while i < len(argomenti):
        elenco = opzioni if argomenti[i].startswith("-") else nomi
        elenco.append(argomenti[i])
        i += 2 if argomenti[i] in _REPO_CON_VALORE else 1
    arriva = _in_fondo(argomenti, da_xargs)
    if argomenti[1:2] == ["deploy-key"]:
        return any(map(_OPZIONE_OSCURA.search, nomi[:1])) or (arriva and not nomi)
    if argomenti[1:2] not in (["create"], ["new"]):
        return False
    corte = f"-[{''.join(o[1] for o in _REPO_CON_VALORE if len(o) == 2)}]"
    oscure = any(_OPZIONE_OSCURA.search(o.split("=", 1)[0]) and not re.match(corte, o) for o in opzioni)
    solo_il_nome = "--private" in opzioni and len(nomi) == 1
    return bool(arriva or oscure or (any(map(_OPZIONE_OSCURA.search, nomi)) and not solo_il_nome))


def _primo_fermo(comandi, stato, profondita):
    """Giudica ogni comando annidato con le stesse regole: il primo che si ferma, o None."""
    for comando in comandi:
        risultato = _decidi(comando, stato, profondita + 1)
        if not risultato and "$'" in comando:
            # G80d: `"$(echo $'l\\'a'; …)"`: fra virgolette `decidi` non traduce, ma dentro `$(…)` la shell sì
            risultato = _decidi(_dollaro_tradotto(comando), _copia_dello_stato(stato), profondita + 1)
        if risultato:
            return risultato
    return None


_QUI = "\1"  # G80f: davanti a una cartella già intera (`$PWD`, `$(pwd)`): non si attacca a quella di prima
_TETTO_VIE = 16  # G80f: cartelle dove forse ci si trova: oltre, non si sa
_NOME_VIA = re.compile(r"\$(?:\{(\w+)\}|(?!__annidato)(\w+))")
_VIA_OSCURA = re.compile(r"[$`{}\0]|" + _QUI)


def _partenza(dove):
    """G80f: la cartella da cui è partita la sessione, se si sa per intero; se no niente."""
    return dove.get("partenza") or ""


def _cima(via, dove):
    """G80f: la cartella del progetto che contiene `via` (`git rev-parse --show-toplevel`)."""
    sopra = intera = os.path.join(_partenza(dove), via)
    while sopra != os.path.dirname(sopra):
        if os.path.exists(os.path.join(sopra, ".git")):
            return sopra
        sopra = os.path.dirname(sopra)
    return intera


def _cartella_stampata(comando, stato, via, prima, profondita):
    """G80f: la cartella che stampa il comando di `$(…)` lanciato da `via`; None se non si sa."""
    testo, dentro = _annidati(comando, _chiusura_della_shell)
    try:
        segmenti = [segmento["parole"] for segmento in _segmenti(testo) if segmento["parole"]]
    except ValueError:
        return None
    da = ({**stato, "annidati": dentro}, via, prima, profondita + 1)
    if [segmento[0] for segmento in segmenti] == ["cd", "pwd"]:  # `$(cd x && pwd)`
        nomi = segmenti[0][1:]
        return _cartella_sola(nomi[nomi[:1] == ["--"]:] or ["~"], da)
    return _cartella_di_un_programma(segmenti[0], da) if len(segmenti) == 1 else None


def _cartella_sola(nomi, da):
    """G80f: la cartella chiamata con quel nome, se il nome è uno solo e la cartella pure; None se no."""
    vie = _vie_di_una_parola(nomi[0], *da) if len(nomi) == 1 else (None,)
    return _QUI + vie[0] if len(vie) == 1 and vie[0] is not None else None


def _cartella_di_un_programma(parole, da):
    """G80f: la cartella stampata da un programma solo: `pwd`, `git rev-parse`, `dirname x`, `echo x`."""
    _, via, prima, _ = da
    if parole[0] == "pwd":
        # G107: `pwd -P`, `realpath`, `readlink`: se la cartella vera è un'altra, nel dubbio non si sa
        return None if "-P" in parole and _sul_disco(via, prima) != via else _QUI + via
    if parole == ["git", "rev-parse", "--show-toplevel"]:
        return _QUI + _cima(via, prima)
    if parole[0] in ("dirname", "realpath", "readlink"):
        sola = _cartella_sola([p for p in parole[1:] if not p.startswith("-")], da)
        if sola and parole[0] != "dirname" and _sul_disco(sola[1:], prima) != sola[1:]:
            return None
        return _QUI + (os.path.dirname(sola[1:]) or ".") if sola and parole[0] == "dirname" else sola
    stampa = _stampa(parole)
    return None if stampa is None or _DINAMICO.search(stampa) else stampa


def _via_scritta(parola, stato, via, prima, profondita, allora):
    """G80f: la parola con il valore al posto di `$PWD`, `$OLDPWD`, `$HOME`, `$(pwd)` e simili; None se resta un pezzo che non si
    sa. `allora` è la cartella dove si era quando quel valore è stato scritto.
    Una variabile che il comando non scrive ha il valore che ha adesso per la sessione, se è un percorso."""
    def nome(trovato):
        chi = trovato[1] or trovato[2]
        if chi in stato["variabili"]:
            return "\0"  # un valore che riprende sé stesso, o troppo lungo
        noti = {"PWD": _QUI + allora, "OLDPWD": _QUI + prima, "HOME": "~"}
        fuori = os.environ.get(chi, "")
        return noti.get(chi) or (_QUI + fuori if fuori.startswith("/") else "\0")

    def numero(trovato):
        comando = "".join(stato["annidati"][int(trovato[1]):int(trovato[1]) + 1])
        return _cartella_stampata(comando, stato, allora, stato["dove"], profondita) or "\0"

    parola = re.sub(r"^~\+(?=/|$)", "$PWD", re.sub(r"^~?-$|^~-(?=/)", "$OLDPWD", parola))
    parola = _SEGNAPOSTO_TROVA.sub(numero, _NOME_VIA.sub(nome, parola))
    parola = parola[1:] if (intera := parola.startswith(_QUI)) else parola
    if _VIA_OSCURA.search(parola):
        return None
    return parola if intera else os.path.join("" if parola.startswith("~") else via, parola)


# G80f: una parola che può voler dire la cartella di prima: `cd -`, `~-`, `$OLDPWD`, o un `$(…)` che la usa
_VIA_DI_PRIMA = re.compile(r"^~?-|OLDPWD|" + _SEGNAPOSTO_TROVA.pattern)


def _vie_di_una_lettura(letta, stato, da, coppie):
    """G80f: dove porta una parola già letta; `da`: da dove si parte. `coppie`: le cartelle dove si può essere stati prima."""
    via, prima, profondita = da
    vie = []
    for vecchia, allora in coppie:
        scritta = _via_scritta(letta, stato, via, vecchia or _NON_SO, profondita, allora or _NON_SO)
        if scritta is None or not _JOLLY.search(scritta):
            vie.append(scritta)
        else:  # G101: se il comando crea delle cartelle, un modello può prenderne una che adesso non c'è
            vie += _che_ci_sono(scritta, prima) if stato.get("cartelle_nuove") is None else [None]
    return vie


_ULTIMA_PAROLA = re.compile(r"\$(?:_(?!\w)|\{[^\w}]*_(?!\w))")  # `$_`: l'ultima parola del comando di prima, la sa solo la shell


_PIU_PAROLE = re.compile(r"\S\s+\S")
_TILDE_IGNOTA = re.compile(r"~\w")


def _con_l_ultima_parola(parola, stato):
    """G80f: `cd $_`, o una variabile che può averne preso il valore (`D=$_; cd $D`)."""
    return _ULTIMA_PAROLA.search(parola) or ("$" in parola and "_" in stato["variabili"])


def _sono_piu_parole(parola, lette):
    """G80f: più parole uscite da una sola (`cd $(echo a b)`, `cd {a,b}`): vedi `_cambia_cartella`."""
    return ("{" in parola and len(lette) > 1) or any(_PIU_PAROLE.search(letta) for letta in lette if letta != parola)


# G101: chi può far nascere una cartella mentre il comando gira, o metterne un'altra al suo posto. `mkdir` no: la fa vuota
_LA_RIEMPIONO = {"rsync", "openrsync", "grsync", "ditto", "tar", "bsdtar", "gtar", "unzip", "7z", "7za", "cpio", "pax", "mount", "busybox"}
_LA_SPOSTANO = {"ln", "gln", "zf_ln", "mv", "gmv", "zf_mv"}
_LA_METTONO = _LA_RIEMPIONO | _LA_SPOSTANO | {"zmv", "zcp", "zln", "scp", "rename"}
_LA_COPIANO = {"cp", "gcp", "zf_cp"}
_LA_TOLGONO = _LA_SPOSTANO | {"rm", "grm", "zf_rm", "rmdir", "zf_rmdir", "unlink", "zmv", "trash", "xargs", "rename", "find", "worktree"}
_LA_METTE_UN_CODICE = re.compile(r"symlink|\bln_s|rename|\.replace\b|copytree|shutil|cpSync|rmtree")
_NOME_OSCURO = re.compile(r"[$`*?]|\[[^\[]|\{.")
_CON_TUTTO_DENTRO = re.compile(r"-\w*[rRa]|--[ra]")
_AL_SUO_POSTO = re.compile(r"-\w*[nhTF]|--(?:no-|exch)")
_SCRIVONO_UN_MESSAGGIO = re.compile(r"\bgit(?:\s+-[cC]\s+\S+)*\s+(?:commit|log|grep|tag|show|diff|push|notes|stash|add|mv|rm)\b.*")
# `cp -r a/. b`, `cp -r a/.git b`, `cp -rT a b`: il contenuto finisce dentro una cartella che c'è già
_CON_I_NASCOSTI = re.compile(r"(?:^|[\s/{,])\.(?:[^./\s]|\s|\Z)|\s-\w*T|\s--no-t")
_TOLGONO_CON_GIT = re.compile(r"\bgit(?:\s+-[cC]\s+\S+)*\s+(?:mv|rm)\b")
_ALBERO_CON_NOME = re.compile(r"\s*git(?:\s+-C\s+[\w./~-]+)?\s+worktree\s+add((?:\s+[\w./~-]+)+)\s*")
_FINE_DI_UN_COMANDO = re.compile(r"[\n;&|()]+")


def _albero_su_un_ramo_di_lavoro(pezzo):
    """G101: `git worktree add … -b ai/x …`, o con `ai/x` in fondo: la cartella nuova sta su quel ramo, scritto lì."""
    trovato = _ALBERO_CON_NOME.fullmatch(pezzo)
    parole = trovato[1].split() if trovato else []
    if not {parola for parola in parole if parola.startswith("-")} <= {"-b", "-B", "-q", "-f", "--quiet", "--force"}:
        return False
    nomi = [dopo for prima, dopo in zip(parole, parole[1:]) if prima in ("-b", "-B")]
    nomi = nomi or [parola for parola in parole if not parola.startswith("-")][1:]
    return len(nomi) == 1 and nomi[0].startswith("ai/")


def _nomi_nel_pezzo(pezzo):
    """G101: le parole di un pezzo come possibili nomi di programmi: senza percorso, anche da `{ln,-s,…}` e da `C=ln`."""
    return [parola.rpartition("/")[2].lower() for parola in re.split(r"[\s{},=]+", pezzo)]


def _copia_una_cartella(nomi):
    """G101: `cp` con un'opzione che prende le cartelle, o con una parola che non si legge al posto delle opzioni."""
    posto = next((i for i, nome in enumerate(nomi) if nome in _LA_COPIANO), None)
    resto = nomi[posto + 1:] if posto is not None else []
    return any(_CON_TUTTO_DENTRO.match(nome) for nome in resto) or any("$" in nome or "`" in nome for nome in resto[:-1])


_PRIMA_DEL_NOME = {*_DAVANTI, "{", "!", "if", "then", "else", "elif", "do", "while", "until", "time"}


def _mette_una_cartella(pezzo):
    """G101: il pezzo può creare una cartella che non è vuota, o metterla dove ce n'era un'altra."""
    nomi = _nomi_nel_pezzo(pezzo)
    # il programma dopo `if`, `{`, `command`, …; e dopo quelli che vogliono un valore (`timeout 5 l$C`)
    primo = next((parola for parola in pezzo.split() if not _ASSEGNA.match(parola) and parola not in _PRIMA_DEL_NOME
                  and not parola.startswith(("-", "<", ">"))), "")
    dopo, _ = _senza_davanti(pezzo.split(), {"variabili": {}})
    if (_LA_METTONO.intersection(nomi) or _LA_METTE_UN_CODICE.search(pezzo)
            or any(_NOME_OSCURO.search(comando) for comando in (primo, *dopo[:1]))):
        return True
    di_git = "git" in nomi and not {"worktree", "clone", "submodule"}.isdisjoint(nomi)
    return di_git or {"gh", "repo"} <= set(nomi) or _copia_una_cartella(nomi)


def _copre_una_cartella(pezzo):
    """G101: il pezzo, da solo, può cambiare quello che c'è in una cartella che esiste già (`ln -sfn`, `cp -r a/. b`, `rsync`)."""
    nomi = _nomi_nel_pezzo(pezzo)
    if not _LA_RIEMPIONO.isdisjoint(nomi) or (not (_LA_COPIANO | _LA_SPOSTANO).isdisjoint(nomi) and _CON_I_NASCOSTI.search(pezzo)):
        return True
    return not _LA_SPOSTANO.isdisjoint(nomi) and any(_AL_SUO_POSTO.match(nome) for nome in nomi)


@functools.lru_cache(maxsize=64)
def _cartelle_nuove(comando):
    """G101: i nomi delle cartelle che il comando può togliere o cambiare, se può anche crearne: il guardiano guarda il disco
    com'è prima, e lì una cartella può non esserci ancora, o essere un'altra. None se il comando non ne crea."""
    pulito = re.sub(r"[\"'\\]", "", comando)
    interi = _FINE_DI_UN_COMANDO.split("\n".join((pulito, *re.findall(r"`([^`]*)`", pulito))))
    pezzi = [_SCRIVONO_UN_MESSAGGIO.sub("", pezzo) for pezzo in interi]
    mettono = {i for i, pezzo in enumerate(pezzi) if _mette_una_cartella(pezzo) and not _albero_su_un_ramo_di_lavoro(pezzo)}
    if not mettono:
        return None
    tolgono = {i for i, pezzo in enumerate(pezzi) if _TOLGONO_CON_GIT.search(interi[i])
               or not _LA_TOLGONO.isdisjoint(_nomi_nel_pezzo(pezzo)) or _LA_METTE_UN_CODICE.search(pezzo)}
    # per prendere il posto di una cartella che c'è servono due passi (via la vecchia, poi la nuova), o uno che la copre
    coprono = {i for i in mettono if _copre_una_cartella(pezzi[i])}
    if not coprono and len(mettono | tolgono) < 2:
        return ()
    return tuple({nome for i in tolgono | coprono for nome in interi[i].split()})


_LA_FA_VUOTA = re.compile(r"mkdir|makedirs|\binstall\b|\binit\b")


def _sopra_che_c_e(via, dove):
    """G101: `mkdir a/n; cd a/n`: la cartella nuova è del progetto della prima cartella sopra che c'è già."""
    while not _c_e(via, dove):
        via = os.path.dirname(via) or "."
    return via


@functools.lru_cache(maxsize=64)
def _cartelle_tolte(comando):
    """G101: le parole dei pezzi del comando che possono togliere una cartella (`rm -r a`): dopo, `cd a` non parte."""
    pezzi = _FINE_DI_UN_COMANDO.split(re.sub(r"[\"'\\]", "", comando))
    return tuple({nome for pezzo in pezzi if not _LA_TOLGONO.isdisjoint(_nomi_nel_pezzo(pezzo)) for nome in pezzo.split()})


def _e_fra(via, parole, stato, nel_dubbio):
    """G101: uno dei pezzi di `via` è l'ultimo di uno di quei percorsi, letti con i valori al loro posto. `nel_dubbio`: che cosa
    vale un percorso che non si legge."""
    pezzi = [pezzo.lower() for parte in via.split("/") for pezzo in parte.split()[-1:] if pezzo not in (".", "..")]
    lette = (_risolvi(parola, stato["variabili"], stato["annidati"], False) for parola in parole)
    nomi = [os.path.basename(os.path.normpath(nome)).lower() for letta in lette for nome in letta.split()] if pezzi else []
    return any((nel_dubbio and ("$" in nome or "\0" in nome)) or any(fnmatch.fnmatchcase(pezzo, nome) for pezzo in pezzi) for nome in nomi)


def _puo_cambiare(via, stato, dove):
    """G101: la cartella `via` può nascere, o diventare un'altra, mentre il comando gira."""
    nuove = stato.get("cartelle_nuove")
    return nuove is not None and _partenza(dove) != "" and (not _c_e(via, dove) or _e_fra(via, nuove, stato, True))


def _via_pulita(via):
    """G80f: la cartella senza `..` e punti in più; None se non si sa. `~nome` che qui non esiste, in zsh può essere una variabile."""
    return None if via is None or _TILDE_IGNOTA.match(os.path.expanduser(via)) else os.path.normpath(via)


def _letture_della_parola(parola, stato):
    """G80f: la parola di `cd` con tutti i valori che può avere. G101: anche se una variabile non è stata scritta davvero."""
    variabili = stato["variabili"]
    lette = (_senza_tilde(_risolvi(parola, variabili, stato["annidati"], False), variabili), _valore_scritto(parola, stato))
    lette = (*lette, *_se_non_scritta(parola, stato), *_se_non_scritta(lette[1], stato))
    lette = dict.fromkeys(_senza_tilde(letta, variabili) for letta in lette)
    return [altra for letta in lette for altra in _con_le_graffe_della_shell([letta]) or ["\0"]]


def _sul_disco(via, dove):
    """G107: la cartella vera, senza collegamenti; com'è scritta se non si sa da dove si parte o se non cambia."""
    intera = os.path.join(_partenza(dove), os.path.expanduser(via))
    vera = os.path.realpath(intera)
    return via if not _partenza(dove) or vera == os.path.normpath(intera) else vera


def _dal_disco(via, dove):
    """G106: dove porta davvero una cartella con `..` dopo un collegamento: il disco sale da dove il collegamento arriva, `cd` torna
    dov'era. Niente se si arriva nello stesso posto."""
    partenza = _partenza(dove)
    if not partenza or not via or ".." not in via.split("/"):
        return ()
    intera = os.path.join(partenza, os.path.expanduser(via))
    vera = os.path.realpath(intera)
    return () if vera == os.path.realpath(os.path.normpath(intera)) else (vera,)


def _con_quelle_che_nascono(vie, stato, dove):
    """G101: None al posto di una cartella che il comando può creare o cambiare; di una nuova e vuota, anche quella sopra. G106: per
    un programma (`git -C`, `env -C`) anche quella dove porta il disco."""
    vere = () if stato.get("sposta_la_shell") else [vera for via in vie for vera in _dal_disco(via, dove)]
    if stato.get("segue_il_disco"):  # G107: `cd -P x`: da lì anche `cd ..` sale dalla cartella vera
        vere = [vera for via in vie if via is not None and (vera := _sul_disco(via, dove)) != via]
    vie = dict.fromkeys(None if _torna_su_da_una_nuova(via, stato, dove) else _via_pulita(via) for via in vie)
    vie = dict.fromkeys(None if via is not None and _puo_cambiare(via, stato, dove) else via for via in vie)
    vuote = [via for via in vie if via is not None and stato.get("cartelle_vuote") and not _c_e(via, dove)]
    return tuple(dict.fromkeys((*vie, *vere, *(_sopra_che_c_e(via, dove) for via in vuote))))


_TETTO_PEZZI_DI_UNA_VIA = 100


def _torna_su_da_una_nuova(via, stato, dove):
    """G101: `n/..`: se `n` è un collegamento nato adesso, `..` non riporta qui."""
    pezzi = via.split("/") if via and stato.get("cartelle_nuove") is not None else []
    return len(pezzi) > _TETTO_PEZZI_DI_UNA_VIA or any(pezzo == ".." and pezzi[i - 1] not in ("", ".", "..") and _puo_cambiare("/".join(pezzi[:i]), stato, dove)
               for i, pezzo in enumerate(pezzi) if i)


def _passa_da_una_che_manca(via, da, dove):
    """G80e: `cd ../x/manca/..`: bash e zsh non ci vanno, se `manca` non c'è: si resta in `da`."""
    pezzi, inizio = via.split("/")[:_TETTO_PEZZI_DI_UNA_VIA] if via else [], 1
    if da and via and via.startswith(da + "/"):
        inizio += da.count("/") + 1  # `da` è dove si è già: non si controlla di nuovo
    return any(pezzi[i] == ".." and pezzi[i - 1] not in ("", ".", "..") and not _c_e("/".join(pezzi[:i]), dove) for i in range(inizio, len(pezzi)))


def _se_una_manca(vie, da, dove):
    """G80e: `da`, se una delle `vie` passa da una cartella che non c'è."""
    return [da] if any(_passa_da_una_che_manca(via, da, dove) for via in vie) else []


def _vie_di_una_parola(parola, stato, via, prima, profondita=0):
    """G80f: dove può portare `cd parola` partendo da `via`: ogni cartella possibile, None se una non si sa."""
    if profondita > _PROFONDITA or _con_l_ultima_parola(parola, stato):
        return (None,)
    if via is None:
        vie = _vie_di_una_parola(parola, stato, _NON_SO, prima, profondita)
        return tuple(v if v and v.startswith(("/", "~")) else None for v in vie)
    lette, vie = _letture_della_parola(parola, stato), []
    for letta in lette:
        # `W=$PWD; cd a; cd $W/b`: il valore è quello di quando è stato scritto
        allora = (via, *prima.get("viste", ())) if letta != parola and "$" in letta else (via,)
        vecchie = prima.get("vie_prima", (".",)) if _VIA_DI_PRIMA.search(letta) else (".",)
        vie += _vie_di_una_lettura(letta, stato, (via, prima, profondita), itertools.product(vecchie, allora))
    vie += [os.path.join(via, parola)] if re.match(r"~[-+](?:/|\Z)", parola) else []  # per dash è un nome come un altro
    vie += _vie_da_cdpath([letta for letta in lette if not re.match(r"[./~]", letta)], stato, via)
    vie += [None] if _sono_piu_parole(parola, lette) else []
    vie += _se_una_manca(vie, via, prima)
    return _con_quelle_che_nascono(vie, stato, prima)


def _vie_da_cdpath(lette, stato, via):
    """G80f: `CDPATH=x; cd y`: può essere `x/y`."""
    scritti = [str(stato["variabili"].get("CDPATH", "")), *stato.get("scritti", {}).get("CDPATH", ())]
    if None in scritti:
        return [None]
    posti = filter(None, dict.fromkeys(":".join(scritti).split(":")))
    coppie = list(itertools.product(posti, lette))
    oscure = any(_DINAMICO.search(p) or _DINAMICO.search(v) or _SEGNAPOSTO_TROVA.search(v) for p, v in coppie)
    return [None] if oscure else [os.path.join(via, posto, v.lstrip("-")) for posto, v in coppie]


_NON_SO = "\2"  # G80f: al posto di una cartella che non si sa


def _che_ci_sono(modello, dove):
    """G80f: la cartella che un modello (`princ*`) prende davvero; None se nessuna. G101: o se prende più nomi: `cd a b` in bash
    non si sposta, in zsh cambia un pezzo della cartella di adesso, in dash guarda solo il primo."""
    partenza = _partenza(dove) or "."
    trovate = list(itertools.islice(glob.iglob(os.path.join(partenza, os.path.expanduser(modello))), 2))
    cartelle = [os.path.relpath(p, partenza) for p in trovate if os.path.isdir(p)]
    return cartelle if cartelle and len(trovate) == 1 else [None]


def _piu_delicato(rami):
    """G80f: fra i rami possibili quello principale, se c'è; se no il primo."""
    rami = list(rami)
    certi = [ramo for ramo in rami if ramo in PROTETTI and not isinstance(ramo, _ForseMain)]
    return next(iter([*certi, *(ramo for ramo in rami if ramo in PROTETTI), *rami]), "")


def _ramo_di_qui(stato):
    """G80f: come `ramo_di`, ma una cartella scritta a metà (`cd a; cd b`, `cd a; git -C b`) parte da dove si è arrivati."""
    dove, ramo_di = stato["dove"], stato["ramo_di"]
    vie = [via for via in dove.get("vie", ()) if via is None or (via != "." and _c_e(via, dove))]
    if not ramo_di:
        return ramo_di

    def da_qui(cartella):
        # G101: la parola si legge come quella di `cd`: una variabile, un modello, una cartella che nasce adesso
        parola = "./" + cartella if cartella.startswith("-") else cartella
        lette = [via for da in dove.get("vie", (".",)) for via in _vie_di_una_parola(parola, stato, da, dove)]
        rami = [ramo_di(cartella), *(_ForseMain("main") if via is None else ramo_di(via) for via in lette)]
        rami += [ramo_di(os.path.normpath(os.path.join(via, cartella))) for via in vie if via is not None]
        if None in vie and not cartella.startswith(("/", "~")):  # non si sa dov'è: nemmeno dove porta una cartella scritta a metà
            rami.append(_ForseMain("main"))
        return _piu_delicato(rami)

    return da_qui


def _c_e(via, dove):
    """G80f: se si sa da dove parte la sessione, a una cartella che non c'è non si chiede il ramo: `cd` lì non arriva."""
    partenza = _partenza(dove)
    return not partenza or os.path.isdir(os.path.join(partenza, os.path.expanduser(via)))


def _poche(vie):
    """G80f: ogni cartella una volta sola; se sono troppe non si sa più dov'è."""
    vie = tuple(dict.fromkeys(vie))
    return vie if len(vie) <= _TETTO_VIE else (None,)


def _segna_le_vie(vie, prima, stato):
    """G80f: ci si è spostati: adesso si può essere in una di `vie`."""
    vecchie = tuple(prima.get("vie", (".",)))
    tolte = stato.get("cartelle_tolte", ())
    if _partenza(prima) and not all(via is not None and _c_e(via, prima) and not _e_fra(via, tolte, stato, False) for via in vie):
        vie = (*vie, *vecchie)  # una cartella che non c'è: si può restare dove si era
    if set(vie) & set(vecchie):  # G80e: e se si resta, `cd -` porta ancora dove portava prima
        vecchie = tuple(dict.fromkeys((*vecchie, *prima.get("vie_prima", ()))))
    vie, viste = _poche(vie), _poche((*prima.get("viste", ()), *vecchie))
    stato["dove"] = {**stato["dove"], "vie": vie, "vie_prima": vecchie, "viste": viste}
    if stato.get("ramo_di"):
        rami = (_ForseMain("main") if via is None else stato["ramo_di"](via) for via in vie if via is None or _c_e(via, prima))
        stato["ramo"] = _piu_delicato([stato["ramo"], *rami])


def _popd(stato):
    """`popd`: si torna nella cartella di prima. G80f: o in una scritta in `dirstack`."""
    if stato["cd_a_modo_suo"]:
        return _cambia_cartella(["."], stato)
    # G80e: la cartella messa da parte può non essere l'ultima (`pushd a; cd b; popd`): vale ognuna di quelle già viste
    viste = (*stato["dove"].get("vie", (".",)), *stato["dove"].get("viste", ()))
    _torna_indietro(stato, stato["dove"].get("veniva"))
    return _resta_anche({**stato["dove"], "vie": viste}, stato)


# un `cd` riscritto dal comando, una variabile che cambia il suo valore da sola (`typeset -l X=A`)
_CD_RISCRITTO = re.compile(r"\b(?:cd|pushd|popd)(?:=|[ \t]*\([ \t]*\))|\bfunction[ \t]+(?:cd|pushd|popd)\b|"
                           r"\b(?:typeset|declare|local|export|readonly|integer)[ \t]+-\w*[luLRZFEn]")
# le regole di `cd` di zsh, e un modificatore: `$PWD:h` è la cartella sopra. Dato a git (`git show $B:tools/x`) non arriva a `cd`
_REGOLE_DI_CD = re.compile(r"\bcdpath\b|\bCDPATH::|\bdirstack\b|(?i:cd_*able_*vars|extended_*glob)|\bchpwd|"
                           r"\bunset\b[^\n;&|]*\b(?:OLDPWD|PWD|HOME)\b|\b(?:OLD)?PWD=|=~[^\n()\];=]*\)|\bIFS=(?=\S)(?!\S+[ \t]+read\b)|"
                           r"\bextdebug\b|(?i:\brestricted|\bphysical\b|\bchase_*(?:links|dots))|\bset[ \t]+-\w*P|"
                           r"\bset[ \t]+-\w*r|"
                           r"\b(?:enable[ \t]+-\w*n|disable)[^\n;&|]*[ \t](?:cd|pushd|popd)\b|"
                           r"\$[\w@*]+:[aAcehlpPqQrstuxgfFwW&]")
_COMANDO_DI_GIT = re.compile(r"\bgit[ \t][^\n;&|()]*")
_FINO_ALLA_TONDA = re.compile(r"([^\n;&|()]*)(\((?!\)))?")  # un pezzo di comando, e la parentesi che lo segue
_CD_PRIMA_DELLA_TONDA = re.compile(r"\b(?:cd|pushd)[ \t]")


_CHI_USA_UN_VALORE = re.compile(r"\b(?:(?:cd|pushd)[ \t]|\w+=)[^\n;&|]*")
_SCRITTA_IN_CHIARO = re.compile(r"(?<![\w$])(\w+)(\+?)=([^\s;&|()]*)")
_NON_PIU_SCRITTE = re.compile(r"\b(?:local|unset)[ \t]([^\n;&|]*)")
_NOME_DAVANTI = re.compile(r"(?<!\S)[A-Za-z_]\w*")
_PRIMA_DI_UNA_SCRITTA = re.compile(r"(?:^|[;\n])\s*(?:(?:export|\w+=[^\s;&|()]*)[ \t]+)*\Z")
_DOPO_UNA_SCRITTA = re.compile(r"(?:\"[^\"]*\"|'[^']*'|\$\([^()]*\)|`[^`]*`|\\.|[^\s;&|()\"'`\\])*(?:[ \t]+\w+=\S*)*[ \t]*(?:&&|[;\n]|\Z)")
_SEGNI_A_COPPIE = re.compile(r"[(){}]|\b(?:if|fi|do|done|case|esac|trap)\b")
_TETTO_NOMI_DUBBI = 40
_DOVE_SI_SCRIVE = re.compile(r"\b(\w+)\+?=")


def _scritta_davvero(comando, scritta):
    """G101: `X=a` da solo, fuori da parentesi, funzioni, `if` e virgolette: dopo, la variabile ha di sicuro quel valore."""
    davanti = comando[:scritta.start()]
    if scritta[2] or not _PRIMA_DI_UNA_SCRITTA.search(davanti[-200:]) or not _DOPO_UNA_SCRITTA.match(comando, scritta.start(3)):
        return False
    segni, coppie = _SEGNI_A_COPPIE.findall(davanti), (("(", ")"), ("{", "}"), ("if", "fi"), ("do", "done"), ("case", "esac"))
    pari = all(segni.count(apre) == segni.count(chiude) for apre, chiude in coppie)
    return pari and "trap" not in segni and davanti.count("'") % 2 == davanti.count('"') % 2 == 0


@functools.lru_cache(maxsize=64)
def _forse_non_scritte(comando):
    """G101: le variabili che il comando nomina ma forse non scrive (`(X=a)`, `false && X=a`, `X=a | cat`, dentro una funzione non
    ancora chiamata; `local X=a` in ksh, `X+=a` in dash, che lì non esistono), con gli altri valori che possono avere: vuota,
    o quello di prima."""
    if not re.search(r"\b(?:cd|pushd|chdir)\b|-C|git-dir|GIT_DIR", comando):
        return {}
    prime, valori = {}, {}
    for scritta in _SCRITTA_IN_CHIARO.finditer(comando):
        prime.setdefault(scritta[1], scritta)
        valori.setdefault(scritta[1], {""}).add(scritta[3].strip("\"'"))
    dubbie = {nome for elenco in _NON_PIU_SCRITTE.findall(comando) for nome in _NOME_DAVANTI.findall(elenco)}
    dubbie |= {scritta[1] for scritta in _SCRITTA_IN_CHIARO.finditer(comando) if scritta[2]}
    dubbie |= {nome for i, (nome, scritta) in enumerate(prime.items()) if i >= _TETTO_NOMI_DUBBI or not _scritta_davvero(comando, scritta)}
    return {nome: tuple(sorted(valori.get(nome, {""}))) for nome in dubbie}


def _se_non_scritta(parola, stato):
    """G101: la parola letta con gli altri valori di quelle variabili. Se non resta niente, `cd` porta a casa."""
    letture = [parola]
    for nome, valori in stato.get("forse_non_scritte", {}).items():
        dove = re.compile(rf"\$(?:{nome}\b|\{{{nome}\}})")
        if dove.search(parola):
            letture += [dove.sub(lambda _, v=v: v, letta) for letta in letture for v in valori][:_TETTO_VIE]
    return [letta or "~" for letta in letture[1:]]


def _valori_ingannevoli(comando):
    """G80f: `cd $W; W=x`: il `cd` legge una variabile che il comando scrive solo dopo, e lì il suo valore è un altro.
    `cd ${X:-a; cd }`: il punto e virgola è nel valore, e il comando non finisce lì."""
    if not re.search(r"\b(?:cd|pushd)[ \t]", comando):
        return False
    scritte = {}
    for scritta in _DOVE_SI_SCRIVE.finditer(comando):
        scritte.setdefault(scritta[1], scritta.end())
    usi = [(uso[0], uso.end()) for uso in _CHI_USA_UN_VALORE.finditer(comando)]
    return any(testo.count("${") > testo.count("}") or any(scritte.get(nome, 0) > fine for nome in _nomi_in(testo)) for testo, fine in usi)


def _cd_a_modo_suo(comando):
    """G80f: il comando cambia le regole di `cd`: `cdpath` e `dirstack` di zsh, le opzioni che leggono un nome come una
    variabile, un modello con le parentesi (`cd a(b|c)`). Dove si arriva lo sa solo la shell."""
    senza_git = _COMANDO_DI_GIT.sub("", re.sub(r"[\"'\\]", "", comando))
    pezzi = (m[1] for m in _FINO_ALLA_TONDA.finditer(senza_git) if m[2] and _CD_PRIMA_DELLA_TONDA.search(m[1]))
    if _REGOLE_DI_CD.search(senza_git) or _CD_RISCRITTO.search(senza_git) or _valori_ingannevoli(comando):
        return True
    return any(pezzo[-1] not in " \t$<>=" or pezzo.split()[-1] in ("cd", "pushd") for pezzo in pezzi)


def _cambia_cartella(argomenti, stato, pushd=False, programma=False):
    """`cd` e `pushd`: ricorda dove si arriva. G80f: anche quando la cartella si scrive partendo da dove ci si trova. G106: con
    `programma` non è la shell a spostarsi (`env -C x`)."""
    prima, (_, inizio) = stato["dove"], _opzioni_e_resto(argomenti, ())
    parola = argomenti[inizio] if inizio < len(argomenti) else "~"
    dal_disco = not programma and any(a.startswith("-") and "P" in a for a in argomenti[:inizio])
    chi = stato if programma else {**stato, "sposta_la_shell": not dal_disco, "segue_il_disco": dal_disco}
    vie = [v for via in prima.get("vie", (".",)) for v in _vie_di_una_parola(parola, chi, via, prima)]
    if parola in ("$OLDPWD", "${OLDPWD}"):  # se è vuota si va a casa
        vie += _vie_di_una_parola("~", stato, ".", prima)
    # zsh e ksh: `cd vecchio nuovo` cambia un pezzo della cartella di adesso; `cd -1` torna a una di prima;
    # `cd "-L $HOME"` dà errore
    if stato["cd_a_modo_suo"] or len(argomenti) > inizio + 1 or any(re.match(r"[-+]\d+\Z|-[^$\s]*[$\s]", a) for a in argomenti):
        vie.append(None)
    # ksh e dash non hanno `pushd`: lì non ci si sposta. E `popd`, o `pushd +1`, può tornare qui. Con un'opzione che la shell non
    # conosce `cd` non parte
    if pushd or not all(re.fullmatch(r"-[PL]+|--", a) for a in argomenti[:inizio]):
        vie += prima.get("vie", (".",))
    _cambia_cartella_scritta(parola, stato)
    _segna_le_vie(vie, prima, stato)
    if "posti" in stato:
        stato["posti"] = [(stato["ramo"], stato["dove"])]


def _cambia_cartella_scritta(parola, stato):
    """Ricorda se la cartella è dentro `.git` o tra i ganci ("forse" se è una variabile), e il ramo della cartella com'è scritta."""
    cartella = _risolvi(parola, stato["variabili"], stato["annidati"])
    if _DINAMICO.search(cartella):
        prima = stato["dove"]
        stato["dove"] = _con_il_posto({"git": "forse", "ganci": "forse"}, None, prima)
        stato["dove"]["anche"] = tuple(filter(None, (prima.get("veniva"), prima.get("qui"), *prima.get("anche", ()))))
        return
    prima = stato["dove"]
    ganci = _FILE_GANCI.search(cartella) is not None or (
        prima["git"] is True and _GANCI_DENTRO_GIT.match(cartella) is not None)  # `cd .git && cd hooks`
    dopo = {"git": _entra_in_git(cartella), "ganci": ganci}
    if os.path.normpath(cartella) == ".":  # G57c: `cd .` resta dov'è
        dopo = {k: dopo[k] or prima[k] for k in dopo}
    if prima["ganci"] is True or "ganci" in prima.get("passati", ()):  # G57d: `(cd /tmp); rm pre-push`: forse si è ancora lì
        dopo["ganci"] = dopo["ganci"] or "forse"
    stato["dove"] = _con_il_posto(dopo, _unisci(prima.get("qui"), cartella), prima)
    _anche_dalle_vicine(cartella, prima, stato["dove"])
    if cartella.startswith(("-", "+")):  # `cd -`, `pushd +1`
        _torna_indietro(stato, prima.get("veniva") if cartella == "-" else prima.get("qui"))
    if "posti" in stato:  # qui i posti possibili si moltiplicano: resta solo se la cartella è del lucchetto
        stato["dove"].update(qui=None, veniva=None)
    if stato["ramo_di"]:
        stato["ramo"] = stato["ramo_di"](cartella)


def _anche_dalle_vicine(cartella, prima, dove):
    """G57d: `cd cartella` anche partendo dalle altre cartelle dove forse ci si trovava (`prima["anche"]`)."""
    if prima.get("anche"):
        anche = tuple(filter(None, (_unisci(vicina, cartella) for vicina in prima["anche"])))
        dove.update(anche=anche, sopra=dove["sopra"] or any(_lucchetto_sotto(vicina, anche) for vicina in anche))


def _torna_indietro(stato, dove_era):
    """G57c: `cd -` e `popd` possono riportare in una cartella del lucchetto o di git dove si è già passati."""
    dove = stato["dove"]
    sopra = dove.get("sopra", True) or dove_era is None or bool(_lucchetto_sotto(dove_era, (dove.get("inizio"),)))  # G57d
    forse = {k: dove[k] or ("forse" if k in dove.get("passati", ()) else False) for k in ("git", "ganci")}
    stato["dove"] = {**dove, **forse, "qui": dove_era, "sopra": sopra}
    if "posti" in stato:
        stato["posti"] = [(stato["ramo"], stato["dove"])]


# G57d: lanciano un testo con `-c` (`script -qc 'rm x' /dev/null`). Per gli ultimi due conta solo se parla del lucchetto o cancella
# senza nomi: il resto lo guarda già il giudizio sulle strade (G91c)
_LANCIANO_UN_TESTO = {"script": "", "su": "", "runuser": "hook|pre-push|-delete|xargs", "flock": "hook|pre-push|-delete|xargs"}


_MASSIMO_VICINE = 8  # cartelle dove forse ci si trova: oltre, nel dubbio il lucchetto è vicino


def _resta_anche(prima, stato, solo_le_vie=False):
    """G57d: un `cd` che può non aver cambiato la cartella dei comandi dopo: si guarda anche in quella di `prima`."""
    def con_quella(dove):
        if solo_le_vie:  # G80f: chiusa la parentesi le cartelle possibili sono quelle di prima, e basta
            dove = {**{k: v for k, v in dove.items() if k not in _VIE}, **{k: prima[k] for k in _VIE if k in prima}}
        elif any(dove.get(k) != prima.get(k) for k in _VIE):  # G80e: anche quelle di prima (`cd a &`, poi `cd -`)
            dove = {**dove, **{k: _poche((*dove.get(k, _SENZA_VIE[k]), *prima.get(k, _SENZA_VIE[k]))) for k in _VIE}}
        if dove.get("qui") == prima.get("qui") and dove.get("sopra") == prima.get("sopra"):
            return dove
        anche = dict.fromkeys(filter(None, (*dove.get("anche", ()), prima.get("qui"), *prima.get("anche", ()))))
        return {**dove, "anche": tuple(anche)[:_MASSIMO_VICINE + 1], "sopra": dove.get("sopra", True) or prima.get("sopra", True)}

    def ramo_con_quella(ramo, dove):
        ramo_di = stato.get("ramo_di")
        vie = dove.get("vie", ()) if ramo_di and prima is not dove else ()
        return _piu_delicato([ramo, *(_ForseMain("main") if via is None else ramo_di(via) for via in vie if via is None or _c_e(via, dove))])

    if "posti" in stato:
        posti = [(ramo, con_quella(dove)) for ramo, dove in stato["posti"]]
        stato["posti"] = [(ramo_con_quella(ramo, dove), dove) for ramo, dove in posti]
    stato["dove"] = con_quella(stato["dove"])
    stato["ramo"] = ramo_con_quella(stato.get("ramo", ""), stato["dove"])


_A_LATO = re.compile(r"\n*(?:\|(?!\|)|&(?!&))")  # G80e: quello che c'è davanti gira in un'altra shell: `cd x | …`, `cd x &` e a capo
_DOPO_UNA_BARRA = re.compile(r"(?<!\|)\|&?\n*$")


def _apre_un_file(segmento):
    """G80e: il comando apre un file, o un canale, che può non esserci: allora non parte."""
    return not {*segmento["scritture"], *segmento["letti"]} <= {"/dev/null"} or segmento.get("canale_dubbio", False)


def _cd_incerto(segmento, dove):
    """G57d: il `cd` può non partire (`false || cd docs`, `[ -d x ] && cd x`, `then cd docs`), vale solo per sé (`cd docs | x`,
    `cd docs &`) o porta in una cartella che non c'è."""
    qui, nuova = dove.get("qui") or "", os.path.join(tempfile.gettempdir(), "provvisoria")  # `cd "$(mktemp -d)"`: ci sarà
    # G80e: anche dopo una barra (`ls | cd x`), o se apre un file: quando il file non si apre, `cd` non parte
    # e subito dopo una parentesi: in zsh `if ((0)) cd x` non ha bisogno di `then`
    if segmento["segno"].endswith(")") or _DOPO_UNA_BARRA.search(segmento["segno"]) or _A_LATO.match(segmento["poi"]) or _apre_un_file(segmento):
        return True
    return (re.search(r"\|\||&&", segmento["segno"]) or segmento["poi"] in ("|", "|&", "&") or segmento["parole"][0] in _COMINCIA
            or segmento["parole"][0] not in _CAMBIANO_CARTELLA  # G80f: `command cd x` in zsh non sposta la shell
            or (qui.startswith("/") and qui != nuova and not os.path.isdir(qui)))


def _dopo_un_cd(segmento, prima, stato, sospeso):
    """G57d: un `cd` incerto. Finché i comandi dopo sono uniti con `&&` partono solo se è andato bene: il dubbio resta in
    `sospeso` fino alla fine di quella fila."""
    if stato["dove"] is prima or not segmento["parole"] or not _cd_incerto(segmento, stato["dove"]):
        return
    # G80f: `command cd x && …` in zsh riesce senza spostare la shell (sul Mac c'è un programma `cd`): lì il dubbio vale subito
    if segmento["poi"] == "&&" and "||" not in segmento["segno"] and segmento["parole"][0] in (*_CAMBIANO_CARTELLA, *_COMINCIA):
        sospeso.append(prima)
    else:
        _resta_anche(prima, stato)


def _segui_le_tonde(segno, stato, aperte, sospeso, modello=False):
    """G57d: `(cd docs); find .`: chiusa la parentesi si torna dov'era la shell prima; finita la fila di `&&` vale il dubbio.
    G80e: la parentesi dopo un `modello` di `case` (`case x in a)`) non chiude una sottoshell: si resta anche dove si è."""
    while sospeso and segno != "&&":
        _resta_anche(sospeso.pop(), stato)
    for tonda in re.sub("[^()]", "", segno):
        if tonda == "(":
            aperte.append(stato["dove"])
        elif aperte and modello:
            _resta_anche(aperte[-1], stato)
        elif aperte:
            _resta_anche(aperte.pop(), stato, True)


# G80e: chi apre un blocco, e la parola che lo chiude; in zsh anche una graffa (`if [[ a ]] { …; }`)
_FINE_DEI_BLOCCHI = {"if": ("fi", "}"), "case": ("esac",), "{": ("}",),
            **dict.fromkeys(("while", "until", "for", "select", "foreach", "repeat"), ("done", "end", "}"))}
_PRIMA_DI_UN_NOME = ("coproc", "function")  # `coproc NOME { …; }`, `function f { …; }`
_CHIUDONO = {parola for chiude in _FINE_DEI_BLOCCHI.values() for parola in chiude}
_SEGNALI_DI_OGNI_COMANDO = {"DEBUG", "ERR", "ZERR", "RETURN", "CHLD", "SIGCHLD"}
_TETTO_RIPETIZIONI = 8  # quante volte si rilegge un ciclo che cambia cartella: oltre, non si sa dove si arriva


class _Blocchi:
    """G80e: i blocchi aperti (`if`, i cicli, `case`, `{ …; }`) mentre si leggono i pezzi di un comando. Quello che c'è dentro
    può non partire, o partire più volte: un `cd` scritto lì, anche non per primo, lascia possibili tutte le cartelle."""

    def __init__(self, segmenti, stato, profondita):
        self.segmenti, self.stato, self.profondita = segmenti, stato, profondita
        self.file: dict = {}  # per ogni livello, la cartella dove comincia l'ultima fila di `&&`: `cd a && cd b &` non sposta niente
        self.aperti: list = []  # la parola che apre, dove comincia, se può non partire, le cartelle da non dimenticare

    def modello(self, i):
        """Vero se la parentesi davanti al pezzo `i` chiude il modello di un `case` (`case x in a) …`), non una sottoshell."""
        prima = self.segmenti[i - 1] if i and self.aperti and self.aperti[-1][0] == "case" else None
        return prima is not None and self.segmenti[i]["segno"].startswith(")") and (
            "case" in prima["parole"] or re.search(r";[;&|]|\($", prima["segno"]) is not None)

    def prima_di(self, i, sospeso):
        """Prima di giudicare il pezzo `i`: chiude, divide e apre i blocchi che dicono i segni e le sue prime parole."""
        segno = self.segmenti[i]["segno"]
        if re.search(r";[;&|]", segno):
            self._un_altro_ramo()
        if not re.search(r"(?:&&|\||\(\))\n*$", segno):
            self.file[len(self.aperti)] = self.stato["dove"]
        parole = self.segmenti[i]["parole"]
        for parola in parole:
            if parola in _CHIUDONO:
                return self._chiude(parola, i, sospeso)
            if parola in ("else", "elif"):
                self._un_altro_ramo()
            if parola in _FINE_DEI_BLOCCHI:
                self._apre(parola, i, sospeso)
            if parola not in _COMINCIA and parole[0] not in _PRIMA_DI_UN_NOME:
                break
        return None

    def dopo(self, i, prima):
        """Dopo il pezzo `i`: se finisce con `&`, tutta la fila di `&&` è partita in un'altra shell. `prima`: dov'era un blocco."""
        if re.match(r"\n*&(?!&)", self.segmenti[i]["poi"]):
            _resta_anche(self.file.get(len(self.aperti), prima), self.stato)
        parole = self.segmenti[i]["parole"]
        if "trap" in parole and _SEGNALI_DI_OGNI_COMANDO.intersection(map(str.upper, parole)) and re.search(r"\b(?:cd|pushd|popd)\b|\$", " ".join(parole)):
            _resta_anche({**self.stato["dove"], "vie": (None,)}, self.stato)  # `trap 'cd x' DEBUG`: ci si sposta a ogni comando

    def _apre(self, parola, i, sospeso):
        """Un blocco fra graffe parte di sicuro solo se comincia il comando: non dopo `&&`, `|`, `f()` o un'altra parola."""
        segmento = self.segmenti[i]
        di_una_funzione = i > 0 and self.segmenti[i - 1]["parole"][:1] == ["function"] and len(self.segmenti[i - 1]["parole"]) == 2  # la graffa a capo
        forse = parola != "{" or segmento["parole"][0] != "{" or segmento["segno"].strip(";\n") != "" or di_una_funzione
        # `cd a && { …; }`: se `cd` non parte non parte nemmeno il blocco, e si resta dove si era
        self.aperti.append((parola, i, forse, [self.stato["dove"], *sospeso]))
        self.file[len(self.aperti)] = self.stato["dove"]

    def _un_altro_ramo(self):
        """`else`, `elif`, `;;`: il ramo appena letto può non essere partito."""
        if self.aperti:
            cartelle = self.aperti[-1][3]
            cartelle.append(self.stato["dove"])
            _resta_anche(cartelle[0], self.stato)

    def _chiude(self, parola, i, sospeso):
        """La fine di un blocco: da qui valgono anche le cartelle di prima e quelle dei suoi rami."""
        posto = next((n for n in range(len(self.aperti) - 1, -1, -1) if parola in _FINE_DEI_BLOCCHI[self.aperti[n][0]]), None)
        if posto is None:
            return None
        apre, inizio, forse, cartelle = self.aperti[posto]
        del self.aperti[posto:]
        if apre == "{" and self.aperti and self.segmenti[inizio]["segno"].endswith(")") and "done" in _FINE_DEI_BLOCCHI[self.aperti[-1][0]]:
            _, inizio, _, altre = self.aperti.pop()  # `for i (1 2) { …; }` di zsh: la graffa chiude il ciclo
            apre, cartelle = "for", [*altre, *cartelle]
        risultato = self._ancora(self.segmenti[inizio:i], cartelle[0]) if "done" in _FINE_DEI_BLOCCHI[apre] else None
        poi = self.segmenti[i]["poi"]
        # `{ …; } < file`: se il file non si apre il blocco non parte
        forse = forse or _apre_un_file(self.segmenti[i])
        if apre == "{" and poi == "&&" and "||" not in self.segmenti[inizio]["segno"]:
            sospeso += cartelle if forse else []  # `[ -d x ] && { cd x; } && …`: dopo `&&` il blocco è partito
        elif forse or _A_LATO.match(poi):
            for dove in cartelle:
                _resta_anche(dove, self.stato)
        return risultato

    def _vie(self, dove):
        """Le cartelle possibili; se si sa da dove parte la sessione, intere: a forza di `cd ..` si arriva in cima e ci si resta."""
        partenza = _partenza(dove)
        return {via if via is None or not partenza else os.path.normpath(os.path.join(partenza, os.path.expanduser(via)))
                for via in dove.get("vie", (".",))}

    def _ancora(self, corpo, prima):
        """Il corpo di un ciclo, riletto da dove arriva: `for i in 1 2; do git …; cd ../x; done`."""
        viste = self._vie(prima)
        for _ in range(_TETTO_RIPETIZIONI if _partenza(prima) else 3):  # senza la partenza non si sa quali cartelle ci sono davvero
            adesso = self._vie(self.stato["dove"])
            if adesso <= viste:
                return None
            if _troppi_pezzi(corpo, _CORPI_RILETTI):
                return ("blocca", MOTIVO_CHIARO)
            viste |= adesso
            copia = _copia_dello_stato(self.stato)
            risultato, _ = _giudica_i_pezzi(corpo, copia, self.profondita)
            if risultato:
                return risultato
            _resta_anche(copia["dove"], self.stato)
        if _partenza(prima) and not self._vie(self.stato["dove"]) <= viste:
            _resta_anche({**self.stato["dove"], "vie": (None,)}, self.stato)
        return None


def _testi_annidati(nome, argomenti, testi):
    """I testi che il comando esegue come comandi: `sh -c`, i testi dati a una shell, `eval`, `alias`."""
    if _e_shell(nome):
        dentro = _comando_della_shell(argomenti)
        return ([dentro] if dentro is not None else []) + (testi if _esegue_l_ingresso(nome, argomenti) else [])
    if nome in ("source", "."):
        return testi
    if nome in _LANCIANO_UN_TESTO:  # G57d
        return [t for t in _valori_delle_opzioni(argomenti, ("--command",), "c", "") if re.search(_LANCIANO_UN_TESTO[nome], t, re.I)]
    if nome == "eval":
        return [" ".join(argomenti)]
    if nome == "alias":
        return [p.split("=", 1)[1] for p in argomenti if "=" in p]
    if nome == "git":
        return _testi_di_git(argomenti)  # G81: `rebase --exec`, `-c core.pager=…`, `bisect run`, …
    return []


def _segno_di_xargs(opzioni):
    """Il segno che `xargs -I{}`, `-I {}`, `-i`, `--replace`, `-J %` sostituisce con ogni riga; None se non c'è."""
    segno = None
    for i, parola in enumerate(opzioni):
        if parola in ("-I", "-J") and i + 1 < len(opzioni):
            segno = opzioni[i + 1]
        elif parola.startswith(("-I", "-J")) and len(parola) > 2:
            segno = parola[2:]
        elif parola in ("-i", "--replace"):
            segno = "{}"
        elif parola.startswith(("-i", "--replace=")):
            segno = parola.removeprefix("--replace=").removeprefix("-i")
    return segno or None


def _comandi_lanciati(nome, argomenti):
    """I comandi che `xargs` e `find -exec` lanciano con nomi che il guardiano non vede."""
    if nome == "xargs":
        opzioni, inizio = _opzioni_e_resto(argomenti, ("-I", "-n", "-L", "-P", "-s", "-E", "-d", "-J", "-R", "-S"))
        segno = _segno_di_xargs(argomenti[:inizio])
        # il segno diventa un pezzo che non si conosce: `xargs -I{} sh -c {}` esegue un testo che non si sa leggere
        return [[p.replace(segno, "$__xargs__") if segno else p for p in argomenti[inizio:]]]
    if nome != "find":
        return []
    lanciati = []
    for i, parola in enumerate(argomenti):
        if parola in ("-exec", "-execdir", "-ok", "-okdir"):
            fine = next((j for j in range(i + 1, len(argomenti)) if argomenti[j] in (";", "+")), len(argomenti))
            lanciati.append(argomenti[i + 1:fine])
    return lanciati


# ---------------------------------------------------------------------------------------------------------------
# G57d: le cancellazioni che non scrivono i nomi (`find … -delete`, `… | xargs rm`). Conta da dove partono e che cosa possono
# prendere: si guarda se il lucchetto è fra i file che il comando trova. Quello che non si sa leggere vale «può prenderlo».
#
# LIMITE, da sapere: un codice in riga che cancella partendo da una cartella SOPRA quella del lucchetto, senza nominarlo, da
# qui non si distingue da una pulizia normale. Lì vale la copia del lucchetto fuori dal progetto (G57b).
# ---------------------------------------------------------------------------------------------------------------
_CANCELLANO = _TOCCA_GANCI | _SCRIVE_TUTTI
_SONO_FIND = {"find", "gfind"}
_ELENCANO = {"ls", "echo", "printf"}  # davanti a `| xargs rm`: i nomi sono le loro parole
_STAMPE_DI_FIND = {"-print", "-print0", "-ls", "-printf", "-fprint", "-fprint0", "-fls", "-fprintf"}
_FIND_SEMPRE_VERI = {"-depth", "-d", "-xdev", "-mount", "-noleaf", "-follow", "-daystart", "-true", "-prune", "-delete", "-print",
                     "-print0", "-ls", "-a", "-and"}
_FIND_CON_VALORE = set("""-amin -anewer -atime -cmin -cnewer -context -ctime -fls -fprint -fprint0 -fstype -gid -group -ilname -iname
    -inum -ipath -iregex -iwholename -links -lname -maxdepth -mindepth -mmin -mtime -name -newer -path -perm -printf -regex
    -regextype -samefile -size -type -uid -used -user -wholename -xtype""".split())
_FIND_FINE_DI_UN_LANCIO = {"-exec", "-execdir", "-ok", "-okdir"}
_MODELLO_STRANO = re.compile(r"[\\$`]|\[[\^:.=]|\[\[")  # un modello che Python non legge come `find`
_VERO_O_FALSO = (True, True)
_MASSIMO_TONDE = 50


def _lucchetto_sotto(cartella, vicine):
    """G57d: dove sta il lucchetto partendo da `cartella` (`tools/git-hooks/pre-push`); None se c'è ma non si sa dove. Si guarda sul
    disco il progetto di quella cartella, di quelle `vicine` e di questo guardiano; se la cartella non c'è, solo il nome."""
    intero = os.path.expanduser(cartella)
    if not intero.startswith("/"):
        return [None] if _copre_i_ganci(intero) else []
    if not os.path.isdir(intero):
        return ["git-hooks/pre-push"] if os.path.basename(intero).lower() == "tools" else []
    basi = {intero, os.path.dirname(intero), _RADICE}
    for sopra in vicine:
        while sopra and sopra.startswith("/") and sopra not in basi:
            basi.add(sopra)
            sopra = os.path.dirname(sopra)
    partenza = os.path.realpath(intero).rstrip("/") + "/"
    posti = {os.path.realpath(posto) + "/pre-push" for posto in (os.path.join(base, "tools", "git-hooks") for base in basi)
             if os.path.isdir(posto)}
    return sorted(posto[len(partenza):] for posto in posti if posto.lower().startswith(partenza.lower()))


_ADESSO_O_PRIMA = re.compile(r"\$(?:(OLD)?PWD\b|\{(OLD)?PWD\})(?=/|$)")


def _con_la_cartella_nota(percorso, dove):
    """G57d: `~+/tools` e `$OLDPWD` con la cartella che il guardiano conosce. Dopo un `cd` incerto non si sa quale sia quella di
    prima: resta com'è."""
    trovato = _ADESSO_O_PRIMA.match(percorso)
    if not trovato:
        return percorso
    prima = trovato.group(1) or trovato.group(2)
    nota = "." if not prima else None if dove.get("anche") else dove.get("veniva")
    return nota + percorso[trovato.end():] if nota else percorso


def _oscuro_dal_lucchetto(percorso, dove):
    """G57d: il posto da cui parte `find` ha un pezzo che non si legge: vero se può essere sopra o dentro la cartella del lucchetto."""
    if not _solo_una_variabile(percorso) or _JOLLY.search(percorso):
        return _puo_coprire(percorso) or bool(_giudica_file(percorso, dove, False))
    # `find $D -delete`: se `$D` è vuota `find` parte da qui; `~-` e `~1` possono portare dovunque si è stati
    return re.search("OLDPWD|DIRSTACK", percorso) is not None or bool(_lucchetto_da(".", dove))


def _lucchetto_da(posto, dove):
    """G57d: come `_lucchetto_sotto`, per un posto scritto nel comando da cui `find` parte."""
    percorso, qui, vicine = _con_la_cartella_nota(_percorso_pulito(posto), dove), dove.get("qui"), dove.get("anche", ())
    if _DINAMICO.search(percorso):
        return [None] if _oscuro_dal_lucchetto(percorso, dove) else []
    adesso, sopra = os.path.normpath(percorso) == ".", dove.get("sopra", True)
    dentro = _giudica_file(percorso, dove, False) or (adesso and (dove["ganci"] or dove["git"] is True))
    if dentro or (len(vicine) > _MASSIMO_VICINE and sopra):
        return [None]
    if qui is None and not percorso.startswith(("/", "~")) and (sopra if adesso else _copre_i_ganci(percorso)):
        return [None]
    interi = filter(None, (_unisci(cartella, percorso) for cartella in (qui, *vicine)))
    return [sotto for intero in dict.fromkeys(interi) for sotto in _lucchetto_sotto(intero, (qui, dove.get("inizio"), *vicine))]


class _EspressioneDiFind:
    """G57d: legge i filtri di `find` per un file solo, il lucchetto, e dice se può arrivare a una delle `azioni`. Ogni pezzo vale
    (può essere vero, può essere falso): quello che non si sa leggere vale tutti e due."""

    def __init__(self, parole, visto, azioni):
        self.parole, self.visto, self.azioni, self.arriva = deque(parole), visto, azioni, False

    def lista(self, attiva=True):
        """Fino alla parentesi che chiude, o alla fine: `a -o b`, `a , b`."""
        vero, falso = False, True
        while True:
            uno = self._catena(attiva and falso)
            vero, falso = vero or uno[0], falso and uno[1]
            segno = self._togli()
            if segno == ",":
                vero, falso = False, True
            elif segno not in ("-o", "-or"):
                return vero, falso

    def _togli(self):
        return self.parole.popleft() if self.parole else ""

    def _catena(self, attiva):
        vero, falso = True, False
        while self.parole and self.parole[0] not in ("-o", "-or", ",", ")"):
            uno = self._termine(attiva and vero)
            vero, falso = vero and uno[0], falso or uno[1]
        return vero, falso

    def _termine(self, attiva):
        girato, parola = False, self._togli()
        while parola in ("!", "-not"):
            girato, parola = not girato, self._togli()
        if parola == "(":
            uno = self.lista(attiva)
        else:
            self.arriva = self.arriva or (attiva and parola in self.azioni)
            uno = self._prova(parola)
        return uno[::-1] if girato else uno

    def _prova(self, parola):
        if parola in _FIND_SEMPRE_VERI:
            return True, False
        if parola in ("-false", "-empty"):  # il lucchetto non è un file vuoto
            return False, True
        if parola in _FIND_FINE_DI_UN_LANCIO:
            prima = ""
            while self.parole and not (parola == ";" or (parola == "+" and prima == "{}")):
                prima, parola = parola, self._togli()
            return _VERO_O_FALSO
        if parola == "-fprintf":
            self._togli()
        if parola in _FIND_CON_VALORE or parola.startswith(("-newer", "-fprintf")):
            return self._con_il_valore(parola, self._togli())
        return _VERO_O_FALSO

    def _con_il_valore(self, parola, valore):
        if parola in ("-type", "-xtype"):
            return "f" in valore.split(","), "f" not in valore.split(",")
        testo = {"name": "pre-push", "path": self.visto, "wholename": self.visto}.get(re.sub("^-i?", "", parola))
        if testo is None or _MODELLO_STRANO.search(valore):
            return _VERO_O_FALSO
        senza_maiuscole = parola.startswith("-i")
        combacia = fnmatch.fnmatchcase(*((testo.lower(), valore.lower()) if senza_maiuscole else (testo, valore)))
        return combacia, not combacia


def _troppo_in_fondo(espressione, sotto):
    """G57d: `-maxdepth 1` non arriva a un file che sta tre cartelle più giù."""
    limiti = [v for p, v in zip(espressione, espressione[1:]) if p == "-maxdepth"]
    return sotto is not None and any(v.isdigit() and int(v) <= sotto.count("/") for v in limiti)


def _parti_di_find(argomenti):
    """G57d: (i posti da cui `find` parte, i filtri e le azioni)."""
    inizio = 0
    while inizio < len(argomenti) and _PRIMA_DEI_POSTI.fullmatch(argomenti[inizio]):
        inizio += 2 if argomenti[inizio] == "-D" else 1
    fine = next((i for i in range(inizio, len(argomenti)) if argomenti[i][:1] in ("-", "(", "!", ",")), len(argomenti))
    return argomenti[inizio:fine] or ["."], argomenti[fine:]


def _filtri_oscuri(espressione):
    """G57d: un pezzo che la shell può spezzare in più parole (`$X`), o troppe parentesi: i filtri non si sanno leggere."""
    return any(re.search(r"[$`]", p) for p in espressione) or espressione.count("(") > _MASSIMO_TONDE or "-files0-from" in espressione


def _arriva_al_lucchetto(espressione, visto, stampa):
    """G57d: vero se `find` cancella il file che chiama `visto` (None: non si sa) o, con `stampa`, ne scrive il nome."""
    azioni = {"-delete"} | (_STAMPE_DI_FIND if stampa else set())
    lettura = _EspressioneDiFind(espressione, visto, azioni)
    vero, _ = lettura.lista()
    return lettura.arriva or (stampa and vero and not azioni.intersection(espressione))


def _find_prende(argomenti, dove, stampa=False):
    """G57d: vero se `find` con questi argomenti può cancellare il lucchetto o, con `stampa`, scriverne il nome."""
    if not (stampa or "-delete" in argomenti):
        return False
    posti, espressione = _parti_di_find(argomenti)
    trovati = [(posto, sotto) for posto in posti for sotto in _lucchetto_da(posto, dove) if not _troppo_in_fondo(espressione, sotto)]
    if trovati and _filtri_oscuri(espressione):
        return True
    return any(_arriva_al_lucchetto(espressione, None if sotto is None else f"{posto.rstrip('/')}/{sotto}", stampa) for posto, sotto in trovati)


def _parole_di_find(parole, stato):
    """G57d: le parole con i valori delle variabili; una che diventa più parole (`-name $X`) resta un pezzo che non si legge."""
    risolte = ((p, _risolvi(p, stato["variabili"], stato["annidati"])) for p in parole)
    return ["$" if "$" in p and re.search(r"\s", letta) else letta for p, letta in risolte]


def _nomi_dalla_barra(riga, stato):
    """G57d: la riga prima di `| xargs rm` può scrivere il nome del lucchetto."""
    parole = _parole_di_find(riga, stato)
    nomi = [os.path.basename(p) for p in parole]
    posto = next((i for i, nome in enumerate(nomi) if nome in _SONO_FIND), None)
    if posto is not None:
        return _find_prende(parole[posto + 1:], stato["dove"], True)
    if nomi[:1] and nomi[0] in _ELENCANO:
        return any(not _solo_una_variabile(p) or _JOLLY.search(p) for p in parole[1:] if _giudica_file(p, stato["dove"], False))
    return False


def _cancella_senza_nomi(nome, argomenti, segmento, stato):
    """G57d: `find … -delete` e `… | xargs rm`: vero se possono prendere il lucchetto."""
    if nome in _SONO_FIND:
        return _find_prende(_parole_di_find(argomenti + segmento["riga"][segmento["fino"]:], stato), stato["dove"])
    if nome != "xargs" or not any(_nome_del_programma(_comando_lanciato(p)[0]) in _CANCELLANO for p in _comandi_lanciati(nome, argomenti)):
        return False
    if stato["dove"]["ganci"]:
        return True
    prima = segmento["prima_della_barra"]
    while prima:
        riga, prima = prima
        if _troppe_riletture(stato, len(riga)) or _nomi_dalla_barra(riga, stato):
            return True
    return False


def _motivo_del_comando(nome, argomenti, testi, stato, da_xargs):
    """Codice in riga, file scritti o toccati, invii e `gh api` che non si sanno leggere: il motivo, o None."""
    motivo = _codice_vietato(argomenti, testi, stato["dove"]) if _INTERPRETE.fullmatch(nome) or nome == "expect" else None
    motivo = motivo or _codice_a_github(nome, argomenti, testi)
    scritti, toccati = _bersagli(nome, argomenti)
    for bersaglio, config in [*((b, True) for b in scritti), *((b, False) for b in toccati)]:
        percorso = _risolvi(bersaglio, stato["variabili"], stato["annidati"])
        motivo = motivo or (None if _file_ignoto(percorso, stato) else _giudica_file(percorso, stato["dove"], config))
    for bersaglio in _altri_bersagli(nome, argomenti):  # G57
        percorso = _risolvi(bersaglio, stato["variabili"], stato["annidati"])
        motivo = motivo or (None if _solo_una_variabile(percorso) else _giudica_file(percorso, stato["dove"]))
    if nome == "git":
        motivo = motivo or _giudica_git(argomenti, da_xargs, stato.get("stella_nuda", True))
        motivo = motivo or _rimette_i_ganci(argomenti, stato, da_xargs)
    elif nome == "gh":
        motivo = motivo or _gh_oscuro(argomenti, da_xargs, stato.get("continua", False))
    return motivo


def _da_eseguire(nome, argomenti, segmento, stato, profondita, da_xargs):
    """Controllo della PR 964: il testo che una shell riceve dalla barra (`echo '…' | bash`), il file che esegue
    (`bash <(echo …)`, `source <(…)`) e i comandi che `xargs` le passa (`… | xargs sh -c`)."""
    if _cancella_senza_nomi(nome, argomenti, segmento, stato):  # G57d
        return ("blocca", MOTIVO_SENZA_NOMI)
    script = _legge_comandi(nome, argomenti)
    script = script and _risolvi(script, stato["variabili"], stato["annidati"], False)
    if da_xargs and (nome in ("eval", "source", ".") or (_e_shell(nome) and script is not None)
                     or (_e_shell(nome) and not (_comando_della_shell(argomenti) or "").strip())):
        return ("blocca", MOTIVO_CHIARO)
    if segmento["da_pipe"] and _esegue_l_ingresso(nome, argomenti):
        stampa = _stampa(stato["prima"])  # giudicato sempre, qualunque cosa venga dopo il nome della shell
        return _esegui_testo(stampa, stato, profondita) if stampa is not None else ("blocca", MOTIVO_CHIARO)
    if script and _SEGNAPOSTO_TROVA.fullmatch(script):
        return _esegui_testo(script, stato, profondita)
    return None


def _comando_lanciato(parole):
    """G57c: il comando che `sudo`, `env` e gli altri di `_DAVANTI` fanno partire davvero, leggendo le opzioni di ognuno
    (`comune.passa_il_lanciatore`). Ritorna (parole, cartella dove lo lanciano: `env -C x`, `sudo -D x`, o None)."""
    parole, cartella, i = list(parole), None, 0
    while passo := comune.passa_il_lanciatore(parole, i):
        i, scelte = passo
        for scelta in scelte:
            # G101, G106: com'è scritta: `$X/..` e `x/..` non sono sempre la cartella di prima
            cartella = scelta if scelta.startswith("~") else os.path.join(cartella or "", scelta)
    return parole[i:], cartella


def _comandi_lanciati_da_altri(parole, stato):
    """G57c: i comandi (parole, cartella) dietro `sudo`, `env` e simili che la prima lettura non vede o vede altrove."""
    posti = [i for i, p in enumerate(parole) if os.path.basename(p).lower() in comune.LANCIATORI]
    if not posti:
        return
    prima, _ = _senza_davanti(parole, _copia_dello_stato(stato))
    # più avanti solo dove si cerca così (G96a), e non in un testo da stampare o da cercare
    dentro = stato.get("piu_avanti") and not _e_filtro(prima) and _nome_del_programma(prima) not in _STAMPANO
    for i in [0, *(posti if dentro else [])]:
        lanciate, cartella = _comando_lanciato(parole[i:])
        if lanciate and (cartella is not None or (i == 0 and lanciate != prima)):
            yield lanciate, cartella


def _giudica_pulito(segmento, stato, profondita, da_xargs=False):
    """Giudica un pezzo del comando pulito: ritorna ("blocca", motivo) o None. G57c: dietro `sudo`, `env` e simili si giudica
    anche il comando letto con le opzioni di quel programma, nella cartella dove lo lancia."""
    copia = _copia_dello_stato(stato)
    risultato = _giudica_un_inizio(segmento, stato, profondita, da_xargs)
    for lanciate, cartella in () if risultato else _comandi_lanciati_da_altri(segmento["parole"], copia):
        if _troppe_riletture(stato, len(segmento["parole"])):
            return ("blocca", MOTIVO_CHIARO)
        altra = _copia_dello_stato(copia)
        if cartella is not None:
            _cambia_cartella([cartella], altra, programma=True)
        risultato = _giudica_un_inizio({**segmento, "parole": lanciate}, altra, profondita, da_xargs)
        if risultato:
            break
    return risultato


def _giudica_un_inizio(segmento, stato, profondita, da_xargs):
    """Giudica un pezzo del comando pulito letto dalla sua prima parola: ritorna ("blocca", motivo) o None."""
    if stato.get("piu_avanti") and profondita > _PROFONDITA + 1:  # G96a: `zz xargs xargs xargs …`
        return ("blocca", MOTIVO_CHIARO)
    if _variabili_config(segmento["parole"]):
        return ("blocca", MOTIVO_TUTTI)
    altro_nome = _giudica_altro_nome(segmento, stato, profondita)
    if altro_nome:
        return altro_nome
    parole, interni = _senza_davanti(segmento["parole"], stato)
    # G81: `GIT_EDITOR='…' git commit`, `export GIT_PAGER=…`: il programma scritto davanti è un testo eseguito
    programmi = [p.split("=", 1)[1] for p in segmento["parole"][:len(segmento["parole"]) - len(parole)]
                 if p.split("=", 1)[0] in _AMBIENTE_PROGRAMMA and "=" in p]
    risultato = _primo_fermo(interni, stato, profondita)
    for programma in programmi:
        risultato = risultato or _esegui_testo(programma, stato, profondita)
    for bersaglio in segmento["scritture"]:
        motivo = _giudica_una_scrittura(_risolvi(bersaglio, stato["variabili"], stato["annidati"]), stato)
        risultato = risultato or (("blocca", motivo) if motivo else None)
    if risultato or not parole:
        return risultato
    distese, copia = _parole_distese(parole, stato), _copia_dello_stato(stato)
    risultato = _parole_lette(parole, stato, profondita)
    if risultato == "uguale":
        risultato = _giudica_le_parole(parole, segmento, stato, profondita, da_xargs)
    else:
        risultato = risultato or _con_le_variabili_fra_apici(parole, segmento, stato, profondita, da_xargs)
    return (risultato or _con_i_valori_distesi(distese, copia, stato, profondita)
            or _dal_valore_di_prima(parole, segmento, stato))


def _dal_valore_di_prima(parole, segmento, stato):
    """K98c: `P='log -1' git -C a\\ b $P`: chi rilegge il comando con il valore di `$P` crede a quello scritto davanti, ma la
    shell usa quello di prima. Il nome del comando si cerca anche nelle parole com'erano."""
    ignoto = _ignoto_davvero(_nome_del_comando_ignoto(parole[0], parole[1:]), segmento, stato)
    return ("blocca", MOTIVO_GIT_SENZA_NOME) if ignoto else None


def _con_le_variabili_fra_apici(parole, segmento, stato, profondita, da_xargs):
    """G80c: `eval '$C'`: fra apici il nome della variabile arriva intero al programma, che lo legge da sé. Il comando si
    giudica anche così, su una copia dello stato."""
    if not stato.get("fra_apici", set()) & set(stato["variabili"]) & _nomi_in(" ".join(parole[1:])):
        return None
    scritte = [parola.replace("\\$", "$") for parola in parole]  # `bash -c "\$C"`
    return _giudica_le_parole(scritte, segmento, _copia_dello_stato(stato), profondita, da_xargs)


def _giudica_le_parole(parole, segmento, stato, profondita, da_xargs):
    """Giudica un comando semplice dalla prima parola e, nella lettura di G96a, anche più avanti."""
    risultato = _giudica_dal_nome(parole, segmento, stato, profondita, da_xargs) or _giudica_il_codice_da_qui(parole, segmento, stato, profondita)
    if risultato or not stato.get("piu_avanti"):
        return risultato
    if "strade" in stato:
        _guarda_i_nomi_oscuri(parole, segmento, stato, profondita)
    return _giudica_piu_avanti(parole, segmento, stato, profondita, da_xargs)


# G59: un pezzo di parola che la shell riempie, anche con niente: `${x}`, `${x:-${y}}`, `$@`, `$x`, il segnaposto di `$(…)`
_PEZZO_CHE_SI_APRE = r"\$(?:__annidato\d+__|\{(?:[^{}]|\{[^{}]*\})*\}|[@*#?!$-]|(?!__annidato)\w*%s)"
_SI_APRE_NELLA_PAROLA = re.compile(_PEZZO_CHE_SI_APRE % "")
# `g${x}it`, `gi$(true)t`, `/usr/bin/g$@h`: git o gh con in mezzo un pezzo che può essere vuoto. Le virgolette qui non ci sono
# più: `g$x""it` si legge `g$xit`, per questo `$x` prende meno lettere che può
_NOME_SPEZZATO = re.compile("(?:.*/)?g(?:P){0,20}(?:i(?:P){0,20}t|h)".replace("P", _PEZZO_CHE_SI_APRE % "?"), re.I | re.S)


def _nome_spezzato(parola):
    """G59: quale fra git e gh è la parola, se è scritta in due pezzi con in mezzo qualcosa che la shell può far sparire."""
    if "$" not in parola or not _NOME_SPEZZATO.fullmatch(parola):
        return ()
    return ("git",) if parola[-1] in "tT" else ("gh",)


def _nome_del_comando_ignoto(programma, argomenti):
    """G59: dopo git (o un nome che la shell può far diventare git o gh: `g${x}it`, `g$(true)it`) il nome del comando arriva da
    un testo (`$P`, `$(…)`, apici inversi). Le parole sono già divise come fa la shell: uno spazio dietro una barra (`-C a\\ b`),
    le virgolette dentro altre virgolette (`-c "x=\\" y"`) e un rinvio in mezzo (`2>/dev/null`) non nascondono dove comincia.
    `_GIT_SENZA_NOME`, che cerca nel testo, lì si perde. Un programma scritto tutto con una variabile lo guardano già
    `_sotto_da_un_testo` e `_parole_lette`: qui serve almeno una lettera del nome. Ritorna la parola che non si legge, o ""."""
    nome = os.path.basename(_SI_APRE_NELLA_PAROLA.sub("*", programma)).lower()
    possibili = [p for p in _SORVEGLIATI if _LETTERE_DEL_NOME.search(nome) and _puo_essere(nome, (p,))]
    # solo l'inizio della parola: in un codice, dopo un apice girato, `status; eval $T` sembra una parola sola
    nomi = (nome for p in possibili for nome in _nomi_del_sottocomando([p, *argomenti]))
    return next((nome for nome in nomi if re.match(r"[^\s;&|$`]*[$`]", nome)), "")


def _ignoto_davvero(nome, segmento, stato):
    """G59: `nome`, al posto del nome del comando, può davvero diventarlo? Conta solo nelle letture aggiunte, dopo quelle di
    sempre che danno un motivo più preciso. No se il comando scrive il suo valore (`S=status; $G $S`): si giudica il valore. K98c:
    un valore scritto davanti allo stesso comando (`S=status $G $S`) non conta, la shell usa quello di prima. No se è un file
    fra virgolette (`"$D/x"`): una barra, e nessuna variabile che la shell spezza (`nude`)."""
    nomi = _nomi_in(nome)
    scritti = set(stato["variabili"]) - {p.split("=", 1)[0] for p in segmento["parole"] if _ASSEGNA.match(p)}
    if not nome or not stato.get("piu_avanti") or (nomi and nomi <= scritti):
        return False
    if "/" in _SI_APRE_NELLA_PAROLA.sub("", nome):
        return "nude" in stato and (not nomi or bool(nomi & stato["nude"]))
    return True


def _giudica_dal_nome(parole, segmento, stato, profondita, da_xargs):
    """Giudica un comando semplice: `parole[0]` è il nome del programma. Ritorna ("blocca", motivo) o None."""
    nome, argomenti = os.path.basename(parole[0]).lower(), parole[1:]
    if _DINAMICO.search(parole[0]) and any(p.lower() in _SOTTO_PERICOLOSI for p in argomenti):
        return ("blocca", MOTIVO_CHIARO)
    if nome in _cambiano_cartella(stato):
        return _cambia_cartella(argomenti, stato, nome == "pushd")
    if nome == "popd":
        return _popd(stato)
    testi = list(segmento["ingressi"]) + (stato["corpi"] if segmento["testo_incorporato"] else [])
    risultato = _da_eseguire(nome, argomenti, segmento, stato, profondita, da_xargs)
    if segmento["da_pipe"] and stato["prima"]:
        testi.append(" ".join(stato["prima"]))  # per il codice in riga (`python3`), che lo legge come testo
    for testo in _testi_annidati(nome, argomenti, testi):
        risultato = risultato or _esegui_testo(testo, stato, profondita)
    for lanciato in _comandi_lanciati(nome, argomenti):
        risultato = risultato or _giudica_pulito({**_nuovo_segmento(False), "parole": lanciato}, stato,
                                                 profondita + 1, True)
    if risultato or nome in ("xargs", "find"):
        return risultato or _con_la_barra(nome, argomenti, segmento, stato)
    motivo = _motivo_del_comando(nome, argomenti, testi, stato, da_xargs)
    if motivo:
        return ("blocca", motivo)
    return _giudica_il_sottocomando(parole[0], argomenti, segmento, stato)


def _con_la_barra(nome, argomenti, segmento, stato):
    """K99a: `echo '-X PATCH repos/a/b …' | xargs gh api`: il comando di gh con in fondo le parole che `xargs` riceve, se si leggono."""
    arriva = _stampa(stato["prima"]) if nome == "xargs" and segmento["da_pipe"] else None
    lanciati = [c for c in _comandi_lanciati(nome, argomenti) if _nome_del_programma(c) == "gh"] if arriva else []
    return next(filter(None, (_segmento([*c, *arriva.split()], stato["ramo"], _ramo_di_qui(stato)) for c in lanciati)), None)


def _opzioni_e_resto_di_git(argomenti):
    """G101: il sottocomando di git e le sue parole, senza le opzioni davanti."""
    return argomenti[_opzioni_e_resto(argomenti, _GIT_CON_VALORE)[1]:]


def _giudica_il_sottocomando(programma, argomenti, segmento, stato):
    """L'ultimo passo di `_giudica_dal_nome`: il nome del comando dopo git o gh. G59: se arriva da un testo, è fermo."""
    nome = os.path.basename(programma).lower()
    motivo = _motivo_dall_ingresso(nome, argomenti, segmento)
    if motivo:
        return ("blocca", motivo)
    if _ignoto_davvero(_nome_del_comando_ignoto(programma, argomenti), segmento, stato):
        return ("blocca", MOTIVO_GIT_SENZA_NOME if nome in _SORVEGLIATI else MOTIVO_NOME_DA_TESTO)
    if nome == "git":  # `git PUSH`: git sul Mac accetta anche il sottocomando in maiuscolo
        _, inizio = _opzioni_e_resto(argomenti, _GIT_CON_VALORE)
        argomenti = [*argomenti[:inizio], *(p.lower() for p in argomenti[inizio:inizio + 1]), *argomenti[inizio + 1:]]
    ramo, ramo_di = stato["ramo"], _ramo_di_qui(stato)
    if nome == "git" and ramo_di and "GIT_DIR" in stato["variabili"]:  # G101
        deposito = stato["variabili"]["GIT_DIR"]
        dal_deposito = _ramo_detto_a_git(["--git-dir", deposito, *argomenti], ramo, ramo_di)
        return _segmento([nome, *argomenti], ramo, ramo_di) or _segmento([nome, *_opzioni_e_resto_di_git(argomenti)], dal_deposito, None)
    return _segmento([nome, *argomenti], ramo, ramo_di)


# ---------------------------------------------------------------------------------------------------------------
# G96a: il guardiano non deve conoscere i programmi (o le parole della shell) che ne lanciano un altro. Se più avanti
# nel comando semplice una parola è git o gh, si giudica anche il comando che comincia da lì: basta quello a fermare.
# Un testo fra virgolette con degli spazi è una parola sola, e non è il nome di un programma: resta un testo.
# ---------------------------------------------------------------------------------------------------------------
_SORVEGLIATI = ("git", "gh")
_LANCIANO = ("eval", "xargs", "find")  # con le shell, i programmi che fanno partire un altro comando
_NON_PROGRAMMI = ("[", "[[", "{", "{}")  # segni della shell e di find: non diventano mai il nome di un programma
_TETTO_DAVANTI = 200_000  # parole rilette in tutto il comando: oltre, nel dubbio fermo (e il giudizio resta veloce)
# un valore di riserva scritto nel comando: `${G:-git}`, `${S-push}`
_DI_RISERVA = re.compile(r"\$\{\w+:?[-=+]([^{}$`]*)\}")


def _valore_scritto(parola, stato):
    """G96a: la parola con il valore che il comando stesso scrive al posto di `$G` (`G=git`), di `$(echo git)` o di
    `${G:-git}`; quello che non si sa leggere resta com'è."""
    letta = _senza_tilde(parola, stato["variabili"])
    letta = _DI_RISERVA.sub(r"\1", _risolvi(letta, stato["variabili"], stato["annidati"], False))
    # la barra davanti al dollaro la toglie la shell (`bash -c "zz \\$G …"`)
    return (_con_le_stampe(letta, stato) or letta).replace("\\$", "$")


# G96c: una parola che comincia con la tilde: `~`, `~+` (PWD), `~-` (OLDPWD), `~nome` (in zsh anche una variabile)
_TILDE = re.compile(r"~([+-]|\w*)(?=/|$)")
_NOMI_TILDE = {"": "HOME", "+": "PWD", "-": "OLDPWD"}


def _senza_tilde(parola, variabili):
    """G96c: al posto della tilde quello che il comando stesso ci ha scritto (`HOME=…; ~ push`)."""
    trovato = _TILDE.match(parola)
    nome = trovato and _NOMI_TILDE.get(trovato.group(1), trovato.group(1))
    return variabili[nome] + parola[trovato.end():] if nome in variabili else parola


def _sorvegliati_in(parola, stato):
    """G96a: quale dei programmi sorvegliati può essere la parola (virgolette già tolte): ritorna (nomi, sicuro).

    Sicuro: è scritto (`git`, `/usr/bin/gh`, `=git` di zsh), o lo dice `_valore_scritto`. Non sicuro: la parola ha un
    pezzo che non si sa leggere e può diventare quel nome (`$G`, `$(which gh)`, `g?t`); `$D/x.py` non lo può
    diventare."""
    letta = _valore_scritto(parola, stato)
    # `$'\x67it'`: tolte le virgolette restano il dollaro e la barra
    for scritta in (letta, _ansi_c(letta.replace("$", ""))):
        nome = re.split(r"[/=]", scritta)[-1].lower()
        if nome in _SORVEGLIATI:
            return (nome,), True
    if _TILDE.fullmatch(letta):  # G96c: `~g` può essere il nome di una cartella che in realtà è un programma
        return _SORVEGLIATI, False
    if parola in _NON_PROGRAMMI or not _DINAMICO.search(letta):
        return (), False
    pezzi = re.split("\0+", _PEZZO_DINAMICO.sub("\0", letta).rpartition("/")[2].lower())
    regola = ".*".join(map(re.escape, pezzi))
    return tuple(n for n in _SORVEGLIATI if re.fullmatch(regola, n)), False


def _sorvegliati_o_spezzati(parola, stato):
    """G59: come `_sorvegliati_in`, e un nome scritto in due pezzi (`g${x}it`) vale come scritto. Anche `$@`,
    `$!` e `$-`, da soli o attaccati al nome, sono un pezzo che non si legge, come `${x}`."""
    spezzato = _nome_spezzato(parola)
    return (spezzato, True) if spezzato else _sorvegliati_in(re.sub(r"\$[@!-]", "${__}", parola), stato)


def _con_le_graffe_della_shell(parole):
    """G80c: come `_con_le_graffe`, con `_graffe_della_shell`. None se una parola ne diventa troppe e una può essere git o gh;
    senza quei nomi resta com'è (un lungo testo JSON fra apici)."""
    larghe = []
    for parola in parole:
        alternative = _graffe_della_shell(parola) if "{" in parola else [parola]
        if alternative is None and any(map(_COMINCIA_UN_NOME.fullmatch, re.split(r"[{},]", parola.lower()))):
            return None
        larghe += [p for p in alternative or [parola] if p]
    return larghe


def _con_le_graffe(parole):
    """G96a: le parole come le allarga la shell quando hanno graffe con la virgola: `{git,push}` sono due parole."""
    larghe = []
    for parola in parole:
        alternative = _graffe(parola) if _GRAFFE.search(parola) else None
        larghe += [p for p in reversed(alternative) if p] if alternative else [parola]
    return larghe


def _nomi_del_sottocomando(comando):
    """G96a: dopo `comando[0]` (git o gh) il nome del comando: una parola, o due per le famiglie di gh. Le opzioni prima
    si saltano, con il loro valore."""
    con_valore, massimo = (_GH_CON_VALORE, 2) if comando[0] == "gh" else (_GIT_CON_VALORE, 1)
    nomi, i = [], 1
    while i < len(comando) and len(nomi) < massimo:
        i += _opzioni_e_resto(comando[i:], con_valore)[1]
        nomi += comando[i:i + 1]
        i += 1
        if nomi and not _gh_famiglia(nomi[0]):
            break
    return nomi


def _da_giudicare(comando, sicuro, filtro):
    """G96a: il comando che comincia più avanti va giudicato? Sì, se il nome del comando è scritto in chiaro. Se non lo
    è, dopo una parola che può soltanto essere git no (`cp "$A" "$B"`); dopo git scritto sì (`git pus?`), tranne quando
    è un file (una parola con un carattere jolly e un punto o una barra: `*.md`) o quando davanti c'è un filtro, che
    cerca e non lancia (`grep -rn git *`)."""
    oscuri = [n for n in _nomi_del_sottocomando(comando) if _DINAMICO.search(n)]
    un_file = any(re.search(r"[./]", _PEZZO_DINAMICO.sub("", n)) for n in oscuri)
    return not oscuri or (sicuro and not filtro and not un_file)


def _shell_con_testo(parole):
    """G96a: `parole` comincia con una shell che riceve il comando con `-c` (`bash -c 'testo'`)."""
    return _e_shell(os.path.basename(parole[0]).lower()) and _comando_della_shell(parole[1:]) is not None


def _lancia_un_comando(parole, legge):
    """G96a: `parole` comincia con un programma che il guardiano sa leggere quando sta al primo posto, e che fa partire un
    altro comando: `eval`, `xargs`, `find`, una shell con `-c` o, con `legge`, una shell che riceve i comandi dalla barra
    `|` o da `<<<`."""
    nome = os.path.basename(parole[0]).lower()
    return nome in _LANCIANO or _shell_con_testo(parole) or bool(legge and _e_shell(nome))


def _e_filtro(parole):
    """G96a: il comando comincia con un filtro (`grep`, `cat`, …), che legge e non lancia."""
    return os.path.basename("".join(parole[:1])).lower() in _FILTRI


def _con_un_aggiunta(parola, parole):
    """K98c: la parola è git o gh scritto per intero, con attaccato davanti o in coda un pezzo che la shell può far sparire, e il
    comando non comincia con un programma che riceve solo testi o file (`cp`, `echo`, …)."""
    if "$" not in parola or os.path.basename(_SI_APRE_NELLA_PAROLA.sub("", parola)).lower() not in _SORVEGLIATI:
        return False
    return _nome_del_programma(parole) not in _SOLO_TESTO


def _comandi_piu_avanti(parole, segmento, stato):
    """G96a: i comandi che cominciano più avanti, da una parola che è, o può essere, git o gh, oppure da un programma che
    fa partire un altro comando. Le opzioni di un git già trovato si saltano: `-C "$D"` e `-C /x/git` sono cartelle
    (un nome da solo no: in `zz -u git -C gh pr merge 5` il programma può essere gh)."""
    # anche `find . -exec grep -l git {} +`: si guarda il primo che lancia, così il conto resta corto
    lanciati = next(filter(None, (_comandi_lanciati(os.path.basename(p).lower(), parole[i + 1:])
                                  for i, p in enumerate(parole))), [])
    filtro = any(map(_e_filtro, (parole, *lanciati)))
    legge = segmento["da_pipe"] or segmento["ingressi"]
    trovati, opzioni = [], 0
    for i, parola in enumerate(parole):
        # dopo `sh -c` c'è il suo testo, che ha già l'ingresso: `echo a | sh -c sh` non ha una shell in più
        legge = legge and not (i and _shell_con_testo(parole[i - 1:]))
        if i < opzioni and parola.lower() not in _SORVEGLIATI:
            continue
        dopo = parole[i + 1:]
        if i and not _e_filtro(parole) and _lancia_un_comando(parole[i:], legge):
            trovati.append([os.path.basename(parola).lower(), *dopo])
        elif i and _altro_sorvegliato(parole, i, filtro):
            trovati.append([_nome_del_programma(parole[i:]), *dopo])
        nomi, sicuro = _sorvegliati_o_spezzati(parola, stato)
        scritto = any((sicuro, _con_un_aggiunta(parola, parole)))
        trovati += [[nome, *dopo] for nome in nomi if _da_giudicare([nome, *dopo], scritto, filtro)]
        if sicuro and nomi == ("git",):
            opzioni = i + 1 + _opzioni_e_resto(dopo, _GIT_CON_VALORE)[1]
    return trovati


def _testi_di_env(parole):
    """G96a: i testi che un `env` più avanti fa partire come comandi (`env -S 'git …'`, `--split-string=…`)."""
    testi, env = [], False
    for i, parola in enumerate(parole):
        if env and parola in ("-S", "--split-string"):
            testi += parole[i + 1:i + 2]
        elif env and parola.startswith("--split-string="):
            testi.append(parola.split("=", 1)[1])
        env = env or os.path.basename(parola).lower() == "env"
    return testi


def _copia_dello_stato(stato):
    """G96a: lo stato da dare a una lettura in più, che così non cambia quello vero (variabili, cartella, ramo)."""
    return {**stato, "variabili": dict(stato["variabili"])}


def _troppe_riletture(stato, parole):
    """G96a: conta le parole da rileggere, in tutto il comando; vero quando sono troppe."""
    stato["rilette"][0] += parole
    return stato["rilette"][0] > _TETTO_DAVANTI


def _giudica_piu_avanti(parole, segmento, stato, profondita, da_xargs):
    """G96a: ferma il comando se, letto da un git o da un gh che sta più avanti, sarebbe fermo: qualunque cosa ci sia
    davanti. Si legge com'è scritto, con i valori scritti nel comando (`S=push; zz $G $S …`) e con le graffe allargate.
    Lo stesso per il testo di `env -S`, che è un comando scritto dentro una parola. Lo `stato` è una copia: una lettura
    in più non deve cambiare il giudizio sul resto. Il conto delle parole rilette è uno solo per tutto il comando."""
    risolte = [_valore_scritto(p, stato) for p in parole]
    allargate = [_con_le_graffe_della_shell(lette) for lette in (parole, risolte)]
    if None in allargate:
        return ("blocca", MOTIVO_CHIARO)
    letture = dict.fromkeys(map(tuple, (parole, risolte, _con_le_graffe(parole), _con_le_graffe(risolte), *allargate)))
    if any(map(_trattino_oscuro, letture)):
        return ("blocca", MOTIVO_GIT_SENZA_NOME)
    letture.update(dict.fromkeys(map(_senza_trattino, letture)))
    for lettura in letture:
        # ogni `find -exec`, `xargs` o `eval` rilegge tutto quello che ha dopo: si conta prima di cominciare
        lanci = sum(p.startswith("-exec") or os.path.basename(p).lower() in _LANCIANO for p in lettura)
        if _troppe_riletture(stato, len(lettura) * lanci):
            return ("blocca", MOTIVO_CHIARO + NOTA_DAVANTI)
        for comando in _comandi_piu_avanti(list(lettura), segmento, stato):
            if _troppe_riletture(stato, len(comando)):
                return ("blocca", MOTIVO_CHIARO + NOTA_DAVANTI)
            copia = _copia_dello_stato(stato)
            risultato = _giudica_dal_nome(comando, segmento, copia, profondita, da_xargs)
            if risultato:
                return ("blocca", risultato[1].removesuffix(NOTA_DAVANTI) + NOTA_DAVANTI)
            _forse_altrove(comando[0], stato, copia)
    return _primo_fermo(_testi_di_env(parole), _copia_dello_stato(stato), profondita)


# ---------------------------------------------------------------------------------------------------------------
# G96c: il programma sorvegliato con un altro nome. Il guardiano riconosce git e gh dal nome: qui si ferma chi gliene
# dà un altro (la tabella dei programmi della shell, un collegamento, una copia) e si riconoscono i nomi che ha già
# (`git-push`, `~g`). Tutto questo vive solo nelle letture aggiunte (`piu_avanti`): può fermare di più, mai di meno.
#
# LIMITE, da sapere: il guardiano legge il comando, non i file. Se un file che c'è già (uno script, un `source f`, il
# file di avvio di una shell, una funzione caricata con `autoload`) dà a git un altro nome, da qui non si vede. Per i
# file di avvio scelti nel comando (BASH_ENV, ENV, ZDOTDIR, --rcfile, --init-file) si ferma la shell che poi esegue un
# testo; per `source f` e per gli script no, perché fermerebbe il lavoro di tutti i giorni.
# ---------------------------------------------------------------------------------------------------------------
_CAMBIANO_CARTELLA = ("cd", "pushd", "chdir")
_STAMPANO = {"echo", "printf", "print"}  # quello che hanno dopo è un testo da stampare, non un comando
# i comandi che mettono un file da un'altra parte, anche con i nomi di GNU sul Mac (`gcp`) e di zsh (`zf_ln`)
_COPIANO = {"cp", "mv", "ln", "link", "install", "rsync", "ditto", "scp", "pax", "cpio", "update-alternatives", "mount",
            "gcp", "gmv", "gln", "glink", "ginstall", "zf_ln", "zf_mv"}
# qui il file può stare in qualunque posto (`strip -o g /usr/bin/git`)
_RINOMINANO = {"rename", "prename", "zmv", "mmv", "split", "csplit", "objcopy", "strip"}
# gli altri programmi che questo guardiano sorveglia quando stanno al primo posto
_ALTRI_SORVEGLIATI = (_SCRIVE_ULTIMO | _SCRIVE_TUTTI | _TOCCA_GANCI | set(_SCRITTURE_WEB) | set(_CAMBIANO_CARTELLA)
                      | {"dd", "sed", "gsed"} | set(_USCITE) | _CAMBIANO_IL_FILE)
# `brew install gh`, `npm link`: un sottocomando di un gestore di pacchetti, non il programma che copia
_GESTORI = {"brew", "apt", "apt-get", "npm", "pnpm", "yarn", "bun", "pip", "pip3", "pipx", "uv", "conda", "mamba", "cargo",
            "gem", "go", "dnf", "yum", "apk", "pacman", "port", "snap", "nix-env", "mise", "asdf", "poetry", "gh", "make"}
_OPZIONI_SOLE = {"-E", "-H", "-n", "-S", "-i", "--"}  # opzioni senza un valore dopo: `sudo -E apt-get install git`
# i programmi che ridanno il contenuto di un file com'è: con una scrittura nello stesso comando sono una copia
_RIDANNO = {"cat", "tac", "tee", "dd", "head", "tail", "base64", "gzip", "bzip2", "xz", "zstd", "xxd", "pv", "sponge",
            "openssl", "tar", "bsdtar", "gtar", "zcat", "gzcat", "bzcat", "xzcat", "lzcat", "zstdcat",
            "gunzip", "bunzip2", "unxz", "unzstd", "iconv", "expand", "unexpand", "fmt", "pr"}
# questi hanno anche altri argomenti (`grep git f`): il file del programma conta solo con la sua cartella
_FILTRANO = {"grep", "egrep", "fgrep", "rg", "sort", "cut", "less", "more", "nl", "fold", "rev", "paste", "uniq", "od",
             "sed", "gsed", "awk", "gawk", "perl", "ruby"}
_DICONO_DOVE = {"which", "type", "whence", "where", "whereis", "command", "hash"}
_CERCANO = {"grep", "egrep", "fgrep", "rg"}
# altri nomi con cui lo stesso programma sta su disco: con un nome nuovo anche `git-status` fa tutto, conta il file e non il
# nome. Sono i comandi interni di git (`git --list-cmds=builtins`); nella sua cartella, `git-core`, ogni file
_INTERNI = """add am annotate apply archive bisect blame branch bugreport bundle cat-file check-attr check-ignore check-mailmap
    check-ref-format checkout checkout--worker checkout-index cherry cherry-pick clean clone column commit commit-graph
    commit-tree config count-objects credential credential-cache credential-cache--daemon credential-store describe diagnose
    diff diff-files diff-index diff-tree difftool fast-export fast-import fetch fetch-pack fmt-merge-msg for-each-ref
    for-each-repo format-patch fsck fsck-objects fsmonitor--daemon gc get-tar-commit-id grep hash-object help hook index-pack
    init init-db interpret-trailers log ls-files ls-remote ls-tree mailinfo mailsplit maintenance merge merge-base merge-file
    merge-index merge-ours merge-recursive merge-recursive-ours merge-recursive-theirs merge-subtree merge-tree mktag mktree
    multi-pack-index mv name-rev notes pack-objects pack-redundant pack-refs patch-id pickaxe prune prune-packed pull push
    range-diff read-tree rebase receive-pack reflog refs remote remote-ext remote-fd repack replace replay rerere reset restore
    rev-list rev-parse revert rm send-pack shortlog show show-branch show-index show-ref sparse-checkout stage stash status
    stripspace submodule submodule--helper subtree switch symbolic-ref tag unpack-file unpack-objects update-index update-ref
    update-server-info upload-archive upload-archive--writer upload-pack var verify-commit verify-pack verify-tag version
    whatchanged worktree write-tree"""
_GIT_COL_TRATTINO = re.compile(r"git-(?:" + "|".join(
    sorted({*_INTERNI.split(), *_SOTTO_PERICOLOSI, *_OPZIONI_PROGRAMMA} - {"api"})) + ")")
_FILE_DI_GIT = [f"git-{nome}" for nome in _INTERNI.split()]
_FILE_DI_GIT_SCRITTO = re.compile(r"\bgit-core/[^\s/\"'\\]+|" + _GIT_COL_TRATTINO.pattern + r"(?![\w./-])")
_CARTELLA_DI_GIT = re.compile(r"/git-core/[^/]+$")
_COL_TRATTINO = re.compile(r"(?:.*/)?git-([a-z][a-z-]*)")
_CARTELLA_NOTA = re.compile(r"(?:^|/)\.config/(?:git|gh)$")  # le impostazioni, non il programma
_CARTELLA_IN_CASA = re.compile(r"(?:~|\$HOME|\$\{HOME\})/(?:git|gh)")  # `cp -r ~/git /tmp/x`: i progetti di chi lavora
_INSIEME = ({"luogo", "incerta"}, {"legge", "scrive"}, {"luogo", "legge forse", "scrive"}, {"casa", "altra copia"})
_DA_LEGGERE = re.compile(r"[$`*?\[{~]")  # la parola non è scritta per intero
_LETTERE_DEL_NOME = re.compile(r"[gith]", re.I)
_TABELLA_LETTA = re.compile(r"(?:commands|BASH_CMDS|mapfile)\[([^]]*)\]")  # `$commands[git]`: dove sta il programma
# le tabelle della shell: nome del comando, e il programma (o il testo) che parte
_TABELLE = r"(?:BASH_CMDS|commands|functions|dis_functions|nameddirs|mapfile)"
_ELENCO_DI_NOMI = re.compile(_TABELLE + r"\+?=")
_POSTO_IN_TABELLA = re.compile(r"\W*(\w*)\[.*?\]:{0,2}\+?=(.*)", re.S)
# la tabella scritta in una parola sola: `declare 'BASH_CMDS=([g]=/usr/bin/git)'`, `declare BASH_CMDS="$X"`
_TABELLA_INTERA = re.compile(r"BASH_CMDS\+?=(.+)|" + _TABELLE + r"\+?=\((.*)\)", re.S)
_AVVIO = {"BASH_ENV", "ZDOTDIR"}
_FILE_NEL_TESTO = re.compile(r"/(?:git|gh)[ \t]*$", re.I | re.M)  # una riga di `<<EOF` che finisce con il programma
_SCRIVE_DA_SOLO = re.compile(r"of=|--transform|--xform|-s\W|(?:[^\w]|\d)?w\s+\S|.*\bprintf?\b[^>]*>", re.S)  # `sed 'w f'`, `awk`
_NO, _FORSE, _SI = 0, 1, 2


def _nome_del_programma(parole):
    """G96c: il nome semplice della prima parola (`/bin/cp`, `--coreutils-prog=cp` → `cp`); vuoto se non ci sono parole."""
    return re.split(r"[/=]", "".join(parole[:1]))[-1].lower()


def _altro_sorvegliato(parole, i, filtro):
    """G96c: la parola numero `i` è un altro dei programmi che il guardiano sorveglia quando stanno al primo posto. Dopo un
    filtro o un `echo` è solo un testo."""
    if filtro or _nome_del_programma(parole) in _STAMPANO:
        return False
    nome = _nome_del_programma(parole[i:])
    if nome in _CAMBIANO_CARTELLA and any(_nome_del_programma([p]) in _SORVEGLIATI for p in parole[:i]):
        return False  # `git bisect run cd x`: lo lancia git, la cartella della shell non cambia
    return (nome in _ALTRI_SORVEGLIATI or _INTERPRETE.fullmatch(nome) is not None) and not _di_un_gestore(parole, i)


def _di_un_gestore(parole, i):
    """G96c: `install` e `link` subito dopo un gestore di pacchetti (`brew install gh`, `apt-get -y install git`) sono un
    suo sottocomando; così `rm` e `mv` subito dopo git. Non se quel nome è solo il valore di un'opzione (`env -u make
    install …`)."""
    nome, posto = _nome_del_programma(parole[i:]), i - 1
    if nome not in ("install", "link", "rm", "mv"):
        return False
    while posto >= 0 and parole[posto].startswith("-"):
        posto -= 1
    gestori = _GESTORI if nome in ("install", "link") else ("git",)
    if posto < 0 or _nome_del_programma([parole[posto]]) not in gestori:
        return False
    opzione = parole[posto - 1] if posto else ""
    return not opzione.startswith("-") or opzione in _OPZIONI_SOLE


def _ultimo_percorso(parole, stato):
    """G96c: il posto dell'ultima parola che è il percorso intero di un programma sorvegliato, o -1. Un gestore di pacchetti
    vuole un nome (`brew install gh`), non un percorso (`… make install /usr/bin/git g`)."""
    intero = re.compile(r"/|" + _SEGNAPOSTO_TROVA.pattern)
    return max((i for i, p in enumerate(parole) if intero.match(_valore_scritto(p, stato)) and _che_file(p, stato) == _SI),
               default=-1)


def _cambiano_cartella(stato):
    """G96c: `chdir` è `cd` in zsh e in dash. La prima lettura resta com'era."""
    return _CAMBIANO_CARTELLA if "visti" in stato else ("cd", "pushd")


def _forse_altrove(nome, stato, copia):
    """G96c: un `cd` dietro una parola mai vista può esserci stato oppure no: valgono tutti e due i posti."""
    if nome not in _CAMBIANO_CARTELLA:
        return
    qui, altro = stato["dove"], copia["dove"]
    stato["dove"] = {"git": qui["git"] or altro["git"], "ganci": qui["ganci"] or altro["ganci"],
                     "qui": qui.get("qui") if qui.get("qui") == altro.get("qui") else None,
                     "sopra": qui.get("sopra", True) or altro.get("sopra", True),
                     "passati": {*qui.get("passati", ()), *altro.get("passati", ())},
                     **{k: _poche((*qui.get(k, (".",)), *altro.get(k, (".",)))) for k in _VIE},
                     **{k: qui[k] for k in ("partenza",) if k in qui}}
    if _tra(copia["ramo"] or "", _PRINCIPALI):
        stato["ramo"] = copia["ramo"]
    if "posti" in stato:
        stato["posti"] = stato["posti"] + [posto for posto in copia["posti"] if posto not in stato["posti"]]


def _senza_trattino(parole):
    """G96c: `git-push` è lo stesso programma di `git push`: le parole con il nome diviso in due. Dopo un filtro, un
    `echo`, `man` o git stesso (`git help git-push`) è solo un testo."""
    if _e_filtro(parole) or _nome_del_programma(parole) in {*_STAMPANO, *_SORVEGLIATI, "man"}:
        return parole
    divise = []
    for parola in parole:
        trovato = _COL_TRATTINO.fullmatch(parola)
        divise += ["git", trovato.group(1)] if trovato else [parola]
    return tuple(divise)


def _trattino_oscuro(parole):
    """G96c: il programma è `git-` con un pezzo che non si sa leggere (`git-$X`)."""
    nome = "".join(parole[:1]).rpartition("/")[2]
    return nome.startswith("git-") and _DINAMICO.search(nome) is not None


def _nome_sorvegliato(parola):
    """G96c: la parola, scritta per intero, è il file di git o di gh (`/usr/bin/git`, `=gh`, `git-core/git-push`)."""
    nome = re.split(r"[/=]", parola)[-1].rstrip("}").lower()
    if nome in _SORVEGLIATI:
        return _CARTELLA_NOTA.search(parola) is None and _CARTELLA_IN_CASA.fullmatch(parola) is None
    return _GIT_COL_TRATTINO.fullmatch(nome) is not None or _CARTELLA_DI_GIT.search(parola) is not None


def _che_file(parola, stato):
    """G96c: la parola è il file di un programma sorvegliato? `_SI`, `_NO`, o `_FORSE` se ha un pezzo che non si legge."""
    if not _DA_LEGGERE.search(parola):
        return _SI if _nome_sorvegliato(parola) else _NO
    letta = _valore_scritto(parola, stato)
    if _nome_sorvegliato(letta) or any(_tabella_nomina(chiave, stato) for chiave in _TABELLA_LETTA.findall(letta)):
        return _SI
    if letta in ("$@", "$*"):
        return _FORSE
    fine = letta.rpartition("/")[2]
    numeri = [int(n) for n in _SEGNAPOSTO_TROVA.findall(fine)]
    aperti = stato.get("aperti", ())
    if any(_dice_dove("".join(stato["annidati"][n:n + 1]), {**stato, "aperti": (*aperti, n)}) for n in numeri if n not in aperti):
        return _SI  # G80f: `p=$(ps -p $p)` riprende sé stesso: quel comando lo si sta già leggendo
    if not _DA_LEGGERE.search(fine) or not _nome_a_pezzi_sorvegliato(parola, fine, stato):
        return _NO
    if "$" in fine or "`" in fine:
        return _FORSE
    # un carattere jolly: `/usr/bin/g?t` sì, `/x/*` può essere qualunque cosa, tranne nella cartella del programma
    return _SI if _LETTERE_DEL_NOME.search(_PEZZO_DINAMICO.sub("", fine)) or re.search(r"/g(it|h)/(.*/)?bin/", letta) else _FORSE


def _nome_a_pezzi_sorvegliato(parola, fine, stato):
    """G96c: `g?t`, `$X`, `git-statu?`: il nome non è scritto per intero e può essere quello di un programma sorvegliato."""
    if fine.startswith("git-") and fnmatch.filter(_FILE_DI_GIT, _PEZZO_DINAMICO.sub("*", fine)):
        return True
    return bool(_sorvegliati_in(parola, stato)[0])


def _tabella_nomina(chiave, stato):
    """G96c: `$commands[git]`, `${BASH_CMDS[$X]}`: la tabella dice dove sta un programma sorvegliato, o non si sa quale."""
    return _nome_sorvegliato(chiave) or bool(_sorvegliati_in(chiave, stato)[0])


def _dice_dove(comando, stato):
    """G96c: il comando dentro `$(…)` stampa dove sta un programma sorvegliato (`which git`, `readlink -f /usr/bin/git`,
    `ls /usr/bin | grep git`). Non basta che lo lanci (`git ls-files`)."""
    if not _forse_interessa(comando):
        return False
    try:
        segmenti = _segmenti(comando)
    except ValueError:
        return _GIT_O_GH.search(comando) is not None
    return any(_nomina_il_file(segmento, stato, True) for segmento in segmenti)


def _nomina_il_file(segmento, stato, stampa):
    """G96c: fra gli argomenti (non al posto del programma) c'è il file di un programma sorvegliato. Con `stampa` conta
    anche il nome da solo, perché il risultato si usa: `which git`. Se no conta solo dove il nome è un file."""
    scritte = segmento["parole"]
    parole, _ = _senza_davanti(scritte, {"variabili": {}})
    # `a=(/usr/bin/git)`: dopo un elenco che si apre anche la prima parola è un valore
    dove, elenco = _chiede_dove(scritte), "".join(stato["prima"][-1:]).endswith("=")
    programma = _nome_del_programma(parole)
    if programma in _CERCANO and segmento["da_pipe"]:  # `ls /usr/bin | grep '^git$'`
        return stampa and any(map(_GIT_O_GH.search, parole[1:]))
    if not (dove or elenco) and programma in (*_SORVEGLIATI, *_CERCANO):
        return False
    argomenti = (*(scritte if dove or elenco else parole[1:]), *segmento["ingressi"])
    if dove and stampa:
        return any(_che_file(p, stato) != _NO for p in argomenti)
    basta_il_nome = stampa or programma == "find" or (dove and not segmento["zitto"])
    return any(_che_file(p, stato) == _SI and (basta_il_nome or _e_un_percorso(p)) for p in argomenti)


def _e_un_percorso(parola):
    """G96c: la parola indica un file, non solo un nome: `/usr/bin/git`, `=git`, `$commands[git]`; non un indirizzo di rete."""
    return ("/" in parola and "://" not in parola) or _DA_LEGGERE.search(parola) is not None or parola.startswith("=")


def _chiede_dove(parole):
    """G96c: `which`, `type -p`, `command -v`: un comando che dice dove sta un programma, anche dietro altre parole."""
    return any(_nome_del_programma([p]) in _DICONO_DOVE and (p != "command" or re.match("-[pvV]*[vV]", "".join(parole[i + 1:i + 2])))
               for i, p in enumerate(parole))


def _giudica_altro_nome(segmento, stato, profondita):
    """G96c: il giudizio di `_altro_nome` e delle funzioni scritte nella loro tabella. Non nella prima lettura."""
    if "visti" not in stato:
        return None
    motivo = _altro_nome(segmento, stato)
    if motivo:
        return ("blocca", motivo)
    risultati = (_esegui_testo(testo, stato, profondita) for testo in _corpi_di_funzione(segmento["parole"], stato))
    return next(filter(None, risultati), None)


def _altro_nome(segmento, stato):
    """G96c: il motivo per fermare un comando semplice che dà a git o gh un altro nome, o None.

    `stato["visti"]` è uno solo per tutta la lettura, perché i pezzi (`_INSIEME`) possono stare in comandi diversi:
    «luogo» (si nomina il file del programma) e «incerta» (si copia un file che non si sa leggere: `cp $1 g`); «legge»
    (si legge il file del programma, o «legge forse» un file che non si sa leggere) e «scrive» (si scrive un file); «casa»
    (si copia `~/git`, che di solito è una cartella) e «altra copia» (che poteva averci messo il programma)."""
    visti, parole = stato["visti"], segmento["parole"]
    # quello che la shell mette al posto delle variabili può essere più di una parola: `C='cp /usr/bin/git'; $C g`
    if any(_scrive_la_tabella(parole, i, stato) for i in range(len(parole))) or _valore_di_un_elenco(parole, stato):
        return MOTIVO_ALTRO_NOME
    if _con_un_file_di_avvio(parole, segmento, stato):
        return MOTIVO_AVVIO
    comando, _ = _senza_davanti(parole, _copia_dello_stato(stato))
    if len(comando) > 1 and _TILDE.fullmatch(comando[0]):  # `~g "$@"`: una cartella non è un programma
        return MOTIVO_CHIARO
    copia = _copia_un_file(parole, stato)
    if copia == _SI:
        return MOTIVO_ALTRO_NOME
    if copia == _FORSE:
        visti.add("incerta")
    if any(_nome_del_programma([p]) in _COPIANO for p in parole):
        visti.add("casa" if any(map(_CARTELLA_IN_CASA.fullmatch, parole)) else "altra copia")
    if _nomina_il_file(segmento, stato, False) or any(map(_FILE_NEL_TESTO.search, stato["corpi"])):
        visti.add("luogo")
    _segna_letture_e_scritture(segmento, stato)
    return MOTIVO_ALTRO_NOME if any(pezzi <= visti for pezzi in _INSIEME) else None


def _copia_un_file(parole, stato):
    """G96c: il comando, o uno che comincia più avanti, copia, sposta o collega il file di un programma sorvegliato?"""
    if _e_filtro(parole) or _nome_del_programma(parole) in _STAMPANO:
        return _NO
    che_file = lru_cache(maxsize=None)(lambda parola: _che_file(parola, stato))  # le stesse parole si guardano per ogni `cp`
    trovato = max([_NO, *(che_file(p) for p in parole if p.startswith("file:"))])  # `curl file:///usr/bin/git -o g`
    con_le_graffe, da_fuori = [_graffe_della_shell(p) or [p] for p in parole], _NO
    percorso = _ultimo_percorso(parole, stato)
    for i, parola in enumerate(parole):
        nome = _nome_del_programma([parola])
        if nome in ("xargs", "parallel") or parola.startswith("-exec"):
            da_fuori = _FORSE  # `xargs cp`, `find -exec cp {} g`: i file arrivano da fuori
        if nome in _RINOMINANO:
            trovato = max([trovato, *map(che_file, parole[i + 1:])])
        if nome in _COPIANO and (i < percorso or not _di_un_gestore(parole, i)):
            trovato = max([trovato, da_fuori, *map(che_file, _da_copiare(con_le_graffe[i + 1:]))])
    return trovato


def _da_copiare(argomenti):
    """G96c: i file di partenza di `cp`, `ln`, `install`, …: tutti tranne l'ultimo, che è dove si copia. Con un nome solo
    (`ln -s /usr/bin/git`) o con la cartella d'arrivo scritta prima (`-t`), tutti. Ogni argomento è l'elenco delle parole
    che ne fa la shell (`{a,b}` sono due)."""
    argomenti = list(itertools.chain.from_iterable(argomenti))
    nomi = [p for p in argomenti if not p.startswith("-")]
    arrivo = any(re.match(r"-[A-Za-su-z]*t|--target-directory", p) for p in argomenti)
    return nomi if arrivo or len(nomi) < 2 else nomi[:-1]


def _scrive_la_tabella(parole, i, stato):
    """G96c: la parola numero `i` scrive nella tabella dei programmi della shell (`hash g=/usr/bin/git`, `hash -p … g`,
    `BASH_CMDS[g]=…`, `commands[g]=…`, `printf -v 'BASH_CMDS[g]' …`) un programma sorvegliato, o un valore che non si legge."""
    parola, dopo = _valore_scritto(parole[i], stato), parole[i + 1:]
    if _nome_del_programma([parola]) == "hash":
        return _hash_da_un_nome(dopo, stato)
    if "::=" in parola:  # zsh: `${(P)n::=/usr/bin/git}`
        return _che_file(parola.rpartition("::=")[2], stato) != _NO
    posto = _POSTO_IN_TABELLA.fullmatch(parola)
    if posto:
        return _valore_in_tabella(posto.group(1), posto.group(2), stato)
    intera = _TABELLA_INTERA.fullmatch(parola)
    if intera:
        valori = re.sub(r"\[[^]]*\]=|[\"'\\]", "", intera.group(1) or intera.group(2))
        return any(map(_puo_essere_sorvegliato, valori.strip("()").split()))
    prima = parole[:i]
    if re.fullmatch(r"\w+=BASH_CMDS(?:\[.*)?", parola):  # `declare -n r=BASH_CMDS`: un altro nome per la tabella
        return True
    if not (re.fullmatch(r"\w*\[.*", parola) or re.fullmatch(_TABELLE, parola)):
        return False
    _conta_le_riletture(len(parole))
    if {"read", "vared"}.intersection(prima):
        return True
    return any(re.fullmatch(r"-[a-z]*v|-A", p) for p in prima) and any(_che_file(p, stato) != _NO for p in dopo)


def _puo_essere_sorvegliato(valore):
    """G96c: un valore dentro un testo che la shell rilegge: un programma sorvegliato, o un pezzo che non è scritto per intero."""
    return _nome_sorvegliato(valore) or _DA_LEGGERE.search(valore) is not None


def _hash_da_un_nome(argomenti, stato):
    """G96c: `hash nome=programma` (zsh) o `hash -p programma nome` (bash). `hash git` e `hash -r` non danno nomi nuovi."""
    con_file = any(re.match(r"-[a-z]*p", p) for p in argomenti)
    for parola in argomenti:
        parola = _valore_scritto(re.sub(r"^-[a-z]*p", "", parola), stato)
        dopo = parola.partition("=")[2]
        if _che_file(dopo or parola, stato) != _NO and (con_file or dopo or _parola_ignota(parola, stato)):
            return True
    return False


def _parola_ignota(parola, stato):
    """G96c: `hash $X`: il valore può essere un nome con il suo programma. Conta solo nella lettura con tutti i valori, che
    di `for X in jq git; do hash $X` conosce i due nomi."""
    return "posti" in stato and bool(_nomi_in(parola))


def _valore_in_tabella(tabella, valore, stato):
    """G96c: `X[g]=valore`: fermo se il valore è un programma sorvegliato o, in una tabella della shell, se può esserlo."""
    file = _che_file(valore, stato)
    return file == _SI or (file == _FORSE and re.fullmatch(_TABELLE, tabella) is not None)


def _valore_di_un_elenco(parole, stato):
    """G96c: `commands=(g /usr/bin/git)`: le parentesi staccano l'elenco dal suo nome, che è l'ultima parola di prima."""
    if not _ELENCO_DI_NOMI.fullmatch("".join(stato["prima"][-1:])):
        return False
    return any(_che_file(p, stato) != _NO and (_DA_LEGGERE.search(p) or "/" in p or p[:1] == "=") for p in parole)


def _corpi_di_funzione(parole, stato):
    """G96c: `functions[g]='…'` e `functions=(g '…')` di zsh scrivono una funzione: il valore è un testo di comandi."""
    if re.fullmatch(r"(?:dis_)?functions\+?=", "".join(stato["prima"][-1:])):
        return [p for p in parole[1::2] if re.search(r"\s", p)]
    posti = [_POSTO_IN_TABELLA.fullmatch(p) for p in parole if "functions[" in p]
    return [posto.group(2) for posto in posti if posto]


def _con_un_file_di_avvio(parole, segmento, stato):
    """G96c punto 4: una shell che esegue un testo (`-c`, la barra, `<<<`) con un file di avvio scelto nel comando."""
    dopo, _ = _senza_davanti(parole, _copia_dello_stato(stato))
    for i, parola in enumerate(dopo):
        nome, argomenti = os.path.basename(parola).lower(), dopo[i + 1:]
        if not _e_shell(nome) or not _esegue_un_testo(argomenti, segmento):
            continue
        interattiva = any(re.fullmatch(r"-[A-Za-hj-z]*i[A-Za-z]*", p) for p in argomenti)
        scelti = [stato["variabili"].get(n) for n in (*_AVVIO, *(("ENV",) if interattiva else ()))]
        scelti += [p.split("=", 1)[1] for p in parole if p.split("=", 1)[0] in _AVVIO and "=" in p]
        scelti += [argomenti[j + 1] for j, p in enumerate(argomenti[:-1]) if p in ("--rcfile", "--init-file")]
        scelti += [p.split("=", 1)[1] for p in argomenti if p.startswith(("--rcfile=", "--init-file="))]
        if any(scelto and scelto != "/dev/null" for scelto in scelti):
            return True
    return False


def _esegue_un_testo(argomenti, segmento):
    """G96c: la shell riceve un testo da eseguire: con `-c`, dalla barra, da `<<<` o da un blocco `<<EOF`."""
    return (_comando_della_shell(argomenti) is not None or segmento["da_pipe"] or bool(segmento["ingressi"])
            or segmento["testo_incorporato"])


def _segna_letture_e_scritture(segmento, stato):
    """G96c: `cat /usr/bin/git > g`, anche in due comandi (`cat … | tee g`, `{ cat …; } > g`): segna chi legge il file del
    programma e chi scrive un file."""
    visti, parole = stato["visti"], segmento["parole"]
    nomi = list(map(_nome_del_programma, ([p] for p in parole)))
    da_leggere = parole[1:] if _RIDANNO.intersection(nomi) else (
        [p for p in parole[1:] if re.search(r"[/$`=]", p)] if _FILTRANO.intersection(nomi) else [])
    letti = {_che_file(p.removeprefix("if="), stato) for p in (*segmento["letti"], *da_leggere)}
    visti.update({"legge"} if _SI in letti else (), {"legge forse"} if _FORSE in letti else ())
    if (any(not f.startswith("/dev/") for f in segmento["scritture"]) or {"tee", "sponge"}.intersection(nomi)
            or any(map(_SCRIVE_DA_SOLO.match, parole)) or ("sort" in nomi and any(p.startswith("-o") for p in parole))
            or ("uniq" in nomi and len(parole) > 2)):  # `uniq a b` scrive b
        visti.add("scrive")


# il codice di un altro linguaggio che copia o collega il programma: `os.symlink('/usr/bin/git', …)`
_FILE_NEL_CODICE = re.compile(r"(?:/|\bwhich\(\s*\\?[\"'])g(?:it|h)\\?[\"']|/git-core/")
_COPIA_NEL_CODICE = re.compile(
    r"\b(?:sym)?link(?:sync|_to)?\b|\bhardlink_to\b|\bcopy(?:file|2|filesync)?\b|\brename(?:sync|s)?\b|\bmove\b|\bln_s\b"
    r"|\bwrite(?:_bytes|filesync)?\b|[\"'](?:cp|ln|mv|install)[\"']", re.I)
_NOMI_ACCESI = re.compile(r"expand_aliases|(?:-O|shopt\s+-s)\s+\S*[$`]|--posix\b|-o\s+posix\b|POSIXLY_CORRECT")
_GIT_DIVISO = re.compile(r"(?<![\w.-])git-(?=[a-z])(?![\w-]*[./])")


def _altro_nome_nel_testo(comando, ramo, ramo_di):
    """G96c: le stesse regole nei testi che un altro programma rilegge come comandi (`python3 -c "os.system('cp …')"`, uno
    script scritto e poi lanciato), nel codice di un altro linguaggio, e una shell lanciata con i nomi corti accesi."""
    if not _ha_esecutore(comando) and "trap" not in comando:
        return None
    pulito = re.sub(r"[\"'\\]", "", comando)
    if _GIT_O_GH.search(pulito) and (_NOMI_ACCESI.search(pulito) or _shell_interattiva(comando)):
        return ("blocca", MOTIVO_NOMI_ACCESI)
    if _copia_nel_codice(comando):
        return ("blocca", MOTIVO_ALTRO_NOME)
    # qui un file come `git-core/git-status` vale come git: chi sceglie i testi da rileggere cerca quel nome
    con_git = _FILE_DI_GIT_SCRITTO.sub("git", comando)
    corpi = [corpo for _, testi, _ in _letture_dei_blocchi(comando) for corpo in testi]
    for testo in dict.fromkeys((*(_tutti_i_riletti(comando) or ()), *(_tutti_i_riletti(con_git) or ()), *corpi)):
        motivo = _altro_nome_in_un_testo(testo)
        if motivo:
            return ("blocca", motivo)
    diviso = _GIT_DIVISO.sub("git ", comando)
    return _rete_di_sicurezza(diviso, ramo, ramo_di) if diviso != comando else None


def _copia_nel_codice(comando):
    """G96c: nel comando c'è un interprete, il file di un programma sorvegliato scritto fra virgolette (o come argomento
    del codice) e una funzione che copia, collega, sposta o scrive un file."""
    parole = [_senza_virgolette(p) for p in _parole_grezze(comando)]
    if not any(_INTERPRETE.fullmatch(_nome_del_programma([p])) for p in parole):
        return False
    nominato = _FILE_NEL_CODICE.search(comando) or any("/" in p and _nome_sorvegliato(p) for p in parole[1:])
    return bool(nominato and _COPIA_NEL_CODICE.search(comando))


def _shell_interattiva(comando):
    """G96c: nel comando parte una shell con `-i` e un testo da eseguire (`bash -ic '…'`): lì i nomi corti sono accesi."""
    parole = [_senza_virgolette(p) for p in _parole_grezze(comando)]
    for i, parola in enumerate(parole):
        if _e_shell(os.path.basename(parola).lower()):
            fine = next((j for j in range(i + 1, len(parole)) if parole[j] in _FINE_COMANDO), len(parole))
            opzioni = "".join(itertools.takewhile(lambda p: re.fullmatch(r"-[A-Za-z]+", p), parole[i + 1:fine]))
            if "i" in opzioni and "c" in opzioni:
                return True
    return False


def _segmenti_leggibili(testi):
    """G96c: i comandi semplici dei testi, senza quelli con le virgolette che non si chiudono."""
    trovati = []
    for testo in testi:
        try:
            trovati += _segmenti(testo)
        except ValueError:
            continue
    return trovati


def _altro_nome_in_un_testo(testo):
    """G96c: `_altro_nome` per ogni comando semplice di un testo che non è detto sia un comando. Un testo che non si legge
    intero (un apostrofo spaiato) si guarda una riga alla volta, e le righe che non si leggono si saltano."""
    fuori, dentro = _annidati(_senza_commenti(testo, False))
    stato = {**_stato_nuovo(testo, None, None), "visti": set(), "annidati": dentro}
    segmenti = _segmenti_leggibili([fuori]) or _segmenti_leggibili(fuori.split("\n"))
    for segmento in segmenti:
        motivo = _altro_nome(segmento, stato)
        if motivo:
            return motivo
        # qui di una variabile si tiene un valore solo: quello pericoloso, se c'è stato (`Q=/usr/bin/git; false && Q=ls`)
        tenuti = {nome: valore for nome, valore in stato["variabili"].items() if _nome_sorvegliato(valore)}
        _senza_davanti(segmento["parole"], stato)
        stato["variabili"].update(tenuti)
        stato["prima"] = segmento["parole"]
    return None


# ---------------------------------------------------------------------------------------------------------------
# G80c: la lettura pulita tiene l'ultimo valore scritto per una variabile. La shell no, quando quel valore sta dopo una
# condizione, in una sottoshell, in una funzione, davanti a un solo comando. Il guardiano non prova a indovinare quale
# vale: rilegge il comando con TUTTI i valori scritti, ovunque stiano, e lo ferma se uno qualunque lo rende vietato.
# ---------------------------------------------------------------------------------------------------------------
_TETTO_VALORI = 64  # valori possibili di una variabile: oltre, nel dubbio fermo
_TETTO_MONDI = 256  # modi di combinare i valori in un comando semplice: oltre, nel dubbio fermo
_GIRI_DEI_VALORI = 4  # un valore può scriverne un altro (`eval "$C"`): giri per trovarli tutti, oltre fermo
_IGNOTO = None  # la variabile riceve un valore che non si legge (`read G`, `G[1]=x`, `G=(…)`): resta `$G`
_DI_UN_ELENCO = re.compile(r"(\w+)\[[^]]*\]\+?=.*", re.S)
_AGGIUNTA = re.compile(r"(?<=\w)\+=")
_CON_RISERVA = re.compile(r"\$\{(\w+):?=([^{}]*)\}")
_DICHIARANO = {"export", "local", "declare", "typeset", "readonly", "integer", "{"}  # dopo c'è `nome=valore`
_NOMINA = re.compile(r"git|hook|config|(?<![a-z])gh(?![a-z])|(?<!\w)(?:g|gi)$|^(?:it|t|h)(?!\w)")
_VALORE_SEMPLICE = re.compile(r"[\w./${}-]*")
_LEGGONO_VARIABILI = {"read", "mapfile", "readarray", "getopts"}


_FRA_VIRGOLETTE = re.compile(r"\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"", re.S)
_DOPO_LA_BARRA = re.compile(r"\\\$\{?(\w+)")  # `"\$C"`
_DA_SPEZZARE = re.compile(r"[\s;&|<>()#'\"\\]")
_SEGNI_NEL_VALORE = re.compile(r"[;&|<>()#'\"\\]")


class _TroppiValori(Exception):
    """G80c: una variabile, o un comando, ha troppi valori possibili per provarli tutti."""


def _numera(dentro, stato):
    """Aggiunge i comandi di `$(…)` a quelli già visti e dice il numero di ognuno. G80c: lo stesso comando tiene lo stesso
    numero in tutte le letture di `_decidi_con_ogni_valore` e in quella che gli trova i valori, così un valore scritto in
    una (`G=$(echo git)`) si può leggere anche in un'altra."""
    if "numeri" not in stato:
        base, stato["annidati"] = len(stato["annidati"]), stato["annidati"] + dentro
        return {i: base + i for i in range(len(dentro))}
    for comando in dentro:
        chiave = (type(comando), comando)
        if chiave not in stato["numeri"]:
            stato["numeri"][chiave] = len(stato["annidati"])
            stato["annidati"].append(comando)
    return {i: stato["numeri"][type(comando), comando] for i, comando in enumerate(dentro)}


def _valori_della_parola(parola, assegna):
    """G80c: le coppie (nome, valore) che una parola scrive: `G=x`, `G+=x` (il valore di prima con qualcosa in più),
    `G[1]=x`, `${G:=x}`. Nel dubbio anche quando è un argomento (`repeat 1 G=x`); ma senza `assegna` si tiene solo un
    valore semplice: gli altri sono il testo di un messaggio (`echo "n=$n, …"`) o di un altro comando (`trap 'n=1; …'`)."""
    yield from _CON_RISERVA.findall(parola)
    elenco, (aggiunto, segno, coda) = _DI_UN_ELENCO.fullmatch(parola), parola.partition("+=")
    if elenco:
        yield elenco.group(1), _IGNOTO
    elif segno and re.fullmatch(r"\w+", aggiunto):
        yield aggiunto, f"${{{aggiunto}}}{coda}"
    elif _ASSEGNA.match(parola):
        nome, valore = parola.split("=", 1)
        if assegna or (_VALORE_SEMPLICE.fullmatch(valore) and nome not in _nomi_in(valore)):
            yield nome, valore


def _valori_del_comando(parole, solo_parole):
    """G80c: le coppie (nome, valore) scritte da un comando semplice, anche senza `=`: `for G in a b`, `read G S`,
    `printf -v G …`. Di un ciclo si tengono solo i valori scritti per esteso. Con `solo_parole` il comando viene dal valore
    di una variabile (`$C`): la shell lo spezza in parole ma non ci cerca assegnazioni, tranne dopo `export` e simili."""
    assegna, dichiara = not solo_parole, False
    for i, parola in enumerate(parole):
        assegna = assegna and (_ASSEGNA.match(parola) is not None or parola in _DAVANTI)
        if dichiara or not solo_parole:
            yield from _valori_della_parola(parola, assegna or dichiara)
        dichiara = dichiara or parola in _DICHIARANO
        if parola in ("for", "select", "foreach"):
            yield from _valori_di_un_ciclo(parole[i + 1:])
        else:
            yield from ((nome, _IGNOTO) for nome in _nomi_riempiti(parole, i))


def _valori_di_un_ciclo(parole):
    """G80c: le coppie (nome, valore) di `for G in a b`. Senza un elenco scritto per esteso (`for G; do`, `for G in $(ls)`,
    e in zsh `for G (a b)`, `for A B in a b`) il valore non si legge."""
    if parole[1:2] == ["in"] and len(parole) <= _TETTO_VALORI and not any(map(_DINAMICO.search, parole[2:])):
        return [(parole[0], v) for v in parole[2:]]
    return [(nome, _IGNOTO) for nome in itertools.takewhile(lambda p: p != "in", parole)]


def _nomi_riempiti(parole, i):
    """G80c: le variabili che la parola numero `i` fa riempire con un valore che non si legge: `read G S`, `printf -v G …`,
    `set -A G …` (zsh), e `declare -n R=G`, dove scrivere R scrive G."""
    if parole[i] in _LEGGONO_VARIABILI:
        return parole[i + 1:]
    if {"-v": "printf", "-A": "set"}.get(parole[i]) in parole[:i]:
        return parole[i + 1:i + 2]
    if _DICHIARANO.intersection(parole[:i]) and parole[i][:1] == "-" and "n" in parole[i]:
        return [p.split("=", 1)[1] for p in parole[i + 1:] if _ASSEGNA.match(p)]
    return []


def _elenchi_scritti(testo):
    """G80c: i nomi scritti come elenco: `G=(…)`, `G+=(…)`."""
    nomi = [re.split(r"\W", prima.removesuffix("+"))[-1] for prima in testo.split("=(")[:-1]]
    return [nome for nome in nomi if nome]


def _ricorda_i_valori(testo, segmenti, stato):
    """G80c: segna ogni valore che il testo scrive in una variabile, in qualunque posto del comando stia. `scritti` è uno
    solo per tutte le copie dello stato."""
    trovati = [(nome, _IGNOTO) for nome in _elenchi_scritti(testo)]
    if "espansioni" in stato:  # G80e
        stato["funzioni"].update(itertools.chain(filter(None, itertools.chain(*_NOME_DI_FUNZIONE.findall(testo))), _SPOSTA.findall(testo)))
    for segmento in segmenti:
        trovati += _valori_del_comando(segmento["parole"], stato.get("solo_parole"))
        if "espansioni" in stato:
            trovati += _valori_in_piu(segmento, stato["funzioni"])
    if "espansioni" in stato:
        trovati += _elenchi_letti(testo)
        dati = stato["scritti"].get("__argomenti", ())  # `for a; do`, `getopts`: gli argomenti che si sono visti
        trovati = [(nome, v) for nome, valore in trovati for v in (dati if valore == _GLI_ARGOMENTI else (valore,))]
    _segna(trovati, stato)


def _segna(trovati, stato):
    """G80c: aggiunge le coppie (nome, valore) ai valori scritti, senza doppioni, e segna quelle scritte fuori dal testo
    di un'altra shell (`sh -c`)."""
    for nome, valore in trovati:
        if not stato.get("eseguito"):
            stato["fuori"].add((nome, valore))
        valori = stato["scritti"].setdefault(nome, [])
        if valore not in valori:
            valori.append(valore)


def _nomi_in(testo):
    """G80c: le variabili che il testo nomina (`$G`, `${G}`)."""
    return {uno or altro for uno, altro in _VARIABILE.findall(testo)}


def _valori_possibili(nome, stato):
    """G80c: i valori che la variabile può avere, e se ci sono tutti. Un valore che riprende quello di prima
    (`C="$C origin"`, `C+=x`) si legge dopo ognuno degli altri (o da solo, se non ce ne sono). Se diventano troppi (una nota
    lunga scritta una riga alla volta) si tiene solo la fila com'è scritta, e non ci sono tutti. Un `$(…)` scritto solo
    dentro il testo di un'altra shell (`sh -c 'Y=$(cat f); …'`) fuori non si conosce: si legge quando si legge quel testo."""
    scritti = [_IGNOTO if v and _SEGNAPOSTO_TROVA.search(v) and not stato.get("eseguito") and (nome, v) not in stato["fuori"]
               else v for v in stato["scritti"][nome]]
    riprende = [v for v in scritti if v is not _IGNOTO and nome in _nomi_in(v)]
    valori, tutti = [v for v in scritti if v not in riprende], True
    for scritto in riprende:
        prima = [v for v in valori if v is not _IGNOTO] or [""]
        tutti = tutti and len(prima) * 2 <= _TETTO_VALORI and sum(map(len, prima)) <= _LUNGHEZZA
        nuovi = [_VARIABILE.sub(lambda m, v=v: v if nome in m.groups() else m.group(), scritto)
                 for v in (prima if tutti else prima[-1:])]
        valori = [v for v in valori if tutti or v != prima[-1]] + [v for v in dict.fromkeys(nuovi) if v not in valori]
    return valori, tutti and len(valori) <= _TETTO_VALORI


def _valori_letti(nome, stato):
    """G80e: come `_valori_possibili`; nella lettura delle espansioni, anche quelle (`${C:-ls}`) e i valori divisi con un segno
    scelto dal comando (`IFS=_`)."""
    if "espansioni" not in stato:
        return _valori_possibili(nome, stato)
    if nome in stato["espansioni"]:
        valori, tutti = _valori_espansi(nome, stato)
    else:
        valori, tutti = _valori_possibili(nome, stato)
        # le espansioni si sciolgono qui: `h=${h:-a}; h=${h:-b}` ha pochi valori, ma troppi modi di combinarli
        valori = [s for v in valori for s in (_valori_sciolti(v, stato, nome) if v and "${espansa_" in v else [v])]
    if stato["rinvii"]:  # `declare -n R=C`: R è un altro nome di C, e chi scrive R scrive C
        valori += [v for altri in stato["scritti"].values() if nome in altri for v in altri if v != nome]
        valori += [v for altro in valori if altro in stato["scritti"] and altro != nome for v in stato["scritti"][altro]]
    divisi = [_diviso(v, segni) for segni in stato["separatori"] for v in valori if v]
    valori = list(dict.fromkeys((*valori, *divisi)))
    return valori, tutti and len(valori) <= _TETTO_VALORI


def _puo_nominare(testi, stato):
    """G80c: mettendo insieme i testi in un modo qualunque può venire fuori git, gh, o un file che git legge? Serve solo
    quando i valori sono troppi per provarli tutti. Conta anche un pezzo di nome attaccato a una variabile (`${A}it`), e un
    valore che esce da un altro comando (`$(…)`, non un conto) può essere qualunque cosa."""
    # un numero che non c'è l'ha scritto a mano chi ha scritto il comando
    comandi = [(stato["annidati"][int(n):] or [""])[0] for testo in testi for n in _SEGNAPOSTO_TROVA.findall(testo)]
    if any(dove["git"] or dove["ganci"] for _, dove in stato["posti"]) or not all(isinstance(c, _Conto) for c in comandi):
        return True
    pezzi = [re.sub(r"[\"'\\]", "", pezzo).lower() for testo in testi for pezzo in _VARIABILE.sub("\0", testo).split("\0")]
    return any(map(_NOMINA.search, pezzi))


def _mondi(segmento, stato):
    """G80c: tutti i modi di dare un valore alle variabili che il comando semplice nomina, anche passando da un'altra
    variabile (`B='$A push'`). Se sono troppi: fermo, se quei testi possono nominare git; altrimenti si prova ogni valore,
    cambiando una variabile alla volta. Le variabili di un testo che una shell riceve dalla barra o da `<<EOF` si guardano
    quando si legge quel testo."""
    # le parole del comando fra due spazi: il loro inizio e la loro fine non si attaccano a una variabile
    testi = [f" {testo} " for testo in (*segmento["parole"], *segmento["scritture"], *segmento["ingressi"], *segmento["letti"])]
    if _CD_PRIMA_DELLA_TONDA.search(f"{' '.join(segmento['parole'])} "):  # G80f: `cd`, `cd -` e `cd ~+` le leggono senza nominarle
        testi.append(" $HOME $OLDPWD $PWD ")
    possibili, tutti, da_vedere = {}, True, set().union(*map(_nomi_in, testi))
    while da_vedere:
        nome = da_vedere.pop()
        if nome in possibili or nome not in stato["scritti"]:
            continue
        possibili[nome], completi = _valori_letti(nome, stato)
        tutti = tutti and completi
        testi += [v for v in stato["scritti"][nome] if v]
        da_vedere |= set().union(*(_nomi_in(v) for v in possibili[nome] if v))
    if tutti and math.prod(map(len, possibili.values())) <= _TETTO_MONDI:
        scelte = itertools.product(*possibili.values())
    elif segmento["parole"][:1] in (["cd"], ["pushd"]) or _puo_nominare(testi, stato):
        raise _TroppiValori
    else:
        primi = [valori[0] for valori in possibili.values()]
        scelte = [(*primi[:i], v, *primi[i + 1:]) for i, valori in enumerate(possibili.values()) for v in valori]
    for scelti in scelte:
        yield {nome: valore for nome, valore in zip(possibili, scelti) if valore is not _IGNOTO}


def _giudica_con_ogni_valore(segmento, stato, profondita):
    """G80c: giudica un comando semplice una volta per ogni valore delle sue variabili e per ogni posto (ramo e cartella)
    in cui un `cd "$D"` di prima può aver portato."""
    # `G+=x` è una scrittura, non il nome di un programma
    segmento = {**segmento, "parole": [_AGGIUNTA.sub("=", parola, count=1) for parola in segmento["parole"]]}
    dopo, parole = [], 3 * len(segmento["parole"]) + 3  # ogni giro costa come tre riletture di `_giudica_piu_avanti`
    for ramo, dove in stato["posti"]:
        for variabili in _mondi(segmento, stato):
            if _troppe_riletture(stato, parole):
                raise _TroppiValori
            for lettura in _con_i_valori_al_loro_posto(segmento, variabili, stato):
                copia = {**stato, "variabili": variabili, "ramo": ramo, "dove": dove, "posti": [(ramo, dove)]}
                _segna_la_strada(lettura, copia)
                risultato = _giudica_pulito(lettura, copia, profondita)
                if risultato:
                    return risultato
                dopo += [posto for posto in copia["posti"] if posto not in dopo]
    stato["posti"] = _posti_uniti(dopo)
    vie = dict.fromkeys(via for _, dove in dopo for via in dove.get("vie", (".",)))
    if tuple(vie) != stato["dove"].get("vie", (".",)):  # G80f: chi chiude una parentesi o un `cd` incerto parte da qui
        stato["dove"] = {**stato["dove"], "vie": _poche(vie)}
    return None


def _posti_uniti(posti):
    """G80f: i posti che cambiano solo per le cartelle possibili diventano uno, con tutte: se no si moltiplicano."""
    uniti = {}
    for ramo, dove in posti:
        chiave = (ramo, isinstance(ramo, _ForseMain), repr({k: v for k, v in dove.items() if k not in _VIE}))
        if chiave in uniti:
            altro = uniti[chiave][1]
            dove = {**altro, **{k: _poche((*altro.get(k, (".",)), *dove.get(k, (".",)))) for k in _VIE}}
        uniti[chiave] = (ramo, dove)
    return list(uniti.values())


def _con_i_valori_al_loro_posto(segmento, variabili, stato):
    """G80c: il comando semplice com'è scritto e, se cambia, con i valori già al loro posto, come lo riceve il programma
    (`xargs $G …`). Segna anche i valori scritti così: `export $X` con X='G=git', `printf -v $N git`."""
    risolte = [_risolvi(parola, variabili, stato["annidati"]) for parola in segmento["parole"]]
    if risolte == segmento["parole"]:
        return [segmento]
    spezzate = [p for parola, risolta in zip(segmento["parole"], risolte)
                for p in ([parola] if _ASSEGNA.match(parola) else risolta.split())]
    _segna(_valori_del_comando(spezzate, True), stato)
    return [segmento, {**segmento, "parole": risolte}]


def _decidi_con_ogni_valore(lettura, ramo, ramo_di, strade, dove=None, espansioni=None):
    """G80c: legge il comando una volta per trovare i valori scritti, poi lo rilegge con tutti. Se rileggendo se ne trovano
    altri (un testo che scrive una variabile, eseguito solo con un certo valore), si ricomincia con anche quelli. G91c: intanto
    segna in `strade` dove può arrivare ogni testo."""
    comune = {"strade": strade, "piu_avanti": True, "visti": set(), "annidati": [], "numeri": {}, "scritti": {}, "fuori": set(),
              "nude": set(), "fra_apici": set()}
    if espansioni:  # G80e
        comune.update(espansioni=espansioni.lette, separatori=espansioni.separatori, rinvii=espansioni.rinvii, aperte_ora=set(), gia_espanse={}, funzioni=set(),
                      scritti={nome: [f"${{{letta['nome']}}}", letta["parola"]] for nome, letta in espansioni.lette.items()})
        _segna([(letta["nome"], letta["parola"]) for letta in espansioni.lette.values() if letta["segno"].strip(":") == "="], comune)  # `: ${C:=x}`
    strade.stato.update({**_stato_nuovo(lettura, ramo, ramo_di, dove), **comune})
    # G80e: qui si cercano solo i valori: le espansioni restano com'erano scritte
    scritte = {nome: letta["intera"] for nome, letta in espansioni.lette.items()} if espansioni else {}
    risultato = _decidi(lettura, {**_stato_nuovo(lettura, ramo, ramo_di, dove), **comune, "variabili": scritte}, 0)
    if risultato or not comune["scritti"]:
        return risultato
    stato = {**_stato_nuovo(lettura, ramo, ramo_di, dove), **comune}
    for _ in range(_GIRI_DEI_VALORI):
        trovati = sum(map(len, comune["scritti"].values()))
        _PASSI.da_capo()
        try:
            risultato = _decidi(lettura, {**stato, "posti": [(ramo, stato["dove"])], "rimandati": {}}, 0)
        except _TroppiValori:
            break
        if risultato or trovati == sum(map(len, comune["scritti"].values())):
            return risultato
    return ("blocca", MOTIVO_CHIARO)


# ---------------------------------------------------------------------------------------------------------------
# G80e: `${C:-ls}`, `${C%x}`, `${!N}`: il valore di una variabile, preso con qualcosa in più dopo il nome fra le graffe. Le
# letture di prima lo lasciano com'è scritto. Qui ogni espansione diventa una variabile con un nome suo, che può avere tutti i
# valori che la shell le darebbe, e il comando si rilegge come in G80c. È una lettura in più: può solo fermare.
# ---------------------------------------------------------------------------------------------------------------
_NOME_DI_ESPANSIONE = "espansa__{}__"
_PEZZO_DI_ESPANSIONE = re.compile(r"\\.|\$\{|\}|'[^']*'|\"(?:[^\"\\]|\\.)*\"", re.S)
_UNA_ESPANSIONE = re.compile(r"(?P<regole>\([^()]*\))?[=~^]*!?(?:\$\{)?(?P<nome>\w+|[@*])\}?(?P<indice>\[[^]]*\])?"
                         r"(?P<segno>:?[-=+?]|%%?|\#\#?|/[/#%]?|\^\^?|,,?|~~?|@(?=\w$)|:(?=[aAcehlpPqQrstuxgfFwW&]|$)|:|$)"
                         r"(?P<parola>.*)", re.S)
_TETTO_ESPANSIONI = 3_000  # espansioni da calcolare in un comando: oltre, nel dubbio fermo
_TETTO_ESPANSIONE = 6_000  # lettere di un valore usato senza virgolette: oltre, nel dubbio fermo
_TETTO_RICERCA = 300_000  # lettere da rileggere per trovare dove finisce ogni espansione: oltre, nel dubbio fermo
_TETTO_CAMBI = 200  # pezzi da togliere con un modello che ha degli asterischi (`${C//x*y}`)
_SEGNI_PER_DIVIDERE = "_,:/.+@%=|;#~^-"  # quando il segno scelto non si legge (`IFS=$X`), con le parole di una lettera sola
_UNA_LETTERA = re.compile(r"(?<![^\s'\"\\=])[^\s'\"\\$`{}()](?![^\s'\";&|)])")
_TETTO_SEGNI = 40
_TESTO_DATO = r"(?:\$?'(?:[^'\\]|\\.)*'|\$?\"(?:[^\"\\]|\\.)*\"|\\.|[^\s;&|()'\"\\])+"
_SEGNI_SCELTI = (re.compile(rf"\bIFS=({_TESTO_DATO})"), re.compile(rf"\bIFS[ \t]+in[ \t]+({_TESTO_DATO})"),
                 re.compile(r"\b(?:xargs|read|mapfile|readarray)\b[^\n;&|]*?[ \t](?:-\w*d|--delimiter)[ \t=]*(" + _TESTO_DATO + ")"))
_RISERVA = re.compile(r"\$\{\w+:?[-=]([^{}]*)\}")
_SEGNO_DI_ZSH = re.compile(r"\$\{\(\w*s([^\w\s])(.+?)\1[^()]*\)")
_PEZZO_DI_MODELLO = re.compile(r"\*+|\[[!^]?\]?(?:\[[:.=][^]]*\]|[^]])*\]|.", re.S)
_IN_UNA_CLASSE = re.compile(r"\[[:.=]([^]]*?)[:.=]\]|(.)", re.S)
_CLASSI = {"digit": "0-9", "alpha": "a-zA-Z", "upper": "A-Z", "lower": "a-z", "alnum": "a-zA-Z0-9", "space": r"\s", "blank": r" \t",
           "word": r"\w", "xdigit": "0-9a-fA-F", "punct": r"!-/:-@\[-`{-~", "print": " -~", "graph": "!-~", "cntrl": r"\x00-\x1f"}
_IL_PRESO = "\ue0ff"
_LETTERE_NASCOSTE = 0xE000  # le lettere che Unicode lascia libere
_MODELLO_OSCURO = re.compile(r"[$`(|]")  # un modello che non si legge: una variabile, `@(a|b)` di ksh, `(a|b)` di zsh
_FINE_DI_UN_ORDINE = re.compile(r"\w+")
_PEZZO_DI_ELENCO = re.compile(rf"({_TESTO_DATO})|#[^\n]*|.", re.S)
_NOME_DI_FUNZIONE = re.compile(r"(?:\bfunction[ \t]+([\w.:-]+)|(?<![\w$])([\w.:-]+)[ \t]*\([ \t]*\))")
_UN_RINVIO = re.compile(r"\b(?:nameref|(?:declare|typeset|local)\b[^\n;&|]*[ \t]-\w*n)")
# i valori che solo questa lettura conosce: `set -- …; $1`, `printf -v C …; $C`, `A=(…); $A`
_SENZA_ESPANSIONI = re.compile(r"\bset\b.*\$\{?\d|\bprintf\b[^\n;&|]*[ \t]-v|\w=\(|\bprint\b|\$\{?_\b|=~|\bfor\s+\w+\s*(?:[;\n]|do\b|in\b[^;\n]*\$\{?@)", re.S)
_TUTTO_L_ELENCO = ("[@]", "[*]")
_IFS_RIEMPITA = re.compile(r"\b(?:read|printf)\b[^\n;&|]*[ \t]IFS\b")
_GRAFFE_LETTE = "$( "
_OGNI_GRAFFA = re.compile(r"\$\{(?=[\s|])|[{}]")  # `${ echo x; }` e `${| REPLY=x; }`: un comando, non una variabile
_CERCA_UN_PROGRAMMA = re.compile(r"\s*(?:command -v|which|type -[pP])(?: (?!g(?:it|h)\b)[\w.-]+)+(?: 2> ?/dev/null)?(?: \|\| (?:true|echo (?!g(?:it|h)\b)[\w./-]+))?\s*")
_GLI_ARGOMENTI = "${__argomenti}"
_SPOSTA = re.compile(r"\bshift\b()")  # segnato fra le funzioni con il nome vuoto: `shift 2` non è una funzione chiamata
_RIEMPITE_DA_UN_MODELLO = ("BASH_REMATCH", "match", "MATCH")
_SENZA_UN_TAGLIO = ("-", "=", "+", "?", "")  # `${C:-x}`: la variabile com'è, o la parola di riserva
_FRA_APICI_O_NO = re.compile(r"'([^']*)'|\"((?:[^\"\\]|\\.)*)\"", re.S)
_UNA_RIGA = re.compile(r"[^\n'\"]+")
_UN_PEZZO_DI_RIGA = re.compile(r"[^\n'\";|&()<>`]+")
_PAROLE_SALTATE = 8  # le prime parole di un testo che non ne fanno parte: `echo xgit …`, `read a b <<< 'x git …'`
_UN_GESTO = re.compile(r"\b(?:push|merge|commit|branch|update-ref|send-pack|api|symbolic-ref|repo|auth|fast-import|config|graphql|alias)\b")
_TETTO_LETTERE_GEMELLE = 15_000  # lettere, in tutto, dei testi tagliati da rileggere: oltre, nel dubbio fermo
_TETTO_DA_TAGLIARE = 600_000  # lettere da rileggere per trovare quei tagli: oltre, nel dubbio fermo
_PAROLE_DI_GIT = r"(?:git|gh|push|pr|merge|commit|branch|update-ref|send-pack|api)"


class _Espansioni:
    """G80e: un comando con le espansioni al posto delle variabili: i suoi `testi`, che cosa vuol dire ogni nome nuovo (`lette`), i
    segni che dividono le parole (`separatori`), e i testi con le parole già divise."""

    def __init__(self, comando, separatori):
        self.lette: dict = {}
        self.numeri: dict = {}
        self.separatori = separatori
        self.rinvii = _UN_RINVIO.search(comando) is not None
        self.da_cercare = _TETTO_RICERCA
        # `${Q:-$(${C:-ls})}`: il comando nella parola di riserva si legge lasciando com'è l'espansione che lo contiene
        self.testi = list(dict.fromkeys(self._riscrivi(comando, intere) for intere in (False, True)))
        self.divisi = [_diviso(testo, segni) for testo in self.testi for segni in self.separatori]
        self.troppi, self.da_tagliare = False, _TETTO_DA_TAGLIARE
        self.gemelli = [testo for testo in self._gemelli() if testo not in (comando, *self.testi) and _un_ordine(testo)]

    def _gemelli(self):
        """Il comando con le variabili senza niente in più (`${C}` al posto di `${C#x}`) e, uno per volta, con i testi che ha scritti già
        tagliati come dice l'espansione. Serve quando la variabile la riempie qualcosa che non si legge (`while read C`, `$REPLY`, una
        pipe): allora vale quello che le letture di prima dicono della variabile semplice."""
        if not self.lette:
            return []
        trovati = list(dict.fromkeys(self._semplice(testo, con_la_riserva) for testo in self.testi for con_la_riserva in (False, True)))
        tagli, segni = self._tagli(), "".join(sorted(frozenset().union(*self.separatori)))
        lettere = -sum(map(len, trovati))
        for testo in trovati:  # cresce: un testo tagliato si può tagliare ancora (`C=${C#x}; ${C%y}`)
            self.da_tagliare -= len(testo) * len(tagli)
            self.troppi = self.da_tagliare < 0 or lettere + sum(map(len, trovati)) > _TETTO_LETTERE_GEMELLE
            if self.troppi:
                break
            nuovi = (nuovo for taglio in tagli for nuovo in _testi_tagliati(testo, taglio, segni))
            trovati += [nuovo for nuovo in dict.fromkeys(nuovi) if nuovo not in trovati]
        return trovati

    def _tagli(self):
        """Le espansioni che cambiano il valore, una per ogni modo di cambiarlo: `${C#x}` e `${D#x}` tagliano uguale."""
        tagliano = [t for t in self.lette.values()
                    if t["segno"].strip(":") not in _SENZA_UN_TAGLIO or t["segno"] == ":" or t["indice"] or t["regole"]]
        return list({(t["indice"], t["segno"], t["parola"], t["regole"], t["nome"] in _RIEMPITE_DA_UN_MODELLO): t for t in tagliano}.values())

    def _semplice(self, testo, con_la_riserva):
        """Il testo con ogni espansione ridotta alla sua variabile o, `con_la_riserva`, alla parola che c'è dopo il segno."""
        for nome, letta in reversed(self.lette.items()):
            riserva = con_la_riserva and letta["segno"].strip(":") in _SENZA_UN_TAGLIO and re.search(r"[$`]", letta["parola"])
            testo = testo.replace("${" + nome + "}", letta["parola"] if riserva else "${" + letta["nome"] + "}")
        return testo

    def _riscrivi(self, testo, intere):
        pezzi, fatto, i = [], 0, testo.find("${")
        while i >= 0:
            fine = self._fine(testo, i)
            if fine is None:
                i = testo.find("${", i + 2)
                continue
            dentro = self._riscrivi(testo[i + 2:fine - 1], intere)
            pezzi += [testo[fatto:i], "${" + dentro + "}" if intere and re.search(r"\$\((?!\()|`", dentro) else self._una(dentro)]
            fatto, i = fine, testo.find("${", fine)
        return "".join((*pezzi, testo[fatto:]))

    def _una(self, dentro):
        """Il nome nuovo di un'espansione; se è solo una variabile, o non si sa leggere, resta com'è."""
        if dentro == "!#":  # l'ultimo argomento
            dentro = "@:-"
        letta = _UNA_ESPANSIONE.fullmatch(dentro)
        if not letta or dentro == letta["nome"]:
            return "${" + dentro + "}"
        if dentro not in self.numeri:
            self.numeri[dentro] = _NOME_DI_ESPANSIONE.format(len(self.numeri))
            self.lette[self.numeri[dentro]] = {**letta.groupdict(default=""), "intera": f"${{{letta['nome']}-}}"}
        return "${" + self.numeri[dentro] + "}"

    def _fine(self, testo, i):
        """Dove finisce l'espansione che comincia a `i`; None se non si chiude, o se si è già cercato troppo."""
        aperte = 1
        for pezzo in _PEZZO_DI_ESPANSIONE.finditer(testo, i + 2) if self.da_cercare > 0 else ():
            aperte += {"${": 1, "}": -1}.get(pezzo.group(), 0)
            if not aperte or pezzo.end() - i > self.da_cercare:
                break
        else:
            self.da_cercare -= len(testo) - i
            return None
        self.da_cercare -= pezzo.end() - i
        return None if aperte else pezzo.end()


def _e_un_elenco(letta):
    """G80e: l'espansione prende tutti i valori di un elenco (`${A[@]}`, `$@`)."""
    return letta["nome"] in ("@", "*") or letta["indice"] in _TUTTO_L_ELENCO


def _un_ordine(testo):
    """G80e: il testo ha un nome di git o gh e il nome di un loro comando che scrive."""
    return ("git" in testo or "gh" in testo or "hub" in testo) and _UN_GESTO.search(testo) is not None


def _testi_tagliati(testo, taglio, segni):
    """G80e: il testo con ogni pezzo scritto che può essere il valore di una variabile cambiato come dice il `taglio`: quello fra
    virgolette, una riga, un pezzo di riga senza le prime parole, anche diviso con i `segni` scelti dal comando. Conta solo un cambio che lascia un ordine di git o gh."""
    fatto = _per_un_modello(taglio["parola"]) if taglio["segno"][:1] in ("#", "%", "/") else _senza_apici(taglio["parola"])
    pezzi = [m.span(m.lastindex) for m in _FRA_APICI_O_NO.finditer(testo)]
    posti = [pezzi, [m.span() for m in _UNA_RIGA.finditer(testo)]]
    if segni:
        posti.append([m.span() for m in re.finditer(rf"[^\n'\"{re.escape(segni)}]+", testo)])
    in_riga = [(m.start(), [p.span() for p in re.finditer(r"\S+", m.group())]) for m in _UN_PEZZO_DI_RIGA.finditer(testo)]
    posti += [[(inizio + parole[n][0], inizio + parole[-1][1]) for inizio, parole in in_riga if len(parole) > n] for n in range(_PAROLE_SALTATE)]
    for scelti in posti:
        tagliati = [(da, a, _valori_tagliati(testo[da:a], taglio, fatto)) for da, a in scelti]
        tagliati = [uno for uno in tagliati if uno[2]]
        for quale in range(max((len(valori) for *_, valori in tagliati), default=0)):
            nuovo, i = "", 0
            for da, a, valori in tagliati:
                nuovo, i = nuovo + testo[i:da] + valori[min(quale, len(valori) - 1)], a
            yield nuovo + testo[i:]


def _valori_tagliati(valore, taglio, parola):
    """G80e: i valori cambiati dal `taglio` che sono ancora un ordine di git o gh."""
    try:
        nuovi = _da_ogni_git(valore) if taglio["nome"] in _RIEMPITE_DA_UN_MODELLO else _cambiati(valore, {**taglio, "nome": ""}, [parola])
    except _TroppiValori:  # `${C/$x/$y}`: non si sa che cosa cambia
        nuovi = _da_ogni_git(valore)
    return [nuovo for nuovo in dict.fromkeys(nuovi) if nuovo != valore and _un_ordine(nuovo)][:_PAROLE_SALTATE]


def _con_le_espansioni(comando, separatori):
    """G80e: il comando riletto con le sue espansioni; None se non ne ha, e nemmeno un segno scelto per dividere le parole."""
    comando = _come_annidati(comando)
    lette = _Espansioni(comando, separatori)
    return lette if lette.da_cercare <= 0 or lette.lette or _GRAFFE_LETTE in comando or lette.separatori or lette.rinvii or _SENZA_ESPANSIONI.search(comando) else None


def _come_annidati(comando):
    """G80e: `${ echo x; }` e `${| REPLY=x; }` di ksh, mksh e bash 5.3 scritti come `$(…)`."""
    aperte, cambi = [], []
    for graffa in _OGNI_GRAFFA.finditer(comando):
        if graffa.group() != "}":
            aperte.append(graffa)
        elif aperte and aperte[-1].group() == "{":
            aperte.pop()
        elif aperte:
            aperta = aperte.pop()
            con_reply = comando.startswith("|", aperta.end())
            cambi += [(aperta.start(), aperta.end() + con_reply, _GRAFFE_LETTE), (graffa.start(), graffa.end(), " echo $REPLY)" if con_reply else ")")]
    pezzi, i = [], 0
    for da, a, nuovo in sorted(cambi):
        pezzi += [comando[i:da], nuovo]
        i = a
    return "".join((*pezzi, comando[i:]))


def _senza_apici(testo):
    """G80e: una parola come la riceve la shell: `$'\\x5f'` tradotto, virgolette e barre tolte."""
    return re.sub(r"\\(.)|[\"']", r"\1", _dollaro_tradotto(testo) if "$'" in testo else testo, flags=re.S)


def _separatori(comando):
    """G80e: i segni che il comando sceglie per dividere le parole: `IFS=_`, `xargs -d _`, `read -d _`, `${(s:_:)C}`. Sono
    gruppi: quelli scritti, tutti insieme, e, se uno non si legge, ognuno di quelli possibili."""
    testi = [trovato[1] for scelti in _SEGNI_SCELTI for trovato in scelti.finditer(comando)]
    testi = [_RISERVA.sub(r"\1", _senza_apici(testo)) for testo in testi] + [m[2] for m in _SEGNO_DI_ZSH.finditer(comando)]
    oscuri = _IFS_RIEMPITA.search(comando) is not None or any(testo.startswith("`") or re.search(r"\$$", testo) for testo in testi)
    for nome in set().union(*map(_nomi_in, testi)) - {"IFS"}:
        valori = [_senza_apici(m[1]) for m in re.finditer(rf"\b{nome}=({_TESTO_DATO})", comando)]
        oscuri = oscuri or not valori or any("$" in v or "`" in v for v in valori)
        testi += valori
    scritti = frozenset("".join(_VARIABILE.sub("", testo) for testo in testi)) - frozenset(" \t\r\n'\"\\$`{}()")
    possibili = dict.fromkeys((*_SEGNI_PER_DIVIDERE, *_UNA_LETTERA.findall(comando))) if oscuri else ()
    return [gruppo for gruppo in (scritti, *possibili) if gruppo][:_TETTO_SEGNI]


def _diviso(testo, segni):
    """G80e: il testo con uno spazio al posto dei `segni` che dividono le parole, nelle parole che possono essere un comando."""
    segno = "[" + re.escape("".join(sorted(segni))) + "]"
    un_comando = re.compile(rf"(?:^|(?<=\W)|(?<=_)|{segno}){_PAROLE_DI_GIT}{segno}", re.I)
    return re.sub(r"[^\s'\"`$(){}]+", lambda m: re.sub(segno, " ", m.group()) if un_comando.search(m.group()) else m.group(), testo)


def _di_un_elenco(nome, parole):
    """G80e: i valori di un elenco: ogni parola, e le parole insieme, da ognuna fino in fondo (`${A[@]:1}`)."""
    return [(nome, parola) for parola in parole] + [(nome, " ".join(parole[i:])) for i in range(min(len(parole) - 1, _TETTO_VIE))]


def _elenchi_letti(testo):
    """G80e: i valori di `A=(…)` e `A+=(…)`, com'è scritto il testo."""
    trovati = []
    for inizio in re.finditer(r"\b(\w+)\+?=\(", testo):
        parole = []
        for pezzo in _PEZZO_DI_ELENCO.finditer(testo, inizio.end()):
            if pezzo.group() in ("(", ")") or len(parole) > _TETTO_VALORI:
                break
            if pezzo[1]:
                parole.append(re.sub(r"^\[[^]]*\]\+?=", "", _senza_apici(pezzo[1])))
        trovati += _di_un_elenco(inizio[1], parole)
    return trovati


def _argomenti_dati(parole, funzioni):
    """G80e: i valori di `$1`, `$2`, … e `$@`, che danno `set -- …`, `sh -c '…' nome …` e una funzione chiamata per nome."""
    lette, _ = _senza_davanti(parole, {"variabili": {}})
    if lette[:1] == ["set"]:
        dati = lette[lette.index("--") + 1:] if "--" in lette else lette[1 + (lette[1:2] == ["-"]):]
    elif lette[:1] and lette[0] in funzioni:
        dati = lette[1:]
    elif lette[:1] and _e_shell(os.path.basename(lette[0])) and _comando_della_shell(lette[1:]) in lette:
        dati = lette[lette.index(_comando_della_shell(lette[1:])) + 2:]
    else:
        return []
    dati = dati[:_TETTO_VALORI]
    numeri = [(str(n), dato) for n, dato in enumerate(dati, 1)]
    if "" in funzioni:  # dopo `shift` ogni argomento può essere diventato uno di quelli prima
        numeri += [(str(n), dato) for n in range(1, 10) for dato in dati[n:]]
    return numeri + [(nome, valore) for nome in ("@", "*", "__argomenti") for _, valore in _di_un_elenco(nome, dati)]


def _valori_in_piu(segmento, funzioni):
    """G80e: gli argomenti (`_argomenti_dati`), quello che `read A <<< "…"` legge, `printf -v A …`, `A[2]=…` e
    `set -A A …`."""
    parole = segmento["parole"]
    trovati = _argomenti_dati(parole, funzioni)
    trovati += [(scritto[1], scritto[2]) for scritto in (re.fullmatch(r"(\w+)\[[^]]*\]\+?=(.*)", p, re.S) for p in parole) if scritto]
    trovati += [("_", parola) for parola in parole[1:][-1:] if _un_ordine(parola)]
    for i in range(len(parole)):
        trovati += _riempite_dagli_argomenti(parole, i) or _riempite_da(parole, i, segmento["ingressi"])
    return trovati


def _riempite_dagli_argomenti(parole, i):
    """G80e: le variabili che la parola numero `i` riempie con gli argomenti: `for a; do`, `for a in "$@"`, `getopts`."""
    if parole[i] == "for" and (len(parole) == i + 2 or parole[i + 2:] in (["in", "$@"], ["in", "${@}"], ["in", "$*"])):
        return [("".join(parole[i + 1:i + 2]), _GLI_ARGOMENTI)]
    return [("OPTARG", _GLI_ARGOMENTI)] if parole[i] == "getopts" else []


def _riempite_da(parole, i, ingressi):
    """G80e: i valori che la parola numero `i` fa scrivere: `[[ x =~ y ]]`, `print -v`, `read`, `set -A`, `printf -v`."""
    parola, dopo = parole[i], parole[i + 1:]
    if parola == "=~":
        return [(nome, v) for nome in _RIEMPITE_DA_UN_MODELLO for t in parole[i - 1:i] for v in (t, *_da_ogni_git(t))]
    if parola in _LEGGONO_VARIABILI:
        return [(nome, letto) for nome in dopo if re.fullmatch(r"[A-Za-z_]\w*", nome) for letto in ingressi]
    if parola == "-A" and "set" in parole[:i]:
        return _di_un_elenco("".join(dopo[:1]), dopo[1:])
    if re.fullmatch(r"-\w*v", parola) and "print" in parole[:i]:
        return [("".join(dopo[:1]), " ".join(dopo[1 + (dopo[1:2] == ["--"]):]))]
    if parola.startswith("-v") and parole[i - 1] == "printf":
        nome, *dati = [parola[2:], *dopo] if parola[2:] else dopo or [""]
        return [(nome, stampa) for stampa in (_stampa_printf(dati),) if stampa is not None]
    return []


def _valori_sciolti(testo, stato, tranne, giri=3):
    """G80e: i testi che un valore può diventare, con le variabili e i `$(…)` che ha dentro. Al massimo `_TETTO_VALORI`."""
    testo = _con_le_stampe(testo, stato) or testo
    nome = next((n for n in sorted(_nomi_in(testo)) if n in stato["scritti"] and n != tranne), None) if giri else None
    if nome is None:
        return [testo]
    sciolti = []
    for valore in filter(None, _valori_letti(nome, stato)[0]):
        nuovo = _VARIABILE.sub(lambda m, v=valore: v if nome in m.groups() else m.group(), testo)
        if len(nuovo) <= _LUNGHEZZA:
            sciolti += _valori_sciolti(nuovo, stato, tranne, giri - 1)
        if len(sciolti) > _TETTO_VALORI:
            break
    return sciolti or [testo]


def _valori_espansi(nome, stato):
    """G80e: i valori che un'espansione può dare, e se ci sono tutti: quelli della sua variabile, com'erano e cambiati come dice
    l'espansione, e la parola che ha di riserva (`${C:-ls}`)."""
    letta, aperte = stato["espansioni"][nome], stato["aperte_ora"]
    if nome in aperte:
        return [letta["intera"]], True
    chiave = (nome, frozenset(aperte), sum(map(len, stato["scritti"].values())))
    if chiave not in stato["gia_espanse"]:
        if len(stato["gia_espanse"]) >= _TETTO_ESPANSIONI:
            raise _TroppiValori
        stato["gia_espanse"][chiave] = _valori_da_espandere(nome, letta, stato)
    return stato["gia_espanse"][chiave]


def _valori_da_espandere(nome, letta, stato):
    """G80e: il lavoro di `_valori_espansi`, fatto una volta sola per ogni espansione."""
    stato["aperte_ora"].add(nome)
    try:
        parole = _valori_sciolti((_per_un_modello if letta["segno"][:1] in ("#", "%", "/") else _senza_apici)(letta["parola"]), stato, nome)
        prima, tutti = _valori_della_variabile(letta, stato, nome)
    finally:
        stato["aperte_ora"].discard(nome)
    if nome in stato["nude"] and any(v is not _IGNOTO and len(v) > _TETTO_ESPANSIONE for v in prima):
        raise _TroppiValori  # senza virgolette ogni parola del valore è una parola del comando: troppe da rileggere in tempo
    # se la variabile non si sa, l'espansione resta com'era scritta: quella la giudicano già le letture di prima
    prima = [letta["intera"] if v is _IGNOTO or _SEGNAPOSTO_TROVA.fullmatch(v) else v for v in prima]
    valori = list(prima)
    while True:  # `C=${C#x}; C=${C#x}`, o un ciclo: la stessa espansione, una dopo l'altra
        nuovi = [n for v in prima if v != letta["intera"] for n in _cambiati(v, letta, parole)]
        prima = [n for n in dict.fromkeys(nuovi) if n not in valori]
        valori += prima
        if not prima or len(valori) > _TETTO_VALORI:
            break
    if letta["segno"].strip(":") in ("-", "=", "+"):
        valori += [letta["intera"] if "$(" in parola or "`" in parola else parola for parola in parole]
    return list(dict.fromkeys(valori)), tutti and len(valori) <= _TETTO_VALORI


def _valori_della_variabile(letta, stato, nome):
    """G80e: i valori della variabile di un'espansione e, se uno è il nome di un'altra (`${!N}`, `${(P)N}`, `declare -n R=C`), anche i suoi."""
    if letta["nome"] not in stato["scritti"]:
        return [_IGNOTO], True
    trovati, tutti = _valori_letti(letta["nome"], stato)
    valori = [s for v in trovati for s in (_valori_sciolti(v, stato, nome) if v else [v])]
    for altro in [v for v in valori if v in stato["scritti"]]:
        valori += [s for v in _valori_letti(altro, stato)[0] for s in (_valori_sciolti(v, stato, nome) if v else [v])]
    return list(dict.fromkeys(valori)), tutti


def _per_un_modello(parola):
    """G80e: la parola di `${C#…}` senza virgolette e barre. I segni che avevano davanti una barra, o le virgolette intorno, valgono
    solo per sé (`\\*`, `'*'`): diventano lettere che nessun modello usa (vedi `_lettere_vere`)."""
    def nascosti(testo):
        return re.sub(r"[^\w$`{}\s]", lambda m: chr(_LETTERE_NASCOSTE + ord(m[0])) if m[0] < "\x7f" else m[0], testo)

    return re.sub(r"\\(.)|'([^']*)'|\"((?:[^\"\\]|\\.)*)\"", lambda m: nascosti(m[1] or m[2] or m[3] or ""), parola, flags=re.S)


def _lettere_vere(testo):
    """G80e: il testo con i segni nascosti da `_per_un_modello` com'erano."""
    return re.sub(r"[\ue000-\ue07f]", lambda m: chr(ord(m[0]) - _LETTERE_NASCOSTE), testo)


def _una_lettera(scritta):
    """G80e: un pezzo di modello che prende una lettera sola (`?`, `[a-z]`, `[[:digit:]]`, `x`), come espressione."""
    if len(scritta) < 3:
        return "." if scritta == "?" else re.escape(_lettere_vere(scritta))
    dentro = _IN_UNA_CLASSE.sub(lambda m: _CLASSI.get(m[1], re.escape(m[1]) if len(m[1]) == 1 else "") if m[1] else m[2] if m[2] == "-" else re.escape(_lettere_vere(m[2])),
                                re.sub("^[!^]", "", scritta[1:-1]))
    letta = f"[{'^' if scritta[1] in '!^' else ''}{dentro}]"
    try:
        re.compile(letta)
    except re.error:
        return "."
    return letta


class _Modello:
    """G80e: un modello della shell (`*x`, `[a-z]?`): i pezzi fra un asterisco e l'altro. Si cerca un pezzo dopo l'altro, senza mai
    tornare indietro: il tempo non cresce con il numero degli asterischi."""

    def __init__(self, scritto, rovescio=False):
        pezzi: list = [[]]
        for lettera in _PEZZO_DI_MODELLO.findall(scritto):
            if lettera[0] == "*":
                pezzi.append([])
            else:
                pezzi[-1].append(_una_lettera(lettera))
        if rovescio:
            pezzi = [pezzo[::-1] for pezzo in pezzi[::-1]]
        self.ultimo = len(pezzi[-1])
        self.pezzi = [re.compile("".join(pezzo), re.S) for pezzo in pezzi]

    def prende(self, valore, da=0):
        """Dove può finire il pezzo di `valore` che comincia a `da`: la fine più vicina e la più lontana; None se non c'è."""
        trovato = self.pezzi[0].match(valore, da)
        for pezzo in self.pezzi[1:]:
            trovato = trovato and pezzo.search(valore, trovato.end())
        if not trovato or len(self.pezzi) == 1:
            return trovato and (trovato.end(), trovato.end())
        lontano = next(i for i in range(len(valore) - self.ultimo, -1, -1) if i <= trovato.start() or self.pezzi[-1].match(valore, i))
        return trovato.end(), max(trovato.end(), lontano + self.ultimo)

    def cambia(self, valore, nuovo, quante):
        """`${C/x*y/z}`: il valore con `nuovo` al posto dei primi `quante` pezzi presi (0: tutti)."""
        if len(self.pezzi) == 1:
            return self.pezzi[0].sub(lambda m: nuovo.replace(_IL_PRESO, m[0]), valore, count=quante) if self.ultimo else valore
        fatto, i = "", 0
        for _ in range(quante or _TETTO_CAMBI):
            inizio = self.pezzi[0].search(valore, i)
            preso = inizio and self.prende(valore, inizio.start())
            if not preso or preso[1] == i:
                break
            fatto, i = fatto + valore[i:inizio.start()] + nuovo.replace(_IL_PRESO, valore[inizio.start():preso[1]]), preso[1]
        return fatto + valore[i:]


def _cambiati(valore, letta, parole):
    """G80e: il valore di una variabile cambiato come dice l'espansione, in ogni modo che le shell conoscono."""
    segno, nuovi = letta["segno"], []
    if _e_un_elenco(letta) and " " in valore and segno[:1] != ":":  # `${A[@]#x}`: si cambia ogni parola, non tutto il valore
        cambiate = [_cambiati(pezzo, {**letta, "nome": "", "indice": ""}, parole) or [pezzo] for pezzo in valore.split()[:_TETTO_VALORI]]
        nuovi += [" ".join(uno[min(i, len(uno) - 1)] for uno in cambiate) for i in (0, 1)]
    for parola in parole:
        if segno[:1] in ("%", "#", "/"):
            nuovi += _senza_un_pezzo(valore, segno, parola)
        elif segno == ":":
            nuovi += _pezzo_del_valore(valore, parola)
    if letta["indice"]:
        nuovi += _pezzo_del_valore(valore, letta["indice"].strip("[]").replace(",", ":"), da_uno=True)
    if segno[:1] in ("^", ",", "~", "@") or re.search("[LU]", letta["regole"]) or re.match("&?[lu]", letta["parola"]):
        nuovi += [valore.lower(), valore.upper(), valore.swapcase(), valore[:1].swapcase() + valore[1:]]
    return nuovi


def _da_ogni_git(valore):
    """G80e: quando non si sa quanto si toglie davanti, il comando può cominciare da ogni git o gh."""
    return [valore[trovato.start():] for trovato in re.finditer("git|gh", valore, re.I)][:8]


def _pezzo_oscuro(valore, segno):
    """G80e: quello che resta quando il modello non si legge: da ogni git, o fino a ogni parola. Se si toglie in mezzo non si sa."""
    if segno[0] == "#" or segno == "/#":
        return _da_ogni_git(valore)
    if segno[0] == "%" or segno == "/%":
        fini = [trovato.end() for trovato in _FINE_DI_UN_ORDINE.finditer(valore)][:-_TETTO_VIE - 1:-1]
        return [valore[:fine] for fine in (*fini, *range(max(0, len(valore) - _TETTO_VIE), len(valore)))]
    if re.search(rf"\b{_PAROLE_DI_GIT}\b", valore):
        raise _TroppiValori
    return []


def _senza_un_pezzo(valore, segno, parola):
    """G80e: `${C#x}`, `${C%x}`, `${C/x/y}`."""
    modello, _, nuovo = parola.partition("/") if segno[0] == "/" else (parola, "", "")
    nuovo = _lettere_vere(nuovo)
    if _MODELLO_OSCURO.search(modello):
        return _pezzo_oscuro(valore, segno)
    if segno in ("/#", "/%"):
        return [nuovo + v if segno == "/#" else v + nuovo for v in _senza_un_pezzo(valore, segno[1], modello)]
    if segno[0] == "#":
        return [valore[fine:] for fine in _Modello(modello).prende(valore) or ()]
    if segno[0] == "%":
        return [valore[:len(valore) - fine] for fine in _Modello(modello, True).prende(valore[::-1]) or ()]
    nuovi = dict.fromkeys((nuovo, nuovo.replace("&", _IL_PRESO)))  # bash 5.2: `&` è il pezzo che il modello ha preso
    return [_Modello(modello).cambia(valore, n, quante) for n in nuovi for quante in (0, 1)] if modello else []


def _pezzo_del_valore(valore, scritto, da_uno=False):
    """G80e: `${C:2:9}`, `${C[3,-1]}` di zsh, che conta `da_uno`, e `${C:s/x/y/}`. Se i numeri non si leggono, da ogni git o gh."""
    cambio = re.fullmatch(r"g?s(\W)(.*?)\1(.*?)(?:\1.*)?", scritto, re.S)
    if cambio:
        return [valore.replace(cambio[2], cambio[3]), valore.replace(cambio[2], cambio[3], 1)] if cambio[2] else []
    if not scritto.strip("@*"):
        return []
    return _dal_posto(valore, [n.strip(" ()") or "0" for n in scritto.split(":")], da_uno)


def _dal_posto(valore, numeri, da_uno):
    """G80e: il pezzo del valore che comincia e finisce dove dicono i `numeri`; contano `da_uno` gli indici di zsh."""
    if not all(re.fullmatch(r"-?\d{1,6}", n) for n in numeri[:2]):
        interi = _da_ogni_git(valore)
        return interi if len(numeri) < 2 else [v for intero in interi for v in (intero, *_pezzo_oscuro(intero, "%"))]
    inizio, fine = int(numeri[0]), int(numeri[1]) if len(numeri) > 1 else None
    if da_uno:
        inizio -= inizio > 0
        return [valore[inizio:][:1]] if fine is None else [valore[inizio:len(valore) + 1 + fine if fine < 0 else fine]]
    resto = valore[inizio:]
    return [resto if fine is None else resto[:fine]]


# un pezzo di testo per volta: una barra con la sua lettera, un testo fra virgolette, `${`, o un segno solo
_PEZZO_DI_TESTO = re.compile(r"\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"|\$\{|.", re.S)

# lo stesso, ma `$'l\'altro'` è un testo solo: la barra vale anche lì dentro (bash, zsh e ksh)
_PEZZO_COL_DOLLARO = re.compile(r"\$'(?:[^'\\]|\\.)*'|" + _PEZZO_DI_TESTO.pattern, re.S)


def _altri_modi_fra_rovesci(interno, doppio):
    """G80a: un comando fra apici rovesci come lo legge la shell, tolte le barre; niente se non cambia."""
    pulito = _senza_barre(interno, doppio)
    return [pulito, *_righe_da_incollare(pulito)] if pulito != interno else []


def _conto_che_comincia(testo, i):
    """G80d: il conto (`$((…))`, `$[…]`, `((…))`, `a[…]`) che comincia in quel punto, intero; vuoto se non ce n'è uno."""
    return testo[i:_fine_del_conto(testo, i) or i] if testo[i] in "$([" else ""


def _senza_commenti(testo, certi, pezzi=_PEZZO_DI_TESTO):
    """G96a: il testo senza i commenti, come lo legge la shell: da un `#` a inizio parola, fuori dalle virgolette, fino
    a fine riga. Un apostrofo in un commento (`# l'ho fatto`) inganna la lettura pulita, che prende il comando dopo
    per un testo fra apici. Con `certi` si tolgono solo i commenti sicuri: non un `#` dentro `${…}` (`${X/ #/}`),
    attaccato a una parentesi (`(#i)` di zsh) o (G80d) dentro un conto, dopo il quale il comando continua."""
    tenuti, prima, graffe, i = [], " ", 0, 0
    davanti = " \t\r\n;&|" if certi else " \t\r\n;&|()<>`"
    while i < len(testo):
        if testo[i] == "#" and prima in davanti and not (certi and graffe):
            fine = testo.find("\n", i)
            i = len(testo) if fine < 0 else fine
            continue
        pezzo = (certi and _conto_che_comincia(testo, i)) or pezzi.match(testo, i).group()
        graffe = max(0, graffe + {"${": 1, "}": -1}.get(pezzo, 0))
        prima = pezzo if len(pezzo) == 1 else "x"
        tenuti.append(pezzo)
        i += len(pezzo)
    return "".join(tenuti)


def _decidi(comando, stato, profondita):
    """La lettura pulita (K67), anche dei comandi annidati, con lo stesso `stato` (variabili, cartella, ramo).

    K71, giudizio bis della PR 979: dentro un testo annidato (`sh -c "…"`, `eval`, `$C`, `$(…)`) l'asterisco di un
    invio è sempre fermo. Finito il testo annidato, si rimette il valore di prima (il `finally`), così un `eval true`
    non cambia il giudizio sul resto del comando."""
    prima_stella = stato.get("stella_nuda", True)
    if profondita:
        stato["stella_nuda"] = True
    try:
        return _decidi_testo(comando, stato, profondita)
    finally:
        stato["stella_nuda"] = prima_stella


def _decidi_testo(comando, stato, profondita, ancora=True):
    """Il giudizio di un testo: com'è scritto o, nella lettura di G96a, senza i commenti. G80d: con `ancora` si legge anche
    come le shell per cui un testo incorporato finisce prima."""
    if profondita > _PROFONDITA:
        return ("blocca", MOTIVO_CHIARO)
    if stato.get("solo_prima"):
        return _decidi_lettura(*_testi_incorporati(comando), stato, profondita)
    in_piu = _dove_finisce_prima(comando) if ancora else []
    if in_piu is None:
        return ("blocca", MOTIVO_CHIARO)
    for lettura in in_piu:
        risultato = _decidi_testo(lettura, _copia_dello_stato(stato), profondita, ancora=False)
        if risultato:
            return risultato
    return _con_i_posti(comando, stato, profondita)


def _con_i_posti(comando, stato, profondita):
    """G80d: i modi di togliere i testi incorporati da un comando. I pezzi che si leggono da soli (`spaiati`) si rileggono nelle
    cartelle dove il resto del comando è passato."""
    fuori, passati = stato.get("passati"), {}
    stato["passati"] = passati
    try:
        risultato = _decidi_i_blocchi(comando, stato, profondita)
    finally:
        stato["passati"] = fuori
    if risultato or "<<" not in comando:
        return risultato
    valori = _lettore_dei_valori(comando)
    spaiati = dict.fromkeys((*_blocchi_della_shell(comando).spaiati, *(valori.spaiati if valori else ())))
    return _anche_dopo_un_cd(spaiati, passati, stato, profondita)


def _decidi_i_blocchi(comando, stato, profondita):
    """Il giudizio in ognuno dei modi di togliere i testi incorporati."""
    *altre, ultima = _letture_dei_blocchi(comando)  # G80b
    for senza_blocchi, corpi, solo_prima in altre:
        copia = {**_copia_dello_stato(stato), "solo_prima": solo_prima}
        risultato = _decidi_lettura(senza_blocchi, corpi, copia, profondita)
        if risultato:
            return risultato
    return _decidi_lettura(*ultima[:2], stato, profondita) or _dopo_un_blocco_dubbio(comando)


def _decidi_lettura(senza_blocchi, corpi, stato, profondita):
    """Il giudizio di un testo a cui sono già stati tolti i testi incorporati (`corpi`)."""
    if _conti(senza_blocchi) is None:
        return ("blocca", MOTIVO_CHIARO)
    stato["corpi"] = stato["corpi"] + corpi
    if stato.get("piu_avanti"):  # G96a: senza i commenti (un testo che nessuno lancia); nel dubbio in due modi
        letto = _LettoreDiBlocchi(senza_blocchi, dentro=False).leggi() if "#" in senza_blocchi else None  # G80d
        della_shell = letto.senza_blocchi(letto.commenti) if letto else senza_blocchi
        tutti, senza_blocchi = (_senza_commenti(senza_blocchi, certi) for certi in (False, True))
        for altro in {tutti: None, della_shell: None}:
            risultato = altro != senza_blocchi and _decidi_senza_blocchi(altro, _copia_dello_stato(stato), profondita)
            if risultato:
                return risultato
    return _decidi_senza_blocchi(senza_blocchi, stato, profondita)


_MODELLO = re.compile(r"(\bcase\s+\S+\s+in\s+\(?|;;\s*\(?)(?!esac\b)[^\s()`$\"'\\]+\)")


def _senza_modelli(comando):
    """G80a: in `case x in a) …;; *) …` il testo prima della parentesi è un modello, non il nome di un programma."""
    pulito = _MODELLO.sub(r"\1x)", comando)
    return type(comando)(pulito) if pulito != comando else comando


def _decidi_senza_blocchi(comando, stato, profondita):
    """Il giudizio di un testo senza blocchi `<<EOF`: prima i `$(…)` dentro, poi un pezzo alla volta."""
    prima = _annidati(comando)
    if stato.get("solo_prima"):
        return _decidi_annidati(*prima, stato, profondita)
    adesso = _annidati(comando, _chiusura_della_shell)
    adesso = (adesso[0], [_senza_modelli(interno) if "case" in interno else interno for interno in adesso[1]])
    risultato = None
    if adesso != prima:  # G80a: una parentesi fra apici; si giudica in tutti e due i modi
        risultato = _decidi_annidati(*prima, {**_copia_dello_stato(stato), "solo_prima": True}, profondita)
    return risultato or _decidi_annidati(*adesso, stato, profondita)


_APICE_APERTO = re.compile(r"\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"|(['\"\\])", re.S)


def _fino_all_apice_aperto(testo):
    """G80a: il testo prima del primo apice (o della barra in fondo) che non si chiude."""
    return testo[:next((m.start() for m in _APICE_APERTO.finditer(testo) if m.group(1)), len(testo))]


_SOLO_NUMERI = re.compile(r"[\d \t()+*/%-]*")  # G102: in un conto così non c'è niente che possa diventare un comando


def _senza_conto(interno, stato):
    """G80c: di un conto restano solo i comandi che ha dentro: `i=$(($i + 1))` non lancia il valore di `$i`."""
    if isinstance(interno, _Conto) and _SOLO_NUMERI.fullmatch(interno):
        return ""
    if "posti" not in stato or not isinstance(interno, _Conto):
        return interno
    return " ".join(f"$({pezzo})" for pezzo in _annidati(interno, _chiusura_della_shell)[1])


def _ricorda_le_virgolette(testo, stato):
    """G80c: segna le variabili scritte senza virgolette (`nude`) e quelle il cui nome arriva intero al programma
    (`fra_apici`). Un testo rifatto con i valori (`solo_parole`) ha virgolette messe dal guardiano: non conta."""
    if "nude" not in stato or stato.get("solo_parole"):
        return
    pezzi = _FRA_VIRGOLETTE.findall(testo)
    stato["nude"] = stato["nude"] | _nomi_in(_FRA_VIRGOLETTE.sub(" ", testo))
    stato["fra_apici"] = stato["fra_apici"].union(
        _DOPO_LA_BARRA.findall(testo), *(_nomi_in(pezzo) for pezzo in pezzi if pezzo[0] == "'"))


def _posti(stato):
    return stato["posti"] if "posti" in stato else [(stato["ramo"], stato["dove"])]


_ALTROVE = (None, False, False)  # G80f: dove si passa senza che sia un posto delicato: conta per chi da lì si sposta ancora
_SI_SPOSTANO = re.compile(r"(?<![\w.-])(?:cd|pushd|popd|chdir|-C|--chdir)(?![\w.-])")


def _si_sposta(cosa):
    """G80f: questo comando (un testo, o i pezzi di una funzione) cambia ancora cartella?"""
    testo = cosa if isinstance(cosa, str) else "\n".join(parola for segmento in cosa for parola in segmento["parole"])
    return _SI_SPOSTANO.search(testo) is not None


def _posti_delicati(stato):
    """G80d: dove si è adesso, se è un ramo principale o una cartella di git o del lucchetto."""
    delicati = {}
    for ramo, dove in _posti(stato):
        chiave = (ramo if ramo in PROTETTI else None, dove["git"], dove["ganci"])
        if any(chiave):
            delicati.setdefault(chiave, (ramo, dove))
    return delicati


def _anche_dopo_un_cd(dentro, passati, stato, profondita):
    """G80d: `cd x; echo $(…)`: i comandi dentro `$(…)` partono nella cartella dove è arrivato un `cd` di fuori. Si
    rileggono in ognuna di quelle delicate, senza guardare se il `cd` viene prima o dopo: può stare in una funzione."""
    for (chiave, (ramo, dove)), interno in itertools.product(passati.items(), dentro):
        if chiave == _ALTROVE and (len(dove["vie"]) == 1 or not _si_sposta(interno)):
            continue
        copia = {**_copia_dello_stato(stato), "ramo": ramo, "dove": dove}  # un `cd` scritto in uno non sposta gli altri
        if "posti" in stato:
            copia["posti"] = [(ramo, dove)]
        risultato = _primo_fermo([_senza_conto(interno, copia)], copia, profondita)
        if risultato:
            return risultato
    return None


# G80d: quanti pezzi si giudicano (una parola vale un terzo) in tutte le letture di un comando: uno vero ne ha al massimo
# duemila. Oltre, nel dubbio fermo
_TETTO_PEZZI = 8_000
_GIUDICATI = [0]  # si conta da capo a ogni `_giudizi`
_RILETTURE = [0]  # G102: quante volte si rileggono gli stessi pezzi per trovare dove finisce una funzione, o chi scrive in una tabella
_TETTO_RILETTURE = 150_000
_CORPI_RILETTI = [0]  # G80f: lo stesso conto, per i corpi delle funzioni riletti dopo un `cd`


def _conta_le_riletture(quante):
    """G102: un testo finto lunghissimo non deve tenere occupato il guardiano: oltre il tetto, nel dubbio, fermo."""
    _RILETTURE[0] += quante
    if _RILETTURE[0] > _TETTO_RILETTURE:
        raise _TroppoLungo


def _tonde_aperte(aperte, segno):
    """G80f: quante parentesi restano aperte dopo i segni davanti a un pezzo. Quella dopo il modello di un `case` non ne chiude."""
    for tonda in re.findall(r"[()]", segno):
        aperte = max(0, aperte + (1 if tonda == "(" else -1))
    return aperte


def _chiude_la_graffa(corpo):
    """G80f: il pezzo dove si chiude la funzione che comincia con una graffa. None se non si sa: `a=( } )`, `case x in }) …` e
    `[[ a && } ]]` hanno una graffa che non chiude niente."""
    aperte = tonde = casi = prove = 0
    for j, segmento in enumerate(corpo):
        parole, tonde = segmento["parole"], _tonde_aperte(tonde, segmento["segno"])
        casi += parole.count("case") - (parole[:1] == ["esac"])
        prima, prove = prove, max(0, prove + parole.count("[[") - parole.count("]]"))  # in zsh `[[ … ]]` può andare a capo
        aperte += 0 if tonde else parole.count("{") - (parole[:1] == ["}"] and not prima)
        if aperte <= 0:
            return None if casi > 0 or len(parole) > 1 else j
        if _con_un_valore_aperto(parole) or (tonde and "case" in parole):  # `( case x in a) …`: quella parentesi confonde il conto
            return None
    return None


def _chiude_la_tonda(corpo, aperte):
    """G80f: come `_chiude_la_graffa`, per una funzione fra parentesi. `case x in a)`: quella parentesi non chiude niente."""
    for j, segmento in enumerate(corpo):
        aperte += segmento["segno"].count("(") - segmento["segno"].count(")") if j else 0
        if aperte <= 0:
            return j
        if "case" in segmento["parole"] or _con_un_valore_aperto(segmento["parole"]):
            return None
    return None


_VALORE_APERTO = re.compile(r"\$\{[^}]*$|(?<!\[)\[(?!\[)[^]]*$")


def _con_un_valore_aperto(parole):
    """G80f: `${X#(}` e `a[x)]=1`, tagliati alla parentesi: quello che viene dopo è ancora il valore."""
    return _VALORE_APERTO.search(" ".join(parole)) is not None


def _dal_corpo_in_poi(segmenti, i):
    """G80f: i pezzi da dove comincia il corpo della funzione che si apre al pezzo `i`, e i segni che ha davanti."""
    primo = segmenti[i]
    parole, corpo, davanti = primo["parole"], segmenti[i + 1:], ""
    if parole[:1] == ["function"] and (len(parole) > 2 or not primo["poi"].startswith("()")):
        corpo = [{**primo, "parole": parole[2:], "segno": ""}, *corpo]
    while corpo and not corpo[0]["parole"]:
        davanti, corpo = davanti + corpo[0]["segno"], corpo[1:]
    return corpo, (davanti + (corpo[0]["segno"] if corpo else "")).removeprefix("()")


def _corpo_di_funzione(segmenti, i, incerta):
    """G80f: i pezzi della funzione che si apre al pezzo `i`: fino alla graffa o alla parentesi che la chiude o, se non si sa,
    fino in fondo."""
    _conta_le_riletture(len(segmenti) - i)
    corpo, davanti = _dal_corpo_in_poi(segmenti, i)
    if incerta:
        return corpo
    if "(" in davanti:
        return corpo[:_chiude_la_tonda(corpo, davanti.count("(") - davanti.count(")"))]
    return corpo[:_chiude_la_graffa(corpo)] if corpo and corpo[0]["parole"][:1] == ["{"] else corpo


# G80f: dove finisce una funzione non si sa se c'è una graffa fra apici da sola (`'}'`: per la shell è una parola, ma nei pezzi
# gli apici non si vedono più), o una parentesi in un valore o in un indice (`${X%)}`, `a[x)]=1`), in un elenco con `[[` dentro
# o in un conto che non lo è (`$(( ls ) )`), o una graffa dopo un file (`>a }`, `>}`), o una parentesi da sola dopo `=~` (G101)
_FINE_INCERTA = re.compile(r"(['\"])\}\\*\1|\\\}|\}(?:''|\"\")|(?:''|\"\")\}|\$\{[^}({\n]*\)|\w\[(?:\[|[^][\s()]*[\s()])|"
                           r"=\([^()]*\[\[|\(\([^()]*\)\s+\)|[<>][ \t]*(?:[^\s;&|<>()]+[ \t]+)?\}|=~[^\n()=]*\)")


def _per_dopo(segmenti, incerta):
    """G80f: quello che la shell tiene da parte e lancia più avanti: i corpi delle funzioni (pezzi) e i testi di `trap`."""
    corpi, testi, prima = [], [], []
    for i, segmento in enumerate(segmenti):
        parole = segmento["parole"]
        if segmento["poi"].startswith("()") or parole[:1] == ["function"]:
            corpi.append(_corpo_di_funzione(segmenti, i, incerta))
        lette, _ = _senza_davanti(parole, {"variabili": {}})
        if lette[:1] == ["trap"]:
            testi += [p for p in lette[1:] if p != "--"][:1]
        testi += _corpi_di_funzione(parole, {"prima": prima})
        prima = parole
    return corpi, testi


def _tieni_da_parte(segmenti, stato):
    """G80f: aggiunge quello che parte dopo (`_per_dopo`) a `rimandati`, uno solo per tutte le copie dello stato."""
    corpi, testi = _per_dopo(segmenti, stato.get("fine_incerta", True))
    rimandati = stato.setdefault("rimandati", {})
    chiavi = [tuple((*segmento["parole"], segmento["segno"]) for segmento in corpo) for corpo in corpi]
    for chiave, cosa in zip((*chiavi, *testi), (*corpi, *testi)):
        if chiave not in rimandati:
            rimandati[chiave] = (cosa, stato["annidati"], set(), _si_sposta(cosa))


def _anche_quello_di_dopo(passati, partenza, stato, profondita):
    """G80f: `f() { …; }; cd x; f`, `trap '…' EXIT; cd x`: una funzione, o il testo di `trap`, parte nella cartella dove si è
    arrivati. Si rilegge in ognuna di quelle delicate, senza guardare se viene prima o dopo."""
    tutti = itertools.product(passati.items(), list(stato["rimandati"].values()))
    for (chiave, (ramo, dove)), (cosa, annidati, letti, si_sposta) in tutti:
        if chiave == _ALTROVE and (not si_sposta or (len(dove["vie"]) == 1 and not isinstance(cosa, str))):
            continue
        posto = (chiave[1:], chiave[0] is None, dove.get("vie"))
        gia_letto = any(altro in letti for altro in (posto, (chiave[1:], False, (None,))))  # chi non sa dov'è le prova tutte
        if gia_letto or (chiave in partenza and not isinstance(cosa, str)):
            continue
        letti.add(posto)
        copia = {**_copia_dello_stato(stato), "ramo": ramo, "dove": dove, "annidati": annidati, "rimandati": {}}
        if "posti" in stato:
            copia["posti"] = [(ramo, dove)]
        risultato = _giudica_il_rimandato(cosa, copia, profondita)
        if risultato:
            return risultato
    return None


def _giudica_il_rimandato(cosa, stato, profondita):
    """G80f: il giudizio di un testo di `trap`, o dei pezzi di una funzione con i `$(…)` che hanno dentro."""
    if isinstance(cosa, str):
        return _esegui_testo(cosa, stato, profondita) if cosa.strip("-") else None
    if _troppi_pezzi(cosa, _CORPI_RILETTI):
        return ("blocca", MOTIVO_CHIARO)
    numeri = [int(n) for segmento in cosa for parola in segmento["parole"] for n in _SEGNAPOSTO_TROVA.findall(parola)]
    dentro = [_senza_conto(comando, stato) for n in numeri for comando in stato["annidati"][n:n + 1]]
    risultato, passati = _giudica_i_pezzi(cosa, stato, profondita)
    return risultato or _anche_dopo_un_cd(dentro, passati, stato, profondita)


def _giudica_i_pezzi(segmenti, stato, profondita):
    """I comandi semplici, uno dopo l'altro: il primo fermo, e i posti dove si passa (vedi `_posti_delicati`)."""
    aperte, sospeso, passati = [], [], {}
    vie = dict.fromkeys(stato["dove"].get("vie", (".",)))  # G80f: tutte le cartelle dove si passa
    giudica = _giudica_con_ogni_valore if "posti" in stato else _giudica_pulito
    blocchi = _Blocchi(segmenti, stato, profondita)  # G80e
    for i, segmento in enumerate(segmenti):
        letti = stato["letti_adesso"] = set()  # G91c
        _segna_la_strada(segmento, stato)
        _segui_le_tonde(segmento["segno"], stato, aperte, sospeso, blocchi.modello(i))
        risultato = blocchi.prima_di(i, sospeso)
        prima = stato["dove"]
        risultato = risultato or giudica(segmento, stato, profondita)
        _dopo_un_cd(segmento, prima, stato, sospeso)
        blocchi.dopo(i, prima)
        stato["prima"], stato["letti_prima"] = segmento["parole"], letti
        if risultato:
            return risultato, passati
        passati = {**_posti_delicati(stato), **passati}
        vie.update(dict.fromkeys(via for _, dove in _posti(stato) for via in dove.get("vie", (".",))))
    vie = _poche(vie)  # e ognuna può essere quella di prima (`cd -`)
    dove = {**stato["dove"], "vie": vie, "vie_prima": vie}
    passati[_ALTROVE] = (stato["ramo"] if None not in vie else _ForseMain("main"), dove)
    return None, passati


def _troppi_pezzi(segmenti, conto=_GIUDICATI):
    """G80d: conta i pezzi da giudicare; vero quando, in tutte le letture del comando, sono troppi."""
    conto[0] += 1 + len(segmenti) + sum(len(segmento["parole"]) for segmento in segmenti) // 3
    return conto[0] > _TETTO_PEZZI


def _decidi_annidati(testo, dentro, stato, profondita):
    """Il giudizio di un testo già diviso nei comandi che ha dentro (`dentro`) e in quello che resta fuori."""
    prima, partenza = stato["dove"], _posti_delicati(stato)
    risultato = _primo_fermo([_senza_conto(interno, stato) for interno in dentro], stato, profondita)
    if risultato:
        return risultato
    _resta_anche(prima, stato, True)  # G57d: `$(cd docs && pwd)` non sposta la shell
    base, numeri = len(stato["annidati"]), _numera(dentro, stato)
    testo = _SEGNAPOSTO_TROVA.sub(lambda m: _SEGNAPOSTO.format(numeri.get(int(m[1]), base + int(m[1]))), testo)
    try:
        segmenti = _segmenti(testo)
    except ValueError:  # virgolette che non si chiudono: la shell non lo lancerebbe, ma nel dubbio
        pulito = re.sub(r"[\"'\\]", "", testo).lower()
        if _PAROLE_PERICOLOSE.search(pulito) or ("$'" in testo and _fermo_nel_codice(testo, stato["ramo"], stato["ramo_di"])):  # G59
            return ("blocca", MOTIVO_CHIARO)
        segmenti = _segmenti(_fino_all_apice_aperto(testo))  # G80a: le righe prima di quell'apice la shell le lancia
    if _troppi_pezzi(segmenti):
        return ("blocca", MOTIVO_CHIARO)
    _ricorda_le_virgolette(testo, stato)
    _segna_le_aperte(testo, stato)
    stato["continua"] = _RIGA_CHE_CONTINUA.search(testo) is not None
    if "scritti" in stato:
        _ricorda_i_valori(testo, segmenti, stato)
    for segmento in segmenti:  # prima le variabili: `B=x; …` vale per i pezzi dopo
        _senza_davanti(segmento["parole"], {"variabili": stato["variabili"]})
    _tieni_da_parte(segmenti, stato)
    risultato, passati = _giudica_i_pezzi(segmenti, stato, profondita)
    if risultato:
        return risultato
    if stato.get("passati") is not None:
        stato["passati"].update(passati)
    return (_anche_dopo_un_cd(dentro, {k: v for k, v in passati.items() if k not in partenza}, stato, profondita)
            or _anche_quello_di_dopo({**partenza, **passati}, partenza, stato, profondita))


# G89: la barra rovescia a fine riga (anche con il ritorno del carrello davanti all'a capo) fa incollare le righe;
# dentro un codice in riga (`os.system('gi\\\nt …')`) la stessa cosa è scritta a lettere: `\\` e poi `\n` (o `\r\n`)
_CONTINUA = re.compile(r"\\\r?\n|\\\\(?:\\r)?\\n")
# K99a: una riga che continua sotto: la lettura con le righe com'erano vede solo l'inizio del comando, e a dire che cosa manca
# (`-F private=true`) è quella con le righe incollate, che c'è sempre
_RIGA_CHE_CONTINUA = re.compile(r"(?<!\\)(?:\\\\){0,9}\\\r?\n")


def _righe_incollate(comando):
    """G89: il comando con le righe che continuano incollate, come fa la shell (`git \\⏎push` è `git push`), anche
    quando l'a capo è scritto a lettere in un codice in riga. Dove la shell non incolla (fra apici semplici) si incolla
    lo stesso: nel dubbio, la lettura in più può solo fermare."""
    return _CONTINUA.sub("", comando)


def _righe_incollate_della_shell(comando):
    """G80a: come `_righe_incollate`, ma due barre sono una barra scritta: lì la shell non incolla (`C:\\\\⏎`)."""
    return re.sub(r"(\\\\)|\\\r?\n", lambda trovato: trovato.group(1) or "", comando)


def _righe_da_incollare(comando):
    """G80a: i testi con le righe incollate come fa la shell. In un commento e in un testo incorporato con la parola di fine
    fra apici una barra in fondo non incolla: per questo si incolla anche dopo averli tolti (i commenti in due modi:
    quelli dentro `"$(…)"` li conosce solo il lettore, che però nel dubbio non li segna più)."""
    if "\\\n" not in comando and "\\\r\n" not in comando:
        return []
    lettore = _blocchi_della_shell(comando)
    senza = [_senza_commenti(testo, False) for testo in (lettore.con_i_comandi(), *lettore.spaiati)]
    return list(map(_righe_incollate_della_shell, (comando, *senza, lettore.con_i_comandi(False))))


def _dollaro_tradotto(comando):
    """G96 punto 5.1: `$'…'` e `$"…"` scritti come li legge la shell prima di usarli: `$'\\x67h'` diventa `'gh'`
    (le sequenze con la barra tradotte da `_ansi_c`), `$"gh"` diventa `"gh"`. Fra apici semplici, fra virgolette
    doppie e dopo una barra rovescia il `$` è solo testo: resta com'è; anche un apice che non si chiude."""
    pezzi, dentro, i = [], None, 0
    while i < len(comando):
        c = comando[i]
        if c == "\\" and dentro != "'":
            pezzi.append(comando[i:i + 2])
            i += 2
            continue
        if dentro is None and comando.startswith("$'", i):
            fine = re.match(r"(?:[^'\\]|\\.)*'", comando[i + 2:], re.S)
            if fine:
                testo = _ansi_c(comando[i + 2:i + 1 + fine.end()])
                pezzi.append("'" + testo.replace("'", "'\"'\"'") + "'")
                i += 2 + fine.end()
                continue
        if dentro is None and comando.startswith('$"', i):
            i += 1
            continue
        if dentro is None and c in "\"'":
            dentro = c
        elif c == dentro:
            dentro = None
        pezzi.append(c)
        i += 1
    return "".join(pezzi)


def _tradotti_senza_blocchi(comando):
    """G80b: `_dollaro_tradotto` senza i testi incorporati e i commenti, dove un apostrofo (`l'altro`) gli farebbe
    prendere per testo il comando che viene dopo. G80a: anche quando c'è solo il commento, tolto in due modi. Vuoto se
    il comando non ha testi con il dollaro davanti."""
    if "$'" not in comando and '$"' not in comando:
        return []
    prima, *altre = _letture_dei_blocchi(comando)
    if not altre or prima[1] != altre[-1][1]:  # se i testi sono gli stessi, la lettura di prima non dice niente di più
        altre.append(prima)
    puliti = [_senza_commenti(senza, True) for senza, _, _ in altre]
    lettore = _blocchi_della_shell(comando)
    if lettore.dubbio is not None:  # dopo il dubbio il lettore non segna più i commenti
        puliti += [_senza_commenti(senza, True, _PEZZO_COL_DOLLARO) for senza, _, _ in altre]
    return [_dollaro_tradotto(testo) for testo in (*puliti, lettore.con_i_comandi(False))]


def decidi(comando, ramo_corrente, ramo_di=None, dove=None):
    """`ramo_di(cartella)` dà il ramo di una cartella: serve per `cd x && git commit` e `git -C x`. `dove` dice da quale
    cartella parte il comando (G57c, vedi `_da_dove_parte`): senza, una qualunque che non è del lucchetto.
    G105: ogni lettura segue i passi del comando (vedi `_Passi`).
    G89: si giudica il comando com'è scritto e, se ha righe che continuano, anche con le righe incollate; è fermo se
    lo ferma una delle letture (tutte le regole: lettura pulita, virgolette, rete di sicurezza, testi dentro).
    G96 punto 5.1: e, se ha `$'…'` o `$"…"`, anche con quei testi scritti come li legge la shell.
    G80b, G80a: e, con quei testi, anche senza i testi incorporati e i commenti.
    G96a: se nessuna lettura lo ferma, si rilegge cercando git e gh anche più avanti della prima parola. Viene per
    ultima: può solo fermare un comando che prima passava, e non cambia il motivo di quelli già fermi.
    G80c: e poi si rilegge con tutti i valori che le variabili possono avere (vedi `_decidi_con_ogni_valore`).
    G96c: nelle ultime due letture, e alla fine nei testi che un altro programma rilegge, è fermo anche dare a git o
    gh un altro nome (vedi `_altro_nome`).
    G91c: e infine si guarda se un testo può diventare un comando dopo più passi (vedi `_giudica_le_strade`).
    G106: e si rilegge con i valori anche dentro i testi che un altro programma fa partire (vedi `_giudica_i_codici`).
    G80e: e si rilegge con il valore che danno le espansioni delle variabili (vedi `_con_le_espansioni`).
    Il giudizio è il primo fermo di `_giudizi`, che li dà tutti in quest'ordine."""
    return next(_giudizi(comando or "", ramo_corrente, ramo_di, dove), None)


def _giudizi(comando, ramo_corrente, ramo_di, dove):
    """K98c: tutti i fermi di `decidi`, uno dopo l'altro, nell'ordine delle sue letture; ognuno si calcola solo quando viene
    chiesto. `decidi` prende il primo. Chi cerca un motivo preciso (`_solo_senza_nomi`) va avanti: così un fermo che arriva
    prima non ne nasconde un altro."""
    try:
        yield from _un_giudizio_per_volta(comando, ramo_corrente, ramo_di, dove)
    except _TroppoLungo:
        yield ("blocca", MOTIVO_CHIARO)
    except RecursionError:  # G80f
        yield ("blocca", MOTIVO_INTRECCIATO)


def _un_giudizio_per_volta(comando, ramo_corrente, ramo_di, dove):
    """Le letture di `_giudizi`, nel loro ordine."""
    _GIUDICATI[0] = _CORPI_RILETTI[0] = _RILETTURE[0] = 0
    _PASSI.comincia(comando, dove)
    incollato = _righe_incollate(comando)
    testi = dict.fromkeys((comando, incollato, *_righe_da_incollare(comando)))
    letture = dict.fromkeys((*testi, *map(_dollaro_tradotto, testi),
                             *(letto for testo in testi for letto in _tradotti_senza_blocchi(testo))))
    letture = dict.fromkeys((*letture, *map(_scritto_per_esteso, letture)))  # K98c: prima, toglie quello che nasconde un valore
    letture = dict.fromkeys((*letture, *map(_con_i_valori_strani, letture)))  # G59
    yield from filter(None, (_decidi_una_lettura(lettura, ramo_corrente, ramo_di, dove) for lettura in letture))
    yield from filter(None, (_rete_con_le_lettere_tradotte(letture, ramo_corrente, ramo_di),))
    yield from filter(None, (_decidi(lettura, {**_stato_nuovo(lettura, ramo_corrente, ramo_di, dove), "piu_avanti": True,
                                               "visti": set()}, 0) for lettura in letture))
    strade = {lettura: _Strade(lettura) for lettura in letture}
    for lettura in letture:
        risultato = _decidi_con_ogni_valore(lettura, ramo_corrente, ramo_di, strade[lettura], dove)
        if risultato:
            yield _con_la_nota(risultato)
    yield from filter(None, (_altro_nome_nel_testo(lettura, ramo_corrente, ramo_di) for lettura in letture))
    yield from filter(None, (_giudica_le_strade(*coppia, ramo_corrente, ramo_di) for coppia in strade.items()))
    yield from filter(None, map(_con_la_nota, (_giudica_i_codici(*coppia, ramo_corrente, ramo_di) for coppia in strade.items())))  # G106
    separatori = _separatori(comando)  # G80e: dal testo com'è scritto: `-d ';'` nelle altre letture è già cambiato
    for espansioni in filter(None, (_con_le_espansioni(lettura, separatori) for lettura in letture)):
        for lettura in dict.fromkeys((*espansioni.testi, *espansioni.divisi, *espansioni.gemelli)):
            passi = _Strade(lettura)
            risultato = (("blocca", MOTIVO_CHIARO) if espansioni.da_cercare <= 0 or espansioni.troppi else
                         _decidi_con_ogni_valore(lettura, ramo_corrente, ramo_di, passi, dove, espansioni)
                         or _giudica_le_strade(lettura, passi, ramo_corrente, ramo_di)
                         or (_decidi_una_lettura(lettura, ramo_corrente, ramo_di, dove) if lettura not in espansioni.testi else None)
                         or _giudica_i_codici(lettura, passi, ramo_corrente, ramo_di))
            if risultato:
                yield _con_la_nota(risultato)
    yield from filter(None, (_PASSI.alla_fine(),))


def _con_la_nota(risultato):
    """Il giudizio di una lettura che mette i valori al posto delle variabili, con la frase che lo spiega."""
    return risultato and ("blocca", risultato[1].removesuffix(NOTA_DAVANTI).removesuffix(NOTA_VALORI) + NOTA_VALORI)


# K98c: `"$x"git`, `$1git`: tolte le virgolette non si vede più dove finisce il nome della variabile
_ATTACCATO_AL_NOME = re.compile(r"\$([A-Za-z_]\w*(?=[\"'\\]+g[\"'\\$`]*[ih{(])|\d(?=[\"'\\]*g[\"'\\$`]*[ih{(]))", re.I)
_CANALE_CON_NOME = re.compile(r"(?<![^\s;&|()])\{[A-Za-z_]\w*\}(?=[<>])")  # `{n}>f`: il canale di un rinvio, non una parola


def _scritto_per_esteso(testo):
    """K98c: lo stesso comando con le variabili attaccate al nome del programma fra graffe (`"${x}"git`, `${1}git`) e senza i nomi
    dati ai canali dei rinvii. Se sono troppe resta com'è: lo ferma `_rete_con_le_lettere_tradotte`."""
    if len(_ATTACCATO_AL_NOME.findall(testo)) > _TETTO_ATTACCATI:
        return testo
    return _CANALE_CON_NOME.sub("", _ATTACCATO_AL_NOME.sub(r"${\1}", testo))


# G59: una parola fatta solo di segni della shell o di cifre, scritta con le barre o fra virgolette (`\\)`, `";"`, `'1'`), o un
# numero staccato dal rinvio che lo segue (`-C 1 >f`): per la shell è una parola come le altre
_VALORE_STRANO = re.compile(r"""(?<![^\s;&|(])(?:\\+[();<>|&\d]|\\*'[();<>|&\n\d]*\\*'|\\*"[();<>|&\n\d]*\\*"|\d)+(?=[\s;&|<>)]|$)""")


# una parola che non può volere un valore da git o da gh: quelle di `find` (`-delete`, `-o`) e tutte quelle senza trattino
_SENZA_VALORE = re.compile(r"find\s(?:[^<>]*\s)?(?:-(?:\w\w+|[oa])|[^\s<>-][^\s<>]*)\s+", re.I)


def _segno_di_find(testo, inizio):
    """G59: il segno che comincia a `inizio` è una parentesi o un punto e virgola di `find`? Sì se `find` è poco prima, non c'è
    un rinvio in mezzo e la parola davanti non è un'opzione con un valore (`-C`, `--work-tree`). Il nome di git non conta: si
    può scrivere in troppi modi."""
    davanti = testo[max(testo.rfind("find", 0, inizio), inizio - 2000, 0):inizio]
    return _SENZA_VALORE.fullmatch(re.sub(r"[\"'\\]", "", davanti)) is not None


def _con_i_valori_strani(testo):
    """G59: il testo con `x` al posto di ogni parola fatta solo di segni o di cifre: le letture delle parole la prenderebbero per
    un segno vero, o per il numero di un rinvio, e perderebbero dove comincia il nome del comando."""
    def scrivi(trovato):
        parola = trovato.group()
        pulita = re.sub(r"[\"'\\]", "", parola)
        prima_di_un_rinvio = r"\s+&?[<>]" if pulita == parola else r"\s*&?[<>]"  # `2>f`: il numero attaccato è del rinvio
        if _segno_di_find(testo, trovato.start()):
            return parola
        cambia = not pulita.isdigit() or re.match(prima_di_un_rinvio, testo[trovato.end():trovato.end() + 99])
        return "x" if pulita and cambia else parola

    return _con_i_segni_misti(_VALORE_STRANO.sub(scrivi, testo))


def _con_i_segni_misti(testo):
    """G59: `"';"`, un segno con un apice vicino, se è il valore di un'opzione: `_con_i_segni_di_find` lo prenderebbe per il segno."""
    def scrivi(trovato):
        parola, inizio = trovato.group(), trovato.start()
        intorno = testo[max(inizio - 1, 0):inizio] + testo[trovato.end():trovato.end() + 1]
        un_segno = not intorno.strip() and re.sub(r"[\"'\\]", "", parola) in _SEGNI_DI_FIND
        return "x" if un_segno and not _segno_di_find(testo, inizio) else parola

    return _PAROLA_CON_APICI.sub(scrivi, testo) if "find" in testo else testo


def _stato_nuovo(comando, ramo, ramo_di, dove=None):
    """Lo stato con cui comincia la lettura pulita di un comando.
    K71: l'asterisco di un invio è libero solo nel caso stretto (una riga, nessun `#`, parola tutta fra apici)."""
    _PASSI.da_capo()
    return {"variabili": {}, "annidati": [], "corpi": [], "prima": [], "ramo": ramo, "ramo_di": ramo_di,
            "dove": dove or {"git": False, "ganci": False, "qui": ""}, "stella_nuda": not _stella_libera(comando), "rilette": [0],
            "rimandati": {}, "cd_a_modo_suo": _cd_a_modo_suo(comando or ""),
            "cartelle_vuote": _LA_FA_VUOTA.search(re.sub(r"[\"'\\]", "", comando or "")) is not None,
            "cartelle_nuove": _cartelle_nuove(comando or ""), "cartelle_tolte": _cartelle_tolte(comando or ""), "forse_non_scritte": _forse_non_scritte(comando or ""),
            "fine_incerta": _FINE_INCERTA.search(comando or "") is not None}


def _decidi_una_lettura(comando, ramo_corrente, ramo_di, dove=None):
    libera = _stella_libera(comando)
    for senza_blocchi in _senza_testi_incorporati(comando):
        risultato = _decidi_pezzo_per_pezzo(senza_blocchi, ramo_corrente, ramo_di)
        if risultato:
            return risultato
    if _chiede_la_chiave(comando or ""):
        return ("blocca", MOTIVO_CHIAVE)
    return (_decidi(comando or "", _stato_nuovo(comando, ramo_corrente, ramo_di, dove), 0) or _virgolette(comando or "")
            or _rete_di_sicurezza(comando or "", ramo_corrente, ramo_di)
            or (None if libera else _invio_da_allargare(comando)))


def _decidi_pezzo_per_pezzo(senza_blocchi, ramo, ramo_di):
    """La lettura più semplice: il comando tagliato a ogni `;`, `&&`, `|` e a capo, ogni pezzo da solo."""
    dentro_git = False
    _PASSI.da_capo()
    for pezzo in re.split(r"&&|\|\||;|\||\n", senza_blocchi):
        try:
            parole = shlex.split(pezzo)
        except ValueError:
            parole = pezzo.split()
        if _scrive_config(_senza_messaggio(pezzo, parole), dentro_git):
            return ("blocca", MOTIVO_TUTTI)
        if len(parole) == 2 and parole[0] == "cd":
            dentro_git = _entra_in_git(parole[1])
            if ramo_di:
                ramo = ramo_di(parole[1])
        risultato = _segmento(parole, ramo, ramo_di)
        if risultato:
            return risultato
    return None


def _virgolette(comando):
    """G85: sul testo grezzo, prima che le virgolette spariscano, una variabile che la shell spezza in più parole
    davanti al nome del comando di git o gh. Dopo la lettura pulita, che quando ferma dà un motivo più preciso."""
    senza_blocchi = _senza_testi_incorporati(comando)
    if any(_nomi_possibili(_parole_grezze(testo)) is None for testo in senza_blocchi):  # G80d
        return ("blocca", MOTIVO_CHIARO)
    if _spezza_a_richiesta(comando) or any(map(_variabile_spezzata, senza_blocchi)):
        return ("blocca", MOTIVO_VIRGOLETTE)
    if any(map(_nome_da_un_testo, senza_blocchi)):  # rilettura del 21/12
        return ("blocca", MOTIVO_NOME_DA_TESTO)
    return None


def _invio_da_allargare(comando, dentro=False):
    """Giudizio bis della PR 979: fuori dal caso stretto di `_stella_libera` (più righe, un `#`, apici a metà),
    ogni `git push` scritto nel comando, ovunque stia, è fermo se ha un pezzo che la shell allarga o cambia (`*`,
    `?`, `[`, `{`, `$`, apici inversi). Serve quando la lettura pulita non vede l'invio: un apostrofo in un commento
    la inganna (la shell salta il commento, la lettura no) e l'invio sparisce dentro un finto testo fra apici.
    G81: con `dentro` (la rete di sicurezza) si guarda anche un `git push` dentro un pezzo già trovato."""
    testo = re.sub(r"[()]", " ", comando or "")
    pezzi = _pezzi_git(testo) if dentro else [pezzo.group(0) for pezzo in _RETE_GIT.finditer(testo)]
    for pezzo in pezzi:
        parole = _senza_virgolette(pezzo).split()
        if os.path.basename(parole[0]) != "git":
            continue
        _, inizio = _opzioni_e_resto(parole[1:], _GIT_CON_VALORE)
        resto = parole[1 + inizio:]
        if resto and resto[0].lower() in _SOTTO_INVIO and any(_DINAMICO.search(p) for p in resto[1:]):
            return ("blocca", MOTIVO_CHIARO)
    return None


def _senza_virgolette(comando):
    """Toglie virgolette e `\\` come fa la shell (`"git"`, `g''it`, `gi\\t` → `git`); gli spazi tra virgolette
    diventano `_`, così `-C "a b"` resta una parola sola."""
    fuori, dentro = [], None
    for c in comando:
        if dentro is None and c in "\"'":
            dentro = c
        elif c == dentro:
            dentro = None
        elif dentro is None and c == "\\":
            continue
        else:
            fuori.append("_" if dentro is not None and c.isspace() else c)
    return "".join(fuori)


def _ricomposto_nel_testo(pulito):
    """G82, per la rete di sicurezza: nel testo (virgolette tolte) c'è un nome di programma, o un sottocomando di git,
    scritto a pezzi che la shell ricompone (`{git,push} …`, `git {push,} …`), ovunque stia (dentro un codice in riga,
    un file scritto e poi eseguito, `watch`, …)."""
    if any(_nome_ricomposto(p) for p in re.split(r"[\s;|&()<>`$=]+", pulito)):
        return True
    for parole in (pezzo.split() for pezzo in _pezzi_git(pulito)):
        if parole[0] == "gh" and _sotto_gh_ricomposto(parole[1:]):  # G82 bis
            return True
        if parole[0] != "git":
            continue
        opzioni, inizio = _opzioni_e_resto(parole[1:], _GIT_CON_VALORE)
        valori = [p for p in parole[1:inizio + 1] if p not in opzioni]
        if (any(_opzione_ricomposta(p, False) for p in opzioni) or any(_opzione_ricomposta(p, True) for p in valori)
                or (inizio + 1 < len(parole) and _sotto_ricomposto(parole[inizio + 1]))):  # G82 bis: anche $ e `
            return True
    return False


def _si_apre_fuori(parola):
    """G91: nella parola c'è un pezzo che apre la shell che la legge: una variabile (`$X`, `${X}`, `$1`), un comando
    fra parentesi (`$(…)`, anche il `$` rimasto solo quando le parentesi staccano la parola) o fra apici rovesciati,
    fuori dagli apici semplici e senza la barra davanti. `$'…'` e `$"…"` sono solo testo."""
    dentro, i = None, 0
    while i < len(parola):
        c = parola[i]
        if c == "\\" and dentro != "'":
            i += 2
            continue
        if dentro != "'" and (c == "`" or (c == "$" and parola[i + 1:i + 2] not in ("'", '"'))):
            return True
        if dentro is None and c in "\"'":
            dentro = c
        elif c == dentro:
            dentro = None
        i += 1
    return False


def _esegue_le_parole(parole, i):
    """G91: `parole[i]` è un esecutore che rilegge come comando il testo che riceve (una shell, `eval`, `watch`, un
    interprete, `xargs`, …), o un git che fa partire un altro comando (`rebase --exec`, `-c core.pager=…`, …):
    ritorna le parole che riceve, fino alla fine del comando; altrimenti una lista vuota."""
    fine = next((j for j in range(i + 1, len(parole)) if parole[j] in _FINE_COMANDO), len(parole))
    argomenti, nome = parole[i + 1:fine], os.path.basename(_senza_virgolette(parole[i])).lower()
    if _e_esecutore(nome) or (nome == "git" and _testi_di_git([_senza_virgolette(a) for a in argomenti])):
        return argomenti
    return []


def _valore_riletto(comando):
    """G91: un esecutore riceve un testo che nomina git o gh e, dentro quel testo, un pezzo che apre la shell di
    FUORI (vedi `_si_apre_fuori`): il valore finisce nel testo prima che l'esecutore lo rilegga, e lì può chiudere
    un apice, mettere un `;` e scrivere un comando intero. Non conta dove sta (prima o dopo il sottocomando, fra
    apici semplici di dentro): conta che il valore viene riletto. Resta libero il pezzo aperto dalla shell di DENTRO
    (`bash -c 'git -C "$X" status'`). Si guarda il comando e ogni testo riletto, un giro di virgolette alla volta."""
    for testo in (comando, *(_tutti_i_riletti(comando) or ())):
        parole = _parole_grezze(testo)
        for i in range(len(parole)):
            argomenti = _esegue_le_parole(parole, i)
            if (argomenti and _GIT_O_GH.search(re.sub(r"[\"'\\]", "", " ".join(argomenti)))
                    and any(map(_si_apre_fuori, argomenti))):
                return True
    return False


def _codice_dall_ingresso(argomenti):
    """G91b: un interprete (`python3`, `perl`, `node`, …) legge il suo codice dall'ingresso (la barra `|`): niente
    codice in riga (`-c`, `-e`), niente modulo (`-m`) e nessun file da eseguire (una parola con `/` o un'estensione).
    Nel dubbio sì."""
    for parola in argomenti:
        if _OPZIONE_CODICE.fullmatch(parola) or parola.startswith(("--eval=", "--print=")) or parola == "-m":
            return False
        if not parola.startswith("-") and ("/" in parola or re.search(r"\.\w+$", parola)):
            return False
    return True


def _legge_i_comandi_dall_ingresso(parole, i):
    """G91b: il programma `parole[i]` esegue come comandi il testo che riceve dalla barra `|`: una shell senza `-c`
    (o con un `-c` che a sua volta esegue un testo), `source` e `.`, un interprete senza codice in riga, `xargs` che
    fa partire un programma che rilegge un testo (`xargs -I{} sh -c '{}'`)."""
    fine = next((j for j in range(i + 1, len(parole)) if parole[j] in _FINE_COMANDO), len(parole))
    nome = os.path.basename(_senza_virgolette(parole[i])).lower()
    argomenti = [_senza_virgolette(a) for a in parole[i + 1:fine]]
    if nome == "xargs":
        return _ha_esecutore(" ".join(argomenti))
    if _INTERPRETE.fullmatch(nome):
        return _codice_dall_ingresso(argomenti)
    return _esegue_l_ingresso(nome, argomenti)


# Riparo della PR 1015 (B2): i programmi che a destra della barra si limitano a leggere il testo (filtri): una parola
# dopo di loro che si chiama come una shell è un argomento (`| grep bash`), non una shell che parte
_FILTRI = {"grep", "egrep", "fgrep", "rg", "head", "tail", "cat", "sort", "uniq", "wc", "cut", "tr", "less", "more",
           "jq", "column", "nl", "fold", "rev", "diff", "cmp", "comm", "paste", "tee", "base64", "od", "hexdump",
           "md5", "md5sum", "shasum", "sha256sum"}
# Riparo della PR 1015 (B1): un rinvio con `&` (`2>&1`, `>&2`, `<&3`, `&>f`, `&>>f`) non finisce il comando
_RINVIO_E = re.compile(r"[<>]&(?:\d+-?|-)?|&>>?")


def _senza_rinvii_e(testo):
    """Riparo della PR 1015 (B1): il testo senza i rinvii con `&`, che le parole leggerebbero come la fine di un
    comando (`echo … 2>&1 | bash`: a sinistra della barra resterebbe solo `1`). Nel dubbio si tolgono anche dentro
    le virgolette: si guarda di più, mai di meno."""
    testo = testo or ""
    pezzi, fine = [], 0
    for trovato in _RINVIO_E.finditer(testo):
        inizio = trovato.start()
        if testo[inizio] != "&":  # `2>&1`: le cifre attaccate davanti fanno parte del rinvio
            while inizio > fine and testo[inizio - 1].isdecimal():
                inizio -= 1
        pezzi.append(testo[fine:inizio] + " ")
        fine = trovato.end()
    return "".join(pezzi) + testo[fine:]


def _lettori(parole):
    """Riparo della PR 1015 (B2): gli indici delle parole che possono essere un programma che legge comandi
    dall'ingresso: ogni parola al posto del programma e, nel dubbio, ogni parola che si chiama come una shell, come
    `source` o come un interprete, in un comando che non comincia con un filtro (`| nohup -- bash`, `| env -i sh`,
    `| busybox sh`, `| stdbuf -o0 sh`): non serve sapere quali opzioni prendono un valore."""
    programmi = set(_al_posto_del_programma(parole))
    primo = None
    for i, parola in enumerate(parole):
        if parola in _FINE_COMANDO:
            primo = None
            continue
        nome = os.path.basename(_senza_virgolette(parola)).lower()
        if i in programmi:
            primo = nome if primo is None else primo
            yield i
        elif primo not in _FILTRI and (_e_shell(nome) or nome == "source" or _INTERPRETE.fullmatch(nome)):
            yield i


def _dalla_barra(parole, i):
    """G91b: `parole[i]` (al posto del programma) sta subito dopo una barra `|` (o `|&`), con al massimo le parole
    che fanno partire il programma in mezzo (`| command bash`, `| env bash`): ritorna le parole del comando di
    sinistra, fino al `;`, `&`, `||` o a capo prima; altrimenti una lista vuota."""
    j = next((k for k in range(i - 1, -1, -1) if parole[k] in _FINE_COMANDO), -1)
    if j > 0 and parole[j] == "&" and parole[j - 1] == "|":
        j -= 1  # `|&`: la barra che manda anche gli errori
    if j < 0 or parole[j] != "|" or (j > 0 and parole[j - 1] == "|") or parole[j + 1:j + 2] == ["|"]:
        return []
    inizio = next((k for k in range(j - 1, -1, -1)
                   if parole[k] in ";&\n" or (parole[k] == "|" and k > 0 and parole[k - 1] == "|")), -1)
    return parole[inizio + 1:j]


def _valore_riletto_per_strada(comando):
    """G91b: la regola di `_valore_riletto` anche quando il testo arriva alla shell da un'altra strada: dalla barra
    (`echo "git -C '$X' status" | bash`, `| sh -`, `| bash -s`, `printf … | zsh`), dal punto (`. <(echo …)`, come
    `source`, già fermo) e da un blocco `<<EOF` senza apici dato a un programma che rilegge un testo (`bash <<EOF`):
    lì la shell di fuori apre `$X` anche fra apici semplici. Si guarda il comando e ogni testo riletto."""
    for testo in (comando, *(_tutti_i_riletti(comando) or ())):
        parole = _parole_grezze(_senza_rinvii_e(testo))
        for i in _lettori(parole):
            argomenti = []
            if _senza_virgolette(parole[i]) == ".":
                fine = next((j for j in range(i + 1, len(parole)) if parole[j] in _FINE_COMANDO), len(parole))
                argomenti = parole[i + 1:fine]
            if _legge_i_comandi_dall_ingresso(parole, i):  # anche `| . /dev/stdin`
                argomenti = argomenti + _dalla_barra(parole, i)
            if (argomenti and _GIT_O_GH.search(re.sub(r"[\"'\\]", "", " ".join(argomenti)))
                    and any(map(_si_apre_fuori, argomenti))):
                return True
    return _blocco_riletto(comando)


_ASSEGNA_VALORE = re.compile(r"([A-Za-z_]\w*)\+?=(.+)", re.S)


def _valore_riletto_da_variabile(comando):
    """Riparo della PR 1015 (B4): il testo con git o gh e un valore aperto dalla shell di fuori passa prima da una
    variabile (`T="git -C '$X' status"; eval "$T"`, `bash -c "$T"`, `bash <<< "$T"`, `echo "$T" | bash`): ogni
    `$T` dopo si legge come se portasse con sé git e un valore aperto, e si rifà la regola di G91 e di G91b."""
    for testo in (comando, *(_tutti_i_riletti(comando) or ())):
        nomi = [m.group(1) for m in map(_ASSEGNA_VALORE.fullmatch, _parole_grezze(testo))
                if m and _GIT_O_GH.search(re.sub(r"[\"'\\]", "", m.group(2))) and _si_apre_fuori(m.group(2))]
        if not nomi:
            continue
        nomi = "|".join(map(re.escape, dict.fromkeys(nomi)))
        segnato = re.sub(r"\$(?:\{(?:%s)\}|(?:%s)(?!\w))" % (nomi, nomi), lambda m: m.group(0) + " git", testo)
        if segnato != testo and (_valore_riletto(segnato) or _valore_riletto_per_strada(segnato)):
            return True
    return False


_BLOCCO = re.compile(r"(?<!<)<<(?!<)-?\s*([^\s;&|<>()]+)")


def _blocchi_letti(comando):
    """I testi incorporati di un comando, come terne (riga del comando, parola di fine com'è scritta, testo): quelli
    che si trovano cercando `<<nome` riga per riga e, per G80b, quelli letti come li legge la shell (un `<<` finto non
    nasconde quello vero che viene dopo)."""
    comando = comando or ""
    righe, i, trovati = comando.split("\n"), 0, []
    while i < len(righe):
        riga, i = righe[i], i + 1
        for trovato in _BLOCCO.finditer(riga):
            fine, corpo = re.sub(r"[\"'\\]", "", trovato.group(1)), []
            while i < len(righe) and righe[i].lstrip("\t") != fine:
                corpo.append(righe[i])
                i += 1
            i += 1
            trovati.append((riga, trovato.group(1), "\n".join(corpo)))
    return list(dict.fromkeys(trovati + (_blocchi_della_shell(comando).blocchi if "<<" in comando else [])))


def _blocco_riletto(comando):
    """G91b: un blocco `<<EOF … EOF` con la parola di fine senza apici (la shell di fuori apre `$X`, `$(…)` e gli
    apici inversi del blocco, anche fra apici semplici), che nomina git o gh, nella riga di un programma che rilegge
    un testo come comando (una shell, `source`, `.`, un interprete, `eval`, …)."""
    return any(not re.search(r"[\"'\\]", parola) and _GIT_O_GH.search(re.sub(r"[\"'\\]", "", testo))
               and re.search(r"(?<!\\)[$`]", testo) and _riga_che_rilegge(riga)
               for riga, parola, testo in _blocchi_letti(comando))


def _riga_che_rilegge(riga):
    """G91b: nella riga c'è un programma che esegue come comandi il testo che riceve (una shell senza `-c`, `source`,
    `.`, un interprete senza codice in riga, `bash x.sh` dopo `cat <<EOF > x.sh`). Non conta `sh -c 'cat > f'`."""
    parole = _parole_grezze(_senza_rinvii_e(riga))
    return any(_senza_virgolette(parole[i]) == "." or _legge_i_comandi_dall_ingresso(parole, i)
               for i in _lettori(parole))


def _punto_al_posto_del_programma(comando):
    """G91b: il punto al posto del programma (`. <(…)`, `. file`, anche `'.'`) legge un testo come comandi, come
    `source`. Si guardano le parole vere del comando, senza i blocchi `<<EOF` (un punto nel testo non conta)."""
    return any(_senza_virgolette(parole[i]) == "." for parole in map(_parole_grezze, _senza_testi_incorporati(comando))
               for i in _al_posto_del_programma(parole))


def _testi_comandi(comando):
    """G96b: il comando senza i blocchi `<<EOF`, più i blocchi che una riga dà a una shell che li rilegge come
    comandi (`zsh <<'EOF'`, `. /dev/stdin <<EOF`): un blocco che va solo in un file (`cat > f <<'EOF'`) o a python
    (`python3 - <<'EOF'`, dove gli alias della shell non valgono) è testo, non comandi della shell."""
    dati_alla_shell = [testo for riga, _, testo in _blocchi_letti(comando) if _riga_alla_shell(riga)]
    return _senza_testi_incorporati(comando) + dati_alla_shell


def _riga_alla_shell(riga):
    """G96b: nella riga c'è una shell (o `source`, `.`) che esegue come comandi il testo che riceve."""
    parole = _parole_grezze(_senza_rinvii_e(riga))
    for i in _lettori(parole):
        nome = os.path.basename(_senza_virgolette(parole[i])).lower()
        fine = next((j for j in range(i + 1, len(parole)) if parole[j] in _FINE_COMANDO), len(parole))
        if _esegue_l_ingresso(nome, [_senza_virgolette(a) for a in parole[i + 1:fine]]):
            return True
    return False
# G96b: un nome corto della shell: `alias nome=valore` (anche `builtin alias`, `\alias`), o i suoi elenchi
# (`BASH_ALIASES[g]=git` di bash, `aliases[g]=git` di zsh, anche con `printf -v`, `read -A`, `set -A`, …)
_PAROLA_ALIAS = re.compile(r"(?<![\w.-])alias(?![\w.-])")
_ELENCO_ALIAS = re.compile(r"(?<![\w${./-])(?:BASH_ALIASES|galiases|saliases|aliases)(?![\w.-])")
_DUBBIO_NEL_VALORE = re.compile(r"[$`{}*?\[]")
_OPZIONI_ALIAS = {"-g", "-s", "-r", "-L", "-m", "+g", "+s", "+r", "--", "-p"}  # le opzioni di alias in bash e zsh
# un programma con dentro un testo aperto dalla shell (`$A`, `${A}`, `${A}ias`, `al$A`, `$A$B`, `` ` ``): può essere
# alias (riparo della PR 1015, A1: anche a pezzi; le parentesi di `$(…)` sono già tolte: resta `$`)
_PROGRAMMA_DA_UN_TESTO = re.compile(r"[$`]")


def _nomi_corti(testo):
    """G96b: i nomi corti che il testo crea: ritorna la lista dei loro valori (il testo dopo il primo `=`, fino alla
    fine del comando); per gli elenchi (`aliases[g]=…`) e per un programma che arriva da un testo seguito da
    `nome=valore` (`$A g=git`: può essere `alias`) il valore è vuoto: conta solo con un programma che rilegge."""
    pulito = re.sub(r"[\"'\\]", "", testo or "")
    valori = [""] if _ELENCO_ALIAS.search(pulito) else []
    for pezzo in re.split(r"[;&|\n]", pulito):
        parole = [p for p in re.split(r"[\s()`{}<>]+", pezzo) if p]
        dopo_alias = next((k + 1 for k, p in enumerate(parole) if _PAROLA_ALIAS.fullmatch(p)), None)
        if dopo_alias is None:  # A1: qui le graffe restano nella parola (`${A}ias` è un programma solo)
            resto, _ = _senza_davanti([p for p in re.split(r"[\s()<>]+", pezzo) if p], {"variabili": {}})
            if resto and _PROGRAMMA_DA_UN_TESTO.search(resto[0]):
                k = next((k for k in range(1, len(resto)) if resto[k] not in _OPZIONI_ALIAS), len(resto))
                if k < len(resto) and re.match(r"[\w.+-]+=.", resto[k]):  # come `alias -g nome=valore`
                    valori.append("")
            continue
        for k in range(dopo_alias, len(parole)):
            if "=" in parole[k] and not parole[k].startswith("-"):
                valori.append(" ".join([parole[k].split("=", 1)[1], *parole[k + 1:]]))
                break
    return valori


def _nome_corto(comando):
    """G96b: un nome corto della shell (alias) non vale nella shell delle sessioni, che legge il comando tutto
    insieme, ma vale in un testo letto dopo: `eval '…'`, `bash -c` con `expand_aliases` (o `-i`), `source` e `.` in
    zsh, `aliases[g]=…` di zsh. Fermo: un nome corto con un valore che nomina git o gh (o un valore che non si sa
    leggere: `$G`, apici inversi, graffe), ovunque nel comando e nei testi riletti; e un nome corto qualsiasi insieme
    a un programma che rilegge un testo come comando, al punto o a `expand_aliases`. Un blocco `<<EOF` conta solo se
    lo riceve un programma che lo rilegge come comandi (vedi `_testi_comandi`)."""
    testi = [r for t in _testi_comandi(comando) for r in (t, *(_tutti_i_riletti(t) or ()))]
    valori = [v for testo in testi for t in (testo, _dollaro_tradotto(testo)) for v in _nomi_corti(t)]
    if not valori:
        return False
    if any(_GIT_O_GH.search(v) or _DUBBIO_NEL_VALORE.search(v) for v in valori):
        return True
    pulito = re.sub(r"[\"'\\]", "", comando)
    return bool(_ha_esecutore(pulito) or _punto_al_posto_del_programma(comando) or "expand_aliases" in pulito.lower())


def _sotto_da_un_testo_riletto(comando):
    """Rilettura del 21/12: `_sotto_da_un_testo` nel testo che un esecutore riceve, con un giro di virgolette tolto:
    ogni argomento da solo (`bash -c '$G $X'`); tutti insieme per chi li rimette insieme (`eval '$G' '$X'`); per un
    interprete, i testi del suo codice che possono diventare comandi (`python3 -c "os.system('$G $X')"`). Si guarda il
    comando e ogni testo riletto, come in `_valore_riletto`."""
    for testo in (comando, *(_tutti_i_riletti(comando) or ())):
        parole = _parole_grezze(testo)
        for i in range(len(parole)):
            argomenti = _un_giro_di_virgolette(" ".join(_esegue_le_parole(parole, i)))
            nome = os.path.basename(_senza_virgolette(parole[i])).lower()
            if _INTERPRETE.fullmatch(nome):
                argomenti = [r for a in argomenti for r in (_tutti_i_riletti(a) or [a])]
            elif nome in _RILEGGONO:
                argomenti.append(" ".join((nome, *argomenti)))  # `watch -n 1 '$G' '$X'`: le sue opzioni si saltano
            if any(map(_nome_da_un_testo, argomenti)):
                return True
    return False


# G59: quante lettere si leggono dopo un git scritto dentro un codice, per trovare il nome del comando
_FINESTRA_NEL_CODICE = 1000
# git o gh dentro un codice, con le sue virgolette ancora al loro posto: `git`, `g''it`, `g"$(true)"it`, `g${x}it`
_IN_MEZZO_AL_NOME = r"(?:[\"'\\]|\$\([^()]*\)|`[^`]*`|" + _PEZZO_CHE_SI_APRE % "?" + "){0,20}"  # non senza fine: resta veloce
_NOME_NEL_CODICE = re.compile(rf"(?<![\w.-])g{_IN_MEZZO_AL_NOME}(?:i{_IN_MEZZO_AL_NOME}t|(?P<gh>h)){_IN_MEZZO_AL_NOME}(?![\w.-])", re.I)
_SEGNI_NEL_COMANDO = re.compile(r"[^;&|\n]*?(?:[\"'\\<>$`]|&>)")  # K98c: `&>f` è un rinvio, non la fine del comando
_CHIUDE_IL_NOME = re.compile(r"[\"')\\]*(?=[\s<>])")


def _fermo_nel_codice(testo, ramo, ramo_di):
    """G59: ogni git e gh dentro un testo che un altro linguaggio può lanciare (`os.system("git -C …")`), letto da lì in avanti
    con le parole divise come fa la shell: il motivo per cui sarebbe fermo scritto da solo, o None."""
    for trovato in _NOME_NEL_CODICE.finditer(testo):
        # quello che chiude il nome: `"git" -C`, `$(echo git) -C`; in `print("git", x)` non comincia un comando
        chiuso = _CHIUDE_IL_NOME.match(testo, trovato.end())
        dopo = testo[chiuso.end():][:_FINESTRA_NEL_CODICE + 1] if chiuso else ""
        # senza segni le parole divise a ogni spazio le ha già lette chi chiama, se il nome è scritto intero (K98c)
        if _SEGNI_NEL_COMANDO.match(dopo) or trovato.group().lower() not in _SORVEGLIATI:
            motivi = (_motivo_nel_codice(trovato, parole, len(dopo) > _FINESTRA_NEL_CODICE, ramo, ramo_di)
                      for parole in _prime_parole(dopo))
            motivo = next(filter(None, motivi), None)
            if motivo:
                return motivo
    return None


def _giudica_nel_codice(testi, ramo, ramo_di):
    """G59: `_fermo_nel_codice` su più testi: ("blocca", motivo) per il primo fermo, o None."""
    motivo = next(filter(None, (_fermo_nel_codice(testo, ramo, ramo_di) for testo in testi)), None)
    return ("blocca", motivo) if motivo else None


def _motivo_nel_codice(trovato, parole, lungo, ramo, ramo_di):
    """G59: il giudizio su un solo git o gh trovato in un codice. Se il testo è troppo `lungo` e il nome del comando non è ancora
    arrivato, nel dubbio è fermo."""
    programma = "gh" if trovato["gh"] else "git"
    if (lungo and not _nomi_del_sottocomando([programma, *parole])) or _nome_del_comando_ignoto(programma, parole):
        return MOTIVO_GIT_SENZA_NOME
    motivo = _giudica_git(parole, False) if programma == "git" else None
    vietato = _segmento([programma, *parole], ramo, ramo_di)
    if motivo or not vietato or vietato[1] == MOTIVO_GIT_SENZA_NOME:  # `f"git {azione}"`: la graffa è del codice, non della shell
        return motivo
    return MOTIVO_RETE


@lru_cache(maxsize=256)
def _prime_parole(testo):
    """G59: le parole fino alla fine del comando semplice. In un codice una barra davanti a un'altra barra o a un apice è del
    codice, non della shell: si legge com'è scritto, senza quelle barre, e con una barra sola al posto di tante. Ogni volta
    anche con `$'…'` come lo legge la shell."""
    scritti = (testo, re.sub(r"\\([\\\"'`$])", r"\1", testo), re.sub(r"\\+", r"\\", testo))
    lette = []
    for scritto in dict.fromkeys(letto for s in scritti for letto in (s, _dollaro_tradotto(s))):
        pulito = _annidati(scritto)[0]
        try:
            lette.append(_segmenti(pulito)[0]["parole"])
        except ValueError:  # l'apice che chiude il testo di fuori
            lette.append(_segmenti(_fino_all_apice_aperto(pulito))[0]["parole"])
    return lette


def _vietati_nel_testo(testi, ramo, ramo_di):
    """I motivi per cui è fermo ogni `git` e `gh` scritto nei testi, letto da solo fino alla fine del suo comando."""
    puliti = dict.fromkeys(re.sub(r"[\"'\\]", "", t) for testo in testi for t in (testo, _dollaro_tradotto(testo)))
    pezzi = (pezzo for testo in puliti for pezzo in _pezzi_git(re.sub(r"[(){}`$]", " ", testo)))
    return [motivo for _, motivo in filter(None, (_segmento(pezzo.split(), ramo, ramo_di) for pezzo in pezzi))]


def _rete_di_sicurezza(comando, ramo, ramo_di, certo=False):
    """Secondo controllo della PR 964, per tutta la famiglia «un testo che diventa comando». Se nel comando c'è un
    programma che esegue un testo (una shell, `eval`, `xargs`, un interprete, `/dev/stdin`), ogni pezzo che comincia
    con `git` o `gh`, ovunque stia (tra virgolette, dentro un codice in riga, in un `<<EOF`), si giudica come se fosse
    scritto da solo. Così non serve sapere per quale strada il testo diventa comando: basta che lo possa diventare."""
    pulito = re.sub(r"[\"'\\]", "", comando)
    if _SPEGNE_LUCCHETTO.search(pulito) and _TESTO_IN_COMANDO.search(pulito):
        return ("blocca", MOTIVO_LUCCHETTO_TESTO)  # il lucchetto e un testo che può diventare comando (`|`, `.`, `$x`)
    if _GIT_SENZA_NOME.search(comando) or _GIT_SENZA_NOME.search(_senza_virgolette(comando)):
        return ("blocca", MOTIVO_GIT_SENZA_NOME)
    if _nome_corto(comando):  # G96b: un alias che vale dentro un testo riletto
        return ("blocca", MOTIVO_NOME_CORTO)
    # G91b: il punto è come `source`; G91c: `certo` se si sa già che un testo può partire
    if not certo and not _ha_esecutore(pulito) and not _punto_al_posto_del_programma(comando):
        return None
    if _ricomposto_nel_testo(pulito):  # G82: prima di togliere le graffe, che dopo non si vedono più
        return ("blocca", MOTIVO_CHIARO)
    if _variabile_spezzata(comando, tutte=True):  # G85: ogni git e gh, anche dentro un testo che diventa comando
        return ("blocca", MOTIVO_VIRGOLETTE)
    if _valore_riletto(comando):  # G91: un valore della shell di fuori dentro un testo riletto
        return ("blocca", MOTIVO_RILETTO)
    if _valore_riletto_per_strada(comando):  # G91b: lo stesso, con il testo che arriva da `|`, `.` o `<<EOF`
        return ("blocca", MOTIVO_RILETTO_STRADA)
    if _valore_riletto_da_variabile(comando):  # riparo della PR 1015 (B4): lo stesso, passando da una variabile
        return ("blocca", MOTIVO_RILETTO)
    # rilettura del 21/12: il sottocomando che si apre dopo un nome che arriva da un testo, anche nel testo che un
    # esecutore rilegge
    if _sotto_da_un_testo_riletto(comando):
        return ("blocca", MOTIVO_NOME_DA_TESTO)
    # G85 punti 8 e 9: il nome del comando che arriva da un testo, anche dentro un testo riletto dal programma di
    # dentro (`bash -c '"git" -C <(…) …'`): fuori, le virgolette di fuori lo nascondono
    if any(_GIT_SENZA_NOME.search(testo) or _GIT_SENZA_NOME.search(_senza_virgolette(testo))
           for testo in _tutti_i_riletti(comando) or ()):
        return ("blocca", MOTIVO_GIT_SENZA_NOME)
    # G81: ogni `git` e `gh`, anche dentro un pezzo già trovato (`git rebase -x 'git push …'`): si giudica da solo.
    # G96 punto 5.1: anche nei testi riletti, con `$'…'` e `$"…"` scritti come li legge la shell di dentro
    # (`bash -c '$'"'"'\x67h'"'"' pr merge 5'`)
    testi = [comando, *(_tutti_i_riletti(comando) or ())]
    vietati = _vietati_nel_testo([*testi, *_distesi(testi)], ramo, ramo_di)
    # G81, nota 1 del giudizio della 988: un invio in un ramo principale lo dice anche nell'avviso
    nel_ramo = MOTIVO_MAIN in vietati
    # G80: con un esecutore, un invio con un pezzo che la shell allarga (`{`, `$`, apici rovesciati, `*`, …) è
    # sempre fermo. Va guardato qui, PRIMA di togliere `{}`, `$`, apici rovesciati e parentesi: dopo non si vedono
    # più, e `ai/x{:main,}` letto da una shell diventa due invii, uno dei quali va in main
    if _invio_da_allargare(pulito, dentro=True):
        return ("blocca", MOTIVO_RETE_MAIN if nel_ramo else MOTIVO_CHIARO)
    if vietati or _gh_nel_testo(testi):
        return ("blocca", MOTIVO_RETE_MAIN if nel_ramo else MOTIVO_RETE)
    return _giudica_nel_codice(testi, ramo, ramo_di)  # G59


# K99a: in un codice, il pezzo dell'indirizzo che arriva da una variabile: `repos/{r}`, `repos/%s`, `'repos/' + r + ' -f …'`
_PEZZO_DEL_CODICE = re.compile(r"\{[^{}\s]*\}|%[sd]|(?<=repos/)(?:\s*\+\s*[\w.\[\]]+(?:\s*\+)?)?(?=\s|$)")
_PROGETTO_DEL_CODICE = re.compile(r"(?<=repos/)(?:\{[^{}\s]*\}|%s|(?:\s*\+\s*[\w.\[\]]+(?:\s*\+)?)?(?=\s|$))")
_INIZIO_DEL_CODICE = re.compile(r"(?<=\s)(?:\{[^{}\s]*\}|%s)(?=/)")  # `{indirizzo}/collaborators/x`
_LETTERA_DAVANTI = re.compile(r"(?<![^\s(\[{,=+:])[fFrRbB]{1,2}(?=[\"'])")  # in Python: `f"gh api repos/{r}"`; non la `f` di `'-f'`
_FRA_DUE_PAROLE = re.compile(r"[\"']\s*,\s*[\[(]?\s*[\"']")  # `['gh', 'repo', 'edit']`: un comando scritto come elenco
# in quell'elenco una parola senza virgolette è una variabile: `['gh', 'repo', 'edit', r, …]` è `gh repo edit "$r" …`
_NOME_DI_VARIABILE = r"([A-Za-z_]\w*)(?:\.\w+|\((?:[^()]|\([^()]*\))*\)|\[[^\[\]]*\])*"  # `r`, `args.r`, `c['r']`, `str(r)`
_VARIABILE_IN_ELENCO = re.compile(rf"(?<=,)\s*\*?{_NOME_DI_VARIABILE}\s*(?=[,\])])")
_PEZZI_SOMMATI = re.compile(rf"[\"']\s*\+\s*{_NOME_DI_VARIABILE}(?:\s*\+\s*[\"'])?")  # `'repos/' + r + '/keys'`
_SOMMA_DAVANTI = re.compile(rf"(?<=,)\s*{_NOME_DI_VARIABILE}\s*\+\s*[\"']")  # `o + '/' + n`
# `'repos/{}'.format(r)`, `'repos/%s' % r`; davanti c'è la virgoletta che chiude, non quella che apre (`'%s/x'`)
_RIEMPITO = re.compile(r"(?<=[^\s,(\[=+][\"'])(?:(?:\.format|\s*%\s*)\((?:[^()]|\([^()]*\))*\)|\s*%\s*[A-Za-z_][\w.]*)")
_VIRGOLA_IN_FONDO = re.compile(r",(?=\s*[\])])")  # `[…, '--method=GET',]`
_NOTA_NEL_CODICE = re.compile(r"(?<=,)[ \t]*#(?!\{)[^\n]*")  # `'PATCH',  # cambia`
_ALTRO_ARGOMENTO = re.compile(r"(?<=[\"']),(?=\s*\w+=)")  # `run('gh …/merge', shell=True)`: la virgola non è del comando
_FINE_ELENCO = re.compile(r"\]\s*[,)]|\)\s*(?:\)|,(?=\s*\w+=))")  # `['gh', …], check=True`: quello che segue non è del comando
_MODELLO_DI_NODE = re.compile(r"`([^`]*)`")  # in node: `repos/${r}`
# i programmi che danno un terminale a un altro: lì `gh repo edit` senza opzioni fa le domande, e una è chi vede il progetto
_FINTO_TERMINALE = re.compile(r"(?:^|[\s/(])(?:script|expect|spawn|unbuffer|tmux|screen)(?=\s)|\bpty\.|pexpect", re.I)
_SENZA_OPZIONI = re.compile(r"gh\s+repo\s+(?:edit|create|new)\b(?![^;&|\n]*\s-)", re.I)


@lru_cache(maxsize=256)  # G107: lo chiedono in due
def _elenco_disteso(testo):
    """K99a: `['gh', 'repo', 'edit', r, '-x']` scritto come lo vedrebbe la shell: `gh repo edit $r -x`. Una barra dentro una parola
    (`'.[] | .name'`) non divide il comando."""
    elenco = _MODELLO_DI_NODE.sub(lambda trovato: '"' + trovato.group(1).replace("${", "{") + '"', testo)
    if not _FRA_DUE_PAROLE.search(elenco):
        return testo
    elenco = _RIEMPITO.sub("", _VIRGOLA_IN_FONDO.sub("", _NOTA_NEL_CODICE.sub("", elenco))).replace("#{", "{").replace("|", " ")
    elenco = _PEZZI_SOMMATI.sub(r'{\1}"', _SOMMA_DAVANTI.sub(r'"{\1}', elenco))
    return _FRA_DUE_PAROLE.sub(" ", _FINE_ELENCO.sub(" ; ", _VARIABILE_IN_ELENCO.sub(r'"$\1"', elenco)))


def _distesi(testi):
    """G107: i testi dove un comando è dato a pezzi (`['git', 'push', 'origin', 'HEAD:main']`), scritti come li vedrebbe la shell. Ogni
    git si rilegge fino in fondo alla riga: con migliaia, nel dubbio è fermo."""
    distesi = [disteso for testo in testi if (disteso := _elenco_disteso(testo)) != testo]
    if sum(len(_GIT_O_GH.findall(riga)) * len(riga) for testo in distesi for riga in testo.split("\n")) > _TETTO_TRADOTTE:
        raise _TroppoLungo
    return distesi


def _gh_nel_testo(testi):
    """K99a: un gh dentro un testo che può partire (`watch '…'`, `trap '…'`, il codice di un altro linguaggio), con i `$` ancora al
    loro posto: tolti quelli, la rete qui sopra perde l'indirizzo. Vale anche per un comando scritto come elenco di parole."""
    scritti = dict.fromkeys(_righe_incollate(t) for testo in testi for t in (testo, _dollaro_tradotto(testo)) if "gh" in t.lower())
    scritti = (_ALTRO_ARGOMENTO.sub(" ", _LETTERA_DAVANTI.sub("", testo)) for testo in scritti)
    puliti = dict.fromkeys(re.sub(r"[\"'\\]", "", t) for testo in scritti for t in (testo, _elenco_disteso(testo)))
    terminali = ((testo, _FINTO_TERMINALE.search(testo)) for testo in puliti)
    if any(trovato and _SENZA_OPZIONI.search(testo, trovato.end()) for testo, trovato in terminali):
        return True
    pezzi = dict.fromkeys(p for testo in puliti for p in _pezzi_git(re.sub(r"[()\[\]]", " ", testo)) if p[:2].lower() == "gh" and p[2:3].isspace())
    return any(_gh_vietato_nel_testo(pezzo) for pezzo in pezzi)


def _gh_vietato_nel_testo(pezzo):
    """K99a: un comando di gh trovato in un testo: con le variabili della shell (`$R`), e con quelle del codice (`{r}`) al loro posto."""
    if _gh_oscuro(_PEZZO_DEL_CODICE.sub("x", pezzo).split()[1:], False):
        return True
    # il progetto e gli altri pezzi hanno valori diversi: `repos/{r}/pulls/{n}/merge` è `repos/a/b/pulls/3/merge`
    scritti = dict.fromkeys(_PEZZO_DEL_CODICE.sub("3", _PROGETTO_DEL_CODICE.sub(progetto, _INIZIO_DEL_CODICE.sub("repos/a/b", pezzo)))
                            for progetto in ("a/b", "3"))
    if "graphql" in pezzo:  # com'è: lì le graffe fanno parte della domanda
        scritti[pezzo] = None
    return any(_segmento(scritto.split(), None, None) for scritto in scritti)


# K98c: un segno scritto a lettere dentro il codice di un altro linguaggio, anche dietro più barre: `\n`, `\t`, `\x0a`,
# `\x{0a}`, `\u000a`, `\012`
_SEGNO_A_LETTERE = re.compile(r"(?<!\\)(?P<barre>\\+)(?:(?P<lettera>[nrtfv])|x(?P<due>[\da-f]{2})|[xuU]\{(?P<graffe>[\da-f]{1,6})\}|(?-i:u)(?P<quattro>[\da-f]{4})"
                              r"|(?-i:U)(?P<otto>[\da-f]{8})|(?P<ottale>[0-3]?[0-7]{2})|(?P<chiocciola>@))", re.I)
_LETTERE_DEI_SEGNI = {"n": "\n", "r": "\n", "t": "\t", "f": "\n", "v": "\n"}


def _segno_vero(trovato):
    """K98c: il segno che il linguaggio mette al posto di quelle lettere, dietro alle barre che restano (`a\\\\\\x20b` è `a\\ b`). Se
    non è uno spazio o un segno che si stampa, le lettere restano."""
    if trovato["chiocciola"]:  # in perl `\@` è una chiocciola
        segno = "@"
    elif trovato["lettera"]:
        segno = _LETTERE_DEI_SEGNI[trovato["lettera"].lower()]
    else:
        cifre = next(filter(None, trovato.group("due", "graffe", "quattro", "otto")), "")
        numero = int(cifre, 16) if cifre else int(trovato["ottale"], 8)
        segno = {10: "\n", 13: "\n", 9: "\t"}.get(numero, chr(numero) if 32 <= numero < 127 else "")
    return "\\" * ((len(trovato["barre"]) - 1) // 2) + segno if segno else trovato.group()


def _con_le_lettere_tradotte(testo):
    """K98c: il testo con gli a capo, le tabulazioni e gli altri segni scritti a lettere al loro posto: per il linguaggio che legge
    il codice `"true\\ngit …"` sono due righe, e la seconda comincia con git."""
    return _SEGNO_A_LETTERE.sub(_segno_vero, testo)


# K98c: altri linguaggi che ricevono il codice sulla riga, e le parole con cui fanno partire un comando: `_ha_esecutore` non li conosce
_ALTRI_LINGUAGGI = re.compile(r"\b(?:bun|deno|php|lua(?:jit)?|[gmn]?awk|tclsh|rscript|julia)\b", re.I)
_PARTE_NEL_CODICE = re.compile(r"system|exec|popen|spawn|getline|shell|\.command\b|\brun\(", re.I)
_TETTO_ATTACCATI = 50
_TETTO_TRADOTTE = 6_000_000


def _rete_con_le_lettere_tradotte(letture, ramo, ramo_di):
    """K98c: la rete di sicurezza anche sui testi con i segni scritti a lettere tradotti, letti poi nei modi delle letture
    aggiunte da `decidi`. Si aggiunge a quella sui testi com'erano, e vale solo se c'è un programma che esegue un testo."""
    if any(len(_ATTACCATO_AL_NOME.findall(lettura)) > _TETTO_ATTACCATI for lettura in letture):
        return ("blocca", MOTIVO_CHIARO)
    tradotte = dict.fromkeys(map(_con_le_lettere_tradotte, letture))
    tradotte = dict.fromkeys((*tradotte, *map(_scritto_per_esteso, tradotte)))
    for letto in dict.fromkeys((*tradotte, *map(_con_i_valori_strani, tradotte))):
        pulito = re.sub(r"[\"'\\]", "", letto)
        altri = None not in (_ALTRI_LINGUAGGI.search(pulito), _PARTE_NEL_CODICE.search(pulito))
        if not _ne_parla(letto) or (not altri and (letto in letture or not _ha_esecutore(pulito))):
            continue
        # ogni git rilegge tutto quello che ha dopo: con migliaia, nel dubbio è fermo, così il giudizio resta veloce
        troppi = len(_GIT_O_GH.findall(letto)) * len(letto) > _TETTO_TRADOTTE
        risultato = ("blocca", MOTIVO_CHIARO) if troppi else _rete_di_sicurezza(letto, ramo, ramo_di, certo=altri)
        if risultato:
            return risultato
    return None


# ---------------------------------------------------------------------------------------------------------------
# G91c: le strade più lunghe. Un testo può fare molti passi prima di diventare un comando: una variabile che ne riempie
# un'altra, un file scritto e poi lanciato, un programma che lo passa lui alla shell. Invece di seguire una strada alla
# volta, nell'ultima lettura (`_decidi_con_ogni_valore`) si segna ogni passo («da qui il testo può arrivare lì») e alla
# fine si guarda se un testo con git o gh può arrivare a chi lo esegue. L'ordine in cui i passi sono scritti non conta: nel
# dubbio vale. Il giudizio (`_giudica_le_strade`) è l'ultimo di tutti: può solo fermare un comando che prima passava.
#
# LIMITI, da sapere: il guardiano vede un comando per volta (un file scritto in un comando e lanciato in quello dopo si
# ferma solo se si vede che diventa un programma: `chmod +x`), non legge i file che ci sono già, e non sa che cosa fa di
# un file di dati lo script che lo riceve (`python3 x.py dati.txt`). Non segue neppure:
# - un altro linguaggio che lancia un programma con un elenco di parole, senza passare dalla shell;
# - un testo che parte dentro un conto o una prova della shell, o che esce da un confronto (`BASH_REMATCH`, `match`);
# - un comando scritto dentro un'opzione poco usata di altri programmi (chi comprime, chi divide un file, `tmux start`);
# - un file messo insieme a pezzi o tradotto prima di lanciarlo, o che dentro usa nomi che non si leggono;
# - un nome corto dato a `alias` stesso, un elenco letto una parola per riga, un sottocomando senza niente che lo dica.
# ---------------------------------------------------------------------------------------------------------------
_APERTO, _ESEGUITO, _LANCIATO, _CANALE, _OGNUNA, _BLOCCHI, _DENTRO = (
    "aperto", "eseguito", "lanciato", "canale", "ogni variabile", "blocchi", "dentro")  # dentro: l'ingresso di `sh -c '…'`
_LETTO, _PAROLE = "letto", "parole"  # quello che `read` mette in una variabile, e una variabile che fa da comando: `$T`
_POSTI_DEGLI_ARGOMENTI = frozenset(("valore", nome) for nome in "@*123456789")
# i programmi, oltre a `_ESECUTORI`, che fanno partire un testo che ricevono, da un argomento, da un file o dalla barra
_PASSANO_ALLA_SHELL = {"trap", "flock", "runuser", "tmux", "screen", "ssh", "at", "batch", "crontab", "sched", "zargs", "emulate", "script",
                       "hyperfine", "entr", "socat", "vi", "vim", "nvim", "view", "ex", "ed", "emacs", "gdb", "lldb", "php", "lua",
                       "luajit", "tclsh", "wish", "rscript", "m4", "dc", "bindkey", "bind", "zle", "xterm", "launchctl"}  # solo-mac: ok
_RICHIAMANO = {"mapfile", "readarray", "compgen", "complete"}  # con `-C testo`
# i programmi che eseguono da soli un file con un nome fisso
_FILE_LETTI_DA_SOLI = {**dict.fromkeys(("make", "gmake"), ("makefile", "gnumakefile")), "just": ("justfile", ".justfile"),
                       **dict.fromkeys(("npm", "pnpm", "yarn", "bun"), ("package.json",)), "rake": ("rakefile",),
                       "task": ("taskfile.yml",), "direnv": (".envrc",)}
# quello che hanno dopo è un testo da leggere, da scrivere o da mandare, non un comando
_SOLO_TESTO = _FILTRI | _STAMPANO | _TOCCA_GANCI | _COPIANO | set(_SCRITTURE_WEB) | set(_CAMBIANO_CARTELLA) | set(_SORVEGLIATI) | {
    "ls", "touch", "stat", "file", "mkdir", "test", "[", "[[", ":", "true", "false", "open", "code", "read", "wait", "kill", "du",
    "say", "logger", "pbcopy", "case", "for", "select", "in", "export", "local", "declare", "typeset", "readonly", "set",
    "unset", "return", "exit", "alias", "function", "let", "dd", "truncate", "source", "."}
_RIFERIMENTO = re.compile(r"\$(?:([A-Za-z_]\w*|[\d@*])|\{([^}]*)\})")  # `$T`, `$1`, `$@`, `${T:-x}`, `${T[0]}`
_NOME_NELLE_GRAFFE = re.compile(r"[A-Za-z_]\w*|\d+|[@*]")
_PER_NOME = re.compile(r"\$\{(?:!|\([^)]*P)")  # `${!R}`, `${(P)R}`: il valore di un'altra variabile
_ALTRO_NOME_DI = re.compile(r"-[a-mo-zA-Z]*n\w*")  # `declare -n R=T`: `$R` è il valore di `T`
_SCRIVE_UN_VALORE = re.compile(r"(\w+)(?:\[[^]]*\])?\+?=.*", re.S)
# `tar --checkpoint-action=exec=…`, `tar --to-command=…`, `rsync --rsh=…`: un'opzione che è un comando
_OPZIONE_CHE_LANCIA = re.compile(r"--[\w-]*(?:action|command|exec|eval|program|shell|rsh)\b")
# il codice di un altro linguaggio che fa partire un comando
_LANCIA_NEL_CODICE = re.compile(r"system|popen|subprocess|exec|spawn|child_process|getoutput|getline|`|%x|\bqx\b|\|\s*[\"']|[\"']\s*\|"
                               r"|\bprintf?\b[^;{}|]{0,200}\|(?!\|)")  # in awk `print | ARGV[1]`
# il comando `e` di sed: `e`, `1e testo`, `s/a/b/e`
_ESEGUE_SED = re.compile(r"(?:^|[;{}\n\d$!/])\s*e(?:\s|$)|s(\W)(?:(?:\\.|(?!\1)[^\\])*\1){2}[a-zA-Z\d]*e", re.S)
_SI_APRE_DA_SOLO = re.compile(r"\$\{\w+@P\}|\$\{\([^)e]*e[^)]*\)|\bPS4=|\w\[[$`]")  # la shell rilegge il valore, senza `eval`
# un comando di git o gh scritto dentro un testo: all'inizio, o dopo un segno (non dopo una parola: «mai git push»)
_COMANDO_NEL_TESTO = re.compile(r"(?:^|[=!(\"'`;&|{\n])\s*(?:(?:%s)\s+(?:-\S+\s+)*)*(?:\S*/)?(?:git|gh)\s"
                                % "|".join(sorted(p for p in _DAVANTI | _FANNO_PARTIRE if p.isalpha())))
_DA_LANCIARE = re.compile(r"\+?[ugoa]*[+=][rwst]*x\w*|[0246]*[1357][0-7]*")  # `chmod +x`, `chmod 755`
_LONTANO = re.compile(r"origin|upstream|.*(?:://|github).*", re.I)  # il posto dove si pubblica
# una parola che fa riconoscere un comando di git o gh anche senza il suo nome (`merge` e basta è l'ultima del comando)
_DICE_DOVE = re.compile(r"[/:]|merge|origin|upstream|github|graphql|main|sviluppo|^-", re.I)
_ELENCO_INTERO = re.compile(r"\$[@*]|\$\{[@*]\}|\$\{\w+\[[@*]\]\}|\$\w+")  # una parola che può diventarne tante
_LANCIA_QUEL_CHE_RICEVE = re.compile(r"[$`][^\n;&|]{1,200}\$\{?[@*1]")  # `g() { $G "$@"; }`
# le parole che aprono o chiudono un gruppo
_APRE_O_CHIUDE = {"{", "}", "if", "fi", "while", "until", "for", "select", "done", "case", "esac"}
_NOME_A_META = re.compile(r"[^\s*?\[{]*[*?\[{]\S*")  # `*.sh`, `x.s?`; non il programma di `awk '{print $1}'`
# una parola che può essere un comando intero: `$T`, `${T[0]}`, `$(true)$T`
_FA_DA_COMANDO = re.compile(r"(?:\$__annidato\d+__)?\$(?:[@*]|\w+|\{[^}]*\})")


class _Strade:
    """G91c: i passi che un testo può fare dentro un comando. Un posto è una variabile, un file (il suo nome senza cartella),
    un `$(…)`, o uno dei posti speciali qui sopra."""

    def __init__(self, comando):
        self.stato: dict = {}  # quello con cui `_decidi_con_ogni_valore` ha cominciato
        self.passi: dict = {}
        self.aperte: set = set()  # le parole che la shell di fuori apre, senza virgolette
        # i nomi delle funzioni, in minuscolo come li dà `_nome_del_programma`
        self.funzioni = set(re.findall(r"(?<![\w.-])([\w.-]+)\s*\(\s*\)|\bfunction\s+([\w.-]+)", comando.lower()))
        self.funzioni = {nome for nomi in self.funzioni for nome in nomi if nome}
        self.blocchi = [testo for _, fine, testo in _blocchi_letti(comando) if not re.search(r"[\"'\\]", fine)]
        self.blocco_aperto = any(_GIT_O_GH.search(testo) and re.search(r"(?<!\\)[$`]", testo) for testo in self.blocchi)
        self.lancia_un_testo = _SI_APRE_DA_SOLO.search(comando) is not None
        self.passa_tutto = _LANCIA_QUEL_CHE_RICEVE.search(comando) is not None
        self.sospetti: list = []
        self.rilette = 0  # le parole rilette cercando i nomi oscuri
        self.stampati = ("stampati", 0)  # il posto di quello che i comandi fin qui hanno letto: vale per `{ …; } > file`
        self.usa_un_canale = re.search(r">&\s*[$\"'{3-9]", comando) is not None  # `exec 3> f; echo … >&3`
        self.testi_scritti: list = []  # G107: quello che il comando ha stampato o scritto fin qui
        self.file_con_testo: set = set()  # G107: i file dove forse è finito
        self.elenchi: dict = {}  # `A=(git); A+=(push)`: i pezzi di ogni elenco, in fila

    def segna(self, da, verso):
        for posto in da:
            self.passi.setdefault(posto, set()).update(verso)

    def raggiunti(self, partenze):
        """Tutti i posti dove può arrivare quello che sta nelle `partenze`."""
        visti, da_vedere = set(), list(partenze)
        while da_vedere:
            nuovi = self.passi.get(da_vedere.pop(), set()) - visti
            visti |= nuovi
            da_vedere += nuovi
            if any(posto[0] == "valore" for posto in nuovi):
                da_vedere.append(_OGNUNA)
        return visti

    def file_lanciati(self):
        """Un file scritto nel comando è poi lanciato, o dato a un programma che potrebbe lanciarlo?"""
        return not self.raggiunti(self.file_scritti()).isdisjoint((_ESEGUITO, _LANCIATO))

    def file_scritti(self):
        return {posto for arrivi in self.passi.values() for posto in arrivi if posto[0] == "file"}

    def letto_e_lanciato(self):
        """Un testo letto con `read`, o da un file scritto qui, fa poi da comando: `read -r T <<< '…'; $T`."""
        return _PAROLE in self.raggiunti((_LETTO, *self.file_scritti(), *(p for p in self.passi if p[0] == "comando")))

    def con_i_nomi_a_meta(self):
        """Un file scritto qui e poi nominato a metà: `bash /tmp/*.sh`."""
        scritti = self.file_scritti()
        for modello in [p for p in self.passi if p[0] == "file" and _NOME_A_META.fullmatch(p[1])]:
            nome = _GRAFFE.sub("*", modello[1])  # `x.{sh,}`
            self.segna((f for f in scritti if fnmatch.fnmatchcase(f[1], nome)), self.passi[modello])

    def con_i_comandi(self):
        """Aggiunge quello che leggono i comandi dentro `$(…)`: solo quelli che qualcuno usa."""
        annidati = self.stato["annidati"]
        for posto in [p for p in self.passi if p[0] == "comando" and p[1] < len(annidati)]:
            self.segna(self.letti_dentro(annidati[posto[1]]), {posto})
        self.segna(self.letti_nei_blocchi(), {_BLOCCHI})
        self.con_i_nomi_a_meta()

    def letti_dentro(self, testo):
        """I posti letti da un comando dentro `$(…)`, e da quelli dentro di lui. Quello che stampano git e gh non conta."""
        fuori, dentro = _annidati(testo)
        parole = _parole_grezze(fuori)
        if _nome_del_programma(parole) in _SORVEGLIATI:
            return set()
        letti = {_BLOCCHI} if "<<" in testo else set()
        if any(map(_parola_aperta, parole)):
            letti.add(_APERTO)
        if self.funzioni.intersection(map(str.lower, parole)):  # quello che una funzione stampa
            letti.add(self.stampati)
        return letti.union(*(_da_dove(_senza_virgolette(p), self.stato) for p in parole), *map(self.letti_dentro, dentro))

    def letti_nei_blocchi(self):
        """I posti da cui prende il suo testo un blocco `<<E` che la shell di fuori apre."""
        dentro = [pezzo for testo in self.blocchi for pezzo in _annidati(testo)[1]]
        posti = {posto for testo in self.blocchi for posto in _nominati(testo)}
        return posti.union({_APERTO} if self.blocco_aperto else (), *map(self.letti_dentro, dentro))


def _parola_aperta(parola):
    """G91c: una parola con git o gh e uno spazio che la shell di fuori apre (vedi `_si_apre_fuori`): `"git -C '$X' status"`."""
    return _un_testo_con_git(re.sub(r"[\"'\\]", "", parola)) and _si_apre_fuori(parola)


def _un_testo_con_git(testo):
    """G91c: un testo con git o gh e uno spazio, anche come valore di riserva (`${T:-git -C '$X' status}`)."""
    return re.search(r"\s", testo) is not None and _GIT_O_GH.search(re.sub(r"\$\{\w+:?[-=+]", " ", testo)) is not None


def _segna_le_aperte(testo, stato):
    """G91c: ricorda, senza virgolette, le parole che la shell di fuori apre: come le vedrà chi giudica il comando semplice."""
    for parola in filter(_si_apre_fuori, _parole_grezze(testo) if "strade" in stato else ()):
        with contextlib.suppress(ValueError):  # un apice che non si chiude
            stato["strade"].aperte.add("".join(_gettoni(parola)))


def _file(parola):
    """G91c: il posto di un file: conta il nome, senza la cartella (`cd /tmp; ./x.sh` è `/tmp/x.sh`)."""
    return ("file", parola.rstrip("/").rpartition("/")[2].lower())


def _nominati(testo):
    """G91c: le variabili nominate in un testo: `$T`, `${T:-$U}`, `$1`."""
    nomi = [nome for semplice, graffe in _RIFERIMENTO.findall(testo) for nome in [semplice, *_NOME_NELLE_GRAFFE.findall(graffe)]]
    return {("valore", nome) for nome in nomi}


def _da_dove(parola, stato):
    """G91c: i posti da cui una parola prende il suo testo."""
    letta, strade = _valore_scritto(parola, stato), stato["strade"]
    posti = _nominati(parola)
    posti |= {("comando", int(numero)) for numero in _SEGNAPOSTO_TROVA.findall(parola + letta)}
    posti |= {_file(p.removeprefix("if=")) for p in (parola, letta) if p.strip("/")}
    if _PER_NOME.search(parola):
        posti.add(_OGNUNA)
    # `"$A$X$B"` con A="git -C '": il testo si mette insieme da pezzi, e uno non si conosce
    a_pezzi = _un_testo_con_git(letta) and _nomi_in(parola) & _nomi_in(letta)
    if parola in strade.aperte and (_un_testo_con_git(parola) or a_pezzi):
        posti.add(_APERTO)
    return posti


def _verso_dove(parole, segmento, stato):
    """G91c: i posti dove un comando semplice mette il testo che riceve: variabili, file, argomenti di una funzione."""
    comando, _ = _senza_davanti(parole, _copia_dello_stato(stato))
    nome, argomenti = _nome_del_programma(comando), [_valore_scritto(p, stato) for p in comando[1:] if not p.startswith("-")]
    file = [f for f in map(lambda p: _valore_scritto(p, stato), segmento["scritture"]) if not f.startswith("/dev/")]
    if nome in ("tee", "sponge"):
        file += argomenti
    elif nome in _COPIANO:
        file += argomenti[-1:]
    file += [p.removeprefix("of=") for p in argomenti if p.startswith("of=")]
    valori = [m.group(1) for m in map(_SCRIVE_UN_VALORE.fullmatch, parole) if m]
    valori += [n for i, p in enumerate(parole) for n in (parole[i + 1:i + 2] if p in ("for", "select") else _nomi_riempiti(parole, i))]
    if "".join(stato["prima"][-1:]).endswith("="):  # `T=(…)`: le parentesi staccano l'elenco dal suo nome
        elenco = stato["prima"][-1].rstrip("+=")
        valori.append(elenco)
        stato["strade"].elenchi.setdefault(elenco, {})[tuple(p for p in parole if not re.search(r"\s", p))] = True
    verso = {_file(f) for f in file} | {("valore", re.sub(r"\[.*", "", v)) for v in valori}
    if nome == "set" or nome in stato["strade"].funzioni:
        verso |= _POSTI_DEGLI_ARGOMENTI
    if parole[:1] in (["exec"], ["coproc"]) or stato["strade"].usa_un_canale:
        stato["strade"].segna({_CANALE}, verso)
        verso = verso | {_CANALE}
    if not _SCRIVE_UN_VALORE.fullmatch("".join(parole[:1])):  # `echo … | sh -c 'cat > f'`
        stato["strade"].segna({_DENTRO}, verso)
    return verso


def _segna_la_strada(segmento, stato):
    """G91c: segna i passi di un comando semplice: da dove legge, dove scrive, che cosa esegue."""
    if "strade" not in stato:
        return
    strade, parole = stato["strade"], segmento["parole"]
    dal_canale = set().union(*(_da_dove(p, stato) for p in (*segmento["ingressi"], *segmento["letti"])))
    if segmento["da_pipe"]:
        # un posto solo per tutto quello che passa da questa barra: se no una fila di barre costa il quadrato
        barra = ("barra", strade.stampati[1])
        strade.segna(stato.get("letti_prima", set()), {barra})
        dal_canale.add(barra)
    letti = dal_canale.union(*(_da_dove(p, stato) for p in parole))
    if segmento["testo_incorporato"]:
        letti.add(_BLOCCHI)
    if parole[:1] == ["nameref"] or (parole[:1] and parole[0] in _DICHIARANO and any(map(_ALTRO_NOME_DI.fullmatch, parole))):
        letti.add(_OGNUNA)
    # `{ echo …; } > file`, `(echo …) | bash`, e quello che stampa una funzione
    di_una_funzione = strade.funzioni.intersection(map(str.lower, parole))
    if di_una_funzione or parole[:1] in ([], ["}"], ["done"], ["fi"], ["esac"]):
        letti.add(strade.stampati)
    if di_una_funzione or not parole or parole[0] in _APRE_O_CHIUDE:  # `(sh) < file`: legge chi sta dentro
        strade.segna(dal_canale, {_CANALE})
    if _LEGGONO_VARIABILI.intersection(parole):
        strade.segna({_LETTO}, _verso_dove(parole, segmento, stato) | {("valore", "REPLY"), ("valore", "MAPFILE")})
    stato["letti_adesso"] |= letti
    fino_a_qui, strade.stampati = strade.stampati, ("stampati", strade.stampati[1] + 1)
    strade.segna(letti | {fino_a_qui}, {strade.stampati})
    strade.segna(letti, verso := _verso_dove(parole, segmento, stato))
    strade.file_con_testo.update(posto for posto in verso if posto[0] == "file")
    stampa, _ = _senza_davanti(parole, {"variabili": {}})  # `{ echo …`, `then echo …`
    if _nome_del_programma(stampa) in _STAMPANO:
        strade.testi_scritti.append(" ".join(_valore_scritto(p, stato) for p in stampa[1:]))
    _segna_chi_esegue(segmento, letti, stato)


def _segna_chi_esegue(segmento, letti, stato):
    """G91c: che cosa esegue un comando semplice (`_ESEGUITO`), e che cosa potrebbe eseguire (`_LANCIATO`)."""
    strade, scritte = stato["strade"], [_valore_scritto(p, stato) for p in segmento["parole"]]
    parole, _ = _senza_davanti(scritte, {"variabili": {}})
    strade.lancia_un_testo = strade.lancia_un_testo or _lancia_env(scritte)
    if not parole:
        return
    lancia = [_lancia_un_testo(parole[i:], segmento) for i in range(len(parole))]
    nome, argomenti = _nome_del_programma(parole), parole[1:]
    strade.segna({_file(parole[0])}, {_ESEGUITO})
    _segna_i_comandi_interi(nome, segmento["parole"][len(scritte) - len(parole):], stato)
    if nome == "chmod" and any(map(_DA_LANCIARE.fullmatch, argomenti)):
        strade.segna(map(_file, argomenti), {_ESEGUITO})
    opzione_che_lancia = nome not in _SORVEGLIATI and (any(map(_OPZIONE_CHE_LANCIA.match, argomenti)) or lancia[0])
    if opzione_che_lancia or nome in ("source", "."):
        strade.segna(letti, {_ESEGUITO})
    strade.lancia_un_testo = strade.lancia_un_testo or opzione_che_lancia
    if nome in _SOLO_TESTO or scritte[0] in ("export", "local", "declare", "typeset", "readonly"):
        return
    letti_dal_codice = (*argomenti, *map(_con_le_lettere_tradotte, argomenti))  # K98c
    strade.segna(map(_file, argomenti), {_LANCIATO})
    strade.segna(map(_file, _FILE_LETTI_DA_SOLI.get(nome, ())), {_ESEGUITO})
    strade.lancia_un_testo = strade.lancia_un_testo or any(lancia) or any(map(_COMANDO_NEL_TESTO.search, letti_dal_codice))
    esegue = [_come_esegue(parole[i:], segmento, stato) for i in range(len(parole))]
    if "tutto" in esegue:
        strade.segna(letti | {_CANALE}, {_ESEGUITO})
    elif "gli argomenti" in esegue:
        strade.segna(set().union(*(_da_dove(p, stato) for p in segmento["parole"])), {_ESEGUITO})
        strade.segna(letti, {_DENTRO})
    elif "il file" in esegue:
        strade.segna({_file(p) for p in argomenti if not p.startswith("-")}, {_ESEGUITO})


def _segna_i_comandi_interi(nome, parole, stato):
    """G91c: le parole che possono essere un comando intero, con il suo git: `$T`, `"${A[@]}"`. Se il programma ne fa partire
    un altro lo possono anche quelle dopo: `setsid -w $T`."""
    for parola in filter(_FA_DA_COMANDO.fullmatch, parole if nome in _FANNO_PARTIRE | {"setsid"} else parole[:1]):
        stato["strade"].segna(_da_dove(parola, stato), {_PAROLE})


def _segna_il_codice(nome, codice, stato):
    """G91c: del codice (Python, Perl, awk, …) lancia comandi? Allora può lanciare i file che nomina: `system("sh x.sh")`."""
    legge_codice = _INTERPRETE.fullmatch(nome) or nome.endswith("awk") or nome == "php"
    lancia = legge_codice and any(map(_LANCIA_NEL_CODICE.search, codice))
    if lancia:
        stato["strade"].segna(map(_file, re.findall(r"[\w./~*?-]*\w", " ".join(codice))), {_ESEGUITO})
    return lancia


def _come_esegue(parole, segmento, stato):
    """G91c: `parole` comincia con un programma che esegue «tutto» quello che riceve (una shell, `eval`, `trap`, del codice
    che lancia comandi), solo «gli argomenti» (`sh -c`) o solo «il file» (`python3 x.py`); altrimenti None."""
    nome, argomenti = _nome_del_programma(parole), parole[1:]
    lancia_nel_codice = _segna_il_codice(nome, (*argomenti, *stato["corpi"]), stato)
    if _INTERPRETE.fullmatch(nome):
        if lancia_nel_codice:
            stato["strade"].segna({_OGNUNA}, {_ESEGUITO})  # anche dall'ambiente: `os.environ["T"]`
            return "tutto"
        return "tutto" if _codice_dall_ingresso(argomenti) else "il file"
    if _shell_con_testo(parole):
        return "gli argomenti"  # `sh -c 'cat > f'`: quello che arriva dalla barra lo legge `cat`
    esegue = _e_shell(nome) or nome in _ESECUTORI - {"sudo"} or _lancia_un_testo(parole, segmento)
    return "tutto" if esegue else None


def _lancia_un_testo(parole, segmento):
    """G91c: `parole` comincia con un programma, che non è fra gli `_ESECUTORI`, che fa partire un testo come comando."""
    nome, argomenti = _nome_del_programma(parole), parole[1:]
    if nome in _PASSANO_ALLA_SHELL:
        return True
    if nome in _RICHIAMANO:
        return any(p.startswith("-C") for p in argomenti)
    if nome == "rsync":
        return any(p.startswith(("-e", "--rsh")) for p in argomenti)
    if nome in ("make", "gmake"):
        return bool(segmento["da_pipe"] or segmento["testo_incorporato"] or segmento["ingressi"])
    if nome in ("sed", "gsed"):
        return any(map(_ESEGUE_SED.search, argomenti))
    if nome.endswith("awk"):
        return any(map(_LANCIA_NEL_CODICE.search, argomenti))
    return _DINAMICO.search(nome) is not None and "-c" in argomenti  # `$SHELL -c '…'`


def _lancia_env(parole):
    """G91c: `env -S'git …'`: il testo attaccato all'opzione (staccato lo legge già `_senza_davanti`, che toglie `env`)."""
    return "env" in map(os.path.basename, parole) and any(re.match(r"-[a-zA-Z]*S.", p, re.S) for p in parole)


def _guarda_i_nomi_oscuri(parole, segmento, stato, profondita):
    """G91c: i comandi che si capiscono solo dal resto: programma e sottocomando non si leggono (`$1 $2 origin HEAD:main`,
    `"${A[@]}" origin main`), o non si legge chi lancia (`… | $(which xargs) git push`, `parallel git ::: push`)."""
    strade = stato["strade"]
    risolte = [_valore_scritto(p, stato) for p in parole]
    if _nome_del_programma(risolte) not in _SOLO_TESTO.difference(_SORVEGLIATI, (".",)):
        # dopo un git o un gh scritto le altre parole sono sue: `git -C "$R" merge x`
        primo = next((i for i, p in enumerate(risolte) if _nome_del_programma([p]) in _SORVEGLIATI), len(risolte))
        ultimo = max((i for i, p in enumerate(risolte) if _DICE_DOVE.search(p)), default=0)  # più avanti non c'è niente da dire
        oscuri = [i for i in range(min(primo + 1, ultimo)) if _puo_essere(risolte[i], _SORVEGLIATI)]
        strade.rilette += len(oscuri) * len(risolte)
        # troppo lungo da rileggere: nel dubbio fermo
        if strade.rilette > _TETTO_DAVANTI or any(_resto_oscuro_vietato(risolte[i:], stato["ramo"]) for i in oscuri):
            strade.sospetti.append(MOTIVO_NOMI_OSCURI)
    # `g() { $G "$@"; }; g push origin main`
    if strade.passa_tutto and _nome_del_programma(risolte) in strade.funzioni | {"set"}:
        dati = list(itertools.dropwhile(lambda p: p.startswith("-"), risolte[1:]))
        if any(_segmento([p, *dati], stato["ramo"], None) for p in _SORVEGLIATI):
            strade.sospetti.append(MOTIVO_NOMI_OSCURI)
    if "da lontano" in stato:  # il giro di sotto ha già letto tutti i programmi di questa riga
        return
    copia = {**_copia_dello_stato(stato), "da lontano": True}
    for lanciato, dalla_barra in _lanciati_da_lontano(risolte, segmento):
        nuovo = {**_nuovo_segmento(False), "parole": lanciato}
        risultato = _giudica_pulito(nuovo, copia, profondita + 1, dalla_barra)
        if risultato:
            strade.sospetti.append(risultato[1])
            return  # uno basta: rileggere gli altri costa e non cambia la risposta


def _puo_essere(parola, nomi):
    """G91c: una parola che non è scritta per intero può diventare uno di quei nomi (`$(which xargs)`, `/usr/bin/xarg?`)."""
    if parola in ("$@", "$*"):
        return True
    if parola in _NON_PROGRAMMI:
        return False
    pezzi = re.split("\0+", _PEZZO_DINAMICO.sub("\0", parola).rpartition("/")[2].lower())
    return any(re.fullmatch(".*".join(map(re.escape, pezzi)), nome) for nome in nomi)


def _resto_oscuro_vietato(parole, ramo):
    """G91c: `parole` comincia con un programma che non si legge e il resto è quello di un comando vietato di git o di gh.
    Serve che il resto lo dica da solo (`origin main`, `HEAD:main`, `merge 5`): `cp "$A" "$B"` non dice niente."""
    for programma in (p for p in _SORVEGLIATI if _puo_essere(parole[0], (p,))):
        if _ELENCO_INTERO.fullmatch(parole[0]) and _resto_vietato(programma, parole[1:], ramo):
            return True
        # saltate le opzioni: `$G -C x $S origin main`, `$G -R o/r $S merge 5`
        nome = "".join(_nomi_del_sottocomando([programma, *parole[1:]])[:1])
        oscuro = _DINAMICO.search(nome) and not re.search(r"[./]", _PEZZO_DINAMICO.sub("", nome))
        if oscuro and _resto_vietato(programma, parole[parole.index(nome, 1) + 1:], ramo):
            return True
    return False


def _resto_vietato(programma, resto, ramo):
    """G91c: quello che viene dopo un `git push`, un `gh pr` o un `gh api` che non si leggono lo renderebbe vietato?"""
    nomi = [p for p in resto if not p.startswith("-")]
    if programma == "git":
        vietato = _LONTANO.fullmatch("".join(nomi[:1])) and _segmento(["git", "push", *resto], ramo, None)
        return bool(vietato) or any(re.fullmatch(r"\+?[\w./@^~-]*:[\w./-]+", p) and _punta_a_protetto(p, ramo) for p in nomi)
    unione = nomi[:1] == ["merge"] and (nomi[1:] == [] or re.fullmatch(r"#?\d+|https?://.*|\$.*", nomi[1]))
    return bool(unione) or _segmento(["gh", "api", *resto], ramo, None) is not None


def _lanciati_da_lontano(parole, segmento):
    """G91c: i comandi di git e gh lanciati da un `xargs` che non si legge o da `parallel`: coppie (comando, vero se una parte
    arriva dalla barra)."""
    arriva = segmento["da_pipe"] or segmento["ingressi"] or segmento["letti"]
    for i, parola in enumerate(parole):
        dopo = parole[i + 1:]
        inizio = next((j for j, p in enumerate(dopo) if _nome_del_programma([p]) in _SORVEGLIATI), None)
        if inizio is None:
            return
        nome = _nome_del_programma([parola])
        lancia = nome in ("xargs", "parallel") or (arriva and _puo_essere(parola, ("xargs", "parallel")))
        if lancia and _solo_opzioni(dopo[:inizio]):
            lanciato = [_nome_del_programma(dopo[inizio:]), *(p for p in dopo[inizio + 1:] if not re.fullmatch(r":::+\+?", p))]
            yield lanciato, not any(p.startswith(":::") for p in dopo)
            if _manca_il_nome(lanciato):
                yield {"git": ["git", "push"], "gh": ["gh", "pr", "merge"]}[lanciato[0]], True  # arriva tutto dalla barra


def _solo_opzioni(parole):
    """G91c: fra `xargs` e il programma ci sono solo opzioni con il loro valore (`-I X`) o programmi che ne lanciano un altro?"""
    return all(p.startswith("-") or p.isdigit() or p in _DAVANTI | _FANNO_PARTIRE or prima.startswith("-")
               for prima, p in zip(["", *parole], parole))


def _manca_il_nome(comando):
    """G91c: dopo `git` o `gh` manca il nome del comando, o la seconda parola di una famiglia (`gh pr`)."""
    nomi = _nomi_del_sottocomando(comando)
    return not nomi or (comando[0] == "gh" and _gh_famiglia(nomi[0]) and len(nomi) < 2)


# G91c: dove comincia un comando: dopo un separatore, una parentesi, una graffa da sola
_COMINCIA_UN_COMANDO = re.compile(r"[;&|\n()]|(?<![$\w])\{(?=\s|$)")
_SCRIVE_ELENCO_ALIAS = re.compile(r"(?<![\w${./-])(?:dis_)?(?:BASH_ALIASES|[gs]?aliases)(?:\[[^]]*\]:{0,2}\+?=|\+?=\(|\+?=$)|\bset\s[^;&|\n]*-A\s+[gs]?aliases\b"
                                  r"|\$\{(?:dis_)?[gs]?aliases\[[^]]*\]:{0,2}=")


def _nome_corto_lontano(comando):
    """G91c: come `_nome_corto`, dove quello non guarda: una parola che può essere `alias` dentro una funzione, un ciclo, un
    `case` o dietro `noglob`; e gli elenchi dei nomi corti scritti su una riga e usati in quella dopo, senza `eval`."""
    fuori, dentro = _annidati(comando)
    pulito, *pezzi = [re.sub(r"[\"'\\]", "", pezzo) for pezzo in (comando, fuori, *dentro)]
    valori = [valore for pezzo in pezzi for valore in _alias_oscuri(pezzo)]
    if _GIT_O_GH.search(pulito) and (_SCRIVE_ELENCO_ALIAS.search(pulito) or _soprannome_da_fuori(pulito, pezzi)):
        return True
    rilegge = _ha_esecutore(pulito) or _punto_al_posto_del_programma(comando) or "\n" in comando
    return any(_GIT_O_GH.search(v) or (rilegge and _DUBBIO_NEL_VALORE.search(v)) for v in valori)


_SOPRANNOME_SCRITTO = re.compile(r"(?<![\w-])[\w.+-]+=(?:[\w./-]+\s){0,5}(?:[\w./-]*/)?(?:git|gh)(?![\w-])", re.I)
_ALIAS_DA_FUORI = re.compile(r"(?<![\w-])alias(?:\s+-[\w-]*)*\s+[$`]")


def _soprannome_da_fuori(pulito, pezzi):
    """G91c: `alias` riceve tutto il soprannome da un valore (`f() { alias "$@"; }; f g=git`), anche se `alias` stesso è
    scritto altrove (`A=alias; f() { $A "$1"; }`)."""
    if not _SOPRANNOME_SCRITTO.search(pulito) or not re.search(r"(?<![\w-])alias(?![\w-])", pulito):
        return False
    comandi = [comando.split() for pezzo in pezzi for comando in _COMINCIA_UN_COMANDO.split(pezzo)]
    return _ALIAS_DA_FUORI.search(pulito) is not None or any(
        _PROGRAMMA_DA_UN_TESTO.search(p[i]) and "".join(p[i + 1:i + 2])[:1] in ("$", "`")
        for p in comandi for i in _al_posto_del_programma(p))


def _alias_oscuri(testo):
    """G91c: i valori di `$A nome=valore`, dovunque cominci un comando (`$A` può essere `alias`)."""
    for pezzo in _COMINCIA_UN_COMANDO.split(testo):
        parole = pezzo.split()
        if parole[:1] == ["repeat"]:
            parole = parole[2:]
        for i in _al_posto_del_programma(parole):
            resto = itertools.dropwhile(lambda p: p in _OPZIONI_ALIAS, parole[i + 1:])
            valore = re.fullmatch(r"[\w.+-]+=(.+)", next(resto, ""))
            if valore and _PROGRAMMA_DA_UN_TESTO.search(parole[i]):
                yield " ".join((valore.group(1), *resto))


def _giudica_le_strade(lettura, strade, ramo, ramo_di):
    """G91c: il giudizio finale su una lettura del comando che nessun'altra regola ha fermato."""
    strade.con_i_comandi()
    if _ESEGUITO in strade.raggiunti([_APERTO]):
        return ("blocca", MOTIVO_GIRO_LUNGO)
    if _nome_corto_lontano(lettura):
        return ("blocca", MOTIVO_NOME_CORTO)
    if strade.sospetti:
        return ("blocca", strade.sospetti[0].removesuffix(NOTA_DAVANTI))
    testi = [" ".join(p for pezzo in pezzi for p in pezzo) for pezzi in strade.elenchi.values()]
    if strade.lancia_un_testo or strade.file_lanciati() or strade.letto_e_lanciato():
        testi += _come_lo_riceve(lettura)
    return next(filter(None, (_rete_di_sicurezza(testo, ramo, ramo_di, certo=True) for testo in testi)), None)


def _come_lo_riceve(testo):
    """G91c: il testo com'è scritto e come può riceverlo chi lo esegue: con gli a capo scritti a lettere (`printf '…\\ngit …'`),
    senza l'opzione attaccata (`env -S'git …'`) e senza la fine di un comando di sed (`s/a/git …/e`)."""
    staccato = re.sub(r"\\(?:t|0?11|x09)", " ", testo)  # la tabulazione è uno spazio
    a_capo = re.sub(r"\\(?:[nrfv]|0?12|x0[aAdD])", "\n", staccato)
    staccato = re.sub(r"(\s[\"']?-[a-zA-Z]*S)(?=[\"']?\w)", r"\1 ", a_capo)
    finito = re.sub(r"[/|,#@]\w*(?=[\"'}]|$)", " ", staccato)
    return dict.fromkeys((testo, a_capo, staccato, finito, _con_le_lettere_tradotte(testo)))  # K98c: anche `\x67it`


# ---------------------------------------------------------------------------------------------------------------
# G106: un testo che un altro programma fa partire (il codice di un altro linguaggio, un lavoro da fare più tardi, …) con una
# variabile dentro. Le letture di prima quel testo lo giudicano com'è scritto: qui si rilegge con i valori al loro posto, come
# lo riceve chi lo fa partire. È una lettura in più: può solo fermare.
# ---------------------------------------------------------------------------------------------------------------
# un valore che non si legge, dove comincia un comando, può essere uno di questi; `gh pr` solo se dopo si unisce qualcosa
_PROGRAMMI_IGNOTI = {"git": "", "gh": "", "gh pr": r"(?=[\"'\\]*\s+[\"'\\]*merge\s+[\"'\\]*(?:#?\d|https?:|\$|-))"}
# `$C push`, `'$C', 'push'`, `$C -C x push`, `$C $D origin`; non `$C git push`, e nemmeno `x.py "$C" file`
_PRIMA_DI_UN_GESTO = (r"(?=(?:\s*,)?\s*(?<=[\s,])(?:[\"'\\]*-[^\s;&|]*\s+(?:[^\s;&|-][^\s;&|]*\s+)?){0,5}[\"'\\]*"
                      rf"(?:pr\b|{_UN_GESTO.pattern}|\$[^\s;&|]+\s+(?:origin|upstream|merge)\b))")
_NON_UNA_CARTELLA = r"(?<!-C )(?<!-C [\"'])(?<!--chdir[ =])"  # `env -C "$X" sh`: lì c'è una cartella
_TETTO_COMBINAZIONI = 64  # modi di mettere i valori in tutto il comando: oltre, si rilegge un pezzo per volta
# il valore di una variabile della shell preso dal codice di un altro linguaggio: `os.environ["C"]`, `$ENV{C}`, `process.env.C`, …
_PRESA_NEL_CODICE = (r"(?:\$ENV\{\W*(\w+)\W*?\}|(?:\bENV|\$_ENV|\$_SERVER|\bENVIRON|\benviron|\bprocess\.env|\bBun\.env)\[(?:%q)?\W*(\w+)\W*?\]"
                     r"|\b(?:ENV\.fetch|environ\.get|getenv|Deno\.env\.get)\(\W*(\w+)[^()]*\)|\b(?:process|Bun)\.env\.(\w+))")
_DALL_AMBIENTE = re.compile(rf"(?P<prima>(?<!\\)\\*[\"']\s*(?:\+|\.(?!\w)|,)?\s*)?(?P<apre>[#$]?\{{\s*)?(?:\b\w+\.)?{_PRESA_NEL_CODICE}(?(apre)\s*\}})"
                            r"(?P<dopo>\s*(?:\+|\.(?!\w))?\s*\\*[\"'])?")
_DATO_CON_TRE_SEGNI = re.compile(rf"(?:<<<|\bprintf[ \t]+-v[ \t]+\w+)[ \t]*({_TESTO_DATO})")  # `read C <<< x`, `printf -v C x`
_STAMPA_E_BASTA = re.compile(r"\$\(\s*(?:echo|printf)\s+([^()$`\n]*)\)|`\s*(?:echo|printf)\s+([^`$\n]*)`")  # `$(echo git)`
_PARLA_DI_GIT = re.compile(rf"\b{_PAROLE_DI_GIT}\b")
_FINE_DI_UN_PEZZO = re.compile(r"[;&|\n]+")


def _valori_da_mettere(nome, stato):
    """G106: i testi che possono stare al posto della variabile; None fra loro se ce n'è uno che non si legge."""
    if nome not in stato["scritti"]:
        return [None]
    letti = [s for v in _valori_letti(nome, stato)[0] for s in (_valori_sciolti(v, stato, nome) if v else [v])]
    return list(dict.fromkeys(None if v is None or _SEGNAPOSTO_TROVA.search(v) or v.startswith("${") else v for v in letti))


def _scritta_nel_testo(nome):
    """G106: come si cerca una variabile in un testo."""
    return rf"\$(?:\{{{re.escape(nome)}\}}|{re.escape(nome)}(?!\w))"


def _dall_ambiente(testo):
    """G106: il codice con `${C}` dove un altro linguaggio prende da solo il valore di quella variabile della shell, e senza le
    virgolette che lo dividono dal resto: `os.environ["C"] + " push"` è `"${C} push"`."""
    def scrivi(presa):
        nome = "${" + next(filter(None, presa.group(3, 4, 5, 6))) + "}"
        return (presa["prima"] or "") + nome + (presa["dopo"] or "") if presa["apre"] else nome  # con le graffe è già dentro un testo

    return _DALL_AMBIENTE.sub(scrivi, testo)


def _con_i_valori_dentro(testo, valori, tetto):
    """G106: il testo con ogni combinazione dei valori che si leggono; None se sono più del `tetto`."""
    testi = [testo]
    for nome in sorted(_nomi_in(testo) & set(valori)):
        # None: il valore che non si legge resta la variabile, e la prova `_con_gli_ignoti`
        testi = list(dict.fromkeys(t if valore is None else re.sub(_scritta_nel_testo(nome), lambda _, v=valore: v, t)
                                   for t in testi for valore in valori[nome])) or testi
        if len(testi) > tetto or sum(map(len, testi)) > _RILETTI:
            return None
    return testi


def _con_gli_ignoti(testo, valori, scritti):
    """G106: il testo con un programma al posto di una variabile che non si legge, dove può cominciare un comando; o con uno dei testi
    `scritti` nel comando, che può esserci finito (`read C <<< '…'`). Una variabile per volta."""
    for nome in sorted(n for n in _nomi_in(testo) & set(valori) if None in valori[n]):
        scritta = _scritta_nel_testo(nome)
        intera = rf"{_NON_UNA_CARTELLA}(?:(?P<apre>(?<!\\)\\*[\"']){scritta}(?P=apre)|{scritta}){_PRIMA_DI_UN_GESTO}"
        for programma, seguito in _PROGRAMMI_IGNOTI.items():
            yield re.sub(intera + seguito, lambda m, p=programma: (m["apre"] or "") + p + (m["apre"] or ""), testo)
        for scritto in scritti:
            yield re.sub(scritta, lambda _, s=scritto: s, testo)


def _fa_partire_un_testo(testo, strade):
    """G106: nel comando c'è un programma che può far partire un testo come comando."""
    pulito = re.sub(r"[\"'\\]", "", testo)
    return (strade.lancia_un_testo or strade.file_lanciati() or strade.letto_e_lanciato() or _ha_esecutore(pulito) or _punto_al_posto_del_programma(testo)
            or None not in (_ALTRI_LINGUAGGI.search(pulito), _PARTE_NEL_CODICE.search(pulito)))


def _coi_valori(lettura, valori):
    """G106: la lettura con i valori al loro posto; se i modi di metterli sono troppi, un pezzo per volta. None se lo sono anche così, in
    un pezzo che può diventare un ordine di git o gh."""
    testi = _con_i_valori_dentro(lettura, valori, _TETTO_COMBINAZIONI)
    if testi is None:
        testi = []
        for pezzo in filter(_nomi_in, _FINE_DI_UN_PEZZO.split(lettura)):
            nuovi = _con_i_valori_dentro(pezzo, valori, _TETTO_MONDI)
            if nuovi is None and _un_ordine(" ".join((pezzo, *(v for nome in _nomi_in(pezzo) for v in valori.get(nome, ()) if v)))):
                return None
            testi += nuovi or []
    scritti = [uno or altro for uno, altro in _FRA_APICI_O_NO.findall(lettura)] if any(None in letti for letti in valori.values()) else []
    scritti = [testo for testo in dict.fromkeys(scritti) if len(testo) < _FINESTRA_NEL_CODICE and "$" not in testo and _PARLA_DI_GIT.search(testo)]
    scritti += [_senza_apici(testo) for testo in _DATO_CON_TRE_SEGNI.findall(lettura) if "$" not in testo]
    return list(dict.fromkeys((*testi, *(nuovo for testo in testi for nuovo in _con_gli_ignoti(testo, valori, scritti)))))


def _giudica_i_codici(lettura, strade, ramo, ramo_di):
    """G106: il comando riletto con i valori anche dentro i testi che un altro programma fa partire."""
    scritte = dict.fromkeys((lettura, _dall_ambiente(lettura)))
    nomi = {nome for scritta in scritte for nome in _nomi_in(scritta) if nome not in _AMBIENTE and not nome.startswith("__annidato")}
    if not nomi or not _fa_partire_un_testo(lettura, strade):
        return None
    valori = {nome: _valori_da_mettere(nome, strade.stato) for nome in nomi}
    testi = [_coi_valori(scritta, valori) for scritta in scritte]
    if None in testi:
        return ("blocca", MOTIVO_CHIARO)
    testi = [testo for testo in dict.fromkeys(itertools.chain(*testi)) if testo != lettura and _ne_parla(testo)]
    testi = dict.fromkeys((*testi, *(_STAMPA_E_BASTA.sub(lambda m: m[1] or m[2] or "", testo) for testo in testi)))
    ricevuti = list(dict.fromkeys(ricevuto for testo in testi for ricevuto in _come_lo_riceve(testo)))
    # solo i comandi vietati: di quello che resta oscuro hanno già detto le letture di prima
    if any(_invio_da_allargare(re.sub(r"[\"'\\]", "", testo), dentro=True) for testo in ricevuti):
        return ("blocca", MOTIVO_CHIARO)
    motivi = _vietati_nel_testo(ricevuti, ramo, ramo_di)
    if motivi or _gh_nel_testo(ricevuti):
        return ("blocca", MOTIVO_RETE_MAIN if MOTIVO_MAIN in motivi else MOTIVO_RETE)
    return _giudica_nel_codice(ricevuti, ramo, ramo_di)


# ---------------------------------------------------------------------------------------------------------------
# G107: la cartella da cui parte un comando scritto dentro un pezzetto di programma. Un salvataggio è vietato solo su un ramo
# principale: per saperlo serve la cartella, e le letture di prima davano al codice quella dove comincia il comando. Qui il codice si
# giudica mentre si legge il programma che lo lancia, nella cartella dove si è arrivati; e in quelle dove si sposta da solo. È una
# lettura in più: può solo fermare.
# ---------------------------------------------------------------------------------------------------------------
_TESTO_FRA_APICI = r"[\"']([^\"'\n]*)[\"']"
# dove va il codice: `cd x`, `env -C x` (un testo per la shell); `os.chdir("x")`, `cwd="x"`, `{cwd: "x"}` (un valore del linguaggio)
_SI_SPOSTA_LA_SHELL = re.compile(r"(?<![\w.$/-])(?:cd|pushd)(?:[ \t]+-[LPe@-]+)*[ \t]+([^\s;&|()\"']+|%s)|(?<![\w.$/-])env[ \t][^;&|\n]*?(?:-C|--chdir)[ \t=]*([^\s;&|()\"']+|%s)"
                                 % ((_TESTO_FRA_APICI.replace("(", "(?:"),) * 2))
_SI_SPOSTA_IL_CODICE = re.compile(rf"(?:\bf?chdir\b[\"']?\s*(?:\(|=>?|:)?|\bcwd\b[\"']?\s*(?:=>?|:|,))\s*(?:{_TESTO_FRA_APICI}\s*(?=[,;)}}\]\n]|$))?")


def _dove_va_il_codice(testo):
    """G107: le cartelle dove il codice dice di andare; None per una che non si legge."""
    testo = re.sub(r"(?<!\\)\\+([\"'])", r"\1", testo)
    for trovato in _SI_SPOSTA_LA_SHELL.finditer(testo):
        cartella = re.sub(r"[\"']", "", trovato[1] or trovato[2])
        yield None if re.search(r"[${}%`*?\[]", cartella) else cartella
    for trovato in _SI_SPOSTA_IL_CODICE.finditer(testo):
        yield trovato[1] or None


def _testi_del_codice(parole, segmento, stato):
    """G107: i testi che questo programma può far partire: le sue parole, quello che riceve, i file scritti da questo stesso comando."""
    nome, punto = _nome_del_programma(parole), parole[0] in ("source", ".")
    if nome in _SOLO_TESTO and not punto:
        return []
    scritte, corpi = [_valore_scritto(p, stato) for p in parole], stato["corpi"]
    testi = [*segmento["ingressi"], *(corpi if segmento["testo_incorporato"] else ())]
    testi += [] if punto else [" ".join(parole[1:]), " ".join(scritte[1:])]
    suoi = {_file(p) for p in (*scritte, *segmento["letti"])} | {("file", f) for f in _FILE_LETTI_DA_SOLI.get(nome, ())}
    riceve = segmento["da_pipe"] and _come_esegue(parole, segmento, stato) == "tutto"
    if riceve or not stato["strade"].file_con_testo.isdisjoint(suoi):
        testi += [*stato["strade"].testi_scritti, *corpi]
    return testi


def _dove_parte_il_codice(testi, stato):
    """G107: lo `stato` con tutte le cartelle da cui il codice può far partire un comando: quella di adesso e quelle dove va da solo.
    None se è solo quella dove comincia il comando: l'hanno già guardata le letture di prima."""
    dove = stato["dove"]
    vie, nuove = dove.get("vie", (".",)), []
    for cartella, da in itertools.product(dict.fromkeys(c for testo in testi for c in _dove_va_il_codice(testo)), vie):
        nuove += (None,) if cartella is None else _vie_di_una_parola(cartella, stato, da, dove)
    if not nuove and vie == (".",):
        return None
    tutte = _poche((*vie, *nuove))
    rami = (_ForseMain("main") if via is None else stato["ramo_di"](via) for via in tutte if via is None or _c_e(via, dove))
    return {**stato, "dove": {**dove, "vie": tutte}, "ramo": _piu_delicato([stato["ramo"], *rami])}


def _giudica_il_codice_da_qui(parole, segmento, stato, profondita):
    """G107: il codice lanciato da questo programma, giudicato nella cartella dove parte."""
    nome = _nome_del_programma(parole)
    if "strade" not in stato or not stato["ramo_di"] or nome in (*_SORVEGLIATI, "eval"):
        return None
    testi, della_shell = _testi_del_codice(parole, segmento, stato), _e_shell(nome) or parole[0] in ("source", ".")
    if _shell_con_testo(parole):  # il testo di `sh -c` è già letto; quello che ha dopo (`$0`, `$1`) può diventare un codice
        testo, della_shell = _comando_della_shell(parole[1:]), False
        testi = parole[parole.index(testo) + 1:]
    testi = [testo for testo in dict.fromkeys(testi) if _ne_parla(testo)]
    if della_shell:  # si legge come fa la shell
        return _primo_fermo(testi, _copia_dello_stato(stato), profondita)
    posto = _dove_parte_il_codice(testi, stato) if testi else None
    return _giudica_i_testi_da_qui(testi, posto) if posto else None


def _giudica_i_testi_da_qui(testi, stato):
    """G107: i comandi vietati in quei testi, con i valori al loro posto, nel ramo e nelle cartelle di `stato`."""
    ramo_di, letti = _ramo_di_qui(stato), []
    for testo in dict.fromkeys(letto for scritto in testi for letto in (scritto, _dall_ambiente(scritto))):
        valori = {nome: _valori_da_mettere(nome, stato) for nome in _nomi_in(testo) if nome not in _AMBIENTE and not nome.startswith("__annidato")}
        con_i_valori = _coi_valori(testo, valori) if valori else [testo]
        if con_i_valori is None:
            return ("blocca", MOTIVO_CHIARO)
        letti += [testo, *con_i_valori]
    ricevuti = list(dict.fromkeys(ricevuto for testo in dict.fromkeys(letti) if _ne_parla(testo) for ricevuto in _come_lo_riceve(testo)))
    motivi = _vietati_nel_testo([*ricevuti, *map(_elenco_disteso, ricevuti)], stato["ramo"], ramo_di)
    if motivi:
        return ("blocca", MOTIVO_RETE_MAIN if MOTIVO_MAIN in motivi else MOTIVO_CARTELLA if MOTIVO_CARTELLA in motivi else MOTIVO_RETE)
    return _giudica_nel_codice(ricevuti, stato["ramo"], ramo_di)


def _ne_parla(testo):
    """Il testo, letto così com'è, nomina git, gh o i ganci (anche con virgolette in mezzo), o ha un pezzo variabile."""
    pulito = re.sub(r"[\"'\\]", "", testo).lower()
    return any(p in pulito for p in ("git", "gh", "hook")) or _DINAMICO.search(testo) is not None


def _forse_interessa(comando):
    """Vale la pena leggerlo: ne parla com'è scritto o (K98c) con i segni scritti a lettere tradotti: in un codice `\\x67it` è
    `git`. È la stessa domanda di `_rete_con_le_lettere_tradotte`, che ferma solo un testo che ne parla."""
    unito = re.sub("[\"']", "", _righe_incollate(comando))  # G89: `gi\⏎t` è `git`
    return _ne_parla(comando) or _ne_parla(unito) or _ne_parla(_con_le_lettere_tradotte(unito))


def _forse_senza_nomi(comando):
    """G57d: quanti pezzi del comando possono cancellare dei file senza scriverne i nomi."""
    return len(re.findall("-delete|xargs", re.sub(r"[\"'\\]", "", _righe_incollate(comando))))


def _solo_senza_nomi(giudizi, pezzi):
    """G57d: un comando che non parla di git: del suo giudizio conta solo la regola sulle cancellazioni senza nomi. Con più
    `pezzi` di quel tipo un altro fermo può averla nascosta: vale anche lui. K98c: si guardano tutti i `giudizi`, non solo il
    primo: un altro fermo, arrivato prima, non prende il posto di quella regola per poi essere buttato via."""
    return next((fermo for fermo in giudizi if pezzi > 1 or fermo[1].startswith(MOTIVO_SENZA_NOMI)), None)


def da_evento(evento):
    comando = comune.campo(evento, "command")
    cwd = evento.get("cwd") or "."
    dove = _da_dove_parte(evento.get("cwd"))
    # G57c: nella cartella del lucchetto, o delle impostazioni di git (`~/.config/git`), basta `rm pre-push`
    delicata = dove["git"] or dove["ganci"] or _FILE_CONFIG.search(os.path.join(cwd, "config"))
    interessa, senza_nomi = _forse_interessa(comando) or delicata, _forse_senza_nomi(comando)
    if not (interessa or senza_nomi):
        return None

    @functools.cache  # G57c: la stessa cartella si chiede a git una volta sola (`env -C a …` ripetuto trecento volte)
    def ramo_di(cartella):
        return comune.git(os.path.join(cwd, os.path.expanduser(cartella)), "rev-parse", "--abbrev-ref", "HEAD")

    giudizi = _giudizi(comando, ramo_di("."), ramo_di, dove)
    if not interessa:
        return _solo_senza_nomi(giudizi, senza_nomi)
    risultato = next(giudizi, None)
    if risultato and _lontano_dal_lucchetto(comando, cwd, lambda c: decidi(c, ramo_di("."), ramo_di, dove)):
        risultato = None
    copia_fuori = _cambia_la_copia_fuori(comando)
    if copia_fuori and risultato and risultato[1].startswith(MOTIVO_SENZA_NOMI):  # la frase più precisa delle due
        risultato = copia_fuori
    return risultato or copia_fuori or _lucchetto_rotto(comando, cwd)


# G57c: due forme semplici dove si può sapere che il lucchetto non c'entra. Il comando dev'essere TUTTO qui, su una riga
# sola, senza niente prima né dopo e senza altri segni della shell: un pezzo in più e resta il giudizio severo.
_PAROLE_SEMPLICI = r"(?:[ \t]+[\w.][\w./~^@-]*)+"
_CARTELLA_SEMPLICE = r"[\w./][\w./-]*"
_PRENDE_DA_UN_COMMIT = re.compile(
    rf"[ \t]*(?:cd[ \t]+(?P<cd>{_CARTELLA_SEMPLICE})[ \t]*&&[ \t]*)?git(?:[ \t]+-C[ \t]+(?P<in>{_CARTELLA_SEMPLICE}))?[ \t]+"
    rf"(?:(?:checkout|reset)[ \t]+(?P<commit>[\w][\w./~^@-]*)|restore[ \t]+(?:-s[ \t]+|--source=)(?P<da>[\w][\w./~^@-]*))[ \t]+--(?P<file>{_PAROLE_SEMPLICI})[ \t]*")
_GIRO_SEMPLICE = re.compile(
    rf"[ \t]*for[ \t]+(?P<nome>[a-z]|file)[ \t]+in(?P<valori>{_PAROLE_SEMPLICI})[ \t]*;[ \t]*do[ \t]+"
    r"(?P<corpo>git[ \t]+(?:checkout|restore|reset)(?:[ \t]+(?:[\w./~^@=-]+|\$\w+|\$\{\w+\}|\"\$\w+\"|\"\$\{\w+\}\"))+)[ \t]*;[ \t]*done[ \t]*")
_MASSIMO_GIRI = 50


def _lontano_dal_lucchetto(comando, cwd, giudica):
    """G57c (nota 4 del giudizio 1098): vero se un comando fermo non può toccare il lucchetto: un giro su nomi di file scritti per
    esteso, che è libero scritto un comando per volta, o dei file presi da un commit che non lo contiene lì dove si lavora."""
    giro = _GIRO_SEMPLICE.fullmatch(comando)
    if giro:
        valori, nome = giro["valori"].split(), giro["nome"]
        uno = re.compile(rf"\"?\$(?:{nome}\b|\{{{nome}\}})\"?")
        return len(valori) <= _MASSIMO_GIRI and giudica("; ".join(uno.sub(v, giro["corpo"]) for v in valori)) is None
    preso = _PRENDE_DA_UN_COMMIT.fullmatch(comando)
    if not preso:
        return False
    file = preso["file"].split()
    if giudica(comando[:preso.start("file")] + " a.md") is not None:  # fermo per un'altra ragione
        return False
    # `cd l/..`: la shell torna alla cartella scritta prima di `l`, il disco a quella dove porta il collegamento `l`
    arrivo = os.path.join(cwd, preso["cd"] or ".")
    if os.path.realpath(arrivo) != os.path.realpath(os.path.normpath(arrivo)):
        return False
    dove = os.path.join(arrivo, preso["in"] or ".")
    commit = preso["commit"] or preso["da"]
    # quello che arriva dal commit e quello che c'è adesso (`restore` toglie i file che il commit non ha)
    nomi = [comune.git(dove, "-c", "core.fsmonitor=false", *lista, "--", *file)
            for lista in (("ls-tree", "-r", "--full-name", "--name-only", commit), ("ls-files", "--full-name"))]
    return all(nomi) and not any(_FILE_GANCI.search(n) for elenco in nomi for n in elenco.split("\n"))


# G57b: qui un comando o un pezzo di comando finisce, anche dentro `$(…)` e apici inversi
_FINE_DI_UN_PEZZO = re.compile(r"[;&|\n`]|[<>]\(")
_IN_CARTELLA_GIT = re.compile(r"(?:^(?:-\w*f)?|/)\.git(?![\w-])", re.I)
# `-delete>/dev/null`, `2>&1`, `</dev/ptmx`: dove va o da dove arriva il testo non è una parola del comando
_DOVE_VA_IL_TESTO = re.compile(r"(?:(?<!\S)\d+)?(?:>>|<>|[<>])(?![<>(])[|&]?[ \t]*[^\s;&|()<>]*")
# Programmi che leggono, cercano o salvano un testo: se cominciano loro, `install_git_hooks.sh fuori` è solo nominato
_NOMINANO_SOLTANTO = {"git", "gh", "grep", "egrep", "fgrep", "rg", "echo", "printf", "cat", "head", "tail", "less", "wc", "ls",
                      "diff", "shellcheck", "chmod"}


# Quello che `find` accetta PRIMA dei posti da cui parte, su Linux e sul Mac: dopo si leggono ancora posti
_PRIMA_DEI_POSTI = re.compile(r"-[EHLPXdsxf]+|-[OD].*|--")
_NOMINA_UN_POSTO = {"-path", "-ipath", "-wholename", "-iwholename", "-regex", "-iregex", "-samefile"}
_POSTO_DELLA_COPIA = re.compile(r"\.git\W+(?:hooks|conf)|hooks\W+casa", re.I)


def _cancella_nella_cartella_git(parole):
    """G57b: `find .git … -delete`: conta da dove `find` parte, non un `.git` che il comando dice di saltare.

    G57c: conta anche un posto della copia che il comando sceglie per nome (`-path`), se non dice di saltarlo."""
    if "-delete" not in parole:
        return False
    posti = None  # vero mentre leggiamo i posti da cui `find` parte (una lettura sola: un testo lungo non deve rallentare)
    negato = prima = ""
    for parola in parole:
        if posti and _IN_CARTELLA_GIT.search(parola):
            return True
        if posti is not None and prima in _NOMINA_UN_POSTO and negato not in ("!", "-not") and _POSTO_DELLA_COPIA.search(parola):
            return True
        if os.path.basename(parola) == "find":
            posti = True
        elif posti and parola[0] == "-" and not _PRIMA_DEI_POSTI.fullmatch(parola):
            posti = False
        negato, prima = prima, parola
    return False


def _e_il_programma(parola, dopo):
    """Il nome per esteso, o con un segno jolly che lo può coprire (`install_git_h*.sh`): un `*` da solo è un elenco."""
    nome, cambia = os.path.basename(parola), dopo in ("fuori", "dentro")
    if "install_git_hooks" in parola:
        return cambia or dopo[0] in "$*?[{"
    return (cambia and len(re.sub(r"[*?]", "", nome)) > 3 and any(c in nome for c in "*?[")
            and (len(nome) > 100 or fnmatch.fnmatchcase("install_git_hooks.sh", nome)))  # un nome lunghissimo non si confronta: lento


def _lancia_la_copia(parole, esegue):
    """G57b: `install_git_hooks.sh` con `fuori`, `dentro` o una parola che non si legge."""
    if not esegue and os.path.basename(parole[0]) in _NOMINANO_SOLTANTO:
        return False
    return any(_e_il_programma(p.lower(), dopo.lower()) for p, dopo in zip(parole, parole[1:]))


def _cambia_la_copia_fuori(comando):
    """G57b: la copia del lucchetto fuori dal progetto la mette e la toglie Titolare dal Terminale, mai una sessione.
    Qui si fermano le forme scritte in chiaro; il programma stesso si rifiuta a chi non ha un Terminale. Senza argomenti
    resta libero."""
    pulito = re.sub(r"[\"'\\]", "", _righe_incollate(comando))
    if not re.search("install_git_hooks|-delete|dentro|fuori", pulito, re.I):
        return None
    esegue = _ha_esecutore(pulito)
    for testo in dict.fromkeys((pulito, _DOVE_VA_IL_TESTO.sub(" ", pulito))):  # due letture: vale la più severa
        for pezzo in _FINE_DI_UN_PEZZO.split(testo.replace("$(", " $ ; ").replace("`", " $ ;")):
            parole = [p for p in (p.lstrip("({").rstrip(")}") for p in pezzo.split()) if p]
            if parole and (_cancella_nella_cartella_git(parole) or _lancia_la_copia(parole, esegue)):
                return ("blocca", MOTIVO_COPIA_FUORI)
    return None


def _lucchetto_rotto(comando, cwd):
    """G57b: un comando che nomina un invio non parte se la copia del lucchetto fuori dal progetto manca o non è buona.

    Si guarda il progetto da dove parte il comando e quello di questo guardiano (il comando può spostarsi da solo)."""
    if "push" not in re.sub(r"[\"'\\]", "", _righe_incollate(comando)).lower():
        return None
    trovati = filter(None, map(lucchetto_fuori.guasto, dict.fromkeys((cwd, _RADICE))))
    return next((("blocca", frase) for _, frase in trovati), None)


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
