"""La macchina Oracle fa da sola la prova di unione delle richieste pronte e scrive l'esito. Non unisce mai (ordine O26).

    python -m tools.prova_da_sola                  # un giro intero; lo lancia ogni 10 minuti il servizio
    python -m tools.prova_da_sola --solo <numero>  # guarda una richiesta sola

Una richiesta è pronta se ha l'etichetta `pronta-<inizio del suo ultimo salvataggio>`: la mette il controllore o il thread
del file. Con un salvataggio nuovo quell'etichetta non vale più. Serve anche il giro pubblico verde. Poi:
1. lancia `prova_oracle.sh`, l'attrezzo di O21, così com'è: ha già la sua fila (`tools/load_guard.py`, una suite alla volta);
2. se sono pronte in più, le prova insieme, una sopra l'altra (`BASE_INSIEME`). Se insieme sono rosse, poi una per una;
3. se intanto `sviluppo` è cambiato lo dice e rifà la prova, ma una volta sola;
4. scrive sulla richiesta «prova di unione: exit 0, albero <sigla>», le ultime righe e il posto del registro.

Ogni salvataggio si prova una volta. Per rifarla: togliere l'etichetta, aspettare un giro, rimetterla.
Unisce il thread del file, che prima legge i file protetti. Qui non c'è nessun comando che manda codice a GitHub. All'attrezzo
passano solo le variabili di AMBIENTE: né `TEMPO_VISTO` né `LOAD_GUARD_OFF` né le chiavi del servizio ci possono arrivare.
Quello che ha fatto lo ricorda in `ai-software-house-prove-unione.json`, nella cartella dei registri.
"""
from __future__ import annotations

import fcntl
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tools import aiutante_richieste, esito_giro, ferma_tutto, giri_da_oracle, giri_da_soli, load_guard, riferimento_git, sistema, verde_per_unire, workspace
from tools.allinea_copia import leggi_json, scrivi_json
from tools.verde_per_unire import BASE, NonLetto

REGISTRO = "ai-software-house-prove-unione.json"
POSTO = "prove-unione"  # nella cartella dell'utente della macchina: gli attrezzi di O21, il deposito e i verdetti
AMBIENTE = ("HOME", "USER", "LOGNAME", "PATH", "LANG", "LC_ALL", "TZ")
INSIEME = 5  # richieste in una prova sola
TENTATIVI = 3  # prove partite e mai arrivate a un verdetto, prima di dirlo e basta
CAMBIATO, SCADUTA = 3, 124  # come esce l'attrezzo se il ramo si è mosso, e come esce la fila se il tempo è finito
RIGA = 300
_ETICHETTA = re.compile(r"pronta-([0-9a-f]{7,40})")
_A_TEMPO = re.compile(r"^\+.*(?:monotonic|perf_counter|process_time|time\.time)\(\)", re.MULTILINE)
_ULTIME = "\nultime righe della prova:"
_VERDETTO = re.compile(r"^VERDETTO: (VERDE|ROSSO)$", re.MULTILINE)
_PUNTA = re.compile(r"^punta del ramo provata: ([0-9a-f]{40})$", re.MULTILINE)
_SVILUPPO = re.compile(r"^sviluppo provato: ([0-9a-f]{40}) +albero: ([0-9a-f]{40})$", re.MULTILINE)
_ALBERO = re.compile(r"^albero unito provato: ([0-9a-f]{40})$", re.MULTILINE)
_USCITE = re.compile(r"^prova di unione: uscita (\d+) +tre fogli \(git vero\): uscita (\d+)", re.MULTILINE)
_REGISTRO = re.compile(r"^registro intero: (/[\w./-]+)$")


@dataclass(frozen=True)
class Pronta:
    numero: int
    ramo: str
    sha: str
    letto: bool = True  # falso se il suo giro pubblico non si è potuto leggere: va da sola, così lo riguarda l'attrezzo


@dataclass(frozen=True)
class Verdetto:
    """Il foglio che stampa l'attrezzo."""

    verde: bool
    uscita: int
    albero: str
    sviluppo: str
    file_di_sviluppo: str
    registro: str
    righe: str


@dataclass
class Giro:
    collega: Callable[[], AbstractContextManager[Callable]]  # il permesso di GitHub dura un'ora, una prova anche di più: si riprende
    registro: Path
    adesso: float
    posto: Path
    lancia: Callable = subprocess.run
    dette: list[str] = field(default_factory=list)
    guai: bool = False

    def __post_init__(self) -> None:
        self.voci: dict[str, dict[str, Any]] = leggi_json(self.registro)

    @property
    def deposito(self) -> Path:
        return self.posto / "giri" / "deposito"

    @property
    def attrezzo(self) -> Path:
        return self.posto / "attrezzi" / "prova_oracle.sh"

    def salva(self) -> None:
        scrivi_json(self.registro, self.voci)

    def di(self, frase: str, guaio: bool = False) -> None:
        self.dette.append(frase)
        self.guai = self.guai or guaio


# --- 1. quali ------------------------------------------------------------------------------------------------------

def e_pronta(scheda: dict[str, Any]) -> bool:
    """Vero se un'etichetta `pronta-…` è proprio dell'ultimo salvataggio."""
    trovate = (_ETICHETTA.fullmatch(nome) for nome in scheda["etichette"])
    return any(trovata and scheda["sha"].startswith(trovata[1]) for trovata in trovate)


def _giro_pubblico(numero: int, scheda: dict[str, Any], esegui: Callable) -> tuple[str | None, bool]:
    """Il motivo per aspettare (None se si può provare) e se il giro si è letto. Se no decide l'attrezzo, che lo riguarda."""
    chiesta = verde_per_unire.richiesta(numero, esegui)
    if chiesta.testa != scheda["sha"]:
        return "è arrivato altro lavoro proprio adesso", True
    lettura = esito_giro.leggi(chiesta, esegui=esegui)
    if lettura.stato == esito_giro.VERDE or not lettura.letto:
        return None, lettura.letto
    return f"il giro pubblico non è verde. {lettura.frase}", True


def pronte(giro: Giro, solo: int | None, esegui: Callable) -> list[Pronta]:
    """Le richieste da provare adesso. Dimentica quelle chiuse, cambiate o senza più l'etichetta."""
    richieste = {numero: scheda for numero, scheda in giri_da_soli.aperte(esegui).items() if e_pronta(scheda)}
    giro.voci = {chiave: voce for chiave, voce in giro.voci.items() if richieste.get(int(chiave), {}).get("sha") == voce["sha"]}
    giro.salva()
    scelte = []
    for numero, scheda in sorted(richieste.items()):
        voce = giro.voci.get(str(numero), {})
        if solo not in (None, numero) or "testo" in voce:
            continue
        if voce.get("tentativi", 0) >= TENTATIVI:
            _segna(giro, numero, _non_eseguita(f"È partita {TENTATIVI} volte e non è mai arrivata in fondo."))
            continue
        motivo, letto = _giro_pubblico(numero, scheda, esegui)
        if motivo:
            giro.di(f"{numero}: aspetto, {motivo}.")
        else:
            scelte.append(Pronta(numero, scheda["ramo"], scheda["sha"], letto))
    return scelte


def _occupata() -> str | None:
    """Un motivo per non partire adesso. Il posto si lascia subito: lo prende l'attrezzo."""
    posto = load_guard._try_take("suite")
    if posto is None:
        return "un'altra suite sta girando"
    try:
        return load_guard.busy_reason()
    finally:
        posto.release()


# --- 2. insieme ----------------------------------------------------------------------------------------------------

def _file_di(deposito: Path, commit: str) -> str:
    return verde_per_unire._git_riuscito(deposito, "rev-parse", "--verify", f"{commit}^{{tree}}")


def _in_fila(giro: Giro, scelte: list[Pronta]) -> tuple[list[Pronta], str, str]:
    """Le richieste che stanno una sopra l'altra, la base per l'ultima e lo sviluppo di partenza.

    Resta fuori, e va da sola: chi è in conflitto con le altre; chi porta prove a tempo e chi ha il giro pubblico non letto,
    perché queste due cose l'attrezzo le guarda nell'ultima richiesta soltanto."""
    git, deposito = verde_per_unire._git_riuscito, giro.deposito
    sviluppo = cima = base = ""
    dentro: list[Pronta] = []
    for una in (scelta for scelta in scelte if scelta.letto):
        adesso = giri_da_soli._aggiorna(deposito, una.ramo)
        sviluppo = sviluppo or adesso
        cima = cima or adesso
        if git(deposito, "rev-parse", "--verify", f"refs/remotes/origin/{una.ramo}") != una.sha:
            continue
        if _A_TEMPO.search(git(deposito, *riferimento_git.diff_testo(f"{sviluppo}...{una.sha}", "--", "tests"))):
            continue
        unione = verde_per_unire._git(deposito, "merge-tree", "--write-tree", cima, una.sha)
        if unione.returncode != 0:
            giro.di(f"{una.numero}: non sta insieme alle altre, la provo dopo.")
            continue
        base, cima = cima, git(deposito, "commit-tree", unione.stdout.split()[0], "-p", cima, "-p", una.sha,
                               "-m", f"Richiesta {una.numero}, unita solo per la prova")
        dentro.append(una)
    return dentro, base, sviluppo


def componi(giro: Giro, scelte: list[Pronta]) -> tuple[list[Pronta], str, str]:
    """Che cosa si prova adesso: (richieste, base, sviluppo di partenza). Base vuota: una richiesta sola, su sviluppo."""
    da_sole = [una for una in scelte if giro.voci.get(str(una.numero), {}).get("rossa_con")]
    if not da_sole and len(scelte) > 1 and giro.deposito.is_dir():
        dentro, base, sviluppo = _in_fila(giro, scelte[:INSIEME])
        if len(dentro) > 1:
            return dentro, base, sviluppo
    return (da_sole or scelte)[:1], "", ""


# --- 3. la prova ---------------------------------------------------------------------------------------------------

def leggi_verdetto(uscita: str, codice: int, punta: str) -> Verdetto | None:
    """Il verdetto dell'attrezzo; None se non c'è, se manca un pezzo o se parla di un altro salvataggio.

    Le ultime righe vengono dalle prove del ramo, che possono stampare di tutto: i dati si leggono solo prima di quelle."""
    foglio, trovato, coda = uscita.partition(_ULTIME)
    voci = [forma.search(foglio) for forma in (_VERDETTO, _PUNTA, _SVILUPPO, _USCITE)]
    if not trovato or not all(voci):
        return None
    detto, provata, sviluppo, uscite = [voce for voce in voci if voce]
    if provata[1] != punta:
        return None
    *righe, ultima = coda.strip().splitlines() or [""]
    registro, albero = _REGISTRO.match(ultima), _ALBERO.search(foglio[:uscite.start()])  # la riga delle uscite finisce con parole delle prove
    peggiore = max(codice, int(uscite[1]), int(uscite[2]))
    verde = detto[1] == "VERDE" and peggiore == 0 and albero is not None
    return Verdetto(verde, 0 if verde else max(peggiore, 1), albero[1] if albero else "non costruito", sviluppo[1], sviluppo[2],
                    registro[1] if registro else "non scritto", "\n".join(righe))


def _lancia(giro: Giro, gruppo: list[Pronta], base: str) -> tuple[Verdetto | None, int]:
    """L'attrezzo di O21, com'è. Aspetta la fine: il limite di tempo lo mette la fila (`load_guard`)."""
    ultima = gruppo[-1]
    for una in gruppo:  # segnato prima: se la macchina si spegne a metà, il conto resta
        voce = giro.voci.setdefault(str(una.numero), {"sha": una.sha})
        voce["tentativi"] = voce.get("tentativi", 0) + 1
    giro.salva()
    ambiente = {nome: os.environ[nome] for nome in AMBIENTE if nome in os.environ} | ({"BASE_INSIEME": base} if base else {})
    fatto = giro.lancia(["bash", str(giro.attrezzo), str(ultima.numero), ultima.ramo, ultima.sha], env=ambiente, check=False,
                        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    return leggi_verdetto(fatto.stdout, fatto.returncode, ultima.sha), fatto.returncode


def _mosso(giro: Giro, gruppo: list[Pronta], verdetto: Verdetto, partenza: str) -> str | None:
    """Lo sviluppo di adesso, se ha file diversi da quelli provati. Un salvataggio che non cambia file non conta."""
    adesso = giri_da_soli._aggiorna(giro.deposito, gruppo[-1].ramo)
    provati = _file_di(giro.deposito, partenza) if partenza else verdetto.file_di_sviluppo
    return adesso if _file_di(giro.deposito, adesso) != provati else None


def prova(giro: Giro, scelte: list[Pronta]) -> tuple[list[Pronta], Verdetto | None, int, str]:
    """Una prova, e una seconda se intanto sviluppo si è mosso. Dà: richieste, verdetto, uscita, frase su sviluppo."""
    gruppo, base, partenza = componi(giro, scelte)
    verdetto, codice = _lancia(giro, gruppo, base)
    if verdetto is None or not verdetto.verde:
        return gruppo, verdetto, codice, ""
    frase = ""
    try:
        if _mosso(giro, gruppo, verdetto, partenza) is None:
            return gruppo, verdetto, codice, frase
        frase = f"Durante la prova {BASE} è andato avanti."
        if ferma_tutto.ferma():  # O45
            return gruppo, verdetto, codice, f"{frase} La casa è ferma e non la rifaccio: questa prova non vale per lo {BASE} di adesso."
        gruppo, base, partenza = componi(giro, gruppo)
        verdetto, codice = _lancia(giro, gruppo, base)
        frase += " L'ho rifatta da capo, una volta."
        if verdetto and verdetto.verde and (adesso := _mosso(giro, gruppo, verdetto, partenza)):
            frase += f" È andato avanti di nuovo (ora è {adesso[:8]}) e non la rifaccio più: questa prova non vale per lo {BASE} di adesso."
    except NonLetto as errore:
        frase += f" Non riesco a sapere se {BASE} è andato avanti: va guardato prima di unire."
        giro.di(f"{errore}.", guaio=True)
    return gruppo, verdetto, codice, frase.strip()


# --- 4. scrivere ---------------------------------------------------------------------------------------------------

def _elenco(numeri: list[int]) -> str:
    return ", ".join(map(str, numeri))


def _non_eseguita(motivo: str) -> str:
    return (f"**Prova di unione: non eseguita.** {motivo}\n\nPer riprovare: togli l'etichetta `pronta-…`, aspetta dieci minuti "
            "e rimettila.")


def racconta(gruppo: list[Pronta], verdetto: Verdetto, frase: str, rossa_con: list[int]) -> str:
    righe = [f"**Prova di unione: {'verde' if verdetto.verde else 'rossa'}.**", "",
             f"prova di unione: exit {verdetto.uscita}, albero {verdetto.albero}", "", f"- {BASE} provato: {verdetto.sviluppo}"]
    if len(gruppo) > 1:
        righe.append(f"- provate insieme, in quest'ordine: {_elenco([una.numero for una in gruppo])}. L'albero vale per tutte insieme")
    if rossa_con:
        righe.append(f"- insieme a {_elenco(rossa_con)} era rossa: questa prova è di lei da sola")
    righe += [f"- {frase}"] if frase else []
    coda = "\n".join(riga[:RIGA] for riga in workspace.copri_segreti(verdetto.righe).replace("`", "'").splitlines())
    return "\n".join([*righe, f"- registro intero, sulla macchina: {verdetto.registro}", "", "Ultime righe del registro:", "",
                      "```text", coda, "```", "", "Non ho unito niente: unisce il thread del file."])


def _segna(giro: Giro, numero: int, testo: str) -> None:
    giro.voci[str(numero)].update(testo=testo, scritto=False, quando=int(giro.adesso))
    giro.salva()


def _segna_tutte(giro: Giro, gruppo: list[Pronta], verdetto: Verdetto | None, codice: int, frase: str) -> None:
    numeri = [una.numero for una in gruppo]
    com_e = "senza verdetto" if verdetto is None else "verde" if verdetto.verde else "rossa"
    giro.di(f"{_elenco(numeri)}: prova di unione {com_e} (uscita {codice}).", guaio=com_e != "verde")
    if codice == CAMBIATO and verdetto is None:
        return  # il ramo si è mosso: al prossimo giro l'etichetta non vale più
    if len(gruppo) > 1 and com_e != "verde":
        for numero in numeri:  # non si sa di chi è la colpa: dal prossimo giro una per una
            giro.voci[str(numero)].update(rossa_con=[altro for altro in numeri if altro != numero], tentativi=0)
        giro.salva()
        return
    for numero in numeri:
        if verdetto:
            _segna(giro, numero, racconta(gruppo, verdetto, frase, giro.voci[str(numero)].get("rossa_con", [])))
        elif codice == SCADUTA:
            _segna(giro, numero, _non_eseguita("Il tempo massimo della fila è finito prima della prova."))


def scrivi(giro: Giro, solo: int | None, esegui: Callable) -> None:
    for chiave, voce in giro.voci.items():
        if solo not in (None, int(chiave)) or voce.get("scritto") is not False:
            continue
        try:
            segno = {"sha": voce["sha"], "esito": f"prova-unione-{voce['quando']}", "testo": voce["testo"]}
            giri_da_soli._scrivi_commento(int(chiave), segno, esegui)
            voce["scritto"] = True
        except NonLetto as errore:
            giro.di(f"{chiave}: {errore}. Riprovo al prossimo giro.", guaio=True)
        giro.salva()


# --- riga di comando ------------------------------------------------------------------------------------------------

def un_giro(giro: Giro, solo: int | None = None) -> None:
    with giro.collega() as esegui:
        scelte = pronte(giro, solo, esegui)
        scrivi(giro, solo, esegui)  # quello che l'altra volta GitHub non ha preso
    if not scelte:
        return
    if motivo := _occupata():
        giro.di(f"{_elenco([una.numero for una in scelte])}: la prova aspetta, {motivo}.")
        return
    _segna_tutte(giro, *prova(giro, scelte))
    with giro.collega() as esegui:
        scrivi(giro, solo, esegui)


def main(argv: list[str] | None = None, registri: Path | None = None, posto: Path | None = None) -> int:
    try:
        solo = giri_da_soli._numero(sys.argv[1:] if argv is None else argv)
    except ValueError:
        print(__doc__, file=sys.stderr)
        return 2
    ora = time.strftime("%Y-%m-%d %H:%M:%S")
    if ferma := ferma_tutto.motivo():
        print(f"{ora} Non faccio niente: {ferma}.")
        return 0
    registro = (registri or sistema.cartella_registri()) / REGISTRO
    giro = Giro(aiutante_richieste.collegato, registro, time.time(), posto or Path.home() / POSTO)
    if not giri_da_oracle.pronto() or not giro.attrezzo.is_file():
        print(f"{ora} NON FATTO: la prova di unione da sola parte solo dalla macchina Oracle, con gli attrezzi al loro posto.")
        return 1
    with open(registro.with_suffix(".blocco"), "w", encoding="utf-8") as blocco:
        try:
            fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print(f"{ora} Un'altra prova è già in corso.")
            return 0
        try:
            un_giro(giro, solo)
        except (giri_da_oracle.NonPronto, NonLetto) as errore:
            giro.di(f"NON FATTO: {errore}.", guaio=True)
    for riga in giro.dette or ["Niente da fare."]:
        print(f"{ora} {riga}")
    return 1 if giro.guai else 0


if __name__ == "__main__":
    sys.exit(main())
