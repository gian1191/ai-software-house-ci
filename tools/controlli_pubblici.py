"""Controlli dei lavori della casa letti dal repo copia pubblico, al posto delle Actions del repo privato.

Spento di default: si accende scrivendo 1 in runs/controlli-pubblici.txt (o CONTROLLI_PUBBLICI=1) e vale solo per il
repo della casa. Ogni ramo ai-house/<nome> ha il suo ramo casa/<nome> e la sua PR nella copia; ogni ramo ai/<nome>
di una sessione di Claude ha casa/claude-<nome>. «verde» vuol dire CI verde e
Quality Gate di Sonar OK proprio su quel commit, senza problemi nuovi su Sonar (K15: anche uno solo fa rosso).
S24: se il lavoro cambia il codice senza aggiornare le due guide è rosso subito, senza aspettare le prove.
Non scrive niente su GitHub privato: qualunque dubbio ferma.
O22: dove manca lo script del Mac ma la macchina Oracle è pronta, lo stesso giro lo lancia tools/giri_da_oracle.py.

Uso (dallo script allinea-pr.sh della casa):
    python -m tools.controlli_pubblici attivi                 # esce 0 se l'interruttore è acceso
    python -m tools.controlli_pubblici pr <ramo> <base>       # stampa True (verde), False (rosso) o Attesa
    python -m tools.controlli_pubblici base <base> [--aspetta] # stampa success, failure o niente
    python -m tools.controlli_pubblici chiudi <ramo>          # chiude la PR della copia e ne cancella il ramo
    python -m tools.controlli_pubblici pulisci                # lo fa per i rami che nel privato non ci sono più
"""
from __future__ import annotations

import calendar
import contextlib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from tools import doc_obbligatoria, giri_da_oracle, promozione_pubblica as copia, promuovi, push_unico, sonar_copertura, titoli_pubblici

_QUI = Path(__file__).resolve().parent.parent
CASA = _QUI.parent.parent if _QUI.parent.name == "work" else _QUI
VARIABILE = "CONTROLLI_PUBBLICI"
INTERRUTTORE = "controlli-pubblici.txt"
REPO_PRIVATO = "gian1191/ai-software-house"
REPO_COPIA = "gian1191/ai-software-house-ci"
PROGETTO = copia.PROGETTO
VERDE, ROSSO, ATTESA, FERMO = "verde", "rosso", "attesa", "fermo"
CONFLITTO = "conflitto"  # il ramo non si unisce alla base: lo deve sistemare chi sviluppa, non è un guasto
SECONDI_ATTESA = 20 * 60
PASSO = 60
RAMO_CASA = re.compile(r"ai-house/([A-Za-z0-9][A-Za-z0-9._-]*)")
RAMO_SESSIONE = re.compile(r"ai/([A-Za-z0-9][A-Za-z0-9._-]*)")  # lavori delle sessioni di Claude
SESSIONE_IN_COPIA = "claude-"  # casa/claude-<nome>: non si scontra con i casa/<nome> della casa
RAMO_COPIA = re.compile(r"sviluppo|casa/[A-Za-z0-9][A-Za-z0-9._-]*")
PR_COPIA = re.compile(r"^pr: (\d+)$", re.MULTILINE)
# merge-tree elenca i file in conflitto come «modo oggetto stadio<TAB>file», poi li racconta a parole
STADIO = re.compile(r"^\d{6} [0-9a-f]+ [123]\t(.+)$", re.MULTILINE)
CONFLITTO_IN = re.compile(r"Merge conflict in (.+)$", re.MULTILINE)


class ConflittoUnione(RuntimeError):
    """L'unione del ramo sulla base ha conflitti."""

    def __init__(self, uscita: str):
        self.file = sorted({*STADIO.findall(uscita), *CONFLITTO_IN.findall(uscita)})
        super().__init__(", ".join(f"Merge conflict in {nome}" for nome in self.file) or "conflitto di unione")


@dataclass(frozen=True)
class Esito:
    stato: str
    motivo: str
    pr: int = 0
    analizzato: bool = False  # Sonar ha l'analisi proprio di questo commit


def attivi(cartella: Path = CASA) -> bool:
    """La variabile, se c'è, vince sul file."""
    scelta = os.environ.get(VARIABILE)
    if scelta is None:
        try:
            scelta = (Path(cartella) / "runs" / INTERRUTTORE).read_text(encoding="utf-8")
        except OSError:
            return False
    return scelta.strip() == "1"


def da_usare(repo: str | None) -> bool:
    """Solo il repo della casa va nella copia pubblica: gli altri progetti non escono mai."""
    return (repo or "").lower() == REPO_PRIVATO and attivi()


def ramo_copia(ramo: str) -> str:
    """ai-house/<nome> → casa/<nome>; ai/<nome> (sessione di Claude) → casa/claude-<nome>; altro: rifiutato."""
    if trovato := RAMO_CASA.fullmatch(ramo):
        return f"casa/{trovato[1]}"
    if trovato := RAMO_SESSIONE.fullmatch(ramo):
        return f"casa/{SESSIONE_IN_COPIA}{trovato[1]}"
    raise ValueError(f"il ramo {ramo!r} non è un lavoro della casa né di una sessione: non lo copio nel repo pubblico")


class ErroreGit(RuntimeError):
    """git non è riuscito: il messaggio è tagliato per il registro, `testo` è l'errore intero (K37)."""

    def __init__(self, comando: str, testo: str):
        self.testo = testo
        super().__init__(f"git {comando} non riuscito: {testo.strip()[-300:]}")


def _git(args: list[str], esegui=subprocess.run) -> str:
    r = esegui(["git", "-C", str(CASA), *args], capture_output=True, text=True, timeout=120, check=False)
    if r.returncode != 0:
        if args[0] == "merge-tree" and "CONFLICT" in r.stdout + r.stderr:
            raise ConflittoUnione(r.stdout + r.stderr)  # uscita intera: i nomi dei file non vanno tagliati
        raise ErroreGit(args[0], r.stderr or r.stdout)
    return r.stdout.strip()


BASI_APPROVATE = ("sviluppo", "main")  # solo da qui si legge l'elenco dei file pubblici: mai da un altro lavoro
_PROVATI: dict[str, str] = {}  # ramo → sha scaricato da `albero`: è quello che la copia prova davvero
CAMBIA_ELENCO = "questo lavoro cambia l'elenco dei file pubblici: uso quello approvato"


def _elenco_di(un_albero: str, esegui) -> str | None:
    """Id dell'elenco dei file pubblici dentro `un_albero`; None se l'elenco lì non c'è."""
    try:
        return _git(["rev-parse", f"{un_albero}:{promuovi.MANIFESTO}"], esegui)
    except RuntimeError:
        return None


ATTESA_LUCCHETTO = 2  # secondi prima di riprovare un fetch trovato «bloccato» da un altro controllo


def _aspetta(secondi: float) -> None:
    """L'attesa prima del secondo tentativo: nelle prove si sostituisce."""
    time.sleep(secondi)


def _bloccato(errore: str) -> bool:
    """Vero se git ha trovato il riferimento occupato da un altro fetch partito nello stesso istante (K33)."""
    return "cannot lock ref" in errore or ("Unable to create" in errore and ".lock" in errore)


def _scarica(ramo: str, esegui) -> str:
    """Scarica `ramo` nel suo riferimento (refs/remotes/origin/<ramo>) e ne dà lo sha.

    Mai FETCH_HEAD: è un appunto unico per tutta la cartella, e due controlli lanciati insieme se lo scambierebbero;
    con --no-write-fetch-head nessuno lo scrive più. Se un altro controllo tiene occupato il riferimento, si
    riprova una volta dopo due secondi (K33); un secondo errore, o un errore diverso, vale come prima."""
    riferimento = f"refs/remotes/origin/{ramo}"
    comando = ["fetch", "--quiet", "--no-write-fetch-head", "origin", f"+refs/heads/{ramo}:{riferimento}"]
    try:
        _git(comando, esegui)
    except RuntimeError as errore:
        if not _bloccato(getattr(errore, "testo", str(errore))):  # K37: il testo intero, non quello tagliato
            raise
        _aspetta(ATTESA_LUCCHETTO)
        _git(comando, esegui)
    return _git(["rev-parse", riferimento], esegui)


def albero(base: str, ramo: str | None = None, esegui=subprocess.run) -> str:
    """Albero di produzione di origin/base, o dell'unione di `ramo` su origin/base (quello che si unirebbe).

    Con un ramo l'elenco dei file pubblici si legge sempre da origin/base, già approvata: un lavoro non può
    allargarlo da solo. Se ci prova, lo dice sull'uscita degli errori."""
    if base not in BASI_APPROVATE:  # un altro ramo non è approvato: l'elenco tornerebbe a deciderlo un lavoro
        raise ValueError(f"la base {base!r} non è un ramo approvato ({' o '.join(BASI_APPROVATE)})")
    approvato = intero = _scarica(base, esegui)  # sha fisso: base e elenco restano gli stessi per tutto il controllo
    if not ramo:
        with contextlib.chdir(CASA):
            return promuovi.albero_filtrato(intero)
    ramo_copia(ramo)  # solo rami della casa o delle sessioni, e nessun nome che sembri un'opzione
    testa = _scarica(ramo, esegui)
    _PROVATI[ramo] = testa  # il foglietto del verde userà proprio questo numero (_scrivi_prova)
    intero = _git(["merge-tree", "--write-tree", intero, testa], esegui).splitlines()[0]
    if _elenco_di(intero, esegui) != _elenco_di(approvato, esegui):
        print(CAMBIA_ELENCO, file=sys.stderr, flush=True)
    with contextlib.chdir(CASA):
        return promuovi.albero_filtrato(intero, manifesto_da=approvato)


COPERTURA_NUOVA_MINIMA = 90.0  # K15: sotto questa copertura del codice nuovo la richiesta è rossa


def problemi_sonar(token: str, numero: int) -> str | None:
    """K15: None solo se la richiesta della copia non porta niente di nuovo su Sonar; altrimenti il motivo del rosso.

    Usa la stessa funzione della porta di main (`sonar_copertura.nuovi_problemi`): una segnalazione basta. In più la
    copertura del codice nuovo sotto COPERTURA_NUOVA_MINIMA, quando Sonar la dà. Se Sonar non risponde solleva
    CoperturaNonLetta: «non letto», mai «zero segnalazioni»."""
    with sonar_copertura.su_progetto(PROGETTO):
        motivi = [sonar_copertura.nuovi_problemi(token, str(numero), chi="la richiesta della copia")]
        nuova = sonar_copertura.copertura_nuova(token, str(numero))
    if nuova is not None and nuova < COPERTURA_NUOVA_MINIMA:
        motivi.append(f"la copertura del codice nuovo è {nuova:.1f}%, sotto il {COPERTURA_NUOVA_MINIMA:.0f}%: "
                      "aggiungi le prove che mancano")
    return "; ".join(m for m in motivi if m) or None


def pr_sonar(token: str, commit: str, numero: int | None = None, ramo: str = "") -> dict | None:
    """La PR della copia su Sonar (per numero o per ramo), solo se la sua analisi è proprio di `commit`."""
    elenco = sonar_copertura._chiedi(token, "project_pull_requests/list", project=PROGETTO)
    for pr in elenco.get("pullRequests", []):
        stessa = str(pr.get("key")) == str(numero) if numero is not None else pr.get("branch") == ramo
        if stessa and pr.get("commit", {}).get("sha") == commit:
            return pr
    return None


def _token_sonar() -> str:
    """La chiave di Sonar. Su Oracle non c'è apposta (O22): vuota, perché il voto della copia si legge senza."""
    try:
        return sonar_copertura.carica_token()
    except sonar_copertura.CoperturaNonLetta:
        if giri_da_oracle.pronto():
            return ""
        raise


def gate_di(numero: int, commit: str) -> str | None:
    """«OK» se il Quality Gate della PR della copia è verde e la PR non porta problemi nuovi su Sonar (K15);
    None se Sonar non ha ancora l'analisi di `commit`; altrimenti lo stato del Gate o il motivo del rosso."""
    token = _token_sonar()
    pr = pr_sonar(token, commit, numero=numero)
    if pr is None:
        return None
    voto = pr.get("status", {}).get("qualityGateStatus")
    if voto != "OK":
        return voto
    return problemi_sonar(token, numero) or "OK"


def problemi_del_ramo(ramo_della_copia: str, commit: str) -> str | None:
    """Per `verde_per_unire`: i problemi nuovi su Sonar della richiesta della copia di quel ramo, analizzata su
    `commit`. Se Sonar non ha quell'analisi solleva CoperturaNonLetta: non letto non vuol dire zero."""
    token = _token_sonar()
    pr = pr_sonar(token, commit, ramo=ramo_della_copia) if commit else None
    if pr is None:
        raise sonar_copertura.CoperturaNonLetta(
            f"Sonar non ha ancora l'analisi del commit {commit[:12] or '?'} sul ramo {ramo_della_copia}: non letto")
    return problemi_sonar(token, int(pr["key"]))


def titolo_pr_privata(testa: str, esegui=subprocess.run) -> str:
    """Titolo in italiano della PR del lavoro sul repo privato, senza «nome ordine · sessione … · » davanti."""
    try:
        r = esegui(["gh", "pr", "list", "-R", REPO_PRIVATO, "--head", testa, "--state", "all", "-L", "1",
                    "--json", "title", "--jq", ".[0].title"], capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip().split(" · ")[-1].strip() if r.returncode == 0 else ""


def oggetto_di(testa: str, base: str = "", esegui=subprocess.run) -> str:
    """Cosa fa il lavoro: titolo della sua PR, se c'è; altrimenti oggetto dell'ultimo commit non già in `base`."""
    titolo = titolo_pr_privata(testa, esegui)
    if titolo:
        return titolo
    if giri_da_oracle.pronto():  # da lì il titolo vero non si legge: potrebbe essere un lavoro riservato, resta generico
        return ""
    try:
        intervallo = f"origin/{base}..origin/{testa}" if base else f"origin/{testa}"
        return _git(["log", "-1", "--no-merges", "--format=%s", intervallo], esegui).strip()
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
        return ""


def guide_mancanti(ramo: str, base: str, esegui=subprocess.run) -> list[str]:
    """S24: le guide che `ramo` (già scaricato da `albero`) non aggiorna pur cambiando il codice. Si guardano tutti i file
    del progetto privato: nella copia le pagine tecniche non arrivano. Se git non risponde solleva RuntimeError."""
    testa = _PROVATI.get(ramo) or f"origin/{ramo}"
    uscita = _git(["diff", "--name-only", "--no-renames", "-z", f"origin/{base}...{testa}"], esegui)
    return doc_obbligatoria.guide_mancanti(nome for nome in uscita.split("\0") if nome)


def esame(un_albero: str, ramo: str, esegui=subprocess.run, gate=gate_di, titolo: str = "", guide: str = "") -> Esito:
    """Un controllo solo, senza aspettare: manda l'albero (se è nuovo) e legge CI e Sonar della copia.

    `guide` è il segno delle guide mancanti (doc_obbligatoria.SEGNI), solo per i lavori: fa parte di ciò che si manda."""
    if not copia.ALBERO.fullmatch(un_albero) or not RAMO_COPIA.fullmatch(ramo):
        return Esito(FERMO, "albero o ramo da copiare non valido")
    portiere = [str(copia.SCRIPT)] if copia.SCRIPT.is_file() else giri_da_oracle.comando() if giri_da_oracle.pronto() else None
    if portiere is None:
        return Esito(FERMO, f"manca lo script della copia pubblica ({copia.SCRIPT})")
    try:
        scelte = [parola for nome, valore in (("--titolo", titolo), ("--guide", guide)) if valore for parola in (nome, valore)]
        comando = [*portiere, "--candidata", un_albero, "--ramo", ramo, *scelte]
        if esegui is subprocess.run:  # il vero invio passa dal blocco «un solo push per ramo»; le prove con un finto no
            r = push_unico.proteggi(esegui, comando, f"{un_albero} {guide}".strip(), ramo)
        else:
            r = esegui(comando, capture_output=True, text=True, timeout=copia.TEMPO_SCRIPT, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        return Esito(FERMO, f"lo script della copia pubblica non ha risposto ({type(errore).__name__})")
    commit, pr = copia.CANDIDATA.search(r.stdout), PR_COPIA.search(r.stdout)
    righe = (r.stdout.strip() or r.stderr.strip()).splitlines()
    dettaglio = righe[-1] if righe else "nessuna spiegazione"
    if r.returncode == copia.IN_ATTESA:
        return Esito(ATTESA, dettaglio, int(pr[1]) if pr else 0)
    if r.returncode not in (copia.VERDE, 1) or not commit or not pr:
        return Esito(FERMO, dettaglio)
    numero = int(pr[1])
    try:
        voto = gate(numero, commit[1])
    except sonar_copertura.CoperturaNonLetta as errore:
        return Esito(FERMO, str(errore), numero)
    if r.returncode != copia.VERDE:
        return Esito(ROSSO, dettaglio, numero, voto is not None)
    if voto is None:
        return Esito(ATTESA, "CI verde, ma Sonar non ha ancora l'analisi di questo commit", numero)
    if voto != "OK":  # uno stato del Gate (ERROR, WARN…) è una parola sola; un motivo di K15 è una frase
        motivo = voto if " " in str(voto) else f"il Quality Gate di Sonar sulla copia è {voto}"
        return Esito(ROSSO, motivo, numero, True)
    return Esito(VERDE, dettaglio, numero, True)


def aspetta(un_albero: str, ramo: str, attesa: float = SECONDI_ATTESA, controlla=esame,
            dormi=time.sleep, orologio=time.monotonic, titolo: str = "", guide: str = "") -> Esito:
    fine = orologio() + attesa
    scelte = {nome: valore for nome, valore in (("titolo", titolo), ("guide", guide)) if valore}
    while True:
        esito = controlla(un_albero, ramo, **scelte)
        if esito.stato != ATTESA or orologio() >= fine:
            return esito
        print(f"controlli sulla copia pubblica in corso: {esito.motivo}", file=sys.stderr, flush=True)
        dormi(PASSO)


def per_ramo(ramo: str, base: str, attesa: float = SECONDI_ATTESA) -> Esito:
    """Esito per un ramo della casa (o di una sessione di Claude) unito sulla sua base.

    Se mancano le guide (S24) il lavoro si manda lo stesso, così il rosso si vede anche sulla copia, ma non si aspetta:
    la risposta è già rossa."""
    try:
        un_albero = albero(base, ramo)
        mancanti = guide_mancanti(ramo, base)
        esito = aspetta(un_albero, ramo_copia(ramo), 0 if mancanti else attesa,
                        titolo=titoli_pubblici.per_lavoro(oggetto_di(ramo, base)), guide=doc_obbligatoria.segno(mancanti))
        return Esito(ROSSO, doc_obbligatoria.frase(mancanti), esito.pr) if mancanti else esito
    except ConflittoUnione as errore:
        return Esito(CONFLITTO, f"Il ramo è in conflitto con {base}: {errore}.")
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as errore:
        return Esito(FERMO, str(errore))


def per_base(base: str, attesa: float = 0) -> Esito:
    """Esito per il ramo base com'è adesso (sul ramo sviluppo della copia, lo stesso della promozione)."""
    try:
        return aspetta(albero(base), "sviluppo", attesa,
                       titolo=titoli_pubblici.per_promozione())
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as errore:
        return Esito(FERMO, str(errore))


def chiudi(ramo: str, esegui=subprocess.run) -> bool:
    """Chiude la PR della copia per un ramo della casa o di sessione e cancella il ramo casa/* (mai altri rami)."""
    nome = ramo_copia(ramo)
    r = esegui(["gh", "pr", "close", nome, "-R", REPO_COPIA, "--delete-branch"],
               capture_output=True, text=True, timeout=60, check=False)
    return r.returncode == 0


ETA_MINIMA = 3600  # secondi: una PR della copia più giovane può servire a una pubblicazione in corso


def _abbastanza_vecchia(pr: dict, adesso: float, minima: int) -> bool:
    """Senza data leggibile la PR conta come giovane: nel dubbio resta aperta."""
    try:
        aperta = calendar.timegm(time.strptime(str(pr.get("createdAt", "")), "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return False
    return adesso - aperta >= minima


def pulisci(esegui=subprocess.run, adesso: float | None = None, eta_minima: int = ETA_MINIMA) -> list[str]:
    """Chiude le PR casa/* della copia il cui ramo nel privato non esiste più (e aperte da almeno un'ora).

    casa/<nome> viene da ai-house/<nome>; casa/claude-<nome> viene da ai/<nome> (sessione di Claude): resta aperta
    finché c'è ancora ai/<nome> (o un ai-house/claude-<nome>, che nella copia ha lo stesso nome).
    """
    adesso = time.time() if adesso is None else adesso
    r = esegui(["gh", "pr", "list", "-R", REPO_COPIA, "--state", "open", "--limit", "100", "--json", "headRefName,createdAt"],
               capture_output=True, text=True, timeout=60, check=False)
    if r.returncode != 0:
        return []
    vivi = _git(["ls-remote", "--heads", "origin", "ai-house/*", "ai/*"], esegui)
    presenti = {riga.split("refs/heads/", 1)[1] for riga in vivi.splitlines() if "refs/heads/" in riga}
    if not presenti:  # elenco vuoto: più probabile un errore di rete che «nessun lavoro»
        return []
    chiuse = []
    for pr in json.loads(r.stdout or "[]"):
        nome = pr.get("headRefName", "")
        if not nome.startswith("casa/") or not _abbastanza_vecchia(pr, adesso, eta_minima):
            continue
        resto = nome.removeprefix("casa/")
        privati = ["ai-house/" + resto]
        sessione = "ai/" + resto.removeprefix(SESSIONE_IN_COPIA)
        if resto.startswith(SESSIONE_IN_COPIA) and RAMO_SESSIONE.fullmatch(sessione):
            privati.append(sessione)
        privato = privati[-1]
        valido = RAMO_CASA.fullmatch(privato) or RAMO_SESSIONE.fullmatch(privato)
        if presenti.isdisjoint(privati) and valido and chiudi(privato, esegui):
            chiuse.append(nome)
    return chiuse


def _correggi_copertura(esito: Esito, ramo: str, base: str = "") -> None:
    """Rosso per righe nuove senza prove: la casa si mette in fila da sola l'ordine di test (stdout resta pulito)."""
    if giri_da_oracle.pronto():  # O22: la fila degli ordini è del Mac, su Oracle c'è solo una copia che dorme
        return
    from tools import copertura_pubblico_auto  # qui dentro: evita cicli di import

    if base:  # singolo lavoro: contano solo i file che il ramo cambia rispetto alla base
        nome = copertura_pubblico_auto.dopo_esame_lavoro(
            esito, ramo, lambda: _git(["diff", "--name-only", f"origin/{base}...origin/{ramo}"]).splitlines())
    else:
        nome = copertura_pubblico_auto.dopo_esame(esito, ramo)
    if nome:
        print(f"copertura troppo bassa: messo in fila l'ordine {nome}", file=sys.stderr)


def _scrivi_prova(ramo: str) -> None:
    """Il verde è letto: lo ricorda, con lo sha del ramo, per `land` e per l'hook (tools/verde_pubblico_prova.py).

    Lo sha è quello scaricato e provato da `albero`; se non c'è, niente prova (mai il ramo locale con lo stesso nome)."""
    from tools import verde_pubblico_prova
    try:
        sha = _PROVATI.get(ramo, "").strip()
        trovato = RAMO_CASA.fullmatch(ramo) or RAMO_SESSIONE.fullmatch(ramo)  # ai/<tema>: la prova è <tema>.ok
        if sha and trovato:
            verde_pubblico_prova.scrivi(CASA, trovato[1], sha)
    except (OSError, RuntimeError, ValueError, TypeError, subprocess.SubprocessError):
        pass


def main(argv: list[str]) -> int:
    azione, resto = (argv[1] if len(argv) > 1 else ""), argv[2:]
    if azione == "attivi":
        return 0 if attivi() else 1
    if azione == "pr" and len(resto) == 2:
        esito = per_ramo(resto[0], resto[1])
        if esito.stato == VERDE:
            _scrivi_prova(resto[0])
        print({VERDE: "True", ROSSO: "False"}.get(esito.stato, "Attesa"))
        print(f"copia pubblica, PR {esito.pr or '?'}: {esito.stato} - {esito.motivo}", file=sys.stderr)
        _correggi_copertura(esito, resto[0], resto[1])
        return 0
    if azione == "base" and resto:
        esito = per_base(resto[0], SECONDI_ATTESA if "--aspetta" in resto else 0)
        print({VERDE: "success", ROSSO: "failure"}.get(esito.stato, ""))
        print(f"copia pubblica, {resto[0]}: {esito.stato} - {esito.motivo}", file=sys.stderr)
        _correggi_copertura(esito, "sviluppo")
        return 0
    if azione == "chiudi" and len(resto) == 1:
        try:
            return 0 if chiudi(resto[0]) else 1
        except ValueError as errore:
            print(errore, file=sys.stderr)
            return 1
    if azione == "pulisci":
        try:
            print("PR chiuse nella copia:", ", ".join(pulisci()) or "nessuna")
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as errore:
            print(f"pulizia della copia non riuscita: {errore}", file=sys.stderr)
            return 1
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
