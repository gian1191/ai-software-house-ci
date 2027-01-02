"""Il ripristino: se in `main` c'è una versione che Titolare non ha approvato, rimette l'ultima approvata (ordine O42).

    python -m tools.ripristino_main giro                            # un giro corto, da lanciare a orario
    python -m tools.ripristino_main accendi avvisi                  # guarda e avvisa, non tocca niente: si comincia così
    python -m tools.ripristino_main accendi vero --conferma RIPRISTINA     # solo Titolare, dopo una prova insieme
    python -m tools.ripristino_main riapri --conferma RIAPRI        # solo Titolare: i lavori possono di nuovo entrare
    python -m tools.ripristino_main azzera --conferma AZZERA        # solo Titolare: il conto torna a zero e si riapre
    python -m tools.ripristino_main stato | spegni

Com'è una versione approvata. Nel registro a catena (tools/registro_catena.py) c'è la sua riga, con il sì firmato da Titolare.
I file giusti si ricavano dalla versione che lui ha firmato, non da quello che dice la riga: chi ruba la chiave del portiere può
scrivere righe, non firme. Vale solo l'ultima: una versione vecchia, anche se firmata, farebbe tornare indietro le riparazioni.

La prima volta: si chiudono le entrate, la versione strana si mette da parte senza eseguirla, in `main` si rimettono i file
approvati con un salvataggio NUOVO (mai forzando, mai cancellando la storia) e si avvisa. La seconda volta non si rimette niente:
si avvisa e si spegne tutto. Il conto non scade: lo azzera solo Titolare. Un conto che manca o non si legge vale «già usato».

Se il dubbio è nel registro, o un pezzo è spento, `main` non si tocca: si chiudono le entrate e si chiede. `sviluppo` si guarda e
basta: lì passano molti lavori e se ne perderebbe uno buono.
Nasce spento. Gira con una chiave di GitHub sua, diversa da quella del portiere.
Pagina: docs/architettura/avvio-servizi.md, «Il registro a catena e il ripristino».
"""
from __future__ import annotations

import contextlib
import json
import os
import stat
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from tools import ferma_tutto, portachiavi, portiere_progetto, portiere_si, promuovi
from tools.allinea_copia import leggi_json, scrivi_json
from tools.giri_da_oracle import Aiutante, NonPronto
from tools.portiere_progetto import FIRMA, Aspetta, Portiere
from tools.registro_catena import ARRIVO, ENTRATA, Catena, Rotto
from tools.verde_per_unire import BASE, PRIVATO

CARTELLA = Path("/var/lib/ripristino-main")
MODO, CONTO, TUTTO_SPENTO, PUBBLICA = "modo.txt", "conto.json", "tutto-spento", "firma-di-titolare.pub"
AVVISI, VERO = "avvisi", "vero"
PAZIENZA = 600  # secondi prima di giudicare: la riga del registro può arrivare un attimo dopo
BATTITO = 3600  # secondi: se il portiere non finisce un giro da più di così, è spento
PERMESSI = {"contents": "write", "workflows": "write"}  # il secondo serve se la versione strana ha cambiato i giri di GitHub
TOGLI = "Vai su GitHub, Settings, Applications, e togli gli aiutanti che scrivono nel progetto."

PRIMA_AZZERA = "è tutto spento: prima azzera il conto"
SENZA_FIRMA = "manca la chiave che riconosce la firma di Titolare"


@dataclass(frozen=True)
class Approvata:
    """Una versione con il suo sì. `entrata` dice se il portiere ha visto che è arrivata su GitHub."""

    numero: int
    albero: str
    punta: str
    entrata: bool = False


@dataclass
class Guardia(Portiere):
    """Un giro. Da `Portiere` prende solo git e gli avvisi che si riprovano, in una cartella sua."""

    catena: Catena = field(default_factory=Catena)
    runs: Path = ferma_tutto.RUNS
    portiere: Path = portiere_progetto.CARTELLA
    chi_e_stato: Callable[[str], str] = lambda punta: ""
    prova_chiave: Callable[[], None] = lambda: None
    processi: Callable[[], dict[int, tuple[int, str]]] = ferma_tutto.limite_tempo._processi

    def _ricordo(self) -> dict[str, Any]:
        return leggi_json(self.cartella / portiere_progetto.REGISTRO)  # rovinato: si ricomincia, e al massimo si avvisa di nuovo

    def una_volta(self, segno: str, titolo: str, testo: str) -> None:
        """L'avviso e il segno che è già stato dato si scrivono insieme."""
        if self.registro.get("detto") != segno:
            self.registro["detto"] = segno
            self.di(titolo, testo)

    @property
    def modo(self) -> str:
        with contextlib.suppress(OSError, ValueError):
            if (scritto := (self.cartella / MODO).read_text(encoding="utf-8").strip()) in (AVVISI, VERO):
                return scritto
        return ""

    @property
    def conto(self) -> dict[str, Any]:
        """Libero solo se c'è scritto. Mancante o illeggibile = già usato."""
        dati = leggi_json(self.cartella / CONTO)
        return dati if isinstance(dati.get("usato"), bool) else {"usato": True}

    def segna(self, **dati: Any) -> None:
        scrivi_json(self.cartella / CONTO, dati)


# --- che cosa è approvato -------------------------------------------------------------------------------------------

def _albero_firmato(guardia: Guardia, punta: str) -> str:
    """I file che la promozione porta in `main` da quella punta di `sviluppo` (come `promuovi.albero_filtrato`, ma nel deposito
    nudo); vuoto se la punta non c'è. Una punta non cambia mai, quindi il conto si fa una volta."""
    fatti: dict[str, str] = guardia.registro.setdefault("alberi", {})
    if punta not in fatti:
        if guardia.git("cat-file", "-e", f"{punta}^{{commit}}").returncode:
            return ""
        regole = promuovi.leggi_regole(guardia.leggi("show", f"{punta}:{promuovi.MANIFESTO}").decode("utf-8", "replace"))
        righe = [voce for voce in guardia.leggi("ls-tree", "-r", "-z", punta).split(b"\0")[:-1]
                 if voce[:6].decode() not in promuovi.NON_FILE
                 and promuovi.e_di_produzione(voce.partition(b"\t")[2].decode("utf-8", "surrogateescape"), *regole)]
        guardia.leggi("read-tree", "--empty")
        guardia.leggi("update-index", "-z", "--index-info", input=b"".join(riga + b"\0" for riga in righe))
        fatti[punta] = guardia.testo("write-tree")
        (guardia.deposito / "index").unlink(missing_ok=True)  # il foglio d'appoggio: un deposito nudo non ne ha
    return fatti[punta]


def _firmato(riga: dict[str, Any], pubblica: bytes) -> int:
    """Quando Titolare ha detto sì a questa riga; 0 se il sì non vale."""
    try:
        return int(portiere_si.controlla(riga["si"]["testo"], riga["si"]["firma"], pubblica,
                                         base=riga["base"], punta=riga["punta"], adesso=riga["ora"])["fatto"])
    except (portiere_si.NonVale, ValueError, KeyError, TypeError, AttributeError):  # il sì lo può aver scritto un ladro
        return 0


def _approvate(guardia: Guardia, righe: list[dict[str, Any]], pubblica: bytes) -> list[Approvata]:
    """Le versioni di `main` con un sì vero, dalla più vecchia. Una riga che non convince non conta, come se non ci fosse."""
    buone: list[Approvata] = []
    fatto, ultimo = 0, ""  # un sì si usa una volta sola: quelli dopo devono essere più nuovi
    for riga in righe:
        if riga["dove"] != "main":
            continue
        if riga["cosa"] == ENTRATA and buone and buone[-1].albero == riga["contenuto"]:
            buone[-1] = replace(buone[-1], entrata=True)
        if riga["cosa"] != ARRIVO or "si" not in riga:
            continue
        firmato, albero = _firmato(riga, pubblica), riga["contenuto"]
        gia_usato = firmato < fatto or firmato == fatto and albero != ultimo
        if firmato and not gia_usato and albero == _albero_firmato(guardia, riga["punta"]):
            fatto, ultimo = firmato, albero
            buone.append(Approvata(riga["n"], albero, riga["punta"]))
    return buone


def _portate(righe: list[dict[str, Any]]) -> list[Approvata]:
    """Le versioni di `sviluppo` portate dal portiere: qui il sì di Titolare non serve."""
    entrate = {riga["contenuto"] for riga in righe if riga["dove"] == BASE and riga["cosa"] == ENTRATA}
    return [Approvata(riga["n"], riga["contenuto"], riga["punta"], riga["contenuto"] in entrate)
            for riga in righe if riga["dove"] == BASE and riga["cosa"] == ARRIVO]


def _giusta(guardia: Guardia, ramo: str, versioni: list[Approvata]) -> tuple[Approvata | None, bool]:
    """L'ultima versione arrivata davvero, e se quella di adesso va bene: è lei, o una più nuova che sta arrivando."""
    alberi = guardia.testo("log", "--format=%T", f"refs/progetto/{ramo}").split()
    storia = set(alberi)
    arrivate: dict[str, int] = guardia.registro.setdefault("arrivate", {})  # già viste lì: valgono anche senza la riga «entrata»
    ultima = next((uno for uno in reversed(versioni) if uno.entrata or uno.albero in storia or uno.numero == arrivate.get(ramo)), None)
    va_bene = ultima is not None and any(uno.numero >= ultima.numero and uno.albero == alberi[0] for uno in versioni)
    if va_bene and ultima:
        arrivate[ramo] = ultima.numero
    return ultima, va_bene


# --- rimettere e spegnere -------------------------------------------------------------------------------------------

def _scarica(guardia: Guardia) -> None:
    if not (guardia.deposito / "HEAD").exists():
        guardia.deposito.mkdir(mode=0o700, parents=True, exist_ok=True)
        guardia.leggi("init", "--bare", "--quiet", "--template=")
    with guardia.permesso(PRIVATO, "read") as chiave:
        guardia.leggi("fetch", "--quiet", "--no-tags", "--no-write-fetch-head", guardia.indirizzi[PRIVATO],
                      *(f"+refs/heads/{ramo}:refs/progetto/{ramo}" for ramo in ("main", BASE)), chiave=chiave)


def _punta(guardia: Guardia, ramo: str) -> str:
    return guardia.testo("rev-parse", "--verify", f"refs/progetto/{ramo}^{{commit}}")


def _racconta(guardia: Guardia, punta: str, buona: str) -> str:
    """Che cosa è entrato. Il titolo lo ha scritto chi è entrato: è un testo, mai un comando."""
    titolo = portiere_progetto.visibile(guardia.testo("log", "-1", "--format=%s", punta))[:100]
    file = guardia.leggi("diff-tree", "-r", "-z", "--name-only", "--no-renames", buona, f"{punta}^{{tree}}").count(b"\0")
    quando = time.strftime("%d/%m/%Y %H:%M", time.localtime(guardia.registro["strana"]["main"]))
    return (f"Versione {punta[:8]}, vista la prima volta il {quando}. File diversi: {file}. Titolo: «{titolo}». "
            f"Chi l'ha mandata, secondo GitHub: {guardia.chi_e_stato(punta) or 'non si sa'}.")


def _rimetti(guardia: Guardia, strana: str, buona: Approvata) -> str:
    """Un salvataggio nuovo sopra quello strano, con i file approvati. Il conto si segna prima: se la corrente va via a metà,
    il giro dopo manda lo stesso salvataggio, non uno in più."""
    conto = guardia.conto
    if not conto["usato"]:
        messaggio = (f"Rimette l'ultima versione approvata da Titolare (registro, riga {buona.numero})\n\n"
                     f"La versione {strana} era in main senza il suo sì. Resta nella storia. Fatto da tools/ripristino_main.py (O42).")
        nuovo = guardia.testo(*FIRMA, "commit-tree", buona.albero, "-p", strana, "-m", messaggio)
        guardia.leggi("update-ref", f"refs/messe-da-parte/{strana}", strana)  # per capire dopo, anche se sparisce da GitHub
        conto = {"usato": True, "fatto": False, "strana": strana, "nuovo": nuovo, "storia": _racconta(guardia, strana, buona.albero)}
        guardia.segna(**conto)
    try:
        with guardia.permesso(PRIVATO, "write") as chiave:
            guardia.leggi("push", "--quiet", guardia.indirizzi[PRIVATO], f"{conto['nuovo']}:refs/heads/main", chiave=chiave)
    except (Aspetta, NonPronto):
        guardia.una_volta(f"non parte {conto['nuovo']}", "main: non riesco a rimettere la versione approvata",
                          f"In main c'è una versione senza il tuo sì. {conto['storia']} GitHub non prende il ripristino: riprovo a ogni "
                          f"giro. Le entrate sono chiuse. {TOGLI}")
        raise
    _scarica(guardia)
    if guardia.testo("rev-parse", "refs/progetto/main^{tree}") != buona.albero:
        raise Aspetta("dopo il ripristino main non ha i file giusti")
    return _rimessa(guardia)


def _rimessa(guardia: Guardia) -> str:
    conto = guardia.conto
    guardia.una_volta(conto["nuovo"], "main: ho rimesso la versione approvata",
                      f"In main era entrata una versione senza il tuo sì. {conto['storia']} Ho rimesso l'ultima approvata, con un "
                      f"salvataggio nuovo ({conto['nuovo'][:8]}). Le entrate sono chiuse finché non le riapri tu. {TOGLI} "
                      "Se succede un'altra volta spengo tutto.")
    guardia.segna(**{**conto, "fatto": True})
    guardia.registro["strana"].pop("main", None)
    return "main è tornato all'ultima versione approvata."


def _spegni_la_casa(guardia: Guardia) -> None:
    """Il pulsante «Ferma tutto»: lo leggono la casa, le unioni, i giri e la promozione."""
    esito = ferma_tutto.spegni(guardia.runs, guardia.processi, avvisa=lambda *_: None)
    if not esito["ok"]:
        raise NonPronto(esito["testo"])


def _chiudi_le_entrate(guardia: Guardia) -> None:
    guardia.catena.ferma()


def _spegni_il_portiere(guardia: Guardia) -> None:
    (guardia.portiere / portiere_progetto.ACCESO).unlink(missing_ok=True)


def _spegni_il_portachiavi(_guardia: Guardia) -> None:
    if not portachiavi.c_e():
        raise NonPronto("sta su Oracle: lì scrivi «sudo python3 /opt/portachiavi/portachiavi.py spegni»")
    portachiavi.chiedi({"cosa": "spegni"}, attesa=5)


def _spegni_i_si(_guardia: Guardia) -> None:
    raise NonPronto("sta su Cloudflare: da solo non fa entrare niente, ma spegnilo da lì")


SPEGNIMENTI = {"le entrate": _chiudi_le_entrate, "il portiere": _spegni_il_portiere, "la casa": _spegni_la_casa,
               "il portachiavi": _spegni_il_portachiavi, "il programma dei sì": _spegni_i_si}


def _spegni_tutto(guardia: Guardia) -> str:
    """Si ripete a ogni giro finché Titolare non azzera: un riavvio della macchina non riaccende niente."""
    with contextlib.suppress(OSError):  # anche con il disco pieno si spegne lo stesso
        (guardia.cartella / TUTTO_SPENTO).touch()
        _avvisa_che_spengo(guardia)
    rimasti = {}
    for nome, spegni in SPEGNIMENTI.items():
        try:
            spegni(guardia)
        except (RuntimeError, OSError, ValueError) as errore:  # RuntimeError: NonPronto e i «no» del portachiavi
            rimasti[nome] = f"{nome} ({errore})"
    if rimasti and guardia.registro.get("da_spegnere") != list(rimasti):
        guardia.registro["da_spegnere"] = list(rimasti)
        guardia.di("Da spegnere a mano", "Non ho potuto spegnere: " + "; ".join(rimasti.values()) + ".")
    return "Tutto spento. Resta vivo solo questo programma, per gli avvisi."


def _avvisa_che_spengo(guardia: Guardia) -> None:
    guardia.una_volta("spengo tutto", "main: seconda volta, spengo tutto",
                      "In main c'è di nuovo una versione senza il tuo sì. Questa volta non rimetto niente e spengo tutto. I lavori restano "
                      f"salvati. {TOGLI} Poi, quando hai capito, azzera il conto: solo dopo si può riaccendere.")
    guardia.manda()  # si tenta prima di spegnere, per pochi secondi; se non parte si riprova a ogni giro


# --- il giro --------------------------------------------------------------------------------------------------------

def _battito(foglio: Path) -> float:
    """Quando il portiere ha finito l'ultimo giro. Il foglio è suo: chi lo ha rubato può metterci un tubo o qualunque cosa."""
    aperto = os.open(foglio, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    with open(aperto, "rb") as lettura:
        if not stat.S_ISREG(os.fstat(aperto).st_mode):
            raise OSError
        return float(json.loads(lettura.read(1000))["finito"])


def _pezzo_spento(guardia: Guardia) -> str:
    """Se chi scrive il registro è spento, una riga che manca non vuol dire che qualcuno è entrato di nascosto."""
    if not (guardia.portiere / portiere_progetto.ACCESO).is_file():
        return "il portiere è spento"
    try:
        ultimo = _battito(guardia.portiere / "posta" / portiere_progetto.BATTITO)
    except (OSError, ValueError, KeyError, TypeError, OverflowError, RecursionError):
        ultimo = 0.0
    return "" if guardia.adesso - ultimo <= BATTITO else "il portiere non finisce un giro da più di un'ora"


def _chiedi(guardia: Guardia, motivo: str) -> str:
    """Non si sa chi ha ragione: si chiudono le entrate, non si tocca niente e si chiede."""
    chiuse = ""
    if guardia.modo == VERO:
        try:
            guardia.catena.ferma()
            chiuse = " Le entrate sono chiuse finché non le riapri tu."
        except OSError:
            chiuse = " Non riesco a chiudere le entrate: spegni il portiere."
    guardia.una_volta(f"dubbio: {motivo}", "main: serve che guardi tu", f"{motivo[:1].upper()}{motivo[1:]}. Non ho toccato main.{chiuse}")
    return f"Fermo: {motivo}."


def _aspetta_ancora(guardia: Guardia, ramo: str, va_bene: bool) -> bool:
    """Vero nei primi minuti. Conta da quando il ramo ha smesso di tornare, non dall'ultimo invio: se no basta continuare a mandare."""
    strane = guardia.registro.setdefault("strana", {})
    if va_bene:
        strane.pop(ramo, None)
        return False
    da_quando = strane.setdefault(ramo, guardia.adesso)
    guardia.salva()
    return 0 <= guardia.adesso - da_quando < PAZIENZA


def _guarda_main(guardia: Guardia, righe: list[dict[str, Any]]) -> str:
    try:
        pubblica = (guardia.cartella / PUBBLICA).read_bytes()
    except OSError:
        return _chiedi(guardia, SENZA_FIRMA)
    versioni = _approvate(guardia, righe, pubblica)
    buona, va_bene = _giusta(guardia, "main", versioni)
    punta = _punta(guardia, "main")
    if _aspetta_ancora(guardia, "main", va_bene):
        return "main non torna con il registro: aspetto qualche minuto prima di giudicare."
    if va_bene and buona:
        return _tutto_bene(guardia, punta, buona)
    if guardia.modo == AVVISI:
        guardia.una_volta(punta, "main: versione senza il tuo sì",
                          f"{_racconta(guardia, punta, buona.albero) if buona else f'Versione {punta[:8]}.'} Sono acceso solo per gli avvisi: "
                          "non ho toccato niente.")
        return "main ha una versione non approvata: ho solo avvisato."
    return _non_torna(guardia, punta, buona)


def _tutto_bene(guardia: Guardia, punta: str, buona: Approvata) -> str:
    for nome, oggetto in (("file", buona.albero), ("punta", buona.punta)):  # così non si perdono, anche se spariscono da GitHub
        guardia.leggi("update-ref", f"refs/approvata/{nome}", oggetto)
    if guardia.conto.get("nuovo") == punta and not guardia.conto.get("fatto"):
        return _rimessa(guardia)  # la corrente era andata via subito dopo l'invio
    return ""


def _non_torna(guardia: Guardia, punta: str, buona: Approvata | None) -> str:
    conto = guardia.conto
    riprende = conto.get("strana") == punta and conto.get("fatto") is False
    if conto["usato"] and not riprende:
        return _spegni_tutto(guardia)
    if not riprende and (spento := _pezzo_spento(guardia)):
        return _chiedi(guardia, f"in main c'è una versione che non conosco, ma {spento}")
    if not buona:
        return _chiedi(guardia, "nel registro non c'è nessuna versione approvata da rimettere")
    guardia.catena.ferma()
    return _rimetti(guardia, punta, buona)


def _guarda_sviluppo(guardia: Guardia, righe: list[dict[str, Any]]) -> str:
    versioni = _portate(righe)
    va_bene = not versioni or _giusta(guardia, BASE, versioni)[1]
    if _aspetta_ancora(guardia, BASE, va_bene) or va_bene:
        return ""
    return _chiedi(guardia, f"in {BASE} c'è una versione che il portiere non ha portato ({_punta(guardia, BASE)[:8]})")


def _guarda(guardia: Guardia) -> str:
    _scarica(guardia)  # prima GitHub e poi il registro: una riga «in arrivo» si scrive prima dell'invio, quindi si trova
    ricordo = guardia.registro.get("visto") or [0, ""]
    righe = guardia.catena.controlla((ricordo[0], ricordo[1]))
    if righe:
        guardia.registro["visto"] = [righe[-1]["n"], righe[-1]["impronta"]]
    detto = _guarda_main(guardia, righe) or _guarda_sviluppo(guardia, righe)
    if not detto:
        guardia.registro.pop("detto", None)
    return detto or "main e sviluppo sono quelli del registro."


def _non_posso(guardia: Guardia, errore: Exception) -> str:
    """Un guasto che passa non si dice: si dice se dura più di un'ora."""
    perche = str(errore) if isinstance(errore, (Aspetta, NonPronto)) else f"un controllo non risponde ({type(errore).__name__})"
    if guardia.adesso - guardia.registro.setdefault("muto", guardia.adesso) >= BATTITO:
        guardia.una_volta("muto", "main: non riesco a guardare", f"Da più di un'ora: {perche}.")
    return f"Non posso guardare: {perche}."


def un_giro(guardia: Guardia) -> str:
    if (guardia.cartella / TUTTO_SPENTO).exists():
        detto = _spegni_tutto(guardia)
    elif not guardia.modo:
        return "Il ripristino è spento."
    else:
        try:
            detto = _guarda(guardia)
            guardia.registro.pop("muto", None)
        except Rotto as errore:
            detto = _chiedi(guardia, str(errore))
        except (Aspetta, NonPronto, OSError, subprocess.SubprocessError) as errore:
            detto = _non_posso(guardia, errore)
        except Exception as errore:  # non previsto: può averlo voluto un ladro. Chi guarda main non cade mai zitto
            detto = _chiedi(guardia, f"un controllo è caduto ({type(errore).__name__})")
    guardia.manda()
    return detto


# --- chiavi e comandi -----------------------------------------------------------------------------------------------

@contextlib.contextmanager
def _permesso(aiutante: Aiutante, progetto: str, cosa: str) -> Iterator[str]:
    """Un permesso che si butta appena finito. Per scrivere servono anche i giri di GitHub, se la versione strana li ha cambiati."""
    dati = {"repositories": [progetto.split("/")[1]], "permissions": PERMESSI if cosa == "write" else {"contents": cosa}}
    dove = portiere_progetto._posto(aiutante, progetto)["id"]
    nuovo = aiutante._json(aiutante.domanda("POST", f"app/installations/{dove}/access_tokens", dati=dati), 201,
                           altrimenti="GitHub non dà il permesso al ripristino")["token"]
    try:
        yield nuovo
    finally:
        with contextlib.suppress(NonPronto):
            aiutante.domanda("DELETE", "installation/token", nuovo)


def prova(aiutante: Aiutante, portiere: Path) -> None:
    """`NonPronto`, con il motivo, se l'aiutante non è quello giusto."""
    with contextlib.suppress(OSError):
        if (portiere / "chiavi" / portiere_progetto.NUMERO).read_text(encoding="utf-8").strip() == aiutante.numero:
            raise NonPronto("il ripristino ha la stessa chiave del portiere: ne serve una diversa")
    posto = portiere_progetto._posto(aiutante, PRIVATO)
    if {voce: valore for voce, valore in posto["permissions"].items() if voce != "metadata"} != PERMESSI:
        raise NonPronto("i permessi dell'aiutante non sono quelli giusti: deve avere solo «Contents» e «Workflows», read and write")
    if posto.get("repository_selection") != "selected":
        raise NonPronto("l'aiutante del ripristino è montato su tutti i progetti: scegli solo il progetto")


def _vero(cartella: Path) -> Guardia:
    """La chiave si legge solo quando serve: senza, si può ancora spegnere e avvisare."""

    def permesso(progetto: str, cosa: str) -> contextlib.AbstractContextManager[str]:
        return _permesso(portiere_progetto._aiutante(cartella), progetto, cosa)

    def chi_e_stato(punta: str) -> str:
        """Lo dice GitHub: il nome scritto nel salvataggio lo può inventare chiunque."""
        with contextlib.suppress(NonPronto, ValueError, KeyError, TypeError), permesso(PRIVATO, "read") as chiave:
            aiutante = portiere_progetto._aiutante(cartella)
            mosse = aiutante._json(aiutante.domanda("GET", f"repos/{PRIVATO}/activity?ref=refs/heads/main&per_page=30", chiave), 200,
                                   altrimenti="GitHub non dice chi è stato")
            return next((str(mossa["actor"]["login"]) for mossa in mosse if mossa["after"] == punta), "")
        return ""

    return Guardia(cartella, time.time(), permesso=permesso, chi_e_stato=chi_e_stato,
                   prova_chiave=lambda: prova(portiere_progetto._aiutante(cartella), portiere_progetto.CARTELLA))


def _solo_lui(argv: list[str], parola: str) -> None:
    if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
        raise NonPronto("questo lo fa solo Titolare: una sessione di Claude non può")
    if argv != ["--conferma", parola]:
        raise NonPronto(f"serve la conferma: --conferma {parola}")


def _accendi(guardia: Guardia, modo: str) -> str:
    if (guardia.cartella / TUTTO_SPENTO).exists():
        raise NonPronto(PRIMA_AZZERA)
    guardia.catena.controlla()
    if not (guardia.cartella / PUBBLICA).is_file():
        raise NonPronto(SENZA_FIRMA)
    guardia.prova_chiave()
    (guardia.cartella / MODO).write_text(modo, encoding="utf-8")
    if modo == AVVISI:
        return "Acceso solo per gli avvisi: non tocca niente."
    return "Acceso davvero. " + ("Il conto è già usato: se succede, spegne tutto." if guardia.conto["usato"] else "Il conto è a zero.")


def _riapri(guardia: Guardia, azzera: bool) -> str:
    if not azzera and (guardia.cartella / TUTTO_SPENTO).exists():
        raise NonPronto(PRIMA_AZZERA)
    guardia.catena.controlla()  # con la storia rotta non si riapre
    if azzera:
        guardia.segna(usato=False)
        (guardia.cartella / TUTTO_SPENTO).unlink(missing_ok=True)
    guardia.registro = {nome: guardia.registro.get(nome) for nome in ("visto", "da_dire", "arrivate") if nome in guardia.registro}
    guardia.salva()
    guardia.catena.riapri()
    return "Fatto: i lavori possono di nuovo entrare." + (" Il conto è a zero. Ciò che era spento lo riaccendi tu." if azzera
                                                          else " Il conto resta com'era.")


def _giro_da_solo(cartella: Path, guardia: Callable[[Path], Guardia]) -> str:
    with portiere_progetto._da_solo(cartella) as solo:
        return un_giro(guardia(cartella)) if solo else "Un altro giro sta già lavorando."


def _stato(cartella: Path) -> str:
    detto = {"": "Il ripristino è spento.", AVVISI: "Acceso solo per gli avvisi.", VERO: "Acceso davvero."}[Guardia(cartella, 0).modo]
    return detto + (" Ha spento tutto: aspetta Titolare." if (cartella / TUTTO_SPENTO).exists() else "")


def _azione(argv: list[str], cartella: Path, guardia: Callable[[Path], Guardia]) -> str:
    match argv:
        case ["giro"]:
            return _giro_da_solo(cartella, guardia)
        case ["accendi", "avvisi"]:
            return _accendi(guardia(cartella), AVVISI)
        case ["accendi", "vero", *resto]:
            _solo_lui(resto, "RIPRISTINA")
            return _accendi(guardia(cartella), VERO)
        case ["riapri" | "azzera" as cosa, *resto]:
            _solo_lui(resto, cosa.upper())
            return _riapri(guardia(cartella), cosa == "azzera")
        case ["spegni"]:
            (cartella / MODO).unlink(missing_ok=True)
            return "Il ripristino è spento."
        case ["stato"]:
            return _stato(cartella)
    raise NonPronto("comando sconosciuto: giro, accendi avvisi, accendi vero, riapri, azzera, stato, spegni")


def main(argv: list[str] | None = None, cartella: Path = CARTELLA, guardia: Callable[[Path], Guardia] = _vero) -> int:
    try:
        print(_azione(sys.argv[1:] if argv is None else argv, cartella, guardia))
    except (NonPronto, OSError) as errore:
        print(f"NON FATTO: {errore}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
