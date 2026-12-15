"""
Modulo per l'analisi di applicazioni JavaScript tramite rea-agents.

Fornisce due funzioni principali:
- percorso_da_analizzare: estrae un percorso assoluto esistente da un task se contiene parole chiave di copia
- analizza_app: esegue l'analisi rea-agents su un percorso e restituisce evidence e riassunto
"""
import contextlib
import json
import os
import re
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path
from typing import Optional, Dict, Any, Callable, List

from tools import ambiente_pulito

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


# K65: le chiavi che rea-agents chiede per funzionare passano per nome, solo queste. Per la versione 6.8.0
# nessuna: il pacchetto legge solo voci sue (REA_*, GHIDRA_INSTALL_DIR, JAVA_HOME), nessuna chiave dei modelli.
CHIAVI_PER_REA: tuple = ()


def _ambiente() -> Dict[str, str]:
    """Strumenti per REA: Node dedicato e Ghidra 12.1.x se presenti in riferimenti/strumenti."""
    path = [os.environ.get('PATH', '')]
    env: Dict[str, str] = {}
    for nodo in sorted(p for d in STRUMENTI_DIRS for p in d.glob('node-v*-darwin-*/bin')):
        path.insert(0, str(nodo))
    for ghidra in sorted(p for d in STRUMENTI_DIRS for p in d.glob('ghidra_12.1.*_PUBLIC')):
        env['GHIDRA_INSTALL_DIR'] = str(ghidra)
    if Path(JAVA_HOME).exists():
        env['JAVA_HOME'] = JAVA_HOME
        path.insert(0, JAVA_HOME + '/bin')
    env['PATH'] = os.pathsep.join(path)
    return env


def _casa_finta(uscita_path: Path) -> Path:
    """K65: la casa finta, nuova e vuota a ogni analisi, dentro la cartella di uscita.

    Quello che c'era prima si toglie: la cartella vera con tutto dentro, qualunque altra cosa (file,
    collegamento senza seguirlo, K79: anche fifo o socket) con unlink."""
    casa = uscita_path / 'casa-finta'
    if casa.is_dir() and not casa.is_symlink():
        shutil.rmtree(casa)
    elif casa.is_symlink() or casa.exists():
        casa.unlink()
    casa.mkdir(mode=0o700)
    return casa


def _ambiente_lancio(casa: Path) -> Dict[str, str]:
    """K65: solo lo stretto necessario (ambiente_pulito, strumenti, chiavi dell'elenco); niente HOME vera."""
    env = {nome: os.environ[nome] for nome in CHIAVI_PER_REA if nome in os.environ}
    env.update(ambiente_pulito.ambiente(casa))
    env.update(_ambiente())
    return env


def _ferma_gruppo(processo: subprocess.Popen) -> None:
    """K79: ferma tutto il gruppo del programma, figli compresi; se il gruppo è già finito, niente."""
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(processo.pid, signal.SIGKILL)


def _lancia_in_gruppo(args: List[str], kwargs: Dict[str, Any]) -> subprocess.CompletedProcess:
    """K79: come subprocess.run, ma il programma parte in un gruppo di processi suo.

    Allo scadere del tempo (o a un'interruzione) si ferma tutto il gruppo, non solo il comando lanciato:
    un figlio di npx non resta acceso. Poi si rilancia TimeoutExpired come prima."""
    kwargs = dict(kwargs)
    timeout = kwargs.pop('timeout', None)
    with subprocess.Popen(args, start_new_session=True, **kwargs) as processo:
        try:
            stdout, stderr = processo.communicate(timeout=timeout)
        except BaseException:
            _ferma_gruppo(processo)
            processo.wait()
            raise
    return subprocess.CompletedProcess(args, processo.returncode, stdout, stderr)


def _lancia(runner, cmd: List[str], stdout, env: Dict[str, str], timeout: int):
    """K65: un lancio di npx con una cartella provvisoria nuova, solo sua, tolta alla fine in ogni caso.

    È anche la cartella corrente: npx non trova pacchetti o impostazioni lasciati da altri."""
    provvisoria = tempfile.mkdtemp(prefix='rea-provvisoria-')
    try:
        return runner(cmd, {
            'cwd': provvisoria,
            'stdout': stdout,
            'stderr': subprocess.PIPE,
            'env': {**env, 'TMPDIR': provvisoria, 'TMP': provvisoria, 'TEMP': provvisoria},
            'timeout': timeout,
            'shell': False,
            'text': True
        })
    finally:
        shutil.rmtree(provvisoria, ignore_errors=True)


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

    # K79: assoluta, perché i comandi partono da un'altra cartella (la provvisoria)
    uscita_path = Path(uscita).resolve()
    uscita_path.mkdir(parents=True, exist_ok=True)

    evidence_path = uscita_path / 'evidence.json'
    view_path = uscita_path / 'view.json'

    # Runner di default (K79: in un gruppo suo, fermato tutto allo scadere del tempo)
    if runner is None:
        runner = _lancia_in_gruppo

    # Ambiente minimo, con una casa finta vuota (K65)
    try:
        casa = _casa_finta(uscita_path)
    except OSError as e:
        return {'ok': False, 'errore': f'Non riesco a preparare la cartella casa-finta in {uscita_path}: {e}'}
    env = _ambiente_lancio(casa)

    # Primo comando: analizza file nativo o app JavaScript
    if os.path.isfile(percorso) and not percorso.endswith('.asar'):
        cmd_analyze = ['npx', '-y', f'rea-agents@{versione}', 'analyze', percorso, '--provider', 'ghidra', '--json']
    else:
        cmd_analyze = ['npx', '-y', f'rea-agents@{versione}', 'analyze-javascript-application', percorso, '--json']

    try:
        with open(evidence_path, 'w', encoding='utf-8') as f_out:
            result = _lancia(runner, cmd_analyze, f_out, env, timeout)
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
        result_inspect = _lancia(runner, cmd_inspect, subprocess.PIPE, env, timeout)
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
