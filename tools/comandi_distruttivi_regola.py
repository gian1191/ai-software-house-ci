"""Comandi che buttano via il lavoro o fermano programmi, ovunque comincino in una riga di Bash.

Un comando può cominciare all'inizio, dopo un a capo, dopo `;`, `&`, `|`, `(`, `{`, l'accento grave e `$(`, e
dopo le parole `then`, `do`, `else`, `elif`, `if`, `while`, `until`, `!` ed `eval`, dopo le variabili (`x=1`) e le
redirezioni, e dopo i comandi che ne lanciano un altro (`sudo`, `command`, `env`, `nice`, `nohup`, `time`, `xargs`,
`exec`) con le loro opzioni, anche scritti con il percorso (`/usr/bin/env`).
La parte davanti si legge come la legge la shell (G49, classe `_Lettore`): un `;` fra apici non separa, `$'…'` e
`$"…"` si sciolgono, il valore di `env -S` è un comando. Questa lettura si aggiunge a quella che spezza a ogni segno.
Se `git reset --hard` o `git clean -f` sta dopo un programma che non conosciamo (`find -exec`), si chiede il sì.
Per `kill` vale solo dopo `find -exec` e i programmi di `LONTANI` (`timeout`): altrove è una parola comune (`grep kill`).
Si leggono come comandi anche (G49b): il testo di `trap` e di `su -c`, quello dato a una shell con `<<<` o con `|`, quello
di `bash -c` dopo un programma sconosciuto, l'accento grave con le barre tolte e le graffe aperte (`{a,b}` è `a b`).
Le graffe si leggono aperte e anche chiuse, e vale la risposta più severa: la shell non le apre sempre (`{a","b}`, dash).
Il testo tra virgolette dato a `bash -c`, `sh -c` o `eval` si guarda come un comando a sé. I testi incorporati
(`<<EOF … EOF`) sono testo, tranne quando vanno a una shell (`bash <<EOF`), quando la riga di fine non arriva o
quando la parola di fine è senza apici e dentro c'è `$(` o l'accento grave: lì la shell esegue quei comandi.
Le righe spezzate con la barra rovescia e a capo si riuniscono senza spazio, come fa la shell (anche `$\\` + a capo +
`(` dentro un testo `<<EOF`), e un a capo dentro un testo tra apici singoli non apre un comando nuovo.
Si riuniscono prima di cercare i `<<`: così `<<EO\\` + a capo + `F` è `<<EOF` senza apici, e in `<<EOF \\` + a capo
+ `; comando` la seconda riga è ancora comando; il testo comincia dopo la riga intera. Dentro un testo senza apici
anche la riga di fine si riunisce (`EO\\` + a capo + `F` chiude il testo, come per la shell).
La parola di fine di un testo incorporato si legge come la legge la shell (`<<E-OF`, `<<E'OF'`), e un `<<` fra
apici, fra virgolette, in un commento, in `<<<`, dentro `$'…'`, dentro `${…}` o in un conto (`$((…))`, `((…))`,
`$[…]`, anche fra virgolette: lì `<<` sposta i bit) non apre nessun testo. Le parentesi `[`, `{` e `(` dentro un
conto o un `${…}` si contano, come fa la shell: `$(( (1<<EOF) ))` resta un conto.
Per `git reset --hard` e `git clean -f` si guarda anche il testo con gli a capo fra apici singoli lasciati come sono:
un apostrofo che per la shell non apre niente (`l'ordine` in un messaggio) non nasconde le righe dopo.
Un commento (`#` all'inizio di una parola) arriva fino all'a capo: un apostrofo lì dentro non apre un testo.
Dentro un `${…}` una `(` o `((` senza `$` davanti è una lettera: `${x:-(}` non lascia il guardiano «dentro un conto».
Le strade laterali (G49c), sempre in più e mai al posto delle letture di prima. Un comando è letto come tale anche se
arriva a una shell così: un `$(…)` dentro un testo `<<'F'` che sta in un testo `<<E` dato a una shell; un testo `<<` che
va a una shell più in là (`cat <<E | bash`, `bash -o x <<E`); `-co x '…'`; `bash <(…)`, `> >(bash)`, `. /dev/stdin`;
una delle `ALTRE_SHELL`; la shell dentro un `while`, un `if`, `{` o `(` dopo un `|`; una variabile vuota davanti.
Restano fuori, perché senza eseguire non si leggono: il comando che esce da un altro comando (`eval "$(…)"`), da un file
(`bash f`), da un programma che non è una shell (`python`, `ssh`) o da un nome nuovo (un alias, una funzione).
La cartella condivisa legge le stesse strade con `_testi` e `_senza_testi_incorporati`.
Rete di sicurezza: le shell (bash, zsh, sh, dash) non leggono sempre i testi allo stesso modo, quindi la lettura precisa
può sbagliare. Se non trova niente, si guarda anche il comando intero così com'è (righe con la barra riunite e no),
senza togliere i testi: se lì c'è `git reset --hard` o `git clean -f` all'inizio di un comando, si chiede il sì.
Quanto ci mette: si lavora a pezzi e a parole, e ogni ricerca riparte da dove è arrivata. Le prove tengono sotto un
secondo i testi lunghi 20.000 segni che rallentavano (G49b) e sotto dieci secondi altri più lunghi. Il tempo cresce con
la lunghezza, e per un testo costruito in un modo che le prove non hanno non c'è una promessa.
"""
import re
import shlex
from functools import lru_cache
from itertools import islice, product

MOTIVO_RESET = "Mai «git reset --hard»: cancella lavoro senza poterlo riavere. Usa un ramo nuovo o chiedi a Titolare."
MOTIVO_PULIZIA = "«git clean» cancella i file non salvati: serve il sì di Titolare."
MOTIVO_FERMA = "I programmi non tuoi (casa, ufficio, fila) li ferma Titolare: serve il suo sì."
MOTIVO_RETE = ("Nel comando c'è «git reset --hard» o «git clean -f» dentro un testo che le shell possono leggere in modo "
               "diverso: nel dubbio serve il sì di Titolare.")
MOTIVO_ALTRO = ("Nel comando c'è «git reset --hard» o «git clean -f» scritto dopo un altro programma, che può lanciarlo: "
                "nel dubbio serve il sì di Titolare.")
SEPARATORI = re.compile(r"\$\(|[;|(){}\n`]|(?<![<>])&")  # in «2>&1» la «&» non separa
PRIMA = {"then", "do", "else", "elif", "!", "eval", "if", "while", "until"}
# Comandi che lanciano il comando scritto dopo, con le loro opzioni che prendono un valore (G48).
LANCIATORI = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t", "-U", "-T"},
    "command": set(), "time": {"-o", "-f"}, "exec": {"-a"}, "nice": {"-n"}, "nohup": set(),
    "env": {"-u", "-C", "-P", "--unset", "--chdir"},
    "xargs": {"-E", "-I", "-J", "-L", "-n", "-P", "-R", "-S", "-s", "-a", "-d"},
}
# Opzioni corte con un valore che, se c'è, è attaccato: il resto della parola è suo (`xargs -iL` di Linux).
VALORE_ATTACCATO = {"xargs": "iel"}
# `env -S testo`, `-S'testo'`, `-iS testo`, `--split-string=testo` (anche accorciato): il testo è un comando.
ENV_SPEZZA = re.compile(r"-[^-SuCPa]*S(.*)|--s[a-z-]*(?:=(.*))?", re.S)
ASSEGNAZIONE = re.compile(r"[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=")
REDIREZIONE = re.compile(r"\d*[<>]")
SOLO_REDIREZIONE = re.compile(r"\d*(?:<<-|[<>]+[&|]?)")  # `<<-` sì, `>&-` no: lì il `-` chiude e basta
PAROLA = re.compile(r"""(?:[^\s'"\\]+|'[^']*'|"(?:[^"\\]|\\.)*"|\\.)+""", re.S)
PEZZO_DI_PAROLA = re.compile(r"""'([^']*)'|"((?:[^"\\]|\\.)*)"|\\(.)""", re.S)
APICI_CHIUSI = re.compile(r"""\\.|'[^']*'|"(?:[^"\\]|\\.)*"|(?<![^\s;&|()])#[^\n]*|[^'"]""", re.S)  # anche barre e commenti
ASSEGNA_UN_NOME = re.compile(r"(?<![^\s;&|(){}`'\"])([A-Za-z_]\w*)=")
PULIZIA_FORZATA = re.compile(r"-[a-zA-Z]*f")
# Le shell stanno solo qui (G49c). Le quattro di sempre e le altre: le ricerche con le altre si aggiungono a quelle
# senza, non le sostituiscono (`_letture`). Restano fuori quelle con una lingua loro (`pwsh`, `nu`, `elvish`, `xonsh`).
SHELL_DI_SEMPRE = ("bash", "sh", "zsh", "dash")
ALTRE_SHELL = ("ksh", "ksh93", "mksh", "pdksh", "lksh", "oksh", "rksh", "ash", "yash", "posh", "rbash", "rzsh",
               "csh", "tcsh", "fish")
SHELL = {*SHELL_DI_SEMPRE, *ALTRE_SHELL, "$SHELL", "${SHELL}"}


def _ricerche(nomi):
    """Le due ricerche per queste shell: `eval '…'` o `bash -x -c '…'`, e la shell che legge un testo `<<`."""
    nomi = "|".join(nomi)
    return (re.compile(rf"\b(?:eval|{nomi})\s+"),
            re.compile(rf"(?:^|[;&|(\s])(?:{nomi}|eval|source|\.)\s+(?:-\S+\s+)*<<|(?:^|[;&|(\s])(?:{nomi})<<"))


INIZIO_SHELL, SHELL_CHE_LEGGE = _ricerche(SHELL_DI_SEMPRE)
INIZIO_CON_KSH, LEGGE_CON_KSH = _ricerche((*SHELL_DI_SEMPRE, "ksh"))
INIZIO_TUTTE, LEGGE_TUTTE = _ricerche(SHELL_DI_SEMPRE + ALTRE_SHELL)
NOMINA_LE_ALTRE = re.compile(rf"\b(?:{'|'.join(ALTRE_SHELL)})\b")
OPZIONI = re.compile(r"(?:-[A-Za-z]+\s+)*")
TESTO_FRA_APICI = re.compile(r"""(?:'([^']*)'|"((?:[^"\\]|\\.)*)")""")
# La lettura come la shell (G49): pezzi senza segni speciali, segni di redirezione, sequenze di `$'…'`.
TRATTO = re.compile(r"""[^\s'"\\$`;&|()<>{}#]+""")
SEGNO_REDIREZIONE = re.compile(r"<<<(?![<>&])|<<-?|<[>&]?|>>?&?[|!]?")
APICE_DOLLARO = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)
SEQUENZA = re.compile(r"\\(?:x([0-9A-Fa-f]{1,2})|u([0-9A-Fa-f]{1,4})|U([0-9A-Fa-f]{1,8})|([0-7]{1,3})|(.))", re.S)
SEQUENZE_CORTE = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v"}
OPZIONE_C = re.compile(r"-[abd-zA-Z]*c[A-Za-z]*")
FINE_PAROLA = " \t;&|<>()"
ESEGUE_DENTRO = ("$(", "`")
# Le letture di G49b. Programmi che lanciano il comando scritto dopo, con le opzioni che prendono un valore.
LONTANI = {
    "timeout": {"-s", "-k", "--signal", "--kill-after"}, "gtimeout": {"-s", "-k", "--signal", "--kill-after"},
    "caffeinate": {"-t", "-w"},  # solo-mac: ok (è solo un nome da riconoscere: qui non si lancia)
    "stdbuf": {"-i", "-o", "-e"}, "ionice": {"-c", "-n"}, "chrt": set(), "setsid": set(),
    "arch": set(), "busybox": set(), "toybox": set(), "builtin": set(), "coproc": set(), "noglob": set(), "nocorrect": set(),
}
# Le opzioni lunghe con il valore staccato (`xargs --max-args 1 …`) dei programmi qui sopra, valide anche accorciate. Le
# legge solo la cartella condivisa, nella lettura che si aggiunge: per gli altri guardiani non cambia niente (K96d).
OPZIONI_LUNGHE = {
    "xargs": ("--arg-file", "--delimiter", "--max-args", "--max-chars", "--max-procs", "--process-slot-var"),
    "ionice": ("--class", "--classdata"), "stdbuf": ("--input", "--output", "--error"), "arch": ("-arch",),
    "chrt": ("--sched-runtime", "--sched-deadline", "--sched-period"),
}
# Altri programmi che lanciano un comando, solo per la cartella condivisa (K96d): (lettere con un valore, nomi lunghi con un
# valore, quante parole prima del comando, le opzioni che scelgono la cartella, quelle con il testo di una shell).
PIU_LONTANI = {
    "flock": ("wE", ("--timeout", "--wait", "--conflict-exit-code"), 1, (), ()),
    "script": ("cEIOBTmot", ("--command", "--echo", "--log-in", "--log-out", "--log-io", "--log-timing", "--logging-format",
                             "--output-limit"), 1, (), ("c", "--command")),
    "sg": ("", (), 1, (), ()), "taskset": ("", (), 1, (), ()), "watch": ("nq", ("--interval", "--equexit"), 0, (), ()),
    "strace": ("abeEIoOpPsSuUX", ("--attach", "--columns", "--env", "--output", "--string-limit", "--trace", "--user"), 0, (), ()),
    "unshare": ("RwSG", ("--root", "--wd", "--setuid", "--setgid", "--map-user", "--map-group", "--map-users", "--map-groups",
                         "--propagation", "--setgroups", "--monotonic", "--boottime"), 0, ("w", "--wd"), ()),
}
SEMPRE_UN_TESTO = {"sg", "watch"}  # il resto della riga, unito, è un testo per una shell
PRIMA_UN_NUMERO = {"timeout", "gtimeout", "chrt"}  # prima del comando vogliono la durata o la precedenza
FIND_LANCIA = {"-exec", "-execdir", "-ok", "-okdir"}
SU_COMANDO = re.compile(r"-[abd-zA-Z]*c(.*)|--(?:c|session-c)[a-z]*(?:=(.*))?", re.S)
CHIUDE_UN_GRUPPO = {"}", "done", "fi", "esac"}
DALL_INGRESSO = {"-", "/dev/stdin", "/dev/fd/0", "/proc/self/fd/0"}
VALORE_DI_SHELL = re.compile(r"[-+][A-Za-z]*[oO]|--rcfile|--init-file")
FINO_ALL_ACCENTO = re.compile(r"[^`\\]*(?:\\.[^`\\]*)*", re.S)
SCALA = re.compile(r"([A-Za-z]|-?\d+)\.\.([A-Za-z]|-?\d+)(?:\.\.-?\d+)?")
TANTE_GRAFFE, PAROLA_LUNGA = 64, 1000  # oltre, le graffe si aprono in modo più grosso: non devono rallentare
CONTI_E_VALORI = ("${", "((", "$[", "[", "{", "(c", "[v", "{v")  # "(c": tonda in un conto; "[v": in un ${…}
APRE_UN_GRUPPO = {"while", "until", "for", "select", "if", "case"}
FERMANO = {"kill", "pkill", "killall"}
# Una parola fatta solo di variabili: se sono vuote la shell la toglie e parte il comando dopo.
FORSE_VUOTA = re.compile(r"(?:\$(?:\w+|[@*])|\$\{[^{}]*\})+")
TANTE_OPZIONI = 40  # dopo il nome di una shell in mezzo alla riga si guardano al massimo queste parole
IN_FONDO = 6  # dentro quanti testi, uno nell'altro, si guarda


def _parola_di_fine(riga, i):
    """La parola di fine che comincia in `riga[i]`, come la legge la shell: (parola, con_apici, dove_finisce).

    La parola arriva fino a uno spazio o a uno fra `;&|<>()`. Gli apici e le barre si tolgono, e se ce n'è uno in
    un punto qualsiasi il testo conta come tra apici (`<<E'OF'` è `EOF` tra apici). Un apice che non si chiude
    sulla riga: nessuna parola (nel dubbio le righe dopo si guardano).
    """
    parola, con_apici = [], False
    while i < len(riga) and riga[i] not in FINE_PAROLA:
        c = riga[i]
        if c in "'\"":
            chiude = riga.find(c, i + 1)
            if chiude < 0:
                return None, False, i
            parola.append(riga[i + 1:chiude])
            con_apici, i = True, chiude + 1
        elif c == "\\":
            if i + 1 >= len(riga):
                return None, False, i  # barra in fondo alla riga: parola non finita, nel dubbio si guarda
            parola.append(riga[i + 1:i + 2])
            con_apici, i = True, i + 2
        else:
            parola.append(c)
            i += 1
    return ("".join(parola) or None), con_apici, i


def _vicino(pila):
    """Dove si è: `${` anche dentro le `[` e `{` contate in un `${…}`, altrimenti la cima della pila.

    Una `[` o `{` porta con sé dove è nata (`[v` dentro un `${…}`, `[` dentro un conto): basta guardare la cima,
    così anche mille parentesi una dentro l'altra non rallentano.
    """
    cima = pila[-1] if pila else None
    return "${" if cima in ("[v", "{v") else cima


def _inizio_incorporato(riga, pila):
    """Il primo `<<` della riga che apre davvero un testo incorporato: (trovato, commento).

    `trovato` è (parola, con_apici, dove comincia, dove finisce) oppure None; `commento` è vero se la riga finisce
    dentro un commento.
    `pila` dice dove siamo (fra apici, fra virgolette, dentro `$(`, `$'…'`, `${…}` o un conto) e passa da una riga
    all'altra: un `<<` fra apici, fra virgolette, in un commento, in `${…}` o in un conto è solo testo, `<<<` non
    apre niente, ma `"$(cat <<'EOF'` sì.
    """
    trovato, i = None, 0
    while i < len(riga):
        c, dove = riga[i], (pila[-1] if pila else None)
        if dove == "'":
            if c == "'":
                pila.pop()
            i += 1
        elif dove == "$'":
            if c == "'":
                pila.pop()
            i += 2 if c == "\\" else 1  # in $'…' la barra toglie forza anche all'apice
        elif c == "\\":
            i += 2
        elif dove == '"':
            if c == '"':
                pila.pop()
            elif riga.startswith("$((", i) or riga.startswith("$[", i):
                pila.append("((" if riga[i + 1] == "(" else "$[")  # un conto anche fra virgolette
                i += 2 if riga[i + 1] == "(" else 1
            elif riga.startswith("$(", i):
                pila.append("$(")
                i += 1
            i += 1
        elif c == "#" and (i == 0 or riga[i - 1] in " \t;&|()"):
            return trovato, True  # un commento arriva fino all'a capo
        elif riga.startswith("<<<", i):
            i += 3
        elif riga.startswith("<<", i) and dove not in CONTI_E_VALORI:
            inizio, i = i, i + (3 if riga.startswith("<<-", i) else 2)
            while i < len(riga) and riga[i] in " \t":
                i += 1
            parola, con_apici, i = _parola_di_fine(riga, i)
            if parola and trovato is None:
                trovato = (parola, con_apici, inizio, i)
        elif riga.startswith("$'", i):
            pila.append("$'")
            i += 2
        elif riga.startswith("${", i):
            pila.append("${")
            i += 2
        elif riga.startswith("$((", i) or (riga.startswith("((", i) and _vicino(pila) != "${"):
            pila.append("((")  # un conto: lì `<<` sposta i bit, non apre un testo
            i += 3 if c == "$" else 2
        elif riga.startswith("$[", i):
            pila.append("$[")  # il conto di una volta: `$[1<<2]`
            i += 2
        elif riga.startswith("))", i) and dove == "((":
            pila.pop()
            i += 2
        elif c in "[{" and dove in CONTI_E_VALORI:
            pila.append(c + ("v" if _vicino(pila) == "${" else ""))  # dentro un conto o un `${…}`: si contano
            i += 1
        elif c == "]" and dove in ("$[", "[", "[v") or c == "}" and dove in ("${", "{", "{v"):
            pila.pop()
            i += 1
        elif riga.startswith("$(", i):
            pila.append("$(")
            i += 2
        elif c == "(" and dove in CONTI_E_VALORI:
            if _vicino(pila) != "${":
                pila.append("(c")  # una tonda dentro un conto resta conto: lì `<<` sposta i bit
            i += 1  # dentro un `${…}` la tonda è solo una lettera
        elif c == ")" and dove == "(c":
            pila.pop()
            i += 1
        else:
            if c == "`" and dove == "`" or c == ")" and dove in ("$(", "(") or c == "}" and dove == "${":
                pila.pop()
            elif c in "'\"`(":
                pila.append(c)
            i += 1
    return trovato, False


def _barra_finale(riga):
    """Vero se la riga finisce con un numero dispari di barre rovesce: la shell la unisce alla riga dopo."""
    return (len(riga) - len(riga.rstrip("\\"))) % 2 == 1


def _lega_fuori(pezzo, stima):
    """Fuori dai testi la barra finale lega le righe, ma non dentro apici singoli, dentro `$'…'` o in un commento."""
    _, commento = _inizio_incorporato(pezzo, stima)
    return not commento and (not stima or stima[-1] not in ("'", "$'"))


def _riga_logica(linee, k, stima=None):
    """Unisce `linee[k]` alle righe dopo che la barra finale lega: (riga, k dopo).

    Si toglie la barra e l'a capo, senza spazio, come fa la shell. Con `stima` (una copia della pila) si è fuori
    dai testi e si guarda dove finisce ogni pezzo; senza, si è nel corpo di un testo senza apici e la barra lega
    sempre. Ogni pezzo si guarda una volta sola: un testo lunghissimo non rallenta.
    """
    parti = [linee[k]]
    k += 1
    while k < len(linee) and _barra_finale(parti[-1]) and (stima is None or _lega_fuori(parti[-1], stima)):
        parti[-1] = parti[-1][:-1]
        parti.append(linee[k])
        k += 1
    return "".join(parti), k


def _ha_comandi(testo):
    """Vero se nel testo c'è un `$(` o un accento grave, anche spezzato da una barra a fine riga."""
    unito = testo.replace("\\\n", "")
    return any(segno in unito for segno in ESEGUE_DENTRO)


def _fra_apici(testo):
    """Il testo come una parola sola della shell."""
    return "'" + testo.replace("'", "'\\''") + "'"


def _da_togliere(riga, pila, legge):
    """Il testo `<<` che comincia nella riga, come lo dà `_inizio_incorporato`, se non lo legge una shell."""
    trovato, _ = _inizio_incorporato(riga, pila)
    return trovato if trovato and not legge.search(riga) else (None, False)


def _separa_i_testi(comando, legge=SHELL_CHE_LEGGE):
    """Toglie i testi `<<EOF … EOF`, tranne quelli dati a una shell che li esegue: (comando, stringhe, testi).

    Se la riga di fine non arriva (per esempio `<<FINE` era solo scritto dentro un testo), quelle righe restano:
    nel dubbio si guardano. Restano anche quando la parola di fine è senza apici (`<<EOF`, non `<<'EOF'` né
    `<<\\EOF`) e dentro c'è `$(` o l'accento grave: la shell esegue quei comandi anche dentro un messaggio.
    Prima di cercare i `<<` si riuniscono le righe che finiscono con la barra (fuori dagli apici singoli e dai
    commenti), come fa la shell: `<<EO\\` + a capo + `F` è `<<EOF`, e il testo comincia dopo la riga intera.
    Dentro un testo senza apici si riuniscono anche le sue righe, per trovare la riga di fine come la shell.
    `legge` riconosce la riga di una shell che legge il testo: di solito solo le quattro shell di sempre.
    `stringhe` è il comando con ogni testo tolto scritto come `<<< '…'`; `testi` sono quelli tolti: (testo, con_apici).
    """
    righe, stringhe, testi, fine, sospese, con_apici, pila = [], [], [], None, [], False, []
    linee, k = comando.split("\n"), 0
    while k < len(linee):
        if fine is None:
            riga, k = _riga_logica(linee, k, list(pila))
            righe.append(riga)
            stringhe.append(riga)
            fine, con_apici, *posto = _da_togliere(riga, pila, legge)
            continue
        inizio = k
        riga, k = (linee[k], k + 1) if con_apici else _riga_logica(linee, k)
        if riga.strip() == fine:
            testo, prima = "\n".join(sospese), stringhe[-1]
            if not con_apici and _ha_comandi(testo):
                righe.extend(sospese)  # testo senza apici con comandi dentro: la shell li esegue, si guardano
            testi.append((testo, con_apici))
            stringhe[-1] = prima[:posto[0]] + "<<< " + _fra_apici(testo) + prima[posto[1]:]
            fine, sospese = None, []
        else:
            sospese.extend(linee[inizio:k])
    return "\n".join(righe + sospese), "\n".join(stringhe + sospese), testi


def _fino_alla_fine(linee, k, trovato, trattino):
    """Le righe del testo che comincia a `linee[k]`, con la riga di fine cercata come la cerca la shell: (righe, k dopo)."""
    fine, con_apici, corpo = trovato[0], trovato[1], []
    while k < len(linee):
        prima = k
        riga, k = (linee[k], k + 1) if con_apici else _riga_logica(linee, k)
        if (riga.lstrip("\t") if trattino else riga) == fine:
            break
        corpo += linee[prima:k]
    return corpo, k


def _testi_senza_apici(comando):
    """I testi `<<E` con la parola di fine senza apici, quelli più di fuori: (testo, se lo legge una shell).

    La shell di fuori esegue ogni `$(…)` che c'è dentro, anche in un altro testo fra apici, in un commento o fra
    apici singoli. Quelli incorporati dentro un testo già preso non si cercano: sono parte di lui.
    """
    testi, pila, linee, k = [], [], comando.split("\n"), 0
    while k < len(linee):
        riga, k = _riga_logica(linee, k, list(pila))
        trovato, _ = _inizio_incorporato(riga, pila)
        letto = LEGGE_TUTTE.search(riga) is not None
        if trovato is None or trovato[1] and letto:
            continue  # se una shell legge il testo così com'è, le sue righe sono comandi
        corpo, k = _fino_alla_fine(linee, k, trovato, riga.startswith("<<-", trovato[2]))
        if not trovato[1]:
            testi.append(("\n".join(corpo), letto))
    return testi


def _come_lo_riceve(testo):
    """Il testo di `<<E` come arriva al programma: la shell toglie le barre davanti a barra, dollaro e accento."""
    return re.sub(r"\\([\\`$\n])", lambda trovato: trovato[1].strip("\n"), testo)


def _eseguiti_dalla_shell_di_fuori(comando):
    """I `$(…)` di ogni testo `<<E` senza apici, e il testo come lo riceve una shell se dentro ci sono barre."""
    for testo, letto in _testi_senza_apici(comando):
        if _ha_comandi(testo):
            for lettore in _lettori(testo, incorporato=True):
                yield from lettore.sostituiti
        if letto and "\\" in testo:
            yield _come_lo_riceve(testo)


def _arrivati_a_una_shell(comando):
    """I testi `<<` che arrivano a una shell per una strada più lunga: `cat <<E | bash`, `. /dev/stdin <<E`."""
    _, stringhe, testi = _separa_i_testi(comando)
    lettori = _lettori(stringhe) if testi else []
    arrivano = {testo for lettore in lettori for testo in _testi_che_arrivano(lettore)}
    for testo, con_apici in testi:
        if testo in arrivano:
            yield testo
            if not con_apici:
                yield _come_lo_riceve(testo)


@lru_cache(maxsize=64)  # la cartella condivisa legge ogni riga due volte
def _nascosti_nei_testi(comando):
    """I comandi che stanno nei testi `<<` e che la lettura di sempre toglie (G49c)."""
    if "<<" not in comando:
        return ()
    return (*_eseguiti_dalla_shell_di_fuori(comando), *_arrivati_a_una_shell(comando))


def _a_strati(testi, dentro):
    """I testi e quelli che `dentro` trova in ognuno, uno strato alla volta e senza ripetere."""
    visti = {}
    for _ in range(IN_FONDO):
        testi = [testo for testo in dict.fromkeys(testi) if testo not in visti]
        visti.update(dict.fromkeys(testi))
        testi = [altro for testo in testi for altro in dentro(testo)]
    return list(visti)


def _senza_testi_incorporati(comando):
    """Il comando senza i testi incorporati, per il guardiano della cartella condivisa.

    I comandi nascosti nei testi (`_nascosti_nei_testi`) si aggiungono in fondo, ognuno in una riga sua fra accenti
    gravi: quel guardiano li legge a parte (con `_testi`), e quello che sta prima resta letto come sempre.
    """
    pulito = _separa_i_testi(comando)[0]
    aperto, spaiato = _apici_aperti(pulito), pulito.count("`") % 2
    for testo in _con_variabili_loro(list(dict.fromkeys(_nascosti_nei_testi(comando))), "__fuori"):
        if aperto:
            testo = re.sub(r"['\"\\]", "", testo)  # un apice rimasto aperto non deve chiudersi qui
        if spaiato:  # e neanche un accento grave
            pulito += "\n: $(" + re.sub("[`()]", "\n", testo) + ")"
            continue
        pezzi = testo.split("`")  # dentro ci sono già accenti gravi? Diventano `$(…)`
        pulito += "\n: `" + "".join(("$(", ")")[n % 2] + pezzo for n, pezzo in enumerate(pezzi, 1))[1:] + "`"
    return pulito


def _con_variabili_loro(testi, segno):
    """I testi con un altro nome per le variabili che cambiano, e davanti una riga che dà ai nomi nuovi il valore di prima.

    La cartella condivisa ricorda le variabili di ogni testo che legge. Quelle di una shell lanciata non escono da lei:
    senza un nome loro, un `X=/tmp` letto in più cambierebbe il `$X` di un comando letto dopo.
    """
    nomi = dict.fromkeys(nome for testo in testi for nome in ASSEGNA_UN_NOME.findall(testo) if nome != "of")  # `dd of=`
    if not nomi:
        return testi
    uno = f"(?:{'|'.join(nomi)})"
    usa = re.compile(rf"(?<![^\s;&|(){{}}`'\"]){uno}(?==)|(?<=\$){uno}\b|(?<=\${{){uno}\b")
    return ["\n".join(f"{nome}{segno}=${nome}" for nome in nomi),
            *(usa.sub(lambda trovato: trovato[0] + segno, testo) for testo in testi)]


def _apici_aperti(testo):
    """Vero se il testo finisce dentro un apice o delle virgolette: senza i pezzi chiusi ne resta uno solo."""
    return APICI_CHIUSI.sub("", testo) != ""


def righe_unite(testo, apici=True):
    """Il testo con le righe spezzate da `\\` e a capo riunite (uno spazio al posto dei due).

    Con `apici=True` anche un a capo dentro un testo tra apici singoli diventa uno spazio: lì è solo testo.
    Se un apice singolo resta aperto, gli a capo fra apici restano com'erano (nel dubbio si guardano).
    Si legge un carattere alla volta, senza formule che tornano indietro.
    """
    fuori, dentro, i = [], None, 0
    while i < len(testo):
        c = testo[i]
        if c == "\\" and dentro != "'" and i + 1 < len(testo):
            fuori.append("" if testo[i + 1] == "\n" else testo[i:i + 2])
            i += 2
            continue
        if c == "#" and dentro is None and (i == 0 or testo[i - 1] in " \t\n;&|()"):
            fine = testo.find("\n", i)
            fine = len(testo) if fine < 0 else fine
            fuori.append(testo[i:fine])  # un commento arriva fino all'a capo: lì gli apostrofi non aprono un testo
            i = fine
            continue
        if c in "'\"" and dentro in (None, c):
            dentro = None if dentro == c else c
        fuori.append(" " if c == "\n" and dentro == "'" and apici else c)
        i += 1
    if dentro == "'" and apici:
        return righe_unite(testo, apici=False)
    return "".join(fuori)


def _dentro_le_shell(testo, inizio=INIZIO_SHELL):
    """I testi fra apici dati a `bash -c`, `sh -c` o `eval`, uno dopo l'altro.

    Le opzioni fra la shell e l'apice si leggono una volta sola: si riparte da dove finiscono (G49b).
    """
    trovato = inizio.search(testo)
    while trovato:
        dopo, legge = trovato.end(), trovato.group().startswith("eval")
        if not legge:
            opzioni = OPZIONI.match(testo, dopo)
            dopo, ultima = opzioni.end(), (opzioni.group().split() or [""])[-1]
            legge = "c" in ultima or ultima == "-eval"
        interno = TESTO_FRA_APICI.match(testo, dopo) if legge else None
        if interno:
            yield _senza_apice(interno)
            dopo = interno.end()
        trovato = inizio.search(testo, dopo)


def _testi_di_sempre(comando, profondita=0, inizio=INIZIO_SHELL, legge=SHELL_CHE_LEGGE):
    """Il comando senza testi incorporati e i testi dati a `bash -c`, `sh -c` o `eval`: (testo, per_tutti).

    Il primo testo vale per tutti i comandi. Il secondo vale solo per git: lì un a capo resta un a capo anche
    fra apici singoli, così un apostrofo letto male (`l'ordine` in un messaggio) non nasconde le righe dopo.
    """
    pulito = _separa_i_testi(comando, legge)[0]
    yield righe_unite(pulito), True
    yield righe_unite(pulito, apici=False), False
    if profondita < 5:
        for interno in _dentro_le_shell(pulito, inizio):
            yield from _testi_di_sempre(interno, profondita + 1, inizio, legge)


def _letture(comando):
    """I testi di `_testi_di_sempre`, letti anche con le altre shell se il comando ne nomina una, e quelli nascosti nei `<<`.

    Una lettura in più si aggiunge e non sostituisce, neanche quella con una shell in più: togliere un testo dato a ksh
    può nascondere un `$(…)` che la shell di fuori esegue.
    """
    yield from _testi_di_sempre(comando)
    if NOMINA_LE_ALTRE.search(comando):
        yield from _testi_di_sempre(comando, 0, INIZIO_CON_KSH, LEGGE_CON_KSH)
        yield from _testi_di_sempre(comando, 0, INIZIO_TUTTE, LEGGE_TUTTE)
    for nascosto in _a_strati(_nascosti_nei_testi(comando), _nascosti_nei_testi):
        yield from _testi_di_sempre(nascosto)


@lru_cache(maxsize=64)
def _dati_a_una_shell(testo):
    """I testi che una shell legge come comandi, per la cartella condivisa.

    Quello di `trap` no: lì `rm "$file"` è di tutti i giorni, e fermerebbe comandi buoni.
    """
    dati = list(_nascosti_nei_testi(testo))
    for lettore in _lettori(_separa_i_testi(testo)[0]):
        dati += _testi_che_arrivano(lettore)
        for parole, _ in lettore.comandi:
            dati += _testi_da_eseguire(_apri_env(parole), trap=False)
    return tuple(dati)


def _testi(comando):
    """I testi da guardare per la cartella condivisa: quelli di sempre e poi quelli dati a una shell (G49c)."""
    yield from _testi_di_sempre(comando)
    for dato in _con_variabili_loro(_a_strati(_dati_a_una_shell(comando), _dati_a_una_shell), "__prima"):
        yield from _testi_di_sempre(dato)


def _senza_apice(trovato):
    return next(g for g in trovato.groups() if g is not None)


def _parole_vere(pezzo):
    """Le parole come le legge la shell: un testo fra apici resta una parola sola, apici e barre si tolgono."""
    return [PEZZO_DI_PAROLA.sub(_senza_apice, trovato.group()) for trovato in PAROLA.finditer(pezzo)]


def _viste(pezzo):
    """Le parole del pezzo in due modi: spezzate agli spazi (come sempre) e come le legge la shell (G48).

    Il secondo modo serve solo se ci sono apici o barre e, tolti quelli, compare «git» o «kill»: così un testo
    lunghissimo senza comandi non rallenta il guardiano.
    """
    yield pezzo.split()
    if re.search(r"git|kill", re.sub(r"['\"\\]", "", pezzo)) and re.search(r"['\"\\]", pezzo):
        yield _parole_vere(pezzo)


def _nome(parola):
    """Il nome del programma senza il percorso: `/usr/bin/git` è `git` (G49)."""
    return parola.rsplit("/", 1)[-1]


def _vuole_la_parola_dopo(opzione, lanciatore):
    """Vero se il valore dell'opzione è la parola dopo: `-n`, ma anche `-tn` (G49); in `-n1` e `-uP` è attaccato."""
    con_valore = LANCIATORI[lanciatore] if lanciatore in LANCIATORI else LONTANI[lanciatore]
    if opzione.startswith("--"):
        return opzione in con_valore
    for posto, lettera in enumerate(opzione[1:], 2):
        if "-" + lettera in con_valore:
            return posto == len(opzione)
        if lettera in VALORE_ATTACCATO.get(lanciatore, ""):
            return False
    return False


def _senza_prefissi(parole):
    """Le parole del comando vero, senza quello che sta davanti e lo lancia soltanto.

    Si tolgono `then`, `do`, `if`, `while`, `until` e simili, le variabili (`x=1`), le redirezioni (`>/dev/null`,
    `2>&1`, `> file`) e i comandi che lanciano il comando dopo (`sudo`, `command`, `env`, `nice`, `nohup`, `time -p`,
    `xargs`, `exec`, anche con il percorso) con le loro opzioni. `command -v` e `-V` dicono solo dov'è il comando: non lo lanciano.
    """
    i = 0
    while i < len(parole):
        parola = parole[i]
        if parola in PRIMA or ASSEGNAZIONE.match(parola):
            i += 1
        elif REDIREZIONE.match(parola):
            i += 2 if SOLO_REDIREZIONE.fullmatch(parola) else 1  # «> file»: anche la parola dopo è della redirezione
        elif _nome(parola) in LANCIATORI:
            lanciatore = _nome(parola)
            i += 1
            while i < len(parole) and parole[i].startswith("-"):  # anche «--», la fine delle opzioni
                if lanciatore == "command" and re.search("[vV]", parole[i]):
                    return []
                i += 2 if _vuole_la_parola_dopo(parole[i], lanciatore) else 1
        else:
            break
    return parole[i:]


def _accorciata(parola, lunga):
    """Vero se `parola` è `lunga` scritta per intero o accorciata come la accetta git (`--ha` per `--hard`)."""
    return lunga in parola or len(parola) >= 3 and lunga.startswith(parola)


def _risposta(parole):
    if not parole:
        return None
    scritto = re.sub(r"['\"\\]", "", parole[0])  # «\git», «"git"» e «g''it» sono sempre git
    nome = _nome(scritto)
    if re.match(r"(?:kill|pkill|killall)\b", scritto) or nome in FERMANO:
        return ("chiedi", MOTIVO_FERMA)
    if nome != "git":
        return None
    if "reset" in parole and any(_accorciata(p, "--hard") for p in parole[parole.index("reset") + 1:]):
        return ("blocca", MOTIVO_RESET)
    if "clean" in parole and any(PULIZIA_FORZATA.match(p) or _accorciata(p, "--force")
                                 for p in parole[parole.index("clean") + 1:]):
        return ("chiedi", MOTIVO_PULIZIA)
    return None


def _risposte(pezzo):
    """Le risposte per un pezzo di comando, guardato nei due modi di `_viste`."""
    for parole in _viste(pezzo):
        risposta = _risposta(_senza_prefissi(parole))
        if risposta:
            yield risposta


def _unite(prime, seconde):
    """Ogni parola di `prime` con in coda ogni parola di `seconde`, con un tetto quando sono tante."""
    tutte = (a + b for a in prime for b in seconde)
    return list(tutte if 1 in (len(prime), len(seconde)) else islice(tutte, TANTE_GRAFFE))


def _dentro_la_graffa(scelte, ultima):
    """Le parole di una graffa chiusa: `{a,b}` è `a` e `b`, `{a..c}` dà gli estremi, `{a}` resta com'è."""
    if scelte:
        return scelte + ultima
    scala = SCALA.fullmatch(ultima[0])
    return list(dict.fromkeys(scala.groups())) if scala else ["{" + parola + "}" for parola in ultima]


def _apri_graffe(parola):
    """Le parole che la shell fa da una parola con le graffe: `{git,reset}` è `git reset`, `g{it,}` è `git g` (G49b)."""
    if len(parola) > PAROLA_LUNGA:
        return [pezzo for pezzo in re.split("[{},]", parola) if pezzo]
    pila = [([], [""])]  # per ogni graffa aperta: le scelte già finite e quella che si sta leggendo
    for pezzo in re.split("([{},])", parola):
        scelte, ultima = pila[-1]
        if pezzo == "{":
            pila.append(([], [""]))
        elif pezzo == "," and len(pila) > 1:
            pila[-1] = (scelte + (ultima if len(scelte) < TANTE_GRAFFE else ultima[:1]), [""])
        elif pezzo == "}" and len(pila) > 1:
            pila.pop()
            pila[-1] = (pila[-1][0], _unite(pila[-1][1], _dentro_la_graffa(scelte, ultima)))
        else:
            pila[-1] = (scelte, _unite(ultima, [pezzo]))
    return [fatta for fatta in pila[0][1] if fatta] if len(pila) == 1 else [parola]


class _Comando:
    """Un comando mentre si legge: le parole finite e quella aperta (None fra una parola e l'altra).

    `stringhe` sono i testi dati con `<<<`. `condotta` sono i comandi già letti e uniti a questo con `|`; dentro, None
    sta per un gruppo fra parentesi. `dopo_il_tubo`: prima di lui c'è un `|`. `casi`: i `case` aperti. `gruppi`: quanti
    `while`, `if`, `{` e simili sono aperti dopo un `|`: a ogni comando lì dentro può arrivare quello che c'è prima.
    """

    def __init__(self, riceve=False):
        self.parole, self.aperta, self.redirezione, self.graffa = [], None, "", False
        self.stringhe, self.dopo_il_tubo, self.casi, self.gruppi = [], False, 0, int(riceve)
        self.condotta = self.condotta_nuova()

    def condotta_nuova(self):
        return [None] if self.gruppi else []

    def riceve(self):
        return self.dopo_il_tubo or self.gruppi > 0

    def aggiungi(self, testo):
        self.aperta = self.aperta or []
        self.aperta.append(testo)

    def chiudi_parola(self):
        if self.aperta is None:
            return
        parola, graffa = "".join(self.aperta), self.graffa
        self.aperta, self.graffa = None, False
        if self.redirezione:
            if self.redirezione == "<<<":
                self.stringhe.append(parola)
            self.redirezione = ""  # il file di `> file` o la parola di fine di `<<- EOF`: non è del comando
        elif parola == "{":
            self.parole = []  # un gruppo: dopo comincia un comando nuovo
            self.gruppi += self.riceve()
        else:
            self.parole.extend(_apri_graffe(parola) if graffa else [parola])

    def finito(self):
        """Il comando letto fin qui, come (parole, stringhe), oppure None; poi se ne comincia uno nuovo."""
        self.chiudi_parola()
        letto = (self.parole, self.stringhe) if self.parole or self.stringhe else None
        self.parole, self.stringhe, self.redirezione = [], [], ""
        if letto:
            self.condotta.append(letto)
            self._conta_i_casi(letto[0])
            self._conta_i_gruppi(letto[0])
        return letto

    def _conta_i_casi(self, parole):
        prima = next((parola for parola in parole if parola not in PRIMA), "")
        if prima == "case":
            self.casi += 1
        elif prima == "esac" and self.casi:
            self.casi -= 1

    def _conta_i_gruppi(self, parole):
        for parola in parole:
            if parola in APRE_UN_GRUPPO:
                self.gruppi += self.riceve()
            elif parola in CHIUDE_UN_GRUPPO and self.gruppi:
                self.gruppi -= 1
            if parola not in PRIMA:
                return


class _Lettore:
    """Legge un testo come la shell e ne dà i comandi, ognuno come lista di parole già senza apici (G49).

    `pila` dice dove siamo: `(` per un comando fra parentesi o dentro `$(…)`, l'accento grave, `"` e `${`. Ogni posto
    porta con sé il comando che si sta leggendo lì. Le redirezioni e i commenti si tolgono. Si va avanti un segno alla
    volta, senza tornare indietro. Se qualcosa resta aperto, si danno i comandi letti fin lì.
    Con `segue_i_casi` la `)` di `case x in a)` non chiude un `$(…)`; con `apre_le_graffe` `{a,b}` sono due parole; con
    `segue_i_processi` `<(…)` è una parola del comando, e quello che c'è dentro gli arriva come con `<<<`. Con
    `incorporato` il testo è quello di un `<<E` senza apici: contano solo `$(…)`, `${…}` e gli accenti gravi.

    Dopo `leggi` ci sono: `comandi`, ognuno (parole, stringhe); `condotte`, gli stessi comandi raggruppati dove li unisce
    `|`; `riletti`, i testi fra accenti gravi con una barra dentro, come la shell li legge la seconda volta;
    `sostituiti`, i testi dei `$(…)` e degli accenti gravi più di fuori.
    """

    def __init__(self, testo, segue_i_casi=False, apre_le_graffe=False, segue_i_processi=False, incorporato=False):
        self.testo, self.i, self.in_accento = testo, 0, False
        self.segue_i_casi, self.apre_le_graffe = segue_i_casi, apre_le_graffe
        self.segue_i_processi, self.processi, self.da_dare = segue_i_processi, 0, 0
        self.comandi, self.condotte, self.riletti, self.sostituiti = [], [], [], []
        self.sostituito = None  # il `$(…)` più di fuori ancora aperto: (altezza della pila prima di lui, dove comincia)
        self.pila = [("", _Comando())]
        if incorporato:
            self.pila.append(("<<", _Comando()))

    def leggi(self):
        while self.i < len(self.testo):
            dove = self.pila[-1][0]
            if dove in ('"', "<<"):
                self._fra_virgolette(dove)
            elif dove == "${":
                self._dentro_un_valore()
            else:
                self._fuori()
            if self.sostituito and len(self.pila) <= self.sostituito[0]:
                self._sostituito_finito(self.i - 1)
        if self.sostituito:
            self._sostituito_finito(self.i)
        for _, comando in self.pila:
            self._fine_condotta(comando)
        return self

    def _sostituito_finito(self, fine):
        self.sostituiti.append(self.testo[self.sostituito[1]:fine])
        self.sostituito = None

    def _fine_comando(self, comando):
        letto = comando.finito()
        if letto:
            self.comandi.append(letto)
        return letto if letto and letto[0] else None  # solo redirezioni: per chi legge i `|` lì non c'è un comando

    def _fine_condotta(self, comando):
        self._fine_comando(comando)
        if comando.condotta:
            self.condotte.append(comando.condotta)
        comando.condotta, comando.dopo_il_tubo = comando.condotta_nuova(), False

    def _prendi(self, quanti):
        """I prossimi segni, e si va avanti."""
        self.i += quanti
        return self.testo[self.i - quanti:self.i]

    def _letterale(self):
        """Un pezzo senza segni speciali, o un segno solo che qui è una lettera."""
        tratto = TRATTO.match(self.testo, self.i)
        self.pila[-1][1].aggiungi(self._prendi(len(tratto.group()) if tratto else 1))

    def _apre(self):
        """`$(`, `${` e l'accento grave valgono anche fra virgolette: vero se ce n'era uno."""
        comando = self.pila[-1][1]
        if self.testo.startswith("$(", self.i):
            comando.aggiungi(self._prendi(2))
            self.sostituito = self.sostituito or (len(self.pila), self.i)
            self.pila.append(("(", _Comando()))
        elif self.testo.startswith("${", self.i):
            comando.aggiungi(self._prendi(2))
            self.pila.append(("${", comando))
        elif self.testo[self.i] == "`":
            self._accento_grave(comando)
        else:
            return False
        return True

    def _accento_grave(self, comando):
        self.i += 1
        if not self.in_accento:
            comando.aggiungi("`")
            self.sostituito = self.sostituito or (len(self.pila), self.i)
            self._rileggi(FINO_ALL_ACCENTO.match(self.testo, self.i).group())
            self.pila.append(("`", _Comando()))
            self.in_accento = True
            return
        dove = None
        while dove != "`":  # chiude anche quello che lì dentro era rimasto aperto
            dove, comando = self.pila.pop()
            self._fine_condotta(comando)
        self.in_accento = False

    def _rileggi(self, dentro):
        """Fra accenti gravi la shell toglie le barre davanti a barra, dollaro e accento, poi legge da capo (G49b)."""
        if "\\" in dentro:
            self.riletti.append(re.sub(r"\\([\\`$])", r"\1", dentro))
            if self.pila[-1][0] == '"':  # fra virgolette toglie anche quella davanti alle virgolette
                self.riletti.append(re.sub(r"\\([\\`$\"])", r"\1", dentro))

    def _apici(self):
        """Apici, virgolette, `$'…'` e barra rovescia fuori dalle virgolette: vero se ce n'era uno."""
        c, comando = self.testo[self.i], self.pila[-1][1]
        dollaro = APICE_DOLLARO.match(self.testo, self.i) if c == "$" else None
        if dollaro:
            comando.aggiungi(SEQUENZA.sub(_sequenza, dollaro.group(1)).split("\0")[0])  # bash si ferma allo zero
            self.i = dollaro.end()
        elif c == "\\":
            comando.aggiungi(self._prendi(2)[1:])
        elif c == "'":
            chiude = self.testo.find("'", self.i + 1)
            chiude = len(self.testo) if chiude < 0 else chiude
            comando.aggiungi(self.testo[self.i + 1:chiude])
            self.i = chiude + 1
        elif c == '"' or self.testo.startswith('$"', self.i):
            comando.aggiungi("")
            self.i += 1 if c == '"' else 2
            self.pila.append(('"', comando))
        else:
            return False
        return True

    def _fra_virgolette(self, dove):
        c = self.testo[self.i]
        if c == dove:
            self.i += 1
            self.pila.pop()
        elif c == "\\":
            coppia = self._prendi(2)
            self.pila[-1][1].aggiungi(coppia[1:] if coppia[1:] in ('"', "\\", "$", "`") else coppia)
        elif not self._apre():
            self._letterale()

    def _dentro_un_valore(self):
        if self.testo[self.i] == "}":
            self.pila[-1][1].aggiungi(self._prendi(1))
            self.pila.pop()
        elif self.testo[self.i] == "'" and self.pila[-2][0] in ('"', "<<"):
            self._letterale()  # in "${x:-'}" l'apice è una lettera
        elif not self._apici() and not self._apre():
            self._letterale()

    def _fuori(self):
        if self._apici() or self._apre():
            return
        c, comando = self.testo[self.i], self.pila[-1][1]
        if self.segue_i_processi and self._processo(comando):
            return
        if c in "<>":
            self._redirezione(comando)
        elif c in ";&|\n()":
            self._separatore(c, comando)
        elif c.isspace():
            comando.chiudi_parola()
            self.i += 1
        elif c == "#" and comando.aperta is None:
            fine = self.testo.find("\n", self.i)
            self.i = len(self.testo) if fine < 0 else fine
        else:
            comando.graffa = comando.graffa or c == "{" and self.apre_le_graffe
            self._letterale()

    def _processo(self, comando):
        """`<(…)`, e `=(…)` di zsh all'inizio di una parola: vero se ce n'era uno."""
        zsh = self.testo[self.i] == "(" and comando.aperta == ["="]
        if not zsh and not self.testo.startswith("<(", self.i):
            return False
        if zsh:
            comando.aperta = None
        comando.chiudi_parola()
        comando.aggiungi("/dev/fd/0")
        self.i += 1 if zsh else 2
        self.pila.append(("<(", _Comando()))
        self.da_dare = self.da_dare if self.processi else len(self.comandi)
        self.processi += 1
        return True

    def _chiude_un_processo(self):
        """Quello che scrivono i comandi di `<(…)` arriva al comando che lo contiene."""
        comando = self.pila[-1][1]
        scritti = (testo for letto in self.comandi[self.da_dare:] for testo in _scritti(letto))
        comando.stringhe = list(dict.fromkeys([*comando.stringhe, *scritti]))
        self.da_dare, self.processi = len(self.comandi), self.processi - 1

    def _separatore(self, c, comando):
        doppio = self.testo.startswith("||", self.i)
        self.i += 2 if doppio else 1
        if c == "|" and not doppio:
            self._tubo(comando)
        elif c == "(":
            self._fine_comando(comando)
            self.pila.append(("(", _Comando(comando.riceve() or self.testo[self.i - 2:self.i - 1] == ">")))
        elif c not in "\n&" or self._fine_comando(comando) or not comando.dopo_il_tubo:  # `|&` e `|` a capo vanno avanti
            self._fine_condotta(comando)
        if c == ")" and self.pila[-1][0] in ("(", "<(") and not (self.segue_i_casi and comando.casi):
            dove, _ = self.pila.pop()
            if dove == "<(":
                self._chiude_un_processo()

    def _tubo(self, comando):
        letto = self._fine_comando(comando)
        if letto is None or letto[0][0] in CHIUDE_UN_GRUPPO:
            comando.condotta.append(None)
        comando.dopo_il_tubo = True

    def _redirezione(self, comando):
        if comando.aperta is not None and "".join(comando.aperta).isdigit():
            comando.aperta = None  # il `2` di `2>file`
        comando.chiudi_parola()
        comando.redirezione = SEGNO_REDIREZIONE.match(self.testo, self.i).group()
        self.i += len(comando.redirezione)


def _chiude_un_gruppo(parole):
    """Vero per `done`, `}` e simili, e quando dopo un `)` ci sono solo redirezioni."""
    return not parole or parole[0] in CHIUDE_UN_GRUPPO


def _sequenza(trovato):
    """Una sequenza di `$'…'` sciolta come fa la shell: `\\x67` e `\\147` sono `g`, `\\n` è un a capo."""
    esadecimale, ottale, altro = trovato[1] or trovato[2] or trovato[3], trovato[4], trovato[5]
    if esadecimale:
        return chr(min(int(esadecimale, 16), 0x10FFFF))
    return chr(int(ottale, 8)) if ottale else SEQUENZE_CORTE.get(altro, altro)


def _parole_di_env(valore):
    """Il testo di `env -S` in parole, come fa env: apici e barre contano, `;` e `|` sono lettere, `\\_` è uno spazio."""
    valore = valore.replace("\\_", " ")
    try:
        return shlex.split(valore)
    except ValueError:  # un apice lasciato aperto
        return valore.split()


def _opzioni_di_env(parole, i):
    """Le opzioni di un `env` da `parole[i]` in poi: (dove finiscono, quella con `-S` oppure None)."""
    while i < len(parole) and parole[i].startswith("-"):
        spezza = ENV_SPEZZA.fullmatch(parole[i])
        if spezza:
            return i, spezza
        i += 2 if _vuole_la_parola_dopo(parole[i], "env") else 1
    return i, None


def _apri_env(parole):
    """Le parole con il valore del primo `env -S` messo al suo posto, già spezzato.

    Dopo un `env` senza `-S` si riparte da dove finiscono le sue opzioni: un `env` in mezzo a loro (il valore di `-u`)
    ha davanti le stesse, già lette (G49b).
    """
    i = 0
    while i < len(parole):
        i += 1
        if _nome(parole[i - 1]) == "env":
            inizio = i
            i, spezza = _opzioni_di_env(parole, i)
            if spezza:
                attaccato = spezza[1] or spezza[2]
                resto = ([attaccato] if attaccato else []) + parole[i + 1:]
                return parole[:inizio] + _parole_di_env("".join(resto[:1])) + resto[1:]
    return parole


def _dopo_i_lontani(parole):
    """Le parole del comando lanciato da `timeout` e gli altri di `LONTANI` (G49b)."""
    while parole and _nome(parole[0]) in LONTANI:
        lanciatore, i = _nome(parole[0]), 1
        while i < len(parole) and parole[i].startswith("-"):
            i += 2 if _vuole_la_parola_dopo(parole[i], lanciatore) else 1
        parole = _senza_prefissi(parole[i + (lanciatore in PRIMA_UN_NUMERO):])
    return parole


def _senza_vuote(parole):
    """Le parole senza quelle davanti che possono essere vuote: `$vuota kill 3` è `kill 3` (G49c)."""
    i = 0
    while i < len(parole) and FORSE_VUOTA.fullmatch(parole[i]) and parole[i] not in SHELL:
        i += 1
    return parole[i:]


def _dopo_le_vuote(parole):
    """Come `_dopo_i_lontani`, ma si tolgono anche le parole che possono essere vuote."""
    prima = None
    while prima is None or len(parole) < len(prima):
        prima, parole = parole, _dopo_i_lontani(_senza_prefissi(_senza_vuote(parole)))
    return parole


def _opzioni_di_shell(parole, attaccate):
    """Le opzioni di una shell, `parole` senza il suo nome: (dove finiscono, se c'è `c`, se prima c'è `s`).

    Ogni `o` e ogni `O` vuole una parola dopo, anche unita ad altre lettere (`-co pipefail`). Con `attaccate` solo se è
    l'ultima lettera, come in zsh (`-oerrexit`).
    """
    i, con_c, con_s = 0, False, False
    while i < len(parole) and parole[i][:1] in ("-", "+") and parole[i] != "-":
        parola = parole[i]
        i += 1
        if parola.startswith("--"):
            i += VALORE_DI_SHELL.fullmatch(parola) is not None
            continue
        con_c = con_c or OPZIONE_C.fullmatch(parola) is not None
        con_s = con_s or not con_c and parola[0] == "-" and "s" in parola
        i += parola[-1:] in ("o", "O") if attaccate else parola.count("o") + parola.count("O")
    return i, con_c, con_s


def _testo_di_c(parole):
    """Il testo di `-c` dopo il nome di una shell, saltando i valori delle altre opzioni."""
    testi = []
    for attaccate in (False, True):
        i, con_c, _ = _opzioni_di_shell(parole, attaccate)
        testi += parole[i:i + 1] if con_c else []
    return testi


def _shell_in_mezzo(vere):
    """I testi di `-c` dopo una shell lanciata da un programma che non conosciamo (`timeout 5 bash -c '…'`)."""
    posti = [n for n, parola in enumerate(vere) if _nome(parola) in SHELL]
    testi, dopo_c = [testo for n in posti for testo in _testo_di_c(vere[n + 1:n + TANTE_OPZIONI])], False
    posto = posti[0] if posti else len(vere)
    for parola in vere[posto + 1:]:
        if OPZIONE_C.fullmatch(parola):
            dopo_c = True
        elif dopo_c and not parola.startswith("-"):
            testi.append(parola)
            dopo_c = False
    return testi


def _testi_di_su(vere):
    """I testi di `su -c '…'`, `su -c'…'` e `su --command='…'`, anche dopo un altro programma."""
    posto = next((n for n, parola in enumerate(vere) if _nome(parola) == "su"), len(vere))
    testi = []
    for n, parola in enumerate(vere[posto + 1:], posto + 2):
        comando = SU_COMANDO.fullmatch(parola)
        if comando:
            testi += [comando[1] or comando[2] or "".join(vere[n:n + 1])]
    return testi


def _testi_di_eval_e_trap(parole, trap):
    """Il testo di `eval` fra le parole davanti al comando e, se `trap` è vero, quello di `trap`.

    Si guarda anche dopo le parole che possono essere vuote. Di `eval` conta solo il primo: gli altri stanno dentro
    il suo testo, che si rilegge (prenderli tutti rendeva lentissima una riga piena di `eval`).
    """
    di_eval, di_trap, vere = [], [], None
    while vere is None or len(parole) < len(vere):
        vere = _senza_prefissi(parole)
        davanti = parole[:len(parole) - len(vere)]
        if "eval" in davanti and not di_eval:
            di_eval = [" ".join(parole[davanti.index("eval") + 1:])]
        if trap and vere[:1] == ["trap"]:
            di_trap = [parola for parola in vere[1:3] if not parola.startswith("-")][:1]
        parole = _senza_vuote(vere)
    return di_eval + di_trap


def _testi_da_eseguire(parole, trap=True):
    """I testi che il comando fa leggere di nuovo a una shell: quelli di `eval`, `bash -c`, `su -c` e `trap`."""
    vere = _senza_prefissi(parole)
    testi = _testi_di_eval_e_trap(parole, trap) + _testi_di_su(vere)
    return testi if vere[:1] == ["trap"] else testi + _shell_in_mezzo(vere)


def _legge_l_ingresso(parole):
    """Vero se il comando è una shell che prende i comandi da quello che le arriva: `bash`, `sh -s`, `timeout 5 bash -`.

    `bash -c '…'` e `bash script.sh` no: lì quello che arriva è un dato. `. /dev/stdin` e `source /dev/stdin` sì.
    """
    vere = _dopo_le_vuote(_senza_prefissi(_apri_env(parole)))
    if vere and vere[0] in (".", "source"):
        return any(parola in DALL_INGRESSO for parola in vere[1:3])
    if not vere or _nome(vere[0]) not in SHELL:
        return False
    for attaccate in (False, True):
        i, con_c, con_s = _opzioni_di_shell(vere[1:], attaccate)
        if con_s or not con_c and (i + 1 >= len(vere) or vere[i + 1] in DALL_INGRESSO):
            return True
    return False


def _scritti(comando):
    """I testi che un comando può mandare avanti con `|`: le sue parole insieme, quelle con uno spazio, le stringhe."""
    parole, stringhe = comando
    argomenti = _senza_prefissi(parole)[1:]
    prima = next((n for n, parola in enumerate(argomenti) if not parola.startswith("-")), len(argomenti))
    testi = [" ".join(argomenti[prima:]), *(parola for parola in argomenti if " " in parola or "\n" in parola), *stringhe]
    return testi + [SEQUENZA.sub(_sequenza, testo) for testo in testi if "\\" in testo]


def _testi_che_arrivano(lettore):
    """I testi che arrivano a una shell con `<<<`, `<(…)` o con `|` (G49b, G49c).

    Se a sinistra di `|` c'è un gruppo (`{ …; } | bash`), o se la shell sta dentro un gruppo dopo un `|`, si guardano
    tutti i comandi scritti prima della shell. `done <<< '…'` e `) <<< '…'` danno il testo alle shell del gruppo.
    """
    testi, da_guardare, fin_qui, dopo_un_gruppo = [], [], 0, set()
    leggono = {id(comando) for comando in lettore.comandi if _legge_l_ingresso(comando[0])}
    for condotta in lettore.condotte:
        shell = [n for n, comando in enumerate(condotta) if id(comando) in leggono]
        for n in shell:
            testi += condotta[n][1]
        prima = condotta[:shell[-1]] if shell else []
        if None in prima:
            dopo_un_gruppo.add(id(condotta[shell[-1]]))
        else:
            da_guardare += prima
    una_shell = False
    for n, comando in enumerate(lettore.comandi):
        fin_qui = n if id(comando) in dopo_un_gruppo else fin_qui
        una_shell = una_shell or id(comando) in leggono
        if una_shell and _chiude_un_gruppo(comando[0]):
            testi += comando[1]
    return testi + [testo for comando in da_guardare + lettore.comandi[:fin_qui] for testo in _scritti(comando)]


def _ferma_lanciato(parole):
    """`kill` lanciato da `find -exec` o da un programma di `LONTANI`: per gli altri è una parola comune (G49b)."""
    lanciati, pezzo = [_dopo_i_lontani(parole)], None
    for parola in parole:
        if parola in FIND_LANCIA:
            pezzo = []
            lanciati.append(pezzo)
        elif pezzo is not None:
            pezzo.append(parola)
    ferma, dopo = ("chiedi", MOTIVO_FERMA), _dopo_le_vuote(parole)
    if dopo and _nome(dopo[0]) in FERMANO:
        return ferma
    return ferma if any(_risposta(_senza_prefissi(uno)) == ferma for uno in lanciati) else None


def _risposta_in_mezzo(parole):
    """La rete del punto 7 di G49: un programma che non conosciamo può lanciare il `git` scritto dopo di lui."""
    posto = next((n for n, parola in enumerate(parole) if _nome(parola) == "git"), 0)
    return ("chiedi", MOTIVO_ALTRO) if posto and _risposta(parole[posto:]) else _ferma_lanciato(parole)


def _lettori(testo, incorporato=False):
    """Il testo letto da `_Lettore`, in modo semplice e poi, dove serve, seguendo i `case` e i `<(` e aprendo le graffe.

    Ogni lettura in più si aggiunge a quella semplice, non la sostituisce: così non libera niente.
    """
    casi = (False, True) if "case" in testo else (False,)
    graffe = (False, True) if "{" in testo and ("," in testo or ".." in testo) else (False,)
    processi = (False, True) if "<(" in testo or "=(" in testo else (False,)
    return [_Lettore(testo, *modo, incorporato).leggi() for modo in product(casi, graffe, processi)]


def _risposte_come_la_shell(testo, visti, profondita=0):
    """Le risposte leggendo il testo con `_Lettore`; `visti` sono i testi già letti, e a che profondità.

    Un testo si rilegge solo se torna più in alto: letto in fondo, quelli che ha dentro non si guardano.
    """
    if profondita >= visti.get(testo, IN_FONDO):
        return
    visti[testo] = profondita
    for lettore in _lettori(testo):
        interni = lettore.riletti + _testi_che_arrivano(lettore)
        for parole, _ in lettore.comandi:
            for _ in range(5):
                parole = _apri_env(parole)
            vere = _senza_prefissi(parole)
            yield from filter(None, (_risposta(vere) or _risposta_in_mezzo(vere),))
            interni += _testi_da_eseguire(parole)
        for sotto, _ in (coppia for interno in interni for coppia in _letture(interno)):
            yield from _risposte_come_la_shell(sotto, visti, profondita + 1)


def _di_git(risposta):
    return risposta[1] != MOTIVO_FERMA


def _righe_riunite_tutte(testo):
    """Il testo con ogni barra + a capo tolta, senza guardare apici, commenti o testi: la lettura più larga."""
    fuori, i = [], 0
    while i < len(testo):
        if testo[i] == "\\" and i + 1 < len(testo):
            fuori.append("" if testo[i + 1] == "\n" else testo[i:i + 2])
            i += 2
        else:
            fuori.append(testo[i])
            i += 1
    return "".join(fuori)


def _rete(comando, visti, profondita=0):
    """Rete di sicurezza: «git reset --hard» o «git clean -f» all'inizio di un comando, senza togliere nessun testo.

    Si guarda il comando così com'è e con le righe spezzate dalla barra riunite, e dentro i testi dati a
    `bash -c`, `sh -c` o `eval`. `kill` no: in un messaggio è una parola comune. Per lo stesso motivo qui non conta
    un «git» in mezzo alle parole (MOTIVO_ALTRO): in un messaggio è solo una frase.
    """
    for testo in (comando, _righe_riunite_tutte(comando)):
        for pezzo in SEPARATORI.split(testo):
            if any(_di_git(risposta) for risposta in _risposte(pezzo)):
                return True
        if any(_di_git(risposta) and risposta[1] != MOTIVO_ALTRO for risposta in _risposte_come_la_shell(testo, visti)):
            return True
        interni = {dentro for inizio in (INIZIO_SHELL, INIZIO_CON_KSH, INIZIO_TUTTE)
                   for dentro in _dentro_le_shell(testo, inizio)}
        if profondita < 5 and any(_rete(interno, visti, profondita + 1) for interno in interni):
            return True
    return False


def decidi(comando):
    risposte, visti = set(), {}
    for testo, per_tutti in _letture(comando or ""):
        for pezzo in SEPARATORI.split(testo):
            risposte.update(r for r in _risposte(pezzo) if per_tutti or _di_git(r))
        risposte.update(_risposte_come_la_shell(testo, visti))  # qui gli apici si leggono bene: vale anche per kill
    for risposta in (("blocca", MOTIVO_RESET), ("chiedi", MOTIVO_PULIZIA), ("chiedi", MOTIVO_FERMA),
                     ("chiedi", MOTIVO_ALTRO)):
        if risposta in risposte:
            return risposta
    return ("chiedi", MOTIVO_RETE) if _rete(comando or "", visti) else None
