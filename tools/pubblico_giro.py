"""Il portiere della copia pubblica: copia origin/main del repo privato nel repo copia, dopo anonimizzazione e controllo.

Prima stava fuori dal progetto (~/.house-notify/pubblico-giro/giro.py); ordine K74 dell'8/12/2026.
Uso: python -m tools.pubblico_giro [--prova | --candidata <albero> [--ramo casa/<nome>] [--titolo <frase>]
[--guide <segno>]].
Gli elenchi privati (privati.txt, parole-private.txt, ammessi.txt) e i file di stato restano fuori, nella cartella
PUBBLICO_GIRO_CARTELLA (predefinita: ~/.house-notify/pubblico-giro, la stessa di prima). Con --prova non crea commit e non invia nulla.
Con --candidata <albero> manda l'albero da promuovere sul ramo sviluppo della copia (PR verso main) e dice
com'è la sua CI. Uscite: 0 verde, 1 rosso o errore, 2 bloccato dallo scanner, 3 in corso.
Con --ramo casa/<nome> l'albero va su un ramo suo con una PR sua (un lavoro della casa): stampa anche «pr: N».
Con --guide (S24) il commit di quel lavoro dice, nell'ultima riga, quali guide mancano: lo legge il passo «Le due
guide» dei controlli della copia, che da lì non potrebbe saperlo (tools/doc_obbligatoria.py).
Senza parole-private.txt (almeno due parole) si ferma prima di tutto: niente copia, niente invio, uscita 1.
Non cambia la visibilità di nessun repo, non forza mai un push, non stampa token.
Il blocco è uno solo (.blocco). C95: chi lo trova preso riceve «un altro giro è già in corso»; la promozione
(--promozione) lascia il file promozione-in-attesa.txt e, finché è fresco, gli altri cedono il turno a lei. Chi prende e
lascia il blocco è scritto in blocco.log. Dopo un errore il blocco si lascia prima di mandare l'avviso.
G40: accanto a «riprovo al prossimo giro» c'è l'impronta dell'errore e da quanti giri di fila è lo stesso
(errori-di-fila.txt): così la sentinella capisce quando un errore non passa da solo. Ogni chiamante (giro di main,
candidata di un ramo, promozione) ha il suo conto: un giro riuscito azzera solo il conto di chi l'ha fatto.
Quando lo scanner blocca, l'avviso dice quanti casi, dove sta l'elenco e i primi tre (file e riga, mai il valore).
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from tools import doc_obbligatoria, notifica_mac, ramo_cervello, sistema
from tools import pubblico_scanner as scanner

CASA = os.environ.get("PUBBLICO_GIRO_CARTELLA") or str(Path.home() / ".house-notify" / "pubblico-giro")
PRIVATO = os.environ.get("PUBBLICO_GIRO_REPO") or str(Path.home() / "Ai-Software-House")
REPO = "gian1191/ai-software-house-ci"
URL = os.environ.get("PUBBLICO_GIRO_URL") or f"https://github.com/{REPO}.git"
NOME = "gian1191"
EMAIL = scanner.PROPRIO_NOREPLY
CASA_UTENTE = str(Path.home())
UFFICIO_VERO = ".".join(("192", "168", "1", "20")) + ":8765"  # a pezzi: questo file va anche nella copia pubblica
TITOLO_AVVISO = "NON riuscito: giro della copia pubblica"
PERCORSO_MAC = "/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin"  # solo-mac: ok (era in sync_pubblico.sh)

FILE_PAROLE = "parole-private.txt"
MINIMO_PAROLE = 2  # il programma di prima ne aveva due scritte nel codice: con meno il cancello sarebbe più largo
RIPROVO = "riprovo al prossimo giro"  # la sentinella la legge come «attesa»: non è un rosso del lavoro
OCCUPATO = "un altro giro è già in corso"  # la promozione la riconosce e riprova (tools/promozione_pubblica.py)
PROMOZIONE = "--promozione"  # chi chiede è la promozione in main: ha la precedenza sugli altri (C95)
IN_ATTESA = "promozione-in-attesa.txt"
SCADENZA_ATTESA = 10 * 60  # secondi: una promozione che ha smesso di aspettare non ferma gli altri per sempre
REGISTRO_BLOCCO = "blocco.log"
FILE_ERRORI = "errori-di-fila.txt"  # G40: una riga «chiamante<TAB>impronta<TAB>giri» per ogni chiamante fermo
CONTI_TENUTI = 50  # G40: i chiamanti fermi ricordati al massimo (i rami casa/… che non tornano non lo fanno crescere)
CASI_AVVISO = 3  # G40: quanti casi dello scanner finiscono nell'avviso
RIGHE_REGISTRO = 500

PROVA = False  # --prova: nessun commit e nessun invio (lo decide main)
ERRORE_DEL_GIRO = None  # G40: impronta dell'errore di questo giro (None: il giro non si è fermato su un errore)
CHI = "giro di main"  # G40: chi usa il portiere in questo giro (lo decide main); ognuno ha il suo conto degli errori
RAMO = re.compile(r"sviluppo|casa/[A-Za-z0-9][A-Za-z0-9._-]*")


def p(nome):
    return os.path.join(CASA, nome)


def leggi(nome):
    try:
        with open(p(nome), encoding="utf-8") as f:
            return f.read().strip()
    except FileNotFoundError:
        return ""


def scrivi(nome, testo):
    with open(p(nome) + ".tmp", "w", encoding="utf-8") as f:
        f.write(testo.rstrip("\n") + "\n")
    os.replace(p(nome) + ".tmp", p(nome))


def stato(righe):
    testa = time.strftime("%d/%m/%Y %H:%M:%S") + (" (PROVA: nessun invio)" if PROVA else "")
    testo = "\n".join([testa, *righe])
    scrivi("stato.txt", testo)
    print(testo)


def impronta_errore(testo):
    """Uguale per lo stesso errore anche se cambiano numeri, commit e cartelle temporanee."""
    pulito = re.sub(r"pubblico-(?:giro|candidata)-\S*", "pubblico-tmp", str(testo))
    pulito = re.sub(r"\b[0-9a-f]{7,64}\b|\d+", "0", pulito)
    return hashlib.sha256(pulito.encode("utf-8")).hexdigest()[:12]


def riprovo(errore):
    """La riga «riprovo al prossimo giro» con l'impronta dell'errore e da quanti giri di fila è lo stesso (G40).

    La legge la sentinella (tools/sentinella_sviluppo.py, FERMO_DA). Con --prova il conto non si tocca.
    """
    global ERRORE_DEL_GIRO
    impronta = impronta_errore(errore)
    conti = conti_errori()
    vecchia, giri = conti.pop(CHI, ("", 0))
    giri = giri + 1 if vecchia == impronta else 1
    if not PROVA:
        conti[CHI] = (impronta, giri)
        scrivi_conti(conti)
    ERRORE_DEL_GIRO = impronta
    return f"{RIPROVO}: stesso errore da {giri} giri di fila (impronta {impronta})"


def conti_errori():
    """{chiamante: (impronta, giri)} da FILE_ERRORI; le righe che non hanno la forma giusta si lasciano cadere."""
    conti = {}
    for riga in leggi(FILE_ERRORI).splitlines():
        parti = riga.split("\t")
        if len(parti) == 3 and parti[2].isdigit():
            conti[parti[0]] = (parti[1], int(parti[2]))
    return conti


def scrivi_conti(conti):
    righe = [f"{chi}\t{impronta}\t{giri}" for chi, (impronta, giri) in conti.items()][-CONTI_TENUTI:]
    if righe:
        scrivi(FILE_ERRORI, "\n".join(righe))
    else:
        with contextlib.suppress(FileNotFoundError):
            os.remove(p(FILE_ERRORI))


def azzera_errori():
    """Un giro arrivato in fondo senza fermarsi su un errore: riparte da zero solo il conto di chi l'ha fatto."""
    if not PROVA:
        conti = conti_errori()
        conti.pop(CHI, None)
        scrivi_conti(conti)


def primi_casi(trovati, quanti=CASI_AVVISO):
    """I primi casi dello scanner come «file:riga (tipo)», mai il valore trovato: l'avviso va anche fuori dal Mac.

    Un caso alla riga 0 riguarda il nome o il tipo del file: il nome potrebbe essere proprio il dato, non si mostra.
    """
    return ", ".join(f"{rel}:{riga} ({tipo})" if riga else f"nel nome o nel tipo di un file ({tipo})"
                     for tipo, rel, riga, _valore, _impronta in trovati[:quanti])


def avvisa(chiave, messaggio, esegui=None):
    """Notifica una sola volta per ogni caso nuovo: sul Mac cliccabile e girata a Telegram (da notifica_mac)."""
    chiave = chiave.strip()  # l'appunto si rilegge senza spazi in fondo: si confronta e si scrive uguale
    if PROVA or leggi("notificato.txt") == chiave:
        return
    comando = ["osascript", "-e", "on run argv",  # solo-mac: ok (su Linux manda non trova il comando e si passa oltre)
               "-e", f'display notification (item 1 of argv) with title "{TITOLO_AVVISO}"',
               "-e", "end run", messaggio[:200], TITOLO_AVVISO]
    try:
        notifica_mac.manda(comando, esegui, check=False)
    except OSError:
        pass
    scrivi("notificato.txt", chiave)


def promozione_in_attesa(adesso=None):
    """Vero se una promozione aspetta il blocco da meno di SCADENZA_ATTESA secondi (una data nel futuro non vale)."""
    try:
        quando = float(leggi(IN_ATTESA).split()[0])
    except (IndexError, ValueError):
        return False
    passati = (time.time() if adesso is None else adesso) - quando
    return 0 <= passati < SCADENZA_ATTESA


def segna_attesa():
    scrivi(IN_ATTESA, f"{int(time.time())} {time.strftime('%d/%m/%Y %H:%M:%S')}")


def togli_attesa():
    with contextlib.suppress(FileNotFoundError):
        os.remove(p(IN_ATTESA))


def chiamante(scelta, ramo, promozione):
    if promozione:
        return "promozione"
    return "giro di main" if scelta is None else f"candidata {ramo}"


def registro(azione, chi):
    """Una riga per ogni blocco preso o lasciato: ora, azione, programma, pid. Tiene le ultime RIGHE_REGISTRO."""
    riga = f"{time.strftime('%d/%m/%Y %H:%M:%S')}\t{azione}\t{chi}\tpid {os.getpid()}"
    scrivi(REGISTRO_BLOCCO, "\n".join([*leggi(REGISTRO_BLOCCO).splitlines(), riga][-RIGHE_REGISTRO:]))


def esegui(comando, cwd=None, env=None):
    r = subprocess.run(comando, cwd=cwd, env=env, capture_output=True, text=True, timeout=300)
    if r.returncode:
        raise RuntimeError(f"{' '.join(comando[:3])} non riuscito: {r.stderr.strip()[-400:]}")
    return r.stdout.strip()


# ---------------------------------------------------------------- anonimizzazione

def parole_private():
    """Coppie (parola, sostituto) da parole-private.txt, una per riga separate da TAB: stanno fuori dal progetto."""
    coppie = []
    for riga in leggi(FILE_PAROLE).splitlines():
        parola, _, sostituto = riga.partition("\t")
        if len(parola.strip()) >= 3 and not riga.startswith("#"):
            coppie.append((parola.strip(), sostituto.strip() or "dato-privato"))
    return coppie


def fermo_senza_parole():
    """Cancello chiuso se l'elenco delle parole private manca o è corto: dà la frase del blocco, None se è a posto.

    Il programma di prima toglieva e bloccava sempre le sue due parole. Queste stanno in un file fuori dal progetto:
    se il file non c'è, andare avanti vorrebbe dire mandarle nella copia pubblica senza cercarle.
    """
    quante = len(parole_private())
    if quante >= MINIMO_PAROLE:
        return None
    frase = (f"FERMO, niente invio: in {FILE_PAROLE} servono almeno {MINIMO_PAROLE} parole private, "
             f"ne ho trovate {quante}")
    stato([frase, "il file sta nella cartella del portiere: " + p(FILE_PAROLE), riprovo(frase)])
    avvisa(f"fermo {FILE_PAROLE} {quante}",
           f"Perché: sul Mac manca l'elenco delle parole private ({FILE_PAROLE})\n"
           "Tu: scrivilo, poi riparto da solo. Intanto non mando niente alla copia pubblica")
    return frase


def sostituisci(percorso, testo, private=()):
    testo = testo.replace("~/progetti/mio-progetto", "~/progetti/mio-progetto")
    testo = re.sub(r"(?i)(?<![a-z0-9-])[a-z0-9-]{1,63}\.tail[0-9a-f]{6}\.ts\.net", "macbook.esempio.ts.net", testo)
    testo = re.sub(r"(?i)\btail[0-9a-f]{6}\b", "esempio", testo)
    if percorso == "tests/test_ufficio_host.py":
        testo = testo.replace(UFFICIO_VERO, scanner.UFFICIO_FINTO + ":8765")
    if percorso == ".github/workflows/ci.yml":  # la copia ha il suo progetto Sonar: mai scrivere in quello privato
        testo = re.sub(r"gian1191_ai-software-house(?!-ci)", "gian1191_ai-software-house-ci", testo)
    if CASA_UTENTE.startswith("/Users/"):
        testo = testo.replace(CASA_UTENTE, "/Users/utente")
    elif CASA_UTENTE.startswith("/home/"):  # O05: su Linux la cartella personale sta in /home (mai un nome più lungo)
        testo = re.sub(re.escape(CASA_UTENTE) + r"(?![A-Za-z0-9._-])", "/home/utente", testo)
    for parola, sostituto in private:
        testo = re.sub(re.escape(parola), sostituto, testo, flags=re.IGNORECASE)
    for nome, finto in (("Titolare", "Titolare"), ("titolare", "titolare"), ("TITOLARE", "TITOLARE")):
        testo = testo.replace(nome, finto)
    return re.sub(r"(?i)relay-privato", "relay-privato", testo)


def file_di(radice):
    for cartella, sotto, nomi in os.walk(radice):
        sotto[:] = [s for s in sotto if s != ".git"]
        for n in nomi + [s for s in sotto if os.path.islink(os.path.join(cartella, s))]:
            intero = os.path.join(cartella, n)
            yield intero, os.path.relpath(intero, radice)


def anonimizza(radice):
    cambiati, private = [], parole_private()
    for intero, rel in file_di(radice):
        if os.path.islink(intero):
            continue
        with open(intero, "rb") as f:
            dati = f.read()
        if b"\0" in dati:
            continue
        try:
            testo = dati.decode("utf-8")
        except UnicodeDecodeError:
            continue
        nuovo = sostituisci(rel, testo, private)
        if nuovo != testo:
            with open(intero, "wb") as f:
                f.write(nuovo.encode("utf-8"))
            cambiati.append(rel)
    return cambiati


# ---------------------------------------------------------------- scanner

def ammessi():
    return {r.split()[0] for r in leggi("ammessi.txt").splitlines() if r.strip() and not r.startswith("#")}


def personali():
    """Dati veri del Mac più le parole scritte da te in privati.txt (una per riga) e in parole-private.txt."""
    valori = scanner.valori_del_mac(PRIVATO)
    for parola, _ in parole_private():
        valori[parola] = "parola-vietata"
    for riga in leggi("privati.txt").splitlines():
        if len(riga.strip()) >= 3 and not riga.startswith("#"):
            valori[riga.strip()] = "dato-tuo"
    return valori


# ---------------------------------------------------------------- CI del repo copia

def esito_ci(sha, evento=None):
    filtro = ["--event", evento] if evento else []
    giri = json.loads(esegui(["gh", "run", "list", "-R", REPO, "--commit", sha, *filtro,
                              "--json", "databaseId,status,conclusion,url"]) or "[]")
    # Un giro «saltato» (per esempio «Allarme rami» quando non c'è niente da allarmare) non dice niente sul codice:
    # non conta, né verde né rosso. Prima finiva in testa alla lista e faceva scrivere «CI: ROSSO» (16-17/12/2026).
    giri = [g for g in giri if g.get("conclusion") != "skipped"]
    if not giri:
        return "in corso", "il giro non compare ancora"
    giro = giri[0]
    if giro["status"] != "completed":
        return "in corso", giro["url"]
    if giro["conclusion"] == "success":
        return "verde", giro["url"]
    nota = ""
    try:
        lavori = json.loads(esegui(["gh", "api", f"repos/{REPO}/actions/runs/{giro['databaseId']}/jobs"]))["jobs"]
        for lavoro in lavori:
            if not lavoro.get("steps"):
                note = json.loads(esegui(["gh", "api", f"repos/{REPO}/check-runs/{lavoro['id']}/annotations"]))
                if note:
                    nota = " — non partito: " + note[0]["message"]
    except (RuntimeError, ValueError, KeyError):
        pass
    return "rosso", giro["url"] + nota


def controlla_ci(privato, pubblico):
    esito, dettaglio = esito_ci(pubblico)
    stato([f"privato main: {privato[:8]}", f"copia: {pubblico[:8]}", f"CI: {esito.upper()}", dettaglio])
    if esito == "rosso":
        avvisa(f"rosso {pubblico}", f"CI rossa sulla copia {pubblico[:8]}: vedi stato.txt")


# ---------------------------------------------------------------- giro

def giro():
    if fermo_senza_parole():
        return 1
    esegui(["git", "-C", PRIVATO, "fetch", "--quiet", "origin", "main"])
    sha = esegui(["git", "-C", PRIVATO, "rev-parse", "origin/main"])
    if not PROVA and sha == leggi("ultimo_sha.txt"):
        pubblico = leggi("ultimo_pubblico.txt")
        if pubblico:
            controlla_ci(sha, pubblico)
        return 0
    if motivo := ramo_cervello.problema(sha, PRIVATO):  # G70: il secondo cervello non va mai nella copia
        stato([f"privato main: {sha[:8]}", f"NON PUBBLICATO: {motivo}"])
        avvisa("cervello " + sha[:12], f"Copia NON pubblicata: {motivo}")
        return 2
    with tempfile.TemporaryDirectory(prefix="pubblico-giro-") as tmp:
        albero, copia, archivio = (os.path.join(tmp, n) for n in ("albero", "copia", "main.tar"))
        os.mkdir(albero)
        esegui(["git", "-C", PRIVATO, "archive", "-o", archivio, sha])
        esegui(["tar", "-xf", archivio, "-C", albero])
        cambiati = anonimizza(albero)
        trovati = scanner.scansiona(file_di(albero), ammessi(), personali())
        elenco = [f"{c}\t{rel}:{riga}\t{v}\timpronta {k}" for c, rel, riga, v, k in trovati]
        scrivi("scansione.txt", "\n".join(elenco) or "niente da segnalare")
        totale = sum(1 for _ in file_di(albero))
        base = [f"privato main: {sha[:8]}", f"file: {totale}, anonimizzati: {len(cambiati)}"]
        if trovati:
            conta = {}
            for t in trovati:
                conta[t[0]] = conta.get(t[0], 0) + 1
            stato(base + [f"NON PUBBLICATO: lo scanner ha trovato {len(trovati)} casi ("
                          + ", ".join(f"{k}: {n}" for k, n in sorted(conta.items())) + ")",
                          "elenco completo: " + p("scansione.txt"), *elenco[:15]])
            avvisa("blocco " + scanner.impronta("blocco", "", "".join(sorted(t[4] for t in trovati))),
                   f"Copia NON pubblicata: {len(trovati)} casi sospetti. Primi: {primi_casi(trovati)}. "
                   "Elenco: scansione.txt")
            return 2

        esegui(["git", "clone", "--quiet", "--depth", "1", URL, copia])
        for nome in os.listdir(copia):
            if nome != ".git":
                intero = os.path.join(copia, nome)
                if os.path.isdir(intero) and not os.path.islink(intero):
                    shutil.rmtree(intero)
                else:
                    os.remove(intero)
        shutil.copytree(albero, copia, symlinks=True, dirs_exist_ok=True)
        esegui(["git", "add", "-A", "-f"], cwd=copia)
        diversi = esegui(["git", "diff", "--cached", "--name-only"], cwd=copia).splitlines()
        if PROVA:
            stato(base + ["scanner: pulito", f"file diversi dalla copia online: {len(diversi)}", *diversi[:15]])
            return 0
        if diversi:
            env = dict(os.environ, GIT_AUTHOR_NAME=NOME, GIT_AUTHOR_EMAIL=EMAIL,
                       GIT_COMMITTER_NAME=NOME, GIT_COMMITTER_EMAIL=EMAIL)
            esegui(["git", "-c", "commit.gpgsign=false", "commit", "--quiet", "-m",
                    f"Stato di main (copia anonimizzata) {sha[:8]}"], cwd=copia, env=env)
            esegui(["git", "push", "--quiet", "origin", "HEAD:main"], cwd=copia)
        pubblico = esegui(["git", "rev-parse", "HEAD"], cwd=copia)
        scrivi("ultimo_pubblico.txt", pubblico)
        scrivi("ultimo_sha.txt", sha)
        controlla_ci(sha, pubblico)
        return 0


# ---------------------------------------------------------------- albero da promuovere

def rispondi(codice, ultima, commit="", pr=0):
    righe = ([f"candidata: {commit}"] if commit else []) + ([f"pr: {pr}"] if pr else []) + [ultima]
    scrivi("stato-candidata.txt", "\n".join([time.strftime("%d/%m/%Y %H:%M:%S"), *righe]))
    print("\n".join(righe))
    return codice


def titolo_sicuro(frase, predefinito):
    """Titolo letto dalla riga di comando: una riga breve, senza dati personali (il repo copia è pubblico).

    K81: la frase passa anche dallo scanner dei file, con le stesse parole private (personali()). Se trova un caso
    torna il titolo predefinito e scrive nel registro solo il tipo del caso, mai la parola trovata.
    """
    riga = re.sub(r"\s+", " ", (frase or "")).strip().replace("Titolare", "Titolare")
    if not riga or len(riga) > 120 or re.search(r"/Users/|/home/|~/|@\S+\.\S+|https?://", riga):
        return predefinito
    casi = sorted({categoria for categoria, _, _ in scanner.casi_nel_testo(riga, "titolo", personali())})
    if casi:
        print(f"titolo non usato: lo scanner ci ha trovato {', '.join(casi)}; uso «{predefinito}»", file=sys.stderr)
        return predefinito
    return riga


def _segno_guide(guide):
    """S24: l'ultima riga del commit di un lavoro; niente per la promozione."""
    return [] if guide is None else ["-m", doc_obbligatoria.SEGNO + guide]


def _gia_inviato(copia, commit, albero, guide):
    """Vero se l'ultimo commit del ramo porta già questi file e, per un lavoro, lo stesso segno delle guide.

    Le pagine tecniche non viaggiano: se cambiano solo loro i file sono gli stessi ma il segno no, e serve un giro nuovo."""
    inviato, _, messaggio = esegui(["git", "log", "-1", "--format=%T%n%B", commit], cwd=copia).partition("\n")
    return inviato == albero and (guide is None or doc_obbligatoria.leggi_segno(messaggio) == guide)


def candidata(rev, ramo="sviluppo", titolo="", guide=None):
    if guide not in (None, *doc_obbligatoria.SEGNI):
        return rispondi(1, "il segno delle guide non è valido")
    if not re.fullmatch(r"[0-9a-f]{40,64}", rev):
        return rispondi(1, "albero non valido")
    if not RAMO.fullmatch(ramo):
        return rispondi(1, "ramo della copia non valido")
    fermo = fermo_senza_parole()
    if fermo:
        return rispondi(1, fermo)
    rc = giro()  # prima il main della copia deve essere quello privato di adesso
    if rc:
        return rispondi(rc, "il main della copia non è aggiornato: vedi stato.txt")
    if motivo := ramo_cervello.problema(rev, PRIVATO):  # G70: il secondo cervello non va mai nella copia
        return rispondi(1, motivo)
    with tempfile.TemporaryDirectory(prefix="pubblico-candidata-") as tmp:
        albero, copia, archivio = (os.path.join(tmp, n) for n in ("albero", "copia", "candidata.tar"))
        os.mkdir(albero)
        esegui(["git", "-C", PRIVATO, "archive", "-o", archivio, rev])
        esegui(["tar", "-xf", archivio, "-C", albero])
        anonimizza(albero)
        trovati = scanner.scansiona(file_di(albero), ammessi(), personali())
        if trovati:
            scrivi("scansione-candidata.txt",
                   "\n".join(f"{c}\t{rel}:{riga}\t{v}\timpronta {k}" for c, rel, riga, v, k in trovati))
            return rispondi(2, f"NON inviato: lo scanner ha trovato {len(trovati)} casi, primi: "
                            f"{primi_casi(trovati)}; elenco in {p('scansione-candidata.txt')}")
        esegui(["git", "clone", "--quiet", URL, copia])
        principale = esegui(["git", "rev-parse", "origin/main"], cwd=copia)
        rami = esegui(["git", "for-each-ref", "--format=%(objectname)", f"refs/remotes/origin/{ramo}"], cwd=copia)
        for nome in os.listdir(copia):
            if nome != ".git":
                intero = os.path.join(copia, nome)
                if os.path.isdir(intero) and not os.path.islink(intero):
                    shutil.rmtree(intero)
                else:
                    os.remove(intero)
        shutil.copytree(albero, copia, symlinks=True, dirs_exist_ok=True)
        esegui(["git", "add", "-A", "-f"], cwd=copia)
        nuovo = esegui(["git", "write-tree"], cwd=copia)
        ha_main = bool(rami) and subprocess.run(["git", "merge-base", "--is-ancestor", principale, rami],
                                                cwd=copia, check=False).returncode == 0
        # S24: le pagine tecniche non viaggiano. Se cambiano solo loro l'albero è lo stesso, ma il segno no: serve un giro nuovo
        if ha_main and _gia_inviato(copia, rami, nuovo, guide):
            commit = rami  # già inviato: si legge solo l'esito
        else:
            genitori = (["-p", rami] if rami else []) + ([] if ha_main else ["-p", principale])
            env = dict(os.environ, GIT_AUTHOR_NAME=NOME, GIT_AUTHOR_EMAIL=EMAIL,
                       GIT_COMMITTER_NAME=NOME, GIT_COMMITTER_EMAIL=EMAIL)
            commit = esegui(["git", "-c", "commit.gpgsign=false", "commit-tree", nuovo, *genitori,
                             "-m", titolo_sicuro(titolo, f"Promozione in main (automatica) {rev[:8]}"),
                             *_segno_guide(guide)], cwd=copia, env=env)
            esegui(["git", "push", "--quiet", "origin", f"{commit}:refs/heads/{ramo}"], cwd=copia)
    elenco = ["gh", "pr", "list", "-R", REPO, "--head", ramo, "--base", "main", "--state", "open", "--json", "number"]
    aperte = json.loads(esegui(elenco) or "[]")
    if not aperte:
        nome = titolo_sicuro(titolo, "Promozione in main (automatica)" if ramo == "sviluppo" else "Verde per: un lavoro della casa")
        esegui(["gh", "pr", "create", "-R", REPO, "--head", ramo, "--base", "main", "--title", nome,
                "--body", "Serve solo a far girare prove e Sonar. Non va unita."])
        aperte = json.loads(esegui(elenco) or "[]")
    elif titolo and not PROVA:
        esegui(["gh", "pr", "edit", str(aperte[0]["number"]), "-R", REPO, "--title", titolo_sicuro(titolo, "Promozione in main (automatica)")])
    esito, dettaglio = esito_ci(commit, "pull_request")
    codice = {"verde": 0, "rosso": 1}.get(esito, 3)
    return rispondi(codice, f"CI della copia {esito.upper()}: {dettaglio}", commit,
                    aperte[0]["number"] if aperte else 0)


_RETE = ("failed to get", "api.github.com", "timeout", "timed out", "could not resolve", "connection", "tls", "eof", "network")


def spiega(errore):
    """Frase semplice per Titolare: niente comandi né indirizzi, il dettaglio resta nel log e nello stato."""
    testo = str(errore).lower()
    if isinstance(errore, subprocess.TimeoutExpired) or any(parola in testo for parola in _RETE):
        cosa = "GitHub non ha risposto: è quasi sempre un problema di rete passeggero"
    else:
        cosa = "Il giro di controllo della copia pubblica si è fermato per un errore"
    return f"Perché: {cosa}\nTu: niente, riprovo da solo al prossimo giro"


def dopo(argv, opzione):
    return (argv[argv.index(opzione) + 1:] or [""])[0] if opzione in argv else None


def main(argv=None):
    global PROVA, ERRORE_DEL_GIRO, CHI
    argv = sys.argv[1:] if argv is None else argv
    PROVA = "--prova" in argv
    ERRORE_DEL_GIRO = None
    if sistema.nome() == "mac":  # come faceva sync_pubblico.sh: gh di Homebrew anche sotto launchd
        parti = os.environ.get("PATH", "").split(os.pathsep)
        os.environ["PATH"] = os.pathsep.join([p_ for p_ in parti if p_] + [p_ for p_ in PERCORSO_MAC.split(":") if p_ not in parti])
    os.environ["GIT_TERMINAL_PROMPT"] = "0"
    os.makedirs(CASA, exist_ok=True)
    ramo = dopo(argv, "--ramo") or ("" if "--ramo" in argv else "sviluppo")
    titolo = dopo(argv, "--titolo") or ""
    scelta = dopo(argv, "--candidata")
    if scelta is not None:
        if PROVA:
            return rispondi(1, "--candidata non si usa con --prova")
    promozione = PROMOZIONE in argv
    chi = CHI = chiamante(scelta, ramo, promozione)  # G40: riprovo arriva solo dopo il controllo con RAMO
    if not promozione and promozione_in_attesa():
        print(OCCUPATO)  # cede il turno alla promozione: chi chiede riprova da solo
        return 0 if scelta is None else 3
    with open(p(".blocco"), "w") as blocco:
        try:
            fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            if promozione:
                segna_attesa()
            print(OCCUPATO)
            return 0 if scelta is None else 3
        if promozione:
            togli_attesa()
        registro("preso", chi)
        try:
            codice = giro() if scelta is None else candidata(scelta, ramo, titolo, dopo(argv, "--guide"))
        except (RuntimeError, OSError, ValueError, subprocess.TimeoutExpired) as errore:
            stato([f"ERRORE: {errore}", riprovo(errore)])
            print(f"giro non riuscito (dettaglio tecnico): {errore}".replace("\n", " "))
            if scelta is not None:
                print(f"errore: {errore}".replace("\n", " "))
            fallito = errore
        else:
            if ERRORE_DEL_GIRO is None:  # G40: il giro è arrivato in fondo, anche se rosso o bloccato dallo scanner
                azzera_errori()
            return codice
        finally:
            registro("lasciato", chi)
    avvisa("errore " + str(fallito)[:80], spiega(fallito))  # a blocco libero: la notifica può metterci tanto
    return 1


if __name__ == "__main__":
    sys.exit(main())
