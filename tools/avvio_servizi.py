"""Accende i servizi della casa dopo un riavvio del Mac: OrbStack (o Docker) e i tre contenitori.

Uso (a mano o dal job di avvio, vedi docs/avvio-servizi.plist.esempio):
    python -m tools.avvio_servizi
Non crea e non scrive mai password: i contenitori già creati si riaccendono con «docker start»; quelli mancanti
si creano con «docker compose» solo se databases/.env e databases/freellmapi.env li hanno già.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from tools import trova_eseguibile

RADICE = Path(__file__).resolve().parent.parent
CONTENITORI = ("ash-postgres", "ash-chromadb", "ash-freellmapi")
APPLICAZIONI = ("OrbStack", "Docker")
GIRI_ATTESA = 36
SECONDI_ATTESA = 5


def lancia(comando: list[str], esegui=subprocess.run) -> tuple[bool, str]:
    try:
        esito = esegui(comando, capture_output=True, text=True, timeout=300)
    except (OSError, subprocess.SubprocessError):
        return False, ""
    return esito.returncode == 0, esito.stdout


def accendi_docker(docker: str, esegui=subprocess.run, dormi=time.sleep) -> bool:
    """Vero se Docker risponde, aprendo prima l'applicazione se serve (aspetta al massimo 3 minuti)."""
    if lancia([docker, "info"], esegui)[0]:
        return True
    if not any(lancia(["open", "-g", "-a", nome], esegui)[0] for nome in APPLICAZIONI):
        return False
    for _ in range(GIRI_ATTESA):
        dormi(SECONDI_ATTESA)
        if lancia([docker, "info"], esegui)[0]:
            return True
    return False


def si_puo_creare(radice: Path) -> bool:
    """Vero se i file con le password ci sono già (si guarda solo che esistano, i valori non si stampano)."""
    try:
        ambiente = (radice / "databases" / ".env").read_text(encoding="utf-8")
    except OSError:
        return False
    return "POSTGRES_PASSWORD=" in ambiente and (radice / "databases" / "freellmapi.env").is_file()


def avvia(radice: Path = RADICE, esegui=subprocess.run, dormi=time.sleep) -> tuple[bool, list[str]]:
    docker = trova_eseguibile.trova("docker", os.environ.get("PATH", ""), str(Path.home())) or "docker"
    if not accendi_docker(docker, esegui, dormi):
        return False, ["Docker/OrbStack non si accende: aprilo a mano."]
    risposto, elenco = lancia([docker, "ps", "-a", "--format", "{{.Names}}"], esegui)
    if not risposto:
        return False, ["Docker non elenca i contenitori."]
    presenti = [n for n in CONTENITORI if n in elenco.split()]
    mancanti = [n for n in CONTENITORI if n not in presenti]
    righe, bene = [], True
    for nome in presenti:
        acceso = lancia([docker, "start", nome], esegui)[0]
        bene = bene and acceso
        righe.append(f"{nome}: {'acceso' if acceso else 'NON si accende'}")
    if not mancanti:
        return bene, righe
    if not si_puo_creare(radice):
        return False, [*righe, f"Mancano {', '.join(mancanti)} e non ci sono i file con le password "
                               "(databases/.env e databases/freellmapi.env): non creo niente."]
    compose = str(radice / "databases" / "docker-compose.yml")
    creati = lancia([docker, "compose", "-f", compose, "up", "-d"], esegui)[0]
    righe.append(f"{', '.join(mancanti)}: {'creati' if creati else 'NON creati'}")
    return bene and creati, righe


def main() -> int:
    bene, righe = avvia()
    print("\n".join(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {r}" for r in righe))
    return 0 if bene else 1


if __name__ == "__main__":
    sys.exit(main())
