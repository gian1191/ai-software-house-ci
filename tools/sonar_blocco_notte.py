"""Toglie runs/sonar-blocco.txt quando Sonar su main è tornato verde (o dopo 6 ore senza risposta)."""
import sys
import time
from pathlib import Path

ORE_MASSIME = 6


def decidi(esiste, eta_ore, gate):
    """gate: True verde, False rosso, None Sonar non risponde. Restituisce (azione, motivo)."""
    if not esiste:
        return ("niente", "nessun blocco")
    if gate is True:
        return ("togli", "Sonar su main è verde")
    if gate is None and eta_ore >= ORE_MASSIME:
        return ("togli", "Sonar non risponde da %d ore" % ORE_MASSIME)
    return ("tieni", "il blocco resta")


def leggi_gate(progetto=None):
    """True se il Gate di main è verde, False se rosso, None se Sonar non risponde."""
    try:
        import os
        from dotenv import load_dotenv
        from tools import sonar_gate_main
        load_dotenv(Path(__file__).resolve().parent.parent / ".env")
        token = os.getenv("SONAR_TOKEN")
        if not token:
            return None
        scelta = (progetto,) if progetto else ()
        gate, vuln, bloccanti = sonar_gate_main.leggi_main(token, *scelta)
        return sonar_gate_main.motivo_blocco(gate, vuln, bloccanti) is None
    except Exception:
        return None


def esegui(radice, gate=None):
    from tools import ferma_tutto
    if ferma_tutto.ferma(Path(radice) / "runs"):  # O45: con la casa ferma il blocco non si tocca
        return "niente"
    blocco = Path(radice) / "runs" / "sonar-blocco.txt"
    esiste = blocco.is_file()
    eta = (time.time() - blocco.stat().st_mtime) / 3600 if esiste else 0
    if esiste and gate is None:
        from tools import copia_accesa, promozione_pubblica
        # con la copia accesa il main privato su Sonar è fermo: si guarda quello della copia
        gate = leggi_gate(promozione_pubblica.PROGETTO) if copia_accesa.accesa(radice) else leggi_gate()
    azione, motivo = decidi(esiste, eta, gate)
    if azione == "togli":
        blocco.unlink()
    if azione != "niente":
        log = Path(radice) / "runs" / "sonar-blocco-notte.log"
        with log.open("a", encoding="utf-8") as f:
            f.write(time.strftime("%F %T") + " " + azione + ": " + motivo + "\n")
    return azione


if __name__ == "__main__":
    esegui(Path(__file__).resolve().parent.parent)
    sys.exit(0)
