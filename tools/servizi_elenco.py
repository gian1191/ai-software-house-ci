"""Il foglio unico dei servizi che devono stare accesi, tradotto per launchd (Mac) e per systemd (Linux).

Ordine O04a. I valori vengono da tools/office_service.sh, tools/unioni-automatiche-installa.sh e
tools/pulizia_tutta.plist.esempio. Qui si scrivono solo dei testi: non si accende e non si spegne niente (quello lo fa
tools/servizi_installa.sh).

    python -m tools.servizi_elenco scrivi <launchd|systemd> <cartella della casa> [clone | giri | giri-mac | prove | checklist | sessioni | unisci]
    python -m tools.servizi_elenco nomi <launchd|systemd> [clone | giri | giri-mac | prove | checklist | sessioni | unisci]

Con «clone» (ordine O20) si parla del solo servizio che tiene aggiornata la copia su Oracle: sta acceso mentre gli altri
tre, che fanno lavorare la casa, lì sono spenti. Con «giri» (ordine O24) si parla del solo servizio che lancia i giri
pubblici da solo, sempre su Oracle. Con «prove» (ordine O26) si parla del solo servizio che fa la prova di
unione, sempre su Oracle. Con «checklist» (ordine O35) si parla del solo servizio che manda la checklist su Telegram: sta
acceso su un computer solo, oggi il Mac. Con «sessioni» (ordine O36) si parla del solo servizio che apre le sessioni di
Claude: per ora solo sul Mac. Con «giri-mac» (ordine O27) si parla del solo servizio che fa il pezzo dei giri del Mac.
Con «unisci» (ordine O37) si parla dei due servizi che uniscono da soli i lavori pronti e che guardano se il primo è vivo.

Dove scrivere non si dice da fuori: è il posto fisso in cui il gestore cerca i suoi file, dentro la cartella
dell'utente, e ogni file passa da tools/percorso_sicuro (un rimando che porta fuori da lì viene rifiutato).
"""
from __future__ import annotations

import plistlib
import sys
from dataclasses import dataclass
from pathlib import Path

from tools import percorso_sicuro, sistema

# Le chiavi di Telegram su Linux: i servizi non leggono l'ambiente del Terminale. Il «-» vuol dire «se c'è».
AMBIENTE_LINUX = "-%h/.config/ai-software-house/ambiente.env"
USO = "Uso: python -m tools.servizi_elenco scrivi <launchd|systemd> <casa> [clone | giri | giri-mac | prove | checklist | sessioni | unisci] | nomi <launchd|systemd> [clone | giri | giri-mac | prove | checklist | sessioni | unisci]"
# Dove ogni gestore cerca i suoi file, dentro la cartella dell'utente
POSTI = {"launchd": Path("Library") / "LaunchAgents",  # solo-mac: ok (il posto dei fogli sul Mac)
         "systemd": Path(".config") / "systemd" / "user"}


@dataclass(frozen=True)
class Servizio:
    nome: str                       # il nome per launchd
    corto: str                      # la fine del nome dei file per systemd
    comando: tuple[str, ...]        # «{casa}» diventa la cartella del progetto
    registro: str                   # nome del file nella cartella dei registri
    ogni_minuti: int | None = None  # None: sempre acceso
    variabili: tuple[tuple[str, str], ...] = ()
    percorsi_mac: str = ""          # PATH, solo per chi ne ha bisogno
    percorsi_linux: str = ""
    attesa: int = 0                 # secondi prima di ripartire, per chi è sempre acceso

    def argomenti(self, casa: Path) -> list[str]:
        return [parte.replace("{casa}", str(casa)) for parte in self.comando]

    def ambiente(self, gestore: str) -> dict[str, str]:
        percorsi = self.percorsi_mac if gestore == "launchd" else self.percorsi_linux.replace("{utente}", str(Path.home()))
        return dict(self.variabili) | ({"PATH": percorsi} if percorsi else {})

    @property
    def unita(self) -> str:
        return f"ai-software-house-{self.corto}"


SERVIZI = (
    Servizio("com.ai-software-house.office", "office",
             ("{casa}/.venv/bin/python", "-m", "tools.visual_office", "--wait-port"),
             "ai-software-house-office.log", variabili=(("PYTHONUNBUFFERED", "1"),), attesa=10),
    Servizio("com.ai-software-house.unioni-automatiche", "unioni-automatiche",
             ("/bin/bash", "{casa}/tools/unioni_automatiche.sh"), "ai-software-house-unioni.log", ogni_minuti=25),
    Servizio("com.ai-software-house.pulizia", "pulizia",
             ("{casa}/.venv/bin/python", "-m", "tools.pulizia_tutta", "--esegui", "--cwd", "{casa}"),
             "ai-software-house-pulizia.log", ogni_minuti=10,
             percorsi_mac="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin",  # solo-mac: ok (PATH del Mac)
             percorsi_linux="/usr/local/bin:/usr/bin:/bin"),
)

# O20: la copia su Oracle segue main da sola. Non fa lavorare la casa: per questo non sta con gli altri tre.
ALLINEA = Servizio("com.ai-software-house.allinea", "allinea", ("{casa}/.venv/bin/python", "-m", "tools.allinea_copia"),
                   "ai-software-house-allinea.log", ogni_minuti=10,
                   percorsi_linux="{utente}/.local/bin:/usr/local/bin:/usr/bin:/bin")
# O24: su Oracle lancia i giri pubblici delle richieste e scrive l'esito. Non fa lavorare la casa.
GIRI = Servizio("com.ai-software-house.giri", "giri", ("{casa}/.venv/bin/python", "-m", "tools.giri_da_soli"),
                "ai-software-house-giri.log", ogni_minuti=10, percorsi_linux=ALLINEA.percorsi_linux)
# O26: su Oracle fa la prova di unione delle richieste pronte e scrive l'esito. Non unisce.
PROVE = Servizio("com.ai-software-house.prove", "prove", ("{casa}/.venv/bin/python", "-m", "tools.prova_da_sola"),
                 "ai-software-house-prove.log", ogni_minuti=10, percorsi_linux=ALLINEA.percorsi_linux)
# O35: la checklist dei lavori su Telegram. Guarda soltanto. Uguale sui due, ma acceso su uno solo: se no arriva due volte.
CHECKLIST = Servizio("com.ai-software-house.checklist", "checklist", ("{casa}/.venv/bin/python", "-m", "tools.checklist_lavori"),
                     "ai-software-house-checklist.log", ogni_minuti=10, percorsi_mac=SERVIZI[2].percorsi_mac, percorsi_linux=ALLINEA.percorsi_linux)
# O36: apre la prossima sessione di Claude quando c'è posto. Per ora solo sul Mac: lo rifiuta tools/servizi_installa.sh.
SESSIONI = Servizio("com.ai-software-house.sessioni", "sessioni", ("{casa}/.venv/bin/python", "-m", "tools.apri_sessioni"),
                    "ai-software-house-sessioni.log", ogni_minuti=10, percorsi_mac=SERVIZI[2].percorsi_mac, percorsi_linux=ALLINEA.percorsi_linux)
# O27: sul Mac aggiorna il main della copia pubblica e fa i giri delle richieste con l'etichetta giro-mac. Mai su Oracle.
GIRI_MAC = Servizio("com.ai-software-house.giri-mac", "giri-mac", ("{casa}/.venv/bin/python", "-m", "tools.giri_del_mac"),
                    "ai-software-house-giri-mac.log", ogni_minuti=10, percorsi_mac=SERVIZI[2].percorsi_mac)
# O37: unisce in sviluppo i lavori già pronti; il secondo avvisa se il primo si ferma. Per ora solo sul Mac, come le sessioni.
UNISCI = Servizio("com.ai-software-house.unisci", "unisci", ("{casa}/.venv/bin/python", "-m", "tools.unisci_pronte"),
                  "ai-software-house-unisci.log", ogni_minuti=10, percorsi_mac=SERVIZI[2].percorsi_mac, percorsi_linux=ALLINEA.percorsi_linux)
GUARDIA_UNISCI = Servizio("com.ai-software-house.guardia-unisci", "guardia-unisci", ("{casa}/.venv/bin/python", "-m", "tools.guardia_unisci"),
                          "ai-software-house-guardia-unisci.log", ogni_minuti=10, percorsi_mac=SERVIZI[2].percorsi_mac, percorsi_linux=ALLINEA.percorsi_linux)
GRUPPI = {"casa": SERVIZI, "clone": (ALLINEA,), "giri": (GIRI,), "giri-mac": (GIRI_MAC,), "prove": (PROVE,), "checklist": (CHECKLIST,), "sessioni": (SESSIONI,),
          "unisci": (UNISCI, GUARDIA_UNISCI)}


def _registro(servizio: Servizio, registri: Path | None) -> str:
    return str((registri or sistema.cartella_registri()) / servizio.registro)


def testo_launchd(servizio: Servizio, casa: Path, registri: Path | None = None) -> str:
    """Il foglio di launchd (XML) di un servizio."""
    foglio: dict = {"Label": servizio.nome, "ProgramArguments": servizio.argomenti(casa)}
    if ambiente := servizio.ambiente("launchd"):
        foglio["EnvironmentVariables"] = ambiente
    foglio |= {"WorkingDirectory": str(casa), "RunAtLoad": True}
    if servizio.ogni_minuti:
        foglio["StartInterval"] = servizio.ogni_minuti * 60
    else:
        foglio |= {"KeepAlive": True, "ThrottleInterval": servizio.attesa}
    foglio["StandardOutPath"] = foglio["StandardErrorPath"] = _registro(servizio, registri)
    return plistlib.dumps(foglio, sort_keys=False).decode("utf-8")


def _fisso(testo: str) -> str:
    """systemd legge «%» come inizio di un segnaposto: raddoppiato vale un «%» vero."""
    return testo.replace("%", "%%")


def _virgolette(testo: str) -> str:
    """Per ExecStart ed Environment, le sole righe in cui systemd toglie le virgolette."""
    return '"' + _fisso(testo).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _servizio_systemd(servizio: Servizio, casa: Path, registri: Path | None) -> str:
    registro = "append:" + _fisso(_registro(servizio, registri))
    comando = " ".join(_virgolette(parte).replace("$", "$$") for parte in servizio.argomenti(casa))
    righe = ["[Unit]", f"Description={servizio.nome}", "", "[Service]",
             "Type=oneshot" if servizio.ogni_minuti else "Type=simple",
             f"WorkingDirectory={_fisso(str(casa))}",
             *(f"Environment={_virgolette(f'{k}={v}')}" for k, v in servizio.ambiente("systemd").items()),
             f"EnvironmentFile={AMBIENTE_LINUX}",
             f"ExecStart={comando}",
             f"StandardOutput={registro}", f"StandardError={registro}"]
    if not servizio.ogni_minuti:
        righe += ["Restart=always", f"RestartSec={servizio.attesa}", "", "[Install]", "WantedBy=default.target"]
    return "\n".join(righe) + "\n"


def _timer_systemd(servizio: Servizio) -> str:
    righe = ["[Unit]", f"Description={servizio.nome} ogni {servizio.ogni_minuti} minuti", "",
             "[Timer]", "OnActiveSec=10s", f"OnUnitActiveSec={servizio.ogni_minuti}min", "",
             "[Install]", "WantedBy=timers.target"]
    return "\n".join(righe) + "\n"


def testo_systemd(servizio: Servizio, casa: Path, registri: Path | None = None) -> dict[str, str]:
    """I file di systemd (modalità utente) di un servizio: nome del file → testo. Il primo è il `.service`."""
    file = {f"{servizio.unita}.service": _servizio_systemd(servizio, casa, registri)}
    if servizio.ogni_minuti:
        file[f"{servizio.unita}.timer"] = _timer_systemd(servizio)
    return file


def cartella_del_gestore(gestore: str, casa_utente: Path | None = None) -> Path:
    """Il posto fisso dei file del gestore. Se un rimando lo porta fuori dalla cartella dell'utente: ValueError."""
    utente = Path(casa_utente) if casa_utente is not None else Path.home()
    posto = POSTI["launchd"] if gestore == "launchd" else POSTI["systemd"]  # mai un pezzo di percorso preso da fuori
    return percorso_sicuro.dentro(utente / posto, utente)


def _file(servizio: Servizio, gestore: str, casa: Path) -> dict[str, str]:
    if gestore == "launchd":
        return {f"{servizio.nome}.plist": testo_launchd(servizio, casa)}
    return testo_systemd(servizio, casa)


def nomi(gestore: str, cartella: Path, servizi: tuple[Servizio, ...] = SERVIZI) -> list[tuple[str, Path]]:
    """Per ogni servizio il nome da accendere e il suo file principale (con un timer si accende il timer)."""
    if gestore == "launchd":
        return [(servizio.nome, cartella / f"{servizio.nome}.plist") for servizio in servizi]
    principali = [f"{servizio.unita}.{'timer' if servizio.ogni_minuti else 'service'}" for servizio in servizi]
    return [(nome, cartella / nome) for nome in principali]


def scrivi(gestore: str, casa: Path, cartella: Path | None = None,
           servizi: tuple[Servizio, ...] = SERVIZI) -> list[tuple[str, Path]]:
    """Scrive i file per il gestore nel suo posto (o in `cartella`) e dice, per ogni servizio, il nome da accendere e
    il suo file principale. Prima controlla tutti i percorsi: se uno porta fuori dalla cartella non scrive niente."""
    cartella = cartella_del_gestore(gestore) if cartella is None else Path(cartella)
    cartella.mkdir(parents=True, exist_ok=True)
    da_scrivere = [(percorso_sicuro.dentro(cartella / nome, cartella), testo)
                   for servizio in servizi for nome, testo in _file(servizio, gestore, casa).items()]
    for file, testo in da_scrivere:
        file.write_text(testo, encoding="utf-8")
    return nomi(gestore, cartella, servizi)


def main(argomenti: list[str] | None = None) -> int:
    argomenti = sys.argv[1:] if argomenti is None else argomenti
    gruppo = argomenti[-1] if argomenti[-1:] in ([nome] for nome in GRUPPI if nome != "casa") else "casa"
    argomenti = argomenti if gruppo == "casa" else argomenti[:-1]
    cosa, gestore, *resto = argomenti if len(argomenti) >= 2 else ["", ""]
    if gestore not in POSTI or (cosa, len(resto)) not in (("scrivi", 1), ("nomi", 0)):
        print(USO, file=sys.stderr)
        return 2
    try:
        servizi = GRUPPI[gruppo]
        elenco = (scrivi(gestore, Path(resto[0]), servizi=servizi) if cosa == "scrivi"
                  else nomi(gestore, cartella_del_gestore(gestore), servizi))
    except ValueError:
        print("Non scrivo i file dei servizi: il loro posto porta fuori dalla cartella dell'utente.", file=sys.stderr)
        return 1
    for nome, file in elenco:
        print(f"{nome}\t{file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
