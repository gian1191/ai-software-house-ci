"""Il Mac fa da solo il suo pezzo dei giri pubblici, senza una sessione di Claude aperta (ordine O27).

    python -m tools.giri_del_mac                  # un giro intero; lo lancia ogni 10 minuti il servizio
    python -m tools.giri_del_mac --solo <numero>  # guarda una richiesta sola

Fa le due cose che la macchina Oracle non può fare:
1. aggiorna il `main` della copia pubblica con il portiere del Mac: dopo una promozione arriva là da solo;
2. fa i giri delle richieste con l'etichetta `giro-mac`, con gli stessi passi e lo stesso commento di Oracle
   (tools/giri_da_soli.py): anche qui si parte solo dopo la «pronta» del controllore (O40). Dopo un verde lancia qui, nel
   recinto del Mac, le prove di regola e quelle dei file cambiati, e scrive com'è andata in un secondo commento.

Due computer non fanno mai lo stesso ramo: Oracle salta l'etichetta `giro-mac`, qui si guarda solo quella, e chi trova un
giro già in corso su un ramo lo salta. Le prove passano da `tools/load_guard.py`: se il Mac è occupato si riprova dopo.
Il `main` del progetto vero non si tocca. Quello che ha lanciato lo ricorda in `ai-software-house-giri-mac.json`.
"""
from __future__ import annotations

import re
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from tools import esito_giro, ferma_tutto, giri_da_soli, notifica_mac, prove_di_regola, pubblico_giro, sistema, test_mirati, verde_per_unire
from tools import promozione_pubblica as copia

REGISTRO = "ai-software-house-giri-mac.json"
ULTIMO = "ultimo_sha.txt"  # il main vero già portato nella copia: lo scrive il portiere
LIMITE_PROVE = 20 * 60  # secondi: le prove di regola durano pochi minuti, oltre c'è qualcosa di bloccato
BLOCCATO = 2  # così esce il portiere quando ha trovato qualcosa che non deve uscire
_FINE = re.compile(r"^(?:OK|FAILED)\b.*$", re.MULTILINE)


def pronto(sotto_prova: Callable[[], bool] = notifica_mac.sotto_prova) -> bool:
    """Vero solo sul Mac, con il suo portiere. Dentro le prove è falso: non parte mai un giro vero."""
    return sistema.nome() == "mac" and not sotto_prova() and copia.SCRIPT.is_file()


def aggiorna_main(giro: giri_da_soli.Giro, portiere: Callable = subprocess.run) -> None:
    """Il giro di main del portiere, lo stesso comando di sempre. Se la copia è già a posto non manda niente."""
    prima = pubblico_giro.leggi(ULTIMO)
    try:
        codice = portiere([str(copia.SCRIPT)], capture_output=True, text=True, timeout=copia.TEMPO_SCRIPT, check=False).returncode
    except (OSError, subprocess.SubprocessError) as errore:
        giro.di(f"main della copia pubblica non aggiornato: il portiere non ha risposto ({type(errore).__name__})", guaio=True)
        return
    dopo = pubblico_giro.leggi(ULTIMO)
    if codice == BLOCCATO:
        giro.di("main della copia pubblica non aggiornato: il portiere ha trovato qualcosa che non deve uscire", guaio=True)
    elif codice != 0:
        giro.di("main della copia pubblica non aggiornato: il motivo è in stato.txt, nella cartella del portiere", guaio=True)
    elif dopo != prima:
        giro.di(f"main della copia pubblica aggiornato a {dopo[:8]}.")


def _da_provare(cartella: Path) -> tuple[list[str], list[str]]:
    """Le prove di regola, e quelle che parlano dei file cambiati. `cartella` è il lavoro unito: il primo genitore è sviluppo."""
    regola = prove_di_regola.moduli(cartella)
    cambiati = [nome for nome in test_mirati.file_cambiati(cartella, "HEAD^1") if nome.endswith(".py")]
    trovati = test_mirati.moduli_di_test(cartella, "tests", cambiati)
    if trovati is None:  # troppe, o un file che nessuna prova nomina: almeno i fogli di prova cambiati
        trovati = [Path(nome).stem for nome in cambiati if re.fullmatch(r"tests/test_\w+\.py", nome) and (cartella / nome).is_file()]
    return regola, sorted(set(trovati) - set(regola))


def prova_sul_mac(giro: giri_da_soli.Giro, numero: int, voce: dict[str, Any]) -> tuple[bool, str]:
    cartella = giri_da_soli._copia_unita(giro.casa, numero, voce)
    regola, mirate = _da_provare(cartella)
    fatto = giri_da_soli.nel_recinto(cartella, [f"tests.{nome}" for nome in [*regola, *mirate]], LIMITE_PROVE)
    verdi, fine = fatto.returncode == 0, _FINE.findall(fatto.stdout)
    righe = [f"**Prove del Mac: {'verdi' if verdi else 'rosse'}.** Fatte su macOS, dentro il recinto, sul lavoro unito a sviluppo.", "",
             f"- prove di regola: {len(regola)} fogli",
             f"- prove dei file cambiati: {', '.join(mirate) or 'nessuna in più'}",
             f"- risultato: `{fine[-1] if fine else 'nessuna riga finale'}`"]
    return verdi, "\n".join(righe if verdi else [*righe, *giri_da_soli.righe_rosse(fatto.stdout)])


def un_giro(giro: giri_da_soli.Giro, solo: int | None = None, portiere: Callable = subprocess.run) -> None:
    aggiorna_main(giro, portiere)  # per primo: i giri di tutti si confrontano con quel main
    richieste = giri_da_soli.aperte(giro.esegui, solo)
    giri_da_soli.passi(giro, {numero: scheda for numero, scheda in richieste.items() if giri_da_soli.ETICHETTA_MAC in scheda["etichette"]}, solo)


def nuovo(registro: Path, esegui: Callable = subprocess.run) -> giri_da_soli.Giro:
    """L'allarme guarda le scritture dell'aiutante di Oracle: il Mac non lo usa e non ne ha la chiave, manda con il suo portiere."""
    return giri_da_soli.Giro(esegui, registro, time.time(), allarme=lambda: None, casa=verde_per_unire.CASA, mac=True, prova=prova_sul_mac)


def _sul_mac(registro: Path, solo: int | None) -> giri_da_soli.Giro:
    giro = nuovo(registro)
    try:
        un_giro(giro, solo)
    except esito_giro.NonLetto as errore:  # quello che si è già fatto (il main) resta scritto nel registro
        giro.di(f"NON FATTO: {errore}.", guaio=True)
    return giro


def main(argv: list[str] | None = None, registri: Path | None = None) -> int:
    if ferma := ferma_tutto.motivo():
        print(f"{time.strftime('%Y-%m-%d %H:%M:%S')} Non faccio niente: {ferma}.")
        return 0
    fermo = None if pronto() else "questo pezzo dei giri lo fa solo il Mac, con il suo portiere della copia pubblica al suo posto"
    return giri_da_soli.dal_comando(argv, (registri or sistema.cartella_registri()) / REGISTRO, fermo, _sul_mac, __doc__)


if __name__ == "__main__":
    sys.exit(main())
