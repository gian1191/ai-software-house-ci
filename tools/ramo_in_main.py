import subprocess
from pathlib import Path
from tools.ramo_base import riferimento


def _git(cwd, *argomenti) -> tuple[int, str]:
    """Esegue un comando git e restituisce (returncode, stdout strippato)."""
    risultato = subprocess.run(
        ["git", *argomenti],
        cwd=str(cwd),
        capture_output=True,
        text=True
    )
    return risultato.returncode, risultato.stdout.strip()


def contenuto_in_main(cwd, ramo: str, base: str | None = None) -> bool:
    """Restituisce True se tutto ciò che il ramo ha cambiato è già uguale in base."""
    base = base or riferimento()
    # 1) Trova il merge-base
    rc, base_comune = _git(cwd, "merge-base", base, ramo)
    if rc != 0 or not base_comune:
        return False

    # 2) Ottieni i file cambiati tra merge-base e ramo
    rc, diff_output = _git(cwd, "diff", "--name-only", base_comune, ramo)
    if rc != 0:
        return False

    file_cambiati = [riga for riga in diff_output.splitlines() if riga.strip()]
    if not file_cambiati:
        return True  # il ramo non cambia niente

    # 3) Confronta ogni file
    for file in file_cambiati:
        rc_base, hash_base = _git(cwd, "rev-parse", f"{base}:{file}")
        rc_ramo, hash_ramo = _git(cwd, "rev-parse", f"{ramo}:{file}")

        # Se il file manca in entrambi -> uguale
        if rc_base != 0 and rc_ramo != 0:
            continue
        # Se manca solo in uno -> diverso
        if rc_base != 0 or rc_ramo != 0:
            return False
        # Se entrambi presenti -> confronta hash
        if hash_base != hash_ramo:
            return False

    return True
