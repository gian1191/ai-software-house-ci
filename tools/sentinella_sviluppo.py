"""Sentinella di sviluppo: dice a Titolare PRIMA della promozione se Sonar boccerebbe sviluppo.

Prima stava fuori dal progetto (~/.house-notify/sentinella-sviluppo/sentinella.py); ordine K75 dell'8/12/2026.
Lanciata ogni 20 minuti (mai più fitto) fa qualcosa solo se:
  - il file `attivo` nella sua cartella contiene 1 (l'interruttore resta fuori dal progetto: SENTINELLA_CARTELLA,
    predefinita ~/.house-notify/sentinella-sviluppo);
  - origin/sviluppo ha commit che main non ha, e non è già stato controllato.
Poi manda sviluppo alla copia pubblica con il portiere del progetto (tools.pubblico_giro) e legge Sonar del progetto
copia con lo stesso blocco «non peggiorare» della promozione. Avvisa una sola volta per commit: rosso (con il motivo)
o verde.
C97: se i controlli stanno ancora girando (esito `Attesa`) tace e il giro dopo ricontrolla; prima di avvisare rilegge
main, e se il lavoro è già pubblicato tace.
Nel repo fa solo «git fetch»; non cambia ramo né file.
C115: se è in corso una promozione (lanciata a mano, o dentro le pulizie con il suo segno in runs/) non manda niente.
G40: un errore del portiere è un'attesa (il giro dopo riprova) finché non è lo stesso per GIRI_FERMO giri di fila;
da lì avvisa «Sviluppo non promuovibile: il portiere è fermo da N giri», una volta sola per errore (file `fermo`).
Uso: python -m tools.sentinella_sviluppo [installa]
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

from tools import ferma_tutto, notifica_esito, sistema

RADICE = Path(__file__).resolve().parent.parent
CARTELLA = Path(os.environ.get("SENTINELLA_CARTELLA") or Path.home() / ".house-notify" / "sentinella-sviluppo")
REPO = Path(os.environ.get("SENTINELLA_REPO") or Path.home() / "Ai-Software-House")
RIPROVO = "riprovo al prossimo giro"  # la stessa frase che scrive il portiere quando si ferma senza un esito
# G40: la riga che il portiere scrive accanto a RIPROVO (tools.pubblico_giro.riprovo); una prova controlla che combacino
FERMO_DA = re.compile(r"stesso errore da (\d+) giri di fila \(impronta ([0-9a-f]+)\)")
GIRI_FERMO = 6  # dal sesto giro con lo stesso errore non è più un'attesa
NON_SUPERATI = "controlli sul repo copia pubblico non superati: "
VERDE, IN_ATTESA = 0, 3  # uscite del portiere: 1 rosso o errore, 2 bloccato dallo scanner
TEMPO_GIRO = 600
ETICHETTA = "com.ai-software-house.sentinella-sviluppo"
OGNI = 1200  # secondi tra due giri


class Attesa(str):
    """Un motivo che non è un rosso: i controlli non sono finiti, il giro dopo si ricontrolla."""


def dice(testo: str) -> None:
    print(time.strftime("%F %T"), testo, flush=True)


def leggi(nome: str) -> str:
    try:
        return (CARTELLA / nome).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def git(*argomenti: str, esegui=subprocess.run):
    return esegui(["git", "-C", str(REPO), *argomenti], capture_output=True, text=True, timeout=120,
                  env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))


def candidata(albero: str, esegui=subprocess.run) -> tuple[int, str, str]:
    """(esito, commit sulla copia, ultima riga) dal portiere del progetto, con il titolo delle promozioni."""
    from tools import promozione_pubblica, titoli_pubblici

    comando = [sys.executable, "-B", "-m", "tools.pubblico_giro", "--candidata", albero,
               "--titolo", titoli_pubblici.PROMOZIONE]
    try:
        r = esegui(comando, cwd=str(RADICE), capture_output=True, text=True, timeout=TEMPO_GIRO, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        return 1, "", f"il portiere della copia pubblica non ha risposto ({type(errore).__name__})"
    trovata = promozione_pubblica.CANDIDATA.search(r.stdout)
    righe = (r.stdout.strip() or r.stderr.strip()).splitlines()
    dettaglio = righe[-1] if righe else "nessuna spiegazione"
    if r.returncode == VERDE and not trovata:
        return 1, "", "il portiere dice verde ma non quale commit ha controllato"
    if r.returncode not in (VERDE, IN_ATTESA) and RIPROVO in r.stdout:
        # rete caduta o elenco delle parole private mancante: non è un rosso del lavoro, il giro dopo lo ricontrolla
        contati = FERMO_DA.search(r.stdout)
        dettaglio += f" ({RIPROVO}: {contati[0]})" if contati else f" ({RIPROVO})"
    return r.returncode, trovata[1] if trovata else "", dettaglio


def motivo_sviluppo(sha: str, manda=candidata) -> str | None:
    """None se sviluppo passerebbe i controlli della promozione, `Attesa` se non si sa ancora, altrimenti il rosso."""
    from tools import promozione_pubblica, promuovi, sonar_copertura, sonar_segnalazioni

    esito, commit, dettaglio = manda(promuovi.albero_filtrato(sha))
    if esito == IN_ATTESA:
        return Attesa(f"i controlli sul repo copia pubblico non sono ancora finiti ({dettaglio})")
    if esito != VERDE:
        # RIPROVO lo scrive il portiere quando si ferma senza un esito: rete caduta, elenco mancante
        return Attesa(NON_SUPERATI + dettaglio) if RIPROVO in dettaglio else NON_SUPERATI + dettaglio
    with sonar_copertura.su_progetto(promozione_pubblica.PROGETTO):
        motivo = sonar_copertura.motivo_promozione(commit)
    sonar_segnalazioni.dopo_lettura(motivo)
    return Attesa(motivo) if motivo and RIPROVO in motivo else motivo  # Sonar non ha ancora finito di leggere


def giro(controlla=motivo_sviluppo, avvisa=notifica_esito.manda, esegui=subprocess.run) -> str:
    if leggi("attivo") != "1":
        return "spenta (attivo non è 1), niente da fare"
    from tools import promozione_giro

    # pgrep vede la promozione lanciata a mano; il segno quella che gira dentro le pulizie (C115)
    if promozione_giro.in_corso(REPO) or esegui(["pgrep", "-f", "tools.promuovi"], capture_output=True).returncode == 0:
        return "una promozione è in corso, non disturbo la copia pubblica"
    if git("fetch", "-q", "origin", "main", "sviluppo", esegui=esegui).returncode:
        return "fetch non riuscito, riprovo al prossimo giro"
    sha = git("rev-parse", "origin/sviluppo", esegui=esegui).stdout.strip()
    avanti = git("rev-list", "--count", "origin/main..origin/sviluppo", esegui=esegui).stdout.strip()
    if not sha or avanti in ("", "0"):
        return "sviluppo non ha niente in più di main"
    if leggi("ultimo") == sha:
        return f"{sha[:8]} già controllato e avvisato"
    motivo = controlla(sha)
    fermo = FERMO_DA.search(motivo or "")
    bloccato = fermo if fermo and int(fermo[1]) >= GIRI_FERMO else None
    if not bloccato:
        (CARTELLA / "fermo").unlink(missing_ok=True)  # il portiere non è fermo (o ha ricominciato a contare)
        if isinstance(motivo, Attesa):
            return f"{sha[:8]} in attesa: {motivo}"
    if gia_in_main(sha, esegui):
        segna_ultimo(sha)
        return f"{sha[:8]} già pubblicato in main, non avviso"
    if bloccato:
        return portiere_fermo(sha, motivo, int(bloccato[1]), bloccato[2], avvisa)
    if motivo is None:
        avvisa("Sviluppo verde", f"{sha[:8]}: copertura e Sonar a posto, si può promuovere")
    else:
        avvisa("Sviluppo non promuovibile", f"{sha[:8]}: {motivo}")
    segna_ultimo(sha)
    return f"avvisato su {sha[:8]}: {motivo or 'verde'}"


def segna_ultimo(sha: str) -> None:
    CARTELLA.mkdir(parents=True, exist_ok=True)
    (CARTELLA / "ultimo").write_text(sha + "\n", encoding="utf-8")


def gia_in_main(sha: str, esegui) -> bool:
    """I controlli durano minuti e intanto la promozione può passare. main ha un commit suo, non quelli di sviluppo:
    si confrontano i file di produzione, di `sha` o dello sviluppo di adesso (se è uscito quello, è uscito anche `sha`).
    Se il fetch non riesce si guarda il main che c'è: un guasto vero si deve sapere lo stesso."""
    from tools import promuovi

    git("fetch", "-q", "origin", "main", "sviluppo", esegui=esegui)
    return not all(promuovi.da_promuovere(ramo, "origin/main") for ramo in (sha, "origin/sviluppo"))


def portiere_fermo(sha: str, motivo: str, giri: int, impronta: str, avvisa) -> str:
    """G40: lo stesso errore da troppi giri non è più un'attesa. Un avviso per errore; il commit si ricontrolla."""
    if leggi("fermo") == impronta:
        return f"{sha[:8]} in attesa: il portiere è fermo da {giri} giri, già avvisato"
    errore = motivo.split(f" ({RIPROVO}")[0].removeprefix(NON_SUPERATI)
    avvisa("Sviluppo non promuovibile", f"{sha[:8]}: il portiere è fermo da {giri} giri ({errore})\n"
           "Tu: questo errore non passa da solo, guarda stato.txt del portiere")
    CARTELLA.mkdir(parents=True, exist_ok=True)
    (CARTELLA / "fermo").write_text(impronta + "\n", encoding="utf-8")
    return f"avvisato su {sha[:8]}: il portiere è fermo da {giri} giri"


# ---------------------------------------------------------------- installazione del lavoro programmato

def comando_giro() -> list[str]:
    return [sys.executable, "-B", "-m", "tools.sentinella_sviluppo"]


def plist() -> str:
    """Il lavoro di launchd sul Mac: stesso nome e stesso ritmo di quello di prima."""
    argomenti = "".join(f"<string>{a}</string>" for a in comando_giro())
    registro = CARTELLA / "sentinella.log"
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
            f'<plist version="1.0"><dict>\n<key>Label</key><string>{ETICHETTA}</string>\n'
            f"<key>ProgramArguments</key><array>{argomenti}</array>\n"
            f"<key>WorkingDirectory</key><string>{RADICE}</string>\n"
            f"<key>StartInterval</key><integer>{OGNI}</integer>\n"
            f"<key>StandardOutPath</key><string>{registro}</string>\n"
            f"<key>StandardErrorPath</key><string>{registro}</string>\n"
            "<key>ProcessType</key><string>Background</string>\n</dict></plist>\n")


def installa(casa: Path | None = None, esegui=subprocess.run, piattaforma: str = sys.platform) -> int:
    """Mac: scrive il plist e lo accende con launchd. Linux: aspetta il recinto (ordine O05), dice cosa manca."""
    casa = Path(casa) if casa is not None else Path.home()
    if sistema.nome(piattaforma) != "mac":
        print("Su Linux il timer non si installa ancora: manca il recinto su Linux (ordine O05). "
              f"Intanto si può lanciare a mano ogni {OGNI // 60} minuti: {' '.join(comando_giro())}")
        return 1
    CARTELLA.mkdir(parents=True, exist_ok=True)
    destinazione = casa / "Library" / "LaunchAgents" / f"{ETICHETTA}.plist"  # solo-mac: ok
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    destinazione.write_text(plist(), encoding="utf-8")
    dominio = f"gui/{os.getuid()}"
    esegui(["launchctl", "bootout", f"{dominio}/{ETICHETTA}"], capture_output=True, check=False)  # solo-mac: ok
    r = esegui(["launchctl", "bootstrap", dominio, str(destinazione)], capture_output=True, text=True, check=False)  # solo-mac: ok
    print(f"sentinella installata: {destinazione}" if r.returncode == 0 else f"launchd ha detto di no: {r.stderr}")
    return r.returncode


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["installa"]:
        return installa()
    if ferma := ferma_tutto.motivo():
        dice(f"non mando niente: {ferma}")
        return 0
    try:
        dice(giro())
    except Exception as errore:  # noqa: BLE001 - il giro dopo riprova
        dice(f"giro non riuscito: {type(errore).__name__}: {errore}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
