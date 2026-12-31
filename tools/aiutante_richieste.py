"""Il secondo aiutante di GitHub: dalla macchina Oracle legge le richieste del progetto privato e ci scrive un commento (O24).

La chiave che c'è già sulla macchina sa solo leggere il codice: le richieste non le vede (GitHub risponde 403), e non si
allarga. Scelta di Titolare del 29/12/2026: un'altra GitHub App, montata sul solo progetto privato, con un permesso solo
(«Pull requests», lettura e scrittura). Non può unire in sviluppo o in main, né mandare codice suo. Può solo portare un ramo
di una richiesta alla pari con la sua base (tools/rami_alla_pari.py, O31, scelta di Titolare del 31/12/2026). È diversa da quella dei giri pubblici
(tools/giri_da_oracle.py), che resta montata sulla sola copia pubblica. Ha un nome suo: un suo commento non sembra mai
scritto da Titolare. La chiave sta nella cartella del portiere (chiusa, fuori dal progetto e dal recinto); ogni permesso
dura un'ora e si butta appena finito.

Uso, sulla macchina:
    python -m tools.aiutante_richieste ricevi <App ID>   # legge la chiave (.pem) da chi la manda, prova e salva
    python -m tools.aiutante_richieste stato
    python -m tools.aiutante_richieste togli
"""
from __future__ import annotations

import contextlib
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import requests

from tools import giri_da_oracle, sistema
from tools.controlli_pubblici import REPO_PRIVATO as REPO
from tools.giri_da_oracle import Aiutante, NonPronto

CHIAVE = "richieste.pem"
NUMERO = "richieste.txt"
PERMESSI = {"pull_requests": "write"}
STRADE = (f"repos/{REPO}/pulls", f"repos/{REPO}/issues/")  # solo qui si usa il suo permesso: il resto lo legge la chiave di sempre


def _dal_foglio(cartella: Path) -> Aiutante:
    foglio = cartella / CHIAVE
    try:
        if foglio.is_symlink() or foglio.stat().st_mode & 0o077:
            raise NonPronto("il foglio della chiave si può leggere da altri utenti: togli la chiave e rimettila")
        return Aiutante((cartella / NUMERO).read_text(encoding="utf-8").strip(), foglio.read_text(encoding="utf-8"))
    except OSError as errore:
        raise NonPronto("su questa macchina non c'è la chiave dell'aiutante delle richieste") from errore


def _posto(aiutante: Aiutante) -> dict[str, Any]:
    return aiutante._json(aiutante.domanda("GET", f"repos/{REPO}/installation"), 200,
                          altrimenti="l'aiutante non è montato su ai-software-house: premi «Install» nella sua pagina")


@contextlib.contextmanager
def _permesso(aiutante: Aiutante, dove: int) -> Iterator[str]:
    dati = {"repositories": [REPO.split("/")[1]], "permissions": PERMESSI}
    nuovo = aiutante._json(aiutante.domanda("POST", f"app/installations/{dove}/access_tokens", dati=dati), 201,
                           altrimenti="GitHub non dà il permesso all'aiutante: guarda i suoi permessi")["token"]
    try:
        yield nuovo
    finally:
        with contextlib.suppress(NonPronto):
            aiutante.domanda("DELETE", "installation/token", nuovo)


def prova(aiutante: Aiutante) -> None:
    """`NonPronto`, con il motivo, se l'aiutante può più o meno del dovuto, o se è montato anche altrove."""
    aiutante.nome()
    posto = _posto(aiutante)
    ha = {voce: valore for voce, valore in posto["permissions"].items() if voce != "metadata"}
    if ha != PERMESSI:
        diversi = ", ".join(sorted(voce for voce in {*ha, *PERMESSI} if ha.get(voce) != PERMESSI.get(voce)))
        raise NonPronto(f"i permessi dell'aiutante non sono quelli giusti: guarda {diversi}")
    if posto.get("repository_selection") != "selected":
        raise NonPronto("l'aiutante è montato su tutti i tuoi progetti: scegli «Only select repositories» e solo ai-software-house")
    # il permesso di ogni giorno è ristretto: per sapere dove arriva la chiave se ne chiede uno intero, e si butta
    intero = aiutante._json(aiutante.domanda("POST", f"app/installations/{posto['id']}/access_tokens"), 201,
                            altrimenti="GitHub non dà il permesso")["token"]
    progetti = aiutante._json(aiutante.domanda("GET", "installation/repositories", intero), 200,
                              altrimenti="non vedo dove è montato l'aiutante")
    aiutante.domanda("DELETE", "installation/token", intero)
    if [progetto["full_name"] for progetto in progetti["repositories"]] != [REPO]:
        raise NonPronto("l'aiutante apre anche altri progetti: lasciagli solo ai-software-house")


def ricevi(numero: str, chiave: str, cartella: Path) -> None:
    """Prova l'aiutante e, solo se va bene, salva numero e chiave."""
    if not re.fullmatch(r"\d+", numero):
        raise NonPronto("manca il numero dell'aiutante (App ID, in cima alla sua pagina)")
    if not chiave.strip():
        raise NonPronto("la chiave non è arrivata: guarda se il file .pem è negli Scaricati")
    prova(Aiutante(numero, chiave))
    giri_da_oracle._scrivi_chiuso(cartella / NUMERO, numero + "\n")
    giri_da_oracle._scrivi_chiuso(cartella / CHIAVE, chiave)


def togli(cartella: Path) -> list[str]:
    tolti = [nome for nome in (CHIAVE, NUMERO) if (cartella / nome).is_file()]
    for nome in tolti:
        (cartella / nome).unlink()
    return tolti


@contextlib.contextmanager
def collegato(cartella: Path | None = None, esegui: Callable = subprocess.run) -> Iterator[Callable]:
    """Un `esegui` per `gh api`: alle richieste del progetto privato va con il permesso dell'aiutante, al resto come prima.

    Il permesso va solo nell'ambiente di quel comando: mai nella riga di comando, mai nei registri."""
    aiutante = _dal_foglio(cartella or giri_da_oracle._cartella())
    with _permesso(aiutante, _posto(aiutante)["id"]) as permesso:
        def lancia(comando: list[str], **scelte: Any) -> subprocess.CompletedProcess:
            if comando[:2] == ["gh", "api"] and any(parola.startswith(STRADE) for parola in comando):
                scelte["env"] = {**(scelte.get("env") or os.environ), "GH_TOKEN": permesso}
            return esegui(comando, **scelte)
        yield lancia


def main(argv: list[str] | None = None, cartella: Path | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cartella = cartella or giri_da_oracle._cartella()
    try:
        if argv[:1] == ["ricevi"] and len(argv) == 2:
            if sistema.nome() != "linux":
                raise NonPronto("questa riga va lanciata sulla macchina Oracle, non qui")
            ricevi(argv[1], sys.stdin.read(), cartella)
            print("TUTTO BENE: l'aiutante legge le richieste e può scriverci. Adesso butta il file .pem dagli Scaricati.")
        elif argv == ["stato"]:
            prova(_dal_foglio(cartella))
            print("L'aiutante delle richieste c'è e funziona.")
        elif argv == ["togli"]:
            print("TOLTO: " + (", ".join(togli(cartella)) or "non c'era niente") + ".")
            print(f"Adesso cancella l'aiutante anche su GitHub: {giri_da_oracle.PAGINA_AIUTANTI}")
        else:
            print(__doc__, file=sys.stderr)
            return 2
    except NonPronto as errore:
        print(f"NON FATTO: {errore}.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
