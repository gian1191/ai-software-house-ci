"""I rifacimenti passano davanti: le righe «rilavora-…» della fila vengono prima delle altre (regola di Titolare).

La usano la casa (`fila_prossimo`, a ogni scelta) e Claude Code (hook `rifacimenti_in_testa`).
"""
from __future__ import annotations

from pathlib import Path

from tools import ordine_da_eseguire


def e_rifacimento(riga: str) -> bool:
    return riga.strip().startswith("rilavora-")


def _attiva(riga: str) -> bool:
    return bool(riga.strip()) and not riga.strip().startswith("#")


def rifacimenti_prima(righe: list[str]) -> list[str]:
    """Stesse righe, con i rifacimenti in testa; dentro i due gruppi l'ordine del file non cambia."""
    return sorted(righe, key=lambda riga: not e_rifacimento(riga))


OGNI = 3  # dopo quanti rifacimenti di fila passa un ordine nuovo
FILE_OGNI = "rifacimenti-ogni.txt"


def alternati(righe: list[str], ogni: int = OGNI, stanco=None) -> list[str]:
    """Righe attive: al massimo `ogni` rifacimenti di fila, poi la prima riga normale, e si ricomincia.

    `stanco(riga) -> bool` (facoltativa): i rifacimenti stanchi contano come righe normali.
    Finiti i normali (o i rifacimenti) il resto segue nell'ordine del file."""
    ogni = max(1, ogni)
    attive = [r for r in righe if _attiva(r)]
    rifacimenti = [r for r in attive if e_rifacimento(r) and not (stanco and stanco(r))]
    normali = [r for r in attive if r not in rifacimenti]
    risultato: list[str] = []
    while rifacimenti or normali:
        for _ in range(ogni):
            if rifacimenti:
                risultato.append(rifacimenti.pop(0))
        if normali:
            risultato.append(normali.pop(0))
    return risultato


def _nome(riga: str) -> str:
    nome = riga.strip().replace("/", "-")
    return nome[:-4] if nome.endswith(".txt") else nome


def stanco(riga: str, righe_stato: list[str], tentativi: int = 2) -> bool:
    """Vero se è un rifacimento già provato davvero `tentativi` volte: smette di saltare la fila.

    Gli avvii finiti con «Servizi non pronti» o «non partito» non contano (come in `ordine_da_eseguire`)."""
    if not e_rifacimento(riga):
        return False
    nome = _nome(riga)
    return ordine_da_eseguire.tentativi_veri([r for r in righe_stato if r.startswith(f"{nome}:")]) >= tentativi


def tocca_al_nuovo(righe_stato: list[str], ogni: int = OGNI) -> bool:
    """Vero se le ultime `ogni` partenze (righe «avviato» dello stato) sono tutte rifacimenti.

    Conta le partenze vere, non l'ordine scritto in fila: un rifacimento bocciato che riparte subito consuma un posto."""
    partenze = [r for r in righe_stato if ": avviato" in r][-max(1, ogni):]
    return len(partenze) >= max(1, ogni) and all(e_rifacimento(r.split(":", 1)[0]) for r in partenze)


def ogni_da_file(cartella: Path) -> int:
    """Il «3» della regola: si legge da <cartella ordini>/rifacimenti-ogni.txt se c'è e vale un numero giusto."""
    try:
        valore = int((Path(cartella) / FILE_OGNI).read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return OGNI
    return valore if valore >= 1 else OGNI


def sposta(testo: str) -> str:
    """Testo della fila con i rifacimenti rimasti indietro spostati prima del primo ordine nuovo."""
    righe = testo.splitlines()
    primo = next((i for i, r in enumerate(righe) if _attiva(r) and not e_rifacimento(r)), len(righe))
    indietro = [r for r in righe[primo:] if e_rifacimento(r)]
    if not indietro:
        return testo
    resto = [r for r in righe[primo:] if not e_rifacimento(r)]
    return "\n".join([*righe[:primo], *indietro, *resto]) + "\n"


def riordina(fila: Path) -> int:
    """Riscrive la fila se serve; ritorna quanti rifacimenti ha spostato (0 anche se il file non si può usare)."""
    try:
        testo = fila.read_text(encoding="utf-8")
        nuovo = sposta(testo)
        if nuovo == testo:
            return 0
        provvisorio = fila.with_name(f"{fila.name}.nuovo")
        provvisorio.write_text(nuovo, encoding="utf-8")
        provvisorio.replace(fila)
    except OSError:
        return 0
    return sum(1 for prima, dopo in zip(testo.splitlines(), nuovo.splitlines()) if prima != dopo and e_rifacimento(dopo))
