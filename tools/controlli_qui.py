"""Controlli di un progetto sul nostro computer, con il bollino su GitHub.

Per i progetti futuri (privati): le prove girano qui (Mac oggi, macchina Oracle domani), non sui computer di
GitHub, e il risultato si scrive sul commit come «stato» verde o rosso. Il codice non esce dal progetto privato
e il bollino non consuma i crediti dei controlli.

Le prove di un progetto sono codice scritto dai modelli: girano dentro il recinto (tools/recinto.py, ordine K03),
senza rete e senza le tue chiavi. Dove il recinto non c'è, il comando si ferma: niente prove e niente bollino.

    python -m tools.controlli_qui <cartella-del-progetto> [--senza-bollino]
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

from tools import ambiente_pulito, controlli_pubblici, limite_tempo, load_guard, recinto

CONTESTO = "Controlli sul nostro computer"
MAX_DESCRIZIONE = 140
REPO_COPIA = controlli_pubblici.REPO_COPIA  # il progetto pubblico di copia: qui non si lavora
FRASE_NIENTE_RECINTO = "il recinto non c'è o non accetta questa cartella: niente prove e niente bollino"
_REPO = re.compile(r"github\.com[:/]([^/\s]+/[^/\s]+?)(?:\.git)?/?$")


def passi(progetto: Path) -> list[tuple[str, list[str]]]:
    """Strumento della copertura al 100% se il progetto ce l'ha, altrimenti le prove con unittest."""
    if (Path(progetto) / "tools" / "copertura_totale.py").is_file():
        return [("copertura", [sys.executable, "tools/copertura_totale.py"])]
    return [("prove", [sys.executable, "-m", "unittest", "discover", "-s", "tests"])]


def _lancia_con_limite(argv, cwd=None, env=None, **_):
    """Lancia un passo dentro il recinto, nella cartella del progetto, e lo ferma se supera il tempo massimo.

    Il recinto chiude la rete e le tue cose; se manca alza recinto.RecintoMancante e il passo non parte.
    Il passo riceve sempre l'ambiente minimo di ambiente_pulito, con come HOME la casa finta del recinto: vuota,
    solo di questo passo, l'unica che il recinto lascia usare (K56). Da `env` passano solo le voci ammesse da
    ambiente_pulito, anche se chi chiama ne dà altre (K99): una chiave non arriva mai alle prove.
    """
    cartella = Path(cwd or ".").resolve()  # percorso intero: «cd -» o «cd -P» porterebbero in un'altra cartella
    with recinto.chiuso(argv, cartella) as chiuso:  # una provvisoria solo per questo passo, buttata alla fine (K43)
        dentro = ["/bin/sh", "-c", 'cd "$0" && exec "$@"', str(cartella), *chiuso.argv]
        ammesse = {nome: valore for nome, valore in (env or {}).items() if nome in ambiente_pulito.VOCI_AMMESSE}
        env = {**ambiente_pulito.ambiente(chiuso.casa_finta), **ammesse}
        codice = limite_tempo.esegui_con_limite(dentro, load_guard.secondi_massimi("suite"), env=env)
    return SimpleNamespace(returncode=codice, stdout="", stderr="")


def _ambiente(casa_finta: Path) -> dict:
    """Solo lo stretto necessario (K56): le voci di tools/ambiente_pulito e una casa finta vuota come HOME.

    Si sceglie cosa passa, non cosa si toglie: una chiave nuova nell'ambiente della casa (modelli, Sonar,
    GitHub) non arriva mai alle prove del progetto. L'ordine C36 (variabili per l'ambiente del progetto)
    non è ancora entrato: quando entra, le voci che servono si aggiungono qui, dette per nome."""
    return ambiente_pulito.ambiente(casa_finta)


def esegui(elenco, lancia=_lancia_con_limite, cartella: Path | None = None) -> tuple[bool, str]:
    """Lancia i passi uno dopo l'altro; si ferma al primo rosso. L'uscita delle prove resta sul terminale.

    Col lanciatore di partenza ogni passo gira nel recinto; senza recinto alza recinto.RecintoMancante.
    La casa finta (HOME) nasce vuota per questo giro e alla fine si butta, anche se un passo si rompe."""
    with tempfile.TemporaryDirectory(prefix="controlli-casa-finta-") as casa:
        for nome, argv in elenco:
            r = lancia(argv, cwd=cartella, env=_ambiente(Path(casa)), capture_output=True, text=True, check=False)
            if r.returncode != 0:
                return False, f"rosso: {nome}"
    return True, "tutto verde"


def bollino(sha: str, verde: bool, frase: str) -> dict:
    """Campi dello «stato del commit» di GitHub."""
    return {"sha": sha, "state": "success" if verde else "failure", "context": CONTESTO,
            "description": frase[:MAX_DESCRIZIONE]}


def _repo(progetto: Path, lancia) -> str | None:
    r = lancia(["git", "-C", str(progetto), "remote", "get-url", "origin"], capture_output=True, text=True, check=False)
    trovato = _REPO.search((r.stdout or "").strip()) if r.returncode == 0 else None
    return trovato[1] if trovato else None


def main(argv: list[str] | None = None, lancia=None, guardia=load_guard.slot) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    senza = "--senza-bollino" in argv
    args = [a for a in argv if a != "--senza-bollino"]
    if not args:
        print("Uso: python -m tools.controlli_qui <cartella-del-progetto> [--senza-bollino]")
        return 2
    progetto = Path(args[0])
    git = lancia or subprocess.run
    if not progetto.is_dir():
        print(f"La cartella «{progetto}» non esiste.")
        return 2
    radice = git(["git", "-C", str(progetto), "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False).stdout.strip()
    if not senza and (not radice or Path(radice).resolve() != progetto.resolve()):
        print("Questa cartella non è la radice di un progetto git: niente bollino, per non scriverlo sul progetto sbagliato.")
        return 2
    sporco = git(["git", "-C", str(progetto), "status", "--porcelain"], capture_output=True, text=True, check=False).stdout.strip()
    if sporco and not senza:
        print("Ci sono modifiche non salvate nel commit: niente bollino, perché le prove non sarebbero quelle del commit.")
        return 2
    sha = git(["git", "-C", str(progetto), "rev-parse", "HEAD"], capture_output=True, text=True, check=False).stdout.strip()
    repo = _repo(progetto, git)
    if repo and repo.lower() == REPO_COPIA:
        print("Questo è il progetto pubblico di copia: qui non lavoro.")
        return 2
    if not senza and (not repo or not sha):
        print("Non trovo il progetto su GitHub o il commit: niente bollino, e non faccio partire le prove per niente.")
        return 2
    try:
        with guardia("suite", say=print, label="controlli del progetto"):
            verde, frase = esegui(passi(progetto), lancia or _lancia_con_limite, progetto)
    except recinto.RecintoMancante as motivo:  # anche LavoroNonAmmesso; uscendo dal with il posto «suite» si libera
        print(f"Mi fermo: {FRASE_NIENTE_RECINTO}. Motivo: {motivo}")
        return 2
    print(frase)
    if senza:
        return 0 if verde else 1
    b = bollino(sha, verde, frase)
    r = git(["gh", "api", "-X", "POST", f"repos/{repo}/statuses/{sha}", "-f", f"state={b['state']}",
             "-f", f"context={b['context']}", "-f", f"description={b['description']}"],
            capture_output=True, text=True, check=False)
    if r.returncode != 0:
        ultima = ((r.stderr or r.stdout or "").strip().splitlines() or ["nessun messaggio"])[-1]
        print(f"Il bollino non è stato scritto: {ultima}")
        return 2
    return 0 if verde else 1


if __name__ == "__main__":
    sys.exit(main())
