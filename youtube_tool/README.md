# YouTube Tool

Strumento interno per navigare YouTube, estrarre trascrizioni e descrivere video usando modelli AI gratuiti.

## Installazione

```bash
# Dipendenze base (già in requirements.txt)
pip install yt-dlp youtube-transcript-api

# Opzionale: per trascrizione audio locale (richiede Apple Silicon + mlx)
pip install mlx-whisper

# Per la CLI (opzionale, usa argparse di stdlib)
# Nessuna dipendenza extra richiesta
```

Configura `FREELLMAPI_API_KEY` nel file `.env` per usare le funzioni AI (describe_video).

## Utilizzo come libreria

```python
from youtube_tool import search, video_info, get_transcript, describe_video

# Ricerca video
video = search("python tutorial", n=5)
print(video[0]['title'], video[0]['url'])

# Info video
info = video_info("https://www.youtube.com/watch?v=VIDEO_ID")
print(info['title'], info['description'][:200])

# Trascrizione (catena: youtube-transcript-api → yt-dlp subs → mlx-whisper)
text = get_transcript("https://www.youtube.com/watch?v=VIDEO_ID", lingue=['it', 'en'])
print(text[:500])

# Descrizione video con AI (fotogrammi + trascrizione, funziona anche senza Gemini)
response = describe_video("https://www.youtube.com/watch?v=VIDEO_ID", "Riassumi i punti principali")
print(response)
```

## CLI

```bash
# Ricerca
python -m youtube_tool search "python asyncio" --max 5

# Info video
python -m youtube_tool info https://www.youtube.com/watch?v=VIDEO_ID

# Trascrizione
python -m youtube_tool transcript https://www.youtube.com/watch?v=VIDEO_ID --lang it en

# Descrizione con AI
python -m youtube_tool describe https://www.youtube.com/watch?v=VIDEO_ID "Di cosa parla il video?"
```

## Catena di fallback per trascrizione

1. **youtube-transcript-api** - Velocissimo, usa API interna YouTube
2. **yt-dlp sottotitoli** - Scarica sottotitoli (manuali o automatici) disponibili
3. **mlx-whisper** (opzionale) - Scarica solo audio, trascrivi localmente su Apple Silicon

## Catena di fallback per descrizione video

Non dipende da Gemini: funziona sempre, anche quando la quota di Google è finita.

1. **Fotogrammi + testo** - Miniatura e fotogrammi di anteprima di YouTube (hq1, hq2, hq3) più titolo,
   descrizione e trascrizione, alla catena di visione (Qwen 2.5 VL, Mistral Small, Nemotron Omni...)
2. **Link diretto a Gemini** - Facoltativo, solo ai modelli Gemini e senza attese se non rispondono
3. **Solo testo** - Un modello di testo risponde con titolo, descrizione e trascrizione

Una risposta del tipo "non posso vedere video" non vale e si passa al tentativo successivo.

## Ricerche chieste a parole

Non serve la riga di comando: chiedi alla Software House, per esempio
`start_house.py --task "Guardati gli ultimi 10 video del canale @X e dimmi cosa possiamo applicare"`.
Il Ricercatore (tools/research.py) usa questo pacchetto e scrive il rapporto con le fonti.

## Requisiti

- Python 3.10+
- yt-dlp
- youtube-transcript-api
- mlx-whisper (opzionale, solo Apple Silicon)
- FreeLLMAPI in esecuzione su localhost:3001 per funzioni AI

## Architettura

```
youtube_tool/
├── navigate.py      # Ricerca, info, canali, playlist (yt-dlp)
├── transcript.py    # Trascrizioni (3 livelli fallback)
├── visual.py        # Descrizione video (fotogrammi + trascrizione, Gemini facoltativo)
├── __init__.py      # Esportazioni pubbliche
├── __main__.py      # CLI entry point
└── README.md        # Questa documentazione
```

## Test

```bash
# Tutti i test (incluso navigate esistente)
python -m unittest discover -s tests -v

# Solo test youtube_tool
python -m unittest tests.test_youtube_tool -v
```

## Note

- `mlx-whisper` funziona solo su macOS con Apple Silicon (M1/M2/M3)
- La CLI usa solo `argparse` (stdlib), nessuna dipendenza extra
- Tutti i test usano `unittest.mock` - zero chiamate di rete reali

