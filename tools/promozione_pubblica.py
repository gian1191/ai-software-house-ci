"""Controlli della promozione sul repo copia pubblico, al posto delle Actions del repo privato. Spento di default.

Si accende con `--verifica-pubblica`, con PROMOZIONE_VERIFICA_PUBBLICA=1 o scrivendo 1 in runs/promozione-pubblica.txt.
La copia la fa uno script che sta fuori dal repo (~/.house-notify/pubblico-giro/): toglie i dati personali, scansiona,
spinge l'albero da promuovere sul ramo sviluppo del repo copia, con la PR verso il suo main, e dice com'è finita la CI.
Poi Sonar del progetto copia deve passare lo stesso blocco «non peggiorare» di sempre. Qualunque dubbio ferma.
C95: se il portiere è occupato da un altro giro, la promozione riprova ogni RIPROVA_OCCUPATO secondi fino a
ATTESA_OCCUPATO, invece di rinunciare subito; il portiere le dà la precedenza sugli altri (--promozione).
"""
from __future__ import annotations

import os
import re
import subprocess
import time
from pathlib import Path

from tools import promuovi, pubblico_giro, sonar_copertura, sonar_segnalazioni, titoli_pubblici

SCRIPT = Path.home() / ".house-notify" / "pubblico-giro" / "sync_pubblico.sh"
VARIABILE = "PROMOZIONE_VERIFICA_PUBBLICA"
INTERRUTTORE = "promozione-pubblica.txt"
PROGETTO = "gian1191_ai-software-house-ci"
VERDE, IN_ATTESA = 0, 3  # esiti dello script; 1 è rosso o errore, 2 bloccato dallo scanner
ATTESA = 20 * 60  # secondi massimi di attesa della CI nel comando a mano
PASSO = 60
TEMPO_SCRIPT = 600
RIPROVA_OCCUPATO = 30  # secondi tra due tentativi quando il portiere è occupato
ATTESA_OCCUPATO = 8 * 60  # poi si rinuncia: più corto del passo della promozione (promozione_giro.INTERVALLO)
ALBERO = re.compile(r"[0-9a-f]{40,64}")
CANDIDATA = re.compile(r"^candidata: ([0-9a-f]{40,64})$", re.MULTILINE)


def attiva(cartella: Path) -> bool:
    """La variabile, se c'è, vince sul file."""
    scelta = os.environ.get(VARIABILE)
    if scelta is None:
        try:
            scelta = (Path(cartella) / "runs" / INTERRUTTORE).read_text(encoding="utf-8")
        except OSError:
            return False
    return scelta.strip() == "1"


def casi_scanner(elenco: Path = SCRIPT.parent / "scansione-candidata.txt", massimo: int = 5) -> str:
    """File e riga dei casi che hanno fermato lo scanner (mai i segreti: il file li ha già mascherati)."""
    try:
        righe = [r.split("\t") for r in elenco.read_text(encoding="utf-8").splitlines() if r.strip()]
    except OSError:
        return ""
    voci = [f"{r[1]} ({r[0]}: {r[2]})" for r in righe if len(r) >= 3][:massimo]
    if not voci:
        return ""
    return (". Casi: " + "; ".join(voci) + ". Nei test e nei documenti usa percorsi neutri "
            "(/home/u/ al posto di /Users/<nome>/), poi rifai land")


def candidata(albero: str, esegui=subprocess.run, dormi=time.sleep, orologio=time.monotonic) -> tuple[int, str, str]:
    """(esito, commit sul repo copia, ultima riga dello script); con il portiere occupato aspetta il suo turno."""
    fine = orologio() + ATTESA_OCCUPATO
    while True:
        esito = _candidata(albero, esegui)
        if esito != (IN_ATTESA, "", pubblico_giro.OCCUPATO) or orologio() >= fine:
            return esito
        dormi(RIPROVA_OCCUPATO)


def _candidata(albero: str, esegui) -> tuple[int, str, str]:
    if not ALBERO.fullmatch(albero):
        return 1, "", "albero da copiare non valido"
    if not SCRIPT.is_file():
        return 1, "", f"manca lo script della copia pubblica ({SCRIPT})"
    try:
        r = esegui([str(SCRIPT), "--candidata", albero, "--titolo", titoli_pubblici.PROMOZIONE, pubblico_giro.PROMOZIONE],
                  capture_output=True, text=True, timeout=TEMPO_SCRIPT, check=False)
    except (OSError, subprocess.SubprocessError) as errore:
        return 1, "", f"lo script della copia pubblica non ha risposto ({type(errore).__name__})"
    trovata = CANDIDATA.search(r.stdout)
    righe = (r.stdout.strip() or r.stderr.strip()).splitlines()
    dettaglio = righe[-1] if righe else "nessuna spiegazione"
    if r.returncode == 2:
        dettaglio += casi_scanner()
    if r.returncode == VERDE and not trovata:
        return 1, "", "lo script dice verde ma non quale commit ha controllato"
    return r.returncode, trovata[1] if trovata else "", dettaglio


def motivo_ci(commit: str, attesa: float = ATTESA, esegui=subprocess.run, dormi=time.sleep, orologio=time.monotonic) -> str | None:
    """None se i test sulla copia dell'albero di `commit` sono verdi; altrimenti il motivo in parole."""
    albero = promuovi.albero_filtrato(commit)
    fine = orologio() + attesa
    while True:
        esito, _, dettaglio = candidata(albero, esegui, dormi, orologio)
        if esito == VERDE:
            return None
        if esito != IN_ATTESA:
            return f"controlli sul repo copia pubblico non superati: {dettaglio}"
        if orologio() >= fine:
            return f"i controlli sul repo copia pubblico non sono ancora finiti ({dettaglio}): riprova tra poco"
        print(f"    controlli sul repo copia pubblico in corso, aspetto: {dettaglio}", flush=True)
        dormi(PASSO)


def motivo_sonar(commit: str, esegui=subprocess.run) -> str | None:
    """Copertura e sicurezza sulla copia: stesse regole del blocco di sempre, lette dal progetto Sonar copia."""
    esito, pubblico, dettaglio = candidata(promuovi.albero_filtrato(commit), esegui)
    if esito != VERDE:
        return f"non posso leggere Sonar della copia, i suoi controlli non sono verdi: {dettaglio}"
    with sonar_copertura.su_progetto(PROGETTO):
        motivo = sonar_copertura.motivo_promozione(pubblico)
    sonar_segnalazioni.dopo_lettura(motivo)  # rapporto a 3 file, blocco del land e avviso: nessuna lettura in più
    return motivo
