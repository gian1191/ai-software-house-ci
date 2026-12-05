import subprocess


def messaggi_da(base, cwd=None):
    r = subprocess.run(
        ['git', 'log', '--format=%B%x00', f'{base}..HEAD'],
        cwd=cwd, capture_output=True, text=True,
    )
    if r.returncode != 0:
        return []
    return [m.strip() for m in r.stdout.split('\x00') if m.strip()]
