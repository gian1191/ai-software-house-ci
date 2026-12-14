"""Comandi che buttano via il lavoro o fermano programmi, ovunque comincino in una riga di Bash.

Un comando può cominciare all'inizio, dopo un a capo, dopo `;`, `&`, `|`, `(`, `{`, l'accento grave e `$(`, e
dopo le parole `then`, `do`, `else`, `elif`, `!`, `eval`, `exec`, `nohup`, `time` e `sudo` con le sue opzioni.
Il testo tra virgolette dato a `bash -c`, `sh -c` o `eval` si guarda come un comando a sé. I testi incorporati
(`<<EOF … EOF`) sono testo, tranne quando vanno a una shell (`bash <<EOF`), quando la riga di fine non arriva o
quando la parola di fine è senza apici e dentro c'è `$(` o l'accento grave: lì la shell esegue quei comandi.
Le righe spezzate con la barra rovescia e a capo si riuniscono senza spazio, come fa la shell (anche `$\` + a capo +
`(` dentro un testo `<<EOF`), e un a capo dentro un testo tra apici singoli non apre un comando nuovo.
La parola di fine di un testo incorporato si legge come la legge la shell (`<<E-OF`, `<<E'OF'`), e un `<<` fra
apici, fra virgolette, in un commento o in `<<<` non apre nessun testo.
Un commento (`#` all'inizio di una parola) arriva fino all'a capo: un apostrofo lì dentro non apre un testo.
Si lavora a pezzi e a parole, senza formule che tornano indietro: un testo lunghissimo non rallenta il guardiano.
"""
import re

MOTIVO_RESET = "Mai «git reset --hard»: cancella lavoro senza poterlo riavere. Usa un ramo nuovo o chiedi a Titolare."
MOTIVO_PULIZIA = "«git clean» cancella i file non salvati: serve il sì di Titolare."
MOTIVO_FERMA = "I programmi non tuoi (casa, ufficio, fila) li ferma Titolare: serve il suo sì."
SEPARATORI = re.compile(r"\$\(|[;&|(){}\n`]")
PRIMA = {"then", "do", "else", "elif", "!", "eval", "exec", "nohup", "time"}
SUDO_CON_VALORE = {"-u", "-g", "-h", "-p", "-C", "-D", "-r", "-t", "-U", "-T"}
PULIZIA_FORZATA = re.compile(r"-[a-zA-Z]*f")
DENTRO_SHELL = re.compile(r"""\b(?:bash|sh|zsh|dash)\s+(?:-[A-Za-z]+\s+)*?-[A-Za-z]*c[A-Za-z]*\s+(?:'([^']*)'|"((?:[^"\\]|\\.)*)")"""
                          r"""|\beval\s+(?:'([^']*)'|"((?:[^"\\]|\\.)*)")""")
FINE_PAROLA = " \t;&|<>()"
ESEGUE_DENTRO = ("$(", "`")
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
            parola.append(riga[i + 1:i + 2])
            con_apici, i = True, i + 2
        else:
            parola.append(c)
            i += 1
    return ("".join(parola) or None), con_apici, i


def _inizio_incorporato(riga, pila):
    """Il primo `<<` della riga che apre davvero un testo incorporato: (parola, con_apici) oppure None.

    `pila` dice dove siamo (fra apici, fra virgolette, dentro `$(`) e passa da una riga all'altra: un `<<` fra
    apici, fra virgolette o in un commento è solo testo, `<<<` non apre niente, ma `"$(cat <<'EOF'` sì.
    """
    trovato, i = None, 0
    while i < len(riga):
        c, dove = riga[i], (pila[-1] if pila else None)
        if dove == "'":
            if c == "'":
                pila.pop()
            i += 1
        elif c == "\\":
            i += 2
        elif dove == '"':
            if c == '"':
                pila.pop()
            elif riga.startswith("$(", i):
                pila.append("$(")
                i += 1
            i += 1
        elif c == "#" and (i == 0 or riga[i - 1] in " \t;&|()"):
            break  # un commento arriva fino all'a capo
        elif riga.startswith("<<<", i):
            i += 3
        elif riga.startswith("<<", i):
            i += 3 if riga.startswith("<<-", i) else 2
            while i < len(riga) and riga[i] in " \t":
                i += 1
            parola, con_apici, i = _parola_di_fine(riga, i)
            if parola and trovato is None:
                trovato = (parola, con_apici)
        elif riga.startswith("$(", i):
            pila.append("$(")
            i += 2
        else:
            if c == "`" and dove == "`" or c == ")" and dove in ("$(", "("):
                pila.pop()
            elif c in "'\"`(":
                pila.append(c)
            i += 1
    return trovato


def _senza_testi_incorporati(comando):
    """Toglie i testi `<<EOF … EOF`, tranne quelli dati a una shell che li esegue.

    Se la riga di fine non arriva (per esempio `<<FINE` era solo scritto dentro un testo), quelle righe restano:
    nel dubbio si guardano. Restano anche quando la parola di fine è senza apici (`<<EOF`, non `<<'EOF'` né
    `<<\\EOF`) e dentro c'è `$(` o l'accento grave: la shell esegue quei comandi anche dentro un messaggio.
    Prima di cercarli si riuniscono le righe che finiscono con la barra, come fa la shell: `$\\` + a capo + `(`.
    """
    righe, fine, sospese, con_apici, pila = [], None, [], False, []
    for riga in comando.split("\n"):
        if fine is None:
            righe.append(riga)
            trovato = _inizio_incorporato(riga, pila)
            fine, con_apici = trovato if trovato and not SHELL_CHE_LEGGE.search(riga) else (None, False)
        elif riga.strip() == fine:
            unito = "\n".join(sospese).replace("\\\n", "")
            if not con_apici and any(s in unito for s in ESEGUE_DENTRO):
                righe.extend(sospese)  # testo senza apici con comandi dentro: la shell li esegue, si guardano
            fine, sospese = None, []
        else:
            sospese.append(riga)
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
    """Il comando senza testi incorporati e, uno per uno, i testi dati a `bash -c`, `sh -c` o `eval`."""
    pulito = _senza_testi_incorporati(comando)
    yield righe_unite(pulito)
    if profondita < 5:
        for trovato in DENTRO_SHELL.finditer(pulito):
            interno = next(g for g in trovato.groups() if g is not None)
            yield from _testi(interno, profondita + 1)


def _senza_prefissi(parole):
    """Le parole del comando vero, senza `then`, `do`, `sudo -u x` e simili davanti."""
    i = 0
    while i < len(parole):
        if parole[i] in PRIMA:
            i += 1
        elif parole[i] == "sudo":
            i += 1
            while i < len(parole) and parole[i].startswith("-"):
                i += 2 if parole[i] in SUDO_CON_VALORE else 1
        else:
            break
    return parole[i:]


def _risposta(parole):
    if not parole:
        return None
    if re.match(r"(?:kill|pkill|killall)\b", parole[0]):
        return ("chiedi", MOTIVO_FERMA)
    if parole[0] != "git":
        return None
    if "reset" in parole and any("--hard" in p for p in parole[parole.index("reset") + 1:]):
        return ("blocca", MOTIVO_RESET)
    if "clean" in parole and any(PULIZIA_FORZATA.match(p) for p in parole[parole.index("clean") + 1:]):
        return ("chiedi", MOTIVO_PULIZIA)
    return None


def decidi(comando):
    risposte = set()
    for testo in _testi(comando or ""):
        for pezzo in SEPARATORI.split(testo):
            risposta = _risposta(_senza_prefissi(pezzo.split()))
            if risposta:
                risposte.add(risposta)
    for azione, motivo in (("blocca", MOTIVO_RESET), ("chiedi", MOTIVO_PULIZIA), ("chiedi", MOTIVO_FERMA)):
        if (azione, motivo) in risposte:
            return (azione, motivo)
    return None
