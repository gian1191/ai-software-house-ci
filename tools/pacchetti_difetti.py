"""B76: avvisa quando un pacchetto usato dalla casa ha un difetto di sicurezza noto.

Lancia `pip-audit` (gratuito) sull'elenco bloccato `requirements-ci.txt`, toglie i difetti già
scritti in `tools/pacchetti_difetti_noti.txt` ed esce con 1 se ne resta uno.
Un difetto del foglio più vecchio di 60 giorni, o con la data nel futuro, torna a far uscire 1: è ora di riguardarlo.
Se `pip-audit` non c'è o la rete manca, scrive «non verificato» ed esce con 0: non ferma niente.

Uso: python -m tools.pacchetti_difetti [--requisiti requirements-ci.txt] [--noti tools/pacchetti_difetti_noti.txt]
"""
import argparse
import datetime
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
REQUISITI = RADICE / "requirements-ci.txt"
FOGLIO_NOTI = RADICE / "tools" / "pacchetti_difetti_noti.txt"
GIORNI_VALIDI = 60
ATTESA_SECONDI = 600
# Il percorso dell'elenco finisce negli argomenti di pip-audit: mai un'opzione (-x), mai «..» (Sonar S8705).
PERCORSO_RE = re.compile(r"^(?!.*\.\.)[A-Za-z0-9_./][A-Za-z0-9_./-]*$")


def _nome(pacchetto):
    """Nome del pacchetto scritto sempre allo stesso modo (PyPI non distingue «-», «_» e maiuscole)."""
    return pacchetto.strip().lower().replace("_", "-")


def leggi_noti(testo):
    """Il foglio dei noti: «codice | pacchetto | AAAA-MM-GG | perché si accetta», una riga per difetto."""
    noti = {}
    for numero, riga in enumerate(testo.splitlines(), 1):
        riga = riga.strip()
        if not riga or riga.startswith("#"):
            continue
        parti = [p.strip() for p in riga.split("|")]
        if len(parti) < 4 or not all(parti[:4]):
            raise ValueError(f"riga {numero}: servono «codice | pacchetto | AAAA-MM-GG | perché»")
        try:
            data = datetime.date.fromisoformat(parti[2])
        except ValueError:
            raise ValueError(f"riga {numero}: la data va scritta AAAA-MM-GG, non «{parti[2]}»") from None
        noti[(parti[0], _nome(parti[1]))] = data
    return noti


def comando(programma, requisiti):
    """pip-audit sull'elenco già bloccato con le impronte: non installa niente, chiede solo il servizio dei difetti."""
    return [programma, "-r", str(requisiti), "--format", "json", "--disable-pip", "--require-hashes",
            "--progress-spinner", "off"]


def esegui_audit(requisiti):
    """Il rapporto di pip-audit, o None se non si può avere (programma assente, rete giù, risposta strana)."""
    if not PERCORSO_RE.match(str(requisiti)):  # consiglio Sonar S8705: valida prima di passarlo al programma
        raise ValueError(f"il percorso dell'elenco non va bene: {str(requisiti)!r}")
    programma = shutil.which("pip-audit")
    if not programma:
        return None
    try:
        fatto = subprocess.run(comando(programma, requisiti), capture_output=True, text=True,
                               timeout=ATTESA_SECONDI, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    try:
        rapporto = json.loads(fatto.stdout)
    except ValueError:
        return None
    if not isinstance(rapporto, dict) or not isinstance(rapporto.get("dependencies"), list):
        return None
    return rapporto


def controlla(rapporto, noti, oggi):
    """(problemi, quanti noti accettati): un problema è un difetto nuovo o un noto troppo vecchio."""
    problemi, accettati, visti = [], 0, set()
    for dipendenza in rapporto["dependencies"]:
        pacchetto = _nome(dipendenza.get("name", ""))
        for difetto in dipendenza.get("vulns") or []:
            codici = [difetto.get("id", "")] + list(difetto.get("aliases") or [])
            chiave = (pacchetto, tuple(sorted(codici)))
            if chiave in visti:  # pip-audit a volte scrive due volte lo stesso difetto
                continue
            visti.add(chiave)
            data = next((noti[(c, pacchetto)] for c in codici if (c, pacchetto) in noti), None)
            nome = f"{dipendenza.get('name')} {dipendenza.get('version')}: {', '.join(c for c in codici if c)}"
            if data is None:
                problemi.append(f"difetto nuovo in {nome}")
            elif data > oggi:  # una data nel futuro allungherebbe i 60 giorni a piacere
                problemi.append(f"la data {data.isoformat()} è nel futuro: {nome}")
            elif (oggi - data).days > GIORNI_VALIDI:
                problemi.append(f"è ora di riguardarlo (accettato il {data.isoformat()}, più di "
                                f"{GIORNI_VALIDI} giorni fa): {nome}")
            else:
                accettati += 1
    return problemi, accettati


def main(argv=None, oggi=None):
    parser = argparse.ArgumentParser(description="Pacchetti con difetti di sicurezza noti (pip-audit).")
    parser.add_argument("--requisiti", type=Path, default=REQUISITI)
    parser.add_argument("--noti", type=Path, default=FOGLIO_NOTI)
    argomenti = parser.parse_args(argv)
    oggi = oggi or datetime.date.today()
    try:
        noti = leggi_noti(argomenti.noti.read_text(encoding="utf-8"))
    except ValueError as errore:
        print(f"pacchetti con difetti noti: il foglio {argomenti.noti.name} è scritto male, {errore}")
        return 1
    try:
        rapporto = esegui_audit(argomenti.requisiti)
    except ValueError as errore:
        print(f"pacchetti con difetti noti: {errore}")
        return 1
    if rapporto is None:
        print("pacchetti con difetti noti: non verificato (pip-audit assente, rete giù o risposta strana)")
        return 0
    problemi, accettati = controlla(rapporto, noti, oggi)
    for problema in problemi:
        print(f"pacchetti con difetti noti: {problema}")
    if problemi:
        return 1
    print(f"pacchetti con difetti noti: nessun difetto nuovo ({accettati} noti e accettati)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
