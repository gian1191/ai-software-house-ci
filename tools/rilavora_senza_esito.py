"""PR rossa di un ordine finito senza esito o non approvato, e senza più tentativi: la rimette in fila come «rilavora-pr-N».

Se invece il lavoro era approvato e la PR è ferma solo perché manca la documentazione, mette in fila un ordine
piccolo «documenta-pr-N» che scrive solo le pagine che mancano (tools/rifacimento_solo_doc.py).
Uso (da allinea-pr.sh, quando una PR ha i controlli falliti):
    python -m tools.rilavora_senza_esito <cartella-ordini> <fila-stato> <numero-pr> <ramo> [motivo-del-blocco]
        [--file-cambiati <file separati da virgole>] [--codice-verde]
  --file-cambiati: i file che la PR ha cambiato davvero (senza, si usano quelli nominati nell'ordine di partenza);
  --codice-verde: i controlli sul codice sono verdi (con i file cambiati, basta a capire che manca solo la documentazione).
Non fa niente se l'ordine ha un altro esito, ha ancora tentativi o ha già un rifacimento (anche spezzato) in fila.
Se un «rilavora-pr-N» o «documenta-pr-N» è finito senza esito (o non approvato) e senza più tentativi, non ne nasce
un altro ma stampa «PR N: anche il rifacimento è finito senza risultato, serve una persona» e scrive una riga in
<cartella>/runs/avvisi/rifacimento-fermo.txt (una per PR). Se l'ordine sta ancora girando non fa niente.
Mai due ordini per la stessa PR: con «rilavora-pr-N» o «documenta-pr-N» già in fila non ne aggiunge un altro.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

from tools import (doc_obbligatoria, fila_prossimo, handover_documentazione, ordine_da_eseguire, ordine_semplice,
                   percorso_sicuro, rifacimento_solo_doc, spezzatore)
from tools.rifacimento_doppio import doppione, ordine_della_sessione

RAMO = re.compile(r"^ai-house/([A-Za-z0-9._-]+)$")
SENZA_ESITO = re.compile(r": finito \d{4}-\d\d-\d\d \d\d:\d\d:\d\d\s*$")
NON_APPROVATO = re.compile(r": finito .*non approvato entro i cicli massimi")
APPROVATO = re.compile(r": finito .*✅")


def ultima_riga(nome: str, righe_stato: list[str]) -> str:
    """L'ultima riga dell'ordine nello stato, qualunque sia; vuota se non ce n'è.

    È l'unica riga a cui guardano tutte le domande («approvato?», «in corso?», «rimasto fermo?»), così non
    possono più rispondere in modo diverso."""
    sue = [r for r in righe_stato if r.startswith(f"{nome}:")]
    return sue[-1] if sue else ""


def in_corso(nome: str, righe_stato: list[str]) -> bool:
    """Vero se l'ordine è avviato e non ancora finito (la sua ultima riga è un «avviato»)."""
    ultima = ultima_riga(nome, righe_stato)
    return " avviato " in ultima and " finito " not in ultima


def motivo_abbandono(nome: str, righe_stato: list[str]) -> str:
    """Perché l'ordine è rimasto lì (ultima riga senza esito o non approvata, nessun tentativo); vuoto se non lo è."""
    ultima = ultima_riga(nome, righe_stato)
    if not ultima or ordine_da_eseguire.da_eseguire(nome, righe_stato, fila_prossimo.TENTATIVI):
        return ""
    if SENZA_ESITO.search(ultima):
        return "senza esito"
    return "senza approvazione" if NON_APPROVATO.search(ultima) else ""


def non_spezzare(stato: Path, nome: str, nuovo: str) -> None:
    """Segna nello stato che l'ordine lo rifà «nuovo»: lo spezzatore non lo divide una seconda volta."""
    ora = time.strftime("%Y-%m-%d %H:%M:%S")
    with stato.open("a", encoding="utf-8") as scritto:
        scritto.write(f"{nome}: non-spezzabile {ora} lo rifà {nuovo}\n")


def approvato(nome: str, righe_stato: list[str]) -> bool:
    """Vero se l'ultima riga dell'ordine è un «finito» approvato: il lavoro è buono (e non è ripartito)."""
    return APPROVATO.search(ultima_riga(nome, righe_stato)) is not None


def solo_doc(motivo_blocco: str, file_cambiati: list[str] | None, codice_verde: bool) -> bool:
    """Vero se l'unica cosa che ferma la PR è la documentazione (ordine C22)."""
    if rifacimento_solo_doc.solo_documentazione(motivo_blocco):
        return True
    return codice_verde and bool(doc_obbligatoria.manca_documentazione(file_cambiati or []))


def avvisa_fermo(cartella: Path, numero: int) -> str:
    """Il rifacimento è finito nel nulla: scrive una riga in runs/avvisi/rifacimento-fermo.txt (una per richiesta).

    Ritorna la frase; l'avviso al computer lo manda chi chiama, con gli attrezzi che ha già."""
    frase = f"PR {numero}: anche il rifacimento è finito senza risultato, serve una persona"
    file = percorso_sicuro.dentro(cartella / "runs" / "avvisi" / "rifacimento-fermo.txt", cartella)
    gia = file.read_text(encoding="utf-8").splitlines() if file.is_file() else []
    if not any(r.endswith(frase) for r in gia):
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open("a", encoding="utf-8") as scritto:
            scritto.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {frase}\n")
    return frase


def rilavora(cartella: Path, righe_stato: list[str], numero: int, sessione: str, stato: Path | None = None,
             motivo_blocco: str = "", file_cambiati: list[str] | None = None, codice_verde: bool = False) -> str:
    """Scrive l'ordine di rifacimento e lo accoda; ritorna la frase di esito, vuota se non serve.

    Lavoro approvato e fermo solo per la documentazione: al posto di «rilavora-pr-N» scrive «documenta-pr-N».
    """
    nome = ordine_della_sessione(cartella, sessione)
    if nome and in_corso(nome, righe_stato):
        return ""  # sta ancora girando (anche dopo un ✅): non nasce un secondo lavoro sulla stessa richiesta
    if nome.startswith(("rilavora-pr-", "documenta-pr-")):
        # un rifacimento che finisce nel nulla, senza più tentativi: non ne nasce un altro, ma lo si dice
        return avvisa_fermo(cartella, numero) if motivo_abbandono(nome, righe_stato) else ""
    doc = bool(nome) and not nome.startswith("documenta-pr-") and approvato(nome, righe_stato) \
        and solo_doc(motivo_blocco, file_cambiati, codice_verde)
    motivo = motivo_abbandono(nome, righe_stato) if nome else ""
    if not motivo and not doc:
        return ""
    fila = cartella / "fila.txt"
    testo_fila = fila.read_text(encoding="utf-8")
    attive = [r.strip() for r in testo_fila.splitlines() if r.strip() and not r.startswith("#")]
    prefissi = (f"{nome}-", f"{spezzatore.nome_gruppo(nome)}-")
    rifatto = any(fila_prossimo.nome_ordine(r).startswith(prefissi) for r in attive)
    riga = next((r for r in attive if fila_prossimo.nome_ordine(r) == nome), "")
    gia_in_fila = any(n in testo_fila for n in (f"rilavora-pr-{numero}.txt", rifacimento_solo_doc.nome_ordine(numero)))
    if rifatto or not riga or gia_in_fila:
        return ""
    originale = (cartella / riga).read_text(encoding="utf-8")
    if doc:
        nuovo = rifacimento_solo_doc.nome_ordine(numero)
        # da riga di comando non si sa cosa ha cambiato la PR: un documento citato nell'ordine non è un documento fatto
        citati = [f for f in ordine_semplice.file_citati(originale) if doc_obbligatoria.e_codice(f)]
        cambiati = citati if file_cambiati is None else list(file_cambiati)
        completo = rifacimento_solo_doc.ordine_doc(numero, cambiati, nominati=file_cambiati is None)
    else:
        nuovo = f"rilavora-pr-{numero}.txt"
        consegne = handover_documentazione.testo(numero, ordine_semplice.file_citati(originale))
        spiegazione = (f"SPIEGAZIONE SEMPLICE: la PR {numero} è rimasta con i controlli rossi e la sessione è finita "
                       f"{motivo}. Rifai lo stesso lavoro partendo dal ramo di adesso.")
        parti = [spiegazione, consegne, f"ORDINE ORIGINALE:\n{originale}"]
        completo = "\n\n".join(p for p in parti if p)
    if doppione(cartella, numero, completo, attive, righe_stato, nome):
        return ""
    destinazione = percorso_sicuro.dentro(cartella / nuovo, cartella)  # il nome nasce dalla riga di comando (S8707)
    destinazione.write_text(completo, encoding="utf-8")
    fila.write_text(f"{testo_fila.rstrip(chr(10))}\n{nuovo}\n", encoding="utf-8")
    if doc:
        return f"PR {numero}: lavoro buono fermo solo per la documentazione, messo in fila {nuovo}"
    if stato is not None:
        non_spezzare(stato, nome, nuovo)
    return f"PR {numero}: sessione {motivo} e tentativi finiti, messo in fila {nuovo}"


def _opzioni(extra: list[str]) -> tuple[str, list[str] | None, bool]:
    """Da quello che segue il ramo: (motivo, file cambiati o None, codice verde). ValueError se non si capisce."""
    motivo, file_cambiati, verde, parole, i = [], None, False, list(extra), 0
    while i < len(parole):
        parola = parole[i]
        if parola == "--codice-verde":
            verde = True
        elif parola == "--file-cambiati" or parola.startswith("--file-cambiati="):
            if parola == "--file-cambiati":
                i += 1
                if i >= len(parole):
                    raise ValueError("--file-cambiati vuole l'elenco dei file")
                valore = parole[i]
            else:
                valore = parola.partition("=")[2]
            file_cambiati = [f.strip() for f in valore.split(",") if f.strip()]
        elif parola.startswith("--"):
            raise ValueError(f"opzione sconosciuta: {parola}")
        else:
            motivo.append(parola)
        i += 1
    if len(motivo) > 1:
        raise ValueError("il motivo del blocco è uno solo")
    return (motivo[0] if motivo else ""), file_cambiati, verde


def main(argv: list[str]) -> int:
    ramo = RAMO.match(argv[4]) if len(argv) >= 5 else None
    if ramo is None or not argv[3].isdigit():
        print(__doc__)
        return 2
    try:
        motivo_blocco, file_cambiati, verde = _opzioni(argv[5:])
    except ValueError as errore:
        print(f"{errore}\n{__doc__}")
        return 2
    try:
        cartella, stato = percorso_sicuro.dentro(argv[1]), percorso_sicuro.dentro(argv[2])
        righe = stato.read_text(encoding="utf-8").splitlines()
        esito = rilavora(cartella, righe, int(argv[3]), ramo.group(1), stato, motivo_blocco, file_cambiati, verde)
    except (OSError, ValueError) as errore:
        print(f"rilavorazione non possibile: {errore}")
        return 1
    if esito:
        print(esito)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
