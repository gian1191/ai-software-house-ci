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
CARTELLE_DI_SISTEMA = r"(?:/usr/local/bin|/usr/local/sbin|/usr/bin|/usr/sbin|/bin|/sbin|/opt/homebrew/bin)"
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
SEPARATORI = {";", "&&", "||", "|", "&", "\n"}
CODA_PERMESSA = re.compile(r"\s*(?:2>&1\s*)?(?:\|\s*(?:tail|head)(?:\s+-n)?(?:\s+-?\d+)?\s*)?$")


def _parole(comando):
    lettore = shlex.shlex(comando, posix=True, punctuation_chars=";&|")
    lettore.whitespace_split = True
    lettore.commenters = ""
    return list(lettore)


def _solo_github(parole):
    """True se le parole sono un solo comando GitHub (git, gh, o un modulo dei giri), dopo assegnazioni e lanciatori."""
    i = 0
    while i < len(parole):
        dopo = comune.passa_il_lanciatore(parole, i)
        if dopo is None:
            break
        i = dopo[0]
    if i >= len(parole) or any(p in SEPARATORI for p in parole):
        return False
    nome = os.path.basename(parole[i])
    if nome in PROGRAMMI_GITHUB:
        # git e gh possono lanciare altri programmi scritti nel comando (`git -c alias.x=!…`, `gh alias`): quelli no
        return not any(OPZIONI_CHE_LANCIANO.match(p) for p in parole[i + 1:])
    if re.fullmatch(r"python\d*(?:\.\d+)?", nome) and parole[i + 1:i + 2] == ["-m"]:
        return "".join(parole[i + 2:i + 3]) in MODULI_GITHUB
    return False


def fuori_recinto_permesso(comando):
    """Un comando GitHub, al massimo con `cd cartella &&` davanti e `2>&1 | tail -N` dietro."""
    if re.search(r"\$\(|`|<\(|>\(|\$'|[<>]\s*[^&\s]", comando):
        return False
    testo = comando.strip()
    while (cd := re.match(r"cd\s+(\"[^\"$`\\]*\"|'[^']*'|[\w./~+-]+)\s*&&\s*", testo)):
        testo = testo[cd.end():]
    coda = CODA_PERMESSA.search(testo)
    testo = testo[:coda.start()] if coda else testo
    try:
        return _solo_github(_parole(testo))
    except ValueError:  # un apice che non si chiude
        return False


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
    if fuori_dal_recinto and not fuori_recinto_permesso(comando):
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
