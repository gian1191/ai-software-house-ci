"""Ambiente minimo per i comandi lanciati sul codice degli aiutanti.

Quando la casa prova il codice scritto da un modello, quel codice gira con le variabili
d'ambiente che gli passiamo. Prima riceveva tutte le chiavi segrete della casa (modelli,
firma delle revisioni) e la HOME vera, con dentro altre chiavi. Qui passa solo lo stretto
necessario e una casa finta, vuota.
"""
import os
from collections.abc import Mapping
from pathlib import Path

VOCI_AMMESSE = ("PATH", "LANG", "LC_ALL", "TMPDIR")


def ambiente(casa_finta: Path) -> dict:
    """Variabili per `subprocess.run(env=...)`: PATH, LANG, LC_ALL, TMPDIR (se ci sono),
    CI=1 e HOME=<casa_finta>, che deve essere una cartella vuota.

    NODE_DISABLE_COMPILE_CACHE=1: Node non usa la sua memoria dei programmi già letti, che tiene
    nella cartella provvisoria e prende per buona chiunque l'abbia scritta (K62). NODE_COMPILE_CACHE
    non passa mai."""
    env = {nome: os.environ[nome] for nome in VOCI_AMMESSE if nome in os.environ}
    env["CI"] = "1"
    env["NODE_DISABLE_COMPILE_CACHE"] = "1"
    env["HOME"] = str(casa_finta)
    return env


def per_node(env: Mapping[str, str]) -> dict:
    """L'ambiente di Node fuori dal recinto: una copia di `env` senza NODE_COMPILE_CACHE e con
    NODE_DISABLE_COMPILE_CACHE=1. Node non usa la sua memoria dei programmi già letti, che sta nella cartella
    provvisoria e prende per buona chiunque l'abbia scritta (K62). Tutti i programmi della casa che lanciano
    Node passano da qui (G14); la prova tests/test_ambiente_pulito_regola_node.py lo controlla."""
    pulito = {nome: valore for nome, valore in env.items() if nome != "NODE_COMPILE_CACHE"}
    pulito["NODE_DISABLE_COMPILE_CACHE"] = "1"
    return pulito
