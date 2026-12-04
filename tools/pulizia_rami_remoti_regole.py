"""Quali rami su GitHub diventano etichette (tag archivio/...) e si tolgono. Solo regole, nessun comando."""
from __future__ import annotations

from tools import pulizia_rami_inutili as inutili
from tools import rami_protetti
from tools.pulizia_rami_pr_chiusa import decidi_pr_chiusa

ARCHIVIO = "archivio/"
CASA = "ai-house/"
SESSIONI = (CASA, "ai/")
ORE_SENZA_PR = 48.0


def candidato(ramo: str, aperte: set[str]) -> bool:
    """Vero se il ramo è di quelli che si possono toccare e non ha una PR aperta."""
    if rami_protetti.protetto(ramo) or ramo in aperte:
        return False
    return ramo.startswith((ARCHIVIO, *SESSIONI))


def motivo_per_togliere(ramo: str, ore_commit: float, pr: list[dict], fila: str) -> str | None:
    """Perché il ramo va trasformato in tag e tolto; None se resta."""
    if ramo.startswith(ARCHIVIO):
        return "è una copia di sicurezza"
    if not ramo.startswith(SESSIONI) or ramo in fila:
        return None
    chiusa, ore, aperta_o_unita = inutili.chiusa_non_unita_da(ramo, pr)
    if aperta_o_unita:
        return None  # i rami uniti li toglie la pulizia «già in main»
    if chiusa:
        return "la sua PR è chiusa senza unione" if decidi_pr_chiusa(ramo, True, ore, False, False, False) else None
    if ramo.startswith(CASA) and ore_commit >= ORE_SENZA_PR:
        return "non ha nessuna PR ed è fermo da più di due giorni"
    return None


def nome_tag(ramo: str) -> str:
    """archivio/x e ai-house/x diventano il tag archivio/x; ai/x diventa archivio/ai/x."""
    return ARCHIVIO + ramo.removeprefix(ARCHIVIO).removeprefix(CASA)
