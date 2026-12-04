"""Modulo per la navigazione ed estrazione info video da YouTube tramite yt-dlp."""
import yt_dlp
from typing import List, Dict, Optional


def _ydl_opts() -> dict:
    """Opzioni comuni per yt-dlp senza scaricare."""
    return {
        'quiet': True,
        'skip_download': True,
        'extract_flat': 'in_playlist',
    }


def _videos_from_result(result: Optional[dict], n: int) -> List[Dict]:
    """
    Estrae una lista di video dal risultato di yt-dlp.
    
    Args:
        result: Dizionario restituito da yt_dlp.extract_info (può essere None).
        n: Numero massimo di video da restituire.
    
    Returns:
        Lista di dizionari con campi: id, title, url, channel, duration, view_count.
    """
    entries = result.get('entries', []) if result else []
    videos = []
    for entry in entries:
        if entry:
            videos.append({
                'id': entry.get('id'),
                'title': entry.get('title'),
                'url': entry.get('url') or f"https://www.youtube.com/watch?v={entry.get('id')}",
                'channel': entry.get('channel') or entry.get('uploader'),
                'duration': entry.get('duration'),
                'view_count': entry.get('view_count'),
            })
            if len(videos) >= n:
                break
    return videos


def search(query: str, n: int = 10) -> List[Dict]:
    """
    Cerca video su YouTube.
    
    Args:
        query: Query di ricerca.
        n: Numero massimo di risultati.
    
    Returns:
        Lista di dizionari con info base: id, title, url, channel, duration, view_count.
    """
    opts = _ydl_opts()
    opts['extract_flat'] = True
    with yt_dlp.YoutubeDL(opts) as ydl:
        result = ydl.extract_info(f'ytsearch{n}:{query}', download=False)
    
    return _videos_from_result(result, n)


def channel_videos(url: str, n: int = 10) -> List[Dict]:
    """
    Estrae i video da un canale YouTube.
    
    Args:
        url: URL del canale (es. https://www.youtube.com/@channelname o /channel/UC...).
        n: Numero massimo di video.
    
    Returns:
        Lista di dizionari con info base per ogni video.
    """
    opts = _ydl_opts()
    opts['extract_flat'] = True
    opts['playlistend'] = n
    with yt_dlp.YoutubeDL(opts) as ydl:
        result = ydl.extract_info(url, download=False)
    
    return _videos_from_result(result, n)


def playlist_videos(url: str, n: int = 50) -> List[Dict]:
    """
    Estrae i video da una playlist YouTube.
    
    Args:
        url: URL della playlist.
        n: Numero massimo di video.
    
    Returns:
        Lista di dizionari con info base per ogni video.
    """
    opts = _ydl_opts()
    opts['playlistend'] = n
    with yt_dlp.YoutubeDL(opts) as ydl:
        result = ydl.extract_info(url, download=False)
    
    return _videos_from_result(result, n)


def video_info(url: str) -> Dict:
    """
    Estrae informazioni dettagliate di un singolo video.
    
    Args:
        url: URL del video YouTube.
    
    Returns:
        Dizionario con: id, title, channel, duration, upload_date, description, view_count, related_videos.
    """
    opts = _ydl_opts()
    opts['extract_flat'] = False
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    
    if not info:
        raise ValueError(f"Impossibile estrarre info per: {url}")
    
    related = []
    for rel in info.get('related_videos', []) or []:
        related.append({
            'id': rel.get('id'),
            'title': rel.get('title'),
            'url': rel.get('url') or f"https://www.youtube.com/watch?v={rel.get('id')}",
            'channel': rel.get('channel') or rel.get('uploader'),
            'duration': rel.get('duration'),
        })
    
    return {
        'id': info.get('id'),
        'title': info.get('title'),
        'channel': info.get('channel') or info.get('uploader'),
        'duration': info.get('duration'),
        'upload_date': info.get('upload_date'),
        'description': info.get('description'),
        'view_count': info.get('view_count'),
        'related_videos': related,
    }


def related(url: str) -> List[Dict]:
    """
    Estrae i video correlati di un video YouTube.
    
    Args:
        url: URL del video YouTube.
    
    Returns:
        Lista di dizionari con info base dei video correlati.
    """
    info = video_info(url)
    return info.get('related_videos', [])
