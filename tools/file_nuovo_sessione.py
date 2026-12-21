import subprocess
from pathlib import Path


def creato_dalla_sessione(worktree, percorso: str, base: str | None = None) -> bool:
    """
    Restituisce True se 'percorso' NON esiste in 'base' (quindi è stato creato in questa sessione).
    - 'base' è la base vera della sessione (base_sha dello stato): mai un ramo fisso come origin/main,
      che non ha i file nati in sviluppo (B99).
    - Senza una base nota -> False: non si sa da dove parte la sessione, meglio non riscrivere.
    - Esegue: git ls-tree -r --name-only <base> -- <percorso>
    - Se il comando fallisce (returncode != 0, es. base inesistente) -> False (meglio non riscrivere).
    - Se stdout è vuoto (file assente dalla base) -> True.
    - Altrimenti -> False.
    """
    if not base:
        return False
    result = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", base, "--", percorso],
        capture_output=True,
        text=True,
        cwd=str(worktree)
    )
    if result.returncode != 0:
        return False
    return result.stdout.strip() == ""
