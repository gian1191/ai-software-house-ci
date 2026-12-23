"""Il campanello delle guide: quanti lavori sono entrati negli ultimi 7 giorni cambiando il codice senza le due guide.

Lo lancia la pulizia della casa (tools/pulizia_tutta.py) una volta al giorno: niente modelli, niente rete.
- Se i lavori senza guide sono più di SOGLIA scrive runs/doc-in-ritardo.txt; altrimenti toglie il file.
- Riscrive runs/doc-non-allineata.txt (tools/doc_allineata.py): i pezzi che nessuna pagina nomina e le pagine che
  nominano file che non esistono più.
Se i lavori senza guide sono troppi, o una pagina nomina file spariti, avvisa per la stessa strada degli altri avvisi
(tools/notifica_esito.py). Lo stesso numero si dice una volta sola: si riavvisa quando cresce.
Si guarda il ramo base già scaricato (origin/sviluppo), non la cartella condivisa: lì le pagine tecniche non arrivano.
Uso a mano: python -m tools.doc_giro_settimanale   (solo il conto dei lavori: non avvisa, esito sempre 0)
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from tools import doc_allineata, doc_obbligatoria, notifica_esito, ramo_base, sonar_copertura, workspace

SOGLIA = 3
GIORNI = 7
FILE = Path("runs") / "doc-in-ritardo.txt"
NON_ALLINEATA = Path("runs") / "doc-non-allineata.txt"
MEMORIA = Path("runs") / "doc-campanello.json"
FARE = "Tu: scrivi a Claude «rimetti a posto le guide»"


def riferimento(radice: Path) -> str:
    """Il ramo base com'è su GitHub all'ultimo scarico; se non c'è (un progetto senza origin), il lavoro di adesso."""
    nome = ramo_base.riferimento()
    fatto = workspace.lancia_git(radice, "rev-parse", "--verify", "--quiet", f"{nome}^{{commit}}", text=True)
    return nome if fatto.returncode == 0 else "HEAD"


def commit_senza_documenti(radice: Path, giorni: int = GIORNI) -> list[str]:
    """«hash titolo» dei lavori entrati negli ultimi giorni che cambiano codice senza i due documenti.

    Un lavoro è un passo del ramo base: un'unione conta una volta sola, con tutti i suoi file insieme."""
    try:
        esito = subprocess.run(
            ["git", "log", "--first-parent", "-m", "--no-renames", f"--since={int(giorni)}.days", "--format=%x01%h %s%x00",
             "--name-only", "-z", riferimento(radice)],
            cwd=radice, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    trovati = []
    for lavoro in esito.stdout.split("\x01")[1:]:
        titolo, *file = lavoro.split("\0")
        if doc_obbligatoria.manca_documentazione(nome.strip("\n") for nome in file):
            trovati.append(titolo)
    return trovati


def giro(radice: Path) -> list[str]:
    radice = Path(radice)
    trovati = commit_senza_documenti(radice)
    destinazione = radice / FILE
    if len(trovati) > SOGLIA:
        destinazione.parent.mkdir(exist_ok=True)
        destinazione.write_text(
            f"Documentazione in ritardo: {len(trovati)} lavori degli ultimi {GIORNI} giorni cambiano il codice senza le due guide:\n"
            + "\n".join(f"- {t}" for t in trovati) + "\n", encoding="utf-8")
    elif destinazione.is_file():
        destinazione.unlink()
    return trovati


def pagine_rotte(radice: Path) -> list[str]:
    """I file spariti che le pagine del ramo base nominano ancora; intanto riscrive runs/doc-non-allineata.txt."""
    radice = Path(radice)
    with tempfile.TemporaryDirectory(prefix="guide-") as provvisoria:
        copia = Path(provvisoria) / "copia"
        copia.mkdir()
        sonar_copertura._estrai(radice, riferimento(radice), copia)
        avviso, rotti = doc_allineata.controlla(copia), doc_allineata.riferimenti_rotti(copia)
    destinazione = radice / NON_ALLINEATA
    if avviso:
        destinazione.parent.mkdir(exist_ok=True)
        destinazione.write_text(avviso + "\n", encoding="utf-8")
    else:
        destinazione.unlink(missing_ok=True)
    return rotti


def _leggi_memoria(radice: Path) -> dict:
    try:
        dati = json.loads((radice / MEMORIA).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}


def _da_dire(adesso: dict[str, int], detti: dict) -> list[str]:
    """Le righe dell'avviso: solo i numeri sopra il limite e cresciuti dall'ultima volta che sono stati detti."""
    def cresciuto(nome: str, limite: int) -> bool:
        detto = detti.get(nome)
        return adesso[nome] > max(limite, detto if isinstance(detto, int) else 0)

    righe = []
    if cresciuto("lavori", SOGLIA):
        righe.append(f"{adesso['lavori']} lavori degli ultimi {GIORNI} giorni hanno cambiato il codice senza aggiornare le guide")
    if cresciuto("pagine", 0):
        righe.append(f"le guide nominano {adesso['pagine']} file che non esistono più")
    return righe


def passo(radice: Path, oggi: str, avvisa=None) -> list[str]:
    """Un giro al giorno, dalla pulizia della casa: conta, scrive i due fogli e, se serve, avvisa. Righe per il registro.

    Un avviso che non parte non si segna come detto: si riprova il giorno dopo."""
    radice, avvisa = Path(radice), avvisa or notifica_esito.manda
    memoria = _leggi_memoria(radice)
    if memoria.get("giorno") == oggi:
        return []
    pagine = pagine_rotte(radice)  # per primo: se git non risponde solleva un errore, e nessun foglio viene toccato
    adesso = {"lavori": len(giro(radice)), "pagine": len(pagine)}
    righe = _da_dire(adesso, memoria)
    partito = bool(righe) and avvisa("Serve te: le guide della casa sono rimaste indietro",
                                     f"Perché: {'; '.join(righe)}\n{FARE}") is not False
    if righe and not partito:  # restano i numeri già detti (se intanto sono scesi, quelli più bassi)
        detti = {nome: min(numero, memoria[nome]) if isinstance(memoria.get(nome), int) else 0
                 for nome, numero in adesso.items()}
    else:
        detti = adesso
    (radice / MEMORIA).parent.mkdir(exist_ok=True)
    (radice / MEMORIA).write_text(json.dumps({"giorno": oggi, **detti}) + "\n", encoding="utf-8")
    return [f"Guide: {riga}{'' if partito else ' (avviso non partito, riprovo domani)'}." for riga in righe]


def main(argv: list[str]) -> int:
    trovati = giro(Path.cwd())
    print(f"{len(trovati)} lavori senza guide negli ultimi {GIORNI} giorni" + (f": vedi {FILE}" if len(trovati) > SOGLIA else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
