"""Smistatore delle sessioni «non approvate»: a ognuna dà un destino, così nessuna resta senza proprietario.

Destini possibili (solo lettura: questo modulo decide e scrive un rapporto, non cancella e non rilancia):
- cancella: il lavoro è già in main, oppure l'ordine ha poi avuto una sessione approvata;
- aspetta: l'ordine è già in fila, non serve rimetterlo;
- spezza: bocciato almeno 2 volte, o dopo molti cicli, o è una rilavorazione di PR: va allo spezzatore;
- rimetti-in-fila: bocciato una volta sola e fuori fila: si riprova.
"""

from __future__ import annotations

from pathlib import Path

from tools import percorso_sicuro, spezza_dopo_bocciature as sdb

CANCELLA = "cancella"
ASPETTA = "aspetta"
SPEZZA = "spezza"
RIMETTI = "rimetti-in-fila"


def destino(nome: str, righe_stato: list[str], in_fila: bool, lavoro_in_main: bool) -> str:
    """Il destino di una sessione non approvata dell'ordine `nome`."""
    if lavoro_in_main or sdb._ultima_riga_approvata(nome, righe_stato):
        return CANCELLA
    if in_fila:
        return ASPETTA
    if (
        sdb._conta_bocciature(nome, righe_stato) >= 2
        or sdb._bocciata_dopo_molti_cicli(nome, righe_stato)
        or sdb._is_rilavora_pr(nome)
    ):
        return SPEZZA
    return RIMETTI


def rapporto(nomi: list[str], righe_stato: list[str], in_fila: set[str], in_main: set[str]) -> list[str]:
    """Una riga «nome: destino» per ordine, nell'ordine dato."""
    return [f"{n}: {destino(n, righe_stato, n in in_fila, n in in_main)}" for n in nomi]


def scrivi_rapporto(percorso: Path, righe: list[str]) -> None:
    """Scrive il rapporto (una riga per ordine) nel file indicato."""
    percorso.write_text("\n".join(righe) + ("\n" if righe else ""), encoding="utf-8")


PER_GIRO = 2  # al massimo due ordini rimessi in fila per giro, per non riempire la casa


def _nomi_in_fila(fila: Path) -> set[str]:
    """Nomi degli ordini già scritti in fila, anche quelli commentati (in attesa o tolti apposta)."""
    from tools.fila_casa import nome_ordine

    if not fila.is_file():
        return set()
    nomi = set()
    for riga in fila.read_text(encoding="utf-8").splitlines():
        testo = riga.strip().lstrip("#").strip()
        if testo.endswith(".txt") or ".txt " in testo:
            nomi.add(nome_ordine(testo.split()[0]))
    return nomi


def percorso_ordine(cartella: Path, nome: str) -> str | None:
    """Percorso (relativo alla cartella ordini) del file dell'ordine `nome`, se esiste."""
    from tools.fila_casa import nome_ordine

    for f in sorted(cartella.rglob("*.txt")):
        rel = f.relative_to(cartella).as_posix()
        if nome_ordine(rel) == nome:
            return rel
    return None


def ordini_non_approvati(righe_stato: list[str]) -> list[str]:
    """Nomi degli ordini la cui ultima riga «finito» è non approvata, nell'ordine di comparsa."""
    ultimo: dict[str, str] = {}
    for riga in righe_stato:
        nome, _, resto = riga.partition(":")
        if resto.strip().startswith("finito"):
            ultimo[nome.strip()] = resto
    return [n for n, r in ultimo.items() if "non approvato" in r]


def esegui(cartella: Path, scrivi: bool = True) -> list[str]:
    """Rimette in fila (al massimo PER_GIRO) gli ordini bocciati una volta sola e fuori fila; scrive il rapporto."""
    stato = cartella / "fila-stato.txt"
    fila = cartella / "fila.txt"
    righe_stato = stato.read_text(encoding="utf-8").splitlines() if stato.is_file() else []
    in_fila = _nomi_in_fila(fila)
    nomi = ordini_non_approvati(righe_stato)
    esito = rapporto(nomi, righe_stato, in_fila, set())
    if scrivi:
        scrivi_rapporto(cartella / "smistamento.txt", esito)
        dafare = [n for n in nomi if destino(n, righe_stato, n in in_fila, False) == RIMETTI][:PER_GIRO]
        nuovi = []
        for p in (percorso_ordine(cartella, n) for n in dafare):
            try:
                if p:
                    percorso_sicuro.dentro(cartella / p, cartella)  # solo ordini dentro la cartella degli ordini
                    nuovi.append(p)
            except ValueError:
                continue
        if nuovi:
            fila = percorso_sicuro.dentro(fila, cartella)
            with open(fila, "a", encoding="utf-8") as scritto:  # si aggiunge in fondo: il contenuto della fila non si rilegge
                scritto.write("\n# --- smistatore: bocciati una volta, rimessi in fila ---\n" + "\n".join(nuovi) + "\n")
    return esito


if __name__ == "__main__":
    from tools.percorsi_ordini import cartella_ordini

    print("\n".join(esegui(cartella_ordini(Path("runs")))))
