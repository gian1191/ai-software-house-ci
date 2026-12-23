"""Chiede a Oracle la macchina gratuita finché c'è posto, poi ne tiene le copie di scorta (ordine O12).

Oracle regala una macchina sempre accesa ma spesso risponde «posti esauriti». Questo programma la richiede al posto di
Titolare: ogni 5 minuti, poi 10, 20 e al massimo 30. Quando la macchina c'è manda un avviso e si ferma. Mentre chiede
la macchina, due intoppi innocui non lo fermano: «troppe richieste» e la rete che manca. Aspetta 30 minuti e riprova,
al massimo 48 volte di fila (un giorno), poi si ferma e avvisa. Con ogni altro errore si ferma subito. La copia di
scorta non aspetta: si ferma e basta, la prossima volta che la lanci riparte. Uguale su Mac e Linux.

Accendilo su un computer solo: due computer non si vedono fra loro e chiederebbero la macchina tutti e due.

Uso, dalla cartella del progetto:
  python -m tools.oracle_posto          chiede la macchina
  python -m tools.oracle_posto copia    fa la copia di scorta, se l'ultima ha una settimana (si può lanciare ogni giorno)
Opzioni: --profilo NOME (quello scritto nelle impostazioni dell'attrezzo di Oracle; di solito DEFAULT),
--chiave-pubblica FILE.pub (per entrare nella macchina; di solito ~/.ssh/id_ed25519.pub).

Mai a pagamento: le forme ammesse sono la lista chiusa FORME, si lavora solo nella zona di casa del conto (il gratuito
vale lì) e una seconda macchina Arm non si chiede. Le copie di scorta non passano mai le cinque gratuite.
Mai le chiavi: qui non si aprono. All'attrezzo ufficiale (`oci`) si passa il nome del profilo e legge lui il resto.
Quello che l'attrezzo risponde può contenere i codici del conto: a video, nel registro e negli avvisi vanno solo le
frasi scritte in questo file. L'iscrizione, le chiavi e il passaggio a un conto a pagamento li fa solo Titolare.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import platform
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools import log_tetto, notifica_esito, sistema

FORMA = "VM.Standard.A1.Flex"
FORME = {FORMA: {"ocpus": 2, "memoryInGBs": 12}}  # la parte gratuita di Oracle, letta sul suo sito il 22/12/2026
UBUNTU = ("--operating-system", "Canonical Ubuntu", "--operating-system-version", "24.04")
NOME = "casa-oracle"
NOME_COPIA = f"{NOME}-copia-"
PAUSA, PAUSA_MASSIMA = 5 * 60, 30 * 60  # secondi
RIPROVE = 48  # intoppi di fila sopportati: con mezz'ora di attesa sono un giorno intero
TEMPO_COMANDO = 10 * 60  # secondi: oltre, l'attrezzo è piantato
COPIE_GRATUITE = 5
SETTIMANA = timedelta(days=6, hours=12)  # mezza giornata di margine: chi la lancia non è puntuale al secondo
REGISTRO, TURNO = "oracle-posto.log", "oracle-posto.turno"
CHIAVE_PUBBLICA = Path.home() / ".ssh" / "id_ed25519.pub"

_PROFILO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}")
_ESAURITI = ("out of host capacity", "out of capacity")
_ERRORI = {
    "NotAuthenticated": "Oracle non riconosce la chiave del profilo",
    "NotAuthorizedOrNotFound": "il profilo non ha il permesso, oppure la cosa cercata non c'è",
    "LimitExceeded": "il conto è già al massimo di quello che può avere",
    "QuotaExceeded": "il conto è già al massimo di quello che può avere",
    "TooManyRequests": "Oracle dice che sono arrivate troppe richieste",
    "InvalidParameter": "Oracle non accetta uno dei dati mandati",
    "InternalError": "guasto dentro Oracle, ma non è «posti esauriti»",
}


class Fermo(Exception):
    """Ci si ferma. Il testo è una frase di questo file: mai pezzi di quello che ha risposto l'attrezzo."""


class PostiEsauriti(Fermo):
    """Posto finito: si riprova, con pause sempre più lunghe."""


class Passeggero(Fermo):
    """«Troppe richieste» o la rete che manca: fra mezz'ora può andare bene."""


def _errore(uscita: str) -> Fermo:
    """Dall'errore dell'attrezzo a una frase nostra. «Posti esauriti» vale solo se lo dice il messaggio di Oracle."""
    if re.search(r"^(RequestException|ConnectTimeout):", uscita, re.MULTILINE):  # l'attrezzo non è arrivato fino a Oracle, o non ha risposta
        return Passeggero("non riesco a parlare con Oracle (manca la rete)")
    _, trovato, corpo = uscita.partition("ServiceError:")
    try:
        dati = json.loads(corpo) if trovato else {}
    except ValueError:
        dati = {}
    if any(frase in str(dati.get("message")).casefold() for frase in _ESAURITI):
        return PostiEsauriti("posti esauriti")
    codice = str(dati.get("code"))
    if codice == "TooManyRequests" or dati.get("status") == 429:
        return Passeggero(f"{_ERRORI['TooManyRequests']} (TooManyRequests)")
    if codice in _ERRORI:
        return Fermo(f"{_ERRORI[codice]} ({codice})")
    return Fermo("errore non previsto: può mancare la rete, o il profilo non è a posto")


def _prendi(dati, *chiavi):
    """Un valore dentro la risposta dell'attrezzo, o la frase «risposta strana»."""
    try:
        for chiave in chiavi:
            dati = dati[chiave]
    except (KeyError, IndexError, TypeError):
        raise Fermo("risposta strana di Oracle: manca un dato che serve") from None
    return dati


class Attrezzo:
    """Il programma ufficiale `oci`: gli si passa il nome del profilo, mai una chiave."""

    def __init__(self, profilo: str, esegui=subprocess.run):
        self.inizio = ["oci", "--profile", profilo, "--no-retry"]  # le pause le decidiamo noi, non l'attrezzo
        self.esegui = esegui

    def __call__(self, *argomenti: str):
        """La parte «data» della risposta; un elenco vuoto se l'attrezzo non scrive niente (fa così con zero voci)."""
        try:
            fatto = self.esegui([*self.inizio, *argomenti], capture_output=True, text=True, encoding="utf-8",
                                errors="replace", stdin=subprocess.DEVNULL, timeout=TEMPO_COMANDO, check=False)
        except subprocess.TimeoutExpired:
            raise Fermo("l'attrezzo di Oracle non risponde da 10 minuti") from None
        except OSError:
            raise Fermo("l'attrezzo di Oracle («oci») su questo computer non c'è o non parte") from None
        if fatto.returncode != 0:
            raise _errore(fatto.stderr)
        if not fatto.stdout.strip():
            return []
        try:
            return _prendi(json.loads(fatto.stdout), "data")
        except ValueError:
            raise Fermo("risposta strana di Oracle: non si legge") from None

    def vai_nella_zona_di_casa(self) -> None:
        """Da qui in poi si lavora solo dove il gratuito vale, anche se il profilo dice un'altra zona."""
        for zona in self("iam", "region-subscription", "list"):
            if zona.get("is-home-region") is True:
                self.inizio = [*self.inizio[:4], "--region", _prendi(zona, "region-name")]  # una volta sola
                return
        raise Fermo("non trovo la zona di casa del conto")


def misure(forma: str) -> str:
    """Processori e memoria da chiedere. Una forma fuori dalla lista gratuita non passa."""
    if forma not in FORME:
        raise Fermo("questa forma di macchina può essere a pagamento: si chiede solo quella gratuita")
    return json.dumps(FORME[forma])


def _zone(attrezzo: Attrezzo) -> tuple[str, list[str]]:
    """(codice del conto, nomi delle zone). Il codice lo dice Oracle: così non si apre il file delle impostazioni."""
    trovate = attrezzo("iam", "availability-domain", "list")
    return _prendi(trovate, 0, "compartment-id"), [_prendi(z, "name") for z in trovate]


def _macchina(attrezzo: Attrezzo, conto: str) -> dict | None:
    """La nostra macchina, se c'è. Con un'altra macchina Arm ci si ferma: due insieme non sono più gratuite."""
    vive = [m for m in attrezzo("compute", "instance", "list", "--compartment-id", conto, "--all")
            if m.get("shape") in FORME and m.get("lifecycle-state") not in ("TERMINATING", "TERMINATED")]
    nostra = next((m for m in vive if m.get("display-name") == NOME), None)
    if vive and nostra is None:
        raise Fermo("sul conto c'è già un'altra macchina Arm: con una in più si pagherebbe")
    return nostra


def _comando_lancio(attrezzo: Attrezzo, conto: str, forma: str, chiave: Path) -> list[str]:
    """Il comando che chiede la macchina, senza la zona: sistema Ubuntu più nuovo e prima rete con indirizzo pubblico."""
    sistemi = attrezzo("compute", "image", "list", "--compartment-id", conto, *UBUNTU, "--shape", forma,
                       "--sort-by", "TIMECREATED", "--sort-order", "DESC", "--limit", "1")
    if not sistemi:
        raise Fermo("Oracle non offre Ubuntu 24.04 per questa macchina")
    reti = [r for r in attrezzo("network", "subnet", "list", "--compartment-id", conto, "--lifecycle-state",
                                "AVAILABLE", "--all") if r.get("prohibit-public-ip-on-vnic") is False]
    if not reti:
        raise Fermo("sul conto manca una rete pubblica: si crea una volta sola dal sito di Oracle (Networking, VCN)")
    return ["compute", "instance", "launch", "--compartment-id", conto, "--shape", forma,
            "--shape-config", misure(forma), "--image-id", _prendi(sistemi, 0, "id"),
            "--subnet-id", _prendi(reti, 0, "id"), "--display-name", NOME, "--assign-public-ip", "true",
            "--ssh-authorized-keys-file", str(chiave)]


def _un_giro(attrezzo: Attrezzo, lancio: list[str], zone: list[str]) -> bool:
    """Chiede la macchina una volta per zona. Falso se i posti sono esauriti dappertutto."""
    for zona in zone:
        try:
            nuova = attrezzo(*lancio, "--availability-domain", zona)
        except PostiEsauriti:
            continue
        if _prendi(nuova, "lifecycle-state") not in ("PROVISIONING", "STARTING", "RUNNING"):
            raise Fermo("Oracle ha detto sì, ma la macchina non si sta accendendo: guarda sul sito di Oracle")
        return True
    return False


def _prepara(attrezzo: Attrezzo, forma: str, chiave: Path) -> tuple[str, list[str], list[str]]:
    """Quello che serve sapere prima di chiedere: (codice del conto, zone, comando che chiede la macchina)."""
    attrezzo.vai_nella_zona_di_casa()
    conto, zone = _zone(attrezzo)
    return conto, zone, _comando_lancio(attrezzo, conto, forma, chiave)


def chiedi(attrezzo: Attrezzo, forma: str, chiave: Path, dormi, scrivi) -> None:
    """Torna solo quando la macchina c'è; per tutto il resto solleva Fermo."""
    misure(forma)
    if chiave.suffix != ".pub" or not chiave.is_file():
        raise Fermo("non trovo la chiave pubblica: serve un file che finisce con .pub (opzione --chiave-pubblica)")
    pronto, pausa, intoppi = None, PAUSA, 0
    while True:
        try:
            pronto = pronto or _prepara(attrezzo, forma, chiave)
            conto, zone, lancio = pronto
            # Il controllo si rifà a ogni giro: la macchina può essere nata nel frattempo, creata a mano dal sito
            # o chiesta da noi con la risposta persa per strada.
            if _macchina(attrezzo, conto) is not None or _un_giro(attrezzo, lancio, zone):
                return
        except Passeggero as intoppo:
            intoppi += 1
            if intoppi > RIPROVE:
                raise Fermo(f"{intoppo}. Ho riprovato {RIPROVE} volte di fila senza riuscire") from None
            scrivi(f"{intoppo}: riprovo fra {PAUSA_MASSIMA // 60} minuti ({intoppi} di {RIPROVE})")
            dormi(PAUSA_MASSIMA)
        else:
            intoppi = 0
            scrivi(f"posti esauriti, riprovo fra {pausa // 60} minuti")
            dormi(pausa)
            pausa = min(pausa * 2, PAUSA_MASSIMA)


def _quando(copia: dict) -> datetime:
    try:
        return datetime.fromisoformat(_prendi(copia, "time-created"))
    except (TypeError, ValueError):
        raise Fermo("risposta strana di Oracle: la data di una copia non si legge") from None


def _da_togliere(tutte: list[dict], nostre: list[dict]) -> str | None:
    """Il codice della copia da cancellare per far posto a una nuova, o None se il posto c'è già."""
    if len(tutte) < COPIE_GRATUITE:
        return None
    if len(tutte) > COPIE_GRATUITE or len(nostre) < 2:  # mai l'unica copia nostra, mai quelle fatte da altri
        raise Fermo("le cinque copie gratuite sono già usate e non posso far posto da solo: togline una dal sito")
    return _prendi(nostre[0], "id")


def fai_copia(attrezzo: Attrezzo, adesso: datetime) -> str:
    """La copia di scorta della settimana. Alla quinta copia toglie prima la più vecchia fra le sue."""
    attrezzo.vai_nella_zona_di_casa()
    conto, _ = _zone(attrezzo)
    macchina = _macchina(attrezzo, conto)
    if macchina is None:
        raise Fermo("la macchina Oracle non c'è ancora: niente da copiare")
    dischi = attrezzo("compute", "boot-volume-attachment", "list", "--compartment-id", conto, "--instance-id",
                      _prendi(macchina, "id"), "--availability-domain", _prendi(macchina, "availability-domain"))
    disco = _prendi(dischi, 0, "boot-volume-id")
    del_disco, di_blocchi = ([c for c in attrezzo("bv", tipo, "list", "--compartment-id", conto, "--all")
                              if c.get("lifecycle-state") != "TERMINATED"]
                             for tipo in ("boot-volume-backup", "backup"))
    nostre = sorted((c for c in del_disco if c.get("boot-volume-id") == disco
                     and str(c.get("display-name")).startswith(NOME_COPIA)
                     and c.get("lifecycle-state") in ("AVAILABLE", "CREATING", "REQUEST_RECEIVED")), key=_quando)
    if nostre and adesso - _quando(nostre[-1]) < SETTIMANA:
        return "la copia di questa settimana c'è già"
    vecchia = _da_togliere([*del_disco, *di_blocchi], nostre)
    if vecchia:
        attrezzo("bv", "boot-volume-backup", "delete", "--boot-volume-backup-id", vecchia, "--force",
                 "--wait-for-state", "TERMINATED", "--max-wait-seconds", "300")
    attrezzo("bv", "boot-volume-backup", "create", "--boot-volume-id", disco, "--display-name",
             f"{NOME_COPIA}{adesso:%Y-%m-%d}")
    return "copia di scorta chiesta" + (", tolta la più vecchia" if vecchia else "")


def _dove() -> str:
    """Da quale computer parla l'avviso: il programmino va acceso su uno solo."""
    return f"sul computer «{platform.node() or 'senza nome'}»"


def _lavora(opzioni: argparse.Namespace, esegui, dormi, avvisa, adesso, scrivi) -> None:
    if not _PROFILO.fullmatch(opzioni.profilo):
        raise Fermo("il nome del profilo non è valido")
    attrezzo = Attrezzo(opzioni.profilo, esegui)
    if opzioni.cosa == "copia":
        scrivi(fai_copia(attrezzo, adesso()))
        return
    chiedi(attrezzo, opzioni.forma, opzioni.chiave_pubblica, dormi, scrivi)
    scrivi("la macchina Oracle c'è: mi fermo")
    avvisa("Riuscito: la macchina Oracle c'è",
           f"Il programmino {_dove()} ha finito e non chiede più niente.\nTu: scrivi nel thread che la macchina c'è")


def _a_turno(opzioni: argparse.Namespace, esegui, dormi, avvisa, adesso, scrivi) -> int:
    """Fa il lavoro e trasforma ogni intoppo in una frase: chi lo ha lanciato può essere lontano per giorni."""
    try:
        _lavora(opzioni, esegui, dormi, avvisa, adesso, scrivi)
        return 0
    except KeyboardInterrupt:
        scrivi("fermato da te")
        return 130
    except Fermo as motivo:
        frase = str(motivo)
    except Exception as imprevisto:  # noqa: BLE001 - il testo può contenere codici del conto: si dice solo il tipo
        frase = f"errore del programmino ({type(imprevisto).__name__})"
    scrivi(f"mi fermo: {frase}")
    avvisa("Serve te: il programmino di Oracle si è fermato",
           f"{frase[0].upper()}{frase[1:]} ({_dove()}).\nTu: sistema questo e rilancialo")
    return 1


def main(argv: list[str], esegui=subprocess.run, dormi=time.sleep, avvisa=None,
         adesso=lambda: datetime.now(timezone.utc)) -> int:
    """0 fatto · 1 fermo per un errore · 3 un'altra copia è già accesa · 130 fermato da tastiera."""
    leggi = argparse.ArgumentParser(prog="python -m tools.oracle_posto", description=(
        "La macchina gratuita di Oracle. Accendilo su un computer solo: due computer non si vedono fra loro."))
    leggi.add_argument("cosa", nargs="?", choices=("chiedi", "copia"), default="chiedi")
    leggi.add_argument("--profilo", default="DEFAULT")
    leggi.add_argument("--forma", default=FORMA)
    leggi.add_argument("--chiave-pubblica", type=Path, default=CHIAVE_PUBBLICA)
    opzioni = leggi.parse_args(argv)
    cartella = sistema.cartella_registri()

    def scrivi(frase: str) -> None:
        riga = f"{time.strftime('%d/%m/%Y %H:%M')} {frase}"
        print(riga, flush=True)
        log_tetto.aggiungi(cartella / REGISTRO, f"{riga}\n")

    with open(cartella / TURNO, "w", encoding="utf-8") as turno:
        try:
            fcntl.flock(turno, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("Il programmino di Oracle è già acceso: questa seconda copia esce.")
            return 3
        return _a_turno(opzioni, esegui, dormi, avvisa or notifica_esito.manda, adesso, scrivi)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
