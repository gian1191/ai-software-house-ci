"""Comandi che buttano via il lavoro o fermano programmi, ovunque comincino in una riga di Bash.

Un comando può cominciare all'inizio, dopo un a capo, dopo `;`, `&`, `|`, `(`, `{`, l'accento grave e `$(`, e
dopo le parole `then`, `do`, `else`, `elif`, `!`, `eval`, `exec`, `nohup`, `time` e `sudo` con le sue opzioni.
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

MOTIVO_RESET = "Mai «git reset --hard»: cancella lavoro senza poterlo riavere. Usa un ramo nuovo o chiedi a Titolare."
MOTIVO_PULIZIA = "«git clean» cancella i file non salvati: serve il sì di Titolare."
MOTIVO_FERMA = "I programmi non tuoi (casa, ufficio, fila) li ferma Titolare: serve il suo sì."
MOTIVO_RETE = ("Nel comando c'è «git reset --hard» o «git clean -f» dentro un testo che le shell possono leggere in modo "
               "diverso: nel dubbio serve il sì di Titolare.")
SEPARATORI = re.compile(r"\$\(|[;|(){}\n`]|(?<![<>])&")  # in «2>&1» la «&» non separa
PRIMA = {"then", "do", "else", "elif", "!", "eval", "nohup", "if", "while", "until"}
# Comandi che lanciano il comando scritto dopo, con le loro opzioni che prendono un valore (G48).
LANCIATORI = {
    "sudo": {"-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t", "-U", "-T"},
    "command": set(), "time": set(), "exec": {"-a"}, "nice": {"-n"},
    "env": {"-u", "-C", "-P", "--unset", "--chdir"},
    "xargs": {"-E", "-I", "-J", "-L", "-n", "-P", "-R", "-S", "-s", "-a", "-d"},
}
ASSEGNAZIONE = re.compile(r"[A-Za-z_]\w*(?:\[[^\]]*\])?\+?=")
REDIREZIONE = re.compile(r"\d*[<>]")
SOLO_REDIREZIONE = re.compile(r"\d*[<>]+[&|]?")
PAROLA = re.compile(r"""(?:[^\s'"\\]+|'[^']*'|"(?:[^"\\]|\\.)*"|\\.)+""", re.S)
PEZZO_DI_PAROLA = re.compile(r"""'([^']*)'|"((?:[^"\\]|\\.)*)"|\\(.)""", re.S)
PULIZIA_FORZATA = re.compile(r"-[a-zA-Z]*f")
DENTRO_SHELL = re.compile(r"""\b(?:bash|sh|zsh|dash)\s+(?:-[A-Za-z]+\s+)*?-[A-Za-z]*c[A-Za-z]*\s+(?:'([^']*)'|"((?:[^"\\]|\\.)*)")"""
                          r"""|\beval\s+(?:'([^']*)'|"((?:[^"\\]|\\.)*)")""")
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


def _senza_prefissi(parole):
    """Le parole del comando vero, senza quello che sta davanti e lo lancia soltanto.

    Si tolgono `then`, `do`, `if`, `while`, `until` e simili, le variabili (`x=1`), le redirezioni (`>/dev/null`,
    `2>&1`, `> file`) e i comandi che lanciano il comando dopo (`sudo`, `command`, `env`, `nice`, `time -p`,
    `xargs`, `exec`) con le loro opzioni. `command -v` e `-V` dicono solo dov'è il comando: non lo lanciano.
    """
    i = 0
    while i < len(parole):
        parola = parole[i]
        if parola in PRIMA or ASSEGNAZIONE.match(parola):
            i += 1
        elif REDIREZIONE.match(parola):
            i += 2 if SOLO_REDIREZIONE.fullmatch(parola) else 1  # «> file»: anche la parola dopo è della redirezione
        elif parola in LANCIATORI:
            con_valore = LANCIATORI[parola]
            i += 1
            while i < len(parole) and parole[i].startswith("-"):  # anche «--», la fine delle opzioni
                if parola == "command" and re.search("[vV]", parole[i]):
                    return []
                i += 2 if parole[i] in con_valore else 1
        else:
            break
    return parole[i:]


def _accorciata(parola, lunga):
    """Vero se `parola` è `lunga` scritta per intero o accorciata come la accetta git (`--ha` per `--hard`)."""
    return lunga in parola or len(parola) >= 3 and lunga.startswith(parola)


def _risposta(parole):
    if not parole:
        return None
    nome = re.sub(r"['\"\\]", "", parole[0])  # «\git», «"git"» e «g''it» sono sempre git
    if re.match(r"(?:kill|pkill|killall)\b", nome):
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


def _rete(comando, profondita=0):
    """Rete di sicurezza: «git reset --hard» o «git clean -f» all'inizio di un comando, senza togliere nessun testo.

    Si guarda il comando così com'è e con le righe spezzate dalla barra riunite, e dentro i testi dati a
    `bash -c`, `sh -c` o `eval`. `kill` no: in un messaggio è una parola comune.
    """
    for testo in (comando, _righe_riunite_tutte(comando)):
        for pezzo in SEPARATORI.split(testo):
            if any(risposta[1] != MOTIVO_FERMA for risposta in _risposte(pezzo)):
                return True
        if profondita < 5 and any(_rete(next(g for g in trovato.groups() if g is not None), profondita + 1)
                                  for trovato in DENTRO_SHELL.finditer(testo)):
            return True
    return False


def decidi(comando):
    risposte = set()
    for testo, per_tutti in _testi(comando or ""):
        for pezzo in SEPARATORI.split(testo):
            risposte.update(r for r in _risposte(pezzo) if per_tutti or r[1] != MOTIVO_FERMA)
    for azione, motivo in (("blocca", MOTIVO_RESET), ("chiedi", MOTIVO_PULIZIA), ("chiedi", MOTIVO_FERMA)):
        if (azione, motivo) in risposte:
            return (azione, motivo)
    return ("chiedi", MOTIVO_RETE) if _rete(comando or "") else None
