"""Copia in un commit tutto il contenuto di una cartella di lavoro e la stacca, senza cancellare niente.

Usa un indice temporaneo e il repository principale: funziona anche se il collegamento .git della cartella è stato
preso da un'altra sessione (l'indice di quella sessione non viene mai letto né scritto).
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from tools import workspace

PREFISSO = "ai-house/"
# non finiscono mai nel commit: restano nella cartella staccata
ESCLUSI = (".venv", ".env", ".env.*", "!.env.example", "*.pem", "*.key", "id_rsa*")
STACCATA = "worktree-staccata"
CHI = {"GIT_AUTHOR_NAME": "pulizia", "GIT_AUTHOR_EMAIL": "pulizia@casa",
       "GIT_COMMITTER_NAME": "pulizia", "GIT_COMMITTER_EMAIL": "pulizia@casa"}


def _git(cwd: Path, *args: str, voci: dict[str, str] | None = None):
    """voci: variabili in più per questo solo git (un indice provvisorio, chi firma)."""
    return workspace.lancia_git(cwd, *args, voci=voci, text=True)


def _uscita(cwd: Path, *args: str, voci: dict[str, str] | None = None) -> str:
    """L'uscita del comando git, vuota se fallisce."""
    esito = _git(cwd, *args, voci=voci)
    return esito.stdout.strip() if esito.returncode == 0 else ""


def collegamento_suo(lavoro: Path) -> bool:
    """Vero se il file .git della cartella punta a dati git che puntano di nuovo a lei."""
    try:
        testo = (lavoro / ".git").read_text(encoding="utf-8").strip()
        dati = lavoro / testo.removeprefix("gitdir: ")
        ritorno = (dati / "gitdir").read_text(encoding="utf-8").strip()
        return (dati / ritorno).resolve() == (lavoro / ".git").resolve()
    except OSError:
        return False


def _albero_cartella(cwd: Path, lavoro: Path, sha: str, saltati: list[str]) -> str:
    """L'albero con il contenuto di oggi della cartella, tranne i `saltati` che restano com'erano. Vuoto se non riesce.

    I git partono da `cwd`, il deposito principale: lì si leggono le voci da coprire, anche se il «.git» del lavoro è rotto."""
    comune = _uscita(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not comune:
        return ""
    with tempfile.TemporaryDirectory() as tmp:
        esclusi = Path(tmp) / "esclusi"
        esclusi.write_text("\n".join(ESCLUSI) + "\n", encoding="utf-8")
        indice = {"GIT_INDEX_FILE": os.path.join(tmp, "indice")}
        base = ("-c", f"core.excludesFile={esclusi}", f"--git-dir={comune}", f"--work-tree={lavoro.resolve()}")
        for comando in (("read-tree", sha), ("add", "-A", "--", ".", *(f":(exclude,literal){nome}" for nome in saltati))):
            if _git(cwd, *base, *comando, voci=indice).returncode != 0:
                return ""
        return _uscita(cwd, *base, "write-tree", voci=indice)


def fotografa(cwd: Path, lavoro: Path, sha: str) -> tuple[str, str]:
    """(commit con tutto il lavoro, '') oppure ('', perché). Se non c'è niente in più ritorna sha."""
    altro = "", "nella cartella c'è un altro repository git, che non so copiare"
    # Nei sottomoduli del progetto «git add» entrerebbe: se sono fermi al loro posto si saltano. Se uno è andato avanti, o ha
    # dentro qualcosa di non salvato, la copia lo perderebbe: ci si ferma.
    sottomoduli = [nome for nome in workspace._depositi(cwd, "ls-tree", "-r", "-z", sha) if os.path.lexists(lavoro / nome / ".git")]
    if any(_uscita(lavoro / nome, "rev-parse", "HEAD") != _uscita(cwd, "rev-parse", f"{sha}:{nome}")
           or not workspace.tutto_salvato(lavoro / nome) for nome in sottomoduli):
        return altro
    radice = _albero_cartella(cwd, lavoro, sha, sottomoduli)
    if not radice:
        return "", "non riesco a copiare le modifiche non salvate"
    diff = _uscita(cwd, "diff-tree", "-r", "--ignore-submodules=none", sha, radice)
    if any(r.split()[1] == "160000" for r in diff.splitlines() if r.startswith(":")):
        return altro
    genitori = [sha]
    testa = _uscita(lavoro, "rev-parse", "HEAD") if collegamento_suo(lavoro) else ""
    if testa and _git(cwd, "merge-base", "--is-ancestor", testa, sha).returncode != 0:
        genitori.append(testa)  # commit fatti nella cartella su un altro ramo
    if len(genitori) == 1 and radice == _uscita(cwd, "rev-parse", f"{sha}^{{tree}}"):
        return sha, ""
    argomenti = [x for g in genitori for x in ("-p", g)]
    nuovo = _uscita(cwd, "commit-tree", radice, *argomenti, "-m", "Copia di sicurezza della pulizia", voci=CHI)
    return (nuovo, "") if nuovo else ("", "non riesco a salvare le modifiche in un commit")


def stacca(cwd: Path, nome: str) -> str:
    """Porta le modifiche sul ramo della sessione e mette da parte la cartella. '' se fatto, altrimenti perché no."""
    lavoro = cwd / "runs" / nome / "worktree"
    if not lavoro.is_dir():
        return ""
    ramo = f"refs/heads/{PREFISSO}{nome}"
    sha = _uscita(cwd, "rev-parse", "--verify", "-q", ramo)
    if not sha:
        return "non trovo il suo ramo"
    messa = lavoro.with_name(STACCATA)
    if messa.exists():
        return "c'è già una cartella staccata"
    copia, errore = fotografa(cwd, lavoro, sha)
    if errore:
        return errore
    if copia != sha and _git(cwd, "update-ref", ramo, copia, sha).returncode != 0:
        return "non riesco ad aggiornare il suo ramo"
    lavoro.rename(messa)
    if (messa / ".git").is_file():
        (messa / ".git").rename(messa / ".git-staccato")
    _git(cwd, "worktree", "prune")
    return ""


def in_testa(fila: Path, gruppo: str) -> int:
    """Porta le righe del gruppo spezzato subito dopo le rilavorazioni in cima. Ritorna quante righe ha il gruppo."""
    try:
        righe = fila.read_text(encoding="utf-8").splitlines()
    except OSError:
        return 0
    mie = [r for r in righe if r.lstrip("# ").startswith(gruppo + "/")]
    if not mie:
        return 0
    resto = [r for r in righe if r not in mie]
    primo = next((i for i, r in enumerate(resto)
                  if r.strip() and not r.startswith(("#", "rilavora-"))), len(resto))
    provvisorio = fila.with_name(fila.name + ".nuovo")
    provvisorio.write_text("\n".join([*resto[:primo], *mie, *resto[primo:]]) + "\n", encoding="utf-8")
    provvisorio.replace(fila)
    return len(mie)
