"""
Modulo per l'analisi di applicazioni JavaScript tramite rea-agents.

Fornisce due funzioni principali:
- percorso_da_analizzare: estrae un percorso assoluto esistente da un task se contiene parole chiave di copia
- analizza_app: esegue l'analisi rea-agents su un percorso e restituisce evidence e riassunto
"""
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Optional, Dict, Any, Callable, List

# Parole chiave che indicano un'intenzione di copia/clonazione (case-insensitive)
PAROLE_COPIA = {
    'copia', 'copiare', 'clona', 'clonare', 'riproduci', 'riprodurre',
    'reverse', 'ricostruisci', 'ricostruire'
}

# File di testo o di codice: non sono app da analizzare
ESTENSIONI_NON_APP = {
    '.txt', '.md', '.py', '.js', '.json', '.html', '.css', '.sh', '.csv', '.log'
}

# Regex per trovare percorsi assoluti nel testo
REGEX_PERCORSO = re.compile(r'(/[^\s"\'`]+)')


def percorso_da_analizzare(task: str) -> Optional[str]:
    """
    Restituisce un percorso assoluto esistente trovato nel testo del task,
    SOLO se il task contiene una parola di copia (case-insensitive).

    Args:
        task: Testo del task da analizzare.

    Returns:
        Percorso assoluto esistente (str) oppure None.
    """
    if not task:
        return None

    task_lower = task.lower()

    # Verifica presenza di almeno una parola di copia
    ha_parola_copia = any(parola in task_lower for parola in PAROLE_COPIA)
    if not ha_parola_copia:
        return None

    # Trova tutti i candidati percorsi assoluti
    matches = REGEX_PERCORSO.findall(task)
    for match in matches:
        # Rimuovi punteggiatura finale: . , ; : )
        percorso_pulito = match.rstrip('.,;:)')
        if os.path.exists(percorso_pulito) and os.path.isabs(percorso_pulito):
            return percorso_pulito

    return None


STRUMENTI_DIRS = [Path(__file__).resolve().parent.parent / 'riferimenti' / 'strumenti',
                  Path.home() / 'Ai-Software-House' / 'riferimenti' / 'strumenti']
JAVA_HOME = '/opt/homebrew/opt/openjdk@25/libexec/openjdk.jdk/Contents/Home'


def _ambiente() -> Dict[str, str]:
    """Ambiente minimo per REA: Node dedicato e Ghidra 12.1.x se presenti in riferimenti/strumenti."""
    path = [os.environ.get('PATH', '')]
    env = {'HOME': os.environ.get('HOME', '')}
    for nodo in sorted(p for d in STRUMENTI_DIRS for p in d.glob('node-v*-darwin-*/bin')):
        path.insert(0, str(nodo))
    for ghidra in sorted(p for d in STRUMENTI_DIRS for p in d.glob('ghidra_12.1.*_PUBLIC')):
        env['GHIDRA_INSTALL_DIR'] = str(ghidra)
    if Path(JAVA_HOME).exists():
        env['JAVA_HOME'] = JAVA_HOME
        path.insert(0, JAVA_HOME + '/bin')
    env['PATH'] = os.pathsep.join(path)
    return env


def analizza_app(
    percorso: str,
    uscita: str,
    versione: str = '6.8.0',
    runner: Optional[Callable[[List[str], Dict[str, Any]], subprocess.CompletedProcess]] = None,
    timeout: int = 900
) -> Dict[str, Any]:
    """
    Analizza un'applicazione JavaScript o un eseguibile nativo (con Ghidra) usando rea-agents.

    Args:
        percorso: Percorso assoluto dell'applicazione da analizzare.
        uscita: Cartella dove scrivere i file di output (evidence.json, view.json).
        versione: Versione di rea-agents da usare (default '6.8.0').
        runner: Funzione per eseguire il comando (default subprocess.run).
                Deve accettare (args, kwargs) e restituire CompletedProcess.
        timeout: Timeout in secondi per ogni comando (default 900).

    Returns:
        Dizionario con chiavi:
        - ok: bool
        - evidence: str (percorso evidence.json) se ok=True
        - riassunto: str (primi 6000 char di stdout) se ok=True
        - errore: str (messaggio italiano) se ok=False
    """
    # Validazione percorso
    if not os.path.isabs(percorso) or not os.path.exists(percorso):
        return {'ok': False, 'errore': 'percorso non valido'}

    uscita_path = Path(uscita)
    uscita_path.mkdir(parents=True, exist_ok=True)

    evidence_path = uscita_path / 'evidence.json'
    view_path = uscita_path / 'view.json'

    # Runner di default
    if runner is None:
        def default_runner(args: List[str], kwargs: Dict[str, Any]) -> subprocess.CompletedProcess:
            return subprocess.run(args, **kwargs)
        runner = default_runner

    # Ambiente minimo
    env = _ambiente()

    # Primo comando: analizza file nativo o app JavaScript
    if os.path.isfile(percorso) and not percorso.endswith('.asar'):
        cmd_analyze = ['npx', '-y', f'rea-agents@{versione}', 'analyze', percorso, '--provider', 'ghidra', '--json']
    else:
        cmd_analyze = ['npx', '-y', f'rea-agents@{versione}', 'analyze-javascript-application', percorso, '--json']

    try:
        with open(evidence_path, 'w', encoding='utf-8') as f_out:
            result = runner(cmd_analyze, {
                'cwd': str(uscita_path),
                'stdout': f_out,
                'stderr': subprocess.PIPE,
                'env': env,
                'timeout': timeout,
                'shell': False,
                'text': True
            })
    except subprocess.TimeoutExpired as e:
        stderr = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or '')
        errore = f'Timeout scaduto dopo {timeout} secondi: {stderr[-300:]}'
        return {'ok': False, 'errore': errore}
    except Exception as e:
        return {'ok': False, 'errore': f'Errore esecuzione: {e}'}

    # Controlla exit code
    if result.returncode != 0:
        stderr = result.stderr or ''
        errore = f'Comando fallito (exit {result.returncode}): {stderr[-300:]}'
        return {'ok': False, 'errore': errore}

    # Scrive view.json
    view_data = {
        'source': {
            'kind': 'evidence-file',
            'path': str(evidence_path.resolve())
        },
        'view': {
            'kind': 'summary'
        }
    }
    with open(view_path, 'w', encoding='utf-8') as f:
        json.dump(view_data, f, ensure_ascii=False)

    # Secondo comando: inspect-analysis-view
    cmd_inspect = [
        'npx', '-y', f'rea-agents@{versione}',
        'inspect-analysis-view', str(view_path)
    ]

    try:
        result_inspect = runner(cmd_inspect, {
            'cwd': str(uscita_path),
            'stdout': subprocess.PIPE,
            'stderr': subprocess.PIPE,
            'env': env,
            'timeout': timeout,
            'shell': False,
            'text': True
        })
    except subprocess.TimeoutExpired as e:
        stderr = e.stderr.decode() if isinstance(e.stderr, bytes) else (e.stderr or '')
        errore = f'Timeout inspect scaduto dopo {timeout} secondi: {stderr[-300:]}'
        return {'ok': False, 'errore': errore}
    except Exception as e:
        return {'ok': False, 'errore': f'Errore inspect: {e}'}

    if result_inspect.returncode != 0:
        stderr = result_inspect.stderr or ''
        errore = f'Inspect fallito (exit {result_inspect.returncode}): {stderr[-300:]}'
        return {'ok': False, 'errore': errore}

    stdout = result_inspect.stdout or ''
    riassunto = stdout[:6000]

    return {
        'ok': True,
        'evidence': str(evidence_path.resolve()),
        'riassunto': riassunto
    }
