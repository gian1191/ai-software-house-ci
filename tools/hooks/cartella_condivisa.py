#!/usr/bin/env python3
"""Hook PreToolUse (Edit, Write, NotebookEdit, Bash): niente modifiche nel checkout condiviso.

Per Edit, Write e NotebookEdit guarda il file. Per Bash (ordine B77) legge il comando e ferma quello che agisce sulla
cartella condivisa o su un suo file fuori da `work/` e `runs/`: `rm`, `rmdir`, `mv`, `cp` verso di lei, `>` e `tee`
verso un suo file, e git con `checkout`, `reset`, `clean`, `stash`, `commit`, `merge`, `rebase`, `restore`, `switch`
o `pull` senza `--ff-only` quando lavora lì (`git -C`, `--git-dir`, `--work-tree`, un `cd` nella stessa riga, o la
cartella corrente). Per git conta solo `work/<tema>`: da `runs/` git cambia la cartella condivisa. Le letture passano.

La riga si legge con gli attrezzi di tools/comandi_distruttivi_regola.py (testi incorporati, `bash -c`, virgolette,
`env`, `sudo`, variabili davanti al comando), senza copiarli. `~`, `$HOME` e le variabili scritte nella riga o
nell'ambiente si sciolgono; `$(…)` e gli accenti gravi si guardano anche dentro; `>|` vale come `>`. La
cartella condivisa si trova con git (`--git-common-dir`) partendo da questo file e dalla cartella corrente, mai da
un percorso scritto a mano.
Nel dubbio (un percorso o una cartella che non si legge) si ferma se si è nella cartella condivisa o se la riga la
nomina; un percorso letto solo all'inizio (`~/$X`, `~/Ai-*`) conta per tutto quello che può esserci dentro.
Maiuscole e minuscole non contano per dire se un percorso è nella cartella condivisa (sul Mac `~/ai-software-house`
è la stessa cartella); per `work/` e `runs/` invece contano, così nel dubbio si ferma.

tools/comandi_distruttivi_regola.py si carica solo quando arriva un comando: se è rotto, le modifiche ai file
restano controllate e il comando è fermato con la frase di `comune.fermo` (uscita 2), mai lasciato passare.
"""
import os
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
GIT_CHE_SCRIVE = {"checkout", "reset", "clean", "stash", "commit", "merge", "rebase", "restore", "switch", "pull"}
_GIT_CON_VALORE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
_VARIABILE = re.compile(r"\$(\w+)")
_ASSEGNA = re.compile(r"([A-Za-z_]\w*)=(.*)", re.S)
_INCERTO = re.compile(r"[$`*?\[]")
_SOSTITUZIONE = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")
_TRA_APICI = re.compile(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"")
SCONOSCIUTO = "$__non_si_legge"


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


def _protetto(luogo, radice, liberi=FILE_LIBERI, anche_sopra=False):
    """`luogo` è (percorso, figli): vero se tocca la cartella condivisa fuori dalle sottocartelle `liberi`.

    Con `figli` conta tutto quello che c'è dentro il percorso; con `anche_sopra` conta anche una cartella che
    contiene la cartella condivisa (cancellare o spostare `~` porta via anche lei)."""
    percorso, figli = luogo
    if (figli or anche_sopra) and _dentro(radice, percorso):
        return True
    if not _dentro(percorso, radice):
        return False
    parti = percorso.split(os.sep)[radice.rstrip(os.sep).count(os.sep) + 1:] or ["."]
    return parti[0] not in liberi or (len(parti) == 1 and not figli)


def _espandi(parola, variabili):
    if parola == "~" or parola.startswith("~/"):
        parola = variabili.get("HOME", "") + parola[1:]
    return _VARIABILE.sub(lambda trovato: variabili.get(trovato.group(1), trovato.group(0)), parola)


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
    """`X=…` e `export X=…` all'inizio del comando: la variabile vale per il resto della riga."""
    for parola in parole[1:] if parole[:1] == ["export"] else parole:
        trovata = _ASSEGNA.fullmatch(parola)
        if trovata is None:
            return
        variabili[trovata.group(1)] = _espandi(trovata.group(2), variabili)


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


def _cp_destinazione(argomenti):
    for i, parola in enumerate(argomenti):
        if parola == "-t" and i + 1 < len(argomenti):
            return [argomenti[i + 1]]
        if parola.startswith("--target-directory="):
            return [parola.split("=", 1)[1]]
    altri = [parola for parola in argomenti if not parola.startswith("-")]
    return altri[-1:] if len(altri) > 1 else []


def _bersagli(parole):
    """(parole dei percorsi toccati, anche_sopra) per i comandi che cancellano, spostano o scrivono."""
    nome, argomenti = os.path.basename(parole[0]), parole[1:]
    if nome in ("rm", "rmdir", "mv"):
        return [parola for parola in argomenti if not parola.startswith("-")], True
    if nome == "tee":
        return [parola for parola in argomenti if not parola.startswith("-")], False
    if nome == "cp":
        return _cp_destinazione(argomenti), False
    return [], False


def _cartella(parola, cwd, variabili):
    """La cartella dove porta `cd parola` o `git -C parola`; None se non si legge (anche `cd -`)."""
    luogo = None if parola == "-" else _luogo(parola, cwd, variabili)
    return luogo[0] if luogo and not luogo[1] else None


def _git(parole, cwd, variabili):
    """I luoghi dove lavora un git che scrive (None se non si legge); [] se git solo legge."""
    dove, altri, i = cwd, [], 1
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
    if comando not in GIT_CHE_SCRIVE or (comando == "pull" and "--ff-only" in resto) or (
            comando == "stash" and resto[:1] in (["list"], ["show"])):
        return []
    return [None if dove is None else (dove, False)] + altri


def _testi(comando):
    """Il comando e i comandi dentro `$(…)` e gli accenti gravi; al loro posto resta una parola che non si legge."""
    testi, prima = [], None
    comando = re.sub(r"\$\{(\w+)\}", r"$\1", regola._senza_testi_incorporati(comando or "")).replace(">|", "> ")
    while prima != comando:
        prima = comando
        comando = _SOSTITUZIONE.sub(lambda t: testi.append(t.group(1) or t.group(2) or "") or SCONOSCIUTO, comando)
    return [comando] + testi


def _pezzi(testo):
    for interno, per_tutti in regola._testi(testo):
        if per_tutti:
            yield from regola.SEPARATORI.split(interno)


def decidi_comando(comando, cwd, radice, variabili):
    """("blocca", MOTIVO_COMANDO) se il comando tocca la cartella condivisa `radice`, altrimenti None."""
    _carica_regola()
    radice, variabili = os.path.realpath(radice), dict(variabili)
    incerti, nominata = False, False
    for testo in _testi(comando):
        dove = os.path.realpath(cwd)
        for pezzo in _pezzi(testo):
            parole = regola._parole_vere(pezzo)
            _ricorda(parole, variabili)
            letti = [_luogo(parola, dove, variabili) for parola in parole if parola.startswith(("/", "~", "$"))]
            nominata = nominata or any(luogo and not luogo[1] and _protetto(luogo, radice) for luogo in letti)
            parole = regola._senza_prefissi(parole)
            luoghi = [(_luogo(p, dove, variabili), False) for p in _redirezioni(pezzo)]
            if parole and parole[0] in ("cd", "pushd"):
                dove = _cartella(parole[1] if len(parole) > 1 else "~", dove, variabili)
            elif parole and os.path.basename(parole[0]) == "git":
                luoghi += [(luogo, "git") for luogo in _git(parole, dove, variabili)]
            elif parole:
                bersagli, anche_sopra = _bersagli(parole)
                luoghi += [(_luogo(parola, dove, variabili), anche_sopra) for parola in bersagli]
            for luogo, modo in luoghi:
                if luogo is None:
                    incerti = True
                    if dove is not None and _protetto((dove, True), radice, GIT_LIBERI if modo == "git" else FILE_LIBERI):
                        return ("blocca", MOTIVO_COMANDO)
                elif _protetto(luogo, radice, GIT_LIBERI if modo == "git" else FILE_LIBERI, modo is True):
                    return ("blocca", MOTIVO_COMANDO)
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
