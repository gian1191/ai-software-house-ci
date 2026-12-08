"""Raccoglie l'esito dei controlli (land_checks) e delle prove automatiche toccate dal lavoro.

Fornisce al Revisore un testo chiaro con le prove, senza chiamate ai modelli.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

from tools import recinto
from tools.ambiente_pulito import ambiente

from tools.revisore_sonar_gate import sezione_gate_sonar


def file_di_prova_toccati(radice: str, tema: str, cartella_lavoro: str | None = None) -> list[str]:
    """Ritorna i file di prova (tests/test_*.py) toccati dal branch ai/<tema>."""
    cmd = ["git", "-C", radice, "diff", "--name-only", f"origin/main...ai/{tema}"]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=30)
        if res.returncode != 0:
            return []
    except (subprocess.TimeoutExpired, OSError):
        return []

    base = Path(cartella_lavoro or radice)
    toccati = []
    for nome in res.stdout.splitlines():
        if nome.startswith("tests/test_") and nome.endswith(".py"):
            if (base / nome).exists():
                toccati.append(nome)
    return toccati


def esegui(comando: list[str], cartella: str, timeout: int = 600) -> tuple[int, str]:
    """Esegue un comando nel recinto e ritorna (codice, ultime 40 righe di stdout+stderr)."""
    try:
        # Le prove toccate dal lavoro sono codice dei modelli: girano nel recinto (K03).
        argv = recinto.comando(comando, cartella)
    except recinto.RecintoMancante as errore:
        return 1, f"non eseguito: {errore}"
    try:
        # Solo lo stretto necessario: niente chiavi segrete, HOME finta e vuota.
        with tempfile.TemporaryDirectory(prefix="casa-finta-") as casa_finta:
            res = subprocess.run(
                argv,
                cwd=cartella,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                env=ambiente(Path(casa_finta)),
            )
    except subprocess.TimeoutExpired:
        return 1, "non eseguito: timeout"
    except OSError as e:
        return 1, f"non eseguito: {e}"

    output = (res.stdout or "") + (res.stderr or "")
    righe = output.splitlines()
    ultime = "\n".join(righe[-40:]) if righe else ""
    return res.returncode, ultime


def raccogli(
    radice: str,
    tema: str,
    richiesta: str,
    cartella_lavoro: str | None = None,
    esegui_comando=esegui,
) -> str:
    """Costruisce il testo di sintesi per il Revisore."""
    cartella = cartella_lavoro or radice

    # Sezione 1: Richiesta originale
    richiesta_testo = richiesta.strip() if richiesta else "non indicata"
    sezioni = [f"Richiesta originale:\n{richiesta_testo}"]

    # Sezione 2: Controlli land_checks
    code, out = esegui_comando([sys.executable, "-m", "tools.land_checks"], cartella)
    if code == 0:
        sezioni.append("Controlli di stile, tipi e regole (land_checks):\nsuperati")
    else:
        sezioni.append(f"Controlli di stile, tipi e regole (land_checks):\nNON superati\n{out}")

    # Sezione 3: Prove automatiche toccate
    prove = file_di_prova_toccati(radice, tema, cartella_lavoro)
    if not prove:
        sezioni.append("Prove automatiche toccate dal lavoro:\nnessuna")
    else:
        righe_prove = ["Prove automatiche toccate dal lavoro:"]
        for prova in prove:
            # Nome modulo: percorso senza .py e con punti
            modulo = prova[:-3].replace("/", ".")
            code_p, out_p = esegui_comando([sys.executable, "-m", "unittest", modulo], cartella)
            stato = "superata" if code_p == 0 else "FALLITA"
            righe_prove.append(f"{prova}: {stato}")
            if out_p:
                righe_prove.append(out_p)
        sezioni.append("\n".join(righe_prove))

    # Sezione 4: voto di Sonar (solo per le richieste «pr-N»; se non si legge, lo dice senza bloccare)
    gate = sezione_gate_sonar(tema, cartella, esegui_comando)
    if gate is not None:
        sezioni.append(gate)

    return "\n\n".join(sezioni)


def tutto_ok(testo: str) -> bool:
    """Ritorna False se il testo contiene 'NON superati' o 'FALLITA', altrimenti True."""
    return "NON superati" not in testo and "FALLITA" not in testo


