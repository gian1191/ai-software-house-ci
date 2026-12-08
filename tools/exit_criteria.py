"""Modulo per l'esecuzione dei criteri di uscita (exit criteria).

Fornisce la funzione `run_exit_criteria` che esegue una lista di comandi shell
in ordine nella cartella di lavoro specificata e restituisce un feedback dettagliato
in italiano per ogni comando fallito.
"""

import subprocess
import tempfile
from pathlib import Path
from typing import List, Tuple

from tools import recinto
from tools.ambiente_pulito import ambiente


def run_exit_criteria(
    worktree: str,
    commands: List[str],
    timeout: int = 300
) -> Tuple[bool, str]:
    """Esegue i comandi shell in ordine nella cartella worktree.

    Args:
        worktree: Percorso della cartella di lavoro (cwd) dove eseguire i comandi.
        commands: Lista di comandi shell da eseguire in sequenza.
        timeout: Timeout in secondi per ogni singolo comando (default 300).

    Returns:
        Tupla (ok, feedback):
        - ok: True se tutti i comandi escono con codice 0 (anche lista vuota).
        - feedback: Stringa in italiano con dettagli per ogni comando fallito.
          Include comando, exit code e ultime 40 righe di output combinato.
          Stringa vuota se tutti i comandi riescono.
    """
    if not commands:
        return True, ""

    worktree_path = Path(worktree)
    if not worktree_path.exists():
        return False, f"Cartella worktree inesistente: {worktree}"

    failed_parts = []

    for cmd in commands:
        try:
            # Il codice dei modelli gira nel recinto: niente rete, niente chiavi (K03).
            argv = recinto.comando(cmd, worktree_path)
        except recinto.RecintoMancante as errore:
            return False, f"Comando non eseguito: {cmd}\n{errore}"
        try:
            # Solo lo stretto necessario: niente chiavi segrete, HOME finta e vuota.
            with tempfile.TemporaryDirectory(prefix="casa-finta-") as casa_finta:
                result = subprocess.run(
                    argv,
                    cwd=worktree,
                    capture_output=True,
                    text=True,
                    timeout=timeout,
                    env=ambiente(Path(casa_finta)),
                )
            exit_code = result.returncode
            output = (result.stdout or "") + (result.stderr or "")
        except subprocess.TimeoutExpired as e:
            exit_code = -1
            output = f"timeout scaduto dopo {timeout} secondi"
            if e.stdout:
                output += "\n" + e.stdout.decode() if isinstance(e.stdout, bytes) else e.stdout
            if e.stderr:
                output += "\n" + e.stderr.decode() if isinstance(e.stderr, bytes) else e.stderr
        except Exception as e:
            exit_code = -1
            output = f"errore nell'esecuzione: {e}"

        if exit_code != 0:
            lines = output.splitlines()
            last_40 = "\n".join(lines[-40:]) if lines else "(nessun output)"
            failed_parts.append(
                f"Comando fallito: {cmd}\n"
                f"Exit code: {exit_code}{' (timeout)' if exit_code == -1 else ''}\n"
                f"Ultime 40 righe output:\n"
                f"{last_40}"
            )

    if failed_parts:
        feedback = "\n---\n".join(failed_parts)
        return False, feedback

    return True, ""
