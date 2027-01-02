"""La macchina Oracle consegna un lavoro nella cassetta, anche a Mac spento (ordine O38).

Nel progetto vero Oracle non può scrivere. Ha un aiutante di GitHub con una chiave fissa che apre SOLO la cassetta (scelta di
Titolare del 2/1/2027). Da lì il lavoro lo prende il portiere (tools/portiere_progetto.py), che sta fuori da Oracle e non si
fida di niente: qui si guarda solo ciò che farebbe aspettare il lavoro per niente.

    python -m tools.consegna_cassetta consegna <ramo>   # il ramo salvato qui, con dentro l'ultimo `sviluppo`
    python -m tools.consegna_cassetta stato             # la chiave va bene? che cosa c'è nella cassetta?
    python -m tools.consegna_cassetta ricevi <App ID>   # una volta: legge la chiave (.pem) da chi la manda, prova e salva
    python -m tools.consegna_cassetta togli

Consegnare due volte la stessa versione non fa niente. Una versione nuova prende il posto di quella vecchia. A ogni consegna si
tolgono dalla cassetta solo i lavori già entrati in `sviluppo`. La chiave sta nella cartella del portiere della copia, chiusa
agli altri utenti e fuori dal recinto; ogni permesso vale per la sola cassetta, dura un'ora e si butta appena finito.
"""
from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from tools import (
    controlli_pubblici,
    ferma_tutto,
    giri_da_oracle,
    portiere_progetto,
    rami_protetti,
    riferimento_git,
    sistema,
    workspace,
)
from tools.giri_da_oracle import Aiutante, NonPronto
from tools.portiere_progetto import ATTESA_GIT, CASSETTA, CONSEGNA
from tools.verde_per_unire import BASE

CASA = Path(__file__).resolve().parents[1]
CHIAVE, NUMERO = "cassetta.pem", "cassetta.txt"
AIUTANTE = "casa-consegne-gian1191[bot]"  # mai quello del portiere: lui apre anche il progetto
# Senza «Workflows» GitHub rifiuta un ramo che porta i file di .github/workflows, e nella cassetta vuota quelli sono tutti nuovi
PERMESSI = {"contents": "write", "workflows": "write"}
INDIRIZZO = f"https://github.com/{CASSETTA}.git"


@dataclass
class Postino:
    """Git sul progetto di questa macchina, con la chiave della cassetta solo nei comandi che la aprono."""

    casa: Path
    chiave: str = ""
    cassetta: str = INDIRIZZO

    def git(self, *argomenti: str, apre: bool = False) -> subprocess.CompletedProcess:
        try:
            return workspace.lancia_git(self.casa, *argomenti, voci=portiere_progetto.con_la_chiave(self.chiave) if apre else None,
                                        timeout=ATTESA_GIT, text=True)
        except (OSError, subprocess.SubprocessError, workspace.WorkspaceError) as errore:
            raise NonPronto(f"git non è riuscito a fare «{argomenti[0]}» ({type(errore).__name__})") from None

    def leggi(self, *argomenti: str, altrimenti: str, apre: bool = False) -> str:
        fatto = self.git(*argomenti, apre=apre)
        if fatto.returncode != 0:
            raise NonPronto(altrimenti)
        return fatto.stdout.strip()

    def dentro(self, prima: str, dopo: str) -> bool:
        """Falso anche se git non conosce uno dei due: nel dubbio un lavoro non è ancora entrato."""
        return self.git("merge-base", "--is-ancestor", prima, dopo).returncode == 0

    def consegne(self) -> dict[str, str]:
        """ramo della cassetta → versione, solo per i lavori consegnati."""
        righe = self.leggi("ls-remote", "--heads", self.cassetta, altrimenti="non riesco a guardare nella cassetta", apre=True).splitlines()
        return {ramo: sha for sha, _, ramo in (riga.partition("\t") for riga in righe) if CONSEGNA.fullmatch(ramo)}


def _da_consegnare(postino: Postino, ramo: str) -> tuple[str, str]:
    """(versione del lavoro, `sviluppo` di adesso); `NonPronto` se il portiere lo terrebbe fermo."""
    try:
        controlli_pubblici.ramo_copia(riferimento_git.sicuro(ramo))
    except ValueError:
        raise NonPronto("il nome del ramo non è quello di un lavoro della casa o di una sessione") from None
    sha = postino.leggi("rev-parse", "--verify", "--quiet", f"refs/heads/{ramo}^{{commit}}", altrimenti=f"qui non c'è il ramo {ramo}")
    postino.leggi("fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{BASE}:refs/remotes/origin/{BASE}",
                  altrimenti=f"non riesco a leggere {BASE} da GitHub: riprova fra poco")
    sviluppo = postino.leggi("rev-parse", "--verify", f"refs/remotes/origin/{BASE}^{{commit}}", altrimenti=f"non trovo {BASE}")
    if postino.dentro(sha, sviluppo):
        raise NonPronto(f"questo lavoro è già in {BASE}")
    if not postino.dentro(sviluppo, sha):
        raise NonPronto(f"il lavoro non ha dentro l'ultimo {BASE}: aggiornalo, rifai il giro e poi consegna")
    return sha, sviluppo


def _svuota(postino: Postino, consegne: dict[str, str], sviluppo: str) -> int:
    """Toglie i lavori già entrati in `sviluppo`. Se intanto un ramo è cambiato GitHub rifiuta, e quel ramo resta."""
    tolti = 0
    for ramo, sha in consegne.items():
        if postino.dentro(sha, sviluppo):
            _, push, _, *cancella = rami_protetti.comando_cancella(ramo)
            tolti += postino.git(push, "--quiet", f"--force-with-lease={ramo}:{sha}", postino.cassetta, *cancella, apre=True).returncode == 0
    return tolti


def consegna(postino: Postino, aiutante: Aiutante, ramo: str) -> str:
    """Mette il lavoro nella cassetta e racconta com'è andata."""
    sha, sviluppo = _da_consegnare(postino, ramo)
    dove = f"refs/heads/consegna/{BASE}/{ramo}"
    with portiere_progetto._permesso(aiutante, CASSETTA, "write", workflows="write") as postino.chiave:
        consegne = postino.consegne()
        vecchia = consegne.pop(dove, "")
        if vecchia != sha:
            postino.leggi("push", "--quiet", f"--force-with-lease={dove}:{vecchia}", postino.cassetta, f"{sha}:{dove}",
                          altrimenti="la cassetta non ha preso il lavoro: riprova fra poco", apre=True)
        tolti = _svuota(postino, consegne, sviluppo)
    detto = f"C'era già: {ramo} ({sha[:8]})." if vecchia == sha else f"CONSEGNATO: {ramo} ({sha[:8]}). Adesso tocca al portiere."
    return detto + (f" Tolti dalla cassetta {tolti} lavori già entrati." if tolti else "")


def stato(postino: Postino, aiutante: Aiutante) -> str:
    prova(aiutante)
    with portiere_progetto._permesso(aiutante, CASSETTA, "read") as postino.chiave:
        consegne = postino.consegne()
    return "\n".join(["La chiave della cassetta c'è e apre solo quella.", f"Lavori nella cassetta: {len(consegne)}.",
                      *(f"- {ramo.removeprefix('refs/heads/consegna/')} ({sha[:8]})" for ramo, sha in sorted(consegne.items()))])


# --- la chiave ------------------------------------------------------------------------------------------------------

def prova(aiutante: Aiutante) -> None:
    portiere_progetto.prova(aiutante, AIUTANTE, (CASSETTA,), PERMESSI)


def _aiutante(cartella: Path) -> Aiutante:
    foglio = cartella / CHIAVE
    try:
        if foglio.is_symlink() or foglio.stat().st_mode & 0o077:
            raise NonPronto("la chiave della cassetta si può leggere da altri utenti: toglila e rimettila")
        return Aiutante((cartella / NUMERO).read_text(encoding="utf-8").strip(), foglio.read_text(encoding="utf-8"))
    except OSError:
        raise NonPronto("su questa macchina non c'è la chiave della cassetta") from None


def ricevi(numero: str, chiave: str, cartella: Path) -> None:
    """Prova l'aiutante e, solo se apre la cassetta e nient'altro, salva numero e chiave."""
    if not re.fullmatch(r"[0-9]+", numero):
        raise NonPronto("manca il numero dell'aiutante (App ID, in cima alla sua pagina)")
    if not chiave.strip():
        raise NonPronto("la chiave non è arrivata: guarda se il file .pem è negli Scaricati")
    prova(Aiutante(numero, chiave))
    giri_da_oracle._scrivi_chiuso(cartella / NUMERO, numero + "\n")
    giri_da_oracle._scrivi_chiuso(cartella / CHIAVE, chiave)


def togli(cartella: Path) -> str:
    tolti = [nome for nome in (CHIAVE, NUMERO) if (cartella / nome).is_file()]
    for nome in tolti:
        (cartella / nome).unlink()
    return f"TOLTO: {', '.join(tolti) or 'non c’era niente'}.\nAdesso cancella l'aiutante anche su GitHub: {giri_da_oracle.PAGINA_AIUTANTI}"


def _azione(argv: list[str], cartella: Path, postino: Postino) -> str:
    if sistema.nome() != "linux":
        raise NonPronto("questa riga va lanciata sulla macchina Oracle, non qui")
    match argv:
        case ["consegna", ramo]:
            if fermo := ferma_tutto.motivo():
                raise NonPronto(fermo)
            return consegna(postino, _aiutante(cartella), ramo)
        case ["stato"]:
            return stato(postino, _aiutante(cartella))
        case ["ricevi", numero]:
            ricevi(numero, sys.stdin.read(), cartella)
            return "TUTTO BENE: la chiave apre solo la cassetta. Adesso butta il file .pem dagli Scaricati."
        case ["togli"]:
            return togli(cartella)
    raise NonPronto("comando sconosciuto: consegna <ramo>, stato, ricevi <App ID>, togli")


def main(argv: list[str] | None = None, cartella: Path | None = None, **scelte: Any) -> int:
    try:
        print(_azione(sys.argv[1:] if argv is None else argv, cartella or giri_da_oracle._cartella(), Postino(CASA, **scelte)))
    except NonPronto as errore:
        print(f"NON FATTO: {errore}.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
