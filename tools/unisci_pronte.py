"""Il Mac unisce da solo in `sviluppo` le richieste già pronte e già provate, senza Claude (ordine O37).

    python -m tools.unisci_pronte                  # un giro corto; lo lancia ogni 10 minuti il servizio
    python -m tools.unisci_pronte --solo <numero>  # solo questa, e quelle provate insieme a lei

Non resta acceso ad aspettare: guarda, unisce quello che può, esce. Quello che oggi non si può si riguarda al giro dopo.
Una richiesta si unisce solo se tutto questo è vero nello stesso momento. Un dubbio = non si unisce, e si dice perché:
1. ha l'etichetta `pronta-<inizio dell'ultimo salvataggio>`, che si mette DOPO aver letto i file protetti; non è riservata;
2. il giro pubblico nato dopo quel salvataggio è verde sugli stessi file, con Sonar a 0 segnalazioni e il 100%;
3. la prova di unione della macchina Oracle (tools/prova_da_sola.py) è verde, e rifacendo l'unione adesso, sullo `sviluppo`
   di adesso, vengono proprio gli stessi file (lo stesso albero). Le richieste provate insieme si uniscono insieme;
4. in `sviluppo` aspettano `main` meno di 3 lavori (Titolare, 29/12/2026): se no si aspetta che arrivino.
Non parte con la casa ferma (tools/ferma_tutto.py) né con il blocco di Sonar. Mai `main`, mai forzando.

Un gruppo per giro, con un invio solo: o entrano tutte o nessuna. Prima dell'invio si scrive che cosa si sta mandando: se il
computer si spegne a metà, il giro dopo guarda se è arrivato, e non lo rifà. Quello che ha unito resta in
`ai-software-house-unisci.json`, nella cartella dei registri, alla voce `unite`. Che lo script sia vivo lo guarda un altro
servizio (tools/guardia_unisci.py). Il file degli ordini non lo tocca.

Per ora solo sul Mac, con il suo `gh`. Sulla macchina Oracle si rifiuta: serve prima il trasloco, con il controllo di sicurezza.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tools import (
    esito_giro,
    ferma_tutto,
    giri_da_soli,
    notifica_mac,
    promozione_allinea,
    promuovi,
    prova_da_sola,
    sistema,
    titoli_pubblici,
    verde_per_unire,
)
from tools.allinea_copia import chi_lavora, leggi_json, scrivi_json
from tools.giri_da_soli import Giro
from tools.verde_per_unire import BASE, PRIVATO, NonLetto, _git, _git_riuscito

REGISTRO = "ai-software-house-unisci.json"
BATTITO = "ai-software-house-unisci-battito.json"  # quando è finito l'ultimo giro e quanti di fila sono andati male
AIUTANTE = "casa-richieste-gian1191[bot]"  # solo lui scrive gli esiti della macchina Oracle (tools/aiutante_richieste.py)
IN_ATTESA = 3  # lavori in sviluppo non ancora in main: da qui in su si aspetta
RICORDATE = 50
FIRMA = ("-c", "user.name=unioni-da-sole", "-c", "user.email=unioni-da-sole@example.invalid")
_PROMOSSO = re.compile(r"Promozione da sviluppo ([0-9a-f]{7,40})\b")
_ESITO = re.compile(r"prova di unione: exit 0, albero ([0-9a-f]{40})")
_INSIEME = re.compile(r"^- provate insieme, in quest'ordine: ([0-9]+(?:, [0-9]+)+)\. ", re.MULTILINE)
_ROSSE_QUI = re.compile(r"\*\*Prove del(?:la macchina Oracle| Mac): (?:rosse|non eseguite)")


class Aspetta(Exception):
    """Adesso no, ma può passare da solo: resta nel registro."""


class NonUnisco(Exception):
    """Da solo non passa, serve qualcuno: si scrive una volta anche sulla richiesta."""


@dataclass(frozen=True)
class Pronta:
    numero: int
    ramo: str
    sha: str
    titolo: str
    link: str
    albero: str
    insieme: tuple[int, ...]  # con chi è stata provata, in ordine; c'è anche lei


# --- dove e quando si può -----------------------------------------------------------------------------------------

def perche_non_qui(sotto_prova: Callable[[], bool] = notifica_mac.sotto_prova, casa: Path = verde_per_unire.CASA) -> str | None:
    """Un computer solo, e oggi è il Mac. Dentro le prove non parte mai."""
    if sistema.nome() != "mac":
        return ("su questa macchina le unioni da sole non partono: prima serve il trasloco, con il controllo di sicurezza "
                "dell'ordine O08 superato")
    if chi_lavora(casa) != "mac":
        return "adesso la casa lavora sull'altra macchina: da qui non unisco"
    return "qui dentro girano le prove" if sotto_prova() else None


def _casa_ferma(casa: Path) -> str | None:
    if ferma_tutto.ferma(casa / "runs"):
        return "la casa è ferma con l'interruttore di emergenza"
    if (casa / "runs" / "sonar-blocco.txt").exists():
        return "Sonar su main è peggiorato (runs/sonar-blocco.txt)"
    return None


# --- git ----------------------------------------------------------------------------------------------------------

def _aggiorna(casa: Path, rami: list[str]) -> str:
    """Prende da GitHub main, sviluppo e quei rami; dà lo sviluppo di adesso."""
    for ramo in ("main", BASE, *rami):
        sviluppo = giri_da_soli._aggiorna(casa, ramo)
    return sviluppo


def _contiene(casa: Path, commit: str, dentro: str) -> bool:
    fatto = _git(casa, "merge-base", "--is-ancestor", commit, dentro)
    if fatto.returncode not in (0, 1):
        raise NonLetto(f"git non sa dire se {commit[:8]} è già in {BASE}")
    return fatto.returncode == 0


def in_attesa(casa: Path, sviluppo: str) -> int:
    """Quanti lavori in sviluppo aspettano main. Chi non porta file di main non conta: farebbe aspettare per sempre."""
    trovato = _PROMOSSO.match(_git_riuscito(casa, "log", "-1", "--format=%s", "refs/remotes/origin/main"))
    if not trovato:
        raise NonLetto("non capisco fin dove è arrivato main")
    regole = promuovi.leggi_regole(_git_riuscito(casa, "show", f"{sviluppo}:{promuovi.MANIFESTO}"))
    quanti = 0
    for commit in _git_riuscito(casa, "rev-list", "--first-parent", f"{trovato[1]}..{sviluppo}").split():
        cambiati = _git_riuscito(casa, "diff", "--name-only", "--no-renames", "-z", f"{commit}^1", commit).split("\0")
        quanti += any(nome and promuovi.e_di_produzione(nome, *regole) for nome in cambiati)
    return quanti


# --- una richiesta ------------------------------------------------------------------------------------------------

def _commenti(numero: int, esegui: Callable) -> list[dict[str, Any]]:
    tutti: list[dict[str, Any]] = []
    for pagina in range(1, giri_da_soli.PAGINE + 1):
        nuovi = esito_giro._elenco(esegui, f"repos/{PRIVATO}/issues/{numero}/comments?per_page=100&page={pagina}")
        tutti += nuovi
        if len(nuovi) < 100:
            return tutti
    raise NonLetto(f"la richiesta {numero} ha troppi commenti")


def leggi_prova(commenti: list[dict[str, Any]], numero: int, sha: str) -> tuple[str, tuple[int, ...]]:
    """(albero, richieste provate insieme) dell'ultima prova di unione di questo salvataggio.

    Vale solo quello che ha scritto l'aiutante, e solo sopra il registro: quello che c'è sotto lo stampa il codice provato."""
    testi = [str(voce.get("body")) for voce in commenti if (voce.get("user") or {}).get("login") == AIUTANTE]
    prove = [testo for testo in testi if testo.startswith(f"<!-- giri-da-soli {sha} prova-unione-")]
    if not prove:
        raise Aspetta("la prova di unione di questo salvataggio non c'è ancora")
    if any(testo.startswith(f"<!-- giri-da-soli {sha} prove") and _ROSSE_QUI.search(testo)
           for testo in (str(voce.get("body")) for voce in commenti)):
        raise Aspetta("le prove che GitHub non può fare non sono verdi")
    foglio = prove[-1].partition("Ultime righe del registro:")[0]
    righe = foglio.splitlines()
    esito = [trovato for riga in righe if (trovato := _ESITO.fullmatch(riga))]
    if righe[1:2] != ["**Prova di unione: verde.**"] or len(esito) != 1:
        raise Aspetta("l'ultima prova di unione non è verde")
    gruppo = _INSIEME.search(foglio)
    insieme = tuple(int(uno) for uno in gruppo[1].split(", ")) if gruppo else (numero,)
    if numero not in insieme or len(set(insieme)) != len(insieme):
        raise Aspetta("non capisco quali richieste ha provato la macchina Oracle")
    return esito[0][1], insieme


def _giro_verde(giro: Giro, chiesta: verde_per_unire.Richiesta) -> str:
    """Il link del giro pubblico verde di questo salvataggio."""
    trovato = esito_giro._giro_di(chiesta, None, giro.esegui)
    if trovato is None:
        raise Aspetta("il giro pubblico di questo salvataggio non c'è ancora")
    lettura = esito_giro._giudizio(*trovato, giro.esegui)
    if lettura.stato != esito_giro.VERDE or lettura.voto is None:
        raise Aspetta(f"il giro pubblico non è verde. {lettura.frase}")
    if lettura.voto.copertura != 100:
        raise NonUnisco("Sonar non dice 100% di righe nuove provate")
    if not giri_da_soli._stessi_file(giro, chiesta, verde_per_unire._sha(trovato[1].get("head_sha"), "il commit del giro")):
        raise NonUnisco("il giro pubblico ha provato file diversi da quelli di questa richiesta")
    return lettura.link


def guarda(giro: Giro, numero: int, scheda: dict[str, Any], sviluppo: str) -> Pronta:
    if not isinstance(scheda["titolo"], str) or "riservat" in scheda["titolo"].lower() or titoli_pubblici.riservato(scheda["titolo"]):
        raise Aspetta("è riservata: si unisce a mano")
    if _contiene(giro.casa, scheda["sha"], sviluppo):
        raise Aspetta(f"è già dentro {BASE}")
    chiesta = verde_per_unire.richiesta(numero, giro.esegui)
    if chiesta.testa != scheda["sha"]:
        raise Aspetta("è arrivato altro lavoro proprio adesso")
    link = _giro_verde(giro, chiesta)
    albero, insieme = leggi_prova(_commenti(numero, giro.esegui), numero, chiesta.testa)
    return Pronta(numero, chiesta.ramo, chiesta.testa, scheda["titolo"], link, albero, insieme)


# --- il gruppo ----------------------------------------------------------------------------------------------------

def _gruppo(una: Pronta, buone: dict[int, Pronta], aperte: dict[int, dict[str, Any]]) -> list[Pronta]:
    """Le richieste provate insieme a questa, nell'ordine della prova: tutte pronte, e tutte con la stessa prova."""
    for altra in una.insieme:
        if altra in buone and (buone[altra].albero, buone[altra].insieme) == (una.albero, una.insieme):
            continue
        motivo = f"è stata provata insieme alla {altra}, che adesso non è pronta con quella stessa prova"
        raise Aspetta(motivo) if altra in aperte else NonUnisco(motivo)
    return [buone[altra] for altra in una.insieme]


def costruisci(casa: Path, gruppo: list[Pronta], sviluppo: str) -> str:
    """Il commit che mette quelle richieste una sopra l'altra su `sviluppo`. L'albero deve essere quello provato."""
    cima, numeri = sviluppo, ", ".join(str(una.numero) for una in gruppo)
    for una in gruppo:
        unione = _git(casa, "merge-tree", "--write-tree", cima, una.sha)
        if unione.returncode != 0:
            raise NonUnisco(f"adesso è in conflitto con {BASE}")
        testo = (f"Unisce la PR {una.numero}: {una.titolo}\n\nGiro pubblico verde, Sonar 0 segnalazioni e 100%: {una.link}\n"
                 f"Prova di unione verde sulla macchina Oracle ({numeri}), albero {una.albero[:8]}.\n"
                 "Unita da un programmino sul Mac, senza Claude (O37).")
        cima = _git_riuscito(casa, *FIRMA, "commit-tree", unione.stdout.split()[0], "-p", cima, "-p", una.sha, "-m", testo)
    if _git_riuscito(casa, "rev-parse", f"{cima}^{{tree}}") != gruppo[-1].albero:
        raise NonUnisco(f"{BASE} è cambiato dopo la prova di unione: i file uniti adesso non sono quelli provati. Serve una prova "
                        "nuova: togli l'etichetta `pronta-…`, aspetta dieci minuti e rimettila")
    return cima


def _ancora_pronte(giro: Giro, gruppo: list[Pronta]) -> None:
    """Un attimo prima dell'invio: stesse punte, stesse etichette, casa accesa."""
    adesso = giri_da_soli.aperte(giro.esegui)
    for una in gruppo:
        scheda = adesso.get(una.numero)
        if not scheda or (scheda["sha"], scheda["titolo"]) != (una.sha, una.titolo) or not prova_da_sola.e_pronta(scheda):
            raise Aspetta(f"la {una.numero} è cambiata proprio adesso")
    if motivo := _casa_ferma(giro.casa):
        raise Aspetta(motivo)


def _invia(giro: Giro, gruppo: list[Pronta], nuovo: str) -> None:
    """Un invio solo, in avanti: se `sviluppo` si è mosso GitHub rifiuta. Passa dal git di sempre, con il suo pre-push."""
    voci: dict[str, Any] = giro.voci
    voci["in_corso"] = {"commit": nuovo, "quando": int(giro.adesso), "richieste": [
        {"numero": una.numero, "sha": una.sha, "link": una.link, "albero": una.albero} for una in gruppo]}
    giro.salva()
    promozione_allinea._git(giro.casa, ["push", "-q", "origin", f"{nuovo}:refs/heads/{BASE}"])  # com'è andata lo dice GitHub, qui sotto
    chiudi(giro)


def chiudi(giro: Giro) -> None:
    """Se c'era un invio, guarda su GitHub se è arrivato. Vale anche per quello di un giro spento a metà."""
    voci: dict[str, Any] = giro.voci
    if mandato := voci.get("in_corso"):
        arrivato = _contiene(giro.casa, mandato["commit"], _aggiorna(giro.casa, []))
        numeri = ", ".join(str(una["numero"]) for una in mandato["richieste"])
        if arrivato:
            nuove = [una | {"commit": mandato["commit"], "quando": mandato["quando"], "detto": False} for una in mandato["richieste"]]
            voci["unite"] = [*voci.get("unite", []), *nuove][-RICORDATE:]
            giro.di(f"{numeri}: unite in {BASE} ({mandato['commit'][:8]}).")
        else:
            giro.di(f"{numeri}: GitHub non ha preso l'unione. Riguardo tutto al prossimo giro.", guaio=True)
        del voci["in_corso"]
        giro.salva()
    for una in voci.get("unite", []):
        if not una["detto"]:
            _scrivi(giro, una["numero"], una["sha"], "unita", f"**Unita in `{BASE}`** ({una['commit'][:8]}).\n\nverde della copia "
                    f"pubblica: sì ({una['link']})\nSonar: 0 segnalazioni nuove\nprova di unione: verde, albero {una['albero']}")
            una["detto"] = True
            giro.salva()


# --- dire ---------------------------------------------------------------------------------------------------------

def _scrivi(giro: Giro, numero: int, sha: str, esito: str, testo: str) -> None:
    """Un commento solo per salvataggio e per esito."""
    segno = f"<!-- unisci-pronte {sha} {esito} -->"
    if any(segno in str(gia.get("body")) for gia in _commenti(numero, giro.esegui)):
        return
    corpo = f"{segno}\n{testo}\n\n_Salvataggio {sha[:8]}. Scritto da un programmino sul Mac, senza Claude._"
    try:
        fatto = giro.esegui(["gh", "api", "-X", "POST", f"repos/{PRIVATO}/issues/{numero}/comments", "--input", "-"],
                            input=json.dumps({"body": corpo}), capture_output=True, text=True, timeout=verde_per_unire.ATTESA_GH, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        raise NonLetto(f"gh non ha risposto ({type(errore).__name__})") from errore
    if fatto.returncode != 0:
        raise NonLetto(f"GitHub non ha preso il commento: {verde_per_unire._coda(fatto.stderr)}")


def _no(giro: Giro, numero: int, sha: str, perche: Aspetta | NonUnisco) -> None:
    giro.di(f"{numero}: non unisco, {perche}.")
    if isinstance(perche, NonUnisco):
        _scrivi(giro, numero, sha, "non-unita", f"**Non la unisco da solo.** Motivo: {perche}.")


# --- un giro ------------------------------------------------------------------------------------------------------

def un_giro(giro: Giro, solo: int | None = None) -> None:
    if motivo := _casa_ferma(giro.casa):
        giro.di(f"Non unisco niente: {motivo}.")
        return
    chiudi(giro)
    aperte = {numero: scheda for numero, scheda in giri_da_soli.aperte(giro.esegui).items() if prova_da_sola.e_pronta(scheda)}
    scelte = {numero: scheda for numero, scheda in aperte.items() if solo in (None, numero)}
    if not scelte:
        return
    sviluppo = _aggiorna(giro.casa, [scheda["ramo"] for scheda in aperte.values()])
    if (quanti := in_attesa(giro.casa, sviluppo)) >= IN_ATTESA:
        giro.di(f"Non unisco niente: {quanti} lavori aspettano già main. Quando arrivano unisco quelli pronti.")
        return
    buone: dict[int, Pronta] = {}
    for numero, scheda in sorted(aperte.items()):
        try:
            buone[numero] = guarda(giro, numero, scheda, sviluppo)
        except (Aspetta, NonUnisco) as perche:
            if numero in scelte:
                _no(giro, numero, scheda["sha"], perche)
        except (NonLetto, ValueError, OSError, subprocess.SubprocessError) as errore:  # le altre vanno avanti
            giro.di(f"{numero}: non unisco, non riesco a leggere: {errore}.", guaio=True)
    provate: set[int] = set()
    for una in sorted(buone.values(), key=lambda voce: (-len(voce.insieme), voce.numero)):  # prima i gruppi più grandi
        if una.numero in provate or una.numero not in scelte:
            continue
        gruppo = [una]
        try:
            gruppo = _gruppo(una, buone, aperte)
            provate.update(una.insieme)
            nuovo = costruisci(giro.casa, gruppo, sviluppo)
            _ancora_pronte(giro, gruppo)
        except (Aspetta, NonUnisco) as perche:
            for altra in gruppo:
                _no(giro, altra.numero, altra.sha, perche)
            continue
        _invia(giro, gruppo, nuovo)
        return  # un gruppo per giro: per gli altri adesso sviluppo è diverso


def batti(registro: Path, riuscito: bool, adesso: float) -> None:
    """Il segno per la guardia: un giro è finito, e quanti di fila sono andati male."""
    foglio = registro.with_name(BATTITO)
    falliti = 0 if riuscito else int(leggi_json(foglio).get("falliti") or 0) + 1
    scrivi_json(foglio, {"finito": adesso, "falliti": falliti})


def _qui(registro: Path, solo: int | None, esegui: Callable = subprocess.run) -> Giro:
    giro, riuscito = Giro(esegui, registro, time.time(), casa=verde_per_unire.CASA, mac=True), False
    try:
        un_giro(giro, solo)
        riuscito = not giro.guai
    finally:
        batti(registro, riuscito, time.time())
    return giro


def main(argv: list[str] | None = None, registri: Path | None = None) -> int:
    return giri_da_soli.dal_comando(argv, (registri or sistema.cartella_registri()) / REGISTRO, perche_non_qui(), _qui, __doc__)


if __name__ == "__main__":
    sys.exit(main())
