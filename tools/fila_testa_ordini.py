"""Porta un ordine in coda in cima alla fila, nella cartella degli ordini scelta da cartella_ordini."""

from pathlib import Path

from tools.fila_casa import mai_provato, nome_ordine
from tools.fila_lettura_ordini import leggi_stato_ordini
from tools.percorsi_ordini import cartella_ordini


def metti_in_testa_ordini(runs_dir: Path, ordine: str) -> bool:
    """Vero se l'ordine è stato spostato in cima; falso se non c'è o è già partito."""
    percorso = cartella_ordini(runs_dir) / 'fila.txt'
    if not percorso.is_file():
        return False
    righe = percorso.read_text(encoding='utf-8').splitlines()
    attive = [i for i, r in enumerate(righe) if r.strip() and not r.strip().startswith('#')]
    scelte = [i for i in attive if righe[i].strip() == ordine]
    valore = leggi_stato_ordini(runs_dir).get(nome_ordine(ordine))
    if not scelte or (valore is not None and not mai_provato(valore)):
        return False
    righe.insert(attive[0], righe.pop(scelte[0]))
    temporaneo = percorso.with_suffix('.tmp')
    temporaneo.write_text('\n'.join(righe) + '\n', encoding='utf-8')
    temporaneo.replace(percorso)
    return True
