"""La macchina Oracle lancia da sola i giri pubblici delle richieste e scrive com'è andata, senza Claude (ordine O24).

    python -m tools.giri_da_soli                  # un giro intero; lo lancia ogni 10 minuti il servizio
    python -m tools.giri_da_soli --solo <numero>  # guarda una richiesta sola

Scelta di Titolare del 29/12/2026 («ah no lancia da solo»): non serve il suo «vai». Tutte le altre protezioni restano:
l'invio passa da `controlli_pubblici` e `giri_da_oracle` (parole private, chiavi, allarme, soli rami casa/…) e qui non se
ne scavalca nessuna. A ogni giro:
1. legge i giri lanciati da almeno mezz'ora, una volta, e scrive UN commento sulla richiesta (tools/esito_giro.py);
2. se l'allarme tace, lancia i giri delle richieste aperte con un salvataggio nuovo.
Non parte: con l'allarme acceso; con già 3 giri insieme; se il lavoro cambia .github/workflows; se la richiesta ha
l'etichetta `giro-mac` (la fa il Mac); se su quel ramo sta già girando un giro; se il main della copia è indietro e
`giri_da_oracle` non sa ancora farne a meno (ordine O23). Le richieste che arrivano da una copia di altri non si guardano.

Quello che ha lanciato lo ricorda in `ai-software-house-giri.json`, nella cartella dei registri.
"""
from __future__ import annotations

import fcntl
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tools import aiutante_richieste, controlli_pubblici, esito_giro, giri_da_oracle, pubblico_giro, sistema, verde_per_unire
from tools.allinea_copia import leggi_json, scrivi_json
from tools.verde_per_unire import BASE, COPIA, PRIVATO, NonLetto

REGISTRO = "ai-software-house-giri.json"
INSIEME = 3  # giri nello stesso momento, contando anche quelli del Mac (Titolare: «senza farla andare in crash»)
ETICHETTA_MAC = "giro-mac"
CONTROLLI = ".github/workflows/"
PRIMA_DI_LEGGERE = 30 * 60  # secondi: un giro ne dura 20-25
TROPPO = 3 * 3600  # dopo tre ore senza fine lo si dice, e basta
APPENA_PARTITO = 5 * 60  # GitHub può non mostrare subito un giro appena mandato
TENTATIVI = 6  # dopo un'ora di «non parte» lo si dice sulla richiesta
FILE_PER_PAGINA, PAGINE = 100, 30  # GitHub non elenca più di 3000 file
MAI = "NON inviato"  # così cominciano i no dello scanner: rilanciare lo stesso salvataggio non cambia niente


@dataclass
class Giro:
    """Un giro del programmino: che cosa ha in mano e che cosa ha detto."""

    esegui: Callable
    registro: Path
    adesso: float
    lancia: Callable = controlli_pubblici.per_ramo
    allarme: Callable = giri_da_oracle.sorveglia
    dette: list[str] = field(default_factory=list)
    guai: bool = False

    def __post_init__(self) -> None:
        self.voci: dict[str, dict[str, Any]] = leggi_json(self.registro)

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
                      "etichette": {voce["name"] for voce in pr["labels"]}}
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

def _scrivi_commento(numero: int, voce: dict[str, Any], esegui: Callable) -> None:
    """Un commento solo per salvataggio e per esito: se c'è già (il registro può perdersi) non se ne scrive un altro."""
    segno = f"<!-- giri-da-soli {voce['sha']} {voce['esito']} -->"
    percorso = f"repos/{PRIVATO}/issues/{numero}/comments"
    if any(segno in str(gia.get("body")) for gia in esito_giro._elenco(esegui, f"{percorso}?per_page=100")):
        return
    testo = (f"{segno}\n{voce['testo']}\n\n_Salvataggio {voce['sha'][:8]}, unito a {BASE} di quel momento. "
             "Scritto da un programmino sulla macchina Oracle, senza Claude._")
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
                _scrivi_commento(numero, voce, giro.esegui)
                voce["scritto"] = True
        except NonLetto as errore:
            giro.di(f"{numero}: {errore}. Riprovo al prossimo giro.", guaio=True)
        giro.salva()
    giro.salva()


# --- 2. lanciare --------------------------------------------------------------------------------------------------

def perche_no(numero: int, scheda: dict[str, Any], occupati: set[str], esegui: Callable) -> str | None:
    """Il motivo per cui questa richiesta non si lancia adesso; None se si può."""
    if ETICHETTA_MAC in scheda["etichette"]:
        return "ha l'etichetta giro-mac, la fa il Mac"
    if controlli_pubblici.ramo_copia(scheda["ramo"]) in occupati:
        return "su questo ramo sta già girando un giro"
    if len(occupati) >= INSIEME:
        return f"ci sono già {len(occupati)} giri insieme, aspetta"
    if cambia_i_controlli(numero, esegui):
        return "cambia i controlli di GitHub, il suo giro lo fa solo il Mac"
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
    # O23: con quell'ordine in `giri_da_oracle` c'è MainIndietro e il giro sa andare avanti da solo, senza un verde sbagliato
    if not hasattr(giri_da_oracle, "MainIndietro") and esito_giro.main_indietro(giro.esegui):
        return "il main della copia pubblica è indietro: aspetto che il Mac lo aggiorni"
    return None


def lancia(giro: Giro, richieste: dict[int, dict[str, Any]]) -> None:
    nuove = [numero for numero in sorted(richieste) if "commit" not in (voce := giro.voci.get(str(numero), {})) and not voce.get("fermo")]
    if not nuove:
        return
    if motivo := _fermo_per_tutti(giro):
        giro.di(f"Non lancio niente: {motivo}.", guaio=motivo.startswith("allarme"))
        return
    occupati = in_corso(giro.esegui) | {controlli_pubblici.ramo_copia(voce["ramo"]) for voce in giro.voci.values()
                                        if giro.adesso - voce.get("lanciato", 0) < APPENA_PARTITO}
    for numero in nuove:
        try:
            if motivo := perche_no(numero, richieste[numero], occupati, giro.esegui):
                giro.di(f"{numero}: non lancio, {motivo}.")
            elif _lancia_una(giro, numero, richieste[numero]):
                occupati.add(controlli_pubblici.ramo_copia(richieste[numero]["ramo"]))
        except (NonLetto, RuntimeError, OSError, subprocess.SubprocessError) as errore:
            giro.di(f"{numero}: {errore}. Riprovo al prossimo giro.", guaio=True)


# --- riga di comando ----------------------------------------------------------------------------------------------

def un_giro(giro: Giro, solo: int | None = None) -> None:
    richieste = aperte(giro.esegui, solo)
    leggi_e_scrivi(giro, richieste, solo)
    lancia(giro, richieste)
    leggi_e_scrivi(giro, richieste, solo)  # chi non è partito lo si dice subito


def _numero(argv: list[str]) -> int | None:
    if not argv:
        return None
    if len(argv) == 2 and argv[0] == "--solo" and re.fullmatch(r"[0-9]{1,9}", argv[1]):
        return int(argv[1])
    raise ValueError


def main(argv: list[str] | None = None, registri: Path | None = None) -> int:
    try:
        solo = _numero(sys.argv[1:] if argv is None else argv)
    except ValueError:
        print(__doc__, file=sys.stderr)
        return 2
    ora = time.strftime("%Y-%m-%d %H:%M:%S")
    if not giri_da_oracle.pronto():
        print(f"{ora} NON FATTO: i giri da soli partono solo dalla macchina Oracle, con l'aiutante dei giri al suo posto.")
        return 1
    registro = (registri or sistema.cartella_registri()) / REGISTRO
    with open(registro.with_suffix(".blocco"), "w", encoding="utf-8") as blocco:
        try:
            fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print(f"{ora} Un altro giro è già in corso.")
            return 0
        try:
            with aiutante_richieste.collegato() as esegui:
                giro = Giro(esegui, registro, time.time())
                un_giro(giro, solo)
        except (giri_da_oracle.NonPronto, NonLetto) as errore:
            print(f"{ora} NON FATTO: {errore}.")
            return 1
    for riga in giro.dette or ["Niente da fare."]:
        print(f"{ora} {riga}")
    return 1 if giro.guai else 0


if __name__ == "__main__":
    sys.exit(main())
