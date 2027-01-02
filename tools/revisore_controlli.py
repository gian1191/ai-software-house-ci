"""Raccoglie l'esito dei controlli (land_checks) e delle prove automatiche toccate dal lavoro.

Fornisce al Revisore un testo chiaro con le prove, senza chiamate ai modelli.
G27: i controlli (land_checks) girano con i tools/ del ramo base (la copia fidata), non con quelli del lavoro:
un lavoro che cambia il programma dei controlli non può farsi dire «superati» da solo.
G28: le prove toccate dal lavoro si contano dal ramo base (sviluppo), non da main.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from tools import ambiente_pulito, ramo_base, recinto
from tools.ambiente_pulito import ambiente

from tools.revisore_sonar_gate import sezione_gate_sonar


def file_di_prova_toccati(radice: str, tema: str, cartella_lavoro: str | None = None) -> list[str]:
    """Ritorna i file di prova (tests/test_*.py) toccati dal branch ai/<tema>."""
    cmd = ["git", "-C", radice, "diff", "--name-only", f"{ramo_base.riferimento()}...ai/{tema}"]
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


def esegui(comando: list[str], cartella: str, timeout: int = 600, scorta: Path | None = None) -> tuple[int, str]:
    """Esegue un comando nel recinto e ritorna (codice, ultime 40 righe di stdout+stderr).

    `scorta` è una cartella in più che il comando può solo leggere (la copia fidata dei controlli, G27)."""
    try:
        # Le prove toccate dal lavoro sono codice dei modelli: girano nel recinto, con una provvisoria
        # solo loro (K03, K43). Solo lo stretto necessario: niente chiavi segrete, HOME finta e vuota.
        with recinto.chiuso(comando, cartella, scorta=scorta) as dentro:
            res = subprocess.run(
                dentro.argv,
                cwd=cartella,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
                env=ambiente(dentro.casa_finta),
            )
    except recinto.RecintoMancante as errore:
        return 1, f"non eseguito: {errore}"
    except subprocess.TimeoutExpired:
        return 1, "non eseguito: timeout"
    except OSError as e:
        return 1, f"non eseguito: {e}"

    output = ambiente_pulito.copri((res.stdout or "") + (res.stderr or ""))  # S33: mai una password vera
    righe = output.splitlines()
    ultime = "\n".join(righe[-40:]) if righe else ""
    return res.returncode, ultime


def copia_fidata(radice: str, arrivo: Path) -> str:
    """G27: scrive in `arrivo`/tools i tools/ del ramo base, letti dal git della casa. "" se riesce, altrimenti il motivo.

    Come K04 e G15: l'albero si legge in un indice provvisorio (mai quello del lavoro) e i file si scrivono così come
    sono salvati (niente `git archive`, che ubbidisce al foglietto .gitattributes)."""
    albero = f"{ramo_base.riferimento()}:tools"
    with tempfile.TemporaryDirectory(prefix="revisore-indice-") as indice:
        ambiente_git = {**os.environ, "GIT_INDEX_FILE": str(Path(indice) / "index")}
        for argomenti in (["read-tree", albero], ["checkout-index", "--all", f"--prefix={arrivo / 'tools'}{os.sep}"]):
            comando = ["git", "-C", radice, *argomenti]
            try:
                res = subprocess.run(comando, env=ambiente_git, capture_output=True, text=True, check=False, timeout=60)
            except (subprocess.TimeoutExpired, OSError) as errore:
                return f"git {argomenti[0]}: {errore}"
            if res.returncode != 0:
                return f"git {argomenti[0]} {albero}: {res.stderr.strip()[:200]}"
    if not (arrivo / "tools" / "land_checks.py").is_file():
        return f"in {albero} manca land_checks.py"
    return ""


def sezione_controlli(radice: str, cartella: str, esegui_comando) -> str:
    """La sezione «land_checks» del testo, con il programma della copia fidata (G27), mai con quello del lavoro.

    `python -P` con PYTHONPATH = la copia: la cartella del lavoro non entra fra i posti da cui si caricano i moduli.
    Il lavoro è guardato da fuori con --repo, e il comando resta nel recinto, che la copia la può solo leggere."""
    titolo = "Controlli di stile, tipi e regole (land_checks):"
    copia = Path(tempfile.mkdtemp(prefix="revisore-fidata-")).resolve()
    try:
        motivo = copia_fidata(radice, copia)
        if motivo:
            return f"{titolo}\nNON superati: controlli non lanciati ({motivo})"
        comando = ["/usr/bin/env", f"PYTHONPATH={copia}", sys.executable, "-P", "-m", "tools.land_checks",
                   "--repo", str(Path(cartella).resolve()), ramo_base.riferimento()]
        code, out = esegui_comando(comando, cartella, scorta=copia)
    finally:
        shutil.rmtree(copia, ignore_errors=True)
    if code == 0:
        return f"{titolo}\nsuperati"
    return f"{titolo}\nNON superati\n{out}"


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

    # Sezione 2: Controlli land_checks, con la copia fidata della casa (G27)
    sezioni.append(sezione_controlli(radice, cartella, esegui_comando))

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


