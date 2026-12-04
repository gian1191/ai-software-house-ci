#!/usr/bin/env python3
"""Toglie il # agli ordini «IN ATTESA» quando tutti gli ordini da cui dipendono sono già in main.

Si lancia tra un ordine e l'altro (dallo script delle unioni) o a mano:
    python -m tools.sblocca_attese [--prova]
Non sblocca mai un ordine che dice «completare» (va prima completato a mano) né uno la cui
dipendenza non si capisce con certezza. Scrive l'esito in sblocca-attese-stato.txt, per l'ufficio.
"""
from __future__ import annotations

import re
import subprocess
import sys
import time
from pathlib import Path

from tools import fila_casa, pulizia_fila

STATO = "sblocca-attese-stato.txt"
RICHIESTA = "FORZA-SBLOCCO.txt"
def riga_in_attesa(riga: str) -> tuple[str, str] | None:
    """(ordine, testo) da «# ordine.txt (IN ATTESA: ...)»; None se la riga non è fatta così."""
    corpo = riga.strip()
    if not corpo.startswith("#"):
        return None
    nome, _, resto = corpo[1:].strip().partition(" (IN ATTESA:")
    if not nome.endswith(".txt") or " " in nome or not resto.rstrip().endswith(")"):
        return None
    return nome, resto.rstrip()[:-1].strip()
# la parentesi può dire altro prima della sessione: «(ripreso fuori dalla fila, sessione 'x')»
SESSIONE_APPROVATA = re.compile(r"✅ approvato[^(]*\([^()]*\bsessione '([^']+)'\)")
MARCATORI_FINE = (" è unita", " sono unite", " in main", ";")


def fine_elenco(resto: str) -> int | None:
    """Posizione in cui finisce l'elenco degli ordini da cui si dipende; None se non c'è un marcatore."""
    posizioni = [p for p in (resto.find(m) for m in MARCATORI_FINE) if p >= 0]
    return min(posizioni) if posizioni else None


def dipendenze(testo: str) -> list[str] | None:
    """Gli ordini da cui si dipende, dal testo tra parentesi. None se non si può sbloccare da soli."""
    if "completare" in testo.lower():
        return None
    inizio = re.search(r"\bdopo\s+(?:che\s+)?", testo)
    if not inizio:
        return None
    resto = testo[inizio.end():]
    fine = fine_elenco(resto)
    elenco = resto[:fine] if fine is not None else resto
    pezzi = [p.strip() for p in elenco.replace(" e ", ",").split(",") if p.strip()]
    return pezzi or None


def risolvi(pezzo: str, cartella: str, ordini: list[str]) -> str | None:
    """Trova l'unico ordine che il nome indica; preferisce la stessa cartella. None se è dubbio."""
    pezzo = pezzo.removesuffix(".txt")  # lo spezzatore scrive le dipendenze con l'estensione
    trovati = []
    for ordine in ordini:
        senza = ordine[:-4] if ordine.endswith(".txt") else ordine
        base = senza.rsplit("/", 1)[-1]
        if pezzo in (senza, base) or senza.startswith(pezzo + "-") or base.startswith(pezzo + "-"):
            trovati.append(ordine)
    if len(trovati) > 1:
        trovati = [o for o in trovati if o.rsplit("/", 1)[0] == cartella] if cartella else trovati
    return trovati[0] if len(trovati) == 1 else None


def in_main(stato: dict[str, str], ordine: str, log_main: str) -> bool:
    """Vero se l'ordine è approvato e la sua sessione è stata unita in main."""
    trovato = SESSIONE_APPROVATA.search(stato.get(fila_casa.nome_ordine(ordine), ""))
    if not trovato:
        return False
    return f"(ai-house/{trovato.group(1)})" in log_main


def log_di_main(radice: Path) -> str:
    """Messaggi interi degli ultimi commit di origin/main; vuoto se git non risponde.

    Non bastano i titoli: quello di una promozione è tagliato e le unioni sono elencate nel testo.
    """
    try:
        esito = subprocess.run(["git", "-C", str(radice), "log", "origin/main", "--format=%B", "-n", "3000"],
                               capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return esito.stdout if esito.returncode == 0 else ""


def da_completare(runs_dir: Path, ordine: str) -> bool:
    """Vero se il file dell'ordine è ancora una bozza («da completare» / «ORDINE DA COMPLETARE»)."""
    try:
        testo = (runs_dir / fila_casa.CARTELLA / ordine).read_text(encoding="utf-8")
    except OSError:
        return False
    return bool(re.search(r"da completare", testo, re.IGNORECASE))


def gia_eseguito(pezzo: str, stato: dict[str, str]) -> str | None:
    """Il pezzo stesso se è un ordine già eseguito (uscito dalla fila ma presente nello stato); altrimenti None."""
    if "/" not in pezzo:
        return None
    return pezzo if fila_casa.nome_ordine(pezzo) in stato else None


def testo_ordine(runs_dir: Path, ordine: str) -> str | None:
    """Il testo dell'ordine, in fila o nella copia fatta quando la pulizia l'ha tolto; None se non si trova."""
    cartella = runs_dir / fila_casa.CARTELLA
    nome = ordine.removesuffix(".txt") + ".txt"
    if ".." in nome or nome.startswith("/"):
        return None
    copie = sorted(cartella.glob("archivio-ordini-inutili-*"), reverse=True)
    for base in [cartella, *copie]:
        try:
            return (base / nome).read_text(encoding="utf-8")
        except OSError:
            continue
    return None


def soddisfatta(runs_dir: Path, stato: dict[str, str], ordine: str, log_main: str, leggi=None) -> bool:
    """Vero se l'unione dell'ordine è in main, oppure se tutto quello che doveva fare lì si vede già."""
    if in_main(stato, ordine, log_main):
        return True
    testo = testo_ordine(runs_dir, ordine) if leggi else None
    return testo is not None and pulizia_fila.gia_in_main(testo, leggi)[0]


def leggi_da_main(radice: Path):
    """Funzione che legge un file di origin/main; None se il file non c'è o git non risponde."""
    def leggi(percorso: str) -> str | None:
        try:
            esito = subprocess.run(["git", "-C", str(radice), "show", f"origin/main:{percorso}"],
                                   capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError, UnicodeDecodeError):
            return None
        return esito.stdout if esito.returncode == 0 else None
    return leggi


def sblocca(runs_dir: Path, log_main: str, prova: bool = False, leggi=None) -> list[str]:
    """Rimette attivi gli ordini in attesa le cui dipendenze sono in main. Restituisce quelli sbloccati."""
    percorso = runs_dir / fila_casa.CARTELLA / "fila.txt"
    if not percorso.is_file():
        return []
    righe = percorso.read_text(encoding="utf-8").splitlines()
    ordini = []
    for riga in righe:
        trovata = riga_in_attesa(riga)
        nome = trovata[0] if trovata else riga.strip()
        if nome.endswith(".txt") and not nome.startswith("#"):
            ordini.append(nome)
    stato = fila_casa.leggi_stato(runs_dir)
    sbloccati = []
    for numero, riga in enumerate(righe):
        trovata = riga_in_attesa(riga)
        if not trovata:
            continue
        if "BLOCCATO-FINO-OK-TITOLARE" in riga:
            continue  # bloccata a mano da Titolare
        ordine = trovata[0]
        if fila_casa.nome_ordine(ordine) in stato:
            continue  # già partito una volta: non si rimette in fila
        if da_completare(runs_dir, ordine):
            continue  # bozza: il blocco SEARCH va ancora copiato dal file vero
        pezzi = dipendenze(trovata[1])
        if not pezzi:
            continue
        cartella = ordine.rsplit("/", 1)[0] if "/" in ordine else ""
        # un ordine già in main esce dalla fila: se non è più tra le righe lo si cerca nello stato, col nome intero
        richiesti = [risolvi(p, cartella, [o for o in ordini if o != ordine]) or gia_eseguito(p, stato) for p in pezzi]
        if None in richiesti:
            continue
        # mypy: dopo il controllo sopra, tutti gli elementi sono str
        if not all(soddisfatta(runs_dir, stato, r, log_main, leggi) for r in richiesti):  # type: ignore[arg-type]
            continue
        righe[numero] = ordine
        sbloccati.append(ordine)
    if sbloccati and not prova:
        temporaneo = percorso.with_suffix(".tmp")
        temporaneo.write_text("\n".join(righe) + "\n", encoding="utf-8")
        temporaneo.replace(percorso)
    return sbloccati


def scrivi_stato(runs_dir: Path, sbloccati: list[str], prova: bool = False) -> str:
    """Una riga di esito per l'ufficio; toglie la richiesta di forzatura se c'era."""
    cartella = runs_dir / fila_casa.CARTELLA
    ora = time.strftime("%Y-%m-%d %H:%M:%S")
    frase = ("sbloccati: " + ", ".join(sbloccati)) if sbloccati else "nessun ordine da sbloccare"
    riga = f"{ora} {'PROVA ' if prova else ''}{frase}"
    if not prova:
        with (cartella / STATO).open("a", encoding="utf-8") as f:
            f.write(riga + "\n")
        (cartella / RICHIESTA).unlink(missing_ok=True)
    return riga


def chiedi_sblocco(radice: Path) -> str:
    """Segna la richiesta di uno sblocco subito: parte al prossimo giro tra un ordine e l'altro."""
    cartella = Path(radice) / "runs" / fila_casa.CARTELLA
    cartella.mkdir(parents=True, exist_ok=True)
    (cartella / RICHIESTA).write_text(time.strftime("%Y-%m-%d %H:%M:%S") + " richiesto dall'ufficio\n", encoding="utf-8")
    return "Sblocco richiesto: parte appena la casa è tra un ordine e l'altro."


def ultimo_esito(radice: Path) -> str:
    """L'ultima riga di esito, per il pannello dell'ufficio; vuota se non è mai girato."""
    percorso = Path(radice) / "runs" / fila_casa.CARTELLA / STATO
    try:
        righe = [r for r in percorso.read_text(encoding="utf-8").splitlines() if r.strip()]
    except OSError:
        return ""
    return righe[-1] if righe else ""


def main(argv: list[str] | None = None) -> int:
    prova = "--prova" in (argv if argv is not None else sys.argv[1:])
    radice = Path(__file__).resolve().parent.parent
    sbloccati = sblocca(radice / "runs", log_di_main(radice), prova, leggi_da_main(radice))
    print(scrivi_stato(radice / "runs", sbloccati, prova))
    return 0


if __name__ == "__main__":
    sys.exit(main())
