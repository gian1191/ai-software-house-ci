"""Generazione immagini con Pollinations (senza chiave API)."""

import io
import logging
import urllib.error
import urllib.request
import urllib.parse
import os
import re
from pathlib import Path
from typing import Callable, Optional, List, Tuple

from tools import portachiavi

log = logging.getLogger(__name__)


# Magic bytes per validazione formati immagine
JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
WEBP_MAGIC = b"RIFF"
WEBP_MAGIC2 = b"WEBP"

MAX_SIZE = 3 * 1024 * 1024  # 3 MB


ALLOWED_DIRS = {"assets", "images", "public", "static"}
ALLOWED_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


REALISM = "candid documentary photograph, natural light, fine film grain, realistic, not CGI, no text"


def _watermark_strip(height: int) -> int:
    return max(48, round(height * 0.08))


def _without_watermark(data: bytes, width: int, height: int) -> bytes:
    """Ritaglia la fascia bassa dove Pollinations scrive il suo marchio; senza Pillow resta com'è."""
    try:
        import io

        from PIL import Image
        with Image.open(io.BytesIO(data)) as image:
            # Il servizio può restituire una risoluzione diversa da quella chiesta: si taglia in proporzione.
            strip = _watermark_strip(height)
            keep = round(image.height * height / (height + strip))
            out = io.BytesIO()
            image.crop((0, 0, image.width, keep)).save(out, format=image.format or "JPEG", quality=92)
            return out.getvalue()
    except Exception:  # noqa: BLE001 - un'immagine con la scritta è meglio di nessuna immagine
        return data


def _col_biglietto(domanda: bytes, attesa: int) -> bytes:
    """La stessa domanda dove c'è il portachiavi: un biglietto per ogni tentativo, mai la chiave del .env (O51)."""
    try:
        return portachiavi.chiedi_ai_modelli("immagine", domanda, attesa).corpo
    except portachiavi.RispostaNo as no:
        from email.message import Message
        testate = Message()
        testate["Retry-After"] = no.risposta.testate.get("Retry-After", "")
        raise urllib.error.HTTPError(portachiavi.indirizzo_modelli(), no.risposta.codice, str(no), testate, None) from None


def _from_gateway(prompt: str, width: int, height: int, timeout: int) -> bytes | None:
    """Immagine da FreeLLMAPI (senza marchio, qualità migliore di Pollinations), ritagliata alle proporzioni chieste.

    Restituisce None se il servizio non è configurato o non risponde: allora si usa Pollinations.
    """
    import base64
    import json
    import os
    col_biglietto = portachiavi.c_e()
    key = "" if col_biglietto else os.getenv("FREELLMAPI_API_KEY")
    if not key and not col_biglietto:
        return None
    base = os.getenv("FREELLMAPI_BASE_URL", "http://localhost:3001/v1").rstrip("/")
    body = json.dumps({"prompt": f"{prompt}, {REALISM}", "n": 1, "size": f"{width}x{height}"}).encode()
    req = urllib.request.Request(base + "/images/generations", data=body, headers={
        "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    try:
        for attempt in range(4):  # il limite di richieste passa da solo: si aspetta invece di ripiegare subito
            try:
                if col_biglietto:
                    raw = base64.b64decode(json.loads(_col_biglietto(body, max(timeout, 180)))["data"][0]["b64_json"])
                    break
                with urllib.request.urlopen(req, timeout=max(timeout, 180)) as resp:
                    raw = base64.b64decode(json.loads(resp.read())["data"][0]["b64_json"])
                break
            except urllib.error.HTTPError as err:
                if err.code not in (429, 503) or attempt == 3:
                    raise
                import time
                wait = err.headers.get("Retry-After", "")
                time.sleep(min(int(wait) if wait.isdigit() else 20 * (attempt + 1), 90))
        from PIL import Image
        image = Image.open(io.BytesIO(raw)).convert("RGB")
        keep = round(image.width * height / width)  # proporzioni chieste: ritaglio centrato in altezza
        if keep < image.height:
            top = (image.height - keep) // 2
            image = image.crop((0, top, image.width, top + keep))
        if image.width > width:
            image = image.resize((width, round(image.height * width / image.width)))
        out = io.BytesIO()
        image.save(out, format="JPEG", quality=90)
        return out.getvalue()
    except Exception as err:  # noqa: BLE001 - qualunque problema: si ricade su Pollinations
        log.warning("immagine da FreeLLMAPI non disponibile (%s): uso Pollinations", err)
        return None


def generate(
    prompt: str,
    dest: str | Path,
    width: int = 1280,
    height: int = 720,
    timeout: int = 90,
    fetch: Optional[Callable[[str, int], bytes]] = None,
    seed: int | None = None,
) -> str:
    """
    Scarica un'immagine da Pollinations e la salva in dest.

    Args:
        prompt: Descrizione dell'immagine in inglese
        dest: Percorso file di destinazione
        width: Larghezza in pixel (default 1280)
        height: Altezza in pixel (default 720)
        timeout: Timeout in secondi (default 90)
        fetch: Funzione iniettabile per test: fetch(url, timeout) -> bytes
        seed: Seed opzionale per riproducibilità (default None)

    Returns:
        Percorso del file salvato (str)

    Raises:
        ValueError: Se la risposta è vuota, non è un'immagine valida, o supera 3 MB
    """
    dest_path = Path(dest)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    if fetch is None and (best := _from_gateway(prompt, width, height, timeout)):
        dest_path.write_bytes(best)
        return str(dest_path)

    # Costruisce URL Pollinations
    # Senza indicazioni il modello gratuito produce immagini patinate da CGI: si chiede una fotografia vera.
    encoded_prompt = urllib.parse.quote(f"{prompt}, {REALISM}")
    # Il servizio gratuito mette la sua scritta nella fascia bassa: si chiede un'immagine più alta e si ritaglia.
    params = f"width={width}&height={height + _watermark_strip(height)}&nologo=true&model=flux"
    if seed is not None:
        params += f"&seed={seed}"
    url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?{params}"

    # Usa fetch iniettato o urllib di default
    if fetch is None:
        def default_fetch(u: str, t: int) -> bytes:  # type: ignore[return]
            req = urllib.request.Request(u, headers={"User-Agent": "Ai-Software-House/1.0"})
            try:  # il Python di python.org su Mac non ha i certificati di sistema: si usano quelli di certifi
                import certifi
                import ssl
                context = ssl.create_default_context(cafile=certifi.where())
            except ImportError:
                context = None
            for attempt in range(4):
                try:
                    with urllib.request.urlopen(req, timeout=t, context=context) as resp:
                        return resp.read()
                except urllib.error.HTTPError as err:
                    # Senza chiave il servizio dà 1 immagine ogni 45 secondi per IP: si aspetta e si riprova.
                    if err.code not in (402, 502, 503, 504) or attempt == 3:
                        raise
                    import time
                    time.sleep(48 if err.code == 402 else 12)
            return b""
        fetch_fn: Callable[[str, int], bytes] = default_fetch
    else:
        fetch_fn = fetch

    data = fetch_fn(url, timeout)

    # Se fetch restituisce un oggetto response-like (con .read()), leggiamo i bytes
    if hasattr(data, "read") and callable(data.read):
        data = data.read()

    # Validazioni
    if not data:
        raise ValueError("Risposta vuota da Pollinations")

    if len(data) > MAX_SIZE:
        raise ValueError(f"Immagine troppo grande: {len(data)} byte (max {MAX_SIZE})")

    # Controlla magic bytes
    is_jpeg = data.startswith(JPEG_MAGIC)
    is_png = data.startswith(PNG_MAGIC)
    is_webp = data.startswith(WEBP_MAGIC) and WEBP_MAGIC2 in data[:16]

    if not (is_jpeg or is_png or is_webp):
        raise ValueError("Risposta non è un'immagine JPEG/PNG/WEBP valida")

    dest_path.write_bytes(_without_watermark(data, width, height))
    return str(dest_path)


SCENE_WORDS = (  # (parola italiana nel task, parole inglesi che la descrizione deve già avere, frase da aggiungere)
    (r"\balba\b|\balbeggiare\b", ("dawn", "sunrise"), "at dawn, first light of sunrise, low golden sun"),
    (r"\btramonto\b", ("sunset", "dusk"), "at sunset, warm low light"),
    (r"\bnotte\b|\bnotturn", ("night",), "at night, evening lights"),
    (r"\binverno\b|\binvernal", ("winter",), "in winter"),
)


SUBJECT_WORDS = (  # soggetto del paesaggio chiesto dal task: vale solo per la foto in cima (hero, copertina)
    (r"\bporto\b|\bporticciolo\b", ("harbor", "harbour", "port "), "a Ligurian fishing harbor with moored boats and pastel waterfront houses"),
    (r"\bspiaggia\b|\blido\b", ("beach",), "a sandy beach with the sea"),
    (r"\bmontagn[ae]\b|\bvette\b", ("mountain",), "mountains"),
    (r"\bcentro storico\b|\bcitt[àa] vecchia\b", ("old town",), "an old town street"),
)
HERO_NAMES = ("hero", "cover", "copertina", "banner", "sfondo", "header")


def is_hero_path(path: str) -> bool:
    return any(name in path.lower() for name in HERO_NAMES)


def align_with_task(description: str, task: str, path: str = "", scene: str = "") -> str:
    """La foto in cima (hero, copertina) mostra la scena del task: luogo e momento della giornata.

    `scene` è la frase inglese ricavata dal brief (qualsiasi lingua o soggetto, vedi HouseNodes.scene_for);
    senza, valgono gli elenchi di parole italiane come ripiego. Le altre foto (un piatto, un prodotto) non
    ricevono il paesaggio: un'alba aggiunta a un piatto lo metteva davanti a un tramonto.
    """
    if not is_hero_path(path):
        return description
    low = description.lower()
    if scene:
        words = {w for w in re.findall(r"[a-z]{4,}", scene.lower())}
        return description if words and len(words & set(re.findall(r"[a-z]{4,}", low))) >= max(1, len(words) // 2) \
            else f"{description}, {scene}"
    text = task.lower()
    extra = [phrase for pattern, words, phrase in (*SCENE_WORDS, *SUBJECT_WORDS)
             if re.search(pattern, text) and not any(w in low for w in words)]
    return ", ".join([description, *extra]) if extra else description


def parse_image_requests(reply: str) -> List[Tuple[str, str]]:
    """
    Estrae richieste di immagini dalla risposta del Developer.

    Cerca righe che iniziano con 'IMMAGINE:' (case-insensitive)
    Formato: IMMAGINE: percorso | descrizione in inglese

    Args:
        reply: Testo della risposta del Developer

    Returns:
        Lista di tuple (percorso, descrizione)
    """
    if not reply:
        return []

    # Pattern limitato per evitare complessità super-lineare (SonarCloud S8786)
    pattern = re.compile(
        r"^IMMAGINE:[ \t]{0,20}([^|\n]{1,300})\|[ \t]{0,20}(.{1,500})$",
        re.IGNORECASE | re.MULTILINE,
    )
    results = []

    for match in pattern.finditer(reply):
        path = match.group(1).strip()
        description = match.group(2).strip()

        # Valida lunghezza descrizione (5-400 caratteri)
        if 5 <= len(description) <= 400:
            results.append((path, description))

    return results


def fulfil_image_requests(
    worktree,
    requests: list[tuple[str, str]],
    max_images: int = 4,
    generate_fn: Callable | None = None,
) -> list[str]:
    """Crea nel worktree le immagini chieste dal Developer; mai un'eccezione verso la sessione.

    Restituisce una riga di esito per richiesta: 'creata assets/hero.jpg' o 'saltata ...: motivo'.
    """
    from pathlib import PurePosixPath

    from tools import workspace

    generate_fn = generate_fn or generate
    root = Path(worktree).resolve()
    allowed_exts = {".jpg", ".jpeg", ".png", ".webp"}
    allowed_dirs = {"assets", "images", "public", "static"}
    results = []
    for path, desc in requests[:max_images]:
        reason = workspace.check_path(path, [])
        parts = PurePosixPath(path).parts
        if reason:
            results.append(f"saltata {path}: {reason}")
        elif PurePosixPath(path).suffix.lower() not in allowed_exts:
            results.append(f"saltata {path}: estensione non consentita")
        elif len(parts) < 2 or parts[0] not in allowed_dirs:
            results.append(f"saltata {path}: percorso non consentito (usa assets/, images/, public/ o static/)")
        else:
            dest = (root / path).resolve()
            if root not in dest.parents:
                results.append(f"saltata {path}: fuori dal progetto")
            elif dest.exists():
                results.append(f"saltata {path}: file esistente")
            else:
                try:
                    generate_fn(f"{desc}, no text, no watermark", dest)
                    results.append(f"creata {path}")
                except Exception as err:  # noqa: BLE001 - la rete assente non ferma la sessione
                    results.append(f"saltata {path}: errore di generazione ({err})")
    return results


SCANNABLE = {".html", ".htm", ".css", ".jsx", ".tsx", ".vue"}
IMG_TAG_RE = re.compile(r"<img\b[^>]*>", re.I)
SRC_RE = re.compile(r"""\bsrc\s*=\s*["']([^"']+)["']""", re.I)
ALT_RE = re.compile(r"""\balt\s*=\s*["']([^"']*)["']""", re.I)
URL_RE = re.compile(r"""url\(\s*["']?([^"')\s]+)["']?\s*\)""", re.I)


def missing_image_requests(worktree, changed_files, max_images: int = 4) -> list[tuple[str, str]]:
    """Immagini citate nei file cambiati (src, url()) sotto assets/, images/, public/ o static/ ma non ancora create.

    La descrizione è l'attributo alt del tag <img> se ha almeno 5 caratteri, altrimenti il nome del file.
    """
    root = Path(worktree).resolve()
    found: dict[str, str] = {}

    def add(ref: str, alt: str = "") -> None:
        ref = ref.split("?")[0].split("#")[0].lstrip("./")
        parts = Path(ref).parts
        if ("://" in ref or ref.startswith("/") or len(parts) < 2 or parts[0] not in ALLOWED_DIRS
                or Path(ref).suffix.lower() not in ALLOWED_EXTS or (root / ref).exists() or ref in found):
            return
        stem = re.sub(r"[-_]+", " ", Path(ref).stem)
        found[ref] = alt.strip() if len(alt.strip()) >= 5 else f"{stem} photo"

    for name in changed_files:
        path = root / name
        if path.suffix.lower() not in SCANNABLE or not path.is_file():
            continue
        text = path.read_text(errors="ignore")
        for tag in IMG_TAG_RE.findall(text):
            src, alt = SRC_RE.search(tag), ALT_RE.search(tag)
            if src:
                add(src.group(1), alt.group(1) if alt else "")
        for ref in URL_RE.findall(text):
            add(ref)
    return list(found.items())[:max_images]
