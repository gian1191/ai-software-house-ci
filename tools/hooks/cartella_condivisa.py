#!/usr/bin/env python3
"""Hook PreToolUse (Edit, Write, NotebookEdit, Bash): niente modifiche nel checkout condiviso.

Per Edit, Write e NotebookEdit guarda il file. Per Bash (ordini B77 e G56) legge il comando e ferma quello che agisce
sulla cartella condivisa o su un suo file fuori da `work/` e `runs/`: `rm`, `rmdir`, `mv`, `unlink`, `cp`, `ln`,
`install` e `rsync` verso di lei, `touch`, `truncate`, `chmod`, `chown`, `chgrp`, `sed -i`, `dd of=`, `find` con `-delete` o con
`-exec` di un programma che non solo legge, Python che cancella o scrive, `>` e `tee` verso un suo file (anche con gli
argomenti dati da `xargs`), e git che scrive (`checkout`, `reset`, `clean`, `stash`, `commit`, `merge`, `rebase`,
`restore`, `switch`, `rm`, `mv`, `cherry-pick`, `revert`, `am`, `apply`, `branch -D` e simili, `worktree remove`,
`pull` senza `--ff-only`) quando lavora lì (`git -C`, `--git-dir`, `--work-tree`, `GIT_DIR`, `GIT_WORK_TREE`, un `cd`,
`pushd` o `popd` nella stessa riga, o la cartella corrente). Le letture passano.
Per git sono cartelle di lavoro a sé `work/<tema>` e `runs/<sessione>/worktree` (le cartelle di lavoro della casa):
lì git lavora libero. Il resto di `runs/` per git è la cartella condivisa: un git lanciato lì cambia lei.

La riga si legge con gli attrezzi di tools/comandi_distruttivi_regola.py (testi incorporati, `bash -c`, virgolette,
`env`, `sudo`, `xargs`, variabili davanti al comando), senza copiarli; qui si tolgono anche `builtin` e `timeout`.
In più (ordine G57e) un comando lanciato da un altro programma si legge anche con le opzioni proprie di quel programma e
nella cartella che lui sceglie, con la lettura di `comune.passa_il_lanciatore` che usa pure main_protetto e con l'elenco
`LONTANI` della regola dei comandi (`_comandi_lanciati`): questa lettura si aggiunge a quella di sempre e può solo fermare.
Dall'ordine K96d la stessa lettura vale per ogni comando, senza i rinvii che ha accanto; conosce anche i programmi di
`PIU_LONTANI`, le opzioni di `OPZIONI_LUNGHE`, quello che lancia `find -exec` e `install`; e un `$(…)` si guarda anche dalla
cartella dove lo porta uno spostamento (`_tocca_dentro`). Un percorso che non si legge, senza un programma davanti, ferma
solo chi è nella cartella condivisa.
Dall'ordine K98f una seconda lettura (`_Modelli`) guarda gli stessi comandi e ferma quelli che cambiano orchestrator.py o un
modello di `usa_la_casa` in una cartella di lavoro del progetto, se non è dichiarato in `.claude/collegamento-minimo.txt`.
Risponde solo quando la prima lascia passare. Quando un percorso si legge a metà, conta se la parte scritta nomina il file.
Dall'ordine K99c, se le letture lasciano passare, c'è il controllo dopo (`_controllo_dopo`): non legge come è scritto il comando,
guarda se nella cartella di lavoro un file protetto è già cambiato senza permesso. Se è così il lavoro non si consegna.
I comandi si spezzano a `;`, `|`, `&`, `(` fuori dalle virgolette. Poi, nel dubbio, si guardano anche spezzati dentro
le virgolette (`su -c '…'`, `git rebase -x '…'`, un alias di git con `!`), tranne il testo del messaggio di git
(`-m`, `--message` di `commit`, `merge`, `tag`, `stash`, `notes`): un messaggio di commit non apre un comando.
Il messaggio si guarda lo stesso, nel dubbio, se davanti a git c'è `eval`, `sudo -s`, `sudo -i` o una variabile
(rileggono la riga), se nel pezzo resta un `$(…)` o un accento grave che non si legge, o se prima del comando di git
c'è un'opzione sconosciuta.
Una parola iniziale che è solo una variabile vuota o che non si legge sparisce, come fa la shell (`${X:-} rm …`).
`~`, `~utente`, `~+`, `~-`, `$HOME`, `${X:-riserva}` e le variabili scritte nella riga o nell'ambiente si sciolgono.
La riga si guarda due volte e si ferma se una delle due ferma: una volta seguendo ogni `cd`, `pushd` e `popd` (con
`$PWD` e `$OLDPWD`), e una volta restando nella cartella di prima. Restando, si segue un `cd` solo nel caso buono, in
cui la shell lo fa di certo (ordine G56, quinto riparo, `_cd_sicuro`): il pezzo è da solo `cd` o `pushd`, al più con
`builtin` davanti e `-P`, `-L`, `--`, e una sola meta scritta in chiaro che c'è sul disco; niente davanti (variabili,
assegnazioni, rinvii, `eval`, parole della shell); sta al primo livello della riga, fra l'inizio, `;`, `&&` o a capo e
`;`, `&&`, a capo o la fine (non fra tonde o graffe, non accanto a `|`, `||`, `|&`, non prima di un `&` solo); prima di
lui nella riga ci sono solo altri `cd` del caso buono; nessuno chiama `cd`, `pushd`, `popd` o `builtin` una funzione o
un alias. Prima di tutto vale la regola severa (nono riparo, `_spostamenti_buoni`), decisa sul testo grezzo prima di
ogni pulizia: dall'inizio della riga fino allo spostamento ci sono solo righe vuote o di commento e spostamenti del
caso buono (`cd` con al più `-P`, `-L`, `--`; `pushd` senza opzioni; una meta di lettere e cifre ASCII e `./@,:+-`),
separati da `;`, `&&` o a capo. In ogni altro caso si resta dove si era.
`$'…'` si legge come lo legge la shell; `a{b,c}` diventa `ab ac`; `$(…)` e gli accenti gravi si guardano anche
dentro; `>|` vale come `>`. La cartella condivisa si trova con git (`--git-common-dir`) partendo da questo file e
dalla cartella corrente, mai da un percorso scritto a mano.
Nel dubbio (un percorso o una cartella che non si legge) si ferma se si è nella cartella condivisa o se la riga la
nomina; un percorso letto solo all'inizio (`~/$X`, `~/Ai-*`) conta per tutto quello che può esserci dentro. Una
variabile che non ha valore da nessuna parte, usata da sola dopo `>`, non è un dubbio: lì la shell non scrive niente.
Maiuscole e minuscole non contano per dire se un percorso è nella cartella condivisa (sul Mac `~/ai-software-house`
è la stessa cartella); per `work/` e `runs/` invece contano, così nel dubbio si ferma.

tools/comandi_distruttivi_regola.py si carica solo quando arriva un comando: se è rotto, le modifiche ai file
restano controllate e il comando è fermato con la frase di `comune.fermo` (uscita 2), mai lasciato passare.
"""
import ast
import bisect
import fnmatch
import functools
import glob
import hashlib
import itertools
import os
import pwd
import re
import shlex
import subprocess
import sys
import warnings
from contextlib import suppress

_QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _QUI)
sys.path.insert(0, os.path.dirname(os.path.dirname(_QUI)))
import comune

regola = None  # tools/comandi_distruttivi_regola.py, caricato da _carica_regola() solo per i comandi
usa_la_casa = None  # tools/hooks/usa_la_casa.py, caricato insieme: dice quali file sono dei modelli e quali sono dichiarati

MOTIVO = ("Questa è la cartella condivisa: non si modifica. Crea la tua cartella di lavoro con "
          "tools/session_sync.sh start <tema> e lavora lì.")
MOTIVO_COMANDO = ("La cartella condivisa non si tocca: questo comando la cancella, la sposta o la cambia (anche nel "
                  "dubbio, se un percorso non si legge). Lavora nella tua cartella: tools/session_sync.sh start <tema>.")
LIBERI = ("runs/", "work/")
FILE_LIBERI = ("work", "runs")
GIT_LIBERI = ("work",)
GIT_CHE_SCRIVE = {"checkout", "reset", "clean", "stash", "commit", "merge", "rebase", "restore", "switch", "pull",
                  "rm", "mv", "cherry-pick", "revert", "am"}
_GIT_CON_VALORE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--attr-source",
                   "--shallow-file", "--super-prefix"}
_GIT_SENZA_VALORE = {"-p", "-P", "--paginate", "--no-pager", "--bare", "--no-replace-objects", "--no-lazy-fetch",
                     "--no-optional-locks", "--no-advice", "--literal-pathspecs", "--glob-pathspecs",
                     "--noglob-pathspecs", "--icase-pathspecs", "--exec-path"}
_GIT_CON_UGUALE = _GIT_CON_VALORE | {"--exec-path", "--list-cmds"}
_GIT_SOLO_GUARDA = {"--check", "--stat", "--numstat", "--summary"}
_GIT_CON_MESSAGGIO = {"commit", "merge", "tag", "stash", "notes"}
_MESSAGGIO_DOPO = re.compile(r"--message|-[a-zA-Z]*m")
_MESSAGGIO_ATTACCATO = re.compile(r"--message=.*|-[a-ln-zA-Z]*m.+", re.S)  # G90: la prima `m` dopo le lettere
_BRANCH_CAMBIA = re.compile(r"--(?:delete|move|copy|force)|-[abeg-ln-zABE-LN-Z]*[dDmMcCf][a-zA-Z]*")
_VARIABILE = re.compile(r"\$(__g\d+g|\w+)")
_ASSEGNA = re.compile(r"([A-Za-z_]\w*)=(.*)", re.S)
_INCERTO = re.compile(r"[$`*?\[]")
_SOSTITUZIONE = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
_TRA_APICI = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")
_DOLLARO_GRAFFA = re.compile(r"\$\{([^{}]*)\}")
_GRAFFA = re.compile(r"(\w+)(?:(:?)([-=?+])(.*))?", re.S)
_ALLARGA = re.compile(r"([^\s;&|(){}<>'\"`]*)\{([^{}\s'\"]*,[^{}\s'\"]*|[^{}\s'\".]+\.\.[^{}\s'\".]+)\}"
                      r"([^\s;&|(){}<>'\"`]*)")
_ESCAPE_C = re.compile(r"\\(x[0-9A-Fa-f]{1,2}|u[0-9A-Fa-f]{1,4}|U[0-9A-Fa-f]{1,8}|[0-7]{1,3}|c.|.)", re.S)
_ESCAPE_SEMPLICI = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t",
                    "v": "\v"}
_SOLA = " \t\n;&|()"
_PILA = re.compile(r"[+-]\d+")
_SOLO_VARIABILE = re.compile(r"\$([A-Za-z]\w*)")
_UNA_VARIABILE = re.compile(r"\$(?:__g\d+g|[A-Za-z_]\w*)")
_NON_LETTO = re.compile(r"\$\(|`")
_CARICA = re.compile(r"(?:^|[\s;&|(])(?:source|\.|eval)\s")
_SUDO_SHELL = re.compile(r"-[a-hj-rt-zA-Z]*[is][a-zA-Z]*|--shell|--login")  # `sudo -s`/`-i` passano la riga a una shell
_CD_OPZIONI = {"-P", "-L", "--"}
# La regola severa (ordine G56, nono riparo): sul testo grezzo, dall'inizio della riga fino allo spostamento compreso
_RIGA_VUOTA = re.compile(r"[ \t]*(?:#[^\n\\]*)?\n")  # una riga vuota o di commento (senza barre)
_SPOSTA_BUONO = re.compile(r"[ \t]*(?:builtin[ \t]+)?(?:cd(?:[ \t]+(?:-P|-L|--))*|pushd)[ \t]+"
                           r"[\w./@,:][\w./@,:+-]*[ \t]*", re.ASCII)
_SEPARA_BUONO = re.compile(r";(?![;&|])|&&(?![&|])|\n")
_IN_CHIARO = re.compile(r"[\w./@,:][\w./@,:+-]*", re.ASCII)  # niente `$`, `~`, `*`, virgolette, barre, graffe
_NON_ASCII = re.compile(r"[^\x21-\x7e \t\n]")  # spazi strani (U+00A0, \v, \r, ...): per la shell non separano
_PRIMA_BUONA = ("", ";", "\n", "&&")  # il segno prima di un `cd` del caso buono
_DOPO_BUONA = ("", ";", "\n", "&&")
_DOPPI = ("&&", "||", "|&", "&|", ";;", ";&", ";|")
_RIDEFINISCE = re.compile(r"\balias\b|(?:^|[\s;&|({])(?:function\s+)?(?:cd|pushd|popd|builtin)\s*\(\s*\)"
                          r"|\bfunction\s+(?:cd|pushd|popd|builtin)\b")
_FUNZIONE_ESPORTATA = re.compile(r"BASH_FUNC_(?:cd|pushd|popd|builtin)(?:%%|\(\))")
_TIMEOUT_CON_VALORE = ("-s", "-k", "--signal", "--kill-after")
_CON_VALORE = {"touch": {"-t", "-r", "-d", "-A"}, "truncate": {"-s", "-r", "--size", "--reference"},
               "sed": {"-e", "-f", "-l", "--expression", "--file"}}
_MODO = re.compile(r"-[rwxXst]+")
_FIND_OPZIONE = re.compile(r"-[HLPEXsxd]|-O\d*|-D")
_SOLO_LEGGE = {"cat", "echo", "printf", "ls", "grep", "head", "tail", "wc", "file", "stat", "du", "test", "true",
               "basename", "dirname", "realpath", "readlink", "md5", "md5sum", "shasum", "sha256sum"}
_PY_CAMBIA = re.compile(r"\b(?:rmtree|remove|removedirs|unlink|rmdir|rename|replace|truncate|write_text|write_bytes"
                        r"|chmod|move)\s*\(|\bopen\s*\([^)]*['\"][wax+]")
_PY_TESTO = re.compile(r"'((?:[^'\\]|\\.)*)'|\"((?:[^\"\\]|\\.)*)\"", re.S)
_GRAFFE = " graffe"  # nelle variabili: i `${…}` della riga, letti al momento in cui servono
SCONOSCIUTO = "$__non_si_legge"
_COPERTI = re.compile(r"\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"", re.S)  # le parti di una parola dove `>` è una lettera
_CANALE = re.compile(r"\d+|\{\w+\}")  # `2>`, `{v}>`
_DI_GIT = ("GIT_DIR", "GIT_WORK_TREE")
_MAI = re.compile(r"(?!)")
_IN_FONDO = 6  # testi dati a una shell da un programma che sceglie la cartella, uno dentro l'altro: oltre, fermo
_SEGNATO = re.compile(r"\$__non_si_legge_(\d+)_")  # al posto di un `$(…)`: il suo numero fra i testi di `_testi`
# I nomi di `_DI_GIT` in un testo dato a una shell: la regola dei comandi gli mette un finale, per non mescolarli con gli altri
_DI_GIT_LORO = re.compile(r"GIT_(?:DIR|WORK_TREE)(?:__prima|__fuori)*")
_DI_GIT_NON_DATE = tuple("$" + nome for nome in _DI_GIT)
_INSTALL_CARTELLE = re.compile(r"-[bCcDpsvZ]*d.*|--di[a-z]*", re.S)  # `install -d`: crea tutte le cartelle dette
_INSTALL_DENTRO = re.compile(r"-[bCcDpsvZ]*t(.*)|--t[a-z-]*(?:=(.*))?", re.S)  # `-t x`, `-Dtx`, `--target-directory=x`
_INSTALL_CON_VALORE = re.compile(r"-[bCcDpsvZ]*[fgmo]|--(?:group|mode|owner|suffix|strip-program)")
_CHIUDE_EXEC = (";", "+")


def decidi(percorso_relativo, e_worktree_collegato, ha_session_sync):
    if not ha_session_sync or e_worktree_collegato:
        return None
    if percorso_relativo.startswith(LIBERI):
        return None
    return ("blocca", MOTIVO)


def _carica_regola():
    global regola, usa_la_casa
    if regola is None:
        from tools.hooks import usa_la_casa as elenco
        from tools import comandi_distruttivi_regola
        regola, usa_la_casa = comandi_distruttivi_regola, elenco
    return regola


def _dentro(percorso, radice):
    percorso, radice = percorso.casefold(), radice.casefold()
    return percorso == radice or percorso.startswith(radice.rstrip(os.sep) + os.sep)


def _libero(parti, figli, per_git):
    """Vero se `parti` (dentro la cartella condivisa) sono una cartella di lavoro: `work/<tema>` e tutto `runs/` per
    i file; per git `work/<tema>` e `runs/<sessione>/worktree`, le cartelle di lavoro della casa (ordine G56)."""
    if per_git and parti[0] == "runs":
        return len(parti) > 2 and parti[2] == "worktree"
    return parti[0] in (GIT_LIBERI if per_git else FILE_LIBERI) and (len(parti) > 1 or figli)


def _protetto(luogo, radice, per_git=False, anche_sopra=False):
    """`luogo` è (percorso, figli): vero se tocca la cartella condivisa fuori dalle sue cartelle di lavoro.

    Con `figli` conta tutto quello che c'è dentro il percorso; con `anche_sopra` conta anche una cartella che
    contiene la cartella condivisa (cancellare o spostare `~` porta via anche lei)."""
    percorso, figli = luogo
    if (figli or anche_sopra) and _dentro(radice, percorso):
        return True
    if not _dentro(percorso, radice):
        return False
    parti = percorso.split(os.sep)[radice.rstrip(os.sep).count(os.sep) + 1:] or ["."]
    return not _libero(parti, figli, per_git)


def _casa(nome, variabili):
    """La cartella di `~nome`: `~` e `~utente` la casa, `~+` la cartella corrente, `~-` quella di prima; None se
    l'utente non c'è (allora la shell lascia la parola com'è)."""
    if nome == "" or nome in (variabili.get("USER"), variabili.get("LOGNAME")):
        return variabili.get("HOME", "")
    if nome in ("+", "-"):
        return variabili.get("PWD" if nome == "+" else "OLDPWD", SCONOSCIUTO)
    try:
        return pwd.getpwnam(nome).pw_dir
    except (KeyError, ValueError):
        return None


def _graffa(contenuto, variabili):
    """Il valore di `${contenuto}`: `${X}`, `${X:-riserva}`, `${X-riserva}`, `${X:=riserva}`, `${X:+altro}`.
    Una variabile che non c'è vale come non data; le altre forme (`${#X}`, `${X%y}`, `${X:?}`) non si leggono."""
    trovata = _GRAFFA.fullmatch(contenuto)
    if trovata is None:
        return SCONOSCIUTO
    nome, due_punti, segno, parola = trovata.groups()
    valore = variabili.get(nome)
    if segno is None:
        return "$" + nome if valore is None else valore
    data = valore is not None and (valore != "" or not due_punti)
    if segno == "+":
        return _espandi(parola, variabili) if data else ""
    if data:
        return valore
    return _espandi(parola, variabili) if segno in "-=" else SCONOSCIUTO


def _valore(trovato, variabili):
    graffa = variabili.get(_GRAFFE, {}).get(trovato.group(1))
    if graffa is not None:
        return _graffa(graffa, variabili)
    return variabili.get(trovato.group(1), trovato.group(0))


def _espandi(parola, variabili):
    if parola.startswith("~"):
        nome, barra, resto = parola[1:].partition("/")
        casa = _casa(nome, variabili)
        if casa is not None:
            parola = casa + barra + resto
    return _VARIABILE.sub(lambda trovato: _valore(trovato, variabili), parola)


def _luogo(parola, cwd, variabili):
    """(percorso assoluto, figli) della parola, None se non si legge niente.

    Se una parte non si legge (una variabile sconosciuta, `*`, `$(…)`), vale la cartella scritta prima di lei, con
    tutto quello che c'è dentro (figli=True)."""
    parola = _espandi(parola, variabili)
    incerto = _INCERTO.search(parola)
    figli = incerto is not None
    if figli:
        if incerto.start() == 0 and parola[0] in "$`":
            return None
        testa, barra, _ = parola[:incerto.start()].rpartition("/")
        parola = testa or barra or "."
    if cwd is None and not parola.startswith("/"):
        return None
    return os.path.realpath(os.path.join(cwd or "/", parola)), figli


def _ricorda(parole, variabili):
    """`X=…`, `export X=…` e `env X=…` all'inizio del comando: la variabile vale per il resto della riga."""
    i = 0
    while i < len(parole):
        parola = parole[i]
        trovata = _ASSEGNA.fullmatch(parola)
        if trovata is not None:
            variabili[trovata.group(1)] = _espandi(trovata.group(2), variabili)
        elif parola in ("export", "env") or parola.startswith("-"):
            i += parola in regola.LANCIATORI["env"]  # `env -u NOME`: anche NOME è dell'opzione
        else:
            return
        i += 1


def _redirezioni(pezzo):
    """Le parole dove scrivono `>`, `>>`, `2>`, `&>` (fuori dalle virgolette); `>&2` non scrive in un file."""
    parole = [trovata.group() for trovata in regola.PAROLA.finditer(pezzo)]
    for i, parola in enumerate(parole):
        segno = _TRA_APICI.sub(lambda trovato: "_" * len(trovato.group()), parola).find(">")
        if segno < 0:
            continue
        bersaglio = parola[segno + 1:].lstrip(">|") or (parole[i + 1] if i + 1 < len(parole) else "")
        if bersaglio and not bersaglio.startswith("&"):
            yield regola.PEZZO_DI_PAROLA.sub(regola._senza_apice, bersaglio)


def _non_data(parola, variabili, comando):
    """Vero se la parola è solo `$NOME` e NOME non ha valore da nessuna parte: né nell'ambiente né nella riga
    (`NOME=`, `read NOME`, `for NOME in`), e la riga non prende variabili da fuori (`source`, `.`, `eval`)."""
    trovata = _SOLO_VARIABILE.fullmatch(parola)
    return (trovata is not None and trovata.group(1) not in variabili and not _CARICA.search(comando)
            and re.search(r"(?<![$\w])" + trovata.group(1) + r"(?!\w)", comando) is None)


def _scritture(pezzo, dove, variabili, comando):
    """I luoghi dove scrivono le redirezioni del pezzo (G56: `> "$OUT"` con OUT mai data non è un dubbio)."""
    luoghi = []
    for parola in _redirezioni(pezzo):
        if not _non_data(parola, variabili, comando):
            luoghi.append((_luogo(parola, dove, variabili), False))
        elif dove is not None:
            luoghi.append(((dove, True), False))
    return luoghi


def _cp_destinazione(argomenti, da_sola_qui=False):
    """Dove scrivono `cp` e `ln`; `ln` con una parola sola scrive nella cartella corrente."""
    for i, parola in enumerate(argomenti):
        if parola == "-t" and i + 1 < len(argomenti):
            return [argomenti[i + 1]]
        if parola.startswith("--target-directory="):
            return [parola.split("=", 1)[1]]
    altri = [parola for parola in argomenti if not parola.startswith("-")]
    if da_sola_qui and len(altri) == 1:
        return ["."]
    return altri[-1:] if len(altri) > 1 else []


def _install(argomenti):
    """Dove scrive `install`: la cartella di `-t`, tutte quelle di `-d`, oppure l'ultima parola che non è un'opzione né il
    valore di un'opzione. `-S` ha un valore su Linux e non sul Mac: nel dubbio contano le ultime due parole."""
    parole, i = [], 0
    while i < len(argomenti):
        parola = argomenti[i]
        dentro = _INSTALL_DENTRO.fullmatch(parola)
        if dentro:
            return [dentro[1] or dentro[2] or "".join(argomenti[i + 1:i + 2])]
        if not parola.startswith("-"):
            parole.append(parola)
        i += 2 if _INSTALL_CON_VALORE.fullmatch(parola) else 1
    if any(_INSTALL_CARTELLE.fullmatch(parola) for parola in argomenti):
        return parole
    ultime = 2 if len(parole) > 2 and "-S" in argomenti else 1
    return parole[-ultime:] if len(parole) > 1 else []


def _argomenti(argomenti, con_valore=()):
    """Le parole che non sono opzioni né valori delle opzioni `con_valore`; dopo `--` tutte."""
    scelte, i = [], 0
    while i < len(argomenti):
        parola = argomenti[i]
        if parola == "--":
            return scelte + argomenti[i + 1:]
        if parola.startswith("-"):
            i += 2 if parola in con_valore else 1
            continue
        scelte.append(parola)
        i += 1
    return scelte


def _permessi(nome, argomenti):
    """I file di `chmod`, `chown` e `chgrp`: le parole dopo il modo o il proprietario (`-w` è un modo di chmod)."""
    parole = [parola for parola in argomenti
              if not parola.startswith("-") or nome == "chmod" and _MODO.fullmatch(parola)]
    return parole if any(parola.startswith("--reference") for parola in argomenti) else parole[1:]


def _sul_posto(argomenti):
    """Vero se `sed` cambia i file sul posto (`-i`, `-i.bak`, `-ni`, `--in-place`)."""
    return any(parola == "--in-place" or parola.startswith("--in-place=")
               or parola.startswith("-") and not parola.startswith("--") and "i" in parola[1:] for parola in argomenti)


def _rsync(argomenti):
    """Dove scrive `rsync`: la destinazione, e con `--remove-source-files` anche le cartelle di partenza."""
    altri = [parola for parola in argomenti if not parola.startswith("-")]
    if "--remove-source-files" in argomenti:
        return altri
    return altri[-1:] if len(altri) > 1 else []


def _parti_di_find(argomenti):
    """(cartelle di partenza di `find`, quello che c'è dopo)."""
    i = 0
    while i < len(argomenti) and _FIND_OPZIONE.fullmatch(argomenti[i]):
        i += 2 if argomenti[i] == "-D" else 1
    radici = []
    while i < len(argomenti) and not argomenti[i].startswith(("-", "(", "!", ")")):
        radici.append(argomenti[i])
        i += 1
    return radici, argomenti[i:]


def _find(argomenti):
    """`find` che cancella (`-delete`, o `-exec` di un programma che non solo legge): (cartelle di partenza, True)."""
    radici, resto = _parti_di_find(argomenti)
    lanciati = [resto[j + 1] for j, parola in enumerate(resto[:-1]) if parola in ("-exec", "-execdir", "-ok", "-okdir")]
    if "-delete" in resto or any(os.path.basename(programma) not in _SOLO_LEGGE for programma in lanciati):
        return radici or ["."], True
    return None


def _bersagli(parole):
    """(parole dei percorsi che il comando cambia, anche_sopra); None se il comando non cambia file."""
    nome, argomenti = os.path.basename(parole[0]), parole[1:]
    if nome in ("rm", "rmdir", "mv"):
        return [parola for parola in argomenti if not parola.startswith("-")], True
    if nome == "tee":
        return [parola for parola in argomenti if not parola.startswith("-")], False
    if nome in ("cp", "ln"):
        return _cp_destinazione(argomenti, nome == "ln"), False
    if nome == "install":
        return _install(argomenti), False
    if nome in ("touch", "truncate", "unlink"):
        return _argomenti(argomenti, _CON_VALORE.get(nome, ())), False
    if nome in ("chmod", "chown", "chgrp"):
        return _permessi(nome, argomenti), False
    if nome == "sed":
        return (_argomenti(argomenti, _CON_VALORE["sed"]), False) if _sul_posto(argomenti) else None
    if nome == "dd":
        return [parola[3:] for parola in argomenti if parola.startswith("of=")], False
    if nome == "rsync":
        return _rsync(argomenti), False
    if nome == "find":
        return _find(argomenti)
    return None


def _python(argomenti, comando, dove, radice, variabili):
    """Python che cancella o scrive (codice dopo `-c`, o dato da un testo incorporato): i testi fra virgolette del
    codice valgono come percorsi, e nel dubbio anche il nome della cartella condivisa scritto da qualche parte.
    Senza testi da leggere, un luogo che non si legge (None). Un programma in un file (`python x.py`) non si legge."""
    if "-c" in argomenti:
        codice = (argomenti[argomenti.index("-c") + 1:] or [""])[0]
    elif "-" in argomenti or not [parola for parola in argomenti
                                  if not parola.startswith("-") and not regola.REDIREZIONE.match(parola)]:
        codice = comando
    else:
        return []
    if not _PY_CAMBIA.search(codice):
        return []
    luoghi = [_luogo(testo, dove, variabili) for coppia in _PY_TESTO.findall(codice) for testo in coppia if testo]
    if os.path.basename(radice).casefold() in codice.casefold():
        luoghi.append((radice, False))
    return luoghi or [None]


def _cartella(parola, cwd, variabili):
    """La cartella dove porta `cd parola` o `git -C parola`; None se non si legge (anche `cd -`)."""
    luogo = None if parola == "-" else _luogo(parola, cwd, variabili)
    return luogo[0] if luogo and not luogo[1] else None


def _cd_bersaglio(argomenti):
    """La parola dove porta `cd` o `pushd`, senza le opzioni (`-P`, `-L`, `--`); `~` se non c'è."""
    for i, parola in enumerate(argomenti):
        if parola == "--":
            return argomenti[i + 1] if i + 1 < len(argomenti) else "~"
        if parola == "-" or not parola.startswith("-"):
            return parola
    return "~"


def _dalla_pila(comando, argomenti, dove, pila):
    """La cartella dopo `popd`, `pushd` da solo e `pushd`/`popd` con `+N` o `-N`, come la shell: la pila delle
    cartelle (`dirs`) è quella corrente più quelle messe da `pushd` nella riga. Se la shell dà errore (pila vuota,
    numero fuori dalla pila) si resta dove si è; le opzioni di `popd` (`-n`) non si leggono (None)."""
    cartelle = [dove] + pila[::-1]
    if len(cartelle) < 2:
        return dove
    if argomenti and _PILA.fullmatch(argomenti[0]):
        n = int(argomenti[0]) if argomenti[0][0] == "+" else len(cartelle) - 1 + int(argomenti[0])
        if not 0 <= n < len(cartelle):
            return dove
        cartelle = cartelle[:n] + cartelle[n + 1:] if comando == "popd" else cartelle[n:] + cartelle[:n]
    elif argomenti:
        return None
    elif comando == "popd":
        cartelle = cartelle[1:]
    else:
        cartelle[:2] = cartelle[1::-1]  # `pushd` da solo scambia le prime due
    pila[:] = cartelle[:0:-1]
    return cartelle[0]


def _sposta(parole, dove, variabili, pila):
    """La cartella corrente dopo `cd`, `pushd` o `popd` (None se non si legge); `$PWD` e `$OLDPWD` la seguono."""
    comando, argomenti = parole[0], parole[1:]
    if comando == "popd" or comando == "pushd" and (not argomenti or _PILA.fullmatch(argomenti[0])):
        nuova = _dalla_pila(comando, argomenti, dove, pila)
    else:
        parola = _cd_bersaglio(argomenti)
        if parola == "-":
            prima = variabili.get("OLDPWD", SCONOSCIUTO)
            nuova = os.path.realpath(prima) if prima.startswith("/") else None
        else:
            nuova = _cartella(parola, dove, variabili)
        if comando == "pushd":
            pila.append(dove)
    variabili["OLDPWD"], variabili["PWD"] = dove or SCONOSCIUTO, nuova or SCONOSCIUTO
    return nuova


def _git_scrive(comando, resto):
    if comando == "pull":
        return "--ff-only" not in resto
    if comando == "stash":
        return resto[:1] not in (["list"], ["show"])
    if comando == "apply":
        return "--apply" in resto or not _GIT_SOLO_GUARDA.intersection(resto)
    if comando == "branch":
        return any(_BRANCH_CAMBIA.fullmatch(parola) for parola in resto)
    if comando == "worktree":
        return resto[:1] == ["remove"]
    return comando in GIT_CHE_SCRIVE


def _git(parole, cwd, variabili):
    """I luoghi dove lavora un git che scrive (None se non si legge); [] se git solo legge."""
    altri = [_luogo(valore, cwd, variabili) for nome, valore in variabili.items()
             if _DI_GIT_LORO.fullmatch(nome) and (nome in _DI_GIT or valore not in _DI_GIT_NON_DATE)]
    dove, i = cwd, 1
    while i < len(parole) and parole[i].startswith("-"):
        nome, uguale, valore = parole[i].partition("=")
        if nome in _GIT_CON_VALORE and not uguale and i + 1 < len(parole):
            i, valore = i + 1, parole[i + 1]
        if nome == "-C":
            dove = _cartella(valore, dove, variabili)
        elif nome in ("--git-dir", "--work-tree"):
            altri.append(_luogo(valore, cwd, variabili))
        i += 1
    comando, resto = (parole[i], parole[i + 1:]) if i < len(parole) else ("", [])
    if not _git_scrive(comando, resto):
        return []
    return [None if dove is None else (dove, False)] + altri


def _dopo_timeout(argomenti):
    """Il comando lanciato da `timeout`: dopo le opzioni e la durata."""
    i = 0
    while i < len(argomenti) and argomenti[i].startswith("-"):
        i += 2 if argomenti[i] in _TIMEOUT_CON_VALORE else 1
    return argomenti[i + 1:]


def _vuota(parola, variabili):
    """Vero se la parola è solo una variabile (`$X`, `${X:-}`) che vale vuoto o non si legge: la shell la toglie e
    parte la parola dopo. Senza le variabili della riga (None) nel dubbio vale vuota."""
    if _UNA_VARIABILE.fullmatch(parola) is None:
        return False
    valore = "" if variabili is None else _espandi(parola, variabili)
    return valore == "" or "$" in valore


def _cd_ridefinito(comando, variabili):
    """Vero se nella riga o nell'ambiente `cd`, `pushd`, `popd` o `builtin` possono essere una funzione o un alias
    (`cd() { :; }`, `function cd`, `alias`, una funzione esportata `BASH_FUNC_cd%%`): allora non si sa cosa fanno."""
    return (_RIDEFINISCE.search(comando) is not None
            or any(_FUNZIONE_ESPORTATA.fullmatch(nome) for nome in variabili if isinstance(nome, str)))


def _cd_sicuro(pezzo, contorno, dove, variabili, comando):
    """Vero solo nel caso buono, in cui la shell fa il `cd` di certo e nella shell di adesso (ordine G56, quinto
    riparo): il pezzo, scritto così, è da solo `cd` o `pushd`, al più con `builtin` davanti e `-P`, `-L`, `--`, e una
    sola meta scritta in chiaro, senza `..`, che c'è sul disco e si può aprire. `contorno` sono i segni prima e dopo
    il pezzo (None se non si sanno): devono essere l'inizio, `;`, `&&`, a capo o la fine. Con `CDPATH` una meta che
    non comincia con `/` non si legge. Il pezzo ha solo caratteri ASCII stampabili, spazio, tabulazione e a capo:
    uno spazio strano (U+00A0, `\\v`, `\\r`, ...) per Python separa le parole e per la shell no (riparo dopo il
    quinto giudizio)."""
    if _NON_ASCII.search(pezzo):
        return False
    grezze = [trovata.group() for trovata in regola.PAROLA.finditer(pezzo)]
    grezze = grezze[1:] if grezze[:1] == ["builtin"] else grezze
    if (contorno is None or contorno[0] not in _PRIMA_BUONA or contorno[1] not in _DOPO_BUONA or dove is None
            or len(grezze) < 2 or grezze[0] not in ("cd", "pushd")
            or any(parola not in _CD_OPZIONI for parola in grezze[1:-1])):
        return False
    meta = grezze[-1]
    if (not _IN_CHIARO.fullmatch(meta) or ".." in meta.split("/") or _cd_ridefinito(comando, variabili)
            or variabili.get("CDPATH") and not meta.startswith("/")):
        return False
    nuova = os.path.realpath(os.path.join(dove, meta))
    return os.path.isdir(nuova) and os.access(nuova, os.X_OK)


def _spostamenti_buoni(comando):
    """La regola severa (ordine G56, nono riparo), decisa sul testo grezzo prima di ogni pulizia (graffe, apici,
    variabili): (spostamenti, fine). `spostamenti` sono i testi dei `cd` e `pushd` del caso buono che stanno nella
    parte iniziale della riga fatta solo di righe vuote o di commento e di spostamenti del caso buono, separati da
    `;`, `&&` o a capo; `fine` è dove finisce l'ultimo. Caso buono: `cd` (anche `builtin cd`) con al più `-P`, `-L` o
    `--`, oppure `pushd` (anche `builtin pushd`) senza opzioni, e una meta fatta solo di lettere e cifre ASCII e di
    `. / @ , : + -`; dopo la meta solo spazi, poi `;`, `&&`, a capo o la fine. Al primo pezzo che non combacia ci si
    ferma: da lì in poi nessuno spostamento si segue (`{,} && cd /usr`, `cd /usr {,}`, `pushd -P /usr`)."""
    spostamenti, fine, i = [], 0, 0
    while True:
        if i == 0 or comando[i - 1] != "&":  # dopo `&&` subito lo spostamento, senza righe vuote
            riga = _RIGA_VUOTA.match(comando, i)
            while riga:
                i = riga.end()
                riga = _RIGA_VUOTA.match(comando, i)
        sposta = _SPOSTA_BUONO.match(comando, i)
        if sposta is None:
            return spostamenti, fine
        separa = _SEPARA_BUONO.match(comando, sposta.end())
        if separa is None and sposta.end() < len(comando):
            return spostamenti, fine
        spostamenti.append(sposta.group().strip(" \t"))
        fine = sposta.end()
        if separa is None:
            return spostamenti, fine
        i = separa.end()


def _comando_vero(parole, variabili=None):
    """(parole del comando che parte davvero, se i suoi argomenti arrivano da `xargs`): oltre a quello che toglie
    la regola dei comandi distruttivi, anche `builtin`, `timeout` con le sue opzioni e la durata, e una variabile
    vuota o che non si legge."""
    da_xargs = False
    while True:
        vere = regola._senza_prefissi(parole)
        da_xargs = da_xargs or "xargs" in parole[:len(parole) - len(vere)]
        nome = os.path.basename(vere[0]) if vere else ""
        if vere and _vuota(vere[0], variabili):
            parole = vere[1:]
        elif nome == "builtin":
            parole = vere[1:]
        elif nome in ("timeout", "gtimeout"):
            parole = _dopo_timeout(vere[1:])
        else:
            return vere, da_xargs


def _senza_rinvii(pezzo):
    """Le parole del pezzo senza `>`, `2>&1`, `< file` e simili, anche attaccati (`sudo>/dev/null`), e senza le opzioni
    con un valore vuoto (`--prompt=`): quello che resta sono i programmi, le opzioni e i loro valori."""
    parole, salta = [], False
    for trovata in regola.PAROLA.finditer(pezzo):
        grezza = trovata.group()
        segno = re.search("[<>]", _COPERTI.sub(lambda coperto: "_" * len(coperto.group()), grezza))
        davanti = grezza[:segno.start()] if segno else grezza
        if not salta and davanti and not (segno and _CANALE.fullmatch(davanti)):
            parole.append(regola.PEZZO_DI_PAROLA.sub(regola._senza_apice, davanti).replace("\\_", " "))  # `env -S 'a\_b'`
        salta = segno is not None and regola.SOLO_REDIREZIONE.fullmatch(grezza[segno.start():]) is not None
    return [parola for parola in parole if not (parola.startswith("--") and parola.endswith("="))]


def _lanciatore(parola):
    """Il nome del programma che lancia il comando scritto dopo, None se non è fra quelli noti. Sul Mac i programmi di
    GNU hanno una `g` davanti: `genv` è `env`."""
    nome = regola._nome(parola).lower()
    if nome.startswith("g") and nome[1:] in comune.LANCIATORI:
        nome = nome[1:]
    elenchi = (comune.LANCIATORI, regola.LANCIATORI, regola.LONTANI, regola.PIU_LONTANI)
    return nome if any(nome in elenco for elenco in elenchi) else None


def _e_lunga(parola, lunghe):
    """Vero se `parola` è una delle opzioni `lunghe`, anche accorciata (`--max-a` per `--max-args`)."""
    return len(parola) > 2 and any(lunga.startswith(parola) for lunga in lunghe)


def _dopo_le_opzioni(parole, i, nome):
    """Dove comincia il comando lanciato da `parole[i]`, un programma degli elenchi della regola dei comandi."""
    i, lunghe = i + 1, regola.OPZIONI_LUNGHE.get(nome, ())
    while i < len(parole) and parole[i].startswith("-"):
        i += 2 if _e_lunga(parole[i], lunghe) or regola._vuole_la_parola_dopo(parole[i], nome) else 1
    return i + (nome in regola.PRIMA_UN_NUMERO)


def _opzione_lontana(parola, lettere, lunghe):
    """(opzione, valore attaccato) se `parola` è un'opzione con un valore di un programma di `PIU_LONTANI`, altrimenti None."""
    if parola.startswith("--"):
        scritta, _, valore = parola.partition("=")
        return next(((lunga, valore) for lunga in lunghe if _e_lunga(scritta, (lunga,))), None)
    trovata = re.fullmatch(rf"-[^{lettere}]*([{lettere}])(.*)", parola, re.S) if lettere else None
    return trovata and trovata.groups()


def _piu_lontano(parole, i, nome):
    """Come `comune.passa_il_lanciatore` per `flock`, `script`, `watch` e gli altri di `PIU_LONTANI` (ordine K96d): (dove
    comincia il comando, le cartelle che scelgono). Un testo per una shell (`script -c '…'`, `flock f -c '…'`, `watch '…'`)
    prende il posto del comando dentro `parole`, scritto come `sh -c '…'`."""
    lettere, lunghe, davanti, della_cartella, del_testo = regola.PIU_LONTANI[nome]
    cartelle, testo, i = [], "", i + 1
    while i < len(parole) and parole[i].startswith("-"):  # anche `sg - gruppo …`
        opzione, valore = _opzione_lontana(parole[i], lettere, lunghe) or ("", "")
        i += 1
        if opzione and not valore:
            valore, i = "".join(parole[i:i + 1]), i + 1
        cartelle += [valore] if opzione in della_cartella else []
        testo = valore if opzione in del_testo else testo
    i = min(i + davanti, len(parole))
    if parole[i:i + 1] in (["-c"], ["--command"]):
        testo = "".join(parole[i + 1:i + 2])
    elif nome in regola.SEMPRE_UN_TESTO:
        testo = " ".join(parole[i:])
    if testo:
        parole[i:] = ["sh", "-c", testo]
    return i + (parole[i:i + 1] == ["--"]), cartelle


def _dice_solo_dove(parole, i):
    """Vero per `command -v` e `command -V`: dicono dov'è il comando, non lo lanciano."""
    opzioni = itertools.takewhile(lambda parola: parola.startswith("-"), parole[i + 1:])
    return any("v" in parola.lower() for parola in opzioni)


def _passa_uno(parole, i, nome, variabili):
    """Se `parole[i]`, che si chiama `nome`, lancia il comando scritto dopo: (dove si va avanti a leggere, le cartelle che
    sceglie); altrimenti None."""
    if nome in regola.PIU_LONTANI:
        return _piu_lontano(parole, i, nome)
    if nome and nome not in comune.LANCIATORI:
        return _dopo_le_opzioni(parole, i, nome), []
    if parole[i] in ("-", "eval") or _vuota(parole[i], variabili):  # `env - git …`
        return i + 1, []
    return comune.passa_il_lanciatore(parole, i)


def _comando_lanciato(parole, variabili):
    """Il comando che parte davvero, letto un programma alla volta con le opzioni di ognuno (ordine G57e): (parole,
    cartelle che scelgono, variabili di git scritte in mezzo, se gli argomenti arrivano da `xargs`)."""
    parole, i, cartelle, di_git, da_xargs = list(parole), 0, [], {}, False
    while i < len(parole):
        if regola.ASSEGNAZIONE.match(parole[i]):
            variabile, _, valore = parole[i].partition("=")
            di_git.update({variabile: valore} if _DI_GIT_LORO.fullmatch(variabile) else {})
            i += 1
            continue
        nome = _lanciatore(parole[i])
        parole[i] = nome or parole[i]
        if nome == "command" and _dice_solo_dove(parole, i):
            return [], [], {}, False
        passo = _passa_uno(parole, i, nome, variabili)
        if passo is None:
            break
        da_xargs = da_xargs or nome == "xargs"
        i = passo[0]
        cartelle += passo[1][-1:]  # se un programma la sceglie due volte vale l'ultima
    return parole[i:], cartelle, di_git, da_xargs


def _con_i_valori(parole, variabili):
    """Le parole con le variabili da sole al posto del loro valore, spezzato agli spazi come fa la shell: una che vale
    vuoto, o che non si legge, sparisce (`sudo $X --user root git …`)."""
    lette = []
    for parola in parole:
        valore = _espandi(parola, variabili) if _UNA_VARIABILE.fullmatch(parola) else None
        lette += [parola] if valore is None else [] if "$" in valore else valore.split()
    return lette


def _lanciati_da_find(parole):
    """I comandi scritti dopo `-exec` e simili di `find`, con la prima cartella di partenza al posto di `{}`: (cartella dove
    parte, None se è quella di `find`, le parole). Quello che `find` cambia da solo lo legge già `_find`."""
    if os.path.basename(parole[0]) != "find":
        return
    radici, resto = _parti_di_find(parole[1:])
    radice, i = (radici or ["."])[0], 0
    while i < len(resto):
        i += 1
        if resto[i - 1] in regola.FIND_LANCIA:
            lanciate = list(itertools.takewhile(lambda parola: parola not in _CHIUDE_EXEC, resto[i:]))
            yield radice if resto[i - 1].endswith("dir") else None, [parola.replace("{}", radice) for parola in lanciate]
            i += len(lanciate)


def _ha_un_programma_davanti(parole):
    """Vero se fra le parole c'è un programma che ne lancia un altro; quelli di `PIU_LONTANI`, che sono anche parole comuni
    (`script`, `watch`), solo se sono la prima."""
    nomi = [_lanciatore(parola) for parola in parole]
    return any(nomi[:1]) or any(nome and nome not in regola.PIU_LONTANI for nome in nomi)


def _comandi_lanciati(pezzo, vere, dove, variabili, scritto):
    """I comandi che la lettura di sempre (`vere`) non vede o vede altrove, letti senza i rinvii: quelli dietro `sudo`, `env`,
    `timeout`, `setsid` e simili (ordine G57e), quelli di `find -exec`, e il comando stesso (ordine K96d: `cp a b 2>/dev/null`
    scrive in `b`). Con `scritto` il pezzo è un comando della riga e non un testo spezzato: lì `GIT` è `git`, come sul Mac.
    Dà (parole, cartella dove partono o None se non si legge, variabili, da `xargs`, se c'è un programma davanti: senza, un
    dubbio conta solo stando nella cartella condivisa)."""
    pulite = _senza_rinvii(pezzo)
    sciolte = _con_i_valori(pulite, variabili)
    da_leggere = [(dove, parole) for parole in [pulite] + ([sciolte] if sciolte != pulite else [])]
    while da_leggere:
        li, parole = da_leggere.pop(0)
        lanciate, cartelle, di_git, da_xargs = _comando_lanciato(parole, variabili)
        da_un_altro = _ha_un_programma_davanti(parole)
        gia_letta = parole is pulite and not da_un_altro and vere and regola._nome(vere[0]) in regola.SHELL
        if not lanciate or gia_letta:  # una shell con i suoi rinvii la legge bene la lettura di sempre
            continue
        lanciate[0] = lanciate[0].lower() if scritto else lanciate[0]
        for cartella in cartelle:
            li = _cartella(cartella, li, variabili)
        da_leggere += [(_cartella(da_qui, li, variabili) if da_qui else li, altre)
                       for da_qui, altre in _lanciati_da_find(lanciate)]
        if cartelle or di_git or lanciate != vere:
            yield lanciate, li, {**variabili, **di_git}, da_xargs, da_un_altro


def _sequenza(trovato):
    """Una sequenza di `$'…'` come la scioglie la shell: `\\n`, `\\x7e`, `\\176`, `\\u00e8`, `\\cA`, `\\'`."""
    testo = trovato.group(1)
    if testo[0] in "xuU":
        return chr(min(int(testo[1:], 16), 0x10FFFF))
    if testo[0] in "01234567":
        return chr(int(testo, 8))
    if testo[0] == "c" and len(testo) == 2:
        return chr(ord(testo[1]) & 31)
    return _ESCAPE_SEMPLICI.get(testo, testo)


def _fine_ansi(testo, i):
    """Dove si chiude il `$'…'` che comincia in `testo[i]`; None se non si chiude."""
    while i < len(testo):
        if testo[i] == "'":
            return i
        i += 2 if testo[i] == "\\" else 1
    return None


def _ansi_c(testo):
    """`$'…'` diventa un testo fra apici normale, con le sequenze già sciolte, e `$"…"` diventa `"…"`: solo fuori
    dalle virgolette, come fa la shell. Un `$'` che non si chiude resta com'è."""
    fuori, i, apice = [], 0, None
    while i < len(testo):
        c = testo[i]
        if apice is None and c == "$" and testo[i + 1:i + 2] == '"':
            i += 1
            continue
        if apice is None and c == "$" and testo[i + 1:i + 2] == "'":
            fine = _fine_ansi(testo, i + 2)
            if fine is None:
                fuori.append(testo[i:])
                break
            sciolto = _ESCAPE_C.sub(_sequenza, testo[i + 2:fine])
            if "'" in sciolto:
                sciolto = '"' + re.sub(r'(["\\$`])', r"\\\1", sciolto) + '"'
            else:
                sciolto = "'" + sciolto + "'"
            fuori.append(sciolto)
            i = fine + 1
            continue
        if c == "\\" and apice != "'":
            fuori.append(testo[i:i + 2])
            i += 2
            continue
        if c in "'\"" and apice in (None, c):
            apice = None if apice else c
        fuori.append(c)
        i += 1
    return "".join(fuori)


def _allarga(trovato):
    prima, dentro, dopo = trovato.groups()
    if "," not in dentro:
        return prima + "*" + dopo  # `{a..z}`: una serie, che vale come un asterisco
    # `{a,#b}` diventa `a #b`, ma per la shell quel `#` non apre un commento: con la barra davanti resta un `#`
    return " ".join((prima + parte + dopo).replace("#", "\\#") for parte in dentro.split(","))


def _nuova_graffa(trovato, graffe):
    nome = "__g%dg" % len(graffe)
    graffe[nome] = trovato.group(1)
    return "$" + nome


def _graffe(testo, graffe):
    """`${…}` diventa `$__gNg` (si legge quando serve, con le variabili di quel punto); `a{b,c}` diventa `ab ac`."""
    prima = None
    while prima != testo:
        prima = testo
        testo = _DOLLARO_GRAFFA.sub(lambda trovato: _nuova_graffa(trovato, graffe), testo)
    prima = None
    while prima != testo:
        prima = testo
        testo = _ALLARGA.sub(_allarga, testo)
    return testo


def _testi(comando, graffe):
    """Il comando e i comandi dentro `$(…)` e gli accenti gravi; al loro posto resta una parola che non si legge, con il
    numero del suo testo in questo elenco (`_SEGNATO`)."""
    testi, prima = [], None
    comando = _ansi_c(regola._senza_testi_incorporati(comando or ""))
    while prima != comando:
        prima = comando
        comando = _SOSTITUZIONE.sub(lambda t: testi.append(t.group(1) or t.group(2) or "")
                                    or f"{SCONOSCIUTO}_{len(testi)}_", comando)
    return [_graffe(testo, graffe).replace(">|", "> ") for testo in [comando] + testi]


def _da_sola(testo, i):
    """Vero se `{` o `}` in `testo[i]` è una parola da sola (un gruppo di comandi), non un pezzo di parola."""
    return (i == 0 or testo[i - 1] in _SOLA) and (i + 1 == len(testo) or testo[i + 1] in _SOLA)


def _separa(testo, i, pezzo):
    """Vero se `testo[i]` chiude un comando (fuori dalle virgolette)."""
    c = testo[i]
    return (c in ";|()\n`" or c == "&" and pezzo[-1:] not in ("<", ">") or c in "{}" and _da_sola(testo, i)
            or c == "$" and testo[i + 1:i + 2] == "(")


def _con_barra(pezzo):
    """Vero se l'ultimo carattere del pezzo ha davanti una barra che lo protegge: in `a\\ #` lo spazio è della parola
    e il `#` non apre un commento; in `a\\\\ #` le due barre sono una barra vera e lo spazio separa."""
    prima = pezzo[:-1]
    return (len(prima) - len(prima.rstrip("\\"))) % 2 == 1


def _taglia(testo):
    """(pezzi, segni): i comandi del testo e i segni che li separano, uno fra ogni due pezzi (`$(` per `$(`); segni
    None se un apice resta aperto. I comandi sono spezzati a `;`, `|`, `&`, `(`, `)`, `$(`, a capo e accento grave
    solo fuori dalle virgolette e dalle barre (un `;` o una `(` in un messaggio di commit non apre un comando); `{` e `}` solo quando
    sono parole da sole. Un `#` all'inizio di una parola apre un commento fino all'a capo (non dopo uno spazio con la
    barra davanti). Se un apice resta aperto, nel dubbio si spezza come prima, senza guardare le virgolette."""
    pezzi, segni, pezzo, apice, i = [], [], "", None, 0
    while i < len(testo):
        c = testo[i]
        if c == "\\" and apice != "'":
            pezzo, i = pezzo + testo[i:i + 2], i + 2
            continue
        if apice is not None:
            apice = None if c == apice else apice
        elif c in "'\"":
            apice = c
        elif c == "#" and pezzo[-1:] in ("", " ", "\t") and not _con_barra(pezzo):
            fine = testo.find("\n", i)
            i = len(testo) if fine < 0 else fine
            continue
        elif _separa(testo, i, pezzo):
            pezzi.append(pezzo)
            segni.append("$(" if c == "$" else c)
            pezzo, i = "", i + (2 if c == "$" else 1)
            continue
        pezzo += c
        i += 1
    return (regola.SEPARATORI.split(testo), None) if apice else (pezzi + [pezzo], segni)


def _posto_comando(parole):
    """Dove sta il comando di git (`commit`, `rebase`…) dopo le opzioni generali (`-C x`, `-c y=z`); None se prima
    c'è un'opzione che il guardiano non conosce (nel dubbio non si sa quale parola è il comando)."""
    i = 1
    while i < len(parole) and parole[i].startswith("-"):
        nome, uguale, _ = parole[i].partition("=")
        if not (parole[i] in _GIT_CON_VALORE | _GIT_SENZA_VALORE or uguale and nome in _GIT_CON_UGUALE):
            return None
        i += 2 if parole[i] in _GIT_CON_VALORE else 1
    return i


def _nel_dubbio(pezzo, vere, parole):
    """Vero se la shell può leggere il pezzo in un altro modo: davanti al comando c'è `eval`, `sudo -s`, `sudo -i` o una
    variabile (la riga si rilegge), o resta un `$(…)` o un accento grave che `_testi` non ha saputo tirare fuori."""
    davanti = vere[:len(vere) - len(parole)]
    return ("eval" in davanti or any(_UNA_VARIABILE.fullmatch(parola) for parola in davanti)
            or "sudo" in davanti and any(_SUDO_SHELL.fullmatch(parola) for parola in davanti)
            or _NON_LETTO.search(pezzo) is not None)


def _senza_messaggio(pezzo):
    """Il pezzo con il testo del messaggio di git (`-m …`, `-am …`, `-m…`, `--message …`, `--message=…` di `commit`,
    `merge`, `tag`, `stash`, `notes`) cambiato in `x`: un messaggio non si esegue mai. Ogni altro testo resta com'è,
    perché git ne esegue alcuni con la shell (`rebase -x '…'`, un alias con `!`, `submodule foreach '…'`)."""
    trovate = list(regola.PAROLA.finditer(pezzo))
    vere = [regola.PEZZO_DI_PAROLA.sub(regola._senza_apice, trovata.group()) for trovata in trovate]
    parole = _comando_vero(vere)[0]
    if not parole or os.path.basename(parole[0]) != "git" or _nel_dubbio(pezzo, vere, parole):
        return pezzo
    posto = _posto_comando(parole)
    if posto is None:
        return pezzo
    i = len(vere) - len(parole) + posto
    if i >= len(vere) or vere[i] not in _GIT_CON_MESSAGGIO:
        return pezzo
    nascoste, i = [], i + 1
    while i < len(vere) and vere[i] != "--":
        if _MESSAGGIO_DOPO.fullmatch(vere[i]):
            nascoste.append(i + 1)
            i += 1
        elif _MESSAGGIO_ATTACCATO.fullmatch(vere[i]):
            nascoste.append(i)
        i += 1
    for j in reversed([j for j in nascoste if j < len(trovate)]):
        pezzo = pezzo[:trovate[j].start()] + "x" + pezzo[trovate[j].end():]
    return pezzo


def _segno(pezzi, segni, j):
    """Il segno fra il pezzo `j` e il pezzo `j + 1`: due segni con in mezzo un pezzo vuoto sono uno solo (`&&`, `||`,
    `|&`)."""
    if j + 1 < len(segni) and pezzi[j + 1] == "" and segni[j] + segni[j + 1] in _DOPPI:
        return segni[j] + segni[j + 1]
    if j > 0 and pezzi[j] == "" and segni[j - 1] + segni[j] in _DOPPI:
        return segni[j - 1] + segni[j]
    return segni[j]


def _contorni(pezzi, segni):
    """Per ogni pezzo i segni (prima, dopo): `""` all'inizio e alla fine; None per tutti se un apice resta aperto."""
    if segni is None:
        return [None] * len(pezzi)
    return [("" if k == 0 else _segno(pezzi, segni, k - 1), "" if k == len(segni) else _segno(pezzi, segni, k))
            for k in range(len(pezzi))]


def _pezzi(testo):
    """I comandi del testo. Un comando che non è `cd` si guarda anche spezzato senza guardare le virgolette: un
    testo fra apici dato a un programma (`su -c '…'`, `ssh casa '…'`, `git rebase -x '…'`) nel dubbio può essere un
    comando. Per git prima si toglie solo il testo del messaggio (`_senza_messaggio`). Anche `cd` si guarda spezzato
    quando la shell può rileggerlo (`eval cd '…'`, un `$(…)` che non si legge).
    Dà (pezzo, contorno): i segni prima e dopo il pezzo (`_contorni`); None per i pezzi spezzati dentro le
    virgolette. I testi di `bash -c` vengono dopo la riga che li contiene: lì la catena di `_decidi` è già rotta."""
    for interno, per_tutti in regola._testi(testo):
        if per_tutti:
            pezzi, segni = _taglia(interno)
            contorni = _contorni(pezzi, segni)
            for pezzo, contorno in zip(pezzi, contorni):
                yield pezzo, contorno
                sotto = regola.SEPARATORI.split(_senza_messaggio(pezzo))
                vere = regola._parole_vere(pezzo)
                parole = _comando_vero(vere)[0]
                if len(sotto) > 1 and ((parole or [""])[0] not in ("cd", "pushd", "popd")
                                       or _nel_dubbio(pezzo, vere, parole)):
                    yield from ((pezzetto, None) for pezzetto in sotto)


def decidi_comando(comando, cwd, radice, variabili):
    """("blocca", MOTIVO_COMANDO) se il comando tocca la cartella condivisa `radice`, altrimenti None.

    Ogni `cd` nel dubbio vale in tutti e due i modi: la riga si guarda una volta restando nella cartella di prima
    (tranne il caso buono, `_cd_sicuro`, quando prima di lui ci sono solo altri `cd` del caso buono) e una volta
    seguendo ogni `cd`, e si ferma se la ferma una delle due.
    G57e: `&>` divide il comando in due (per `sh` è così); per bash e zsh no, quindi si guarda anche come `>`.
    G52: se la regola dei comandi esce da sola (`sys.exit`, anche con 0 o 1) è un errore, quindi un blocco."""
    try:
        _carica_regola()
        comando = comando or ""
        letture = dict.fromkeys((comando, comando.replace("&>", " >")))
        disco = _Disco(radice)
        trovati = []
        for testo, segui in itertools.product(letture, (False, True)):
            modelli = _Modelli(disco, comando)
            risposta = _decidi(testo, cwd, radice, {**variabili, _MODELLI: modelli}, segui)
            if risposta:
                return risposta
            trovati += [("blocca", modelli.trovato)] if modelli.trovato else []
        return next(iter(trovati), None)
    except SystemExit as uscita:
        raise RuntimeError("la regola dei comandi è uscita da sola") from uscita


def _luoghi_del_comando(parole, da_xargs, dove, variabili, comando, radice):
    """I luoghi che il comando cambia, lanciato nella cartella `dove`: (luogo o None se non si legge, modo)."""
    nome = os.path.basename(parole[0])
    if nome == "git":
        return [(luogo, "git") for luogo in _git(parole, dove, variabili)]
    if nome.startswith("python"):
        return [(luogo, True) for luogo in _python(parole[1:], comando, dove, radice, variabili)]
    trovati = _bersagli(parole)
    if trovati is None:
        return []
    bersagli, anche_sopra = trovati
    return ([(_luogo(parola, dove, variabili), anche_sopra) for parola in bersagli]
            + ([(None, anche_sopra)] if da_xargs else []))


def _toccata(luoghi, dove, radice, severo=True):
    """Vero se uno dei luoghi è nella cartella condivisa (nel dubbio, se ci si è dentro o in una cartella che la contiene);
    None se uno non si legge. Se non è `severo` il dubbio conta solo stando dentro la cartella condivisa."""
    incerto = False
    for luogo, modo in luoghi:
        incerto = incerto or luogo is None
        dubbio = luogo is None and dove is not None
        if dubbio and _protetto((dove, severo or _dentro(dove, radice)), radice, modo == "git"):
            return True
        if luogo is not None and _protetto(luogo, radice, modo == "git", modo is True):
            return True
    return None if incerto and severo else False


@functools.lru_cache(maxsize=64)
def _in_arrivo(comando):
    """I testi della riga che possono arrivare a una shell: quelli di `<<E` e `<<< '…'`, e quello che scrivono i comandi
    prima di un `|`. La regola dei comandi li cerca solo per le shell che riconosce, qui la shell è già stata trovata."""
    arrivano = []
    for lettore in regola._lettori(regola._separa_i_testi(comando, _MAI)[1]):
        arrivano += [testo for _, stringhe in lettore.comandi for testo in stringhe]
        for condotta in lettore.condotte:  # None è un gruppo (`{ …; } | bash`): lì può scrivere ogni comando della riga
            scrivono = lettore.comandi if None in condotta[:-1] else condotta[:-1]
            arrivano += [testo for uno in scrivono for testo in regola._scritti(uno)]
    return tuple(dict.fromkeys(arrivano))


def _tocca_da_li(lanciato, comando, radice, segui_sempre, profondita):
    """Come `_toccata`, per un comando di `_comandi_lanciati`. Se quel comando è una shell si leggono, da quella cartella,
    anche i testi che esegue (`env -C x bash -c '…'`, `sudo --user root bash <<< '…'`)."""
    parole, dove, variabili, da_xargs, da_un_altro = lanciato
    esito = _toccata(_luoghi_del_comando(parole, da_xargs, dove, variabili, comando, radice), dove, radice, da_un_altro)
    if esito:
        return esito
    testi = [*regola._testi_da_eseguire(parole, trap=False), *(_in_arrivo(comando) if regola._legge_l_ingresso(parole) else ())]
    if testi and profondita >= _IN_FONDO:
        return True
    for testo in testi:
        if _decidi(testo, dove or radice, radice, variabili, segui_sempre, profondita + 1):
            return True if dove else None
    return esito


def _intero(testo, testi):
    """Il testo con ogni `$(…)` rimesso al suo posto (`_testi` li tira fuori dal più interno)."""
    return _SEGNATO.sub(lambda trovato: "$(" + _intero(testi[int(trovato[1])], testi) + ")", testo)


def _tocca_dentro(pezzo, testi, cwd, dove, radice, variabili, segui_sempre, profondita):
    """Vero se uno dei `$(…)` del pezzo tocca la cartella condivisa da `dove`, la cartella dove lo fa partire uno spostamento
    (ordine K96d): la lettura di sempre li guarda solo da `cwd`. Una cartella che non si legge (None) qui non conta."""
    segnati = {int(numero) for numero in _SEGNATO.findall(pezzo)} if dove not in (None, cwd) else set()
    if segnati and profondita >= _IN_FONDO:
        return True
    return any(_decidi(_intero(testi[numero], testi), dove, radice, variabili, segui_sempre, profondita + 1)
               for numero in segnati)


# Ordine K98f: orchestrator.py e i modelli dei progetti nuovi in ogni cartella di lavoro. È una lettura a parte: guarda gli
# stessi comandi di quella di sempre, conta solo dopo di lei e solo per quei file, quindi può solo fermare.
PROGRAMMA = "orchestrator.py"
MOTIVO_PROGRAMMA = "È il programma principale della casa: "
MOTIVO_COPIA = " Se invece lavori su una copia fuori dal progetto, scrivi il suo percorso per intero."
_MODELLI = " modelli"  # nelle variabili: la lettura di quest'ordine
_IGNOTO = "\0"  # nei percorsi: un pezzo che non si legge
_PROVVISORIA = "/provvisoria-di-mktemp"  # al posto della cartella che crea `mktemp`: un nome che non c'è, fuori da ogni progetto
_POSTO = "\1"  # al posto di `{}` nei comandi di `find -exec`
_ARGOMENTO = re.compile(r"\"?(?:\{\}|\$(?:[0-9@*]|\{[0-9@*]\}))\"?")  # quello che una shell riceve da `find` o da `xargs`
_FOGLIO_GRANDE = 4_000_000  # lettere
_TANTI = 64  # quanti valori si guardano al massimo per una parola
_PROTETTI = (PROGRAMMA, "house-config.example.json", "templates/progetto_nuovo", "templates/progetto_nuovo/*",
             "*.plist.esempio", "*/*.plist.esempio")
_PEZZO_VARIABILE = re.compile(r"(\$__non_si_legge_\d+_|\$__g\d+g|\$\w+|\$[@*])")
_ESCE = re.compile(r">+[|&]?([^<>]*)")
_ALTRI_LINGUAGGI = ("deno", "node", "bun", "ruby", "perl")  # solo nomi da riconoscere: qui Node non si lancia
_ALTRI_SCRIVONO = re.compile(r"\b(?:write|append|copy|rename|unlink|truncate|rm|cp|mv)\w*\s*\(|\bopen\b[^;]*['\"][+]?[>wa]|\bunlink\b")
_LANCIA_PYTHON = ("uv", "poetry", "pipenv")
_ASSEGNA_O_AGGIUNGE = re.compile(r"([A-Za-z_]\w*)(\+?)=(.*)", re.S)
_DICHIARANO = {"export", "local", "declare", "readonly", "typeset"}
_NON_LETTI = re.compile(r"\$[\w@*#?!-]*|`")
_JOLLY = re.compile(r"[*?\[]")
_CD_INTERO = re.compile(r"\s*(?:cd|pushd)\s+(?:--\s+)?(?:[\w./~${}@,:+-]|\"[^\"`]*\"|'[^']*')+\s*", re.ASCII)
_RICORRE = re.compile(r"(?:^| )(?:-[a-zA-Z]*[rR]|--r)")
_IN_CATENA = ("&&", "|", "(")
_CONDOTTA = ("|", "|&")
_SED_SCRIVE = re.compile(r"(?:^|[\s;/}\d$])w\s*([^\s;}]+)")
_CERCA_NOMI = {"-name": False, "-iname": False, "-path": True, "-ipath": True, "-wholename": True, "-iwholename": True}
_PATCH_NOMI = re.compile(r"^(?:\+\+\+|---|\*\*\*|rename (?:from|to)|copy to|Index:|diff --git \S+) +([^\t\n]+)", re.M)
_APRE_UN_TESTO = re.compile(r"(?<!<)<<-?[ \t]*\\?['\"]?([A-Za-z_]\w*)")
_TESTO_SULLA_RIGA = re.compile(r"<<<\s*(\"[^\"]*\"|'[^']*'|[^\s;&|()]+)")
_ELENCO_DA_UN_COMANDO = re.compile(r"(?:<\s*<|<<<\s*\"?\$)\(([^()]*)\)")
_LEGGE_UN_ELENCO = re.compile(r"\b(?:xargs|read|done)\b")
_TOGLIE = re.compile(r"(\w+)(##?|%%?)([^$`]*)", re.S)  # `${f%.bak}`, `${f##*/}`
_NON_SI_CAMBIA = "/*?[\\$`"  # in `${f/.bak/}`: dove finisce il pezzo da cambiare
_CERCANO = {  # le ricerche che danno un elenco di file: le loro opzioni, come in `_CON_LE_LORO_OPZIONI`
    "grep": ("efmABCdD", ("--regexp", "--file", "--max-count", "--exclude", "--exclude-dir", "--include", "--exclude-from",
                          "--after-context", "--before-context", "--context"), ""),
    "rg": ("efgmABCEMTtjr", ("--regexp", "--file", "--glob", "--iglob", "--max-count", "--type", "--type-not"), ""),
    "fd": ("eEtd", ("--extension", "--exclude", "--type", "--max-depth"), ""),
    "ls-files": ("xX", ("--exclude", "--exclude-from"), ""),
}
_SOLO_I_NOMI = {"l", "L", "--files-with-matches", "--files-without-match", "--name-only", "--files"}
_QUASI_TUTTI = {"v", "L", "f", "--invert-match", "--files-without-match", "--file"}  # il testo cercato non dice quali file escono
_NON_SALVATI = {"d", "o", "m", "--deleted", "--others", "--modified"}  # `git ls-files`: non un file di Titolare com'è salvato
_SI_LEGGE_MALE = re.compile(r"\(\?|\)\\?[*?{]|\\[xuUNpPcQ0-9]")
_QUANTE_VOLTE = r"(?:\\?[*?+]|\\?\{[\d,]*\\?\})"  # `*`, `\?`, `+`, `{1,3}`, `\{2\}`
_PUO_MANCARE = re.compile(rf"\[[^\]]*\]{_QUANTE_VOLTE}*|\\?.{_QUANTE_VOLTE}+|{_QUANTE_VOLTE}|\\[a-zA-Z<>]", re.S)
_SCRITTO_COM_E = re.compile(r"[\w ,:;=/'\"-]+")
_DA_ALLARGARE = re.compile(r"\{(?:[^{}\s'\",]*,[^{}\s'\"]*|[^{}\s'\".]+\.\.[^{}\s'\".]+)\}")  # le graffe di `_ALLARGA`, da sole
_LEGGE_DA = re.compile(r"(?<!<)<\s*([^\s<>&|;()]+)")
_CON_LE_LORO_OPZIONI = {  # (lettere con un valore, opzioni lunghe con un valore, lettere con il valore solo attaccato)
    "cp": ("tS", ("--target-directory", "--suffix"), ""),
    "mv": ("tS", ("--target-directory", "--suffix"), ""),
    "ln": ("tS", ("--target-directory", "--suffix"), ""),
    "install": ("tmogfB", ("--target-directory", "--suffix", "--mode", "--owner", "--group", "--strip-program"), ""),
    "rsync": ("efTBM", ("--exclude", "--include", "--filter", "--exclude-from", "--include-from", "--files-from", "--rsh", "--chmod",
                        "--log-file", "--temp-dir", "--backup-dir", "--suffix", "--link-dest", "--out-format"), ""),
    "sed": ("efl", ("--expression", "--file", "--line-length"), "i"),
    "perl": ("eE", (), "iIMmFl0CDx"), "ruby": ("eIr", (), "iFKTWx0"),
    "sort": ("oktST", ("--output", "--key", "--field-separator", "--buffer-size", "--temporary-directory"), ""),
    "curl": ("oHdXuAbcDeEFKmPQrTUwxyYzC", ("--output",), ""), "wget": ("OoaiPtTwQUe", ("--output-document",), ""),
    "awk": ("vfFi", ("--include", "--file", "--assign", "--field-separator"), ""),
    "patch": ("odipYBDFgrVz", ("--output", "--directory", "--input", "--strip"), ""),
}
_USCITA = {"sort": ("o", "--output"), "curl": ("o", "--output"), "wget": ("O", "--output-document"), "patch": ("o", "--output")}
_COPIANO = ("cp", "mv", "ln", "install", "rsync")
_TUTTI_SCRITTI = ("sponge", "ed", "ex", "link")
_DI_GNU = {*_CON_LE_LORO_OPZIONI, "rm", "tee", "touch", "truncate", "unlink", "chmod", "chown", "chgrp", "dd", "find"}
_PY_OPZIONE_C = re.compile(r"-[bBdEhiIOPqsSuvx]*c")
_PY_MODULI = {"os", "shutil", "io", "codecs"}
_PY_SUL_PERCORSO = {"write_text", "write_bytes", "unlink", "touch", "rmdir", "chmod", "rename", "replace", "symlink_to", "hardlink_to"}
_PY_CON_ARGOMENTI = {"remove": (0,), "unlink": (0,), "rmtree": (0,), "truncate": (0,), "chmod": (0,), "rename": (0, 1),
                     "replace": (0, 1), "move": (0, 1), "link": (0, 1), "symlink": (0, 1), "copy": (1,), "copy2": (1,),
                     "copyfile": (1,), "copytree": (1,)}
_PY_LANCIA = {"run", "call", "check_call", "check_output", "Popen", "system", "popen", "getoutput"}
_PY_UGUALI = {"str", "abspath", "realpath", "expanduser", "fspath", "resolve", "absolute", "sorted", "list", "set", "tuple"}
_PY_UNISCE = {"Path", "PurePath", "PosixPath", "join", "joinpath", "glob", "iglob", "rglob"}


def _opzioni_di(parola, corte, lunghe, attaccate):
    """Le opzioni scritte in una parola, come (nome, valore): nell'ultima il valore è None quando è la parola dopo."""
    if parola.startswith("--"):
        scritta, uguale, valore = parola.partition("=")
        intera = next((lunga for lunga in lunghe if lunga == scritta or len(scritta) > 4 and lunga.startswith(scritta)), None)
        return [(intera or scritta, None if intera and not uguale else valore)]
    unite = re.fullmatch(rf"-([^{corte}{attaccate}]*)(?:([{corte}{attaccate}])(.*))?", parola, re.S)
    semplici, ultima, valore = unite.groups() if unite else ("", None, "")
    return [(lettera, "") for lettera in semplici] + ([(ultima, valore or (None if ultima in corte else ""))] if ultima else [])


def _letta(nome, argomenti):
    """([(opzione, valore)], le altre parole) di un comando di `_CON_LE_LORO_OPZIONI` o di `_CERCANO`, con le lettere unite (`-rt x`)."""
    sue = _CON_LE_LORO_OPZIONI.get(nome) or _CERCANO[nome]
    opzioni, altri, i = [], [], 0
    while i < len(argomenti):
        parola, i = argomenti[i], i + 1
        if parola == "--":
            return opzioni, altri + argomenti[i:]
        if not parola.startswith("-") or parola == "-":
            altri.append(parola)
            continue
        trovate = _opzioni_di(parola, *sue)
        if trovate and trovate[-1][1] is None:
            trovate[-1], i = (trovate[-1][0], "".join(argomenti[i:i + 1])), i + 1
        opzioni += trovate
    return opzioni, altri


def _senza_programma(nome, opzioni, altri):
    """I file di `sed`, `perl`, `ruby` e `awk`: tutte le parole, tranne il testo del programma se non sta in un'opzione."""
    altri = altri[1:] if altri[:1] == [""] else altri  # `sed -i ''` del Mac
    dato = {"sed": ("e", "f", "--expression", "--file"), "awk": ("f", "--file")}.get(nome, ("e", "E"))
    return altri if any(opzione in dato for opzione, _ in opzioni) else altri[1:]


def _scritti_da(nome, argomenti):
    """Le parole dei file che il comando scrive, esclusi quelli che copiano, spostano o cancellano."""
    if nome in _TUTTI_SCRITTI:
        return _argomenti(argomenti)
    if nome not in _CON_LE_LORO_OPZIONI:
        trovati = None if nome in ("rm", "rmdir", "find") else _bersagli([nome, *argomenti])
        return trovati[0] if trovati else []
    opzioni, altri = _letta(nome, argomenti)
    scritti = [valore for opzione, valore in opzioni if opzione in _USCITA.get(nome, ())]
    if nome == "patch":
        return scritti + altri[:1]
    if nome == "sed":
        programma = [valore for opzione, valore in opzioni if opzione in ("e", "--expression")] or [p for p in altri if p][:1]
        scritti += [file for testo in programma for file in _SED_SCRIVE.findall(testo)]
    sul_posto = any(opzione in ("i", "--in-place") if nome != "awk" else valore == "inplace" for opzione, valore in opzioni)
    return scritti + (_senza_programma(nome, opzioni, altri) if sul_posto else [])


def _uscite(pezzo):
    """Come `_redirezioni`, ma tutte quelle di una parola (`>a>b`), senza quello che è attaccato dopo (`>a<b`), e con `>& file`."""
    parole = [trovata.group() for trovata in regola.PAROLA.finditer(pezzo)]
    for n, parola in enumerate(parole):
        coperta = _COPERTI.sub(lambda coperto: "_" * len(coperto.group()), parola)
        for uscita in _ESCE.finditer(coperta):
            attaccata = parola[uscita.start(1):uscita.end(1)]
            bersaglio = attaccata or ("" if coperta[uscita.end():] else "".join(parole[n + 1:n + 2]))
            if not ("&" in uscita.group() and re.fullmatch(r"\d*-?", bersaglio)):
                yield regola.PEZZO_DI_PAROLA.sub(regola._senza_apice, bersaglio)


def _elenchi(comando):
    """Gli elenchi scritti nella riga per `xargs` o per un ciclo con `read`: le parole di `<<E` e di `<<< …`, e i comandi di
    `< <(…)` e di `<<< "$(…)"`."""
    righe, parole, letta, dove = comando.split("\n"), [], 0, {}
    for n, riga in enumerate(righe):
        dove.setdefault(riga.strip(" \t'\""), []).append(n)
    for n, riga in enumerate(righe, 1):
        for fine in _APRE_UN_TESTO.findall(riga) if _LEGGE_UN_ELENCO.search(riga) else ():
            posti = dove.get(fine, [])
            arriva = (posti[bisect.bisect_left(posti, n):] or [len(righe)])[0]
            parole += righe[max(n, letta):arriva]  # una riga si legge una volta sola
            letta = max(letta, arriva)
    per_lui = [trovato for schema in (_TESTO_SULLA_RIGA, _ELENCO_DA_UN_COMANDO) for trovato in schema.finditer(comando)
               if _LEGGE_UN_ELENCO.search(comando[comando.rfind("\n", 0, trovato.start()) + 1:trovato.start()])]
    parole += [trovato[1].strip("\"'") for trovato in per_lui if trovato.re is _TESTO_SULLA_RIGA]
    return list(dict.fromkeys(" ".join(parole).split())), [trovato[1] for trovato in per_lui if trovato.re is _ELENCO_DA_UN_COMANDO]


def _tolto(valore, segno, schema):
    """`${X%schema}`, `${X%%…}`, `${X#…}`, `${X##…}`: il valore senza il pezzo in fondo o in testa che somiglia allo schema."""
    schema, tagli = schema.replace('"', "").replace("'", ""), range(len(valore) + 1)
    if segno[0] == "%":
        tagli = tagli if segno == "%%" else reversed(tagli)
        return next((valore[:n] for n in tagli if fnmatch.fnmatchcase(valore[n:], schema)), valore)
    tagli = tagli if segno == "#" else reversed(tagli)
    return next((valore[n:] for n in tagli if fnmatch.fnmatchcase(valore[:n], schema)), valore)


def _nome_prima(comando, fine):
    """Il nome scritto subito prima del posto `fine`, saltando gli spazi; vuoto se non c'è."""
    while fine and comando[fine - 1].isspace():
        fine -= 1
    inizio = fine
    while inizio and (comando[inizio - 1].isalnum() or comando[inizio - 1] in "_-"):
        inizio -= 1
    return comando[inizio:fine]


def _funzioni(comando):
    """I nomi delle funzioni che la riga definisce (`nome() {`), letti un segno alla volta: il tempo cresce come la riga."""
    nomi, posto = set(), comando.find("()")
    while posto >= 0:
        dopo = posto + 2
        while comando[dopo:dopo + 1].isspace():
            dopo += 1
        if comando[dopo:dopo + 1] == "{":
            nomi.add(_nome_prima(comando, posto))
        posto = comando.find("()", dopo)
    return nomi - {""}


def _cambio(graffa):
    """(nome, pezzo da cambiare, pezzo nuovo) di `${f/.bak/}` e `${f//a/b}`; None se la graffa non è scritta così."""
    nome, _, resto = graffa.partition("/")
    resto = resto[1:] if resto.startswith("/") else resto
    lungo = next((n for n, segno in enumerate(resto) if segno in _NON_SI_CAMBIA), len(resto))
    vecchio, nuovo = resto[:lungo], resto[lungo:]
    if not lungo or not nome or not all(segno.isalnum() or segno == "_" for segno in nome) or "$" in nuovo or "`" in nuovo:
        return None
    return nome, vecchio, nuovo[1:] if nuovo.startswith("/") else nuovo


def _cartella_di(valore):
    """`dirname valore` come lo dice la shell: di un nome solo è `.`, e le barre in fondo non contano."""
    sopra = valore.rstrip("/").rpartition("/")[0].rstrip("/")
    return sopra or ("/" if valore.startswith("/") else ".")


def _nome_di(valore, suffisso=""):
    """`basename valore suffisso` come lo dice la shell: senza le barre in fondo; un suffisso uguale al nome resta."""
    nome = valore.rstrip("/").rpartition("/")[2] or valore[:1]
    return nome[:-len(suffisso)] if suffisso and nome.endswith(suffisso) and nome != suffisso else nome


def _puo_trovare(schemi, testo):
    """Vero se una ricerca di `schemi` può trovare qualcosa in `testo` (già in minuscolo): guarda solo i pezzi che ci devono
    essere per forza, senza lanciare la ricerca. Nel dubbio è vero."""
    for schema in schemi or [""]:
        for uno in re.split(r"\\?\||\n", "" if _SI_LEGGE_MALE.search(schema) else schema):
            if all(pezzo in testo for pezzo in _SCRITTO_COM_E.findall(_PUO_MANCARE.sub(_IGNOTO, uno).casefold())):
                return True
    return False


class _Ricerca:
    """Che cosa può elencare una ricerca: `grep -rl x .`, `git grep -l x`, `rg -l x`, `git ls-files '*.py'`, `fd x`.
    `valori` dà i testi che una parola può valere: un testo cercato o un filtro sui nomi che non si legge non toglie niente."""

    def __init__(self, nome, argomenti, valori):
        self.nome, (opzioni, altri) = nome, _letta(nome, argomenti)
        scritte = {opzione for opzione, _ in opzioni}
        self.elenca = not scritte & _NON_SALVATI if nome == "ls-files" else nome == "fd" or bool(scritte & _SOLO_I_NOMI)
        self.al_contrario = bool(scritte & {"v", "--invert-match"})
        self.precisa = not scritte & {"x", "w", "f", "--line-regexp", "--word-regexp", "--file"}
        cercati = [valore for opzione, valore in opzioni if opzione in ("e", "--regexp") and nome != "fd"]
        if not cercati and nome != "ls-files" and "--files" not in scritte:
            cercati, altri = altri[:1], altri[1:]
        self.cercati = [valore for cercato in cercati for valore in valori(cercato)]  # tutto quello che può valere
        self.scritti = [cercato for cercato in cercati if re.fullmatch(r"[\w .-]+", cercato)]  # per `-v`: i nomi scritti com'è
        self.dove, self.quasi_tutti = altri, bool(scritte & _QUASI_TUTTI)
        nomi = [(valori(valore.lstrip("!")), opzione in ("--exclude", "E") or valore.startswith("!")) for opzione, valore in opzioni
                if opzione in ("--include", "--exclude", "E", "g", "--glob") and (valore or nome != "fd")]  # `fd -g` da solo non è un filtro
        if nome == "fd":
            nomi += [(valori("*." + valore), False) for opzione, valore in opzioni if opzione in ("e", "--extension")]
        self.solo = [schema.replace(_IGNOTO, "*") for schemi, fuori in nomi if not fuori for schema in schemi]
        self.tranne = [schemi[0] for schemi, fuori in nomi if fuori and len(schemi) == 1 and _IGNOTO not in schemi[0]]

    def nome_giusto(self, relativo):
        """Vero se il file passa i filtri sul nome (`--include`, `--exclude`, `-g`, `fd -e py`)."""
        def uno_di(schemi):
            return any(_somiglia(nome, schema) for schema in schemi for nome in (relativo, os.path.basename(relativo)))
        return (not self.solo or uno_di(self.solo)) and not uno_di(self.tranne)

    def filtra(self, elencati):
        """I file che restano dopo `… | grep x` o `… | grep -v x`. Con `-v` si toglie solo un nome scritto com'è."""
        if self.dove or self.elenca:
            return elencati
        if not self.al_contrario:
            return [file for file in elencati if self.quasi_tutti or _puo_trovare(self.cercati, file.casefold())]
        return [file for file in elencati if not any(scritto in os.path.basename(file) for scritto in self.scritti if self.precisa)]


def _cartelle_di_lavoro(radice):
    """Le cartelle di lavoro (worktree) del progetto `radice`, dalla più interna: le legge nei fogli di git, senza lanciarlo."""
    trovate = []
    for foglio in glob.glob(os.path.join(glob.escape(radice), ".git", "worktrees", "*", "gitdir")):
        with suppress(OSError, UnicodeError), open(foglio, encoding="utf-8") as aperto:
            trovate.append(os.path.dirname(os.path.realpath(os.path.join(os.path.dirname(foglio), aperto.read().strip()))))
    return sorted(trovate, key=len, reverse=True)


def _somiglia(nome, schema):
    return fnmatch.fnmatchcase(nome.casefold(), schema.casefold().replace("[^", "[!"))


def _cerca_il_file(gruppo, scritto, e_cartella):
    """Vero se `find` con le condizioni di `gruppo` (quelle fra due `-o`) può trovare `scritto`, il percorso come lo dice lui."""
    if "-prune" in gruppo or "-empty" in gruppo:
        return False
    for i, parola in enumerate(gruppo[:-1]):
        negata = gruppo[i - 1:i] in (["!"], ["-not"])
        if parola in _CERCA_NOMI:
            trovato = _somiglia(scritto if _CERCA_NOMI[parola] else os.path.basename(scritto), gruppo[i + 1])
        elif parola == "-type":
            trovato = ("d" if e_cartella else "f") in gruppo[i + 1]
        else:
            continue
        if trovato == negata:
            return False
    return True


class _PythonLetto:
    """I percorsi che un programma Python scrive, letti dal suo testo senza lanciarlo; `_IGNOTO` dove non si leggono."""

    def __init__(self, codice):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")  # `"\$"` in un programma di altri: l'avviso non interessa
            self.albero = ast.parse(codice)
        self.nomi, self.cartelle = {}, []  # i valori dei nomi, e dove va `os.chdir`
        self.scritti, self.copie, self.lanciati = [], [], []
        coppie = [coppia for nodo in ast.walk(self.albero) for coppia in self._assegnati(nodo)]
        for _ in range(3):  # un nome può venire da un altro nome
            for nome, valore in coppie:
                self.nomi[nome] = list(dict.fromkeys(self.nomi.get(nome, []) + self.valori(valore)))[:_TANTI]
            for nome in self.nomi:
                self.nomi[nome] = [valore for valore in self.nomi[nome] if valore != _IGNOTO] or [_IGNOTO]

    @staticmethod
    def _assegnati(nodo):
        if isinstance(nodo, ast.Assign):
            bersagli, valore = nodo.targets, nodo.value
        elif isinstance(nodo, (ast.AnnAssign, ast.NamedExpr)):
            bersagli, valore = [nodo.target], nodo.value
        elif isinstance(nodo, (ast.For, ast.comprehension)):
            bersagli, valore = [nodo.target], nodo.iter
        else:
            return []
        return [(bersaglio.id, valore) for bersaglio in bersagli if isinstance(bersaglio, ast.Name) and valore is not None]

    def _uniti(self, parti, fra=""):
        scelte = itertools.product(*(self.valori(parte) for parte in parti))
        return [os.path.join(*scelta) if fra else "".join(scelta) for scelta in itertools.islice(scelte, _TANTI)]

    def valori(self, nodo):
        """I testi che l'espressione può valere."""
        if isinstance(nodo, ast.Constant):
            return [nodo.value] if isinstance(nodo.value, str) else [_IGNOTO]
        if isinstance(nodo, ast.Name):
            return self.nomi.get(nodo.id, [_IGNOTO])
        if isinstance(nodo, (ast.List, ast.Tuple, ast.Set)):
            return [valore for elemento in nodo.elts for valore in self.valori(elemento)][:_TANTI] or [_IGNOTO]
        if isinstance(nodo, ast.JoinedStr):
            return self._uniti([parte.value if isinstance(parte, ast.FormattedValue) else parte for parte in nodo.values])
        if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, (ast.Add, ast.Div)):
            return self._uniti([nodo.left, nodo.right], "/" if isinstance(nodo.op, ast.Div) else "")
        return self._di_chiamata(nodo) if isinstance(nodo, ast.Call) else [_IGNOTO]

    def _di_chiamata(self, nodo):
        nome, di_chi = self._chi(nodo)
        if nome in ("getcwd", "cwd") or nome in ("Path", "PurePath") and not nodo.args:
            return ["."]
        if nome in _PY_UGUALI:
            return self.valori(nodo.args[0] if nodo.args else di_chi)
        if nome in _PY_UNISCE:
            da_un_percorso = nome in ("joinpath", "glob", "rglob") and not (isinstance(di_chi, ast.Name) and di_chi.id == "glob")
            parti = [di_chi, *nodo.args] if da_un_percorso else nodo.args
            parti = [*parti[:-1], ast.Constant("**"), *parti[-1:]] if nome == "rglob" else parti
            return self._uniti(parti, "/") if parti else [_IGNOTO]
        return [_IGNOTO]

    @staticmethod
    def _chi(nodo):
        """(nome della funzione, quello che le sta davanti) di una chiamata."""
        if isinstance(nodo.func, ast.Attribute):
            return nodo.func.attr, nodo.func.value
        return (nodo.func.id, None) if isinstance(nodo.func, ast.Name) else ("", None)

    @staticmethod
    def _da_modulo(di_chi):
        """Vero per `open(…)` e `os.open(…)`, dove il percorso è il primo argomento; falso per `p.open(…)`."""
        return di_chi is None or isinstance(di_chi, ast.Name) and di_chi.id in _PY_MODULI

    def _apre(self, nodo, di_chi):
        """I percorsi aperti per scrivere da `open(…)`, `p.open(…)` e `os.open(…)`."""
        argomenti = nodo.args if self._da_modulo(di_chi) else [di_chi, *nodo.args]
        modo = next((chiave.value for chiave in nodo.keywords if chiave.arg == "mode"), argomenti[1] if len(argomenti) > 1 else None)
        if not argomenti or modo is None:
            return []
        letto = modo.value if isinstance(modo, ast.Constant) else ast.unparse(modo)
        sola_lettura = letto in ("os.O_RDONLY", 0) or isinstance(modo, ast.Constant) and not re.search("[wax+]", str(letto))
        return [] if sola_lettura else self.valori(argomenti[0])

    def _lancia(self, primo):
        """Il comando di `subprocess.run(…)` e simili: un testo, o l'elenco delle sue parole."""
        return [self.valori(parte)[0] for parte in primo.elts] if isinstance(primo, (ast.List, ast.Tuple)) else self.valori(primo)[0]

    def _chiamata(self, nodo):
        """Aggiunge quello che scrive, copia o lancia una chiamata."""
        nome, di_chi = self._chi(nodo)
        primi = [valore for argomento in nodo.args[:1] for valore in self.valori(argomento)]
        if nome == "chdir":
            self.cartelle += primi
        elif nome == "open":
            self.scritti += self._apre(nodo, di_chi)
        elif nome in _PY_LANCIA:
            self.lanciati += map(self._lancia, nodo.args[:1])
        elif nome == "input" and any(chiave.arg == "inplace" for chiave in nodo.keywords):
            self.scritti += primi or [_IGNOTO]
        elif nome in _PY_CON_ARGOMENTI and self._da_modulo(di_chi):
            self.scritti += [v for posto in _PY_CON_ARGOMENTI[nome] for arg in nodo.args[posto:posto + 1] for v in self.valori(arg)]
            self.copie += [(primi, self.valori(verso)) for verso in nodo.args[1:2]]
        elif di_chi is not None and nome in _PY_SUL_PERCORSO and not (nome == "replace" and len(nodo.args) != 1):
            self.scritti += self.valori(di_chi) + (primi if nome in ("rename", "replace") else [])

    def scrive(self):
        """(i percorsi scritti, le copie come (da dove, verso dove), i comandi lanciati come testi o elenchi di parole)."""
        self.scritti, self.copie, self.lanciati = [], [], []
        for nodo in ast.walk(self.albero):
            if isinstance(nodo, ast.Call):
                self._chiamata(nodo)
        return self.scritti, self.copie, self.lanciati

    def testi(self):
        return [nodo.value for nodo in ast.walk(self.albero) if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str)]


class _Disco:
    """I file di Titolare nelle cartelle di lavoro del progetto, guardati sul disco una volta sola per comando."""

    def __init__(self, radice):
        self.radice = os.path.realpath(radice)
        self.cartelle = _cartelle_di_lavoro(self.radice)
        self.parametri = {}  # `$1`, `$@` di una funzione della riga: la prima lettura li trova dove è chiamata, le altre li usano
        self._visti, self._giudicati, self._testi = {}, {}, {}

    def nostra(self, percorso):
        return next((cartella for cartella in self.cartelle if _dentro(percorso, cartella)), None)

    def esistenti(self, cartella):
        if cartella not in self._visti:
            self._visti[cartella] = [trovato for schema in _PROTETTI for trovato in glob.glob(os.path.join(glob.escape(cartella), schema))]
        return self._visti[cartella]

    def _primo_nome(self, percorso):
        """Il file di Titolare che ha anche il nome `percorso` (un collegamento «duro»), oppure `percorso`."""
        try:
            stato = os.stat(percorso)
        except (OSError, ValueError):
            return percorso
        if stato.st_nlink < 2 or not os.path.isfile(percorso):
            return percorso
        return next((altro for cartella in self.cartelle for altro in self.esistenti(cartella) if os.path.samefile(altro, percorso)), percorso)

    def motivo(self, percorso):
        """`_giudica`, una volta sola per ogni percorso."""
        if percorso not in self._giudicati:
            self._giudicati[percorso] = self._giudica(percorso)
        return self._giudicati[percorso]

    def _giudica(self, percorso):
        """Il motivo per cui il file non si cambia; None se non è uno di quelli, o se è dichiarato, come per Edit e Write."""
        percorso = self._primo_nome(percorso)
        cartella = self.nostra(percorso)
        if cartella is None:
            return None
        relativo = os.sep.join(percorso.split(os.sep)[cartella.count(os.sep) + 1:])
        for nome in (relativo, relativo + "/"):
            motivo = MOTIVO_PROGRAMMA + usa_la_casa.COME_CAMBIARLO if nome.casefold() == PROGRAMMA else usa_la_casa._modello(nome)
            if motivo:
                davanti = os.path.relpath(cartella, self.radice) + "/" if _dentro(cartella, self.radice) else ""
                fermo = usa_la_casa.decidi("Write", davanti + nome, usa_la_casa._leggi_dichiarati(cartella))
                return fermo and f"Questo comando può cambiare {relativo}. {motivo}{MOTIVO_COPIA}"
        return None

    def sotto(self, percorso):
        """Il motivo di un file che sta dentro `percorso`; togliere una cartella di lavoro intera non conta."""
        if any(_dentro(cartella, percorso) for cartella in self.cartelle):
            return None
        cartella = self.nostra(percorso)
        dentro = [file for file in self.esistenti(cartella) if _dentro(file, percorso)] if cartella else []
        return next(filter(None, map(self.motivo, dentro)), None)

    def contenuto(self, file):
        """Il testo del file in minuscolo; niente se non si legge."""
        if file not in self._testi:
            with suppress(OSError), open(file, encoding="utf-8", errors="replace") as aperto:
                self._testi[file] = aperto.read(_FOGLIO_GRANDE).casefold()
        return self._testi.get(file)

    def con_i_jolly(self, intero):
        """I file che ci sono e che somigliano a `intero` (`*`, `?`, `[…]`), solo se può toccare una cartella di lavoro."""
        jolly = _JOLLY.search(intero)
        if intero in self._visti:
            return self._visti[intero]
        testa = os.path.realpath(intero[:jolly.start()].rpartition("/")[0] or "/") if jolly else ""
        if not any(_dentro(testa, cartella) or _dentro(cartella, testa) for cartella in self.cartelle if jolly):
            return []
        self._visti[intero] = [os.path.realpath(file) for file in glob.iglob(intero.replace("[^", "[!"), recursive=True)]
        return self._visti[intero]


class _Modelli:
    """La lettura dell'ordine K98f. Per ogni pezzo della riga `guarda` chiede quali file scrive; in `trovato` resta il motivo
    del primo file di Titolare che non è dichiarato. Un percorso letto a metà conta solo se la parte scritta lo nomina."""

    def __init__(self, disco, comando):
        self.disco, self.comando = disco, comando
        self.funzioni = _funzioni(comando)
        self.con_graffe = _DA_ALLARGARE.search(comando) is not None
        self.noti = dict(disco.parametri)  # i valori possibili delle variabili della riga
        self.andata = {}  # per ogni testo aperto: vero se si è di certo in un'altra cartella (`cd x && …`)
        self.condotta = []  # i file di Titolare nominati a sinistra di `|`
        self.da_ricerca = False  # vero se sono i nomi che escono da una ricerca
        self.parole_date, self.comandi_dati = _elenchi(comando)  # quello che leggono `xargs` e i cicli con `read`
        self.fuori = []  # il comando che apre un `$(…)` rimasto nella riga
        self.elenco = ""  # il nome di `X=(…)`, quando le sue parole arrivano nel pezzo dopo
        self.letti = set()  # i testi dati a una shell già letti, con la cartella
        self.riletto = {}  # per ogni testo aperto: l'ultimo pezzo, se è una shell con il suo testo
        self.trovato = None
        self.ancora = {}  # la cartella di adesso, quando la lettura di sempre non la sa
        self.supposta = None  # la stessa cartella, se è solo supposta: `pwd` potrebbe dirne un'altra
        self.dove, self.variabili, self.testi, self.testo, self.decidi = None, {}, [], "", None

    # Quali percorsi

    def _del_testo(self, testo):
        """Quello che può scrivere un `$(…)`: le sue parole, i file che trova `find` o una ricerca, la cartella di `pwd` e di
        `git rev-parse`, il nome o la cartella che dicono `basename` e `dirname`. In fondo resta il dubbio, se non è certo."""
        comandi = [parole for parole in map(regola._parole_vere, _taglia(testo)[0]) if parole]
        valori, elencati = [], []
        for parole in comandi:
            letti, certo = self._letto(parole, len(comandi) == 1)
            if certo:
                return letti
            elencati = self._filtrati(parole, elencati) + self._elencati(parole)
            valori += letti + (self._trovati_da_find(parole[1:]) if parole[:1] == ["find"] else self._tutti(self._possibili_file(parole)))
        return (elencati + valori)[:_TANTI] + [_IGNOTO]

    def _letto(self, parole, da_solo):
        """(quello che scrive un comando che si sa leggere, vero se non può uscire altro dal `$(…)`): una cartella provvisoria,
        quella di adesso, quella del progetto. Il nome o la cartella di un file sono certi solo se il comando è `da_solo`:
        dopo un `|` non si sa che cosa esce."""
        if parole[:1] == ["mktemp"]:
            return [_PROVVISORIA], True
        if parole[:1] == ["pwd"] and self.dove:
            return [self.dove], self.dove != self.supposta
        if parole == ["git", "rev-parse", "--show-toplevel"] and self.dove:
            return [self.disco.nostra(self.dove) or self.disco.radice], self.dove != self.supposta
        if parole[:1] not in (["basename"], ["dirname"]):
            return [], False
        letti, tutti = self._nome_o_cartella(parole)
        return letti, bool(letti) and tutti and da_solo

    def _nome_o_cartella(self, parole):
        """(`basename …` e `dirname …` come li dice la shell, per i valori che si leggono; vero se si leggono tutti). Con
        un'opzione, o con un valore vuoto o che non si legge, vale anche la lettura di tutti gli altri comandi, con il dubbio."""
        nomi, di_cartella = parole[2:] if parole[1:2] == ["--"] else parole[1:], parole[0] == "dirname"
        if not nomi or nomi[0].startswith("-") or len(nomi) > 2 and not di_cartella:
            return [], False
        valori, suffissi = self._tutti(nomi if di_cartella else nomi[:1]), [""] if di_cartella else self._tutti(nomi[1:]) or [""]
        chiari = [valore for valore in valori if valore and _IGNOTO not in valore]
        certo = len(chiari) == len(valori) and not any(_IGNOTO in suffisso for suffisso in suffissi)
        if di_cartella:
            return [_cartella_di(valore) for valore in chiari], certo
        return [_nome_di(valore, suffisso) for valore in chiari for suffisso in suffissi if certo][:_TANTI], certo

    def _possibili_file(self, parole):
        """Le parole del comando che possono essere file. Di una ricerca che dà un elenco di nomi il testo cercato non lo è."""
        ricerca = self._ricerca(parole, self.dove)[0]
        return ricerca.dove if ricerca and ricerca.elenca else [parola for parola in parole[1:] if not parola.startswith("-")]

    def _scelte(self, segno):
        """I valori che può avere `$NOME`, `${…}` o un `$(…)`."""
        trovato, nome = _SEGNATO.fullmatch(segno), segno[1:]
        if trovato:
            return self._del_testo(self.testi[int(trovato[1])]) if int(trovato[1]) < len(self.testi) else [_IGNOTO]
        graffa = self.variabili.get(_GRAFFE, {}).get(nome)
        if graffa is not None and "[" in graffa:  # tutto un elenco: `"${FILE[@]}"`
            return self.noti.get(graffa.partition("[")[0], [_IGNOTO])
        nome = graffa if graffa is not None and graffa.isidentifier() else nome
        if nome in self.noti:
            return self.noti[nome]
        if graffa is not None and nome != graffa:
            return self._accorciati(graffa) or [_graffa(graffa, self.variabili)]
        if nome in self.variabili:
            return [self.variabili[nome]]
        return ["" if _non_data("$" + nome, self.variabili, self.comando) else _IGNOTO]

    def _accorciati(self, graffa):
        """I valori di `${f%.bak}`, `${f##*/}` e `${f/.bak/}`, quando si sanno quelli di `f`."""
        toglie, cambia = _TOGLIE.fullmatch(graffa), _cambio(graffa)
        valori = [valore for valore in self.noti.get(toglie[1] if toglie else (cambia or [None])[0], ()) if len(valore) < 300]
        if toglie:
            return [_tolto(valore, *toglie.groups()[1:]) for valore in valori]
        return [valore.replace(cambia[1], cambia[2]) for valore in valori]

    def divisi(self, parola):
        """Come `valori`, e in più ogni nome di una variabile che ne contiene tanti (`for f in $FILE`)."""
        valori = self.valori(parola)
        return valori + [pezzo for valore in valori if "$" in parola and len(valore.split()) > 1 for pezzo in valore.split()]

    def valori(self, parola):
        """I testi che la parola può valere, con `_IGNOTO` al posto di quello che non si legge."""
        scelte = [self._scelte(pezzo) if n % 2 else [pezzo] for n, pezzo in enumerate(_PEZZO_VARIABILE.split(parola))]
        uniti = ("".join(scelta) for scelta in itertools.islice(itertools.product(*scelte), _TANTI))
        return [_NON_LETTI.sub(_IGNOTO, _espandi(unito, self.variabili))[:4096] for unito in uniti]

    def _a_meta(self, valore, dove):
        """I percorsi possibili di un valore letto a metà: uno nella cartella scritta prima, e quelli nominati dalla parte scritta
        (`$X/orchestrator.py`, `orch$X`). `$X` e `$X.py` da soli non nominano niente."""
        prima, barra, _ = valore.partition(_IGNOTO)[0].rpartition("/")
        base = os.path.join(dove, prima or barra)
        pezzi = [pezzo for pezzo in valore[len(prima + barra):].split("/") if pezzo != ".."]
        interi = [os.path.join(base, "ignoto")] if barra else []
        if any(re.match(r"[^.]", pezzo.replace(_IGNOTO, "")) for pezzo in pezzi):
            basi = [base]
            if pezzi[0] == _IGNOTO and not barra:
                nostra = self.disco.nostra(dove) or dove
                basi, pezzi = [nostra, os.path.join(nostra, "templates"), self.disco.radice], pezzi[1:]
            interi += [os.path.join(una, "/".join(pezzi).replace(_IGNOTO, "*")) for una in basi]
        return interi

    def percorsi(self, valore, dove):
        """I percorsi veri a cui può portare il valore, da `dove`; niente se è vuoto o se non si sa dove si è."""
        if not valore or dove is None and not valore.startswith("/"):
            return []
        interi = self._a_meta(valore, dove or "/") if _IGNOTO in valore else [os.path.join(dove or "/", valore)]
        return [percorso for intero in interi for percorso in (os.path.realpath(intero), *self.disco.con_i_jolly(intero))]

    def _uno(self, valori, dove, controllo):
        return next(filter(None, (controllo(percorso) for valore in valori for percorso in self.percorsi(valore, dove))), None)

    def _parole(self, parole, dove, controllo=None):
        return self._uno((valore for parola in parole for valore in self.divisi(parola)), dove, controllo or self.disco.motivo)

    # Che cosa fa il comando

    def _nomi_in_arrivo(self, sorgente, dentro, dove):
        """I nomi che la sorgente prende nella cartella `dentro`: con `*`, se i file non ci sono ancora, quelli possibili."""
        nome = os.path.basename(sorgente.rstrip("/"))
        if not _JOLLY.search(nome):
            return [nome]
        veri = [os.path.basename(file) for file in glob.glob(os.path.join(dove or "/", sorgente))] if _IGNOTO not in sorgente else []
        return veri or [os.path.basename(file) for cartella in self.disco.cartelle for file in self.disco.esistenti(cartella)
                        if os.path.dirname(file) == dentro and _somiglia(os.path.basename(file), nome)]

    def _albero(self, sorgente, arrivo, dove, sostituisce):
        """Il motivo di un file che sta sotto `arrivo` e che arriva da una cartella copiata intera, se lì c'è (o non si sa)."""
        partenza = os.path.join(dove or "/", sorgente)
        if _IGNOTO not in sorgente and os.path.realpath(partenza) == arrivo:
            return None
        toccate = [cartella for cartella in self.disco.cartelle if _dentro(cartella, arrivo) or _dentro(arrivo, cartella)]
        arrivano = [file for cartella in toccate for file in self.disco.esistenti(cartella) if _dentro(file, arrivo)]
        if not sostituisce and _IGNOTO not in sorgente and os.path.exists(partenza):
            arrivano = [file for file in arrivano if os.path.exists(os.path.join(partenza, os.path.relpath(file, arrivo)))]
        return next(filter(None, map(self.disco.motivo, arrivano)), None)

    def _arrivi(self, sorgente, meta, arrivo, dove, modo):
        """Dove può finire `sorgente` copiata in `meta`, che vale `arrivo`: al suo posto, o dentro se è una cartella."""
        cartella = os.path.isdir(arrivo)
        arrivi = [arrivo] if sorgente.endswith(("/", "/.")) or sorgente in (".", "..") or not cartella else []
        if cartella or not os.path.exists(arrivo) and ("dentro" in modo or meta.endswith("/")):
            nomi = [sorgente.strip("/")] if "strada" in modo else self._nomi_in_arrivo(sorgente, arrivo, dove)
            arrivi += [os.path.join(arrivo, nome) for nome in nomi if nome not in ("", ".", "..") and _IGNOTO not in nome]
        return arrivi

    def copia(self, sorgenti, metas, dove, modo=()):
        """Il motivo se una copia di `sorgenti` arriva su un file di Titolare. In `modo`: `dentro` se la meta è di certo una
        cartella, `intere` se copia le cartelle, `cancella` se toglie quello che nella sorgente non c'è, `strada` se rifà il percorso."""
        for meta, sorgente in itertools.product(metas, filter(None, sorgenti)):
            for arrivo in self.percorsi(meta, dove):
                arrivi = self._arrivi(sorgente, meta, arrivo, dove, modo)
                motivi = [self.disco.motivo(os.path.realpath(uno)) for uno in arrivi]
                motivi += [self._albero(sorgente, uno, dove, "cancella" in modo) for uno in arrivi if "intere" in modo]
                if any(motivi):
                    return next(filter(None, motivi))
        return None

    @staticmethod
    def _modo(nome, tante, scritte):
        """Il `modo` di `copia` per `cp`, `mv`, `install` e `rsync` con le opzioni `scritte`; `tante` se le sorgenti sono più di una."""
        ci_sono = {
            "dentro": tante or scritte & {"t", "--target-directory"},
            "intere": nome in ("mv", "rsync") or scritte & {"r", "R", "a", "--recursive", "--archive"},
            "cancella": any(opzione.startswith("--delete") for opzione in scritte),
            "strada": scritte & {"--parents", "--relative"} or nome == "rsync" and "R" in scritte,
        }
        return {modo for modo, vero in ci_sono.items() if vero}

    def _secondo_nome(self, altri, metas, dove):
        """Il motivo di un file di Titolare a cui si dà un altro nome: `ln -s` lo legge anche dalla cartella del nome nuovo."""
        cartelle = dict.fromkeys(os.path.dirname(verso) for meta in metas for verso in self.percorsi(meta, dove))
        return self._parole(altri, dove) or next(filter(None, (self._parole(altri, cartella) for cartella in cartelle)), None)

    def _copiano(self, nome, argomenti, dove):
        """`cp`, `mv`, `ln`, `install` e `rsync`. Chi dà un secondo nome a un file di Titolare, con `ln` o `cp -l`, è fermo lì:
        dopo si potrebbe scrivere nel secondo nome."""
        opzioni, altri = _letta(nome, argomenti)
        scritte = {opzione for opzione, _ in opzioni}
        meta = next((valore for opzione, valore in opzioni if opzione in ("t", "--target-directory")), None)
        if meta is None and (len(altri) > 1 or nome == "ln"):
            altri, meta = (altri[:-1], altri[-1]) if len(altri) > 1 else (altri, ".")
        if meta is None or nome == "install" and scritte & {"d", "--directory"}:
            return None
        metas, motivo = self.valori(meta), None
        if nome == "ln" or nome == "cp" and scritte & {"l", "s", "--link", "--symbolic-link"}:
            motivo = self._secondo_nome(altri, metas, dove)
        elif nome == "mv" or "--remove-source-files" in scritte:
            motivo = self._parole(altri, dove) or self._parole(altri, dove, self.disco.sotto)
        sorgenti = [valore for parola in altri for valore in self.valori(parola)]
        return motivo or self.copia(sorgenti, metas, dove, self._modo(nome, len(altri) > 1, scritte))

    @staticmethod
    def _come_lo_dice(scritta, radice, file):
        """`file` come lo scrive `find` partito da `scritta`, che vale `radice`."""
        detto = os.path.normpath(os.path.join(scritta, os.path.relpath(file, radice)))
        return "./" + detto if scritta.startswith(".") and not detto.startswith("..") else detto

    def _trovati_da_find(self, argomenti, dove=None):
        """I file di Titolare che `find` con questi argomenti può trovare."""
        dove = dove or self.dove
        radici, resto = _parti_di_find(argomenti)
        gruppi = [list(gruppo) for e_o, gruppo in itertools.groupby(resto, lambda parola: parola in ("-o", "-or", ",")) if not e_o] or [[]]
        con_nomi = any(parola in _CERCA_NOMI for parola in resto)
        scritte = [valore for parola in radici or ["."] for valore in self.valori(parola)]
        raggiunti = [(self._come_lo_dice(scritta, radice, file), file) for scritta in scritte
                     for radice in self.percorsi(scritta, dove) for file in self._raggiunti(radice, con_nomi)]
        return [file for detto, file in raggiunti if any(_cerca_il_file(gruppo, detto, os.path.isdir(file)) for gruppo in gruppi)]

    def _raggiunti(self, radice, anche_da_sopra):
        """I file di Titolare dentro `radice` e le cartelle che li contengono; con `anche_da_sopra` anche se `radice` contiene
        un'intera cartella di lavoro."""
        raggiunti = []
        for cartella in self.disco.cartelle:
            if _dentro(radice, cartella) or anche_da_sopra and _dentro(cartella, radice):
                for file in self.disco.esistenti(cartella):
                    raggiunti += [file, os.path.dirname(file), os.path.dirname(os.path.dirname(file))]
        return [file for file in dict.fromkeys(raggiunti) if _dentro(file, radice) and self.disco.nostra(file) not in (None, file)]

    def _find(self, argomenti, dove):
        """`find` che cancella quello che trova, o che lo dà a un comando che lo scrive."""
        lanciati = [parole for _, parole in _lanciati_da_find(["find", *(p.replace("{}", _POSTO) for p in argomenti)]) if parole]
        for file in self._trovati_da_find(argomenti, dove) if lanciati or "-delete" in argomenti else ():
            motivi = [self.disco.motivo(file)] if "-delete" in argomenti and not os.path.isdir(file) else []
            motivi += [self._con_il_file(parole, file, dove) for parole in lanciati]
            if any(motivi):
                return next(filter(None, motivi))
        return None

    def dentro(self, testo, dove):
        """Il motivo di un testo dato a una shell, letto da `dove`; poi si torna al pezzo di prima."""
        qui = self.dove, self.variabili, self.testi, self.testo, self.decidi, self.condotta
        testo = _intero(testo, self.testi)
        if (testo, dove) not in self.letti:
            self.letti.add((testo, dove))
            self.decidi(testo, dove)
        self.dove, self.variabili, self.testi, self.testo, self.decidi, self.condotta = qui
        return self.trovato

    def _con_i_testi(self, argomenti, dove):
        """Il testo di `bash -c '…'` letto da capo, da `dove`. Con un a capo o con `<<E` si prende com'è scritto nella riga: la
        regola dei comandi cambia il primo in uno spazio e toglie il secondo."""
        dati = {" ".join(testo.split()): testo for testo in regola._testo_di_c(argomenti)}
        parole = regola._parole_vere(self.testo) if "\n" in self.testo else []
        for n, parola in enumerate(parole):
            if regola._nome(parola) in regola.SHELL:
                for testo in regola._testo_di_c(parole[n + 1:n + regola.TANTE_OPZIONI]):
                    unito = " ".join(testo.split())
                    dati.update({unito: testo} if unito in dati or "<<" in testo else {})
        for testo in dati.values():
            self.dentro(testo, dove)
        return self.trovato

    def _con_il_file(self, parole, file, dove):
        """Il comando di `find -exec` o di `xargs` con `file` al posto di `{}` (o in fondo); per una shell, nel suo testo."""
        if regola._nome(parole[0]) in regola.SHELL:
            for testo in regola._testo_di_c(parole[1:]):
                self.dentro(_ARGOMENTO.sub(lambda _: shlex.quote(file), testo.replace(_POSTO, "{}")), dove)
            return self.trovato
        messe = [parola.replace(_POSTO, "{}").replace("{}", file) for parola in parole]
        return self.comando_scrive(messe if messe != parole else [*parole, file], dove)

    def _git(self, parole, dove):
        """`git mv`, `git rm`, `git apply` e `git am`. Chi riprende un file già salvato (`checkout`, `restore`) passa."""
        posto = _posto_comando(parole)
        if posto is None:  # un'opzione che non si conosce: nel dubbio il comando è il primo che si riconosce
            posto = next((n for n, parola in enumerate(parole) if parola in ("mv", "rm", "apply", "am")), len(parole))
        if posto >= len(parole):
            return None
        dove, comando, resto = self._dove_git(parole[:posto], dove), parole[posto], parole[posto + 1:]
        if comando in ("mv", "rm"):
            return self.comando_scrive([comando, *resto], dove)
        return self._patch(resto, dove) if comando in ("apply", "am") and _git_scrive(comando, resto) else None

    def _dove_git(self, davanti, dove):
        """La cartella da cui lavora git, con le opzioni scritte `davanti` al comando (`git -C x`)."""
        for parola, dopo in zip(davanti, davanti[1:]):
            dove = _cartella(dopo, dove, self.variabili) if parola == "-C" else dove
        return dove

    def _patch(self, parole, dove):
        """I file nominati da una modifica già pronta: nel testo della riga, o nei fogli dati al comando."""
        testi = [self.testo]
        for valore in (valore for parola in [*parole, *_LEGGE_DA.findall(self.testo)] for valore in self.valori(parola)):
            for percorso in self.percorsi(valore, dove):
                with suppress(OSError), open(percorso, encoding="utf-8", errors="replace") as foglio:
                    testi.append(foglio.read(_FOGLIO_GRANDE))
        nomi = [nome.strip().split("/") for testo in testi for nome in _PATCH_NOMI.findall(testo)]
        accorciati = dict.fromkeys("/".join(nome[n:]) for nome in nomi for n in range(min(len(nome), 4)))
        return self._uno(accorciati, dove, self.disco.motivo) or self._uno(accorciati, dove and self.disco.nostra(dove), self.disco.motivo)

    def _tar(self, argomenti, dove):
        """`tar x` che tira fuori un file nominato, anche da `git archive … |`. Quello che c'è in un archivio non si legge."""
        if not re.match(r"-?[a-zA-Z]*x", argomenti[0] if argomenti else "") and not {"-x", "--extract", "--get"} & {*argomenti}:
            return None
        posto = next((n for n, parola in enumerate(argomenti) if parola in ("-C", "--directory")), len(argomenti))
        verso = _cartella(argomenti[posto + 1], dove, self.variabili) if posto + 1 < len(argomenti) else dove
        arrivati = [os.path.relpath(file, self.dove) for file in self.condotta] if self.dove else []
        return self._parole([p for p in argomenti[1:posto] + argomenti[posto + 2:] if not p.startswith("-")] + arrivati, verso)

    def _python(self, argomenti, dove):
        """Un programma Python scritto nella riga (`-c`, o dato con `<<E`): i file che scrive. Se non si legge dove scrive, conta
        che nomini uno dei file di Titolare."""
        posto = next((n for n, parola in enumerate(argomenti) if _PY_OPZIONE_C.fullmatch(parola)), None)
        if posto is not None:
            codici, dopo = argomenti[posto + 1:posto + 2], argomenti[posto + 2:]
        elif "-" in argomenti or all(parola.startswith("-") or regola.REDIREZIONE.match(parola) for parola in argomenti):
            codici, dopo = _in_arrivo(self.testo), argomenti
        else:
            return None
        return next(filter(None, (self._codice(codice, dopo, dove) for codice in codici)), None)

    def _codice(self, codice, argomenti, dove):
        try:
            letto = _PythonLetto(codice)
            scritti, copie, lanciati = letto.scrive()
        except (SyntaxError, ValueError, RecursionError):
            testi = [testo for coppia in _PY_TESTO.findall(codice) for testo in coppia] if _PY_CAMBIA.search(codice) else []
            return self._uno(testi, dove, self.disco.motivo)
        for lanciato in lanciati:
            if isinstance(lanciato, str):
                self.dentro(lanciato, dove)
            elif lanciato and self.comando_scrive(lanciato, dove):
                return self.comando_scrive(lanciato, dove)
        scritti += [os.path.join(cartella, uno) for cartella in letto.cartelle for uno in scritti]
        nominati = [testo for testo in [*letto.testi(), *self._tutti(argomenti)] if len(testo) < 300 and not _JOLLY.search(testo)] if _IGNOTO in scritti else []
        return (self.trovato or self._uno(scritti, dove, self.disco.motivo) or self._uno(scritti, dove, self.disco.sotto)
                or next(filter(None, (self.copia(da, verso, dove, {"intere"}) for da, verso in copie)), None)
                or self._uno(nominati, dove, self.disco.motivo))

    def comando_scrive(self, parole, dove):
        """Il motivo del primo file di Titolare che il comando cambia, lanciato nella cartella `dove`; altrimenti None."""
        nome, argomenti = os.path.basename(parole[0]).lower(), parole[1:]
        if nome in regola.SHELL:
            return self._con_i_testi(argomenti, dove)
        nome = nome[1:] if nome[:1] == "g" and nome[1:] in _DI_GNU else nome
        if nome == "git":
            return self._git(["git", *argomenti], dove)
        if nome.startswith("python"):
            return self._python(argomenti, dove)
        if nome in _LANCIA_PYTHON and argomenti[:1] == ["run"] and len(argomenti) > 1:
            return self.comando_scrive(argomenti[1:], dove)
        if nome == "tar":
            return self._tar(argomenti, dove)
        if nome == "find":
            return self._find(argomenti, dove)
        if nome in _COPIANO:
            return self._copiano(nome, argomenti, dove)
        return self._altri_comandi(nome, argomenti, dove)

    def _altri_comandi(self, nome, argomenti, dove):
        """Il motivo per i comandi che si leggono dalle loro parole: `rm`, `tee`, `sed -i`, `node -e` e simili."""
        scritti = _argomenti(argomenti) if nome == "rm" else _scritti_da(nome, argomenti)
        motivo = self._parole(scritti, dove) or (self._parole(scritti, dove, self.disco.sotto) if nome == "rm" and _RICORRE.search(" ".join(argomenti)) else None)
        if motivo is None and nome in _ALTRI_LINGUAGGI:
            testi = [testo for codice in argomenti if _ALTRI_SCRIVONO.search(codice) for coppia in _PY_TESTO.findall(codice) for testo in coppia]
            motivo = self._uno(testi, dove, self.disco.motivo)
        return motivo or (self._patch(argomenti, dove) if nome == "patch" else None)

    # La riga, un pezzo alla volta

    def _annota(self, grezze, vere, contorno):
        """Le variabili di `for X in …`, di `read X`, di `X=…` e di `X=(…)`, con tutti i valori che si leggono."""
        prima, dopo = contorno or ("", "")
        if self.elenco and prima == "(":
            self.noti[self.elenco] = self._tutti(grezze)
        self.elenco = grezze[-1].rstrip("+=") if grezze and grezze[-1].endswith("=") and dopo == "(" else ""
        if vere[:1] == ["for"] and vere[2:3] == ["in"]:
            self.noti[vere[1]] = self._tutti(vere[3:])
        elif vere[:2] == ["set", "--"]:
            self.noti.update(self._numerati(vere[2:]))
        elif vere[:1] == ["read"]:
            letti = [*self.condotta, *self._dati(), *self.parole_date[:_TANTI]] or [_IGNOTO]
            self.noti.update((nome, letti) for nome in vere[1:] if not nome.startswith("-"))
        elif vere and vere[0] in self.funzioni:
            for posto, valori in self._numerati(vere[1:]).items():
                self.disco.parametri[posto] = [*self.disco.parametri.get(posto, []), *valori][:_TANTI]
        self._assegna(grezze, contorno is None)

    def _tutti(self, parole):
        """I valori delle parole; se sono troppi, prima quelli che sono file di Titolare."""
        valori = [valore for parola in parole for valore in self.divisi(parola)]
        if len(valori) > _TANTI:
            valori.sort(key=lambda valore: self._uno([valore], self.dove, self.disco.motivo) is None)
        return valori[:_TANTI]

    def _numerati(self, parole):
        """`$1`, `$2`…, `$@` e `$*` quando valgono `parole`."""
        tutti = self._tutti(parole)
        return {**{str(posto): self.valori(parola) for posto, parola in enumerate(parole[:9], 1)}, "@": tutti, "*": tutti}

    def _assegna(self, grezze, spezzato):
        """`X=…` e `X+=…` in testa al pezzo, anche dopo `export` e simili. Un pezzo `spezzato` dentro le virgolette aggiunge e basta."""
        for parola in grezze:
            trovata = _ASSEGNA_O_AGGIUNGE.fullmatch(parola)
            if trovata:
                nome, aggiunge, valore = trovata.groups()
                prima = self.noti.get(nome, []) if spezzato else []
                self.noti[nome] = prima + self.valori(f"${nome}" * bool(aggiunge) + valore)
            elif parola not in _DICHIARANO | regola.PRIMA and not parola.startswith("-"):
                return

    def _si_sposta(self, pezzo, contorno, parole, segue, profondita):
        """Uno spostamento. Restando dove si era, dopo `cd x && …` il resto della catena parte solo da `x`: lo guarda la lettura che
        segue i `cd`. Seguendoli, vale anche una cartella che solo questa lettura sa leggere (`cd "$(git rev-parse …)"`)."""
        valori = self.valori(_cd_bersaglio(parole[1:]))
        cartelle = self.percorsi(valori[0], self.dove) if len(valori) == 1 and _IGNOTO not in valori[0] and valori[0].strip("-") else []
        if segue:
            self._segue(profondita, valori[0], cartelle)
        elif cartelle and contorno and contorno[0] in _PRIMA_BUONA and contorno[1] == "&&" and _CD_INTERO.fullmatch(pezzo):
            letta = _cartella(_cd_bersaglio(parole[1:]), self.dove, self.variabili) or cartelle[0] == _PROVVISORIA
            self.andata[profondita] = bool(letta) and not self.variabili.get("CDPATH") and not _cd_ridefinito(self.comando, self.variabili)

    def _segue(self, profondita, scritta, cartelle):
        """La cartella dopo un `cd`. Un posto che non si legge può essere la cima della cartella di lavoro (ordine K99c:
        `cd "$(git rev-parse --show-toplevel 2>/dev/null)"`): si fa come se fosse quella, e si ricorda che è solo supposta."""
        nostra = self.disco.nostra(self.dove) if self.dove else None
        supposta = self.dove == self.supposta and not scritta.startswith("/")
        if cartelle and not (supposta and self.disco.nostra(cartelle[0]) is None):
            self.ancora[profondita] = cartelle[0]
        else:
            self.ancora[profondita], supposta = nostra, nostra is not None
        self.supposta = self.ancora[profondita] if supposta else None

    def _ricerca(self, parole, dove):
        """(la ricerca che il comando fa, la cartella da cui parte, se la fa git); None al posto della ricerca se non cerca."""
        nome, resto, di_git = regola._nome(parole[0]) if parole else "", parole[1:], False
        if nome == "git":
            posto = _posto_comando(parole) or len(parole)
            dove, di_git = self._dove_git(parole[:posto], dove), True
            nome, resto = "".join(parole[posto:posto + 1]), parole[posto + 1:]
        nome = {"egrep": "grep", "fgrep": "grep", "fdfind": "fd"}.get(nome, nome)
        return _Ricerca(nome, resto, self._com_e_scritto) if nome in _CERCANO else None, dove, di_git

    def _com_e_scritto(self, parola):
        """I valori di un testo cercato o di un filtro sui nomi. Se nella riga ci sono graffe da allargare (`x{1,2}`), quello
        che non c'è scritto così com'è non si legge: la lettura di sempre le allarga anche fra gli apici."""
        return [valore if valore in self.comando or not self.con_graffe else _IGNOTO for valore in self.valori(parola)]

    def _elencati(self, parole):
        """I file di Titolare che può elencare una ricerca: solo quelli dove il testo cercato c'è, o può esserci."""
        ricerca, dove, di_git = self._ricerca(parole, self.dove)
        if ricerca is None or not ricerca.elenca or dove is None:
            return []
        scritti = [valore for parola in ricerca.dove for valore in self.divisi(parola)]
        radici = [percorso for scritto in scritti or ["."] for percorso in ([dove] if _IGNOTO in scritto else self.percorsi(scritto, dove))]
        trovati = []
        for file in (file for cartella in self.disco.cartelle for file in self.disco.esistenti(cartella)):
            relativo = os.path.relpath(file, dove)
            nominato = any(_dentro(file, radice) for radice in radici) or di_git and any(_somiglia(relativo, uno) for uno in scritti)
            if nominato and os.path.isfile(file) and ricerca.nome_giusto(relativo) and self.disco.motivo(file):
                trovati.append(file)
        return trovati if ricerca.quasi_tutti else [file for file in trovati if self._ha(file, ricerca)]

    def _ha(self, file, ricerca):
        """Vero se quello che si cerca può essere nel file (per `fd`, nel suo nome), o se il file non si legge."""
        testo = os.path.basename(file).casefold() if ricerca.nome == "fd" else self.disco.contenuto(file)
        return testo is None or _puo_trovare(ricerca.cercati, testo)

    def _dati(self):
        """I file di Titolare negli elenchi scritti nella riga per `xargs` e per i cicli con `read`."""
        valori = [*self.parole_date, *(valore for testo in self.comandi_dati for valore in self._del_testo(testo) if valore != _IGNOTO)]
        return self._sono_suoi(valore for parola in valori for valore in self.divisi(parola))

    def _sono_suoi(self, valori):
        return [percorso for valore in valori for percorso in self.percorsi(valore, self.dove) if self.disco.motivo(percorso)]

    def _nominati(self, parole):
        """I file di Titolare che il comando nomina o trova: quello che può mandare avanti con `|`."""
        if parole and regola._nome(parole[0]) == "find":
            return self._trovati_da_find(parole[1:])
        return self._elencati(parole) or self._sono_suoi(valore for parola in self._possibili_file(parole) for valore in self.divisi(parola))

    def _manda_avanti(self, parole, dopo):
        """Tiene il conto dei file che passano da un `|` all'altro, anche dopo un `grep` che ne toglie."""
        self.condotta = self._filtrati(parole, self.condotta) if self.da_ricerca else self.condotta
        if dopo in _CONDOTTA:
            self.da_ricerca = self.da_ricerca if self.condotta else self._da_nomi(parole)
            self.condotta = self.condotta + self._nominati(parole)

    def _da_nomi(self, parole):
        """Vero se il comando scrive nomi di file, e non quello che c'è dentro."""
        ricerca = self._ricerca(parole, self.dove)[0]
        return ricerca.elenca if ricerca else "".join(parole[:1]) in ("find", "ls")

    def _filtrati(self, parole, file):
        """I file che restano dopo il comando, se è un `grep` che legge quello che gli arriva."""
        ricerca = self._ricerca(parole, self.dove)[0]
        return ricerca.filtra(file) if ricerca else file

    @staticmethod
    def _da_guardare(comandi):
        """I comandi del pezzo, senza quelli che lancia `find`: li legge `_find`, con i file che trova."""
        con_find = next((n for n, uno in enumerate(comandi) if os.path.basename(uno[0][0]) == "find"), len(comandi))
        return [uno for n, uno in enumerate(comandi) if n <= con_find or os.path.basename(uno[0][0]) == "find"]

    def _altrove(self, pezzo, contorno, parole, segue, profondita):
        """Segue `cd` e catene; vero se il pezzo parte di certo da un'altra cartella, che guarda la lettura che segue i `cd`."""
        self.andata[profondita] = self.andata.get(profondita, False) and (contorno is None or contorno[0] in _IN_CATENA)
        if parole[:1] in (["cd"], ["pushd"]):
            self._si_sposta(pezzo, contorno, parole, segue, profondita)
        return any(self.andata.get(n) for n in range(profondita + 1))

    def _lanciati(self, comandi):
        """I comandi del pezzo: `xargs` dà a ognuno dei suoi i file nominati a sinistra di `|`."""
        for parole, qui, _, da_xargs, *_ in self._da_guardare(comandi):
            qui = qui or self.dove
            arrivati = [*self.condotta, *self._dati()] if da_xargs else []
            self.trovato = self.trovato or next(filter(None, (self._con_il_file(parole, file, qui) for file in arrivati)), None)
            self.trovato = self.trovato or self.comando_scrive(parole, qui)

    def guarda(self, pezzo, contorno, comandi, posto):
        """Un pezzo della riga: `comandi` sono il comando e quelli di `_comandi_lanciati`, `posto` dice dove si è."""
        dove, self.variabili, self.testi, self.testo, segue, profondita, self.decidi = posto
        if contorno is None and pezzo in self.riletto.get(profondita, ""):
            return  # un pezzo di `bash -c '…'` spezzato dentro gli apici: il testo intero si legge a parte
        prima, dopo = contorno or (None, None)
        grezze, parole = regola._parole_vere(pezzo), _comando_vero(_senza_rinvii(pezzo), self.variabili)[0]
        self.riletto[profondita] = pezzo if "eval" in grezze or parole and regola._nome(parole[0]) in regola.SHELL else ""
        if prima == "":
            self.ancora[profondita] = None
        self.dove = dove or self.ancora.get(profondita)
        self.condotta = self.condotta if prima in (None, *_CONDOTTA) else []
        self._annota(grezze, parole, contorno)
        if self._altrove(pezzo, contorno, parole, segue, profondita):
            return
        for testo in regola._testi_di_eval_e_trap(grezze, False) if "eval" in grezze else ():
            self.dentro(testo, self.dove)
        self.trovato = self.trovato or self._parole(_uscite(pezzo), self.dove)
        self._lanciati([(parole, None, None, comandi[0][3])] * bool(parole) + comandi[1:])
        self._manda_avanti(parole, dopo)
        self._nelle_tonde(parole, contorno)

    def _nelle_tonde(self, parole, contorno):
        """Un `$(…)` che ha altre parentesi dentro resta nella riga: i file che elenca vanno al comando che lo apre."""
        if contorno is None:
            return
        for file in self._elencati(parole) if self.fuori and contorno[0] == "$(" else ():
            if self.fuori[::2] == ["for", "in"]:
                self.noti[self.fuori[1]] = [*self.noti.get(self.fuori[1], []), file]
            self.trovato = self.trovato or self.comando_scrive([*self.fuori, file], self.dove)
        self.fuori = parole if contorno[1] == "$(" else []


def _guarda_i_modelli(pezzo, contorno, comandi, posto, radice):
    """Fa guardare il pezzo alla lettura dei modelli (ordine K98f): lei trova, la risposta di `_decidi` non cambia."""
    _, variabili, _, _, segui_sempre, profondita = posto
    modelli = variabili[_MODELLI]
    if modelli.trovato or not modelli.disco.cartelle:
        return

    def dentro(testo, dove):
        if profondita >= _IN_FONDO:
            modelli.trovato = MOTIVO_COMANDO
        elif dove:
            _decidi(testo, dove, radice, variabili, segui_sempre, profondita + 1)
    modelli.guarda(pezzo, contorno, comandi, (*posto, dentro))


def _decidi(comando, cwd, radice, variabili, segui_sempre, profondita=0):
    radice, cwd, variabili = os.path.realpath(radice), os.path.realpath(cwd), dict(variabili)
    graffe, prima = dict(variabili.get(_GRAFFE, {})), variabili.get("OLDPWD", SCONOSCIUTO)
    variabili[_GRAFFE] = graffe
    incerti, nominata = False, False
    buoni, fine = _spostamenti_buoni(comando or "")
    testi = _testi(comando, graffe)
    for n, testo in enumerate(testi):
        dove, pila, catena = cwd, [], True
        # Si segue solo uno spostamento della regola severa, nello stesso ordine, e solo nella riga principale; se la
        # pulizia ha cambiato l'inizio della riga, nessuno.
        attesi = list(buoni) if n == 0 and testo.startswith((comando or "")[:fine]) else []
        variabili["PWD"], variabili["OLDPWD"] = cwd, prima
        for pezzo, contorno in _pezzi(testo):
            parole = regola._parole_vere(pezzo)
            vuoto = (not parole and not _NON_ASCII.search(pezzo) and contorno is not None
                     and contorno[0] in _PRIMA_BUONA)
            _ricorda(parole, variabili)
            letti = [_luogo(parola, dove, variabili) for parola in parole if parola.startswith(("/", "~", "$"))]
            nominata = nominata or any(luogo and not luogo[1] and _protetto(luogo, radice) for luogo in letti)
            parole, da_xargs = _comando_vero(parole, variabili)
            luoghi = _scritture(pezzo, dove, variabili, comando or "")
            sicuro = (catena and parole[:1] in (["cd"], ["pushd"]) and attesi[:1] == [pezzo.strip(" \t")]
                      and _cd_sicuro(pezzo, contorno, dove, variabili, comando or ""))
            attesi = attesi[1:] if sicuro else attesi
            catena = catena and (sicuro or vuoto)
            lanciati = list(_comandi_lanciati(pezzo, parole, dove, variabili, contorno is not None))
            posto = (dove, variabili, testi, comando, segui_sempre, profondita)
            _guarda_i_modelli(pezzo, contorno, [(parole, None, None, da_xargs), *lanciati], posto, radice)
            dentro = _tocca_dentro(pezzo, testi, cwd, dove, radice, variabili, segui_sempre, profondita)
            if parole and parole[0] in ("cd", "pushd", "popd"):
                if segui_sempre or sicuro:
                    dove = _sposta(parole, dove, variabili, pila)
            elif parole:
                luoghi += _luoghi_del_comando(parole, da_xargs, dove, variabili, comando or "", radice)
            esiti = [dentro, _toccata(luoghi, dove, radice)]
            esiti += [_tocca_da_li(uno, comando or "", radice, segui_sempre, profondita) for uno in lanciati]
            if True in esiti:
                return ("blocca", MOTIVO_COMANDO)
            incerti = incerti or None in esiti
    return ("blocca", MOTIVO_COMANDO) if incerti and nominata else None


def _radici(cartelle):
    """Le cartelle condivise (con tools/session_sync.sh) dei progetti git di `cartelle`."""
    trovate = []
    for cartella in cartelle:
        comune_dir = comune.git(cartella, "rev-parse", "--path-format=absolute", "--git-common-dir")
        radice = os.path.realpath(os.path.dirname(comune_dir)) if comune_dir else ""
        if radice and os.path.isfile(os.path.join(radice, "tools", "session_sync.sh")) and radice not in trovate:
            trovate.append(radice)
    return trovate


# Ordine K99c: il controllo DOPO. Le letture qui sopra guardano come è scritto un comando, e i modi di scriverlo non finiscono
# mai. Questa guarda solo i file: prima di ogni comando chiede a git se nella cartella di lavoro un file protetto è diverso da
# quello approvato, senza un permesso scritto per questo lavoro. Finché è così passano solo i comandi per guardare e per
# rimettere a posto: il lavoro non si consegna.
MOTIVO_DOPO = ("Nella cartella di lavoro {cartella} è cambiato un file protetto senza il sì di Titolare: {file}. Finché resta così non si "
               "consegna niente: passano solo i comandi per guardare e per rimetterlo com'era. Per rimetterlo: {rimedio}. Se invece "
               "serve cambiarlo, chiedi prima il sì a Titolare: poi il nome va scritto in .claude/collegamento-minimo.txt, con la data del suo "
               "sì, e salvato insieme al lavoro; a lavoro finito la riga si spegne con «# » davanti, non si toglie.")
MOTIVO_NON_SI_SA = ("Non riesco a sapere se nella cartella di lavoro {cartella} è cambiato un file protetto ({errore}): per sicurezza passano "
                    "solo i comandi per guardare e per rimettere a posto. Riprova, e se continua dillo a Titolare.")
_RAMI_APPROVATI = ("refs/remotes/origin/sviluppo", "refs/remotes/origin/main")  # il primo che c'è è quello dove si consegna
_QUANTI_NOMI = 5
_DA_GUARDARE = re.compile(r"[a-zS?]")  # `git ls-files -v`: un file nuovo, o uno che qualcuno ha detto a git di non guardare
_GUARDANO = {"cd", "pwd", "ls", "cat", "head", "tail", "grep", "wc", "diff", "stat", "file", "echo", "printf", "true", "sed", "rm", "sleep"}
_GIT_RIMETTE = {"status", "diff", "log", "show", "checkout", "restore", "add", "rm", "commit", "merge", "merge-base", "rev-parse", "ls-files",
                "ls-tree", "cat-file", "blame", "fetch", "stash", "branch", "reset", "revert", "clean", "update-index"}


def _sopra(percorso):
    """La cartella e tutte quelle che la contengono."""
    while True:
        yield percorso
        if os.path.dirname(percorso) == percorso:
            return
        percorso = os.path.dirname(percorso)


def _casa_di(cartella):
    """La cartella condivisa di cui `cartella` è una cartella di lavoro (lì `.git` è un file), letta senza lanciare git; None se non
    lo è. Un deposito finto creato dentro la cartella di lavoro non la nasconde."""
    with suppress(OSError, UnicodeError), open(os.path.join(cartella, ".git"), encoding="utf-8") as aperto:
        fogli = os.path.realpath(os.path.join(cartella, aperto.read().partition("gitdir:")[2].strip()))
        radice = os.path.dirname(os.path.dirname(os.path.dirname(fogli)))
        if os.path.basename(os.path.dirname(fogli)) == "worktrees" and os.path.isfile(os.path.join(radice, "tools", "session_sync.sh")):
            return radice
    return None


def _da_controllare(comando, cwd):
    """Le cartelle di lavoro da guardare: quella di chi lancia il comando, quella di questo guardiano, quelle che il comando nomina.
    Chi invia da fuori senza nominarne nessuna le fa guardare tutte."""
    trovate = [cartella for inizio in (cwd, _QUI) for cartella in _sopra(os.path.realpath(inizio)) if _casa_di(cartella)]
    altre = [cartella for radice in _radici((_QUI, cwd)) for cartella in _cartelle_di_lavoro(radice) if os.path.isdir(cartella)]
    # `work/tema` si riconosce da `tema`, che è anche nel nome del ramo; `runs/<sessione>/worktree` dal pezzo intero
    nomi = {cartella: "/".join(cartella.split(os.sep)[-2 if cartella.endswith("/worktree") else -1:]) for cartella in altre}
    nominate = [cartella for cartella, nome in nomi.items() if re.search(rf"(?<![\w-]){re.escape(nome)}(?![\w-])", comando)]
    return list(dict.fromkeys([*trovate, *nominate] or (altre if "push" in comando.lower() else [])))


class _Cambiati:
    """I file protetti di una cartella di lavoro che non sono come nel progetto approvato: nell'ultimo salvataggio, in quello che
    sta per essere salvato, sul disco. Il progetto approvato è `sviluppo` nel punto da cui il lavoro parte (o l'ultima volta che
    il ramo l'ha unito): quello che arriva da lì l'ha già visto Titolare."""

    def __init__(self, cartella):
        self.cartella = cartella
        self.partenza = self._partenza()  # i salvataggi approvati da cui parte il lavoro

    def _git(self, *comandi):
        """Quello che risponde git a ogni comando. Partono tutti insieme: questo controllo si fa prima di ogni comando."""
        ambiente = {nome: valore for nome, valore in os.environ.items() if not nome.startswith("GIT_")}
        davanti = ("git", "--no-optional-locks", "-c", "core.fsmonitor=", "-C", self.cartella)
        partiti = [subprocess.Popen([*davanti, *comando], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=ambiente) for comando in comandi]
        try:
            usciti = [partito.communicate(timeout=5)[0].decode("utf-8", "surrogateescape") for partito in partiti]
        finally:
            for partito in partiti:
                partito.kill()  # se uno non finisce non ne resta acceso nessuno; a chi ha finito non fa niente
        for partito in partiti:
            if partito.returncode:
                raise subprocess.CalledProcessError(partito.returncode, "git")
        return usciti

    def _uno_solo(self, *comando):
        """Come `_git`, per un comando che può non trovare niente: allora la risposta è vuota."""
        with suppress(subprocess.CalledProcessError):
            return self._git(comando)[0]
        return ""

    def _partenza(self):
        """Il punto di `sviluppo` (o di `main`) da cui il ramo parte, o che ha unito per ultimo. Se un'unione è a metà, anche quello che
        sta arrivando. Vuoto se non c'è niente in comune."""
        with open(os.path.join(self.cartella, ".git"), encoding="utf-8") as aperto:
            fogli = os.path.join(self.cartella, aperto.read().partition("gitdir:")[2].strip())
        teste = ["HEAD", *(["MERGE_HEAD"] if os.path.exists(os.path.join(fogli, "MERGE_HEAD")) else [])]
        for rami in (_RAMI_APPROVATI, _RAMI_APPROVATI[:1], _RAMI_APPROVATI[1:]):  # può mancarne uno
            trovati = [punto for testa in teste for punto in self._uno_solo("merge-base", "--all", testa, *rami).split()]
            if trovati:
                return list(dict.fromkeys(trovati))
        return []

    def _punta(self):
        """L'ultimo `sviluppo` che questo computer conosce: riprendere un file da lì va bene. Senza GitHub, l'ultimo salvataggio."""
        return next(filter(None, (self._uno_solo("rev-parse", "--verify", "--quiet", ramo).strip() for ramo in _RAMI_APPROVATI)), "HEAD")

    def _nomi(self, base):
        """I file che possono essere diversi: quelli che dice git, quelli che qualcuno gli ha detto di non guardare, i depositi finti."""
        diversi = ("--name-only", "-z", "--ignore-submodules=dirty", base)
        *cambiati, elenco = self._git(("diff-index", *diversi), ("diff-index", "--cached", *diversi), ("diff-tree", "-r", *diversi, "HEAD"),
                                      ("ls-files", "-z", "-v", "-c", "-o", "--exclude-standard"))
        nomi = [nome for uscita in cambiati for nome in uscita.split("\0")]
        voci = [(riga[:1], riga[2:]) for riga in elenco.split("\0")]
        cartelle = {sopra for nome in {os.path.dirname(nome) for _, nome in voci} for sopra in _sopra(nome) if sopra}
        depositi = [cartella + "/.git" for cartella in cartelle if os.path.lexists(os.path.join(self.cartella, cartella, ".git"))]
        return dict.fromkeys(filter(None, [*nomi, *(nome for segno, nome in voci if _DA_GUARDARE.match(segno)), *depositi]))

    @staticmethod
    def _albero(uscita, impronta):
        """{nome: (tipo, impronta)} dall'uscita di `ls-tree` o di `ls-files -s`; `impronta` dice quale parola è."""
        divise = [riga.partition("\t") for riga in uscita.split("\0") if riga]
        return {nome: (dati.split()[0], dati.split()[impronta]) for dati, _, nome in divise}

    def _sul_disco(self, nome):
        """(tipo, impronta) del file com'è adesso, scritti come li scrive git; None se non c'è."""
        intero = os.path.join(self.cartella, nome)
        if os.path.islink(intero):
            tipo, dentro = "120000", os.fsencode(os.readlink(intero))
        elif os.path.isfile(intero):
            tipo = "100755" if os.stat(intero).st_mode & 0o100 else "100644"
            with open(intero, "rb") as aperto:
                dentro = aperto.read()
        else:
            return ("cartella", "") if os.path.isdir(intero) else None
        return tipo, hashlib.sha1(b"blob %d\0" % len(dentro) + dentro, usedforsecurity=False).hexdigest()

    @staticmethod
    def _permessi(testo, vecchi):
        """I file che il foglio `testo` lascia cambiare in questo lavoro: le righe accese, e quelle spente che prima non c'erano."""
        righe = [riga.strip() for riga in testo.splitlines() if riga.strip()]
        return [riga for riga in righe if not riga.startswith("#")] + usa_la_casa._spenti(riga for riga in righe if riga not in vecchi)

    def _protetti(self, nomi, base):
        """Quali di quei file sono protetti: per l'elenco approvato, e per quello di adesso. Nessuno, se il progetto non è la casa."""
        if not nomi or not self._uno_solo("ls-tree", base, usa_la_casa.SEGNO_DELLA_CASA):
            return []
        elenchi = [usa_la_casa._elenco_dal_testo(self._git(("show", f"{base}:tools/workspace.py"))[0]), None]
        return [nome for nome in nomi if nome != usa_la_casa.FOGLIO_PERMESSI
                and (usa_la_casa._modello(nome) or any(usa_la_casa._nell_elenco(nome, elenco) for elenco in elenchi))]

    def trovati(self):
        """[(file protetto cambiato senza permesso, il comando che lo rimette com'era)]"""
        approvati = self.partenza or [self._punta()]
        protetti = self._protetti(self._nomi(approvati[0]), approvati[0])
        if not protetti:
            return []
        approvati = list(dict.fromkeys([*approvati, self._punta()]))
        alberi = [self._albero(uscita, 2) for uscita in self._git(*(("ls-tree", "-r", "-z", uno) for uno in approvati))]
        salvato, pronto = self._git(("ls-tree", "-r", "-z", "HEAD"), ("ls-files", "-s", "-z"))
        fogli = [self._uno_solo("show", f"{uno}:{usa_la_casa.FOGLIO_PERMESSI}") for uno in ("HEAD", *approvati)]
        vecchi = {riga.strip() for foglio in fogli[1:] for riga in foglio.splitlines()}
        adesso = ""
        with suppress(OSError), open(os.path.join(self.cartella, usa_la_casa.FOGLIO_PERMESSI), encoding="utf-8", errors="replace") as aperto:
            adesso = aperto.read()
        adesso = self._permessi(adesso, vecchi)
        stati = ((self._albero(salvato, 2).get, self._permessi(fogli[0], vecchi)), (self._albero(pronto, 1).get, adesso), (self._sul_disco, adesso))
        cambiati = [nome for nome in protetti if any(
            stato(nome) not in [albero.get(nome) for albero in alberi] and not any(usa_la_casa._dichiarato(nome, uno) for uno in permessi)
            for stato, permessi in stati)]
        return [(nome, f"git checkout {approvati[0][:12]} -- {shlex.quote(nome)}" if nome in alberi[0] else f"rm -rf {shlex.quote(nome)}")
                for nome in cambiati]


def _rimette_a_posto(comando):
    """Vero se la riga ha solo comandi per guardare o per rimettere a posto dei file. Inviare non è fra questi."""
    for testo in _testi(comando, {}):
        for pezzo, _ in _pezzi(testo):
            parole = regola._parole_vere(pezzo)
            if parole[:2] == ["git", "-C"]:
                parole = ["git", *parole[3:]]
            if parole and (parole[0] not in _GUARDANO and (parole[0] != "git" or "".join(parole[1:2]) not in _GIT_RIMETTE)):
                return False
    return True


def _controllo_dopo(comando, cwd):
    """Il motivo per cui il comando si ferma, se un file protetto è già cambiato senza permesso. Non conta come."""
    for cartella in _da_controllare(comando, cwd):
        _carica_regola()
        try:
            trovati = _Cambiati(cartella).trovati()
            motivo = trovati and MOTIVO_DOPO.format(cartella=cartella, rimedio=trovati[0][1], file=", ".join(
                nome for nome, _ in trovati[:_QUANTI_NOMI]) + " e altri" * (len(trovati) > _QUANTI_NOMI))
        except Exception as errore:
            motivo = MOTIVO_NON_SI_SA.format(cartella=cartella, errore=type(errore).__name__)
        if motivo and not _rimette_a_posto(comando):
            return ("blocca", motivo)
    return None


def da_comando(evento):
    comando = comune.campo(evento, "command")
    cwd = os.path.realpath(evento.get("cwd") or os.getcwd())
    for radice in _radici((_QUI, cwd)):
        risultato = decidi_comando(comando, cwd, radice, os.environ)
        if risultato:
            return risultato
    return _controllo_dopo(comando, cwd)


def da_evento(evento):
    if evento.get("tool_name") == "Bash":
        return da_comando(evento)
    percorso = comune.campo(evento, "file_path") or comune.campo(evento, "notebook_path")
    if not percorso:
        return None
    cartella = os.path.dirname(percorso)
    while cartella and not os.path.isdir(cartella):
        cartella = os.path.dirname(cartella)
    radice = comune.git(cartella, "rev-parse", "--show-toplevel")
    if not radice:
        return None
    git_dir = comune.git(cartella, "rev-parse", "--path-format=absolute", "--git-dir")
    comune_dir = comune.git(cartella, "rev-parse", "--path-format=absolute", "--git-common-dir")
    relativo = os.path.relpath(os.path.realpath(percorso), os.path.realpath(radice))
    return decidi(relativo, git_dir != comune_dir,
                  os.path.exists(os.path.join(radice, "tools", "session_sync.sh")))


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
