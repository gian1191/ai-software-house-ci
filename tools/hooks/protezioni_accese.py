#!/usr/bin/env python3
"""Hook PreToolUse (Bash, Edit, Write): nessuna sessione spegne una protezione, nemmeno per un momento o per una prova.

Regola di Titolare del 29/12/2026 («non bisogna mai togliere la protezione»): un controllore aveva spento la guardia
delle cancellazioni per fare una prova. Questo guardiano ferma i modi conosciuti di spegnere o scavalcare:
- i guardiani di Claude Code (`disableAllHooks`) e i permessi (`bypassPermissions`, «salta i permessi»);
- la coda dei lavori pesanti scritta a mano (`LOAD_GUARD_OFF`);
- la guardia delle cancellazioni del cloud (`rm-guard`) e un PATH che mette davanti i programmi veri (`/usr/bin`…);
- i fogli delle impostazioni di Claude cambiati da un comando;
- l'uscita dal recinto di Claude Code, tranne i comandi che parlano con GitHub (i giri pubblici del Mac: sì di
  Titolare del 29/12/2026, scheda «Sì, con l'eccezione GitHub»).

Il comando si legge com'è scritto e anche come lo riceve la shell (ordine K102): vale la lettura più severa.

LIMITE: un guardiano parte solo dove Claude Code carica le impostazioni della casa (Mac e Oracle). Nei thread e nei
controllori del cloud non parte: lì vale la regola scritta nel punto 8 di CLAUDE.md.
"""
import os
import re
import shlex
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

MOTIVO = ("Questa è una protezione e non si spegne mai, nemmeno per un momento o per una prova (regola di Titolare "
          "del 29/12/2026). Se ti blocca il lavoro, fermati e chiedi a Titolare. ")

# Parole che spengono i guardiani o i permessi di Claude Code, ovunque compaiano.
SPEGNE_CLAUDE = re.compile(r"disableAllHooks|bypassPermissions|dangerously-skip-permissions|"
                           r"skipDangerousModePermissionPrompt|allowManagedHooksOnly")
# `LOAD_GUARD_OFF=…` scritto a mano (anche `export`, `env`, `os.environ[...]`). Il codice della casa lo passa da sé ai
# suoi figli: quello non passa da qui.
CODA_SPENTA = re.compile(r"LOAD_GUARD_OFF[\"']?\]?\s*[=:]")
RM_GUARD = re.compile(r"rm-guard")
# Un PATH che comincia con una cartella dei programmi veri scavalca rm-guard e i programmi avvolti.
CARTELLE_DI_SISTEMA = r"(?i:/usr/local/bin|/usr/local/sbin|/usr/bin|/usr/sbin|/bin|/sbin|/opt/homebrew/bin)"  # solo-mac: ok (nome da riconoscere)
PATH_DI_SISTEMA = re.compile(r"\bPATH\s*=\s*[\"']?" + CARTELLE_DI_SISTEMA + r"(?:/?[\"':;\s]|$)")
# Un comando che nomina un foglio delle impostazioni di Claude e ci scrive sopra.
# Si cerca nel testo passato da `casefold()`: per il disco del Mac maiuscole e minuscole sono lo stesso nome.
IMPOSTAZIONI = re.compile(r"\.claude/[/.]*settings[\w.-]*\.json|managed-settings\.json")
SCRIVE = re.compile(r">|\btee\b|\bsed\b[^|;&]*\s-i|\b(?:mv|cp|rm|ln|truncate|install|chmod|dd|rsync|perl|jq)\b|"
                    r"\bpython\d*(?:\.\d+)?\b|\bnode\b|\bruby\b|write|dump")

# I pezzi di un comando, nell'ordine in cui la shell li riconosce.
PEZZO = re.compile(r"""(?P<nota>(?<![^\s;&|()<>])\#[^\n]*)
    |\\(?P<barra>.)
    |\$'(?P<codice>(?:[^'\\]|\\.)*)'?
    |'(?P<semplici>[^']*)'?
    |\$?"(?P<doppie>(?:[^"\\]|\\.)*)"?
    |(?P<fine>[\s;&|()<>])
    |(?P<altro>[^\s;&|()<>\\'"$]+|.)""", re.S | re.X)
NUMERO = r"x\{?([0-9a-fA-F]{1,2})\}?|u\{([0-9a-fA-F]{1,6})\}|u([0-9a-fA-F]{1,4})|U([0-9a-fA-F]{1,8})"
IN_CODICE = re.compile(r"\\(?:" + NUMERO + r"|([0-7]{1,3})|c(.)|(.))", re.S)
# Le stesse lettere scritte in codice in un testo che legge un altro programma (Python, JSON, printf).
NUMERI_OVUNQUE = re.compile(r"(?<!\\)\\+(?:" + NUMERO + r"|0?([0-7]{1,3}))")
LETTERE = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "v": "\v"}
SHELL = re.compile(r"(?:ba|z|da|k)?sh")

# Fuori dal recinto possono andare solo i comandi che parlano con GitHub.
PROGRAMMI_GITHUB = {"git", "gh"}
# Solo moduli protetti: fuori dal recinto non deve girare codice che un lavoro può cambiare (vedi
# tests/test_guardiani_import_protetti.py). Un modulo nuovo qui va prima protetto in tools/workspace.py.
MODULI_GITHUB = {"tools.pubblico_giro", "tools.controlli_pubblici"}
OPZIONI_CHE_LANCIANO = re.compile(r"-c|--config-env|--exec|--upload-pack|--receive-pack|alias$|extensions?$|ext$|!")
# Le prove che il Mac e Oracle a volte lanciano fuori dal recinto: escono solo con il sì di Titolare, ogni volta
# (scheda del 29/12/2026 13:22, «Chiedimelo ogni volta»).
# `tools.load_guard run … -- comando`: conta il comando dopo `--`, che deve essere anche lui una prova.
MODULI_DI_PROVA = {"unittest", "pytest", "tools.prove_di_regola", "tools.sonar_copertura", "tools.giri_da_oracle"}
CODA_PERMESSA = re.compile(r"(?:tail|head)(?:\s+-n)?(?:\s+-?\d+)?")


def _carattere(gruppi):
    """La lettera detta dai gruppi di `NUMERO` (esadecimale) o dal gruppo dopo (ottale)."""
    *esadecimali, ottale = gruppi
    valore = int(ottale, 8) % 256 if ottale else int(next(filter(None, esadecimali)), 16)
    return chr(valore) if valore < 0x110000 else ""


def _una_lettera(trovato):
    *numeri, controllo, lettera = trovato.groups()
    if controllo:  # per bash è un tasto di controllo, per zsh restano le lettere
        return chr(ord(controllo) % 32) if controllo in "IiJjMm" else "c" + controllo
    if lettera:
        return LETTERE.get(lettera, lettera)  # una lettera che non vuol dire niente: zsh toglie la barra
    return _carattere(numeri)


def _aperto(trovato):
    """Un pezzo di `PEZZO` come lo riceve il programma: senza virgolette e senza scrittura in codice."""
    tipo, testo = trovato.lastgroup, trovato.group(trovato.lastgroup)
    if tipo == "barra":
        return "" if testo == "\n" else testo
    if tipo == "codice":
        return IN_CODICE.sub(_una_lettera, testo).partition("\0")[0]  # bash si ferma al primo zero
    if tipo == "doppie":
        return re.sub(r"\\([$`\"\\\n])", lambda m: m[1].strip("\n"), testo)
    return testo


def _pezzi_e_parole(comando):
    """(i pezzi aperti, le parole del comando): None fra le parole vuol dire che lì comincia un altro comando."""
    pezzi, parole, nuova = [], [], True
    for trovato in PEZZO.finditer(comando):
        aperto, fine = _aperto(trovato), trovato.lastgroup == "fine"
        pezzi.append(aperto)
        if not fine and nuova:
            parole.append([aperto])
        elif not fine:
            parole[-1].append(aperto)
        elif aperto not in " \t\r":
            parole.append(None)
        nuova = fine
    return pezzi, [None if p is None else "".join(p) for p in parole]


def _dopo_eval(parole):
    """Le parole dopo ogni `eval` o `watch`, fino alla fine di quel comando."""
    testi = []
    for i, parola in enumerate(parole):
        if parola in ("eval", "watch"):
            dopo = [*parole[i + 1:], None]
            testi.append(" ".join(dopo[:dopo.index(None)]))
    return testi


def _un_giro(comando):
    """(il comando senza un giro di virgolette, i testi che un'altra shell può rileggere come comandi)."""
    pezzi, parole = _pezzi_e_parole(comando)
    una_shell = any(SHELL.fullmatch(os.path.basename(p)) for p in parole if p)
    dentro = [p for p in parole if p and re.search(r"\s", p)]
    if una_shell:
        dentro += [p for prima, p in zip(parole, parole[1:], strict=False) if p and re.fullmatch(r"-\w*c", prima or "")]
    return "".join(pezzi), dentro + _dopo_eval(parole)


def _senza_codice(testo):
    return NUMERI_OVUNQUE.sub(lambda m: _carattere(m.groups()), testo)


def _letture(comando):
    """Il comando com'è scritto e come lo leggono la shell e i programmi che lancia, un giro di virgolette alla volta."""
    if not re.search(r"[\\'\"]", comando):
        return [comando]
    lette, da_leggere = {comando: None}, [comando, *comando.replace("\\\n", "").split("\n")]
    righe, viste = [], set()
    while da_leggere:
        testo = da_leggere.pop()
        if testo in viste:
            continue
        viste.add(testo)
        aperto, dentro = _un_giro(testo)
        da_leggere += dentro
        righe.append(aperto)
    lette["\n".join(righe)] = None
    for testo in list(lette):
        lette[re.sub(r"\$?[\"']", "", _senza_codice(testo))] = None
    return list(lette)


def _nudo(comando):
    """Solo le lettere del comando, senza virgolette né barre: non dipende da dove le virgolette si aprono."""
    return re.sub(r"\$?[\"']|\\\n?", "", _senza_codice(comando))


def _parole(comando):
    lettore = shlex.shlex(comando, posix=True, punctuation_chars=";&|\n")
    lettore.whitespace = " \t\r"
    lettore.whitespace_split = True
    lettore.commenters = ""
    return list(lettore)


def _programma(parole):
    """(nome, parole dopo) del solo comando scritto, dopo assegnazioni e lanciatori; None se ce n'è più di uno."""
    i = 0
    while i < len(parole):
        dopo = comune.passa_il_lanciatore(parole, i)
        if dopo is None:
            break
        i = dopo[0]
    if i >= len(parole) or any(set(p) <= set(";&|\n") for p in parole if p):
        return None
    return os.path.basename(parole[i]), parole[i + 1:]


def _modulo(nome, resto):
    """Il modulo di `python -m modulo`, testo vuoto se non è così."""
    return "".join(resto[1:2]) if re.fullmatch(r"python\d*(?:\.\d+)?", nome) and resto[:1] == ["-m"] else ""


def _solo_github(parole):
    """True se le parole sono un solo comando GitHub (git, gh, o un modulo dei giri), dopo assegnazioni e lanciatori."""
    trovato = _programma(parole)
    if trovato is None:
        return False
    nome, resto = trovato
    if nome in PROGRAMMI_GITHUB:
        # git e gh possono lanciare altri programmi scritti nel comando (`git -c alias.x=!…`, `gh alias`): quelli no
        return not any(OPZIONI_CHE_LANCIANO.match(p) for p in resto)
    return _modulo(nome, resto) in MODULI_GITHUB


def _una_prova(parole):
    """True se le parole sono una sola prova (unittest, pytest, prove di regola, misura, controlli di Oracle)."""
    trovato = _programma(parole)
    if trovato is None:
        return False
    nome, resto = trovato
    if _modulo(nome, resto) == "tools.load_guard" and "--" in resto:
        return _una_prova(resto[resto.index("--") + 1:])
    return nome == "pytest" or _modulo(nome, resto) in MODULI_DI_PROVA


def _semplice(comando):
    """Le parole di un comando solo, al massimo con `cd cartella &&` davanti e `2>&1 | tail -N` dietro; None se no."""
    if re.search(r"\$\(|`|\$'|[<>]\s*[^&\s]", comando):
        return None
    testo = comando.strip()
    while (cd := re.match(r"cd\s+(\"[^\"$`\\]*\"|'[^']*'|[\w./~+-]+)\s*&&\s*", testo)):
        testo = testo[cd.end():]
    prima, tubo, dopo = testo.rpartition("|")
    if tubo and not prima.endswith("|") and CODA_PERMESSA.fullmatch(dopo.strip()):
        testo = prima
    testo = testo.rstrip().removesuffix("2>&1")
    try:
        return _parole(testo)
    except ValueError:  # un apice che non si chiude
        return None


def fuori_recinto_permesso(comando):
    """Un comando GitHub da solo."""
    parole = _semplice(comando)
    return parole is not None and _solo_github(parole)


def fuori_recinto_da_chiedere(comando):
    """Una prova da sola: esce dal recinto solo con il sì di Titolare, ogni volta."""
    parole = _semplice(comando)
    return parole is not None and _una_prova(parole)


def _si_vede(espressione, letture):
    return any(espressione.search(testo) for testo in letture)


def decidi_comando(comando, fuori_dal_recinto=False):
    letture = _letture(comando)
    tutte = [*letture, _nudo(comando)]
    if _si_vede(SPEGNE_CLAUDE, tutte):
        return ("blocca", MOTIVO + "Non si spengono i guardiani né i permessi di Claude Code.")
    if _si_vede(CODA_SPENTA, tutte):
        return ("blocca", MOTIVO + "LOAD_GUARD_OFF spegne la coda dei lavori pesanti: lancia il comando senza.")
    if _si_vede(RM_GUARD, tutte) or _si_vede(PATH_DI_SISTEMA, tutte):
        return ("blocca", MOTIVO + "Non si toglie e non si scavalca la guardia delle cancellazioni (rm-guard): "
                "lascia il PATH com'è.")
    if any(IMPOSTAZIONI.search(testo.casefold()) and SCRIVE.search(testo) for testo in letture):
        return ("blocca", MOTIVO + "Le impostazioni di Claude non si cambiano con un comando.")
    if fuori_dal_recinto and fuori_recinto_permesso(comando):
        return None
    if fuori_dal_recinto and fuori_recinto_da_chiedere(comando):
        return ("chiedi", "Questa prova vuole uscire dal recinto. Titolare, la lasci uscire questa volta? (scelta del "
                "29/12/2026: «chiedimelo ogni volta»)")
    if fuori_dal_recinto:
        return ("blocca", MOTIVO + "Fuori dal recinto vanno solo i comandi che parlano con GitHub (git, gh, i giri "
                "pubblici), da soli. Lancia questo comando dentro il recinto.")
    return None


def decidi_file(percorso, testo):
    """Solo i fogli delle impostazioni di Claude: negli altri file queste parole sono solo testo (prove, guide)."""
    if not IMPOSTAZIONI.search(percorso.casefold()) and not IMPOSTAZIONI.search(os.path.normpath(percorso).casefold()):
        return None
    letture = (testo, _senza_codice(testo))
    if _si_vede(SPEGNE_CLAUDE, letture) or _si_vede(CODA_SPENTA, letture):
        return ("blocca", MOTIVO + "Nelle impostazioni di Claude non si spengono guardiani, permessi o la coda.")
    percorso = os.path.abspath(os.path.expanduser(percorso))
    if not percorso.startswith(os.getcwd() + os.sep):
        return ("blocca", MOTIVO + "Le impostazioni di Claude fuori dal progetto le cambia solo Titolare.")
    return None


def da_evento(evento):
    nome = evento.get("tool_name") or ""
    if nome == "Bash":
        dati = evento.get("tool_input")
        fuori = isinstance(dati, dict) and dati.get("dangerouslyDisableSandbox") is True
        return decidi_comando(comune.campo(evento, "command"), fuori)
    if nome in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        testo = comune.campo(evento, "new_string") or comune.campo(evento, "content") \
            or comune.campo(evento, "new_source")
        dati = evento.get("tool_input")
        if isinstance(dati, dict) and isinstance(dati.get("edits"), list):
            testo += "\n".join(str(m.get("new_string", "")) for m in dati["edits"] if isinstance(m, dict))
        return decidi_file(comune.campo(evento, "file_path") or comune.campo(evento, "notebook_path"), testo)
    return None


if __name__ == "__main__":
    comune.esegui(da_evento, nel_dubbio="blocca")
