#!/usr/bin/env python3
"""Hook PreToolUse (Bash, Read, Edit, Write, NotebookEdit): protegge runs/revisioni, revisore.key e .config/ai-house."""
import os
import re
import shlex
import sys

_QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _QUI)
sys.path.insert(0, os.path.dirname(os.path.dirname(_QUI)))
import comune
from tools.comandi_distruttivi_regola import righe_unite

PROTETTI = ("runs/revisioni", "revisore.key", ".config/ai-house")
SEGRETI = ("revisore.key", ".config/ai-house")  # non si leggono neppure: con la chiave si firma da soli

COMANDO_REVISORE = re.compile(r"^\s{0,5}(?:\S{0,200}python\S{0,50})\s{1,5}(?:-m\s{1,5}tools\.revisore|\S{0,200}tools/revisore\.py)\s{1,5}[A-Za-z0-9][A-Za-z0-9._-]{0,100}\s{0,5}$")

LETTURA_SEMPLICE = re.compile(r"(?:ls|cat|head|tail|stat)(?: +-[A-Za-z0-9]+){0,5} +runs/revisioni(?:/[A-Za-z0-9._/-]*)? *")

MOTIVO = "Le revisioni e la chiave del Revisore non si toccano: le scrive solo python -m tools.revisore <tema>."
MOTIVO_BASH = (MOTIVO + " Cercare o citare queste parole si può: grep 'revisore.key' cartella, git log -- runs/revisioni, "
               "il testo di -m, --body o --title, cat runs/revisioni/tema.json | head. Leggere la chiave o scrivere i fogli no.")

# Giudizio 945, nota 2: lavori puliti che nominano le parole protette solo come testo o leggono i fogli.
TAGLI = ";&|()<>\n"
SEPARATORI = {";", "&", "&&", "|", "||", "|&", "(", ")", ";;", "\n"}
GREP = {"grep", "egrep", "fgrep", "rg"}
GREP_ESPRESSIONE = {"-e", "--regexp"}
GREP_CON_VALORE = {"-A", "-B", "-C", "-m", "--max-count", "--context", "--after-context", "--before-context",
                   "-f", "--file"}  # il valore resta: -f legge un file
GIT_CON_MESSAGGIO = {"commit", "tag", "notes", "merge"}
TESTO_MESSAGGIO = {"-m", "--message", "--body", "--title", "--subject", "--notes"}
TESTO_MESSAGGIO_ATTACCATO = re.compile(r"--(?:message|body|title|subject|notes)=")
MESSAGGIO_INCORPORATO = re.compile(r"(?:^|&&|;)\s*(?:git\s+(?:commit|tag)|gh\s+(?:pr|issue|release))\b[^|;&<>]*"
                                   r"<<-?\s*(['\"]?)([A-Za-z_]\w*)\1[^|;&<>]*$")
GIT_LETTURA = re.compile(r"git +(?:log|show|diff|blame|status|ls-files)"
                         r"(?: +(?!--output)[A-Za-z0-9._~^/:=@%+-]{1,200}){0,20} *")
FILTRO = re.compile(r" *(?:head|tail|wc|sort|uniq|less|jq|grep)"
                    r"(?: +(?:-[A-Za-z0-9-]{1,30}|[0-9]{1,9}|'[^'$`\\]{0,200}'|\"[^\"$`\\]{0,200}\"|[A-Za-z0-9._=,:-]{1,200})){0,10} *")


def decidi(strumento, percorso, comando):
    strumento = strumento or ""
    percorso = percorso or ""
    comando = comando or ""
    if strumento in ("Edit", "Write", "NotebookEdit"):
        if any(p in percorso for p in PROTETTI):
            return ("blocca", MOTIVO)
    if strumento == "Read" and any(p in percorso for p in SEGRETI):
        return ("blocca", MOTIVO)
    if strumento == "Bash":
        if not isinstance(comando, str):
            raise TypeError("il comando non è un testo")  # nel dubbio il guardiano ferma
        if not any(p in comando for p in PROTETTI) or COMANDO_REVISORE.match(comando):
            return None
        if _lettura_dei_fogli(comando) or _solo_come_testo(comando):
            return None
        return ("blocca", MOTIVO_BASH)
    return None


def _semplice(pezzo):
    """Una lettura dei fogli in runs/revisioni scritta in modo semplice: niente «..», asterischi o virgolette."""
    if any(p in pezzo for p in SEGRETI) or ".." in pezzo:
        return False
    return bool(LETTURA_SEMPLICE.fullmatch(pezzo.strip()) or GIT_LETTURA.fullmatch(pezzo.strip()))


def _lettura_dei_fogli(comando):
    """`cat runs/revisioni/tema.json`, `git log -- runs/revisioni`, anche seguiti da `| head` e simili filtri."""
    if re.search(r"[;&<>()`$\n\\*?\[\]{}]", comando) or "||" in comando:
        return False
    primo, *filtri = comando.split("|")
    return _semplice(primo) and all(FILTRO.fullmatch(f) and not any(p in f for p in PROTETTI) for f in filtri)


def _senza_messaggi_incorporati(comando):
    """Toglie il testo `<<EOF … EOF` dato a `git commit`, `git tag` o `gh pr|issue|release`: è un messaggio.

    Si toglie solo se la shell non esegue niente lì dentro: parola di fine tra apici (`<<'EOF'`), oppure
    testo senza `$` né accento grave. Con `<<EOF` la shell esegue `$(…)` e il risultato finisce nel messaggio.
    Se la riga di fine non arriva, il testo resta (nel dubbio si guarda).
    """
    righe, fine, tra_apici, sospese = [], None, False, []
    for riga in comando.split("\n"):
        if fine is None:
            righe.append(riga)
            trovato = MESSAGGIO_INCORPORATO.search(riga)
            fine, tra_apici = (trovato.group(2), bool(trovato.group(1))) if trovato else (None, False)
        elif riga.strip() == fine:
            if not tra_apici and any("$" in r or "`" in r for r in sospese):
                righe.extend(sospese)  # la shell lo esegue: si guarda come un comando
            righe.append(riga)
            fine, sospese = None, []
        else:
            sospese.append(riga)
    return "\n".join(righe + sospese)


def _parole(comando):
    lettore = shlex.shlex(righe_unite(_senza_messaggi_incorporati(comando), apici=False), posix=True, punctuation_chars=TAGLI)
    lettore.whitespace = " \t\r"
    lettore.commenters = ""  # nel dubbio anche un commento si guarda (dentro un testo <<EOF non è un commento)
    lettore.whitespace_split = True
    return list(lettore)


def _testo_togliibile(parola):
    return parola not in SEPARATORI and not set(parola) <= set(TAGLI) and "$" not in parola and "`" not in parola


def _solo_come_testo(comando):
    """Vero se le parole protette compaiono solo come testo cercato (grep) o testo di un messaggio (-m, --body…)."""
    try:
        parole = _parole(comando)
    except ValueError:
        return False  # apici non chiusi: nel dubbio si ferma
    resto, inizio, i = [], True, 0
    while i < len(parole):
        parola = parole[i]
        if parola in SEPARATORI:
            resto.append(parola)
            inizio, i = True, i + 1
            continue
        if inizio and (parola in GREP or (parola == "git" and parole[i + 1:i + 2] == ["grep"])):
            i = _dopo_grep(parole, i + (2 if parola == "git" else 1), resto)
        elif inizio and (parola == "gh" or (parola == "git" and parole[i + 1:i + 2] and parole[i + 1] in GIT_CON_MESSAGGIO)):
            i = _dopo_messaggio(parole, i, resto)
        else:
            resto.append(parola)
            i += 1
        inizio = False
    return not any(p in parola for parola in resto for p in PROTETTI)


def _dopo_grep(parole, i, resto):
    """Salta il testo cercato da grep (`-e testo`, oppure la prima parola che non è un'opzione); il resto rimane."""
    con_espressione = False
    while i < len(parole) and parole[i] not in SEPARATORI:
        parola = parole[i]
        if parola in GREP_ESPRESSIONE and i + 1 < len(parole) and _testo_togliibile(parole[i + 1]):
            con_espressione, i = True, i + 2
        elif parola in GREP_CON_VALORE:
            resto.extend(parole[i:i + 2])
            i += 2
        elif parola == "--":
            i += 1
            break
        elif parola.startswith("-") and not parola.startswith("--") and "f" in parola[1:]:
            resto.extend(parole[i:i + 2])  # -rf, -hf…: dopo c'è il file da leggere, resta da guardare
            i += 2
        elif parola.startswith("-"):
            resto.append(parola)
            i += 1
        else:
            break
    if not con_espressione and i < len(parole) and _testo_togliibile(parole[i]):
        i += 1
    while i < len(parole) and parole[i] not in SEPARATORI:
        resto.append(parole[i])
        i += 1
    return i


def _dopo_messaggio(parole, i, resto):
    """In `git …` e `gh …` salta il testo dopo -m, --message, --body, --title; il resto rimane."""
    while i < len(parole) and parole[i] not in SEPARATORI:
        parola = parole[i]
        if parola in TESTO_MESSAGGIO and i + 1 < len(parole) and _testo_togliibile(parole[i + 1]):
            i += 2
        elif TESTO_MESSAGGIO_ATTACCATO.match(parola) and _testo_togliibile(parola):
            i += 1
        else:
            resto.append(parola)
            i += 1
    return i


def da_evento(evento):
    if not isinstance(evento, dict):
        return None
    strumento = evento.get("tool_name", "")
    tool_input = evento.get("tool_input")
    if not isinstance(tool_input, dict):
        tool_input = {}
    percorso = tool_input.get("file_path")
    if percorso is None:
        percorso = tool_input.get("notebook_path")
    comando = tool_input.get("command")
    return decidi(strumento, percorso if isinstance(percorso, str) else (percorso or ""),
                 comando if isinstance(comando, str) else (comando or ""))


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
