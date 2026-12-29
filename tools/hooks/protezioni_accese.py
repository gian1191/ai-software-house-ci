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
CARTELLE_DI_SISTEMA = r"(?:/usr/local/bin|/usr/local/sbin|/usr/bin|/usr/sbin|/bin|/sbin|/opt/homebrew/bin)"  # solo-mac: ok (nome da riconoscere)
PATH_DI_SISTEMA = re.compile(r"\bPATH\s*=\s*[\"']?" + CARTELLE_DI_SISTEMA + r"(?:/?[\"':;\s]|$)")
# Un comando che nomina un foglio delle impostazioni di Claude e ci scrive sopra.
IMPOSTAZIONI = re.compile(r"\.claude/settings[\w.-]*\.json|managed-settings\.json")
SCRIVE = re.compile(r">|\btee\b|\bsed\b[^|;&]*\s-i|\b(?:mv|cp|rm|ln|truncate|install|chmod|dd|rsync|perl|jq)\b|"
                    r"\bpython\d*(?:\.\d+)?\b|\bnode\b|\bruby\b|write|dump")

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


def decidi_comando(comando, fuori_dal_recinto=False):
    if SPEGNE_CLAUDE.search(comando):
        return ("blocca", MOTIVO + "Non si spengono i guardiani né i permessi di Claude Code.")
    if CODA_SPENTA.search(comando):
        return ("blocca", MOTIVO + "LOAD_GUARD_OFF spegne la coda dei lavori pesanti: lancia il comando senza.")
    if RM_GUARD.search(comando) or PATH_DI_SISTEMA.search(comando):
        return ("blocca", MOTIVO + "Non si toglie e non si scavalca la guardia delle cancellazioni (rm-guard): "
                "lascia il PATH com'è.")
    if IMPOSTAZIONI.search(comando) and SCRIVE.search(comando):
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
    if not IMPOSTAZIONI.search(percorso):
        return None
    if SPEGNE_CLAUDE.search(testo) or CODA_SPENTA.search(testo):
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
