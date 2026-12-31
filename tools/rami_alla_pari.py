"""Porta alla pari con sviluppo un ramo rimasto indietro, subito prima del suo giro pubblico, senza Claude (ordine O31).

Non si lancia da solo: lo chiama tools/giri_da_soli.py per una richiesta pronta che sta per partire. Il ramo si aggiorna solo
se è un `ai/…` indietro, senza scontri, fermo da un'ora e senza l'etichetta «in lavorazione». Se no il giro parte come prima.
Lo fa solo la macchina Oracle, con l'aiutante delle richieste (scelta di Titolare del 31/12/2026): il Mac no.

L'unione la fa GitHub, con il suo comando «aggiorna il ramo della richiesta» (`pulls/<numero>/update-branch`): sa solo unire la
base nel ramo, quindi da qui non si può riscrivere la storia, forzare o mandare altro codice. Gli si dice la punta che
abbiamo guardato (`expected_head_sha`): se intanto è arrivato altro lavoro, rifiuta. GitHub non conosce `merge=union` di
.gitattributes: se due lavori aggiungono righe allo stesso foglio lui vede uno scontro e rifiuta. Allora il giro parte com'è.
Dopo, git controlla che nel salvataggio nuovo ci siano solo il lavoro già riletto e sviluppo: stessi file di
`git merge-tree`. Solo così la «pronta» vale ancora e l'etichetta passa al salvataggio nuovo. Se non torna, serve il controllore.
Un attimo prima si rilegge da GitHub: se intanto la «pronta» è stata tolta non si rimette, e il giro non parte.

Con uno scontro il ramo non si tocca e sulla richiesta si scrive che serve Claude.
I rami aggiornati e non ancora controllati stanno in un foglio accanto al registro dei giri: se ci si ferma a metà,
finisce il giro dopo.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path
from typing import Any

from tools import controlli_pubblici, esito_giro, giri_da_soli, prova_da_sola, riferimento_git, verde_per_unire
from tools.allinea_copia import leggi_json, scrivi_json
from tools.verde_per_unire import BASE, PRIVATO, NonLetto

QUIETE = 3600  # secondi senza salvataggi: prima, qualcuno potrebbe starci ancora lavorando
IN_LAVORAZIONE = "in lavorazione"
PROVE, PASSO = 5, 3  # GitHub risponde subito e unisce qualche secondo dopo
ASPETTO = "ho chiesto a GitHub di portare il ramo alla pari e non ha ancora finito: guardo al prossimo giro"

_aspetta = time.sleep


def _foglio(giro: giri_da_soli.Giro) -> Path:
    return giro.registro.with_suffix(".alla-pari.json")


def _segna(giro: giri_da_soli.Giro, numero: int, prima: str | None) -> None:
    """Ricorda la punta riletta di un ramo che si sta aggiornando; None: finito."""
    foglio = _foglio(giro)
    voci = leggi_json(foglio)
    voci.pop(str(numero), None)
    if prima:
        voci[str(numero)] = prima
    scrivi_json(foglio, voci)


def _punte(giro: giri_da_soli.Giro, ramo: str) -> tuple[str, str]:
    """Le punte di adesso, prese da GitHub: quella di sviluppo e quella del ramo."""
    sviluppo = giri_da_soli._aggiorna(giro.casa, ramo)
    return sviluppo, verde_per_unire._git_riuscito(giro.casa, "rev-parse", "--verify", f"refs/remotes/origin/{ramo}^{{commit}}")


def _dentro(casa: Path, vecchio: str, nuovo: str) -> bool:
    """Vero se `nuovo` contiene già `vecchio`."""
    codice = verde_per_unire._git(casa, "merge-base", "--is-ancestor", vecchio, nuovo).returncode
    if codice not in (0, 1):
        raise NonLetto("git non sa dire se il ramo è indietro")
    return codice == 0


def _unione(casa: Path, ramo: str, sviluppo: str) -> str | None:
    """I file che vengono unendo sviluppo nel ramo (l'albero di git); None se c'è uno scontro."""
    fatto = verde_per_unire._git(casa, "merge-tree", "--write-tree", ramo, sviluppo)
    if fatto.returncode not in (0, 1) or not fatto.stdout.strip():  # esce 1 anche quando un salvataggio non c'è
        raise NonLetto(f"git merge-tree non riuscito: {verde_per_unire._coda(fatto.stderr)}")
    return fatto.stdout.split()[0] if fatto.returncode == 0 else None


def _solo_sviluppo_in_piu(casa: Path, prima: str, punta: str, sviluppo: str) -> bool:
    """Vero se `punta` è l'unione normale di `prima` con un salvataggio di sviluppo, e i file sono quelli di merge-tree."""
    genitori = verde_per_unire._git_riuscito(casa, "rev-list", "--parents", "--max-count=1", punta).split()[1:]
    return (len(genitori) == 2 and genitori[0] == prima and _dentro(casa, genitori[1], sviluppo)
            and verde_per_unire._git_riuscito(casa, "rev-parse", f"{punta}^{{tree}}") == _unione(casa, prima, genitori[1]))


def _manda(giro: giri_da_soli.Giro, metodo: str, percorso: str, dati: dict[str, Any]) -> str | None:
    """Una scrittura con `gh api`: None se è andata, se no il motivo di GitHub. Senza risposta non si sa: NonLetto."""
    try:
        fatto = giro.esegui(["gh", "api", "-X", metodo, f"repos/{PRIVATO}/{percorso}", "--input", "-"], input=json.dumps(dati),
                            capture_output=True, text=True, timeout=verde_per_unire.ATTESA_GH, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        raise NonLetto(f"gh non ha risposto ({type(errore).__name__})") from errore
    return None if fatto.returncode == 0 else verde_per_unire._coda(fatto.stderr) or "nessun motivo"


def _perche_non_si_tocca(giro: giri_da_soli.Giro, numero: int, scheda: dict[str, Any]) -> str | None:
    if not controlli_pubblici.RAMO_SESSIONE.fullmatch(scheda["ramo"]):
        return "non è il ramo di una sessione"
    if any(nome.casefold() == IN_LAVORAZIONE for nome in scheda["etichette"]):
        return f"ha l'etichetta «{IN_LAVORAZIONE}»"
    arrivato = esito_giro._arrivato(verde_per_unire.richiesta(numero, giro.esegui), giro.esegui)
    return "c'è un salvataggio nell'ultima ora" if giro.adesso - arrivato.timestamp() < QUIETE else None


def _scontro(giro: giri_da_soli.Giro, numero: int, scheda: dict[str, Any]) -> str:
    voce = {"sha": scheda["sha"], "ramo": scheda["ramo"], "fermo": True}
    giri_da_soli._da_scrivere(voce, "scontro", (
        f"**Serve Claude: questo ramo è indietro e si scontra con `{BASE}`.** Le stesse righe sono cambiate da tutte e due le "
        "parti. Non ho toccato il ramo e il giro non è partito: va unito a mano, poi il controllore lo riguarda."))
    giro.voci[str(numero)] = voce
    giro.salva()
    return f"il ramo si scontra con {BASE}, serve Claude"


def _ancora_pronta(giro: giri_da_soli.Giro, numero: int, prima: str, punta: str) -> bool:
    """Vero se la «pronta» c'è ancora, riletta adesso: mentre GitHub univa, il controllore può averla tolta."""
    try:
        nomi = {voce["name"] for voce in verde_per_unire._json(giro.esegui, f"repos/{PRIVATO}/pulls/{numero}")["labels"]}
    except (KeyError, TypeError) as errore:
        raise NonLetto("GitHub ha risposto sulle etichette in un modo che non capisco") from errore
    return any(prova_da_sola.e_pronta({"sha": sha, "etichette": nomi}) for sha in (prima, punta))


def _controlla(giro: giri_da_soli.Giro, numero: int, scheda: dict[str, Any], prima: str, punta: str, sviluppo: str) -> bool:
    """Guarda il salvataggio fatto da GitHub, lo dice sulla richiesta e sposta la «pronta». Vero se vale ancora."""
    buono = _solo_sviluppo_in_piu(giro.casa, prima, punta, sviluppo)
    if buono and not _ancora_pronta(giro, numero, prima, punta):
        _segna(giro, numero, None)
        giro.di(f"{numero}: ramo portato alla pari, ma intanto la «pronta» è stata tolta: non la rimetto.")
        return False
    etichetta = f"pronta-{punta[:8]}"
    testo = (f"**Ho portato il ramo alla pari con `{BASE}`.** Non c'erano scontri. Ho controllato: ci sono solo il lavoro già riletto "
             f"({prima[:8]}) e `{BASE}`. La «pronta» vale ancora, l'etichetta nuova è `{etichetta}`." if buono else
             f"**Serve il controllore.** Il ramo è cambiato mentre lo portavo alla pari con `{BASE}`: dentro non ci sono solo il lavoro già "
             f"riletto ({prima[:8]}) e `{BASE}`. La «pronta» non vale più.")
    giri_da_soli._scrivi_commento(numero, {"sha": punta, "esito": "alla-pari", "testo": testo}, giro.esegui, giro.dove)
    if buono:
        if motivo := _manda(giro, "POST", f"issues/{numero}/labels", {"labels": [etichetta]}):
            raise NonLetto(f"GitHub non ha preso l'etichetta {etichetta}: {motivo}")
        scheda.update(sha=punta, etichette=scheda["etichette"] | {etichetta})
    _segna(giro, numero, None)
    giro.di(f"{numero}: " + (f"ramo portato alla pari con {BASE} ({punta[:8]})." if buono else "il ramo è cambiato, serve il controllore."))
    return buono


def finisci(giro: giri_da_soli.Giro, richieste: dict[int, dict[str, Any]], solo: int | None = None) -> None:
    """I rami aggiornati in un giro che non è arrivato in fondo: si controllano adesso."""
    for chiave, prima in leggi_json(_foglio(giro)).items():
        numero = int(chiave)
        if solo not in (None, numero):
            continue
        scheda = richieste.get(numero)
        if scheda is None or scheda["sha"] == prima:  # chiusa, o GitHub non ha fatto niente: si riparte da capo
            _segna(giro, numero, None)
            continue
        try:
            sviluppo, punta = _punte(giro, scheda["ramo"])
            _controlla(giro, numero, scheda, prima, punta, sviluppo)
        except NonLetto as errore:
            giro.di(f"{numero}: {errore}. Riprovo al prossimo giro.", guaio=True)


def prima_del_giro(giro: giri_da_soli.Giro, numero: int, scheda: dict[str, Any]) -> str | None:
    """Aggiorna il ramo se si può. None: il giro può partire, su `scheda["sha"]`. Se no, perché adesso non deve partire."""
    if giro.mac:
        return None
    ramo, prima = riferimento_git.sicuro(scheda["ramo"]), scheda["sha"]
    try:
        sviluppo, punta = _punte(giro, ramo)
        if punta != prima or _dentro(giro.casa, sviluppo, prima):
            return None
        if _unione(giro.casa, prima, sviluppo) is None:
            return _scontro(giro, numero, scheda)
        motivo = _perche_non_si_tocca(giro, numero, scheda)
    except NonLetto as errore:
        motivo = str(errore)
    if motivo:
        giro.di(f"{numero}: è indietro ma non lo aggiorno: {motivo}.")
        return None
    _segna(giro, numero, prima)  # prima di chiedere: se la macchina si spegne adesso, il giro dopo controlla lo stesso
    if motivo := _manda(giro, "PUT", f"pulls/{numero}/update-branch", {"expected_head_sha": prima}):
        _segna(giro, numero, None)
        giro.di(f"{numero}: GitHub non aggiorna il ramo ({motivo}).")
        return None
    for _ in range(PROVE):
        sviluppo, punta = _punte(giro, ramo)
        if punta != prima:
            return None if _controlla(giro, numero, scheda, prima, punta, sviluppo) else "serve di nuovo il controllore"
        _aspetta(PASSO)
    return ASPETTO
