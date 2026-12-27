#!/usr/bin/env python3
"""Hook PreToolUse (Edit, Write, NotebookEdit, Agent): il codice lo scrive la casa, i modelli non si cambiano; Agent chiede conferma."""
import ast
import fnmatch
import functools
import os
import pkgutil
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comune

ESTENSIONI_CODICE = (".py", ".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx", ".sh", ".bash", ".css",
                     ".html", ".htm")  # B57: confrontate in minuscolo
CARTELLE_ESCLUSE = ("tests", "tools/hooks", ".claude", "runs", "docs")
STRUMENTI_AGENTI = ("Agent", "Task")
# K95h: non è codice, ma da qui nasce il foglio dei progetti. Conta il nome, in ogni cartella e con ogni maiuscola.
FOGLIO_ESEMPIO = "house-config.example.json"
COME_CAMBIARLO = ("una sessione non lo cambia da sola. "
                  "Leggerlo si può. Se serve cambiarlo, chiedi prima il sì a Titolare: poi il nome va dichiarato in "
                  ".claude/collegamento-minimo.txt, con la data del suo sì; a lavoro finito la riga si spegne con «# » davanti.")
MOTIVO_ESEMPIO = "Da house-config.example.json la casa copia il foglio dei progetti nuovi: " + COME_CAMBIARLO
# K98a: nemmeno questi sono codice, ma diventano comandi che partono da soli: in ogni progetto nuovo, o sul Mac.
CARTELLA_MODELLI = "templates/progetto_nuovo"
FINALE_LAVORI = ".plist.esempio"
MOTIVO_MODELLI = "Da questo modello nascono le impostazioni di Claude o i controlli di ogni progetto nuovo: " + COME_CAMBIARLO
MOTIVO_LAVORI = "Da questo modello nasce un lavoro che il Mac lancia da solo: " + COME_CAMBIARLO

# K99d: l'elenco grande dei file protetti della casa vale prima delle eccezioni qui sopra.
ELENCO_GRANDE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "workspace.py")
SEGNO_DELLA_CASA = "tools/hooks/usa_la_casa.py"  # una cartella con questo file è una copia della casa
# Il solo file dell'elenco che resta libero: è qui che una sessione si dichiara. Che cosa ci ha scritto si vede nella richiesta.
FOGLIO_PERMESSI = ".claude/collegamento-minimo.txt"
FINALI_PYTHON = (".py", ".pyc", ".so", ".*.so", "/__init__.*")  # i file che Python può caricare per uno stesso nome
MOTIVO_ELENCO = "Questo è un file protetto della casa: " + COME_CAMBIARLO
MOTIVO_ILLEGGIBILE = "Non riesco a leggere l'elenco dei file protetti in tools/workspace.py: finché non torna, " + COME_CAMBIARLO


def _in_cartella(percorso, cartella):
    """Vero se `cartella` è una cartella intera del percorso (non un pezzo di nome)."""
    return f"/{cartella}/" in "/" + percorso.replace("\\", "/").lstrip("/")


def _dichiarato(percorso, dichiarato):
    normale = "/" + percorso.lstrip("/")
    voce = "/" + dichiarato.strip("/")
    return normale.endswith(voce) or (voce + "/") in normale


def _modello(percorso):
    """Il motivo per cui il file non si cambia, se è un modello protetto. `casefold` legge le lettere come il disco del Mac."""
    piatto = percorso.casefold()
    nome = os.path.basename(piatto)
    if nome == FOGLIO_ESEMPIO:
        return MOTIVO_ESEMPIO
    if _in_cartella(piatto, CARTELLA_MODELLI):
        return MOTIVO_MODELLI
    return MOTIVO_LAVORI if nome.endswith(FINALE_LAVORI) else None


def _moduli_di_python():
    """I nomi dei moduli che Python ha già. Il 3.9 del Mac non ne ha l'elenco: si guarda quali ha sul disco."""
    dove = os.path.dirname(os.__file__)
    return getattr(sys, "stdlib_module_names", None) or {
        *sys.builtin_module_names, *(modulo.name for modulo in pkgutil.iter_modules([dove, os.path.join(dove, "lib-dynload")]))}


@functools.lru_cache(maxsize=None)
def _elenco_grande(file):
    """DEFAULT_PROTECTED di tools/workspace.py, in minuscolo: ogni modello, con il pezzo prima del suo primo jolly. Si legge come
    testo: il Python del Mac non può caricare quel programma. Che sia lo stesso elenco lo controlla
    tests/test_collegamento_minimo_pulito.py."""
    with open(file, encoding="utf-8") as aperto:
        return _elenco_dal_testo(aperto.read())


def _elenco_dal_testo(testo):
    """L'elenco grande scritto in un `tools/workspace.py`: quello sul disco, o quello di un altro salvataggio (K99c)."""
    pezzo = testo[testo.index("\nDEFAULT_PROTECTED = ["):testo.index("\nECCEZIONI_PROTETTI")]
    voci = {nodo.targets[0].id: nodo.value for nodo in ast.parse(pezzo).body if isinstance(nodo, ast.Assign)}
    scritti = [voce.value for voce in voci["DEFAULT_PROTECTED"].elts if isinstance(voce, ast.Constant)]
    programmi = max((nodo.value for nodo in ast.walk(voci["PROGRAMMI_DEI_GUARDIANI"]) if isinstance(nodo, ast.Constant)), key=len)
    nomi = {*_moduli_di_python(), *ast.literal_eval(voci["NOMI_RISERVATI_IN_CIMA"]), *(f"tools/{nome}" for nome in programmi.split()),
            *(modello[:-3] for modello in scritti if modello.endswith(".py"))}
    modelli = {modello.casefold() for modello in (*scritti, *(nome + finale for nome in nomi for finale in FINALI_PYTHON))}
    return {modello: re.split(r"[*?[]", modello, maxsplit=1)[0] for modello in modelli}


def _nell_elenco(nome, elenco=None):
    """Vero se la casa protegge quel file: `nome` parte dalla cima del progetto. Stessa risposta di `workspace.check_path`."""
    piatto = nome.casefold()
    return ".git" in piatto.split("/") or any(
        (piatto + "/").startswith(inizio) and fnmatch.filter((piatto, piatto + "/"), modello)
        for modello, inizio in (elenco or _elenco_grande(ELENCO_GRANDE)).items())


def _nella_casa(percorso):
    """(cima, nome dalla cima) per ogni copia della casa che contiene il file. L'ultima è la prima che ha anche il suo `.git`:
    una cartella di lavoro ha il suo foglio dei permessi, quello della casa che la contiene non conta."""
    cima, sopra = percorso, os.path.dirname(percorso)
    while sopra != cima:
        cima, sopra = sopra, os.path.dirname(sopra)
        if os.path.isfile(os.path.join(cima, SEGNO_DELLA_CASA)):
            yield cima, os.path.relpath(percorso, cima)
            if os.path.lexists(os.path.join(cima, ".git")):
                return


def _protetto(percorso):
    """Il motivo per cui un file della casa non si scrive, se è nell'elenco grande e nessuno l'ha dichiarato. Il nome dichiarato si
    cerca dalla cima del progetto in giù: il nome di una cartella che sta sopra non vale per i file protetti."""
    for cima, nome in _nella_casa(percorso):
        try:
            motivo = _nell_elenco(nome) and (_modello(nome) or MOTIVO_ELENCO)
        except Exception:  # l'elenco non c'è o è scritto in un modo nuovo: nel dubbio ogni file chiede il permesso
            motivo = MOTIVO_ILLEGGIBILE
        if motivo and nome != FOGLIO_PERMESSI and not any(_dichiarato(nome, d) for d in _leggi_dichiarati(cima)):
            return motivo
    return None


def decidi(nome_strumento, percorso, dichiarati):
    if nome_strumento in STRUMENTI_AGENTI:
        return ("chiedi", "Stai per far lavorare altri agenti Claude: serve davvero? Il lavoro va dato alla software house, Claude solo per coordinare.")

    nome = os.path.basename(percorso)
    motivo = _modello(percorso)
    if motivo:
        return None if any(d and _dichiarato(percorso, d) for d in dichiarati) else ("blocca", motivo)
    if not percorso.lower().endswith(ESTENSIONI_CODICE) or nome.startswith("test_"):
        return None
    if any(_in_cartella(percorso, cartella) for cartella in CARTELLE_ESCLUSE):
        return None
    if any(d and _dichiarato(percorso, d) for d in dichiarati):
        return None
    return ("blocca", "Il codice lo scrive la software house: dai un ordine piccolo (start_house.py --sviluppo). A mano solo il collegamento minimo, e va dichiarato in .claude/collegamento-minimo.txt (un pezzo di percorso per riga).")


def _leggi_dichiarati(cwd):
    percorso = os.path.join(cwd, ".claude", "collegamento-minimo.txt")
    if not os.path.isfile(percorso):
        return []
    try:
        with open(percorso, "r", encoding="utf-8") as f:
            return [riga.strip() for riga in f if riga.strip() and not riga.strip().startswith("#")]
    except Exception:
        return []


def _spenti(righe):
    """I file nelle righe spente di un foglio dei permessi: `# tools/x.py`, `# tools/x.py · permesso chiuso …`. Una frase non conta."""
    parole = [riga.strip().lstrip("#").split() for riga in righe if riga.strip().startswith("#")]
    return [scritte[0] for scritte in parole if scritte and scritte[1:2] in ([], ["·"])]


def _radice_del_file(percorso):
    """B57: la radice git del file (non quella della sessione); vuoto se il file non sta in un repository."""
    cartella = os.path.dirname(percorso)
    while cartella and not os.path.isdir(cartella) and os.path.dirname(cartella) != cartella:
        cartella = os.path.dirname(cartella)  # la cartella del file nuovo può non esserci ancora
    return comune.git(cartella, "rev-parse", "--show-toplevel") if os.path.isdir(cartella) else ""


def _letture(percorso, cwd):
    """K98a: il nome com'è scritto, poi i file a cui può portare: con i collegamenti seguiti, com'è e ripulito (`~`, spazi e
    sbarre in fondo). `..` si legge in due modi: dopo aver seguito i collegamenti, come il disco, o prima, come molti programmi."""
    ripulito = os.path.expanduser(percorso.replace("\ufeff", "").strip())
    interi = [os.path.join(cwd, nome) for nome in (percorso, ripulito)]
    return dict.fromkeys([percorso, *(os.path.realpath(modo) for nome in interi for modo in (nome, os.path.normpath(nome)))])


def da_evento(evento):
    """La risposta della prima lettura che ferma: le letture oltre al nome com'è scritto possono solo fermare di più."""
    nome_strumento = evento.get("tool_name", "")
    percorso = comune.campo(evento, "file_path") or comune.campo(evento, "notebook_path")
    cwd = evento.get("cwd") or "."
    try:
        letture = _letture(percorso, cwd) if percorso else [percorso]
        return next(filter(None, (_giudica(nome_strumento, lettura, cwd) for lettura in letture)), None)
    except ValueError:  # segni che nessun disco sa scrivere: gli altri programmi li cambiano, e il file potrebbe essere un altro
        return ("blocca", "Nel nome del file c'è un segno che non so leggere: riscrivilo con lettere normali.")


def _giudica(nome_strumento, percorso, cwd):
    motivo = percorso and nome_strumento not in STRUMENTI_AGENTI and _protetto(os.path.abspath(os.path.join(cwd, percorso)))
    if motivo:
        return ("blocca", motivo)
    radice = (percorso and os.path.isabs(percorso) and _radice_del_file(percorso)) \
        or comune.git(cwd, "rev-parse", "--show-toplevel") or cwd
    if percorso and os.path.isabs(percorso) and \
            os.path.commonpath([os.path.realpath(radice), os.path.realpath(percorso)]) != os.path.realpath(radice):
        return None
    dichiarati = _leggi_dichiarati(radice)
    return decidi(nome_strumento, percorso, dichiarati)


if __name__ == "__main__":
    comune.esegui(da_evento)
