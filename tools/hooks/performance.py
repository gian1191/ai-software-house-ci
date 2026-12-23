#!/usr/bin/env python3
"""Hook PreToolUse (Bash): controlla carico Mac e sessioni casa attive prima di lanciare lavori pesanti."""
import os
import re
import shlex
import subprocess
import sys
import time
from contextlib import suppress

_QUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _QUI)
import comune

RADICE = os.path.dirname(os.path.dirname(_QUI))  # la cima del progetto di questo guardiano, non quella di dove si lancia il comando
REGISTRO = "performance.log"  # nella cartella degli hook (comune.stato_dir): una riga per ogni misura non riuscita

AVVOLGENTI = ("nohup", "time", "exec", "env", "caffeinate", "sudo", "arch", "nice", "command",
              "if", "then", "else", "elif", "do", "while", "until", "!", "{")  # anche le parole della shell
CON_ARGOMENTO = ("-X", "-W")
SHELL = ("bash", "sh", "zsh")
SOLO_DOMANDE = ("-version", "--version", "-h", "-help", "--help", "-?", "-buildconf", "-formats", "-codecs",
                "-encoders", "-decoders", "-filters", "-protocols", "-devices", "-hwaccels", "-pix_fmts", "-L")
AIUTO = ("-h", "--help")
# Opzioni che si portano dietro un valore, da non scambiare per il nome di una prova. Un elenco per programma:
# «-s» di pytest e «-c» di unittest non hanno nessun valore.
PYTEST_CON_VALORE = ("-k", "-m", "-n", "-o", "-p", "-c", "--rootdir", "--ignore", "--deselect", "--confcutdir",
                     "--junitxml", "--junit-xml", "--cov", "--cov-report", "--basetemp")
UNITTEST_CON_VALORE = ("-k", "-s", "-p", "-t")
TUTTE = ("tests", ".")
CODA = {"ffmpeg": "pesante", "whisper": "pesante", "test": "suite"}  # la casa no: si mette in coda da sola

# L'unica forma di comando a cui si scrive la coda davanti: un «cd», un programma con argomenti semplici, «| tail».
# Tutto il resto resta senza comando pronto. Due programmi in coda uniti da «|» si aspettano a vicenda, «<( )» non arriva
# al programma, con «>» o «$( )» la riga «In attesa» finisce nei risultati, «sudo» lascia posti che poi non si aprono.
_PAROLA = r"""(?:[\w./:=@,+%-]+|'[\w ./:=@,+%-]+'|"[\w ./:=@,+%-]+")"""
SEMPLICE = re.compile(rf"(?P<prima>(?:cd +{_PAROLA} +&& +)?)(?P<programma>{_PAROLA}(?: +{_PAROLA})*)"
                      r"(?P<dopo>(?: +2>&1)?(?: +\| +tail +-(?:n *)?[0-9]+)?)")


class Lettore:
    """Divide un testo di shell nei comandi che partono. Quello che sta fra virgolette, in un commento o in un testo
    incollato (heredoc) è un argomento, non un comando. Se le virgolette non tornano: ValueError."""

    def __init__(self, testo, profondita=0):
        if profondita > 20:
            raise ValueError("troppo annidato")
        self.testo, self.profondita = testo, profondita
        self.i, self.comandi, self.parole, self.parola = 0, [], [], None
        self.salta = False  # la prossima parola è il file di una ridirezione
        self.incollati, self.riga = [], 0  # heredoc in attesa e primo comando della riga

    def leggi(self, fine=""):
        """I comandi fino in fondo, oppure fino al carattere `fine` che chiude $( ) o gli apici rovesci."""
        aperte = 0
        while self.i < len(self.testo):
            c = self.testo[self.i]
            if c == fine and aperte == 0:
                self.chiudi()
                return self.comandi
            aperte += {"(": 1, ")": -1}.get(c, 0)
            self.passo(c)
        if fine:
            raise ValueError("manca la chiusura")
        self.chiudi()
        return self.comandi

    def passo(self, c):
        self.i += 1
        if c == "'":
            self.apici()
        elif c == '"':
            self.virgolette()
        elif c == "\\":
            self.barra()
        elif c in " \t":
            self.chiudi_parola()
        elif c in "<>" or (c == "&" and self.testo.startswith(">", self.i)):
            self.ridirezione(c)
        elif c == "\n":
            self.a_capo()
        elif c == "`":
            self.dentro("`")
        elif c == "$" and self.testo.startswith("(", self.i):
            self.i += 1
            self.dentro(")")  # il comando fuori continua: la parola resta un valore da calcolare
        elif c in ";|&()":
            self.chiudi()
        elif c == "#" and self.parola is None:
            self.commento()
        else:
            self.aggiungi(c)

    def commento(self):
        fine = self.testo.find("\n", self.i)
        self.i = len(self.testo) if fine < 0 else fine

    def aggiungi(self, testo):
        """La parola si tiene a pezzi: incollarli uno per uno diventa lentissimo sui testi lunghi."""
        if self.parola is None:
            self.parola = []
        self.parola.append(testo)

    def chiudi_parola(self):
        if self.parola is not None:
            if not self.salta:
                self.parole.append("".join(self.parola))
            self.parola, self.salta = None, False

    def chiudi(self):
        self.chiudi_parola()
        self.salta = False
        if self.parole:
            self.comandi.append(self.parole)
            self.parole = []

    def apici(self):
        fine = self.testo.index("'", self.i)
        self.aggiungi(self.testo[self.i:fine])
        self.i = fine + 1

    def virgolette(self):
        self.aggiungi("")
        while self.i < len(self.testo):
            c = self.testo[self.i]
            self.i += 1
            if c == '"':
                return
            if c == "\\" and self.testo[self.i:self.i + 1] in ('"', "\\", "$", "`", "\n"):
                self.barra()
            elif c == "`":
                self.dentro("`")
            elif c == "$" and self.testo.startswith("(", self.i):
                self.i += 1
                self.dentro(")")
            else:
                self.aggiungi(c)
        raise ValueError("virgolette aperte")

    def dentro(self, fine):
        """$( ) o apici rovesci: quello che c'è dentro parte davvero."""
        sotto = Lettore(self.testo, self.profondita + 1)
        sotto.i = self.i
        self.comandi += sotto.leggi(fine)
        self.i = sotto.i + 1
        self.aggiungi("$")  # nella parola resta il segno che qui c'è un valore da calcolare

    def barra(self):
        c = self.testo[self.i:self.i + 1]
        self.i += 1
        if c != "\n":
            self.aggiungi(c)

    def ridirezione(self, c):
        if self.parola is not None and "".join(self.parola).isdigit():
            self.parola = None
        self.chiudi_parola()
        if c == "<" and self.testo.startswith("<", self.i) and not self.testo.startswith("<<", self.i):
            trovato = re.compile(r"""<(-?)[ \t]*(\\?)(["']?)([A-Za-z_][\w.-]*)\3""").match(self.testo, self.i)
            if trovato:
                trattino, barra, apice, segno = trovato.groups()
                self.incollati.append((segno, bool(trattino), bool(barra or apice)))
                self.i = trovato.end()
                return
        while self.testo[self.i:self.i + 1] in ("<", ">", "&", "|"):
            self.i += 1
        self.salta = True

    def a_capo(self):
        self.chiudi()
        della_riga = self.comandi[self.riga:]
        for segno, trattino, fermo in self.incollati:
            self.incollato(segno, trattino, fermo, della_riga)
        self.incollati, self.riga = [], len(self.comandi)

    def incollato(self, segno, trattino, fermo, della_riga):
        """Salta il testo di un heredoc. È codice se lo legge una shell, e lo sono i $( ) se il segno non ha apici."""
        rientro = r"\t*" if trattino else ""
        chiusura = re.compile(rf"^{rientro}{re.escape(segno)}$", re.MULTILINE).search(self.testo, self.i)
        if not chiusura:
            return  # chiusura mancante: le righe restano comandi, per prudenza
        corpo = self.testo[self.i:chiusura.start()]
        self.i = chiusura.end() + 1
        if any(_legge_codice(parole) for parole in della_riga):
            self.comandi += _comandi(corpo, self.profondita + 1)
        elif not fermo:
            for pezzo in re.findall(r"\$\(([^()]*)\)|`([^`]*)`", corpo):
                self.comandi += _comandi("".join(pezzo), self.profondita + 1)


def _comandi(testo, profondita=0):
    """Le parole di ogni comando. Se il testo non si capisce si taglia alla vecchia maniera, che ferma di più."""
    try:
        return Lettore(testo, profondita).leggi()
    except ValueError:
        comandi = []
        for pezzo in re.split(r"&&|\|\||;|\||&|\n|\(|\)|`", testo):
            try:
                comandi.append(shlex.split(pezzo))
            except ValueError:
                comandi.append(pezzo.split())
        return comandi


def _spoglia(parole):
    """Il comando senza quello che ha davanti: nohup, nice, A=1, sudo -u me…"""
    while parole and (os.path.basename(parole[0]) in AVVOLGENTI or "=" in parole[0] or
                      (parole[0].startswith("-") and len(parole) > 1)):
        if parole[0] == "command" and parole[1:2] in (["-v"], ["-V"]):
            return []  # chiede solo dove sta un programma
        parole = parole[2:] if parole[0] in ("-u", "-g", "-n") else parole[1:]
    return parole


def _legge_codice(parole):
    """Una shell senza un foglio da eseguire: i comandi li prende dal testo che le arriva."""
    parole = _spoglia(parole)
    return bool(parole) and os.path.basename(parole[0]) in SHELL and all(p.startswith("-") for p in parole[1:])


def _nomi(argomenti, con_valore):
    """Gli argomenti che non sono opzioni né valori di un'opzione."""
    nomi, salta = [], False
    for parola in argomenti:
        if salta:
            salta = False
        elif parola in con_valore:
            salta = True
        elif not parola.startswith("-"):
            nomi.append(parola)
    return nomi


def _pytest(argomenti):
    """'test' se pytest lancia tutte le prove: nessun file o cartella, oppure la cartella delle prove."""
    if set(argomenti) & {*AIUTO, "--version", "--collect-only", "--co"}:
        return None
    scelti = [n for n in _nomi(argomenti, PYTEST_CON_VALORE)  # «$…» è un nome che si saprà solo al lancio
              if "/" in n or ".py" in n or "$" in n or n in TUTTE]
    return "test" if not scelti or any(os.path.normpath(n) in TUTTE for n in scelti) else None


def _unittest(argomenti):
    """'test' se unittest cerca da solo le prove: con «discover» o senza nessun nome."""
    if set(argomenti) & set(AIUTO):
        return None
    return "test" if "discover" in argomenti or not _nomi(argomenti, UNITTEST_CON_VALORE) else None


def _modulo(modulo, argomenti):
    if modulo == "tools.load_guard":
        return "coda"
    if modulo == "pytest":
        return _pytest(argomenti)
    if modulo == "unittest":
        return _unittest(argomenti)
    return None


def _foglio(parole):
    """'casa' o 'coda' se il primo nome è uno dei due fogli della casa."""
    nome = os.path.basename(parole[0]) if parole else ""
    if nome == "load_guard.py":
        return "coda"
    return "casa" if nome == "start_house.py" and not set(parole[1:]) & set(AIUTO) else None


def _python(argomenti):
    """Le opzioni di Python stanno prima del foglio: un -m scritto dopo è del programma."""
    i = 0
    while i < len(argomenti) and argomenti[i].startswith("-") and argomenti[i] != "-":
        modulo = re.fullmatch(r"-[BdEiIOPqsSuvx]*m(.*)", argomenti[i])
        if modulo:
            resto = ([modulo.group(1)] if modulo.group(1) else []) + argomenti[i + 1:]
            return _modulo(resto[0], resto[1:]) if resto else None
        if argomenti[i] == "-c":
            return None
        i += 2 if argomenti[i] in CON_ARGOMENTO else 1
    return _foglio(argomenti[i:])


def _codice_della_shell(primo, resto):
    """Il testo che `bash -c …` o `eval …` eseguono, vuoto se non c'è."""
    if primo == "eval":
        return " ".join(resto)
    for i, parola in enumerate(resto[:-1]):
        if primo in SHELL and re.fullmatch(r"-[a-z]*c", parola):
            return resto[i + 1]
    return ""


def _lavoro(primo, resto):
    """Il tipo di lavoro di un comando, o None se è leggero."""
    if primo.startswith("python"):
        return _python(resto)
    if primo in ("pytest", "py.test"):
        return _pytest(resto)
    if primo in ("whisper", "ffmpeg"):
        domanda = "-i" not in resto and set(resto) & set(SOLO_DOMANDE)
        return None if domanda else primo
    return _foglio([primo, *resto]) if primo == "start_house.py" else None


def _lanci(comando, profondita=0):
    """Il tipo di lavoro di ogni programma pesante, o in coda, che parte davvero."""
    trovati = set()
    for parole in _comandi(comando or "", profondita):
        parole = _spoglia(parole)
        if not parole:
            continue
        primo, resto = os.path.basename(parole[0]), parole[1:]
        codice = _codice_della_shell(primo, resto)
        if codice and profondita < 3:
            trovati |= _lanci(codice, profondita + 1)
            continue
        lavoro = _lavoro(primo, resto)
        if lavoro:
            trovati.add(lavoro)
    return trovati


def _lavori(comando):
    """Cosa il comando lancia davvero: 'casa', 'whisper', 'ffmpeg', 'test', 'coda'. Citare un nome non basta.

    «coda» resta solo se non parte niente di pesante fuori dalla coda."""
    trovati = _lanci(comando)
    return trovati - {"coda"} if len(trovati) > 1 else trovati


def decidi(comando, motivo_occupato, righe_processi):
    comando = comando or ""
    lavori = _lavori(comando)

    # Comando che non lancia la casa né lavori pesanti
    if not lavori:
        return None

    # Se il comando passa dalla coda (tools/load_guard.py) la coda stessa regola il carico
    if "coda" in lavori:
        return None

    # Controllo sessione casa già attiva (solo per il lancio della casa)
    if "casa" in lavori:
        for riga in righe_processi:
            if "casa" in _lavori(riga):
                return ("blocca", "C'è già una sessione della casa in corso: ne parte una alla volta. Aspetta che finisca.")

    # Mac occupato
    if motivo_occupato:
        return ("blocca", f"Il Mac è troppo occupato ({motivo_occupato}): aspetta e riprova più tardi.")

    return None


def _annota(errore):
    """Una riga nel registro del guardiano: quando e che tipo di errore, mai il comando (può contenere cose private)."""
    with suppress(OSError), open(os.path.join(comune.stato_dir(), REGISTRO), "a", encoding="utf-8") as registro:
        registro.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} non riesco a misurare il carico ({errore})\n")


def _misura():
    """(perché il computer è occupato o testo vuoto, tipo dell'errore o testo vuoto).

    S19: `tools/load_guard.py` importa altri pezzi di `tools`, quindi serve la cima del progetto fra i posti dove Python
    cerca. Ci sta solo durante la misura e in fondo: un file messo in cima non passa davanti a quelli di Python. I pezzi
    caricati sono tutti protetti (ordine G53).
    """
    posti = list(sys.path)
    sys.path.append(RADICE)
    try:
        from tools import load_guard
        return load_guard.busy_reason() or "", ""
    except Exception as errore:
        return "", type(errore).__name__
    finally:
        sys.path[:] = posti


def _in_coda(comando):
    """(tipo di coda, lo stesso comando con la coda davanti al programma pesante), o None se la forma non è `SEMPLICE`.

    Un comando suggerito viene copiato e lanciato: nel dubbio non si suggerisce niente."""
    from tools import load_guard  # già caricato dalla misura
    forma = SEMPLICE.fullmatch(comando.strip())
    if not forma:
        return None
    parole = shlex.split(forma["programma"])
    tipo = CODA.get(_lavoro(os.path.basename(parole[0]), parole[1:]))
    if tipo is None or not load_guard.coda_accetta(parole):
        return None
    return tipo, forma["prima"] + load_guard.prefisso_coda(tipo, RADICE) + forma["programma"] + forma["dopo"]


def _cosa_fare(comando, motivo):
    """La frase per chi è stato fermato: liberare spazio, aspettare, oppure il comando pronto per la coda."""
    from tools import load_guard  # già caricato dalla misura
    if motivo.startswith(load_guard.DISCO_PIENO):
        return f"Il disco è troppo pieno ({motivo}): libera spazio, poi rilancia il comando. Aspettare o mettersi in coda non basta."
    fermo = f"Il Mac è troppo occupato ({motivo}): aspetta e riprova più tardi."
    if "casa" in _lavori(comando):
        return fermo
    in_coda = _in_coda(comando)
    if in_coda is None:
        return (f"{fermo} Per avere il comando pronto per la coda, lancia un solo programma pesante alla volta, "
                "con un comando semplice e i nomi dei file scritti per intero.")
    tipo, pronto = in_coda
    consiglio = " Se ti bastano poche prove, lancia solo quelle: tutte insieme le fa la copia pubblica." if tipo == "suite" else ""
    return (f"{fermo}{consiglio} Oppure mettilo in coda: parte da solo quando il Mac si libera. "
            f"Ha al massimo {load_guard.secondi_massimi(tipo) // 60} minuti per finire: se ne servono di più, aspetta. "
            f"Comando pronto, dalla stessa cartella:\n{pronto}")


def da_evento(evento):
    comando = comune.campo(evento, "command")
    lavori = _lavori(comando)
    if not lavori or "coda" in lavori:  # un comando leggero, o già in coda, non ha bisogno della misura
        return None

    motivo_occupato, errore = _misura()
    if errore:
        _annota(errore)

    # Righe processi solo se il comando lancia la casa
    righe_processi = []
    if "casa" in lavori:
        try:
            proc = subprocess.run(["ps", "-axo", "command="], capture_output=True, text=True, timeout=5)
            if proc.returncode == 0:
                righe_processi = proc.stdout.strip().split("\n")
        except Exception:
            righe_processi = []

    esito = decidi(comando, motivo_occupato, righe_processi)
    if motivo_occupato and esito and esito[1].startswith("Il Mac è troppo occupato"):
        return esito[0], _cosa_fare(comando, motivo_occupato)
    if errore and esito is None:
        # Si passa, ma dicendolo: anche la coda usa load_guard.py, quindi fermare qui non lascerebbe nessuna strada.
        return ("avvisa", f"Guardiano del carico: non riesco a misurare il carico ({errore}). Il comando parte lo stesso: "
                          "se il computer è affaticato aspetta tu, e dillo a Titolare.")
    return esito


if __name__ == "__main__":
    comune.esegui(da_evento)
