"""Comandi che buttano via il lavoro o fermano programmi, ovunque comincino in una riga di Bash.

Un comando può cominciare all'inizio, dopo un a capo, dopo `;`, `&`, `|`, `(`, `{`, l'accento grave e `$(`, e
dopo le parole `then`, `do`, `else`, `elif`, `!`, `eval`, `exec`, `nohup`, `time` e `sudo` con le sue opzioni.
Il testo tra virgolette dato a `bash -c`, `sh -c` o `eval` si guarda come un comando a sé. I testi incorporati
(`<<EOF … EOF`) sono testo, tranne quando vanno a una shell (`bash <<EOF`), quando la riga di fine non arriva o
quando la parola di fine è senza apici e dentro c'è `$(` o l'accento grave: lì la shell esegue quei comandi.
Le righe spezzate con la barra rovescia e a capo si riuniscono, e un a capo dentro un testo tra apici singoli non apre un comando nuovo.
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
INCORPORATO = re.compile(r"<<-?\s*(['\"\\]?)([A-Za-z_]\w*)['\"]?")
ESEGUE_DENTRO = ("$(", "`")
SHELL_CHE_LEGGE = re.compile(r"(?:^|[;&|(\s])(?:bash|sh|zsh|dash|eval|source|\.)\s+(?:-\S+\s+)*<<|"
                             r"(?:^|[;&|(\s])(?:bash|sh|zsh|dash)<<")


def _senza_testi_incorporati(comando):
    """Toglie i testi `<<EOF … EOF`, tranne quelli dati a una shell che li esegue.

    Se la riga di fine non arriva (per esempio `<<FINE` era solo scritto dentro un testo), quelle righe restano:
    nel dubbio si guardano. Restano anche quando la parola di fine è senza apici (`<<EOF`, non `<<'EOF'` né
    `<<\\EOF`) e dentro c'è `$(` o l'accento grave: la shell esegue quei comandi anche dentro un messaggio.
    """
    righe, fine, sospese, con_apici = [], None, [], False
    for riga in comando.split("\n"):
        if fine is None:
            righe.append(riga)
            trovato = INCORPORATO.search(riga)
            fine = trovato.group(2) if trovato and not SHELL_CHE_LEGGE.search(riga) else None
            con_apici = bool(trovato and trovato.group(1))
        elif riga.strip() == fine:
            if not con_apici and any(s in r for r in sospese for s in ESEGUE_DENTRO):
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
            fuori.append(" " if testo[i + 1] == "\n" else testo[i:i + 2])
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
