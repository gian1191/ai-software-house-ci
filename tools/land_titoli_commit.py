import re
import subprocess

from tools.land_titolo_regola import non_ammessi


def titoli_dei_commit(base, cwd=None):
    if not re.fullmatch(r'[\w./-]{1,100}', base or ''):
        return []
    try:
        esito = subprocess.run(['git', 'log', f'{base}..HEAD', '--format=%s'], cwd=cwd,
                               capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    return esito.stdout.splitlines() if esito.returncode == 0 else []


def problemi(base, cwd=None):
    return [('commit', 0, 'il titolo non deve cominciare con «SPIEGAZIONE SEMPLICE:»: scrivi una frase chiara sul cambiamento (' + t[:60] + ')')
            for t in non_ammessi(titoli_dei_commit(base, cwd=cwd))]
