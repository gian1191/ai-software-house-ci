"""Modulo per l'estrazione della trascrizione da video YouTube."""
import tempfile
import shutil
import os
import subprocess
import sys
import time
from typing import List, Optional
import yt_dlp

# 1. youtube-transcript-api (>=1.0)
from youtube_transcript_api import YouTubeTranscriptApi
from youtube_transcript_api._errors import (
    TranscriptsDisabled,
    NoTranscriptFound,
    VideoUnavailable,
)

# 2. mlx-whisper (opzionale)
try:
    import mlx_whisper
except ImportError:
    mlx_whisper = None

GB = 1024 ** 3


def _sysctl(name: str) -> Optional[int]:
    try:
        return int(subprocess.run(["sysctl", "-n", name], capture_output=True, text=True, timeout=5).stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def total_memory() -> Optional[int]:
    """RAM del Mac in byte, None dove sysctl non c'è."""
    return _sysctl("hw.memsize")


def free_memory() -> Optional[int]:
    """Memoria libera in byte secondo macOS (la stessa percentuale che mostra memory_pressure)."""
    total, level = total_memory(), _sysctl("kern.memorystatus_level")
    return total * level // 100 if total and level is not None else None


_TOTAL = total_memory() or 16 * GB
# Il modello predefinito di mlx-whisper (tiny) sbaglia nomi e parole. Turbo è il più preciso ma con
# 8 GB manda il Mac in swap: sotto i 16 GB si usa small, che sta in circa 1 GB.
WHISPER_MODEL = os.environ.get("YT_WHISPER_MODEL", "mlx-community/whisper-large-v3-turbo" if _TOTAL >= 16 * GB
                               else "mlx-community/whisper-small-mlx")
# Tetto di memoria per whisper: un quinto della RAM (1,6 GB su 8 GB, abbastanza per small). Prima di
# partire deve esserci libera, durante il lavoro mlx non la supera e, se il processo la sfora comunque,
# viene fermato. Il video si guarda allora dalle immagini: la ricerca non manda mai il Mac oltre la RAM.
WHISPER_MAX_MEMORY = int(os.environ.get("YT_WHISPER_MAX_MEMORY", _TOTAL // 5))
WHISPER_TIMEOUT = int(os.environ.get("YT_WHISPER_TIMEOUT", "900"))
WHISPER_SCRIPT = (
    "import sys, mlx.core as mx, mlx_whisper\n"
    "limit = int(sys.argv[3])\n"
    "for name in ('set_memory_limit', 'set_cache_limit'):\n"
    "    setter = getattr(mx, name, None) or getattr(mx.metal, name, None)\n"
    "    setter(limit if name == 'set_memory_limit' else limit // 8)\n"
    "r = mlx_whisper.transcribe(sys.argv[1], path_or_hf_repo=sys.argv[2], condition_on_previous_text=False)\n"
    "open(sys.argv[4], 'w').write(r.get('text', ''))\n")


def get_transcript(url: str, lingue: Optional[List[str]] = None) -> str:
    """
    Estrae la trascrizione di un video YouTube con catena di fallback.
    
    Args:
        url: URL del video YouTube.
        lingue: Lista di codici lingua in ordine di preferenza (default: ['it', 'en']).
    
    Returns:
        Testo trascritto come stringa unica.
    
    Raises:
        Exception: Se tutti i metodi falliscono.
    """
    if lingue is None:
        lingue = ['it', 'en']
    
    video_id = _extract_video_id(url)
    if not video_id:
        raise ValueError(f"Impossibile estrarre video ID da: {url}")
    
    # Metodo 1: youtube-transcript-api (nuova API >=1.0)
    try:
        api = YouTubeTranscriptApi()
        fetched = api.fetch(video_id, languages=lingue)
        # fetched.snippets è una lista di oggetti con .text, .start, .duration
        return ' '.join([snippet.text for snippet in fetched.snippets])
    except (TranscriptsDisabled, NoTranscriptFound, VideoUnavailable):
        pass  # Fallback al metodo successivo
    except Exception:
        pass  # Qualsiasi altro errore -> fallback
    
    # Metodo 2: yt-dlp sottotitoli
    try:
        return _get_transcript_yt_dlp(url, lingue)
    except Exception:
        pass  # Fallback al metodo successivo
    
    # Metodo 3: Scarica audio + mlx-whisper
    if mlx_whisper is not None:
        try:
            return _transcribe_with_whisper(url)
        except Exception:
            pass  # Fallback fallito
    
    raise RuntimeError("Tutti i metodi di trascrizione hanno fallito")


def _extract_video_id(url: str) -> Optional[str]:
    """Estrae il video ID da un URL YouTube."""
    import re
    # Pattern più specifici per domini YouTube
    patterns = [
        r'(?:youtube\.com\/watch\?v=|youtu\.be\/|youtube\.com\/embed\/|youtube\.com\/shorts\/)([0-9A-Za-z_-]{11})',
        r'youtube\.com\/v\/([0-9A-Za-z_-]{11})',
    ]
    for pattern in patterns:
        match = re.search(pattern, url)
        if match:
            return match.group(1)
    return None


def _get_transcript_yt_dlp(url: str, lingue: List[str]) -> str:
    """Estrae sottotitoli usando yt-dlp."""
    ydl_opts = {
        'quiet': True,
        'skip_download': True,
        'writesubtitles': True,
        'writeautomaticsub': True,
        'subtitleslangs': lingue,
        'subtitlesformat': 'vtt',
    }
    
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        subtitles = info.get('subtitles') or {}
        automatic_captions = info.get('automatic_captions') or {}
        
        # Prova prima i sottotitoli manuali, poi quelli automatici
        for source in [subtitles, automatic_captions]:
            for lang in lingue:
                if lang in source:
                    sub_data = source[lang]
                    # Cerca formato vtt
                    for sub in sub_data:
                        if sub.get('ext') == 'vtt' and sub.get('url'):
                            # Scarica il contenuto VTT
                            import urllib.request
                            from youtube_tool.visual import ssl_context
                            with urllib.request.urlopen(sub['url'], timeout=30, context=ssl_context()) as response:
                                vtt_content = response.read().decode('utf-8')
                            return _vtt_to_text(vtt_content)
    
    raise RuntimeError("Nessun sottotitolo disponibile nelle lingue richieste")


def _vtt_to_text(vtt_content: str) -> str:
    """Converte contenuto VTT in testo semplice."""
    lines = vtt_content.split('\n')
    text_lines = []
    for line in lines:
        line = line.strip()
        # Salta header VTT, timestamp, linee vuote
        if not line or line.startswith('WEBVTT') or '-->' in line or line.isdigit():
            continue
        # Rimuovi tag HTML se presenti
        import re
        line = re.sub(r'<[^>]+>', '', line)
        text_lines.append(line)
    return ' '.join(text_lines)


def _transcribe_with_whisper(url: str) -> str:
    """Scarica audio e trascrive con mlx-whisper, un solo lavoro pesante (whisper/ffmpeg) alla volta sul Mac."""
    from tools import load_guard

    with load_guard.slot("pesante", say=lambda text: print(text, flush=True), label="trascrizione whisper"):
        return _transcribe_with_whisper_unguarded(url)


def _transcribe_with_whisper_unguarded(url: str) -> str:
    free = free_memory()
    if free is not None and free < WHISPER_MAX_MEMORY:
        raise MemoryError(f"memoria libera {free // 2**20} MB, a whisper ne servono {WHISPER_MAX_MEMORY // 2**20}")
    temp_dir = tempfile.mkdtemp(prefix='yt_transcript_')
    try:
        audio_path = os.path.join(temp_dir, 'audio.%(ext)s')
        
        ydl_opts = {
            'quiet': True,
            'noprogress': True,
            # Senza lo script che risolve le verifiche JavaScript (con deno) YouTube dà 403 su alcuni video.
            'remote_components': ['ejs:github'],
            'format': 'bestaudio/best',
            'outtmpl': audio_path,
            'postprocessors': [{
                'key': 'FFmpegExtractAudio',
                'preferredcodec': 'm4a',
            }],
        }
        
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
        
        # Trova il file audio scaricato
        audio_files = [f for f in os.listdir(temp_dir) if f.startswith('audio.')]
        if not audio_files:
            raise RuntimeError("Download audio fallito")
        
        audio_file = os.path.join(temp_dir, audio_files[0])
        
        # Trascrivi con mlx-whisper
        return _run_whisper(audio_file)
    
    finally:
        # Pulizia cartella temporanea
        shutil.rmtree(temp_dir, ignore_errors=True)


def _resident_memory(pid: int) -> int:
    """Memoria occupata da un processo, in byte (0 se non si legge)."""
    try:
        out = subprocess.run(["ps", "-o", "rss=", "-p", str(pid)], capture_output=True, text=True, timeout=5).stdout
        return int(out.strip() or 0) * 1024
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0


def _run_whisper(audio_file: str) -> str:
    """mlx-whisper in un processo a parte, fermato se supera WHISPER_TIMEOUT o WHISPER_MAX_MEMORY.

    condition_on_previous_text=False evita i giri a vuoto in cui whisper ripete la stessa frase.
    """
    out_file = audio_file + ".txt"
    from tools import load_guard

    proc = subprocess.Popen(load_guard.niced_argv([sys.executable, "-c", WHISPER_SCRIPT, audio_file, WHISPER_MODEL,
                                                   str(WHISPER_MAX_MEMORY), out_file]),
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    deadline = time.monotonic() + WHISPER_TIMEOUT
    while proc.poll() is None:
        problem = None
        if time.monotonic() > deadline:
            problem = f"whisper oltre {WHISPER_TIMEOUT} s"
        elif _resident_memory(proc.pid) > WHISPER_MAX_MEMORY:
            problem = f"whisper oltre {WHISPER_MAX_MEMORY // 2**20} MB di memoria"
        elif (free := free_memory()) is not None and free < _TOTAL // 20:
            problem = f"memoria del Mac quasi finita ({free // 2**20} MB liberi): whisper fermato"
        if problem:
            proc.kill()
            proc.wait()
            raise MemoryError(problem) if "memoria" in problem else TimeoutError(problem)
        time.sleep(1)
    if proc.returncode != 0 or not os.path.exists(out_file):
        err = proc.stderr.read() if proc.stderr else ''
        raise RuntimeError(f"whisper non riuscito: {(err or '')[-300:]}")
    with open(out_file) as f:
        return f.read().strip()
