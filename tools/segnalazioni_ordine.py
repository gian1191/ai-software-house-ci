"""Mette in cima alla fila l'ordine di correzione per le segnalazioni nuove di Sonar. Niente Claude e niente attese."""
from __future__ import annotations

from pathlib import Path

from tools import copertura_pubblico_auto as auto
from tools import freno_generatori, segnalazioni_nuove
from tools.archivio_destino import in_cima
from tools.percorsi_ordini import cartella_ordini
from tools.segnalazioni_ordine_testo import PREFISSO, nome_ordine, testo_ordine


def _originale(cartella: Path, ramo: str) -> str:
    """Il lavoro di partenza di un ramo della casa approvato; vuoto per sviluppo."""
    if ramo == "sviluppo":
        return ""
    stato = (cartella / "fila-stato.txt").read_text(encoding="utf-8").splitlines()
    nome = auto.ordine_approvato(ramo.removeprefix("ai-house/"), stato)
    return auto.testo_originale(cartella, nome) if nome else ""


def metti_in_fila(ramo: str, numero: int, runs: Path, token: str) -> str | None:
    cartella = cartella_ordini(runs)
    originale = _originale(cartella, ramo)
    if ramo != "sviluppo" and not originale:
        return None  # lavoro non ancora approvato: ci pensa già la fila
    voci = segnalazioni_nuove.nuove(token, numero)
    if not voci:
        return None
    elenco = "\n".join(v.testo() for v in voci)
    nome = nome_ordine(ramo, elenco)
    if (cartella / nome).exists():
        return None
    if not freno_generatori.scrivi_ordine(cartella, nome, testo_ordine(ramo, elenco, originale), PREFISSO, elenco):
        return None
    in_cima(cartella / "fila.txt", nome)
    return nome
