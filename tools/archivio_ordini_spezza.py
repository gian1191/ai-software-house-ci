"""Gli ordini troppo grandi ripresi dall'archivio passano da soli allo spezzatore (stesso tetto giornaliero)."""
from __future__ import annotations

from pathlib import Path

from tools import percorso_sicuro, spezzatore, spezzatore_prompt, spezzatore_scrivi, spezzatore_tetto
from tools.archivio_destino_regole import TENTATIVI_SPEZZA
from tools.archivio_ordini_sposta import sposta
from tools.fila_casa import nome_ordine

DA_SPEZZARE = "da-spezzare"
MOTIVO = "troppo grande: va diviso prima di essere eseguito"


def _fallito(file: Path, relativo: str, archivio: Path, copia: Path) -> str:
    """Conta il tentativo andato male; al secondo l'ordine va tra gli scartati."""
    conto = file.with_suffix(".tentativi")
    fatti = (int(conto.read_text(encoding="utf-8")) if conto.is_file() else 0) + 1
    if fatti < TENTATIVI_SPEZZA:
        conto.write_text(str(fatti), encoding="utf-8")
        return "non spezzato, riprovo"
    conto.unlink(missing_ok=True)
    sposta(file, relativo, archivio / "scartati", copia)
    return "scartato: due tentativi di spezzarlo falliti"


def _gruppo_nuovo(ordini: Path, nome: str) -> str:
    """Cartella per i pezzi che non c'è ancora: non si sovrascrivono pezzi di un altro ordine."""
    base = spezzatore.nome_gruppo(nome)
    gruppo, numero = base, 1
    while (ordini / gruppo).exists():
        numero += 1
        gruppo = f"{base}-{numero}"
    return gruppo


def _uno(file: Path, relativo: str, archivio: Path, ordini: Path, copia: Path, chiama) -> str:
    nome = nome_ordine(relativo)
    risposta = chiama(spezzatore_prompt.costruisci(nome, file.read_text(encoding="utf-8", errors="replace"), MOTIVO))
    if not risposta.strip():
        return "nessuna risposta dal modello, riprovo"  # non è colpa dell'ordine: il tentativo non conta
    riuscito, esito = spezzatore_scrivi.scrivi(risposta, ordini, _gruppo_nuovo(ordini, nome))
    if not riuscito:
        return _fallito(file, relativo, archivio, copia)
    fila = ordini / "fila.txt"
    fila.touch()
    spezzatore_scrivi.accoda(fila, esito)
    file.with_suffix(".tentativi").unlink(missing_ok=True)
    sposta(file, relativo, archivio / "spezzati", copia)
    return f"spezzato in {len(esito)} ordini, messi in fila"


def spezza(archivio: Path, ordini: Path, copia: Path, chiama=spezzatore.chiedi_a_claude) -> list[str]:
    """Una riga di esito per ordine provato; al massimo quelli del giro e del tetto di oggi."""
    cartella = ordini / DA_SPEZZARE
    conteggio = ordini / "spezzatore-tetto"
    posti = min(spezzatore.MASSIMO_PER_GIRO, spezzatore_tetto.rimaste(conteggio))
    righe = []
    for file in sorted(cartella.rglob("*.txt"))[:posti]:
        file = percorso_sicuro.dentro(file, cartella)
        relativo = file.relative_to(percorso_sicuro.dentro(cartella, ordini)).as_posix()
        spezzatore_tetto.registra(conteggio)  # ogni chiamata conta: niente chiamate senza fine
        righe.append(f"{relativo}: {_uno(file, relativo, archivio, ordini, copia, chiama)}")
    return righe
