#!/usr/bin/env python3
"""Hook PreToolUse e PostToolUse (Bash): un controllo già verde sullo stesso identico codice non si rifà.

Regola di Titolare (29 e 30/12/2026): «i controlli vanno fatti una volta sola», «se verdi da qualche parte non vanno
rifatti», «solo se vanno controllati nello specifico Linux vs Mac». Prima del comando guarda se lo stesso controllo è già
verde nel giro pubblico di GitHub, su questo computer o su un altro (Mac, Oracle, cloud): se sì lo ferma e dice dove.
Dopo un controllo verde lascia un segno: sul computer e su GitHub, nel riferimento
`refs/gia-fatto/<albero>/<sistema>/<controllo>`, che non è un ramo e non fa partire niente.

Non protegge niente: è un consiglio che fa risparmiare tempo, quindi in ogni dubbio il comando passa (file non salvati,
comando che non capisce, rete giù, GitHub che non risponde, codice diverso). Il segno non conta per unire: lì decide
sempre il giro pubblico letto da tools/verde_per_unire.py.

Un guardiano gira fuori dal recinto: carica solo file protetti, e guarda solo le cartelle del suo stesso progetto.

Fra Mac e Linux si rifanno solo le prove che cambiano da un sistema all'altro. L'elenco: `python3 tools/hooks/gia_fatto.py elenco`.
Chi ha un motivo vero per rifare scrive `RIFARE="motivo" comando`: passa, e il motivo resta nel diario.
"""
import hashlib
import json
import os
import platform
import re
import shlex
import subprocess
import sys
import time
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import comune

RADICE = Path(__file__).resolve().parents[2]
COPIA = "gian1191/ai-software-house-ci"
RAMO = re.compile(r"ai/([A-Za-z0-9][A-Za-z0-9._-]*)")
SEGNI = "refs/gia-fatto"
ATTESA_RETE = 8  # secondi per ogni domanda a GitHub
RICORDO = 5 * 60  # secondi: per quanto si ricorda una risposta di GitHub
VECCHIO = 7 * 24 * 3600  # secondi: dopo, i ricordi sul computer si buttano

# Prima occhiata, veloce: quasi tutti i comandi escono qui.
FORSE = re.compile(r"unittest|ruff|mypy|sonar_copertura|controlli_pubblici|prove_di_regola")
# Una prova che nomina queste cose può dare un'altra risposta su Mac o su Linux.
DIPENDE = re.compile(r"darwin|macos|\bmac\b|linux|platform|sandbox[-_]exec|recinto|bwrap|launchctl|launchd|osascript|"  # solo-mac: ok (nome da riconoscere)
                     r"systemd|prova-di-regola|/proc/|maiuscole", re.IGNORECASE)
DIPENDE_ATTREZZO = re.compile(r"sys\.platform|platform\.system|darwin|sandbox-exec|bwrap|launchctl|osascript")  # solo-mac: ok (nome da riconoscere)
# Una prova che può saltarsi non è «fatta» solo perché è verde un giro più grande: là forse nessuno l'ha eseguita.
SI_SALTA = re.compile(r"skip(?:Test|If|Unless)|\bSkipTest\b|\.skip\(")
AIUTI = re.compile(r"^\s*from (?:tests|\.) import (?:\(([^)]*)\)|([\w, ]+))|^\s*(?:from|import) tests\.(\w+)", re.MULTILINE)
ATTREZZI = re.compile(r"^\s*from tools import (?:\(([^)]*)\)|([\w, ]+))|^\s*(?:from|import) tools\.(\w+)", re.MULTILINE)
MODULO = re.compile(r"tests\.\w+")
CODA = re.compile(r"tail(?:\s+-n)?(?:\s+-?\d+)?")  # mai `head`: taglia la fine, dove sta l'esito
# Come finisce l'uscita di ogni controllo verde: se finisce in un altro modo non si lascia nessun segno. Per le prove «OK»
# deve stare sotto la riga «Ran …»: quello che una prova stampa può uscire dopo il «FAILED» vero.
_PROVE = r"^Ran \d+ tests? in [\d.]+s\n\nOK"
RIUSCITO = {tipo: re.compile(fine + r"\s*\Z", re.MULTILINE) for tipo, fine in {
    "suite": _PROVE + r"(?: \([^\n]*\))?",
    "prova": _PROVE,  # con prove saltate non è «fatto»
    "regola": _PROVE + r"(?: \([^\n]*\))?",
    "stile": r"^All checks passed!",
    "tipi": r"^Success: no issues found[^\n]*",
    "righe": r"^[^\n]*copertura e sicurezza non peggiorano\.",
}.items()}
NOMI = {"suite": "tutte le prove", "prova": "queste prove", "regola": "le prove di regola", "stile": "lo stile",
        "tipi": "i tipi", "righe": "la misura delle righe nuove", "giro": "il giro pubblico"}


# --- leggere il comando -------------------------------------------------------------------------------------------

def _pezzi(comando):
    """I comandi scritti in fila, come liste di parole. ValueError se c'è qualcosa che qui non si capisce."""
    if re.search(r"[`<(){}$]|\\\n", re.sub(r"'[^']*'", "''", comando)):
        raise ValueError
    comando = re.sub(r"\s2>&1(?=\s|$)", " ", comando)
    lettore = shlex.shlex(comando.replace("\n", " ; "), posix=True, punctuation_chars=";&|>")
    lettore.whitespace_split = True
    lettore.commenters = ""
    pezzi, coda = [[]], False
    for parola in lettore:
        if parola in ("&&", ";", "|"):
            if coda and not CODA.fullmatch(" ".join(pezzi.pop())):
                raise ValueError
            pezzi.append([])
            coda = parola == "|"
        elif set(parola) <= set(";&|>"):
            raise ValueError
        else:
            pezzi[-1].append(parola)
    if coda and not CODA.fullmatch(" ".join(pezzi.pop())):
        raise ValueError
    return [pezzo for pezzo in pezzi if pezzo]


def _prove(parole):
    """Il controllo di `python -m unittest …`."""
    opzioni = {"-v", "-q", "-b", "-f", "--verbose", "--quiet", "--buffer", "--failfast"}
    parole = [parola for parola in parole if parola not in opzioni]
    if parole in (["discover"], ["discover", "-s", "tests"], ["discover", "tests"]):
        return [("suite", "")]
    moduli = [re.sub(r"\.py$", "", parola).replace("/", ".") for parola in parole]
    if moduli and all(MODULO.fullmatch(modulo) for modulo in moduli):
        return [("prova", modulo) for modulo in sorted(set(moduli))]
    raise ValueError


def _modulo_lanciato(parole):
    """Le parole dopo `python -m`; il comando com'è se è `ruff` o `mypy` da solo."""
    programma = os.path.basename(parole[0])
    if re.fullmatch(r"python[\d.]*", programma) and parole[1:2] == ["-m"] and len(parole) > 2:
        return parole[2:]
    if programma in ("ruff", "mypy"):
        return [programma, *parole[1:]]
    raise ValueError


def _controllo(parole):
    """I controlli di un comando solo: [(tipo, dettaglio)]. ValueError se non è uno di quelli conosciuti."""
    if parole[0] == "timeout" and len(parole) > 2 and re.fullmatch(r"\d+[smh]?", parole[1]):
        parole = parole[2:]
    modulo, *resto = _modulo_lanciato(parole)
    if modulo == "tools.load_guard" and "--" in resto:
        return _controllo(resto[resto.index("--") + 1:] or [""])
    if modulo == "unittest":
        return _prove(resto)
    if modulo == "tools.sonar_copertura" and len(resto) == 2 and resto[0] == "righe":
        return [("righe", resto[1])]
    if modulo == "tools.controlli_pubblici" and len(resto) == 3 and resto[0] == "pr" and resto[2] == "sviluppo":
        return [("giro", resto[1])]
    fissi = {("ruff", "check", "."): "stile", ("ruff", "check"): "stile", ("tools.prove_di_regola",): "regola",
             ("mypy", "tools", "orchestrator.py", "model_gateway.py"): "tipi"}
    if (modulo, *resto) in fissi:
        return [(fissi[(modulo, *resto)], "")]
    raise ValueError


def leggi(comando, cwd):
    """(cartella, controlli, motivo per rifare) di un comando fatto solo di controlli conosciuti; None negli altri casi."""
    if not FORSE.search(comando or ""):
        return None
    cartella, controlli, motivo = cwd or ".", [], ""
    try:
        for parole in _pezzi(comando):
            if parole[0] == "cd" and len(parole) == 2 and not controlli:
                cartella = os.path.join(cartella, os.path.expanduser(parole[1]))
                continue
            while parole and re.match(r"(?:RIFARE|SUITE_COMPLETA)=", parole[0]):
                nome, _, valore = parole.pop(0).partition("=")
                motivo = valore.strip() if nome == "RIFARE" else motivo
            controlli += _controllo(parole or [""])
    except ValueError:
        return None
    return (cartella, controlli, motivo) if controlli else None


# --- il codice di adesso ------------------------------------------------------------------------------------------

def _git(cartella, *argomenti):
    """Uscita di git; ValueError se git non riesce: un errore non deve sembrare «niente da dire»."""
    try:
        fatto = subprocess.run(["git", "-C", cartella, *argomenti], capture_output=True, text=True, timeout=ATTESA_RETE,
                               check=False, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.SubprocessError) as errore:
        raise ValueError(str(errore)) from errore
    if fatto.returncode:
        raise ValueError(fatto.stderr[-200:])
    return fatto.stdout.strip()


def _comune(cartella):
    return os.path.realpath(_git(cartella, "rev-parse", "--path-format=absolute", "--git-common-dir"))


def codice(cartella):
    """(cima del progetto, albero dei file); ValueError se c'è anche un solo file non salvato o se non è la casa.

    Prima si guarda che la cartella sia dello stesso progetto del guardiano: in un altro, `git status` potrebbe far partire
    programmi scelti da chi l'ha preparato. `ls-files -v` mostra i file che git ha l'ordine di non guardare."""
    cima = _git(cartella, "rev-parse", "--show-toplevel")
    if not os.path.samefile(cima, cartella) or _comune(cima) != _comune(RADICE):
        raise ValueError("non è la cima della casa")
    if _git(cima, "status", "--porcelain", "--untracked-files=normal", "--ignore-submodules=none"):
        raise ValueError("file non salvati")
    if any(not riga.startswith("H ") for riga in _git(cima, "ls-files", "-v").splitlines()):
        raise ValueError("file che git non guarda")
    return cima, _git(cima, "rev-parse", "HEAD^{tree}")


def _testo(percorso):
    try:
        return Path(percorso).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def _nomi(forma, testo):
    return {nome.split()[0] for pezzi in forma.findall(testo) for nome in "".join(pezzi).split(",") if nome.strip()}


def _testi_della_prova(cima, modulo):
    """Il testo del foglio di prova e dei fogli di `tests` che usa, uno dentro l'altro."""
    da_leggere, testi = [modulo.removeprefix("tests.")], {}
    while da_leggere:
        nome = da_leggere.pop()
        if nome not in testi:
            testi[nome] = _testo(Path(cima, "tests", f"{nome}.py"))
            da_leggere += _nomi(AIUTI, testi[nome])
    return list(testi.values())


def dipende_dal_sistema(cima, modulo):
    """Vero se quella prova, o un attrezzo che prova, può dare un'altra risposta su Mac o su Linux. Nel dubbio sì."""
    testi = _testi_della_prova(cima, modulo)
    if not testi[0] or any(DIPENDE.search(testo) for testo in testi):
        return True
    return any(DIPENDE_ATTREZZO.search(_testo(Path(cima, "tools", f"{nome}.py"))) for testo in testi for nome in _nomi(ATTREZZI, testo))


def si_salta(cima, modulo):
    """Vero se in quel foglio qualche prova può saltarsi: il verde di un giro più grande non dice se è stata eseguita."""
    return any(SI_SALTA.search(testo) for testo in _testi_della_prova(cima, modulo))


def chiave(cima, tipo, dettaglio):
    """Il nome del controllo nel segno. La misura delle righe dipende anche dal punto da cui si misura."""
    if tipo == "righe":
        return "righe-" + _git(cima, "rev-parse", "--verify", "--end-of-options", f"{dettaglio}^{{commit}}")
    return f"prova-{dettaglio}" if tipo == "prova" else tipo


# --- i ricordi sul computer ---------------------------------------------------------------------------------------

def _cartella_ricordi():
    cartella = Path(comune.stato_dir()) / "gia-fatto"
    cartella.mkdir(parents=True, exist_ok=True)
    return cartella


def _ricorda(nome, valore):
    """Scrive un ricordo tutto insieme (due sessioni non si mischiano) e butta quelli vecchi."""
    cartella = _cartella_ricordi()
    provvisorio = cartella / f"{nome}.{os.getpid()}.tmp"
    provvisorio.write_text(json.dumps(valore), encoding="utf-8")
    provvisorio.replace(cartella / f"{nome}.json")
    for vecchio in cartella.glob("*.json"):
        with suppress(OSError):
            if time.time() - vecchio.stat().st_mtime > VECCHIO:
                vecchio.unlink()


def _ricordo(nome, durata=VECCHIO):
    percorso = _cartella_ricordi() / f"{nome}.json"
    with suppress(OSError, ValueError):
        if time.time() - percorso.stat().st_mtime <= durata:
            return json.loads(percorso.read_text(encoding="utf-8"))
    return None


def _con_ricordo(nome, chiedi):
    """La risposta di GitHub, chiesta al massimo una volta ogni RICORDO secondi. Se non risponde vale «niente»."""
    ricordato = _ricordo(nome, RICORDO)
    if ricordato is not None:
        return ricordato
    try:
        risposta = chiedi()
    except Exception:  # NonLetto, rete, git, un attrezzo cambiato: non lo so, quindi niente
        risposta = {}
    _ricorda(nome, risposta)
    return risposta


# --- dove è già verde ---------------------------------------------------------------------------------------------

def _segni_su_github(cima, albero):
    """{«Linux/stile»: 1, …}: i segni lasciati da tutti i computer per questo codice."""
    righe = _git(cima, "ls-remote", "origin", f"{SEGNI}/{albero}/*").splitlines()
    inizio = f"{SEGNI}/{albero}/"
    return {riga.split("\t")[1].removeprefix(inizio): 1 for riga in righe if "\t" + inizio in riga}


def _api(percorso):
    fatto = subprocess.run(["gh", "api", f"repos/{COPIA}/{percorso}"], capture_output=True, text=True, timeout=ATTESA_RETE,
                           check=True)
    return json.loads(fatto.stdout)


def _ora(testo):
    return datetime.fromisoformat(testo).timestamp()


def _impronta(nome, dati, pulisci):
    """Il nome che git dà a quel file nella copia pubblica, dopo la pulizia dei testi che fa il portiere."""
    if b"\0" not in dati:
        with suppress(UnicodeDecodeError):
            dati = pulisci(nome, dati.decode("utf-8")).encode("utf-8")
    return hashlib.sha1(b"blob %d\0" % len(dati) + dati, usedforsecurity=False).hexdigest()


def _giro_pubblico(cima, testa):
    """{link, sviluppo, prove} del giro verde che ha provato proprio questo codice; {} se non c'è o non si è sicuri.

    Il giro prova il ramo unito a `sviluppo`: è lo stesso codice solo se quell'unione non cambia nessun file. Chi lancia
    può aver preso il ramo un attimo prima dell'ultimo salvataggio: si confrontano anche i file cambiati.
    Si legge qui, e non con tools/verde_per_unire.py, perché quel file non è protetto."""
    from tools import pubblico_giro  # qui: serve di rado. È protetto, come tutto quello che carica
    ramo = _git(cima, "symbolic-ref", "--short", "HEAD")
    righe = _git(cima, "ls-remote", "origin", f"refs/heads/{ramo}", "refs/heads/sviluppo").splitlines()
    punte = {nome: sha for sha, nome in (riga.split("\t") for riga in righe)}
    sviluppo, trovato = punte["refs/heads/sviluppo"], RAMO.fullmatch(ramo)
    if not trovato or punte.get(f"refs/heads/{ramo}") != testa:
        return {}
    if _git(cima, "merge-tree", "--write-tree", sviluppo, testa) != _git(cima, "rev-parse", f"{testa}^{{tree}}"):
        return {}  # `sviluppo` è andato avanti: il codice che si unirebbe è un altro
    gemello = f"casa/claude-{trovato[1]}"  # come controlli_pubblici.ramo_copia (una prova li confronta)
    giri = _api(f"actions/runs?branch={quote(gemello, safe='')}&event=pull_request&per_page=100")["workflow_runs"]
    giri = [giro for giro in giri if giro["head_branch"] == gemello and giro["event"] == "pull_request"]
    if not giri:
        return {}
    ultimo = max(giri, key=lambda giro: (_ora(giro["created_at"]), giro["id"]))
    if ultimo["conclusion"] != "success" or _ora(ultimo["created_at"]) <= int(_git(cima, "log", "-1", "--format=%ct", testa)):
        return {}
    albero = _api(f"git/trees/{ultimo['head_sha']}?recursive=1")
    copia = {voce["path"]: voce["sha"] for voce in albero["tree"] if voce["type"] == "blob"}
    parole = pubblico_giro.parole_private()

    def pulisci(nome, testo):
        return pubblico_giro.sostituisci(nome, testo, parole)

    cambiati = _git(cima, "diff", "--name-only", "--no-renames", "-z", sviluppo, testa).split("\0")
    provati = [nome for nome in cambiati if nome in copia]
    # un file tolto qui e rimasto là fa cadere la lettura: vale come dubbio
    if albero["truncated"] or not provati or any(_impronta(nome, Path(cima, nome).read_bytes(), pulisci) != copia[nome] for nome in provati):
        return {}
    return {"link": ultimo["html_url"], "sviluppo": sviluppo, "prove": sorted(nome for nome in copia if nome.startswith("tests/test_"))}


def _in_github(cima, tipo, dettaglio, giro):
    """Vero se il giro pubblico verde ha fatto anche questo controllo (i passi sono in .github/workflows/ci.yml)."""
    if tipo == "regola":  # nella copia alcune prove di regola si saltano sempre
        return False
    if tipo == "righe":  # da `main` nel giro è solo un avviso: quella si rifà
        return _git(cima, "rev-parse", "--verify", "--end-of-options", f"{dettaglio}^{{commit}}") == giro["sviluppo"]
    if tipo == "prova":
        return f"{dettaglio.replace('.', '/')}.py" in giro["prove"] and not si_salta(cima, dettaglio)
    if tipo == "giro":
        return dettaglio == _git(cima, "symbolic-ref", "--short", "HEAD") and _foglietto_del_verde(cima, dettaglio)
    return True


def _foglietto_del_verde(cima, ramo):
    """`controlli_pubblici pr` scrive anche il foglietto che serve a `land`: finché manca, il comando può ripartire."""
    foglietto = Path(_comune(cima)).parent / "runs" / "verde-pubblico" / f"{ramo.removeprefix('ai/')}.ok"
    return _testo(foglietto).strip() == _git(cima, "rev-parse", "HEAD")


def _basta(cima, tipo, dettaglio, dove, qui):
    """Vero se un verde fatto sul sistema `dove` vale anche qui: fra Mac e Linux si rifà solo ciò che cambia."""
    if dove == qui:
        return True
    return tipo != "regola" and not (tipo == "prova" and dipende_dal_sistema(cima, dettaglio))


def dove_verde(cima, albero, tipo, dettaglio):
    """Dove quel controllo è già verde, in parole; None se da nessuna parte."""
    qui = platform.system()
    nomi = [chiave(cima, tipo, dettaglio)] + (["suite"] if tipo == "prova" and not si_salta(cima, dettaglio) else [])

    def fra(segni):
        for segno in sorted(segni):
            sistema, _, nome = segno.partition("/")
            if nome in nomi and _basta(cima, tipo, dettaglio, sistema, qui):
                return "Mac" if sistema == "Darwin" else sistema
        return None

    if trovato := fra(_ricordo(f"segni-{albero}") or {}):
        return f"su questo computer ({trovato})"
    testa = _git(cima, "rev-parse", "HEAD")
    giro = _con_ricordo(f"giro-{testa}", lambda: _giro_pubblico(cima, testa))
    if giro and _in_github(cima, tipo, dettaglio, giro) and _basta(cima, tipo, dettaglio, "Linux", qui):
        return f"nel giro pubblico di GitHub: {giro['link']}"
    if trovato := fra(_con_ricordo(f"rete-{albero}", lambda: _segni_su_github(cima, albero))):
        return f"su un altro computer ({trovato})"
    return None


# --- prima e dopo il comando --------------------------------------------------------------------------------------

def _segna_nel_diario(motivo, comando):
    with open(_cartella_ricordi() / "diario.txt", "a", encoding="utf-8") as diario:
        diario.write(f"{datetime.now().isoformat(timespec='seconds')}\t{motivo}\t{' '.join(comando.split())[:200]}\n")


def prima(evento):
    """Ferma il comando se ogni suo controllo è già verde su questo codice."""
    comando = comune.campo(evento, "command")
    letto = leggi(comando, evento.get("cwd"))
    if not letto:
        return None
    cartella, controlli, motivo = letto
    try:
        cima, albero = codice(cartella)
        if evento.get("tool_use_id"):
            _ricorda(f"prima-{re.sub(r'[^A-Za-z0-9_-]', '', evento['tool_use_id'])}", albero)
        posti = [dove_verde(cima, albero, tipo, dettaglio) for tipo, dettaglio in controlli]
    except (ValueError, OSError):
        return None
    if not all(posti):
        return None
    if motivo:
        _segna_nel_diario(motivo, comando)
        return None
    fatti = dict.fromkeys(f"{NOMI[tipo]}, verde {posto}" for (tipo, _), posto in zip(controlli, posti, strict=True))
    return ("blocca", "Già fatto sullo stesso identico codice: " + "; ".join(fatti) + ". Non rifarlo: usa quel risultato. "
            "Se serve provare proprio la differenza fra Mac e Linux, lancia solo le prove dell'elenco "
            "`python3 tools/hooks/gia_fatto.py elenco`. Con un altro motivo vero scrivi RIFARE=\"motivo\" davanti al comando.")


def _uscita(evento):
    risposta = evento.get("tool_response")
    if not isinstance(risposta, dict) or risposta.get("interrupted") or risposta.get("backgroundTaskId"):
        return ""
    return "\n".join(str(risposta.get(nome) or "") for nome in ("stdout", "stderr"))


def dopo(evento):
    """Se il controllo è finito verde lascia il segno, qui e su GitHub. Non ferma mai niente."""
    letto = leggi(comune.campo(evento, "command"), evento.get("cwd"))
    if not letto:
        return None
    cartella, controlli, _ = letto
    tipi = {tipo for tipo, _ in controlli}
    if len(tipi) != 1 or not tipi <= set(RIUSCITO) or (len(controlli) > 1 and tipi != {"prova"}):
        return None  # con più controlli insieme non si sa di chi è il verde
    if not RIUSCITO[controlli[0][0]].search(_uscita(evento)):
        return None
    try:
        cima, albero = codice(cartella)
        if _ricordo(f"prima-{re.sub(r'[^A-Za-z0-9_-]', '', evento.get('tool_use_id') or '')}") != albero:
            return None  # il codice è cambiato mentre il controllo girava
        nuovi = [f"{platform.system()}/{chiave(cima, tipo, dettaglio)}" for tipo, dettaglio in controlli]
        _ricorda(f"segni-{albero}", {**(_ricordo(f"segni-{albero}") or {}), **dict.fromkeys(nuovi, 1)})
        _git(cima, "push", "--quiet", "origin", *(f"HEAD:{SEGNI}/{albero}/{nome}" for nome in nuovi))
    except (ValueError, OSError):
        return None  # senza permesso di scrivere su GitHub il segno resta solo su questo computer
    return None


def da_evento(evento):
    return (dopo if evento.get("hook_event_name") == "PostToolUse" else prima)(evento)


def elenco(cima):
    """Le prove da rifare sul secondo sistema: cambiano fra Mac e Linux, o sul primo potrebbero essersi saltate."""
    moduli = [f"tests.{file.stem}" for file in sorted(Path(cima, "tests").glob("test_*.py"))]
    return [modulo for modulo in moduli if dipende_dal_sistema(cima, modulo) or si_salta(cima, modulo)]


if __name__ == "__main__":
    if sys.argv[1:] == ["elenco"]:
        print("\n".join(elenco(RADICE)))
    else:
        comune.esegui(da_evento)
