"""Quello che il Mac dà a chi controlla al posto suo (Oracle, il portiere del progetto), finto: elenchi e impronte delle chiavi."""
import json

from tools import giri_da_oracle as gdo

VERA = "Zq7mW2xK9" + "pLr4TbN8vC"  # una chiave del Mac senza una forma conosciuta
SALE = b"s" * 32
CASA_MAC = "/Us" + "ers/mario"


def fagotto(**cambi) -> str:
    pezzi = {"quando": 1_800_000_000, "casa": CASA_MAC, "aiutante": "123", "dati": ["computer-di-mario"],
             "sale": SALE.hex(), "impronte": [f"{len(VERA)}:{gdo._impronta(SALE, VERA)}"],
             "elenchi": {"parole-private.txt": "Parolafinta\tUtente\nretefinta\trete", "privati.txt": "", "ammessi.txt": ""}}
    return json.dumps(pezzi | cambi)
