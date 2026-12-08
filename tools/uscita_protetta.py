"""L'ultimo controllo prima di ogni salvataggio: nessun file protetto passa dal retro (ordine K17).

Il lucchetto sulle richieste di modifica (check_path) guarda solo la porta davanti. Un file si può
cambiare anche in altri modi: rinominandolo, con un nome scritto in modo strano, facendolo scrivere
dalle prove mentre girano. Qui non si rincorrono le porte: si chiede a git l'elenco vero dei file
cambiati e ogni file protetto torna com'era prima del salvataggio.
"""

import subprocess
from pathlib import Path

from tools import workspace


def _git_z(cartella: Path, *argomenti: str) -> list[str]:
    """Uscita di un comando git con -z, divisa sui caratteri nulli."""
    esito = subprocess.run(["git", *argomenti], cwd=cartella, capture_output=True)
    if esito.returncode != 0:
        errore = esito.stderr.decode("utf-8", "replace").strip()
        raise workspace.WorkspaceError(f"git {' '.join(argomenti[:2])}: {errore}")
    return [pezzo.decode("utf-8", "surrogateescape") for pezzo in esito.stdout.split(b"\0") if pezzo]


def cambiati(worktree: Path) -> list[str]:
    """Tutti i file cambiati, cancellati o nuovi nel worktree, come li vede git."""
    righe = _git_z(worktree, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all")
    return [riga[3:] for riga in righe if len(riga) > 3]


def protetti_toccati(percorsi: list[str], protected: list[str]) -> list[str]:
    """I percorsi che toccano un file protetto, anche scritti con maiuscole diverse."""
    return [p for p in percorsi
            if workspace.check_path(p, protected) or workspace.check_path(p.lower(), protected)]


def _noto_a_git(worktree: Path, percorso: str) -> bool:
    return subprocess.run(["git", "cat-file", "-e", f"HEAD:{percorso}"], cwd=worktree,
                          capture_output=True).returncode == 0


def rimetti(worktree: Path, percorsi: list[str]) -> list[str]:
    """Riporta ogni file alla versione salvata (o lo toglie, se è nuovo). Una frase per file."""
    frasi = []
    for percorso in percorsi:
        if _noto_a_git(worktree, percorso):
            workspace.git(worktree, "checkout", "HEAD", "--", percorso)
        else:
            workspace.git(worktree, "rm", "--cached", "--quiet", "--force", "--ignore-unmatch", "--", percorso)
            pieno = worktree / percorso
            if pieno.is_symlink() or pieno.is_file():
                pieno.unlink()
        frasi.append(f"file protetto rimesso com'era: {percorso}")
    return frasi


def protetti_nel_ramo(worktree: Path, base: str, protected: list[str]) -> list[str]:
    """I file protetti cambiati tra la base e il ramo, anche da salvataggi fatti di nascosto."""
    nomi = _git_z(worktree, "diff", "--name-only", "-z", "--no-renames", base, "HEAD")
    return protetti_toccati(nomi, protected)
