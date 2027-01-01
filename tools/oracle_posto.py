"""Chiede a Oracle la macchina gratuita finché c'è posto, poi ne tiene le copie di scorta (ordine O12).

Oracle regala una macchina sempre accesa ma spesso risponde «posti esauriti». Questo programma la richiede al posto di
Titolare: con i posti esauriti riprova ogni 5 minuti, sempre. Quando la macchina c'è manda un avviso e si ferma. Mentre
chiede la macchina, tre intoppi che passano da soli non lo fermano: «troppe richieste», la rete che manca e un guasto
breve di Oracle (risposta 500, 502, 503 o 504). Aspetta 30 minuti e riprova, al massimo 48 volte di fila (un giorno),
poi si ferma e avvisa. Con ogni altro errore si ferma subito. La copia di scorta non aspetta: si ferma e basta, la
prossima volta che la lanci riparte. Uguale su Mac e Linux.

Accendilo su un computer solo: due computer non si vedono fra loro e chiederebbero la macchina tutti e due.

Uso, dalla cartella del progetto:
  python -m tools.oracle_posto          chiede la macchina
  python -m tools.oracle_posto copia    fa la copia di scorta, se l'ultima ha una settimana (si può lanciare ogni giorno)
Opzioni: --profilo NOME (quello scritto nelle impostazioni dell'attrezzo di Oracle; di solito DEFAULT),
--chiave-pubblica FILE.pub (per entrare nella macchina; di solito ~/.ssh/id_ed25519.pub).

Mai a pagamento, nemmeno se un giorno il conto diventa «paghi quello che usi»: le forme ammesse sono la lista chiusa
FORME, si lavora solo nella zona di casa del conto (il gratuito vale lì) e una seconda macchina Arm non si chiede. Prima
di chiedere una macchina o una copia si sommano i dischi: oltre 200 GB ci si ferma. Macchine, dischi e copie si cercano
in tutto il conto, anche nelle sottocartelle. Quello che sta fuori dalla zona di casa non si guarda.
Le copie di scorta le lancia il Mac, mai un orario dentro Oracle: la pagina del gratuito non dice se quello si paga
(ordine O50). Se ne tengono al massimo quattro, una in meno delle cinque gratuite. Per far posto si tolgono prima le
nostre copie rotte, poi la nostra buona più vecchia, ma due buone restano sempre: se non basta ci si ferma e si avvisa.
Se la copia buona più nuova ha più di 14 giorni parte un avviso, al massimo uno a settimana. Se invece non si riesce a
guardare o a copiare, l'avviso dice «non so»: lo stesso motivo non torna prima di una settimana. Quando sono partiti gli
ultimi si ricorda in un file accanto al registro, su questo computer.

La copia a orario: `python -m tools.oracle_posto --help` mostra la riga pronta e dove metterla. Qui non si accende
niente da solo: lo decide Titolare. Si accende sul Mac, così sulla macchina di Oracle non serve nessuna sua chiave.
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
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from tools import ferma_tutto, log_tetto, notifica_esito, sistema

FORMA = "VM.Standard.A1.Flex"
FORME = {FORMA: {"ocpus": 2, "memoryInGBs": 12}}  # la parte gratuita di Oracle, letta sul suo sito il 22/12/2026
UBUNTU = ("--operating-system", "Canonical Ubuntu", "--operating-system-version", "24.04")
NOME = "casa-oracle"
NOME_COPIA = f"{NOME}-copia-"
PAUSA, PAUSA_INTOPPO = 5 * 60, 30 * 60  # secondi: dopo «posti esauriti» e dopo un intoppo
RIPROVE = 48  # intoppi di fila sopportati: con mezz'ora di attesa sono un giorno intero
TEMPO_COMANDO = 10 * 60  # secondi: oltre, l'attrezzo è piantato
# Dischi e copie gratuiti di tutto il conto, dalla pagina di Oracle com'era il 22/12/2026:
# docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm: 200 GB fra dischi di avvio e altri dischi, cinque copie in
# tutto, anche per un conto a pagamento. Riletta l'1/1/2027 (aggiornata da Oracle il 12/6/2026): uguale.
DISCHI_GRATUITI = 200
DISCO_NUOVO = 50  # GB: il più piccolo che Oracle lascia scegliere. Si chiede scritto, così è proprio quello contato
COPIE_TENUTE = 4  # scelta di Titolare del 31/12/2026: una delle cinque gratuite resta sempre libera
COPIE_BUONE = 2  # sotto queste non si scende mai
SETTIMANA = timedelta(days=6, hours=12)  # mezza giornata di margine: chi la lancia non è puntuale al secondo
VECCHIA = 14  # giorni: con una buona più vecchia di così le copie non stanno riuscendo
TRA_AVVISI = 7  # giorni
REGISTRO, TURNO, RICORDO = "oracle-posto.log", "oracle-posto.turno", "oracle-posto.copie"
CHIAVE_PUBBLICA = Path.home() / ".ssh" / "id_ed25519.pub"
RIGA_ORARIO = ('30 12 * * * cd "$HOME/Ai-Software-House" && PATH="$HOME/bin:$HOME/.local/bin:'
               '/opt/homebrew/bin:'  # solo-mac: ok (una cartella in più dove cercare «oci»: su Linux non c'è e si salta)
               '/usr/local/bin:$PATH" .venv/bin/python -m tools.oracle_posto copia')
GUIDA_ORARIO = f"""La copia di scorta a orario (la accende solo Titolare):
1. sul Mac, non sulla macchina di Oracle, scrivi nel Terminale: crontab -e
2. aggiungi in fondo questa riga, tutta intera, e salva:

{RIGA_ORARIO}

Parte ogni giorno alle 12:30, ma la copia la fa una volta a settimana: gli altri giorni guarda ed esce. Così, se un
giorno va male, ci riprova il giorno dopo. Se il progetto non sta in «Ai-Software-House», cambia quel nome nella riga.
Per spegnerla: di nuovo crontab -e, e togli la riga."""

_PROFILO = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}")
_ESAURITI = ("out of host capacity", "out of capacity")
_GUASTI = (500, 502, 503, 504)  # risposte che anche l'attrezzo di Oracle chiama passeggere; il 501 non passa
_ERRORI = {
    "NotAuthenticated": "Oracle non riconosce la chiave del profilo",
    "NotAuthorizedOrNotFound": "il profilo non ha il permesso, oppure la cosa cercata non c'è",
    "LimitExceeded": "il conto è già al massimo di quello che può avere",
    "QuotaExceeded": "il conto è già al massimo di quello che può avere",
    "TooManyRequests": "Oracle dice che sono arrivate troppe richieste",
    "InvalidParameter": "Oracle non accetta uno dei dati mandati",
}


class Fermo(Exception):
    """Ci si ferma. Il testo è una frase di questo file: mai pezzi di quello che ha risposto l'attrezzo."""


class PostiEsauriti(Fermo):
    """Posto finito: si riprova dopo PAUSA."""


class Passeggero(Fermo):
    """«Troppe richieste», la rete che manca o un guasto breve di Oracle: fra mezz'ora può andare bene."""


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
    if codice in _ERRORI:  # prima dei guasti: un motivo che conosciamo ferma, qualunque sia il numero
        return Fermo(f"{_ERRORI[codice]} ({codice})")
    if dati.get("status") in _GUASTI:  # il numero nella frase è uno dei quattro scritti qui, non testo di Oracle
        return Passeggero(f"guasto di Oracle, di solito passa (errore {dati['status']})")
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


def _cartelle(attrezzo: Attrezzo, conto: str) -> list[str]:
    """Il conto e tutte le sue sottocartelle, anche quelle una dentro l'altra. «ANY»: pure quelle che non si possono
    aprire, così ci si ferma invece di non sapere che ci sono."""
    sotto = attrezzo("iam", "compartment", "list", "--compartment-id", conto, "--compartment-id-in-subtree", "true",
                     "--access-level", "ANY", "--all")
    return [conto, *(_prendi(c, "id") for c in sotto if c.get("lifecycle-state") != "DELETED")]


def _in_tutto_il_conto(attrezzo: Attrezzo, cartelle: list[str], *cosa: str) -> list[dict]:
    """Le cose di un tipo in ogni cartella del conto, senza quelle già cancellate."""
    return [voce for cartella in cartelle for voce in attrezzo(*cosa, "list", "--compartment-id", cartella, "--all")
            if voce.get("lifecycle-state") != "TERMINATED"]


def _controlla_dischi(attrezzo: Attrezzo, cartelle: list[str], in_piu: int) -> None:
    """Si ferma se i dischi del conto, più quello che sta per nascere, passano la parte gratuita."""
    dischi = [d for tipo in ("boot-volume", "volume") for d in _in_tutto_il_conto(attrezzo, cartelle, "bv", tipo)]
    try:
        totale = in_piu + sum(_prendi(d, "size-in-gbs") for d in dischi)
    except TypeError:
        raise Fermo("risposta strana di Oracle: la misura di un disco non si legge") from None
    if totale > DISCHI_GRATUITI:
        raise Fermo(f"i dischi del conto sarebbero in tutto {totale} GB e oltre {DISCHI_GRATUITI} si paga: "
                    "togli dal sito di Oracle quelli che non servono")


def _macchina(attrezzo: Attrezzo, cartelle: list[str]) -> dict | None:
    """La nostra macchina, se c'è. Con un'altra macchina Arm ci si ferma: due insieme non sono più gratuite."""
    vive = [m for m in _in_tutto_il_conto(attrezzo, cartelle, "compute", "instance")
            if m.get("shape") in FORME and m.get("lifecycle-state") != "TERMINATING"]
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
            "--boot-volume-size-in-gbs", str(DISCO_NUOVO),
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
    pronto, intoppi = None, 0
    while True:
        if ferma := ferma_tutto.motivo():
            scrivi(f"non chiedo niente, {ferma}")
            dormi(PAUSA)
            continue
        try:
            pronto = pronto or _prepara(attrezzo, forma, chiave)
            conto, zone, lancio = pronto
            # I controlli si rifanno a ogni giro: la macchina può essere nata nel frattempo, creata a mano dal sito
            # o chiesta da noi con la risposta persa per strada, e i dischi possono essere cresciuti.
            cartelle = _cartelle(attrezzo, conto)
            if _macchina(attrezzo, cartelle) is not None:
                return
            _controlla_dischi(attrezzo, cartelle, DISCO_NUOVO)
            if _un_giro(attrezzo, lancio, zone):
                return
        except Passeggero as intoppo:
            intoppi += 1
            if intoppi > RIPROVE:
                raise Fermo(f"{intoppo}. Ho riprovato {RIPROVE} volte di fila senza riuscire") from None
            scrivi(f"{intoppo}: riprovo fra {PAUSA_INTOPPO // 60} minuti ({intoppi} di {RIPROVE})")
            dormi(PAUSA_INTOPPO)
        else:
            intoppi = 0
            scrivi(f"posti esauriti, riprovo fra {PAUSA // 60} minuti")
            dormi(PAUSA)


def _quando(copia: dict) -> datetime:
    try:
        return datetime.fromisoformat(_prendi(copia, "time-created"))
    except (TypeError, ValueError):
        raise Fermo("risposta strana di Oracle: la data di una copia non si legge") from None


def _da_togliere(quante: int, rotte: list[dict], buone: list[dict]) -> list[str]:
    """I codici delle copie da cancellare per far posto a una nuova: prima le nostre rotte, poi la buona più vecchia.

    Si decide tutto prima di cancellare: se il posto non si può fare, non si tocca niente.
    """
    if quante < COPIE_TENUTE:
        return []
    restano = quante - len(rotte)
    via = rotte
    if restano >= COPIE_TENUTE:
        if restano > COPIE_TENUTE or len(buone) <= COPIE_BUONE:
            raise Fermo(f"sul conto ci sono già {quante} copie di scorta e non posso far posto senza scendere "
                        "sotto due copie buone: togline una dal sito di Oracle")
        via = [*rotte, buone[0]]
    return [_prendi(c, "id") for c in via]


def _giorno(scritto) -> date | None:
    try:
        return date.fromisoformat(scritto)
    except (TypeError, ValueError):
        return None


def _ricordato(ricordo: Path) -> dict:
    """Quello che ci si era segnati. Un file che manca o rovinato vale come vuoto: al peggio arriva un avviso in più."""
    try:
        dati = json.loads(ricordo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}


def _tocca_avvisare(ultimo, oggi: date) -> bool:
    """Vero se l'avviso non è mai partito o è di almeno TRA_AVVISI giorni fa. Una data rovinata o futura non zittisce."""
    giorno = _giorno(ultimo)
    return giorno is None or not 0 <= (oggi - giorno).days < TRA_AVVISI


def _avvisa_fermo(frase: str, oggi: date, ricordo: Path, avvisa) -> None:
    """La copia si è fermata: un avviso solo, e lo stesso motivo non torna prima di TRA_AVVISI giorni."""
    dati = _ricordato(ricordo)
    segnati = dati.get("fermi")
    fermi = segnati if isinstance(segnati, dict) else {}
    if not _tocca_avvisare(fermi.get(frase), oggi):
        return
    partito = avvisa("Serve te: la copia di scorta di Oracle si è fermata",
                     f"Non so se le copie di scorta vanno bene: {frase} ({_dove()}).\n"
                     "Tu: guarda le copie di scorta sul sito di Oracle. Domani ci riprovo da solo")
    if partito is not False:  # un avviso non partito si riprova al lancio dopo
        dati["fermi"] = {**{f: g for f, g in fermi.items() if not _tocca_avvisare(g, oggi)}, frase: oggi.isoformat()}
        ricordo.write_text(json.dumps(dati), encoding="utf-8")


def _controlla_eta(buone: list[dict], adesso: datetime, ricordo: Path, avvisa, scrivi) -> None:
    """Avvisa se le copie non riescono da troppo. «buone» va dalla più vecchia alla più nuova; senza nessuna buona si
    conta dal primo giorno in cui non se ne è trovata."""
    oggi = adesso.date()
    dati = _ricordato(ricordo)
    if buone:
        dal = _quando(buone[-1]).astimezone(timezone.utc).date()
        dati.pop("senza_buone_da", None)
    else:
        dal = _giorno(dati.get("senza_buone_da")) or oggi
        dati["senza_buone_da"] = dal.isoformat()
    giorni = (oggi - dal).days
    if giorni > VECCHIA and _tocca_avvisare(dati.get("ultimo_avviso"), oggi):
        frase = f"la copia di scorta non riesce da {giorni} giorni"
        scrivi(frase)
        partito = avvisa("Serve te: la copia di scorta di Oracle non riesce",
                         f"{frase[0].upper()}{frase[1:]} ({_dove()}).\nTu: guarda le copie di scorta sul sito di Oracle")
        if partito is not False:  # un avviso non partito si riprova al lancio dopo
            dati["ultimo_avviso"] = oggi.isoformat()
    ricordo.write_text(json.dumps(dati), encoding="utf-8")


def fai_copia(attrezzo: Attrezzo, adesso: datetime, controlla_eta) -> str:
    """La copia di scorta della settimana. Se il posto è finito toglie prima le sue rotte, poi la sua più vecchia."""
    attrezzo.vai_nella_zona_di_casa()
    conto, _ = _zone(attrezzo)
    cartelle = _cartelle(attrezzo, conto)
    macchina = _macchina(attrezzo, cartelle)
    if macchina is None:
        raise Fermo("la macchina Oracle non c'è ancora: niente da copiare")
    attaccati = attrezzo("compute", "boot-volume-attachment", "list", "--compartment-id",
                         _prendi(macchina, "compartment-id"), "--instance-id", _prendi(macchina, "id"),
                         "--availability-domain", _prendi(macchina, "availability-domain"))
    disco = _prendi(attaccati, 0, "boot-volume-id")
    del_disco, di_blocchi = (_in_tutto_il_conto(attrezzo, cartelle, "bv", tipo)
                             for tipo in ("boot-volume-backup", "backup"))
    nostre = [c for c in del_disco if c.get("boot-volume-id") == disco
              and str(c.get("display-name")).startswith(NOME_COPIA)]
    rotte = [c for c in nostre if c.get("lifecycle-state") == "FAULTY"]
    sane = sorted((c for c in nostre if c.get("lifecycle-state") in ("AVAILABLE", "CREATING", "REQUEST_RECEIVED")),
                  key=_quando)
    # Una copia che sta ancora nascendo può venire rotta: fra le buone non si conta.
    buone = [c for c in sane if c.get("lifecycle-state") == "AVAILABLE"]
    controlla_eta(buone)  # prima di ogni uscita: l'età si guarda a ogni lancio
    if sane and _quando(sane[-1]) > adesso + timedelta(days=1):  # sembrerebbe nuova per sempre
        raise Fermo("la copia più nuova ha una data che deve ancora venire")
    if sane and adesso - _quando(sane[-1]) < SETTIMANA:
        return "la copia di questa settimana c'è già"
    _controlla_dischi(attrezzo, cartelle, 0)  # una copia non aggiunge dischi
    via = _da_togliere(len(del_disco) + len(di_blocchi), rotte, buone)
    for vecchia in via:
        attrezzo("bv", "boot-volume-backup", "delete", "--boot-volume-backup-id", vecchia, "--force",
                 "--wait-for-state", "TERMINATED", "--max-wait-seconds", "300")
    attrezzo("bv", "boot-volume-backup", "create", "--boot-volume-id", disco, "--display-name",
             f"{NOME_COPIA}{adesso:%Y-%m-%d}")
    return (f"copia di scorta chiesta (tolte per far posto: {len(via)}, copie rotte trovate: {len(rotte)}, "
            f"buone rimaste: {len([c for c in buone if c.get('id') not in via])})")


def _dove() -> str:
    """Da quale computer parla l'avviso: il programmino va acceso su uno solo."""
    return f"sul computer «{platform.node() or 'senza nome'}»"


def _lavora(opzioni: argparse.Namespace, esegui, dormi, avvisa, adesso, scrivi) -> None:
    if not _PROFILO.fullmatch(opzioni.profilo):
        raise Fermo("il nome del profilo non è valido")
    attrezzo = Attrezzo(opzioni.profilo, esegui)
    if opzioni.cosa == "copia" and (ferma := ferma_tutto.motivo()):
        scrivi(f"nessuna copia di scorta, {ferma}")
        return
    if opzioni.cosa == "copia":
        ora = adesso()
        scrivi(fai_copia(attrezzo, ora, lambda buone: _controlla_eta(buone, ora, opzioni.ricordo, avvisa, scrivi)))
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
    if opzioni.cosa == "copia":  # parte ogni giorno da sola: lo stesso guasto non deve avvisare ogni giorno
        _avvisa_fermo(frase, adesso().date(), opzioni.ricordo, avvisa)
        return 1
    avvisa("Serve te: il programmino di Oracle si è fermato",
           f"{frase[0].upper()}{frase[1:]} ({_dove()}).\nTu: sistema questo e rilancialo")
    return 1


def main(argv: list[str], esegui=subprocess.run, dormi=time.sleep, avvisa=None,
         adesso=lambda: datetime.now(timezone.utc)) -> int:
    """0 fatto · 1 fermo per un errore · 3 un'altra copia è già accesa · 130 fermato da tastiera."""
    leggi = argparse.ArgumentParser(
        prog="python -m tools.oracle_posto", epilog=GUIDA_ORARIO, formatter_class=argparse.RawDescriptionHelpFormatter,
        description="La macchina gratuita di Oracle. Accendilo su un computer solo: due computer non si vedono fra loro.\n"
                    f"Con i posti esauriti riprova ogni {PAUSA // 60} minuti.\n"
                    "Dopo «troppe richieste», senza rete o con un guasto di Oracle aspetta "
                    f"{PAUSA_INTOPPO // 60} minuti.")
    leggi.add_argument("cosa", nargs="?", choices=("chiedi", "copia"), default="chiedi")
    leggi.add_argument("--profilo", default="DEFAULT")
    leggi.add_argument("--forma", default=FORMA)
    leggi.add_argument("--chiave-pubblica", type=Path, default=CHIAVE_PUBBLICA)
    opzioni = leggi.parse_args(argv)
    cartella = sistema.cartella_registri()
    opzioni.ricordo = cartella / RICORDO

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
