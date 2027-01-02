"""Ambiente minimo per i comandi lanciati sul codice degli aiutanti.

Quando la casa prova il codice scritto da un modello, quel codice gira con le variabili
d'ambiente che gli passiamo. Prima riceveva tutte le chiavi segrete della casa (modelli,
firma delle revisioni) e la HOME vera, con dentro altre chiavi. Qui passa solo lo stretto
necessario e una casa finta, vuota.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
from collections.abc import Iterator, Mapping
from pathlib import Path
from urllib.parse import unquote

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


# --- S33: una prova che cade non scrive mai una password vera ---------------------------------------------------
# Gli stessi nomi di `pubblico_scanner.SENSIBILI` (una prova lo controlla): questo foglio non importa altri pezzi della
# casa, perché lo usano i guardiani.
SENSIBILI = r"KEY|TOKEN|SECRET|PASS|AUTH|EMAIL|CHAT|PHONE|HOST|WEBHOOK|DATABASE_URL"
COPERTO = "********"
MINIMO = 8  # un valore più corto somiglia a troppe parole comuni
_DI_CASA = re.compile(r"(?i)(https?://)?(localhost|127\.0\.0\.1|0\.0\.0\.0|sonarcloud\.io)(:\d+)?/?")
# «://nome:password@»: unittest può averne tagliato un pezzo («segn[12 chars]bile»), e allora in mezzo ci sono spazi.
_IN_INDIRIZZO = re.compile(r"(://[^\s:/@\"'`]{0,100}:)((?:\[\d{1,9} chars\]|[^\s/\"'`]){1,300})(?=@)")
_SEGNAPOSTO = re.compile(r"\$?\{[^{}]{1,60}\}|<[^<>]{1,60}>|\*+")
_CHIAVE = re.compile(r"KEY|TOKEN|SECRET|PASS")


def per_prove(env: Mapping[str, str] | None = None) -> dict:
    """L'ambiente per le prove lanciate fuori dal recinto: quello della casa senza nessun nome sensibile.

    Nessuna eccezione: i giri pubblici non hanno queste variabili e le prove lì sono verdi."""
    env = os.environ if env is None else env
    pulito = {nome: valore for nome, valore in env.items() if not re.search(SENSIBILI, nome.upper())}
    # Una prova che importa `orchestrator`, `qa_tools` o `sonar_pr` rileggerebbe le chiavi dal foglio `.env` della casa.
    return {**pulito, "PYTHON_DOTENV_DISABLED": "1"}


def _segreti(env: Mapping[str, str]) -> tuple[set[str], set[str]]:
    """(valori da coprire interi, valori da coprire anche a pezzi). A pezzi solo le chiavi e le password: un percorso o
    un indirizzo a pezzi coprirebbe anche righe che non c'entrano."""
    interi: set[str] = set()
    a_pezzi: set[str] = set()
    for nome, valore in env.items():
        if not re.search(SENSIBILI, nome.upper()):
            continue
        for password in (trovata[2] for trovata in _IN_INDIRIZZO.finditer(valore)):
            a_pezzi |= {password, unquote(password)}
        if len(valore) >= MINIMO and not _DI_CASA.fullmatch(valore):
            chiave = _CHIAVE.search(nome.upper()) and "://" not in valore and not valore.startswith("/")
            (a_pezzi if chiave else interi).add(valore)
    return interi, a_pezzi


def _scritture(valore: str) -> set[str]:
    """Le forme in cui un valore finisce in un registro: com'è, con le barre di Python o di un JSON, una riga per volta."""
    forme = {valore, repr(valore)[1:-1], json.dumps(valore)[1:-1], json.dumps(valore, ensure_ascii=False)[1:-1]}
    return forme | {riga for riga in valore.splitlines() if len(riga) >= MINIMO}


def _pezzi(testo: str, a_pezzi: set[str]) -> Iterator[tuple[int, int]]:
    """Dove sta ogni gruppo di MINIMO lettere di una chiave: unittest taglia i valori lunghi e ne lascia dei pezzi."""
    gruppi = {forma[i:i + MINIMO] for forma in a_pezzi for i in range(len(forma) - MINIMO + 1)}
    if gruppi:
        yield from ((i, i + MINIMO) for i in range(len(testo) - MINIMO + 1) if testo[i:i + MINIMO] in gruppi)


def copri(testo: str | None, env: Mapping[str, str] | None = None) -> str:
    """Il testo con gli asterischi al posto dei valori sensibili dell'ambiente e delle password dentro gli indirizzi.

    Il resto della riga non cambia: l'errore si deve ancora capire. Lo usa chi scrive l'uscita di una prova in un
    registro, in un avviso o nel corpo di una richiesta."""
    testo = testo or ""
    interi, a_pezzi = _segreti(os.environ if env is None else env)
    a_pezzi = {forma for valore in a_pezzi for forma in _scritture(valore) if forma}
    interi = {forma for valore in interi for forma in _scritture(valore)} | a_pezzi
    posti = [(trovato.start(), trovato.end()) for valore in interi for trovato in re.finditer(re.escape(valore), testo)]
    posti += _pezzi(testo, a_pezzi)
    posti += [trovato.span(2) for trovato in _IN_INDIRIZZO.finditer(testo) if not _SEGNAPOSTO.fullmatch(trovato[2])]
    return _con_gli_asterischi(testo, posti)


def _con_gli_asterischi(testo: str, posti: list[tuple[int, int]]) -> str:
    """Un solo COPERTO per ogni tratto; i tratti che si toccano diventano uno."""
    parti, arrivato, coperto_fino = [], 0, -1
    for inizio, fine in sorted(posti):
        if inizio > coperto_fino:
            parti += [testo[arrivato:inizio], COPERTO]
        arrivato = coperto_fino = max(arrivato, fine)
    return "".join(parti) + testo[arrivato:]


def lancia_coperto(argv: list[str], cartella: Path | None = None) -> int:
    """Lancia delle prove con `per_prove` e ne scrive l'uscita riga per riga, già coperta. Risponde con il loro codice."""
    with subprocess.Popen(argv, cwd=cartella, env=per_prove(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          errors="replace") as figlio:
        for riga in figlio.stdout or ():
            print(copri(riga), end="", flush=True)
    return figlio.returncode
