"""La porta delle issue: un lavoro si dà alla casa con una issue di GitHub, anche dal telefono (ordine O13).

    python -m tools.porta_issue            un giro: legge le issue, mette in fila gli ordini, aggiorna le etichette
    python -m tools.porta_issue prepara    crea su GitHub le etichette che mancano (una volta sola)

Il giro va lanciato ogni pochi minuti (cron, uguale su Mac e Linux). Non chiama modelli e non lancia lavori: scrive
l'ordine nella cartella degli ordini e una riga in `fila-issue.txt`, una fila a parte. Così la casa può lavorare solo
quello che nasce da una issue. Da lì in poi l'ordine fa la strada di tutti gli altri.

Chi può aprire la porta: solo il proprietario del progetto. Deve aver scritto lui la issue, messo lui l'etichetta
«per la casa» e fatto lui l'ultima modifica al testo. Il resto si ignora e si scrive in `runs/porta-issue.log`.
Il testo della issue è un DATO: passa dagli stessi controlli degli ordini dell'ufficio. I commenti non si leggono come
ordini, e in quelli della porta ci sono solo frasi fisse: mai pezzi della issue o del registro della casa.
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass, field
from datetime import datetime
from functools import partial
from pathlib import Path
from urllib.parse import quote

from tools import freno_non_approvate, load_guard, percorso_gh
from tools.controlli_pubblici import REPO_PRIVATO
from tools.fila_prossimo import TENTATIVI
from tools.hooks import nomi_ordine, ordine_valido, testi_italiano
from tools.ordine_da_eseguire import da_eseguire
from tools.percorsi_ordini import NOME_VECCHIO, cartella_ordini
from tools.pubblico_scanner import SEGRETI
from tools.semaforo_richiesta import Fermo, _api

RUNS = Path(__file__).resolve().parents[1] / "runs"
FILA, STATO_FILA = "fila-issue.txt", "fila-stato.txt"
REGISTRO, DIARIO, LUCCHETTO = "porta-issue.json", "porta-issue.log", "porta-issue.lock"
# L'interruttore di emergenza (lo completa l'ordine O15): se il file c'è, la casa è accesa solo se dice «acceso».
INTERRUTTORE = "ferma-tutto.txt"
TETTO = 3  # issue in fila o in lavorazione nello stesso momento

PER_LA_CASA, PER_CLAUDE = "per la casa", "per Claude"
PRONTA, IN_LAVORAZIONE, RICHIESTA_PRONTA = "pronta", "in lavorazione", "richiesta pronta"
NON_VALIDA, FERMA = "non valida", "ferma"
UNITA = "unita"  # non è un'etichetta: la issue si chiude
STATI = (PRONTA, IN_LAVORAZIONE, RICHIESTA_PRONTA, NON_VALIDA, FERMA)
COLORI = {PER_LA_CASA: "1d76db", PER_CLAUDE: "8250df", PRONTA: "c2e0c6", IN_LAVORAZIONE: "fbca04",
          RICHIESTA_PRONTA: "0e8a16", NON_VALIDA: "d93f0b", FERMA: "b60205"}
FRASI = {
    PRONTA: "Ho letto la issue: è un ordine valido. Aspetta il suo turno.",
    IN_LAVORAZIONE: "La casa ha cominciato questo lavoro.",
    RICHIESTA_PRONTA: "La richiesta è pronta: {motivo}. Guarda le prove e decidi tu.",
    NON_VALIDA: "Questo ordine non può partire. {motivo} Correggi il testo qui sopra: lo rileggo da sola.",
    FERMA: "Questo lavoro è fermo. {motivo}",
    UNITA: "La richiesta {motivo} è stata unita. Il lavoro è finito: chiudo la issue.",
}
CASA_SPENTA = "L'interruttore di emergenza della casa è spento. Riparte quando lo riaccendi."
FRENO = "È scattato il freno: troppi lavori della casa sono andati male. Riparte quando dai il via libera."
NON_RIUSCITO = "La casa ci ha provato e non ci è riuscita: serve uno sguardo. Per riprovare apri una issue nuova."
GIA_FATTO = "La casa dice che questo lavoro c'è già o non serve più."
SENZA_RICHIESTA = "La casa ha finito, ma non trovo la sua richiesta su GitHub."
RICHIESTA_CHIUSA = "La richiesta {} è stata chiusa senza unirla."
PARTITA_ALTROVE = "il lavoro è già partito e qui non ce n'è traccia (altro computer?): non lo faccio ripartire"
SEGNO, SEGNO_PARTITA = "<!-- porta-issue:", "<!-- porta-issue:partita:"  # nascosti nei commenti della porta

DOMANDA = """query($owner:String!,$name:String!,$labels:[String!]){repository(owner:$owner,name:$name){isPrivate
issues(first:100,states:OPEN,labels:$labels,orderBy:{field:CREATED_AT,direction:ASC}){nodes{number body lastEditedAt
author{login} editor{login} labels(first:100){nodes{name}}
timelineItems(last:100,itemTypes:[LABELED_EVENT]){nodes{... on LabeledEvent{actor{login} label{name}}}}}}}}"""

# «(sessione 'X')» dalla fila, «(ripreso fuori dalla fila, sessione 'X')» da tools/esito_ripreso.py
_SESSIONE = re.compile(r"\bsessione '([\w.-]+)'\)")
_DA_TOGLIERE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")


@dataclass
class Voce:
    """Quello che la porta ricorda di una issue. `detto`: commento ed etichetta di questo stato sono già su GitHub."""
    in_fila: bool = False
    stato: str = ""
    motivo: str = ""
    detto: bool = False


@dataclass
class Porta:
    runs: Path
    repo: str
    esegui: Callable
    adesso: datetime
    voci: dict[int, Voce] = field(default_factory=dict)
    rifiuti: dict[str, str] = field(default_factory=dict)

    def api(self, indirizzo: str, metodo: str = "GET", dati: dict | None = None):
        return _api(indirizzo, self.esegui, metodo, dati)

    def scrivi_nel_diario(self, frase: str) -> None:
        with (self.runs / DIARIO).open("a", encoding="utf-8") as diario:
            diario.write(f"{self.adesso:%Y-%m-%d %H:%M:%S} {frase}\n")

    def salva(self) -> None:
        dati = {"issue": {numero: asdict(voce) for numero, voce in self.voci.items()}, "rifiuti": self.rifiuti}
        _sostituisci(self.runs / REGISTRO, json.dumps(dati, ensure_ascii=False, indent=1))

    def leggi(self) -> None:
        """Un registro rovinato ferma il giro: senza sapere cosa è già partito si rischiano doppioni."""
        foglio = self.runs / REGISTRO
        if not foglio.exists():
            return
        try:
            dati = json.loads(foglio.read_text(encoding="utf-8"))
            self.voci = {int(numero): Voce(**voce) for numero, voce in dati["issue"].items()}
            self.rifiuti = dict(dati["rifiuti"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as errore:
            raise Fermo(f"registro {REGISTRO} illeggibile: non faccio partire niente") from errore


def _sostituisci(file: Path, testo: str) -> None:
    """Scrive tutto o niente: se il giro cade a metà resta il file di prima."""
    provvisorio = file.with_name(file.name + ".tmp")
    provvisorio.write_text(testo, encoding="utf-8")
    provvisorio.replace(file)


def _righe(file: Path) -> list[str]:
    return file.read_text(encoding="utf-8", errors="replace").splitlines() if file.is_file() else []


def nome_ordine(numero: int) -> str:
    return f"issue-{numero}"


def blocco(runs: Path, adesso: datetime) -> str:
    """Perché adesso non può partire niente; vuoto se la casa può lavorare. Un file che non si legge vale «spento»."""
    interruttore = runs / INTERRUTTORE
    try:
        if interruttore.read_text(encoding="utf-8").strip().lower() != "acceso":
            return CASA_SPENTA
    except FileNotFoundError:
        pass  # mai usato: la casa è accesa
    except (OSError, ValueError):
        return CASA_SPENTA
    via_libera = freno_non_approvate.leggi_via_libera("\n".join(_righe(runs / freno_non_approvate.VIA_LIBERA)), adesso)
    return FRENO if freno_non_approvate.scattato(_righe(cartella_ordini(runs) / STATO_FILA), via_libera) else ""


# --- leggere le issue -------------------------------------------------------------------------------------------------

def _chi(attore: dict | None) -> str:
    return (attore or {}).get("login", "").lower()


def rifiuto(issue: dict, proprietario: str) -> str:
    """Perché questa issue non può aprire la porta; vuoto se è tutta del proprietario."""
    if _chi(issue["author"]) != proprietario:
        return "non l'ha scritta il proprietario"
    if issue["lastEditedAt"] and _chi(issue["editor"]) != proprietario:
        return "l'ultima modifica al testo non è del proprietario"
    messe = [e for e in issue["timelineItems"]["nodes"] if e["label"]["name"].lower() == PER_LA_CASA]
    if not messe or _chi(messe[-1]["actor"]) != proprietario:
        return f"l'etichetta «{PER_LA_CASA}» non l'ha messa il proprietario"
    return ""


def testo_ordine(corpo: str) -> str:
    """Il testo com'è, con gli a capo semplici e senza caratteri invisibili di controllo."""
    return _DA_TOGLIERE.sub("", (corpo or "").replace("\r\n", "\n").replace("\r", "\n")).strip() + "\n"


def non_valida(numero: int, issue: dict) -> str:
    """Il motivo per cui il testo non è un ordine, con gli stessi controlli dell'ufficio; vuoto se va bene."""
    if any(e["name"].lower() == PER_CLAUDE.lower() for e in issue["labels"]["nodes"]):
        return f"Ci sono tutte e due le etichette, «{PER_LA_CASA}» e «{PER_CLAUDE}»: lasciane una sola."
    testo = testo_ordine(issue["body"])
    if any(re.search(regola, testo) for _categoria, regola in SEGRETI):
        return "Nel testo c'è qualcosa che sembra una chiave o una password: toglila, e cambiala se è vera."
    # I controlli guardano solo gli ordini in quella cartella: si passa quel nome anche quando la casa userà il nuovo.
    percorso = f"runs/{NOME_VECCHIO}/{nome_ordine(numero)}.txt"
    for controllo in (ordine_valido, nomi_ordine, testi_italiano):
        esito = controllo.decidi(percorso, testo)
        if esito and esito[0] == "blocca":
            return esito[1].split(": «")[0].rstrip(".") + "."  # dopo ci sono nomi presi dalla issue: non si ripetono
    return ""


def leggi_issue(porta: Porta) -> list[dict]:
    """Le issue aperte con l'etichetta «per la casa», solo dal progetto privato della casa."""
    proprietario, _barra, nome = porta.repo.partition("/")
    risposta = porta.api("graphql", "POST", {"query": DOMANDA, "variables": {
        "owner": proprietario, "name": nome, "labels": [PER_LA_CASA]}})
    progetto = risposta["data"]["repository"]
    if not progetto or progetto["isPrivate"] is not True:
        raise Fermo(f"{porta.repo} non è un progetto privato: da lì non si prendono lavori")
    return progetto["issues"]["nodes"]


# --- mettere in fila --------------------------------------------------------------------------------------------------

def gia_partita(runs: Path, numero: int) -> bool:
    """Vero se l'ordine è già nella fila o nel suo registro, anche se la porta non se lo ricorda."""
    cartella, nome = cartella_ordini(runs), nome_ordine(numero)
    return f"{nome}.txt" in [r.strip() for r in _righe(cartella / FILA)] or any(
        r.startswith(f"{nome}:") for r in _righe(cartella / STATO_FILA))


def metti_in_fila(runs: Path, numero: int, testo: str) -> None:
    """Prima l'ordine, poi la riga: se il giro cade in mezzo, il prossimo riscrive l'ordine e aggiunge la riga."""
    cartella = cartella_ordini(runs)
    cartella.mkdir(parents=True, exist_ok=True)
    _sostituisci(cartella / f"{nome_ordine(numero)}.txt", testo)
    _sostituisci(cartella / FILA, "\n".join([*_righe(cartella / FILA), f"{nome_ordine(numero)}.txt"]) + "\n")


# --- a che punto è un lavoro ------------------------------------------------------------------------------------------

def _richiesta(porta: Porta, sessione: str) -> tuple[str, str]:
    """Stato e motivo dalla richiesta nata dalla sessione della casa."""
    ramo = quote(f"{porta.repo.partition('/')[0]}:ai-house/{sessione}", safe="")
    richieste = porta.api(f"repos/{porta.repo}/pulls?state=all&per_page=100&head={ramo}")
    if not richieste:
        return FERMA, SENZA_RICHIESTA
    for pr in richieste:
        if pr["merged_at"]:
            return UNITA, f"#{pr['number']}"
    for pr in richieste:
        if pr["state"] == "open":
            return RICHIESTA_PRONTA, f"#{pr['number']}"
    return FERMA, RICHIESTA_CHIUSA.format(f"#{richieste[0]['number']}")


def a_che_punto(porta: Porta, numero: int, fermo: str) -> tuple[str, str]:
    """Stato e motivo di un ordine già in fila, letti dal registro della fila."""
    nome = nome_ordine(numero)
    righe = _righe(cartella_ordini(porta.runs) / STATO_FILA)
    ultima = next((r for r in reversed(righe) if r.startswith(f"{nome}:")), "")
    if ultima.startswith(f"{nome}: avviato"):
        return IN_LAVORAZIONE, ""
    if "✅" in ultima:
        sessione = _SESSIONE.search(ultima)
        return _richiesta(porta, sessione.group(1)) if sessione else (FERMA, GIA_FATTO)
    if not da_eseguire(nome, righe, TENTATIVI, porta.adesso):
        return FERMA, NON_RIUSCITO
    return (FERMA, fermo) if fermo else (PRONTA, "")


# --- dirlo su GitHub --------------------------------------------------------------------------------------------------

def _commenti(porta: Porta, numero: int) -> Iterator[str]:
    pagina = 1
    while True:
        letti = porta.api(f"repos/{porta.repo}/issues/{numero}/comments?per_page=100&page={pagina}")
        yield from (c["body"] or "" for c in letti)
        if len(letti) < 100:
            return
        pagina += 1


def partita_altrove(porta: Porta, issue: dict) -> bool:
    """Vero se GitHub dice che la casa ci ha già lavorato: serve quando questo computer non ne sa niente."""
    if {e["name"].lower() for e in issue["labels"]["nodes"]} & {IN_LAVORAZIONE, RICHIESTA_PRONTA}:
        return True
    return any(SEGNO_PARTITA in testo for testo in _commenti(porta, issue["number"]))


def _commenta(porta: Porta, numero: int, stato: str, motivo: str) -> None:
    """Un commento solo per frase: il segno nascosto dice se c'è già, anche se il giro prima è caduto a metà.

    Il segno dice anche se il lavoro è partito, così un altro computer non lo fa ripartire."""
    frase = FRASI[stato].format(motivo=motivo)
    aspetta = stato in (PRONTA, NON_VALIDA) or motivo in (CASA_SPENTA, FRENO)
    segno = f"{SEGNO if aspetta else SEGNO_PARTITA}{hashlib.sha256(frase.encode()).hexdigest()[:16]} -->"
    if not any(segno in testo for testo in _commenti(porta, numero)):
        porta.api(f"repos/{porta.repo}/issues/{numero}/comments", "POST", {"body": f"{frase}\n\n{segno}"})


def _etichetta(porta: Porta, numero: int, stato: str) -> None:
    """Lascia una sola etichetta di stato. Le altre etichette della issue non si toccano."""
    indirizzo = f"repos/{porta.repo}/issues/{numero}/labels"
    ora = [e["name"].lower() for e in porta.api(f"{indirizzo}?per_page=100")]
    if stato not in ora:
        porta.api(indirizzo, "POST", {"labels": [stato]})
    for vecchia in ora:
        if vecchia in STATI and vecchia != stato:
            porta.api(f"{indirizzo}/{quote(vecchia, safe='')}", "DELETE")


def _cita(porta: Porta, numero: int, richiesta: str) -> None:
    """Scrive nella richiesta da quale issue nasce."""
    indirizzo = f"repos/{porta.repo}/pulls/{richiesta.lstrip('#')}"
    corpo = porta.api(indirizzo)["body"] or ""
    if not re.search(rf"Closes #{numero}\b", corpo):
        porta.api(indirizzo, "PATCH", {"body": f"{corpo}\n\nNasce dalla issue: Closes #{numero}".strip()})


def passa(porta: Porta, numero: int, stato: str, motivo: str) -> None:
    """Porta la issue in questo stato e lo dice una volta sola. Se cade a metà, il prossimo giro finisce il lavoro."""
    voce = porta.voci.setdefault(numero, Voce())
    if voce.detto and (voce.stato, voce.motivo) == (stato, motivo):
        return
    voce.stato, voce.motivo, voce.detto = stato, motivo, False
    porta.salva()
    if stato in (RICHIESTA_PRONTA, UNITA):
        _cita(porta, numero, motivo)
    _commenta(porta, numero, stato, motivo)
    _etichetta(porta, numero, RICHIESTA_PRONTA if stato == UNITA else stato)
    if stato == UNITA:
        porta.api(f"repos/{porta.repo}/issues/{numero}", "PATCH", {"state": "closed"})
    voce.detto = True
    porta.salva()
    porta.scrivi_nel_diario(f"issue #{numero}: {stato}. {motivo}".rstrip())


# --- il giro ----------------------------------------------------------------------------------------------------------

def _c_e_posto(porta: Porta) -> bool:
    vive = sum(v.in_fila and v.stato in ("", PRONTA, IN_LAVORAZIONE) for v in porta.voci.values())
    return vive < TETTO and not load_guard.busy_reason()


def _segui(porta: Porta, numero: int, fermo: str) -> None:
    passa(porta, numero, *a_che_punto(porta, numero, fermo))


def _ignora(porta: Porta, numero: int, perche: str) -> None:
    """Scrive nel diario perché la issue non parte, una volta sola."""
    if porta.rifiuti.get(str(numero)) != perche:
        porta.scrivi_nel_diario(f"issue #{numero} ignorata: {perche}")
        porta.rifiuti[str(numero)] = perche
        porta.salva()


def _accogli(porta: Porta, issue: dict, fermo: str) -> None:
    """Una issue con l'etichetta che non è ancora in fila: la rifiuta, la spiega o la mette in fila."""
    numero = issue["number"]
    perche = rifiuto(issue, porta.repo.partition("/")[0].lower())
    if perche:
        _ignora(porta, numero, perche)
        return
    if gia_partita(porta.runs, numero):
        porta.voci[numero] = Voce(in_fila=True)
        _segui(porta, numero, fermo)
        return
    if numero not in porta.voci and partita_altrove(porta, issue):
        _ignora(porta, numero, PARTITA_ALTROVE)
        return
    motivo = non_valida(numero, issue)
    if motivo:
        passa(porta, numero, NON_VALIDA, motivo)
    elif fermo:
        passa(porta, numero, FERMA, fermo)
    else:
        if _c_e_posto(porta):
            metti_in_fila(porta.runs, numero, testo_ordine(issue["body"]))
            porta.voci.setdefault(numero, Voce()).in_fila = True
            porta.salva()
        passa(porta, numero, PRONTA, "")


def giro(porta: Porta) -> list[str]:
    """Un giro intero. Un errore su una issue non ferma le altre: ritorna gli errori, da riprovare al giro dopo."""
    if porta.repo != REPO_PRIVATO:
        raise Fermo(f"{porta.repo} non è il progetto della casa: da lì non si prendono lavori")
    porta.leggi()
    fermo, errori = blocco(porta.runs, porta.adesso), []

    def prova(numero: int, lavoro: Callable[[], None]) -> None:
        try:
            lavoro()
        except (Fermo, OSError, ValueError, KeyError, TypeError) as errore:
            errori.append(f"issue #{numero}: {errore}")

    in_fila = [n for n, v in sorted(porta.voci.items()) if v.in_fila]
    for numero in in_fila:
        voce = porta.voci[numero]
        if voce.stato == UNITA and voce.detto:
            continue
        prova(numero, partial(_segui, porta, numero, fermo))
    for issue in leggi_issue(porta):
        if issue["number"] not in in_fila:
            prova(issue["number"], partial(_accogli, porta, issue, fermo))
    return errori


def prepara(porta: Porta) -> list[str]:
    """Crea le etichette che mancano, così dal telefono si scelgono dall'elenco."""
    indirizzo = f"repos/{porta.repo}/labels"
    ci_sono = {e["name"].lower() for e in porta.api(f"{indirizzo}?per_page=100")}
    for nome, colore in COLORI.items():
        if nome.lower() not in ci_sono:
            porta.api(indirizzo, "POST", {"name": nome, "color": colore})
    return []


def main(argv: list[str], esegui: Callable = subprocess.run, runs: Path = RUNS) -> int:
    if argv not in ([], ["prepara"]):
        print("Uso: python -m tools.porta_issue [prepara]", file=sys.stderr)
        return 2
    ambiente = {**os.environ, "PATH": percorso_gh.completa(os.environ.get("PATH", ""))}
    porta = Porta(runs, REPO_PRIVATO, partial(esegui, env=ambiente), datetime.now())
    runs.mkdir(parents=True, exist_ok=True)
    with (runs / LUCCHETTO).open("a", encoding="utf-8") as lucchetto:
        try:
            fcntl.flock(lucchetto, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("C'è già un giro in corso: questo non serve.")
            return 0
        try:
            errori = prepara(porta) if argv else giro(porta)
        except (Fermo, OSError, ValueError, KeyError, TypeError) as errore:
            errori = [f"giro non riuscito: {errore}"]
        for riga in errori:
            porta.scrivi_nel_diario(riga)
            print(riga, file=sys.stderr)
    return 1 if errori else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
