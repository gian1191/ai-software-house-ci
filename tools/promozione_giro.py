"""Promozione a giro: porta in main i file di produzione di sviluppo, al massimo una volta ogni 10 minuti e solo se sono cambiati.

Lavora solo quando la casa pubblica su sviluppo (interruttore in runs/ramo-base.txt). Con main come ramo base non fa niente.
Dopo due rossi uguali sugli stessi file si ferma (C113). Per riprovare a mano: python -m tools.promuovi --pubblica
"""

from __future__ import annotations

import contextlib
import math
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from pathlib import Path

from dotenv import dotenv_values

from tools import (ferma_tutto, promozione_ci, promozione_pr, promozione_pubblica, promozione_verifica, promuovi, sonar_conteggio,
                   sonar_copertura, workspace)
from tools.ramo_base import ramo_base

INTERVALLO = 600  # secondi tra due promozioni
SVILUPPO = "sviluppo"
PROMOZIONI = ("Promozione da sviluppo", "Promozione sviluppo")  # i commit che la promozione stessa lascia in main
FILE_ULTIMA = "promozione-ultima.txt"
FILE_ANTICIPATA = "promozione-prova-anticipata.txt"  # C112: solo «già provata prima del tempo», mai un esito
FILE_ROSSA = "promozione-prova-rossa.txt"  # C113: i fogli caduti sull'ultima coppia provata, mai un verde
RICORDO = re.compile(r"(\S+ \S+) (riprova|ferma)((?: tests\.test_\w+)+)", re.ASCII)
FOGLIO = re.compile(r"tests\.test_\w+", re.ASCII)
CADUTO = re.compile(r"\((?:tests|unittest\.loader\._FailedTest)\.(test_\w+)", re.ASCII)  # il secondo: il foglio non si importa
# Il tetto dell'attesa della copia quando le prove di qui sono già verdi: un suo giro dura 21-30 minuti (C113). Intanto
# le pulizie che vengono dopo aspettano. Se la copia diventa rossa si smette subito.
ATTESA_DOPO_PROVE = 30 * 60
RIPROVA = ".venv/bin/python -m tools.promuovi --pubblica"  # non guarda il ricordo: rifà tutto, con i soliti tre verdi
SEGNO = "promozione-in-corso"  # C115: un foglio per processo, con numero e ora. Fa SOLO aspettare la sentinella
SEGNO_VALE = 3 * 3600  # secondi: un segno più vecchio è rimasto lì, anche se quel numero di processo è di nuovo usato


def _ultima(cartella: Path) -> float:
    try:
        return float((Path(cartella) / "runs" / FILE_ULTIMA).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0.0


def _ricorda(cartella: Path, ora: float) -> None:
    percorso = Path(cartella) / "runs" / FILE_ULTIMA
    try:
        percorso.parent.mkdir(parents=True, exist_ok=True)
        percorso.write_text(f"{ora}\n", encoding="utf-8")
    except OSError:
        pass


@contextlib.contextmanager
def segno_in_corso(cartella: Path) -> Iterator[None]:
    """C115: finché la promozione lavora, in runs/ c'è il suo segno; si toglie anche se cade. Non dà mai un verde."""
    foglio = Path(cartella) / "runs" / f"{SEGNO}-{os.getpid()}.txt"
    try:
        foglio.parent.mkdir(parents=True, exist_ok=True)
        foglio.write_text(f"{os.getpid()} {time.time()}\n", encoding="utf-8")
    except OSError:
        pass  # senza segno la promozione va avanti come prima
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            foglio.unlink()


def _segno_vivo(foglio: Path) -> bool:
    try:
        if not foglio.is_file():
            return False
        numero, ora = foglio.read_text(encoding="utf-8").split()
        pid, eta = int(numero), time.time() - float(ora)
        if pid <= 0 or math.isnan(eta) or not -60 <= eta < SEGNO_VALE:
            return False
        os.kill(pid, 0)
    except PermissionError:
        return True  # il processo c'è, è di un altro utente
    except (OSError, ValueError, OverflowError):
        return False
    return True


def in_corso(cartella: Path) -> bool:
    """Vero se un processo vivo ha lasciato il segno. Segno vecchio, rovinato o di un processo morto: come se non ci fosse."""
    return any(_segno_vivo(f) for f in (Path(cartella) / "runs").glob(f"{SEGNO}-*.txt"))


def main_ha_lavoro_non_in_sviluppo(cartella: Path, esegui=subprocess.run) -> bool:
    """Vero se main ha commit che sviluppo non ha e che non sono promozioni: promuovere li cancellerebbe."""
    r = esegui(["git", "log", "origin/main", "--not", "origin/sviluppo", "--format=%s"],
               cwd=str(cartella), capture_output=True, text=True)
    if r.returncode != 0:
        return True  # nel dubbio non si promuove
    return any(riga and not riga.startswith(PROMOZIONI) for riga in r.stdout.splitlines())


def _scrivi_blocco(cartella: Path, testo: str) -> None:
    try:
        (Path(cartella) / "runs").mkdir(exist_ok=True)
        (Path(cartella) / "runs" / "sonar-blocco.txt").write_text(testo + "\n", encoding="utf-8")
    except OSError:
        pass


def sonar_dopo(cartella: Path, esegui=subprocess.run) -> str:
    """Dopo una promozione riuscita: aspetta l'analisi di main. Se Sonar peggiora scrive il blocco e lo dice."""
    if not (os.environ.get("SONAR_TOKEN") or dotenv_values(Path(cartella) / ".env").get("SONAR_TOKEN")):
        _scrivi_blocco(cartella, "Sonar non controllato dopo la promozione: manca SONAR_TOKEN (né nell'ambiente né in .env)")
        return "SONAR NON CONTROLLATO (manca SONAR_TOKEN): scritto il blocco, niente altre unioni finché non si controlla"
    esegui(["git", "fetch", "-q", "origin", "main"], cwd=str(cartella), capture_output=True, text=True)
    commit = esegui(["git", "rev-parse", "origin/main"], cwd=str(cartella), capture_output=True, text=True).stdout.strip()
    if not commit:
        return "Sonar non controllato (commit di main non trovato)"
    r = esegui([sys.executable, "-m", "tools.sonar_dopo_land", commit], cwd=str(cartella), capture_output=True, text=True)
    if r.returncode == 0:
        return "Sonar su main verde dopo la promozione"
    _scrivi_blocco(cartella, "Sonar peggiorato dopo la promozione in main: servono nuovi ordini di correzione prima di unire altro")
    return "SONAR PEGGIORATO dopo la promozione: scritto il blocco, niente altre unioni finché non si corregge"


def _niente_da_fare(cartella: Path, adesso: float, esegui, copia: bool) -> list[str]:
    """Le righe di chi si ferma prima di promuovere (niente da portare, o la PR di controllo appena aperta); vuota se si va avanti.

    C113: con la copia pubblica i controlli e Sonar si leggono dalla copia, non dalla PR appena aperta: non si aspetta."""
    try:
        serve = promuovi.da_promuovere()
    except RuntimeError:
        serve = True  # nel dubbio si comporta come prima
    if not serve:  # la PR di controllo Sonar non va aperta (e se c'è si chiude): sarebbe una PR vuota per sempre
        _ricorda(cartella, adesso)
        return [riga for riga in (promozione_pr.chiudi_inutili(cartella, esegui),
                                  "promozione: main è già uguale alla produzione di sviluppo: niente da promuovere") if riga]
    aperta = promozione_pr.assicura(cartella, esegui)
    return [aperta] if aperta and not copia else []


class RossoRicordato:
    """C113: dopo un rosso sulla stessa coppia (albero e commit di main) si riprovano prima i soli fogli caduti.

    Se uno cade ancora ci si ferma finché albero o main cambiano, o si riprova a mano (RIPROVA). Se passano, partono lo
    stesso TUTTE le prove. Il foglio in runs/ può solo far aspettare: il verde lo dà sempre e solo il giro intero.
    Un foglio rovinato, di un'altra coppia o con nomi che non sono fra le prove scelte vale come nessun foglio."""

    def __init__(self, cartella: Path, esegui=subprocess.run):
        self.cartella, self.esegui = Path(cartella), esegui
        self.foglio = self.cartella / "runs" / FILE_ROSSA

    def _leggi(self, coppia: tuple[str, str]) -> tuple[bool, set[str]]:
        """(vero se ci si deve fermare, fogli caduti) per questa coppia."""
        try:
            testo = self.foglio.read_text(encoding="utf-8", errors="replace") if self.foglio.is_file() else ""
        except OSError:
            return False, set()
        letto = RICORDO.fullmatch(testo.strip())
        if letto is None or letto[1] != " ".join(coppia):
            return False, set()
        return letto[2] == "ferma", set(letto[3].split())

    def _scrivi(self, coppia: tuple[str, str], ferma: bool, fogli: set[str]) -> None:
        try:
            self.foglio.parent.mkdir(parents=True, exist_ok=True)
            riga = [*coppia, "ferma" if ferma else "riprova", *sorted(fogli)]
            self.foglio.write_text(" ".join(riga) + "\n", encoding="utf-8")
        except OSError:
            pass  # senza ricordo si rifà tutto, come prima

    def prova(self, albero: str, coppia: tuple[str, str] | None, main: str = "origin/main") -> str | None:
        """Come `promozione_verifica.verifica`: None solo se TUTTE le prove scelte sono verdi adesso."""
        ferma, prima = self._leggi(coppia) if coppia else (False, set())
        if ferma:
            return ("le prove di questo computer sono cadute due volte sugli stessi file: non le rifaccio finché il codice "
                    f"non cambia ({', '.join(sorted(prima))}). Per riprovare a mano: {RIPROVA}")
        caduti: set[str] = set()

        def esegui(comando, *a, **k):
            if "tools.load_guard" not in comando:
                return self.esegui(comando, *a, **k)
            scelti = {p for p in comando if FOGLIO.fullmatch(p)}
            if soli := scelti & prima:
                print(f"Riprovo prima i fogli caduti l'altra volta: {', '.join(sorted(soli))}", flush=True)
                fatto = self.esegui([p for p in comando if p not in scelti - soli], *a, **k)
                if fatto.returncode != 0:
                    caduti.update(_fogli_caduti(fatto) & soli)
                    return fatto
                print("Adesso passano: rifaccio tutte le prove.", flush=True)
            fatto = self.esegui(comando, *a, **k)
            if fatto.returncode != 0:
                caduti.update(_fogli_caduti(fatto) & scelti)
            return fatto

        motivo = promozione_verifica.verifica(albero, self.cartella, esegui, main=main)
        if coppia and motivo and caduti:  # senza nomi (tempo finito, computer occupato) non c'è un rosso da ricordare
            self._scrivi(coppia, bool(caduti & prima), caduti | prima)
        return motivo


def _fogli_caduti(fatto: subprocess.CompletedProcess) -> set[str]:
    """I fogli di prove rossi in un rapporto di unittest, scritti come nel comando (tests.test_nome)."""
    rosse = promozione_verifica.prove_rosse(f"{fatto.stdout or ''}\n{fatto.stderr or ''}")
    return {f"tests.{foglio}" for riga in rosse for foglio in CADUTO.findall(riga)}


class ProveInsieme:
    """C112: mentre la copia pubblica fa i suoi controlli, questo computer fa le sue prove. In main serve il verde di tutti e due.

    Il verde delle prove resta SOLO nella memoria di questo programma: su disco non se ne scrive nessuno, perché un file
    in runs/ lo può scrivere anche un lavoro, e un verde finto salterebbe le prove. Finito il giro il verde è perso e si rifà.
    Vale solo per la stessa coppia: albero da promuovere e commit di main (le prove si scelgono dal confronto fra i due)."""

    def __init__(self, cartella: Path, esegui=subprocess.run):
        self.cartella, self.esegui = Path(cartella), esegui
        self._verde: tuple[str, str] | None = None
        self._rosso = RossoRicordato(self.cartella, esegui)

    def _coppia(self, albero: str) -> tuple[str, str] | None:
        r = workspace.lancia_git(self.cartella, "rev-parse", "--verify", "origin/main^{commit}", text=True)
        main = r.stdout.strip()
        return (albero, main) if r.returncode == 0 and main else None

    def _prima_volta(self, coppia: tuple[str, str]) -> bool:
        """Falso se questa coppia è già stata provata in anticipo: si torna alla strada di sempre, senza occupare di nuovo
        il computer. Il foglio può solo far aspettare: chi lo scrive a mano non salta nessuna prova."""
        foglio, riga = self.cartella / "runs" / FILE_ANTICIPATA, " ".join(coppia)
        try:
            if foglio.is_file() and foglio.read_text(encoding="utf-8", errors="replace").strip() == riga:
                return False
            foglio.parent.mkdir(parents=True, exist_ok=True)
            foglio.write_text(riga + "\n", encoding="utf-8")
        except OSError:
            return False
        return True

    def _copia(self, commit: str, attesa: float) -> tuple[str | None, bool]:
        """(motivo della copia, vero se i suoi controlli sono partiti e non ancora finiti)."""
        in_corso = False

        def esegui(*a, **k):
            nonlocal in_corso
            r = self.esegui(*a, **k)
            in_corso = (r.returncode == promozione_pubblica.IN_ATTESA
                        and promozione_pubblica.CANDIDATA.search(r.stdout or "") is not None)
            return r

        motivo = promozione_pubblica.motivo_ci(commit, attesa=attesa, esegui=esegui)
        return motivo, in_corso

    def ci(self, commit: str) -> str | None:
        """Il controllo della copia. Se è in corso, intanto partono le prove di qui; se è già rosso o bloccato, no."""
        motivo, in_corso = self._copia(commit, 0)
        if motivo is None or not in_corso:
            return motivo
        albero = promuovi.albero_filtrato(commit)
        coppia = self._coppia(albero)
        if coppia is None or not self._prima_volta(coppia):
            return motivo
        print("Prove su questo computer insieme ai controlli della copia pubblica.", flush=True)
        if rosso := self._rosso.prova(albero, coppia, main=coppia[1]):
            return rosso
        self._verde = coppia
        return self._copia(commit, ATTESA_DOPO_PROVE)[0]

    def verifica(self, albero: str) -> str | None:
        """Le prove prima di main: non si rifanno solo se questo stesso giro le ha già viste verdi sulla stessa coppia."""
        coppia = self._coppia(albero)
        if self._verde is not None and self._verde == coppia:
            print("Prove già verdi in questo giro sugli stessi file: non si rifanno.", flush=True)
            return None
        return self._rosso.prova(albero, coppia)


def _promuovi(cartella: Path, copia: bool) -> str:
    """La promozione vera, con i controlli della copia pubblica o con quelli di sempre."""
    ci: Callable[[str], str | None] = promozione_ci.motivo
    blocco: Callable[[str], str | None] = sonar_copertura.motivo_promozione
    insieme = ProveInsieme(cartella)
    if copia:  # se la copia è in corso, intanto si prova qui (C112); se non basta si riprova alla volta dopo
        ci, blocco = insieme.ci, promozione_pubblica.motivo_sonar
    return promuovi.promuovi(pubblica=True, verifica=insieme.verifica, ci=ci, blocco=blocco)


def passo(cartella: Path, ora: float | None = None, promuovi_fn=None, intervallo: int = INTERVALLO,
         esegui=subprocess.run) -> list[str]:
    """Le righe di esito, o niente se la promozione è spenta.

    S28: a ogni giro si guarda anche se su main c'è una segnalazione di sicurezza aperta. Non solo dopo una promozione:
    Sonar finisce di leggere main qualche minuto più tardi, quindi la trova il giro seguente."""
    if ramo_base() != SVILUPPO:
        return []
    if fermo := ferma_tutto.motivo(cartella / "runs"):
        return [f"promozione ferma: {fermo}"]
    return _promuovi_se_serve(cartella, ora, promuovi_fn, intervallo, esegui) + sonar_conteggio.avvisa_sicurezza(cartella)


def _promuovi_se_serve(cartella: Path, ora: float | None, promuovi_fn, intervallo: int, esegui) -> list[str]:
    adesso = time.time() if ora is None else ora
    if adesso - _ultima(cartella) < intervallo:
        return []
    if main_ha_lavoro_non_in_sviluppo(cartella, esegui):
        return ["promozione ferma: main ha commit che sviluppo non ha (porta sviluppo almeno al livello di main, poi riparte)"]
    copia = promozione_pubblica.attiva(cartella)
    if promuovi_fn is None and (fermo := _niente_da_fare(cartella, adesso, esegui, copia)):
        return fermo
    try:
        with segno_in_corso(cartella):
            esito = _promuovi(cartella, copia) if promuovi_fn is None else promuovi_fn(pubblica=True)
    except RuntimeError as errore:
        return [f"promozione in main non riuscita: {errore}"]
    _ricorda(cartella, adesso)
    righe = [f"promozione: {esito}"]
    if not copia and sonar_copertura.NON_ANALIZZATO in esito:
        commit = esegui(["git", "rev-parse", "origin/sviluppo"], cwd=str(cartella), capture_output=True, text=True).stdout.strip()
        if commit and (rilancio := sonar_copertura.rianalizza(commit, cartella, esegui)):
            righe.append(rilancio)
    if esito.startswith("promosso in main"):
        righe.append("Sonar di main privato non riletto: i controlli sono quelli del repo copia pubblico" if copia
                     else sonar_dopo(cartella, esegui))
        from tools import promozione_allinea
        righe.append(promozione_allinea.porta_main_in_sviluppo(cartella, esegui))
    return righe


if __name__ == "__main__":
    for riga in passo(Path.cwd()):
        print(riga)
