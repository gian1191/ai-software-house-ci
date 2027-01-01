import logging
import os
import shlex
import subprocess
from pathlib import Path
from typing import Dict, Any

from tools import ambiente_pulito, recinto

_logger = logging.getLogger(__name__)

def run_allowed(worktree: Path, command: str, timeout: int = 30, tail: int = 3000) -> Dict[str, Any]:
    """
    Execute a read-only developer command under strict controls.

    Returns
    -------
    Dict[str, Any]
        {'ok': bool, 'output': str}  – on failure ok is False and output contains an Italian error message.
    """
    # Regola 1: blocca caratteri / sequenze dannosi
    forbidden = {';', '|', '&', '>', '<', '$', '`', '\n', '\r'}
    if any(ch in command for ch in forbidden):
        _logger.warning("Comando rifiutato: contiene caratteri non consentiti: %s", command)
        return {'ok': False, 'output': 'Comando rifiutato: contiene caratteri non consentiti'}

    # Regola 2: split e esecuzione con chiacchiere
    try:
        args = shlex.split(command)
    except ValueError as e:
        _logger.warning("Comando rifiutato: errore di split shlex: %s", e)
        return {'ok': False, 'output': f'Comando rifiutato: sintassi non valida'}

    if not args:
        _logger.warning("Comando rifiutato: comando vuoto")
        return {'ok': False, 'output': 'Comando rifiutato: comando vuoto'}

    # Regola 3: whitelist comandi
    cmd = args[0]
    allowed_cmds = {'ls', 'grep', 'git', 'python'}
    if cmd not in allowed_cmds:
        _logger.warning("Comando rifiutato: '%s' non consentito", cmd)
        return {'ok': False, 'output': f'Comando rifiutato: {cmd} non consentito'}

    if cmd == 'git':
        # git solo con sotto-comandi diff, status, log
        if len(args) < 2 or args[1] not in {'diff', 'status', 'log'}:
            _logger.warning("Comando git rifiutato: sotto-comando non consentito %s", args[1] if len(args) > 1 else 'mancante')
            return {'ok': False, 'output': 'Comando git rifiutato: sotto-comando non consentito'}
    elif cmd == 'python':
        # python solo come: python -m unittest <modulo>
        if len(args) != 4 or args[1] != '-m' or args[2] != 'unittest' or not args[3].startswith('tests.'):
            _logger.warning("Comando python rifiutato: forma non consentita")
            return {'ok': False, 'output': 'Comando python rifiutato: forma non consentita'}

    # Regola 4: argomenti che sembrano percorsi (non iniziano con '-')
    # Per grep, il primo argomento non '-' è il testo di ricerca, non un percorso
    def is_path_arg(idx: int) -> bool:
        if idx >= len(args):
            return False
        arg = args[idx]
        return not arg.startswith('-')

    start = 1
    if cmd == 'grep' and not is_path_arg(start):
        # grep's first arg is search text, skip it for path checks
        start += 1

    for i in range(1, len(args)):
        arg = args[i]
        # Le opzioni possono scrivere o leggere fuori dal progetto (git diff --output=..., grep --file=...)
        if arg.startswith('-') and (arg.startswith(('--output', '--ext-diff', '--textconv', '--no-index', '-f', '--file'))
                                    or '/' in arg or '..' in arg):
            _logger.warning("Comando rifiutato: opzione non consentita %s", arg)
            return {'ok': False, 'output': f'Comando rifiutato: opzione non consentita {arg}'}
    for i in range(start, len(args)):
        arg = args[i]
        if not arg.startswith('-'):
            # Rifiuta percorsi assoluti o con '..'
            if os.path.isabs(arg) or '..' in arg:
                _logger.warning("Comando rifiutato: percorso non sicuro %s", arg)
                return {'ok': False, 'output': f'Comando rifiutato: percorso non sicuro {arg}'}
            # Assicurati che il percorso risolto resti dentro worktree
            resolved = (worktree / arg).resolve()
            try:
                resolved.relative_to(worktree.resolve())
            except ValueError:
                _logger.warning("Comando rifiutato: percorso fuori dal worktree %s", arg)
                return {'ok': False, 'output': f'Comando rifiutato: percorso fuori dal worktree {arg}'}

    # Regola 7: il comando gira nel recinto, niente rete e niente chiavi (K03), con una cartella
    # provvisoria solo sua, l'unica scrivibile fuori dal lavoro, buttata alla fine (K43).
    # Regola 5: ambiente ridotto. Regola 2 (continua): esecuzione.
    try:
        with recinto.chiuso(args, worktree) as dentro:
            env = {
                'PATH': os.environ.get('PATH', ''),
                'HOME': str(worktree),
                'TMPDIR': str(dentro.provvisoria),
                'CI': '1'
            }
            result = subprocess.run(
                dentro.argv,
                cwd=str(worktree),
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout,
                shell=False
            )
    except recinto.RecintoMancante as e:
        _logger.warning("Comando non eseguito: %s", e)
        return {'ok': False, 'output': f'Comando rifiutato: {e}'}
    except subprocess.TimeoutExpired:
        _logger.warning("Comando scaduto: %s", command)
        return {'ok': False, 'output': 'Comando rifiutato: timeout scaduto'}
    except Exception as e:
        _logger.warning("Errore di esecuzione: %s", e)
        return {'ok': False, 'output': f'Comando rifiutato: errore di esecuzione: {e}'}

    # Regola 6: limita output agli ultimi tail caratteri
    full_output = ambiente_pulito.copri(result.stdout + result.stderr)  # S33: prima si copre, poi si taglia
    if len(full_output) > tail:
        full_output = full_output[-tail:]

    return {'ok': True, 'output': full_output}
