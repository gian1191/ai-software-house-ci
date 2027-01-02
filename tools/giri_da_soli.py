"""La macchina Oracle lancia da sola i giri pubblici delle richieste e scrive com'è andata, senza Claude (ordine O24).

    python -m tools.giri_da_soli                  # un giro intero; lo lancia ogni 10 minuti il servizio
    python -m tools.giri_da_soli --solo <numero>  # guarda una richiesta sola

Scelta di Titolare del 29/12/2026 («ah no lancia da solo»): non serve il suo «vai». Serve però la «pronta» del controllore:
l'etichetta `pronta-<inizio dell'ultimo salvataggio>`, la stessa della prova di unione (O40, «niente giri inutili»).
Tutte le altre protezioni restano: l'invio passa da `controlli_pubblici` e `giri_da_oracle` (parole private, chiavi,
allarme, soli rami casa/…) e qui non se ne scavalca nessuna. A ogni giro:
1. legge i giri lanciati da almeno mezz'ora, una volta, e scrive UN commento sulla richiesta (tools/esito_giro.py);
2. se un salvataggio nuovo ha già un giro verde lanciato da altri (Mac, una sessione), usa quello e non lo rifà (O25);
3. se l'allarme tace, lancia i giri delle altre richieste aperte con un salvataggio nuovo. Un attimo prima, se il ramo è
   indietro e non ci sono scontri, lo porta alla pari con sviluppo (tools/rami_alla_pari.py, O31);
4. dove il giro è verde fa le poche prove che GitHub non fa (SOLO_QUI) e scrive quali, in un secondo commento (O25). Se il
   lavoro tocca una pagina, qui il robot «clicca a caso» prova anche l'ufficio finto: la copia pubblica non ha il browser (O16b).
Prima di tutto tiene aggiornato, su ogni richiesta aperta, il foglio dei fatti per il controllore (tools/foglio_fatti.py, O28)
e il colore in cima alla descrizione (tools/semaforo_richiesta.py, O14b).
Non parte e non scrive l'esito: senza la «pronta» di quel salvataggio. Non parte: con l'allarme acceso; con già 3 giri insieme;
se il lavoro cambia .github/workflows; se la richiesta ha l'etichetta `giro-mac` (la fa il Mac, tools/giri_del_mac.py); se
su quel ramo sta già girando un giro. Con il main della copia indietro si parte lo stesso: ci pensa `giri_da_oracle` (O23).
Le richieste da una copia di altri non si guardano.

Le prove del punto 4 girano nel recinto, una suite alla volta (`tools/load_guard.py`), nella copia `work/prove-<numero>`: il
lavoro unito a sviluppo. Se il posto è occupato si riprova al giro dopo. Le copie restano lì.
Per ultimo, una volta al giorno, guarda le copie finite di giri e prove (tools/pulizia_copie_finite.py, O32).

Quello che ha lanciato lo ricorda in `ai-software-house-giri.json`, nella cartella dei registri.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tools import (
    aiutante_richieste,
    ambiente_pulito,
    controlli_pubblici,
    esito_giro,
    ferma_tutto,
    giri_da_oracle,
    load_guard,
    promuovi,
    pubblico_giro,
    recinto,
    render_check,
    riferimento_git,
    sistema,
    verde_per_unire,
    workspace,
)
from tools.allinea_copia import leggi_json, scrivi_json
from tools.verde_per_unire import BASE, COPIA, PRIVATO, NonLetto

REGISTRO = "ai-software-house-giri.json"
INSIEME = 3  # giri nello stesso momento, contando anche quelli del Mac (Titolare: «senza farla andare in crash»)
ETICHETTA_MAC = "giro-mac"
MACCHINA = "sulla macchina Oracle"
CONTROLLI = ".github/workflows/"
PRIMA_DI_LEGGERE = 30 * 60  # secondi: un giro ne dura 20-25
TROPPO = 3 * 3600  # dopo tre ore senza fine lo si dice, e basta
APPENA_PARTITO = 5 * 60  # GitHub può non mostrare subito un giro appena mandato
TENTATIVI = 6  # dopo un'ora di «non parte» lo si dice sulla richiesta
FILE_PER_PAGINA, PAGINE = 100, 30  # GitHub non elenca più di 3000 file
MAI = "NON inviato"  # così cominciano i no dello scanner: rilanciare lo stesso salvataggio non cambia niente
SVILUPPI = 12  # quanti salvataggi di sviluppo si guardano all'indietro per riconoscere un giro di altri
LIMITE_PROVE = 10 * 60  # secondi: durano pochi secondi, oltre c'è qualcosa di bloccato
# O25: le prove che nella copia pubblica si saltano sempre, perché là manca quello che guardano. Che cosa controllano, detto
# in parole semplici. tests/test_giri_da_soli.py diventa rossa se una prova nuova si salta là e qui non è scritta.
SOLO_QUI = {
    "tests.test_guardiani_elenco.TestProgettoVero.test_tre_elenchi_uguali": "la pagina tecnica nomina tutti i guardiani",
    "tests.test_land_automatico.SoloDallaCasa.test_la_guida_non_dice_piu_dal_worktree": "la guida di «land» dice la cartella giusta",
    "tests.test_prove_ballerine.ElencoAggiornato.test_elenco_e_aggiornato": "l'elenco delle prove ballerine è aggiornato",
    "tests.test_prove_ballerine.ElencoAggiornato.test_se_manca_una_riga_il_messaggio_dice_cosa_fare":
        "se in quell'elenco manca una riga, il messaggio dice che cosa fare",
    "tests.test_solo_mac_elenco.ConteggiCheScendono.test_i_conti_veri_non_superano_quelli_di_sviluppo":
        "i pezzi che vanno solo sul Mac non aumentano",
    "tests.test_chiedi_cervello.RamoVeroTest.test_nel_ramo_vero_niente_programmi": "nel ramo del secondo cervello ci sono solo dati",
}
LIMITE_CLIC = 5 * 60  # secondi per i gesti del robot: sulla macchina Oracle bastano uno o due minuti
_CLIC = re.compile(r"^Clic a caso: (\d+) gesti, (\d+) errori", re.MULTILINE)
_PROVA = re.compile(r"^\w+ \(([\w.]+)\)")


@dataclass
class Giro:
    """Un giro del programmino: che cosa ha in mano e che cosa ha detto."""

    esegui: Callable
    registro: Path
    adesso: float
    lancia: Callable = controlli_pubblici.per_ramo
    allarme: Callable = giri_da_oracle.sorveglia
    casa: Path = verde_per_unire.CASA
    mac: bool = False  # O27: gli stessi passi, fatti dal Mac per le richieste con ETICHETTA_MAC
    prova: Callable | None = None  # che cosa si prova qui dopo un verde; None: SOLO_QUI
    dette: list[str] = field(default_factory=list)
    guai: bool = False

    def __post_init__(self) -> None:
        self.voci: dict[str, dict[str, Any]] = leggi_json(self.registro)

    @property
    def di_chi(self) -> str:
        return "del Mac" if self.mac else "della macchina Oracle"

    @property
    def dove(self) -> str:
        return "sul Mac" if self.mac else MACCHINA

    def salva(self) -> None:
        scrivi_json(self.registro, self.voci)

    def di(self, frase: str, guaio: bool = False) -> None:
        self.dette.append(frase)
        self.guai = self.guai or guaio


def aperte(esegui: Callable, solo: int | None = None) -> dict[int, dict[str, Any]]:
    """Le richieste aperte dei lavori delle sessioni: numero → ramo, salvataggio, etichette."""
    trovate = {}
    for pr in esito_giro._elenco(esegui, f"repos/{PRIVATO}/pulls?state=open&per_page=100"):
        try:
            numero, ramo, casa = int(pr["number"]), pr["head"]["ref"], (pr["head"]["repo"] or {}).get("full_name")
            buona = (pr["base"]["ref"] == BASE and casa == PRIVATO and controlli_pubblici.RAMO_SESSIONE.fullmatch(ramo))
            scheda = {"ramo": ramo, "sha": verde_per_unire._sha(pr["head"]["sha"], "una richiesta"),
                      "etichette": {voce["name"] for voce in pr["labels"]}, "titolo": pr.get("title")}
        except (KeyError, TypeError, ValueError) as errore:
            raise NonLetto("GitHub ha risposto sulle richieste in un modo che non capisco") from errore
        if buona and solo in (None, numero):
            trovate[numero] = scheda
    return trovate


def cambia_i_controlli(numero: int, esegui: Callable) -> bool:
    """Vero se la richiesta tocca i controlli di GitHub, o se i file sono troppi per esserne certi."""
    for pagina in range(1, PAGINE + 1):
        file = esito_giro._elenco(esegui, f"repos/{PRIVATO}/pulls/{numero}/files?per_page={FILE_PER_PAGINA}&page={pagina}")
        if any(str(voce.get(nome) or "").startswith(CONTROLLI) for voce in file for nome in ("filename", "previous_filename")):
            return True
        if len(file) < FILE_PER_PAGINA:
            return False
    return True


def in_corso(esegui: Callable) -> set[str]:
    """I rami della copia pubblica con un giro non finito, di chiunque sia."""
    giri = esito_giro._dentro(verde_per_unire._json(esegui, f"repos/{COPIA}/actions/runs?event=pull_request&per_page=100"), "workflow_runs")
    if not isinstance(giri, list):
        raise NonLetto("GitHub ha risposto sui giri in un modo che non capisco")
    return {str(voce.get("head_branch")) for voce in giri if voce.get("status") != "completed"}


def _commit_mandato(ramo: str, esegui: Callable) -> str:
    """La punta del ramo gemello, chiesta a git: la pagina della richiesta può restare indietro di qualche secondo."""
    gemello = controlli_pubblici.ramo_copia(ramo)
    uscita = controlli_pubblici._git(["ls-remote", pubblico_giro.URL, f"refs/heads/{gemello}"], esegui)
    return verde_per_unire._sha(uscita.partition("\t")[0], "il ramo della copia")


# --- 1. leggere e scrivere ----------------------------------------------------------------------------------------

def _scrivi_commento(numero: int, voce: dict[str, Any], esegui: Callable, dove: str = MACCHINA) -> None:
    """Un commento solo per salvataggio e per esito: se c'è già (il registro può perdersi) non se ne scrive un altro."""
    segno = f"<!-- giri-da-soli {voce['sha']} {voce['esito']} -->"
    percorso = f"repos/{PRIVATO}/issues/{numero}/comments"
    if any(segno in str(gia.get("body")) for gia in esito_giro._elenco(esegui, f"{percorso}?per_page=100")):
        return
    testo = (f"{segno}\n{voce['testo']}\n\n_Salvataggio {voce['sha'][:8]}, unito a {BASE} di quel momento. "
             f"Scritto da un programmino {dove}, senza Claude._")
    try:
        fatto = esegui(["gh", "api", "-X", "POST", percorso, "--input", "-"], input=json.dumps({"body": testo}),
                       capture_output=True, text=True, timeout=verde_per_unire.ATTESA_GH, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        raise NonLetto(f"gh non ha risposto ({type(errore).__name__})") from errore
    if fatto.returncode != 0:
        raise NonLetto(f"GitHub non ha preso il commento: {verde_per_unire._coda(fatto.stderr)}")


def _da_scrivere(voce: dict[str, Any], esito: str, testo: str) -> None:
    voce.update(esito=esito, testo=testo, scritto=False)


def _leggi_una(giro: Giro, numero: int, voce: dict[str, Any]) -> None:
    """Dopo mezz'ora legge com'è andata. Se non è finito riguarda dopo un'altra mezz'ora."""
    if "esito" in voce or "commit" not in voce or giro.adesso - voce["letto"] < PRIMA_DI_LEGGERE:
        return
    voce["letto"] = giro.adesso
    chiesta = verde_per_unire.richiesta(numero, giro.esegui)
    if chiesta.testa != voce["sha"]:
        return  # è arrivato altro lavoro proprio adesso: ci pensa il giro dopo
    lettura = esito_giro.leggi(chiesta, voce["commit"], giro.esegui)
    scaduto = giro.adesso - voce["lanciato"] >= TROPPO
    if (lettura.stato == esito_giro.ATTESA or not lettura.letto) and not scaduto:
        giro.di(f"{numero}: {lettura.frase}")
        return
    _da_scrivere(voce, lettura.stato, lettura.testo())
    voce["link"] = lettura.link
    giro.di(f"{numero}: giro {lettura.stato}. {lettura.frase}")


def leggi_e_scrivi(giro: Giro, richieste: dict[int, dict[str, Any]], solo: int | None = None) -> None:
    for chiave, voce in list(giro.voci.items()):
        numero = int(chiave)
        if solo not in (None, numero):
            continue
        if numero not in richieste or richieste[numero]["sha"] != voce["sha"]:
            del giro.voci[chiave]  # chiusa, o con un salvataggio nuovo: quell'esito non serve più a nessuno
            continue
        try:
            _leggi_una(giro, numero, voce)
            if voce.get("scritto") is False:
                _scrivi_commento(numero, voce, giro.esegui, giro.dove)
                voce["scritto"] = True
        except NonLetto as errore:
            giro.di(f"{numero}: {errore}. Riprovo al prossimo giro.", guaio=True)
        giro.salva()
    giro.salva()


# --- la «pronta» del controllore (O40) ----------------------------------------------------------------------------

def con_la_pronta(giro: Giro, richieste: dict[int, dict[str, Any]]) -> dict[int, dict[str, Any]]:
    """Solo le richieste dove il controllore ha detto «pronta» su questo salvataggio. Le altre aspettano, senza commenti."""
    from tools import prova_da_sola  # qui dentro: quel modulo usa questo. La regola è una sola, la sua
    scelte = {numero: scheda for numero, scheda in richieste.items() if prova_da_sola.e_pronta(scheda)}
    for numero in _nuove(giro, richieste):
        if numero not in scelte:
            giro.di(f"{numero}: aspetto la «pronta» del controllore su {richieste[numero]['sha'][:8]}.")
    return scelte


# --- 2. non rifare ------------------------------------------------------------------------------------------------

def _aggiorna(casa: Path, ramo: str) -> str:
    """Prende da GitHub il ramo e sviluppo; dà il salvataggio di sviluppo adesso."""
    rami = [f"+refs/heads/{riferimento_git.sicuro(nome)}:refs/remotes/origin/{nome}" for nome in (BASE, ramo)]
    verde_per_unire._git_riuscito(casa, "fetch", "--quiet", "--no-write-fetch-head", "origin", *rami)
    return verde_per_unire._git_riuscito(casa, "rev-parse", "--verify", f"refs/remotes/origin/{BASE}^{{commit}}")


def _impronte(casa: Path, albero: str, dentro: list[str], parole: list) -> dict[str, str]:
    """Come si chiamano nella copia pubblica quei file di un albero di git: percorso → impronta del testo ripulito."""
    impronte = {}
    for voce in filter(None, verde_per_unire._git_riuscito(casa, "ls-tree", "-r", "-z", albero).split("\0")):
        scheda, _, percorso = voce.partition("\t")
        if percorso in dentro:
            testo = workspace.lancia_git(casa, "cat-file", "blob", scheda.split()[2], check=True, timeout=verde_per_unire.ATTESA_GIT).stdout
            impronte[percorso] = verde_per_unire.impronta_nella_copia(percorso, testo, parole)
    return impronte


def _stessi_file(giro: Giro, chiesta: verde_per_unire.Richiesta, commit: str) -> bool:
    """Vero se quel commit della copia ha provato i file di questa richiesta.

    La copia contiene il lavoro unito a sviluppo di quel momento: se nel frattempo sviluppo è andato avanti sugli stessi
    file, il confronto con quello di adesso direbbe «diversi» (sarebbe successo alla 1185 e alla 1188). Si prova quindi
    con gli ultimi salvataggi di sviluppo: basta che con uno i file tornino tutti uguali."""
    git, casa, testa = verde_per_unire._git_riuscito, giro.casa, riferimento_git.sicuro(chiesta.testa)
    adesso = _aggiorna(casa, chiesta.ramo)
    cambiati = git(casa, "diff", "--name-only", "--no-renames", "-z", f"{adesso}...{testa}").split("\0")
    regole = promuovi.leggi_regole(git(casa, "show", f"{adesso}:{promuovi.MANIFESTO}"))
    dentro = [percorso for percorso in cambiati if percorso and promuovi.e_di_produzione(percorso, *regole)]
    if not dentro:
        return False  # il giro pubblico non ha provato niente di questa richiesta
    copia, parole = verde_per_unire._albero(giro.esegui, COPIA, commit), pubblico_giro.parole_private()
    provati = {percorso: copia[percorso][1] for percorso in dentro if percorso in copia}
    for sviluppo in git(casa, "rev-list", "--first-parent", f"--max-count={SVILUPPI}", adesso).split():
        unione = verde_per_unire._git(casa, "merge-tree", "--write-tree", sviluppo, testa)
        if unione.returncode == 0 and _impronte(casa, unione.stdout.split()[0], dentro, parole) == provati:
            return True
    return False


def _verde_di_altri(giro: Giro, numero: int, scheda: dict[str, Any]) -> dict[str, Any] | None:
    """La voce del registro per un giro già finito e verde proprio su questo salvataggio; None se non c'è.

    L'ora da sola non basta: chi ha lanciato può aver preso il ramo un attimo prima dell'ultimo salvataggio. Per questo
    si guarda anche che i file provati siano quelli della richiesta."""
    chiesta = verde_per_unire.richiesta(numero, giro.esegui)
    if chiesta.testa != scheda["sha"]:
        return None
    trovato = esito_giro._giro_di(chiesta, None, giro.esegui)
    if trovato is None:
        return None
    lettura = esito_giro._giudizio(*trovato, giro.esegui)
    if lettura.stato != esito_giro.VERDE:
        return None
    commit = verde_per_unire._sha(trovato[1].get("head_sha"), "il commit del giro")
    if not _stessi_file(giro, chiesta, commit):
        return None
    voce = {"sha": chiesta.testa, "ramo": chiesta.ramo, "commit": commit, "link": lettura.link}
    _da_scrivere(voce, lettura.stato, f"{lettura.testo()}\n\nQuesto giro c'era già, lanciato da altri: non l'ho rifatto.")
    return voce


def usa_i_verdi(giro: Giro, richieste: dict[int, dict[str, Any]]) -> None:
    """Quello che è già verde non si lancia di nuovo. Nel dubbio non si segna niente, e il giro si lancia."""
    for numero in _nuove(giro, richieste):
        try:
            voce = _verde_di_altri(giro, numero, richieste[numero])
        except (NonLetto, ValueError, OSError, subprocess.SubprocessError) as errore:
            giro.di(f"{numero}: non so se c'è già un giro verde: {errore}.")
            continue
        if voce:
            giro.voci[str(numero)] = voce
            giro.salva()
            giro.di(f"{numero}: c'è già un giro verde lanciato da altri, non lo rifaccio.")


# --- 3. lanciare --------------------------------------------------------------------------------------------------

def perche_no(numero: int, scheda: dict[str, Any], occupati: set[str], esegui: Callable, mac: bool = False) -> str | None:
    """Il motivo per cui questa richiesta non si lancia adesso; None se si può. Il Mac può anche ciò che Oracle lascia a lui."""
    if not mac and ETICHETTA_MAC in scheda["etichette"]:
        return "ha l'etichetta giro-mac, la fa il Mac"
    if controlli_pubblici.ramo_copia(scheda["ramo"]) in occupati:
        return "su questo ramo sta già girando un giro"
    if len(occupati) >= INSIEME:
        return f"ci sono già {len(occupati)} giri insieme, aspetta"
    if not mac and cambia_i_controlli(numero, esegui):
        return "cambia i controlli di GitHub, il suo giro lo fa solo il Mac"
    if verde_per_unire.richiesta(numero, esegui).testa != scheda["sha"]:  # per ultima, un attimo prima del lancio
        return "è arrivato altro lavoro proprio adesso: la «pronta» era di quello di prima"
    return None


def _non_partito(giro: Giro, numero: int, voce: dict[str, Any], esito: controlli_pubblici.Esito) -> None:
    """Il no che non cambia si dice subito; quello che può passare da solo si riprova, e si dice dopo un'ora."""
    voce["tentativi"] = voce.get("tentativi", 0) + 1
    definitivo = esito.stato == controlli_pubblici.CONFLITTO or esito.motivo.startswith(MAI)
    if definitivo or voce["tentativi"] == TENTATIVI:
        coda = "Serve un salvataggio nuovo." if definitivo else "Continuo a riprovare da solo."
        _da_scrivere(voce, "non partito", f"**Il giro non è partito.** {esito_giro.pulita(esito.motivo, 400)}\n\n{coda}")
    voce["fermo"] = definitivo
    giro.di(f"{numero}: il giro non è partito: {esito.motivo}", guaio=True)


def _lancia_una(giro: Giro, numero: int, scheda: dict[str, Any]) -> bool:
    """Manda il lavoro alla copia, senza aspettare il voto. Vero se il giro è partito."""
    ramo = scheda["ramo"]
    voce = giro.voci.get(str(numero)) or {"sha": scheda["sha"], "ramo": ramo}
    esito = giro.lancia(ramo, BASE, 0)
    provato = controlli_pubblici._PROVATI.get(ramo, scheda["sha"])
    if provato != scheda["sha"]:  # il ramo si è mosso mentre partiva: il giro è già di quello nuovo
        voce = {"sha": provato, "ramo": ramo}
        scheda["sha"] = provato
    partito = bool(esito.pr)  # il numero della richiesta nella copia c'è solo quando il lavoro è arrivato là
    if partito:
        for vecchio in ("esito", "testo", "scritto", "tentativi", "fermo"):
            voce.pop(vecchio, None)
        voce.update(commit=_commit_mandato(ramo, giro.esegui), lanciato=giro.adesso, letto=giro.adesso)
        giro.di(f"{numero}: giro lanciato ({ramo}).")
    elif esito.stato == controlli_pubblici.ATTESA:
        giro.di(f"{numero}: {esito.motivo}. Riprovo al prossimo giro.")
        return False
    else:
        _non_partito(giro, numero, voce, esito)
    giro.voci[str(numero)] = voce
    giro.salva()
    return partito


def _fermo_per_tutti(giro: Giro) -> str | None:
    """Un motivo per non lanciare niente adesso."""
    try:
        if guaio := giro.allarme():
            return f"allarme: {guaio}"
    except giri_da_oracle.NonPronto as errore:  # anche ReteMuta: se l'allarme non vede, non si manda niente
        return f"non riesco a guardare l'allarme: {errore}"
    return None


def _nuove(giro: Giro, richieste: dict[int, dict[str, Any]]) -> list[int]:
    """Le richieste con un salvataggio che non ha ancora un giro."""
    return [numero for numero in sorted(richieste) if "commit" not in (voce := giro.voci.get(str(numero), {})) and not voce.get("fermo")]


def lancia(giro: Giro, richieste: dict[int, dict[str, Any]]) -> None:
    from tools import rami_alla_pari  # qui dentro: quel modulo usa questo
    nuove = _nuove(giro, richieste)
    if not nuove:
        return
    if motivo := _fermo_per_tutti(giro):
        giro.di(f"Non lancio niente: {motivo}.", guaio=motivo.startswith("allarme"))
        return
    occupati = in_corso(giro.esegui) | {controlli_pubblici.ramo_copia(voce["ramo"]) for voce in giro.voci.values()
                                        if giro.adesso - voce.get("lanciato", 0) < APPENA_PARTITO}
    for numero in nuove:
        if fermo := ferma_tutto.motivo(giro.casa / "runs"):  # O45: anche se si preme «Ferma tutto» fra un giro e l'altro
            giro.di(f"Non lancio altro: {fermo}.")
            return
        try:
            if motivo := perche_no(numero, richieste[numero], occupati, giro.esegui, giro.mac):
                giro.di(f"{numero}: non lancio, {motivo}.")
            elif motivo := rami_alla_pari.prima_del_giro(giro, numero, richieste[numero]):
                giro.di(f"{numero}: non lancio, {motivo}.")
            elif _lancia_una(giro, numero, richieste[numero]):
                occupati.add(controlli_pubblici.ramo_copia(richieste[numero]["ramo"]))
        except (NonLetto, RuntimeError, OSError, subprocess.SubprocessError) as errore:
            giro.di(f"{numero}: {errore}. Riprovo al prossimo giro.", guaio=True)


# --- 4. le prove che GitHub non fa --------------------------------------------------------------------------------

def _copia_unita(casa: Path, numero: int, voce: dict[str, Any]) -> Path:
    """La cartella `work/prove-<numero>` con il lavoro unito a sviluppo. Se c'è già si riusa; con file cambiati non si tocca."""
    git = verde_per_unire._git_riuscito
    testa = riferimento_git.sicuro(voce["sha"])
    base = _aggiorna(casa, voce["ramo"])
    unito = git(casa, "commit-tree", git(casa, "merge-tree", "--write-tree", base, testa).splitlines()[0],
                "-p", base, "-p", testa, "-m", "lavoro unito, solo per le prove")
    cartella = casa / "work" / f"prove-{numero}"
    if not cartella.exists():
        git(casa, "worktree", "add", "--quiet", "--detach", str(cartella), unito)
        return cartella
    if git(cartella, "rev-parse", "--show-toplevel") != str(cartella.resolve()):
        raise NonLetto(f"work/{cartella.name} non è una copia di lavoro: non la tocco")
    if git(cartella, "status", "--porcelain"):
        raise NonLetto(f"in work/{cartella.name} ci sono file cambiati: non la tocco")
    git(cartella, "checkout", "--quiet", "--detach", unito)
    return cartella


def _saltate(uscita: str) -> set[str]:
    """Le prove che anche qui si sono saltate, lette dall'uscita lunga (`-v`) di unittest."""
    saltate, prova = set(), ""
    for riga in uscita.splitlines():
        if trovata := _PROVA.match(riga):
            prova = trovata[1]
        if " ... skipped " in riga:
            saltate.add(prova)
    return saltate


def righe_rosse(uscita: str) -> list[str]:
    rosse = esito_giro.rosse_nel_registro(uscita) or ["non si capisce quale: guarda il registro sulla macchina"]
    return ["", "Rosse:", *(f"- {voce}" for voce in rosse[:esito_giro.MASSIMO])]


def _racconta(uscita: str, verdi: bool, link: str) -> str:
    saltate = _saltate(uscita)
    righe = [f"**Prove della macchina Oracle: {'verdi' if verdi else 'rosse'}.** Sono quelle che GitHub non può fare.", ""]
    righe += [f"- {'saltata anche qui' if nome in saltate else 'fatta'}: {frase}" for nome, frase in SOLO_QUI.items()]
    if not verdi:
        righe += righe_rosse(uscita)
    return "\n".join([*righe, "", f"Tutte le altre prove le ho saltate: sono già verdi su GitHub ({link})."])


def _chiuso(cartella: Path, comando: list[str], limite: int, browser: Path | None = None) -> subprocess.CompletedProcess[str]:
    """Un comando di Python nel recinto, con l'ambiente pulito e senza chiavi. Con `browser` si vede anche, in sola lettura,
    la cartella dei browser di Playwright: passa dal PATH, la porta che il recinto ha per gli strumenti."""
    scelte = {"percorso": os.pathsep.join((os.environ.get("PATH", ""), str(browser)))} if browser else {}
    with recinto.chiuso([sys.executable, "-m", *comando], cartella, **scelte) as dentro:
        ambiente = ambiente_pulito.ambiente(dentro.casa_finta) | ({"PLAYWRIGHT_BROWSERS_PATH": str(browser)} if browser else {})
        return subprocess.run(dentro.argv, cwd=cartella, env=ambiente, check=False,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=limite)


def nel_recinto(cartella: Path, moduli: list[str], limite: int = LIMITE_PROVE) -> subprocess.CompletedProcess[str]:
    """Quelle prove, chiuse nel recinto."""
    return _chiuso(cartella, ["unittest", "-v", *moduli], limite)


def _clic_a_caso(cartella: Path) -> list[str]:
    """O16b: il robot sull'ufficio finto, con il codice di questo lavoro. Le righe per la richiesta; nessuna se non tocca pagine.

    Un guaio del robot non rifà le altre prove e non diventa mai un verde: si scrive «non provato» con il perché."""
    from tools import semaforo_richiesta  # qui dentro: quel modulo usa questo
    cambiati = verde_per_unire._git_riuscito(cartella, "diff", "--name-only", "--no-renames", "-z", "HEAD^1", "HEAD").split("\0")
    if not semaforo_richiesta.tocca_pagine(cambiati):
        return []
    browser = render_check.cartella_dei_browser()
    if browser is None:
        return ["", f"**Clic a caso: non provato.** Qui {render_check.MANCA_BROWSER}."]
    try:
        fatto = _chiuso(cartella, ["tools.render_check", "clic", "--ufficio", "--secondi", str(LIMITE_CLIC)], 2 * LIMITE_CLIC, browser)
    except (recinto.RecintoMancante, OSError, subprocess.SubprocessError) as errore:
        return ["", f"**Clic a caso: non provato.** {esito_giro.pulita(errore, 300)}"]
    conto = _CLIC.search(fatto.stdout)
    if fatto.returncode == 1 and conto:
        guasti = [riga[4:] for riga in fatto.stdout.splitlines() if riga.startswith("  - ")][:esito_giro.MASSIMO]
        return ["", f"**{semaforo_richiesta.CLIC_ROSSO}** Il robot ha toccato l'ufficio finto e qualcosa si è rotto:", "",
                *(f"- {esito_giro.pulita(guasto, 300)}" for guasto in guasti)]
    if fatto.returncode == 0 and conto and conto.groups() == (str(render_check.GESTI_UFFICIO), "0"):
        return ["", f"**{semaforo_richiesta.CLIC[1]}.** Il robot ha toccato a caso l'ufficio finto {MACCHINA}."]
    return ["", f"**Clic a caso: non provato.** {f'Solo {conto[1]} gesti nel tempo che ha.' if conto else 'Il browser non è partito.'}"]


def _prova_qui(giro: Giro, numero: int, voce: dict[str, Any]) -> tuple[bool, str]:
    """Lancia solo SOLO_QUI, e il robot se serve: vero se le prove sono verdi, e il testo per la richiesta."""
    cartella = _copia_unita(giro.casa, numero, voce)
    fatto = nel_recinto(cartella, list(SOLO_QUI))
    return fatto.returncode == 0, "\n".join([_racconta(fatto.stdout, fatto.returncode == 0, voce["link"]), *_clic_a_caso(cartella)])


def _prove_di_una(giro: Giro, numero: int, voce: dict[str, Any]) -> None:
    """Le prove e il loro commento. Quello che non riesce si riprova; dopo un'ora si scrive che non si è riusciti."""
    prove = voce.setdefault("prove", {"tentativi": 0})
    try:
        if "testo" not in prove:
            verdi, prove["testo"] = (giro.prova or _prova_qui)(giro, numero, voce)
            giro.di(f"{numero}: prove {giro.di_chi} {'verdi' if verdi else 'rosse'}.", guaio=not verdi)
    except (NonLetto, recinto.RecintoMancante, OSError, ValueError, subprocess.SubprocessError) as errore:
        prove["tentativi"] += 1
        giro.di(f"{numero}: prove {giro.di_chi} non eseguite: {errore}", guaio=True)
        if prove["tentativi"] < TENTATIVI:
            return
        prove["testo"] = f"**Prove {giro.di_chi}: non eseguite.** {esito_giro.pulita(errore, 400)}"
    try:
        _scrivi_commento(numero, {"sha": voce["sha"], "esito": "prove-mac" if giro.mac else "prove", "testo": prove["testo"]},
                         giro.esegui, giro.dove)
        prove["scritto"] = True
    except NonLetto as errore:
        giro.di(f"{numero}: {errore}. Riprovo al prossimo giro.", guaio=True)


def prove_qui(giro: Giro, solo: int | None = None) -> None:
    """Dove il giro pubblico è verde: solo le prove che GitHub non fa, una richiesta alla volta."""
    for chiave, voce in list(giro.voci.items()):
        if solo not in (None, int(chiave)) or voce.get("esito") != esito_giro.VERDE or voce.get("prove", {}).get("scritto"):
            continue
        if fermo := ferma_tutto.motivo(giro.casa / "runs"):
            giro.di(f"{chiave}: le prove {giro.di_chi} aspettano, {fermo}.")
            return
        posto = load_guard._try_take("suite")  # senza aspettare: una prova lunga di altri non deve fermare i giri
        if posto is None:
            giro.di(f"{chiave}: un'altra suite sta girando, le prove {giro.di_chi} aspettano il prossimo giro.")
            return
        try:
            if motivo := load_guard.busy_reason():
                giro.di(f"{chiave}: le prove {giro.di_chi} aspettano, {motivo}.")
                return
            _prove_di_una(giro, int(chiave), voce)
        finally:
            posto.release()
            giro.salva()


# --- riga di comando ----------------------------------------------------------------------------------------------

def un_giro(giro: Giro, solo: int | None = None) -> None:
    from tools import foglio_fatti, semaforo_richiesta  # qui dentro: quei moduli usano questo
    richieste = aperte(giro.esegui, solo)
    foglio_fatti.aggiorna(giro, richieste)  # solo qui e non sul Mac: un foglio solo per richiesta (O28)
    semaforo_richiesta.aggiorna(giro, richieste)  # il colore in cima alla richiesta, anche senza «pronta» (O14b)
    passi(giro, richieste, solo)


def passi(giro: Giro, richieste: dict[int, dict[str, Any]], solo: int | None = None) -> None:
    from tools import rami_alla_pari  # qui dentro: quel modulo usa questo
    rami_alla_pari.finisci(giro, richieste, solo)
    leggi_e_scrivi(giro, richieste, solo)
    pronte = con_la_pronta(giro, richieste)
    usa_i_verdi(giro, pronte)
    lancia(giro, pronte)
    leggi_e_scrivi(giro, richieste, solo)  # chi non è partito, o era già verde, lo si dice subito
    prove_qui(giro, solo)  # per ultime: i giri sono già partiti


def _numero(argv: list[str]) -> int | None:
    if not argv:
        return None
    if len(argv) == 2 and argv[0] == "--solo" and re.fullmatch(r"[0-9]{1,9}", argv[1]):
        return int(argv[1])
    raise ValueError


def _su_oracle(registro: Path, solo: int | None) -> Giro:
    with aiutante_richieste.collegato() as esegui:
        giro = Giro(esegui, registro, time.time())
        un_giro(giro, solo)
    if solo is None:  # O32: qui la pulizia della casa è spenta, le copie finite le guarda questo servizio
        from tools import pulizia_copie_finite
        try:
            giro.dette += pulizia_copie_finite.fase(giro.casa, "", True, subprocess.run)
        except Exception as errore:  # noqa: BLE001 - come in pulizia_tutta: il giro è già fatto e si deve poter leggere
            giro.di(f"Copie finite di giri e prove: non riuscito: {errore}", guaio=True)
    return giro


def dal_comando(argv: list[str] | None, registro: Path, fermo: str | None, fai: Callable[[Path, int | None], Giro], uso: str | None) -> int:
    """Un giro alla volta su questo computer, con le frasi nel registro. `fermo`: perché qui non deve partire."""
    try:
        solo = _numero(sys.argv[1:] if argv is None else argv)
    except ValueError:
        print(uso, file=sys.stderr)
        return 2
    ora = time.strftime("%Y-%m-%d %H:%M:%S")
    if fermo:
        print(f"{ora} NON FATTO: {fermo}.")
        return 1
    with open(registro.with_suffix(".blocco"), "w", encoding="utf-8") as blocco:
        try:
            fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print(f"{ora} Un altro giro è già in corso.")
            return 0
        try:
            giro = fai(registro, solo)
        except (giri_da_oracle.NonPronto, NonLetto) as errore:
            print(f"{ora} NON FATTO: {errore}.")
            return 1
    for riga in giro.dette or ["Niente da fare."]:
        print(f"{ora} {riga}")
    return 1 if giro.guai else 0


def main(argv: list[str] | None = None, registri: Path | None = None) -> int:
    if ferma := ferma_tutto.motivo():
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Non faccio niente: {ferma}.")
        return 0
    fermo = None if giri_da_oracle.pronto() else "i giri da soli partono solo dalla macchina Oracle, con l'aiutante dei giri al suo posto"
    return dal_comando(argv, (registri or sistema.cartella_registri()) / REGISTRO, fermo, _su_oracle, __doc__)


if __name__ == "__main__":
    sys.exit(main())
