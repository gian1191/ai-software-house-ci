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
import functools
import itertools
import os
import pwd
import re
import sys

_QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _QUI)
sys.path.insert(0, os.path.dirname(os.path.dirname(_QUI)))
import comune

regola = None  # tools/comandi_distruttivi_regola.py, caricato da _carica_regola() solo per i comandi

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
    global regola
    if regola is None:
        from tools import comandi_distruttivi_regola
        regola = comandi_distruttivi_regola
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
        return next(filter(None, (_decidi(testo, cwd, radice, variabili, segui) for testo in letture for segui in (False, True))), None)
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


def da_comando(evento):
    comando = comune.campo(evento, "command")
    cwd = os.path.realpath(evento.get("cwd") or os.getcwd())
    for radice in _radici((_QUI, cwd)):
        risultato = decidi_comando(comando, cwd, radice, os.environ)
        if risultato:
            return risultato
    return None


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
