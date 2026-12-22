"""Comandi che buttano via il lavoro o fermano programmi, ovunque comincino in una riga di Bash.

Un comando può cominciare all'inizio, dopo un a capo, dopo `;`, `&`, `|`, `(`, `{`, l'accento grave e `$(`, e
dopo le parole `then`, `do`, `else`, `elif`, `if`, `while`, `until`, `!` ed `eval`, dopo le variabili (`x=1`) e le
redirezioni, e dopo i comandi che ne lanciano un altro (`sudo`, `command`, `env`, `nice`, `nohup`, `time`, `xargs`,
`exec`) con le loro opzioni, anche scritti con il percorso (`/usr/bin/env`).
La parte davanti si legge come la legge la shell (G49, classe `_Lettore`): un `;` fra apici non separa, `$'…'` e
`$"…"` si sciolgono, il valore di `env -S` è un comando. Questa lettura si aggiunge a quella che spezza a ogni segno.
Se `git reset --hard` o `git clean -f` sta dopo un programma che non conosciamo (`find -exec`), si chiede il sì.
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
Rete di sicurezza: le shell (bash, zsh, sh, dash) non leggono sempre i testi allo stesso modo, quindi la lettura precisa
può sbagliare. Se non trova niente, si guarda anche il comando intero così com'è (righe con la barra riunite e no),
senza togliere i testi: se lì c'è `git reset --hard` o `git clean -f` all'inizio di un comando, si chiede il sì.
Si lavora a pezzi e a parole, senza formule che tornano indietro: un testo lunghissimo non rallenta il guardiano.
"""
import re
import shlex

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
PULIZIA_FORZATA = re.compile(r"-[a-zA-Z]*f")
DENTRO_SHELL = re.compile(r"""\b(?:bash|sh|zsh|dash)\s+(?:-[A-Za-z]+\s+)*?-[A-Za-z]*c[A-Za-z]*\s+(?:'([^']*)'|"((?:[^"\\]|\\.)*)")"""
                          r"""|\beval\s+(?:'([^']*)'|"((?:[^"\\]|\\.)*)")""")
# La lettura come la shell (G49): pezzi senza segni speciali, segni di redirezione, sequenze di `$'…'`.
TRATTO = re.compile(r"""[^\s'"\\$`;&|()<>{}#]+""")
SEGNO_REDIREZIONE = re.compile(r"<<-?|<[>&]?|>>?&?[|!]?")
APICE_DOLLARO = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)
SEQUENZA = re.compile(r"\\(?:x([0-9A-Fa-f]{1,2})|u([0-9A-Fa-f]{1,4})|U([0-9A-Fa-f]{1,8})|([0-7]{1,3})|(.))", re.S)
SEQUENZE_CORTE = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v"}
SHELL = {"bash", "sh", "zsh", "dash"}
OPZIONE_C = re.compile(r"-[abd-zA-Z]*c[A-Za-z]*")
FINE_PAROLA = " \t;&|<>()"
ESEGUE_DENTRO = ("$(", "`")
CONTI_E_VALORI = ("${", "((", "$[", "[", "{", "(c", "[v", "{v")  # "(c": tonda in un conto; "[v": in un ${…}
SHELL_CHE_LEGGE = re.compile(r"(?:^|[;&|(\s])(?:bash|sh|zsh|dash|eval|source|\.)\s+(?:-\S+\s+)*<<|"
                             r"(?:^|[;&|(\s])(?:bash|sh|zsh|dash)<<")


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

    `trovato` è (parola, con_apici) oppure None; `commento` è vero se la riga finisce dentro un commento.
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
            i += 3 if riga.startswith("<<-", i) else 2
            while i < len(riga) and riga[i] in " \t":
                i += 1
            parola, con_apici, i = _parola_di_fine(riga, i)
            if parola and trovato is None:
                trovato = (parola, con_apici)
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


def _senza_testi_incorporati(comando):
    """Toglie i testi `<<EOF … EOF`, tranne quelli dati a una shell che li esegue.

    Se la riga di fine non arriva (per esempio `<<FINE` era solo scritto dentro un testo), quelle righe restano:
    nel dubbio si guardano. Restano anche quando la parola di fine è senza apici (`<<EOF`, non `<<'EOF'` né
    `<<\\EOF`) e dentro c'è `$(` o l'accento grave: la shell esegue quei comandi anche dentro un messaggio.
    Prima di cercare i `<<` si riuniscono le righe che finiscono con la barra (fuori dagli apici singoli e dai
    commenti), come fa la shell: `<<EO\\` + a capo + `F` è `<<EOF`, e il testo comincia dopo la riga intera.
    Dentro un testo senza apici si riuniscono anche le sue righe, per trovare la riga di fine come la shell.
    """
    righe, fine, sospese, con_apici, pila = [], None, [], False, []
    linee, k = comando.split("\n"), 0
    while k < len(linee):
        if fine is None:
            riga, k = _riga_logica(linee, k, list(pila))
            righe.append(riga)
            trovato, _ = _inizio_incorporato(riga, pila)
            fine, con_apici = trovato if trovato and not SHELL_CHE_LEGGE.search(riga) else (None, False)
            continue
        inizio = k
        riga, k = (linee[k], k + 1) if con_apici else _riga_logica(linee, k)
        if riga.strip() == fine:
            unito = "\n".join(sospese).replace("\\\n", "")
            if not con_apici and any(s in unito for s in ESEGUE_DENTRO):
                righe.extend(sospese)  # testo senza apici con comandi dentro: la shell li esegue, si guardano
            fine, sospese = None, []
        else:
            sospese.extend(linee[inizio:k])
    return "\n".join(righe + sospese)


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


def _testi(comando, profondita=0):
    """Il comando senza testi incorporati e i testi dati a `bash -c`, `sh -c` o `eval`: (testo, per_tutti).

    Il primo testo vale per tutti i comandi. Il secondo vale solo per git: lì un a capo resta un a capo anche
    fra apici singoli, così un apostrofo letto male (`l'ordine` in un messaggio) non nasconde le righe dopo.
    """
    pulito = _senza_testi_incorporati(comando)
    yield righe_unite(pulito), True
    yield righe_unite(pulito, apici=False), False
    if profondita < 5:
        for trovato in DENTRO_SHELL.finditer(pulito):
            interno = next(g for g in trovato.groups() if g is not None)
            yield from _testi(interno, profondita + 1)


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
    con_valore = LANCIATORI[lanciatore]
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
    if re.match(r"(?:kill|pkill|killall)\b", scritto) or nome in ("kill", "pkill", "killall"):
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


class _Comando:
    """Un comando mentre si legge: le parole finite e quella aperta (None fra una parola e l'altra)."""

    def __init__(self):
        self.parole, self.aperta, self.redirezione = [], None, False

    def aggiungi(self, testo):
        self.aperta = self.aperta or []
        self.aperta.append(testo)

    def chiudi_parola(self):
        if self.aperta is None:
            return
        parola, self.aperta = "".join(self.aperta), None
        if self.redirezione:
            self.redirezione = False  # il file di `> file` o la parola di fine di `<<- EOF`: non è del comando
        elif parola == "{":
            self.parole = []  # un gruppo: dopo comincia un comando nuovo
        else:
            self.parole.append(parola)


class _Lettore:
    """Legge un testo come la shell e ne dà i comandi, ognuno come lista di parole già senza apici (G49).

    `pila` dice dove siamo: `(` per un comando fra parentesi o dentro `$(…)`, l'accento grave, `"` e `${`. Ogni posto
    porta con sé il comando che si sta leggendo lì. Le redirezioni e i commenti si tolgono. Si va avanti un segno alla
    volta, senza tornare indietro. Se qualcosa resta aperto, si danno i comandi letti fin lì.
    """

    def __init__(self, testo):
        self.testo, self.i, self.comandi, self.in_accento = testo, 0, [], False
        self.pila = [("", _Comando())]

    def leggi(self):
        while self.i < len(self.testo):
            dove = self.pila[-1][0]
            if dove == '"':
                self._fra_virgolette()
            elif dove == "${":
                self._dentro_un_valore()
            else:
                self._fuori()
        for _, comando in self.pila:
            self._fine_comando(comando)
        return self.comandi

    def _fine_comando(self, comando):
        comando.chiudi_parola()
        if comando.parole:
            self.comandi.append(comando.parole)
        comando.parole, comando.redirezione = [], False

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
            self.pila.append(("`", _Comando()))
            self.in_accento = True
            return
        dove = None
        while dove != "`":  # chiude anche quello che lì dentro era rimasto aperto
            dove, comando = self.pila.pop()
            self._fine_comando(comando)
        self.in_accento = False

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

    def _fra_virgolette(self):
        c = self.testo[self.i]
        if c == '"':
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
        elif self.testo[self.i] == "'" and self.pila[-2][0] == '"':
            self._letterale()  # in "${x:-'}" l'apice è una lettera
        elif not self._apici() and not self._apre():
            self._letterale()

    def _fuori(self):
        if self._apici() or self._apre():
            return
        c, comando = self.testo[self.i], self.pila[-1][1]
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
            self._letterale()

    def _separatore(self, c, comando):
        self.i += 1
        self._fine_comando(comando)
        if c == "(":
            self.pila.append(("(", _Comando()))
        elif c == ")" and self.pila[-1][0] == "(":
            self.pila.pop()

    def _redirezione(self, comando):
        if comando.aperta is not None and "".join(comando.aperta).isdigit():
            comando.aperta = None  # il `2` di `2>file`
        comando.chiudi_parola()
        comando.redirezione = True
        self.i = SEGNO_REDIREZIONE.match(self.testo, self.i).end()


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


def _apri_env(parole):
    """Le parole con il valore del primo `env -S` messo al suo posto, già spezzato."""
    for inizio in (n for n, parola in enumerate(parole) if _nome(parola) == "env"):
        i = inizio + 1
        while i < len(parole) and parole[i].startswith("-"):
            spezza = ENV_SPEZZA.fullmatch(parole[i])
            if spezza:
                attaccato = spezza[1] or spezza[2]
                resto = ([attaccato] if attaccato else []) + parole[i + 1:]
                return parole[:inizio + 1] + _parole_di_env("".join(resto[:1])) + resto[1:]
            i += 2 if _vuole_la_parola_dopo(parole[i], "env") else 1
    return parole


def _testi_da_eseguire(parole):
    """I testi che il comando fa leggere di nuovo a una shell: quelli di `eval` e quello di `bash -c`."""
    vere = _senza_prefissi(parole)
    davanti = parole[:len(parole) - len(vere)]
    testi = [" ".join(parole[davanti.index("eval") + 1:])] if "eval" in davanti else []
    if vere and _nome(vere[0]) in SHELL:
        dopo_c = vere[next((n for n, parola in enumerate(vere) if OPZIONE_C.fullmatch(parola)), len(vere)):]
        testi += [parola for parola in dopo_c if not parola.startswith("-")][:1]
    return testi


def _risposta_in_mezzo(parole):
    """La rete del punto 7 di G49: un programma che non conosciamo può lanciare il `git` scritto dopo di lui."""
    posto = next((n for n, parola in enumerate(parole) if _nome(parola) == "git"), 0)
    return ("chiedi", MOTIVO_ALTRO) if posto and _risposta(parole[posto:]) else None


def _risposte_come_la_shell(testo, visti, profondita=0):
    """Le risposte leggendo il testo con `_Lettore`; `visti` sono i testi già letti: ognuno si guarda una volta sola."""
    if testo in visti or profondita > 5:
        return
    visti.add(testo)
    for parole in _Lettore(testo).leggi():
        for _ in range(5):
            parole = _apri_env(parole)
        vere = _senza_prefissi(parole)
        yield from filter(None, (_risposta(vere) or _risposta_in_mezzo(vere),))
        for sotto, _ in (coppia for interno in _testi_da_eseguire(parole) for coppia in _testi(interno)):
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
        if profondita < 5 and any(_rete(next(g for g in trovato.groups() if g is not None), visti, profondita + 1)
                                  for trovato in DENTRO_SHELL.finditer(testo)):
            return True
    return False


def decidi(comando):
    risposte, visti = set(), set()
    for testo, per_tutti in _testi(comando or ""):
        for pezzo in SEPARATORI.split(testo):
            risposte.update(r for r in _risposte(pezzo) if per_tutti or _di_git(r))
        risposte.update(_risposte_come_la_shell(testo, visti))  # qui gli apici si leggono bene: vale anche per kill
    for risposta in (("blocca", MOTIVO_RESET), ("chiedi", MOTIVO_PULIZIA), ("chiedi", MOTIVO_FERMA),
                     ("chiedi", MOTIVO_ALTRO)):
        if risposta in risposte:
            return risposta
    return ("chiedi", MOTIVO_RETE) if _rete(comando or "", visti) else None
