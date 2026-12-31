"""«Questo computer è pronto?»: dice in parole semplici cosa manca per accenderci la casa (ordine O06).

    python -m tools.pronto_per

Guarda i programmi e i NOMI delle chiavi (se c'è un valore o no): nessun valore viene mai stampato.
Le righe che cominciano con «Avviso:» si leggono ma non sono mancanze: il computer resta pronto.
Fra questi c'è chi è rimasto indietro: un programma più vecchio di quello voluto o, sul Mac, uno mai studiato per Oracle
(il foglio è tools/programmi_voluti.py, ordine O20). Se il clone è aggiornato lo dice `python -m tools.specchio_casa stato`.
Su Linux le due chiavi di Telegram contano solo se stanno nel file che leggono i servizi: scritte nel Terminale o nel
`.env` del progetto l'ufficio non le vedrebbe, e gli avvisi non arriverebbero.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from tools import programmi_voluti, render_check
from tools import sistema as sportello

RADICE = Path(__file__).resolve().parent.parent
CHIAVI = ("FREELLMAPI_BASE_URL", "FREELLMAPI_API_KEY", "DATABASE_URL",
          "SONAR_HOST_URL", "SONAR_ORGANIZATION", "SONAR_TOKEN")
CHIAVI_LINUX = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")  # come tools/telegram_notifica.CHIAVI
FILE_CHIAVI = ".env"  # nella cartella del progetto
AMBIENTE_LINUX = Path(".config") / "ai-software-house" / "ambiente.env"  # lo leggono i servizi (tools/servizi_elenco)
AVVISO = "Avviso:"
IPHONE = f"{AVVISO} L'iPhone finto non esiste su questo computer: le prove sul telefono si fanno nel browser"

GITHUB = "Manca il collegamento con GitHub (gh): la casa non può aprire né unire le richieste."
# Per ogni sistema: programma → frase che dice cosa manca e cosa fare
PROGRAMMI = {
    "mac": {
        "git": "Manca git: la casa non può salvare il lavoro. Installa: brew install git",
        "gh": f"{GITHUB} Installa: brew install gh, poi: gh auth login",
        "node": "Manca Node.js: le pagine e le loro prove non girano. Installa: brew install node",
        # Sul Mac l'app di Tailscale può esserci senza il suo comando: per questo è solo un avviso
        "tailscale": f"{AVVISO} non trovo il comando tailscale. Se usi l'app di Tailscale ed è collegata, va bene lo stesso",
        "sandbox-exec": "Manca il recinto: le prove non possono girare al sicuro. Fa parte di macOS: controlla il sistema",  # solo-mac: ok
        "launchctl": "Manca il programma che tiene accesi i servizi. Fa parte di macOS: controlla il sistema",  # solo-mac: ok
    },
    "linux": {
        "git": "Manca git: la casa non può salvare il lavoro. Installa: sudo apt install git",
        "gh": f"{GITHUB} Installa: sudo apt install gh, poi: gh auth login",
        "node": "Manca Node.js: le pagine e le loro prove non girano. Installa: sudo apt install nodejs npm",
        "tailscale": "Manca Tailscale, la rete privata per raggiungere la casa da fuori. Installalo da tailscale.com/download",
        "bwrap": "Manca il recinto (bwrap): le prove non possono girare al sicuro. Installa: sudo apt install bubblewrap",
        "systemctl": "Manca il programma che tiene accesi i servizi (systemctl): serve un Linux con systemd",
    },
}


def _manca(ambiente, chiave: str) -> bool:
    return not (ambiente.get(chiave) or "").strip()


def mancanti(sistema: str, ha=sportello.ha, ambiente=os.environ, servizi=None) -> list[str]:
    """Una frase per ogni cosa che manca; su Linux anche l'avviso sull'iPhone, che comincia con «Avviso:».

    `servizi`: le chiavi che vedono i servizi di Linux (quelle del loro file). Se non lo dai vale `ambiente`."""
    if sistema not in PROGRAMMI:
        return ["Questo computer non è né un Mac né un Linux: la casa qui non sa girare."]
    righe = [frase for programma, frase in PROGRAMMI[sistema].items() if not ha(programma)]
    righe += [f"Manca la chiave {chiave}: scrivila nel file .env del progetto" for chiave in CHIAVI
              if _manca(ambiente, chiave)]
    if sistema == "linux":
        visti = ambiente if servizi is None else servizi
        righe += [f"Manca la chiave {chiave} nel file ~/{AMBIENTE_LINUX.as_posix()}: i servizi leggono solo quello, "
                  "e senza gli avvisi non arrivano" for chiave in CHIAVI_LINUX if _manca(visti, chiave)]
        righe.append(IPHONE)
    return righe


def _con_valore(testo: str) -> set[str]:
    """I nomi che in un file di chiavi hanno un valore; i valori non escono da qui."""
    nomi = set()
    for riga in testo.splitlines():
        nome, uguale, valore = riga.strip().removeprefix("export ").partition("=")
        valore = valore.strip()
        if uguale and not valore.startswith("#") and valore.strip("\"'").strip():
            nomi.add(nome.strip())
    return nomi


def _nomi(file: Path, righe: list[str]) -> dict[str, str]:
    """I nomi con un valore in un file di chiavi (mai i valori). Se il file c'è ma non si legge lo dice in `righe`."""
    if not file.is_file():
        return {}
    try:
        return dict.fromkeys(_con_valore(file.read_text(encoding="utf-8", errors="replace")), "c'è")
    except OSError:  # il testo dell'errore non si stampa: meglio non rischiare di mostrare un valore
        righe.append(f"Non riesco a leggere {file}: controlla i permessi del file")
        return {}


def main(sistema: str | None = None, ha=sportello.ha, ambiente=None, casa: Path = RADICE,
         casa_utente: Path | None = None, uscita=None, programmi: list[str] | None = None,
         browser=None) -> int:
    sistema = sistema or sportello.nome()
    uscita = uscita or sys.stdout
    righe: list[str] = []
    chiavi = dict(os.environ if ambiente is None else ambiente) | _nomi(casa / FILE_CHIAVI, righe)
    servizi = None
    if sistema == "linux":
        servizi = _nomi((casa_utente or Path.home()) / AMBIENTE_LINUX, righe)
        chiavi |= servizi
    if not (casa / ".venv" / "bin" / "python").exists():
        righe.append("Manca la cartella .venv del progetto: ufficio e pulizia non possono partire. Dalla cartella del "
                     "progetto: python3 -m venv .venv, poi: .venv/bin/pip install -r requirements.txt")
    righe += mancanti(sistema, ha, chiavi, servizi)
    if browser and not browser():
        righe.append(f"{AVVISO} Manca il browser per le prove delle pagine (non c'è o non parte): si saltano. Installa: "
                     ".venv/bin/pip install -r requirements.txt, poi: .venv/bin/playwright install chromium (su Linux anche: sudo .venv/bin/playwright install-deps chromium)")
    righe += [f"{AVVISO} {riga}" for riga in programmi or []]
    pronto = all(riga.startswith(AVVISO) for riga in righe)
    for riga in (["Questo computer è pronto"] if pronto else []) + righe:
        print(riga, file=uscita)
    return 0 if pronto else 1


if __name__ == "__main__":
    sys.exit(main(programmi=programmi_voluti.avvisi(sportello.nome()),
                  browser=render_check.c_e_un_browser))
