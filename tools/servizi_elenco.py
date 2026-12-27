"""Il foglio unico dei servizi che devono stare accesi, tradotto per launchd (Mac) e per systemd (Linux).

Ordine O04a. I valori vengono da tools/office_service.sh, tools/unioni-automatiche-installa.sh e
tools/pulizia_tutta.plist.esempio. Qui si scrivono solo dei testi: non si accende e non si spegne niente (quello lo fa
tools/servizi_installa.sh).

    python -m tools.servizi_elenco scrivi <launchd|systemd> <cartella della casa> <cartella dove scrivere>
"""
from __future__ import annotations

import plistlib
import sys
from dataclasses import dataclass
from pathlib import Path

from tools import sistema

# Le chiavi di Telegram su Linux: i servizi non leggono l'ambiente del Terminale. Il «-» vuol dire «se c'è».
AMBIENTE_LINUX = "-%h/.config/ai-software-house/ambiente.env"
USO = "Uso: python -m tools.servizi_elenco scrivi <launchd|systemd> <casa> <cartella>"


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
        percorsi = self.percorsi_mac if gestore == "launchd" else self.percorsi_linux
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


def scrivi(gestore: str, casa: Path, cartella: Path) -> list[tuple[str, Path]]:
    """Scrive i file per il gestore e dice, per ogni servizio, il nome da accendere e il suo file principale."""
    cartella.mkdir(parents=True, exist_ok=True)
    accesi: list[tuple[str, Path]] = []
    for servizio in SERVIZI:
        if gestore == "launchd":
            file = {f"{servizio.nome}.plist": testo_launchd(servizio, casa)}
        else:
            file = testo_systemd(servizio, casa)
        for nome, testo in file.items():
            (cartella / nome).write_text(testo, encoding="utf-8")
        principale = list(file)[-1]  # con un timer si accende il timer
        accesi.append((servizio.nome if gestore == "launchd" else principale, cartella / principale))
    return accesi


def main(argomenti: list[str] | None = None) -> int:
    argomenti = sys.argv[1:] if argomenti is None else argomenti
    if len(argomenti) != 4 or argomenti[0] != "scrivi" or argomenti[1] not in ("launchd", "systemd"):
        print(USO, file=sys.stderr)
        return 2
    for nome, file in scrivi(argomenti[1], Path(argomenti[2]), Path(argomenti[3])):
        print(f"{nome}\t{file}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
