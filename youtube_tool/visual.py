"""Descrizione di un video YouTube con i modelli di visione, senza dipendere da Gemini.

Strada principale: miniatura e fotogrammi di anteprima che YouTube genera da sé
(hq1, hq2, hq3, presi a un quarto, metà e tre quarti del video), più titolo,
descrizione e trascrizione, mandati alla catena di visione di model_gateway.
Se la visione non risponde, prova il link diretto ai soli modelli Gemini (gli unici
che capiscono un link YouTube); come ultimo ripiego risponde un modello di testo con
titolo, descrizione e trascrizione. Una risposta del tipo "non posso vedere video"
non vale come risposta e si passa al tentativo successivo.
"""
import base64
import re
import ssl
import urllib.request
from typing import Any, Callable, List, Optional

from model_gateway import MODEL_CHAIN, VISION_CHAIN, call_free_model
from tools.untrusted import RULE, wrap

get_transcript: Optional[Callable[[str, list[str]], str]] = None  # type: ignore[assignment]
try:
    from youtube_tool.transcript import get_transcript
except ImportError:
    pass

video_info: Optional[Callable[[str], dict[Any, Any]]] = None  # type: ignore[assignment]
try:
    from youtube_tool.navigate import video_info
except ImportError:
    pass

FRAMES = ("hqdefault", "hq1", "hq2", "hq3")  # miniatura e fotogrammi a 25%, 50%, 75% del video
TRANSCRIPT_CHARS = 8000
REFUSAL_RE = re.compile(
    r"non (posso|riesco a|sono in grado di) (vedere|visualizzare|guardare|analizzare|accedere)"
    r"|non ho accesso (al|ai) video|can(no|')t (view|watch|see|access)|unable to (view|watch|access)"
    r"|i (don't|do not) have (the ability|access)", re.I)


def _extract_video_id(url: str) -> Optional[str]:
    """Estrae il video ID da un URL YouTube."""
    match = re.search(r"(?:youtube\.com/(?:watch\?v=|embed/|shorts/|v/)|youtu\.be/)([0-9A-Za-z_-]{11})", url)
    return match.group(1) if match else None


def ssl_context() -> ssl.SSLContext:
    """Certificati di certifi: il Python di python.org su macOS non vede quelli di sistema."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _fetch_image_as_base64(image_url: str) -> Optional[str]:
    """Scarica un'immagine e la restituisce come data URL base64, None se non c'è."""
    try:
        req = urllib.request.Request(image_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10, context=ssl_context()) as response:
            data = response.read()
    except Exception:
        return None
    return "data:image/jpeg;base64," + base64.b64encode(data).decode() if data else None


def _frames(video_id: str) -> List[str]:
    """Miniatura e fotogrammi di anteprima del video, senza scaricare il video."""
    images = []
    for name in FRAMES:
        image = _fetch_image_as_base64(f"https://i.ytimg.com/vi/{video_id}/{name}.jpg")
        if image:
            images.append(image)
    return images


def _answer(response: Optional[str]) -> Optional[str]:
    """La risposta pulita, oppure None se è vuota o se il modello dice di non poter vedere."""
    text = (response or "").strip()
    return text if text and not REFUSAL_RE.search(text[:400]) else None


def _ask(messages: list, chain: List[str], **kwargs) -> Optional[str]:
    if not chain:
        return None
    try:
        return _answer(call_free_model(messages, chain=chain, **kwargs))
    except Exception:
        return None


def _material(url: str, domanda: str) -> str:
    """Testo che accompagna le immagini: domanda, poi titolo, descrizione e trascrizione dentro il recinto (G87b)."""
    parts = []
    if video_info is not None:
        try:
            info = video_info(url)
            parts += [f"Titolo: {info.get('title') or ''}", f"Descrizione: {(info.get('description') or '')[:2000]}"]
        except Exception:
            pass
    if get_transcript is not None:
        try:
            parts.append(f"Trascrizione: {(get_transcript(url, []) or '')[:TRANSCRIPT_CHARS]}")
        except Exception:
            parts.append("Trascrizione: non disponibile")
    wrapped = wrap("\n\n".join(parts), "video")
    return f"{RULE}\n\nDomanda: {domanda}\n\n{wrapped}"


def describe_video(url: str, domanda: str) -> str:
    """Risponde a una domanda su un video YouTube. Funziona anche senza Gemini.

    Raises:
        ValueError: se l'URL non è di un video YouTube.
        RuntimeError: se non risponde nessun modello, né di visione né di testo.
    """
    video_id = _extract_video_id(url)
    if not video_id:
        raise ValueError(f"Impossibile estrarre video ID da: {url}")
    material = _material(url, domanda)

    images = _frames(video_id)
    if images:
        content = [{"type": "text", "text": "Le immagini sono la miniatura e alcuni fotogrammi del video.\n\n"
                    + material}] + [{"type": "image_url", "image_url": {"url": image}} for image in images]
        if answer := _ask([{"role": "user", "content": content}], VISION_CHAIN):
            return answer

    gemini = [m for m in VISION_CHAIN if m.startswith("gemini")]
    direct = [{"role": "user", "content": [{"type": "text", "text": domanda},
                                           {"type": "video_url", "video_url": {"url": url}}]}]
    if answer := _ask(direct, gemini, retries=False):  # facoltativo: un giro solo, senza attese
        return answer

    if answer := _ask([{"role": "user", "content": material + "\n\nRispondi alla domanda usando titolo, "
                        "descrizione e trascrizione."}], MODEL_CHAIN):
        return answer
    raise RuntimeError("Impossibile descrivere il video: nessun modello ha risposto")
