"""Gateway verso i modelli gratuiti di FreeLLMAPI.

FreeLLMAPI (https://freellmapi.co) è un router open source che si installa sul Mac
(app desktop o Docker) ed espone un endpoint compatibile OpenAI, di default
http://localhost:3001/v1. La chiave è la "unified key" che si copia dalla pagina Keys.

Configurazione in ~/Ai-Software-House/.env:
    FREELLMAPI_BASE_URL=http://localhost:3001/v1
    FREELLMAPI_API_KEY=freellmapi-...
Dove c'è il portachiavi (Oracle, tools/portachiavi.py) queste due righe non servono: si chiede un biglietto per ogni domanda.

Le cascate dei modelli si possono cambiare da house-config.json (sezione "models"),
senza toccare questo file: vedi configure().

Opzione a pagamento, spenta di default: i modelli "claude-*" vanno direttamente all'API
Anthropic con l'SDK ufficiale. Servono ANTHROPIC_API_KEY nel .env e models.anthropic.enabled
= true in house-config.json; senza una delle due i modelli Claude vengono tolti dalle cascate
e resta tutto gratuito. Il budget della sessione (budget_usd) li spegne quando è finito.

Seconda opzione, sempre spenta di default: i modelli "claude-code/<modello>" passano dal
Claude Code CLI installato sul Mac e collegato al proprio abbonamento (Pro o Max), con
models.claude_code.enabled = true. Non costa nulla oltre all'abbonamento, ma consuma i suoi
limiti d'uso (gli stessi dell'app) e non serve i turni con tool o immagini, che restano ai
modelli gratuiti.

Uso:
    from model_gateway import call_free_model
    testo = call_free_model(messages, project_context={"name": "Pianificatore"})

Router economico:
    from tools.router import choose_chain
    chain = choose_chain("developer", task_text, config)
    testo = call_free_model(messages, project_context={"name": "Pianificatore"}, chain=chain)
"""

import base64
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from dotenv import load_dotenv
from openai import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    DefaultHttpxClient,
    OpenAI,
    PermissionDeniedError,
    RateLimitError,
)

from tools import modelli_ammessi, portachiavi, workspace
from tools.untrusted import RULE, wrap

HOUSE_DIR = Path(os.getenv("ASH_HOME", Path(__file__).resolve().parent))
load_dotenv(HOUSE_DIR / ".env")

log = logging.getLogger("model_gateway")

try:
    from tools.risposta_spazzatura import e_spazzatura
except ImportError:  # pragma: no cover
    def e_spazzatura(risposta, messaggi):  # type: ignore[misc]
        return False

try:  # l'ufficio virtuale registra ogni chiamata; senza il pacchetto tools il gateway funziona lo stesso
    from tools import visual_office
except ImportError:  # pragma: no cover
    visual_office = None  # type: ignore[assignment]


# --- O46: le chiavi si coprono prima che un messaggio parta verso un modello ---------------------------------
# Il riconoscimento è uno solo per tutta la casa, `workspace.copri_segreti` (B96). Qui c'è quello che serve in più a un
# messaggio: guardarlo tutto, anche nei testi scritti con le barre («\\n», «\\"»), e non farlo partire se il controllo cade.
TESTO_NASCOSTO = "(testo non mostrato: il controllo delle chiavi è caduto)"
CORPO_COPERTO = "\n[chiave privata coperta]"
_FIGURA = re.compile(r"data:image/[\w.+-]+;base64,[A-Za-z0-9+/=\s]*")
_BARRA = re.compile(r"\\(u[0-9a-fA-F]{4}|[nrt\"'/\\])")
_DOPO_LA_BARRA = {"n": "\n", "r": "\n", "t": "\t"}
_INIZIO_PRIVATA = re.compile(r"-----BEGIN (?:[A-Z0-9]{1,20} ){0,3}PRIVATE KEY-----")
# Fra una riga e l'altra di una chiave privata: a capo (anche scritto «\\n»), virgolette del codice, numeri di riga.
_FRA_LE_RIGHE = r"(?:\\[nrt\\]|\d{1,6}[\t:|]|[\s\"'>|:,#-]){0,60}"
_RIGA_PRIVATA = re.compile(_FRA_LE_RIGHE + r"(?:(?:Proc-Type|DEK-Info|Version|Comment):[^\n\\]{0,200}|[A-Za-z0-9+/=]{20,})")
_ULTIMA_PRIVATA = re.compile(_FRA_LE_RIGHE + r"[A-Za-z0-9+/=]{1,19}(?=(?:\\[nrt\\]|[\s\"'>|:,#+]){0,60}-----END)")


class ControlloChiaviCaduto(RuntimeError):
    """Il controllo delle chiavi non ha potuto guardare un messaggio: il messaggio non è partito."""


def _copri_private(testo: str) -> str:
    """Toglie il corpo delle chiavi private: `copri_segreti` copre la riga d'inizio, il segreto è nelle righe dopo."""
    pezzi, arrivato = [], 0
    for inizio in _INIZIO_PRIVATA.finditer(testo):
        fine = inizio.end()
        while riga := _RIGA_PRIVATA.match(testo, fine) or _ULTIMA_PRIVATA.match(testo, fine):
            fine = riga.end()
        if fine > inizio.end():
            pezzi += [testo[arrivato:inizio.end()], CORPO_COPERTO]
            arrivato = fine
    return "".join(pezzi) + testo[arrivato:]


def _senza_barre(testo: str, posti: list[int]) -> tuple[str, list[int]]:
    """Il testo come lo leggerebbe chi lo apre («\\n» è un a capo, «\\"» una virgoletta) e, per ogni lettera, dove sta in quello vero.

    `posti` dice dove stanno nel testo vero le lettere di `testo`, più il posto della fine."""
    pezzi, nuovi, arrivato = [], [], 0
    for barra in _BARRA.finditer(testo):
        segno = barra[1]
        pezzi += [testo[arrivato:barra.start()],
                  chr(int(segno[1:], 16)) if len(segno) > 1 else _DOPO_LA_BARRA.get(segno, segno)]
        nuovi += posti[arrivato:barra.start() + 1]
        arrivato = barra.end()
    return "".join(pezzi) + testo[arrivato:], nuovi + posti[arrivato:]


def _copri_dietro_le_barre(testo: str) -> str:
    """Copre le chiavi che si riconoscono solo leggendo il testo senza barre, e lascia identico tutto il resto."""
    vista, posti = testo, list(range(len(testo) + 1)) if "\\" in testo else []
    for _ in range(4):  # un JSON dentro un altro JSON ha le barre doppie
        # In un JSON la riga finisce anche con la virgoletta che chiude il testo («…NOME=valore"}») o con la barra che ha davanti.
        for lettura in (vista, vista.replace('"', "\n").replace("\\", "\n")):
            if workspace.copri_segreti(lettura) != lettura:
                return _copri_dietro_le_barre(_copri_ai_posti(testo, lettura, posti or list(range(len(testo) + 1))))
        if "\\" not in vista:
            break
        vista, posti = _senza_barre(vista, posti)
    return testo


def _copri_ai_posti(testo: str, vista: str, posti: list[int]) -> str:
    """Nel testo vero, al posto delle chiavi della prima forma trovata nella vista, le prime 4 lettere e «…»."""
    pezzi, arrivato = [], 0
    for _, forma in workspace.SECRET_PATTERNS:
        da = 0
        for riga in vista.split("\n"):
            for inizio, fine in workspace._chiavi_vere(riga, forma):
                if vista[da + inizio:da + fine] != vista[da + inizio:da + inizio + 4] + "…":  # già coperta
                    pezzi += [testo[arrivato:posti[da + min(inizio + 4, fine)]], "…"]
                    arrivato = posti[da + fine]
            da += len(riga) + 1
        if pezzi:
            return "".join(pezzi) + testo[arrivato:]
    raise ValueError("chiave vista ma non trovata")


def _copri_testo(testo: str) -> str:
    """Il testo con le chiavi coperte. Se non ce ne sono torna identico."""
    coperto = _copri_dietro_le_barre(workspace.copri_segreti(_copri_private(testo.replace("\0", ""))))
    # Riprova: il segno «…» delle chiavi già coperte diventa un segnaposto. Le righe lunghissime sono già state guardate sopra.
    resti = workspace.find_secrets_testo(coperto.replace("…", "<"))
    if any(resto["kind"] != workspace.RIGA_TROPPO_LUNGA for resto in resti):
        raise ValueError("resta una chiave")
    return coperto


def _copri_voce(nome, valore):
    """Il valore di una voce: conta anche il nome («password»), che nel testo del valore non c'è."""
    coperto = _copri(valore)
    if isinstance(coperto, str) and len(coperto) <= 400:
        riga = f'"{nome}": "{coperto}"'
        if workspace.copri_segreti(riga) != riga:
            return coperto[:4] + "…"
    return coperto


def _copri(dato):
    """Una copia del dato (testi, elenchi, voci) con ogni chiave coperta. Ciò che non si sa leggere è un errore.

    Le figure passano intatte: una chiave fotografata in una schermata qui non si può vedere."""
    if isinstance(dato, str):
        return dato if _FIGURA.fullmatch(dato) else _copri_testo(dato)
    if isinstance(dato, dict):
        return {_copri(nome): _copri_voce(nome, valore) for nome, valore in dato.items()}
    if isinstance(dato, (list, tuple)):
        return [_copri(voce) for voce in dato]
    if dato is None or isinstance(dato, (bool, int, float)):
        return dato
    raise TypeError(f"dato di tipo {type(dato).__name__}")


def _pronto_a_partire(dato):
    """`_copri` per ciò che sta per uscire: se il controllo cade, per qualunque motivo, non parte niente e la casa lo dice."""
    try:
        return _copri(dato)
    except Exception as err:  # noqa: BLE001 - qualunque errore del controllo ferma la partenza
        # Solo il tipo dell'errore: il suo testo potrebbe avere dentro la chiave.
        frase = f"il controllo delle chiavi è caduto ({type(err).__name__}): il messaggio non è partito verso nessun modello"
    log.error("%s", frase)
    _notify_office(model="nessuno", ok=False, failures=[frase])
    raise ControlloChiaviCaduto(frase) from None


def _per_registro(testo) -> str:
    """Un testo che finisce in un registro o in un errore, con le chiavi coperte. Va chiamata prima di tagliarlo."""
    try:
        return _copri_testo(str(testo))
    except Exception:  # noqa: BLE001 - un registro non ferma il lavoro, ma non mostra ciò che non ha controllato
        return TESTO_NASCOSTO


def _pulisci_errore(err: Exception) -> None:
    """Copre le chiavi dentro un errore che esce dal gateway: chi lo riceve lo scrive nei registri."""
    err.args = tuple(_per_registro(a) if isinstance(a, str) else a for a in err.args)
    if isinstance(getattr(err, "message", None), str):
        err.message = _per_registro(err.message)  # type: ignore[attr-defined]


def _notify_office(**info) -> None:
    if visual_office is not None:
        try:
            # I messaggi arrivano già coperti; la risposta del modello e le sue chiamate no (O46).
            info.update({k: _copri(info[k]) for k in ("response", "tool_call_list") if k in info})
            visual_office.llm_call(**info)
        except Exception as err:  # noqa: BLE001 - l'ufficio non deve mai fermare una chiamata
            log.debug("ufficio non aggiornato: %s", err)

# Cascata: si passa al successivo su 429, 413, errori del server, timeout o modello non disponibile.
# Gli id sono quelli del catalogo del router locale (GET /v1/models), provati uno per uno il
# 21/10/2026. I fornitori si alternano, così finire la quota di uno non blocca gli altri:
# Google AI Studio, NVIDIA NIM, Cloudflare Workers AI, Cohere, Groq, OpenRouter (:free). Tutti gratuiti.
# Sono i valori di default: house-config.json -> models.chain / models.vision_chain li sostituisce.
MODEL_CHAIN = [
    "gemini-3.8-flash",        # Google: il migliore, ma la quota giornaliera finisce presto
    "gemini-flash",            # Google gemini-flash-latest: quota separata dalla 3.8
    "nemotron-3-ultra-550b",   # NVIDIA NIM: 1M di contesto, tool e JSON affidabili
    "nemotron-3-120b",         # Cloudflare Workers AI: 262k di contesto
    "command-a-2",             # Cohere Command A+: 131k di contesto
    "mistral-small-3.1-24b",   # Cloudflare Workers AI
    "gpt-oss-120b",            # Groq: velocissimo, ma circa 8000 token al minuto
    "qwen3.8-27b",             # Groq: riserva veloce per richieste piccole
    "nemotron-3.5-lightning",  # OpenRouter :free
    "poolside-laguna-s-2.1",   # OpenRouter :free
]
# Per gli screenshot servono modelli con visione. Provati leggendo titolo e pulsanti di una
# schermata reale; command-a-vision e aya-vision sono esclusi perché descrivevano cose inesistenti.
VISION_CHAIN = [
    "gemini-3.8-flash",                        # Google
    "gemini-flash",                            # Google, quota separata
    "mistral-small-3.1-24b",                   # Cloudflare Workers AI: legge bene testi e pulsanti
    "nemotron-3-nano-omni-30b-a3b-reasoning",  # NVIDIA NIM
    "llama-3.2-11b-vision-instruct",           # NVIDIA NIM
    "gemma-4-31b-it",                          # Google / OpenRouter
]

# Limiti di default per contenere i token; ogni chiamata può chiederne di diversi
# (il Developer ha bisogno di molto più contesto del Product Manager).
MAX_HISTORY_MESSAGES = int(os.getenv("GATEWAY_MAX_HISTORY", "6"))
MAX_CHARS_PER_MESSAGE = int(os.getenv("GATEWAY_MAX_CHARS_PER_MESSAGE", "4000"))
MAX_CONTEXT_CHARS = int(os.getenv("GATEWAY_MAX_CONTEXT_CHARS", "1500"))
MAX_OUTPUT_TOKENS = int(os.getenv("GATEWAY_MAX_OUTPUT_TOKENS", "1500"))
RATE_LIMIT_COOLDOWN = 60  # secondi in cui un modello andato in 429 viene saltato
# 429 ripetuti sono quasi sempre la quota giornaliera: la pausa cresce a ogni 429 di fila.
RATE_LIMIT_STEPS = [RATE_LIMIT_COOLDOWN, 600, 3600]
# I modelli Google condividono la chiave di AI Studio: un 429 di uno vale per tutti.
SHARED_KEY_PREFIXES = ("gemini",)
# Se tutta la cascata fallisce insieme (tutti occupati nello stesso momento), si aspetta e si
# rifà il giro invece di interrompere la sessione. Vuoto = un solo giro.
CASCADE_RETRY_DELAYS = [int(x) for x in os.getenv("GATEWAY_RETRY_DELAYS", "30,60,120").split(",") if x.strip()]
# Il primo tentativo ha un timeout più corto quando ci sono riserve. Nemotron, il più
# affidabile dei gratuiti, risponde spesso in 20-35 secondi: sotto i 60 lo si perde.
FIRST_ATTEMPT_TIMEOUT = float(os.getenv("GATEWAY_FIRST_TIMEOUT", "60"))
# Le risposte lunghe hanno bisogno di tempo: Nemotron scrive circa 60 token al secondo, quindi
# i 6000 token del Developer richiedono circa 100 secondi. Con il timeout fisso di 60 secondi
# il modello più affidabile veniva tagliato a ogni risposta lunga.
SECONDS_PER_1000_TOKENS = float(os.getenv("GATEWAY_SECONDS_PER_1000_TOKENS", "25"))


def output_timeout(max_tokens: int) -> float:
    base = float(os.getenv("GATEWAY_TIMEOUT", "60"))
    return max(base, 30 + max_tokens * SECONDS_PER_1000_TOKENS / 1000)


# I 429 restano validi anche tra un'esecuzione e l'altra (orari in secondi epoch).
COOLDOWN_FILE = HOUSE_DIR / "runs" / ".cooldown.json"
PAUSA_RUNS = HOUSE_DIR / "runs"  # dove sta PAUSA-CLAUDE.json (i test lo spostano)

_cooldown_until: dict[str, float] = {}
# Fornitore di ogni modello (dall'header x-routed-via), per mettere in pausa i modelli di un
# fornitore che FreeLLMAPI dichiara esaurito senza doverli provare uno per uno.
PROVIDERS_FILE = HOUSE_DIR / "runs" / ".model_providers.json"
PROVIDER_STATUS_EVERY = 600  # secondi tra due letture di /v1/providers
_model_provider: dict[str, str] = {}
_status_read_at = 0.0
_rate_strikes: dict[str, int] = {}  # 429 di fila per chiave (modello, o "gemini" per Google)
_client: OpenAI | None = None
_client_biglietti: OpenAI | None = None  # quello per il portachiavi: non ha nessuna chiave
# Modelli che il portachiavi ha detto di non avere in elenco: per un po' non si richiedono, perché tanti no fanno partire
# l'avviso «uso strano».
FUORI_ELENCO_PAUSA = 600
_fuori_elenco: dict[str, float] = {}

# Consumo della sessione, per capire quanto delle quote gratuite si sta usando.
USAGE_HOOK: Callable[[str], None] | None = None  # funzione chiamata ogni 10 chiamate con il riepilogo, impostata dall'orchestratore
USAGE: dict = {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0, "by_model": {}}


# Modelli Claude: API Anthropic a pagamento, usata solo se accesa da configure().
ANTHROPIC: dict = {"enabled": False, "budget_usd": 2.0, "effort": None, "timeout": 300}
# Dollari per milione di token (ingresso, uscita), listino Anthropic di ottobre 2026.
# Un modello non in elenco si conta al prezzo dell'Opus, per non sottostimare la spesa.
CLAUDE_PRICES = {
    "claude-opus-5-5": (4.0, 20.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-haiku-5-5": (0.10, 0.50),
}
_claude_client = None
_claude_warned: set[str] = set()

# Claude Code CLI con l'abbonamento: nessun costo a token, solo i limiti d'uso del piano.
CLAUDE_CODE: dict = {"enabled": False, "command": "claude", "timeout": 600, "effort": None}
CLAUDE_CODE_PREFIX = "claude-code/"
# Limite dell'abbonamento raggiunto: il CLI si salta per mezz'ora invece del minuto dei 429.
USAGE_LIMIT_COOLDOWN = 1800
# Un fornitore che rifiuta la richiesta come non valida ("provider_bad_request") la rifiuta di nuovo
# alla chiamata dopo: nei log di ottobre qwen3.5/3.6 su OVH e command-a-2 sprecavano un tentativo
# a ogni chiamata del Developer. Si saltano per qualche minuto invece di riprovarli sempre.
BAD_REQUEST_COOLDOWN = 600
# Il servizio dice che il modello non esiste più nel suo elenco (404): non tornerà da solo in poche ore.
# Base cooldown 30 min, raddoppia a ogni 404 consecutivo fino a max 6h.
MODEL_MISSING_COOLDOWN = 1800
MODEL_MISSING_MAX_COOLDOWN = 6 * 3600  # 6 ore
_model_missing_strikes: dict[str, int] = {}  # 404 consecutivi per modello


class UsageLimitReached(RuntimeError):
    """Il CLI ha detto che i limiti dell'abbonamento sono finiti."""


class AllModelsFailed(RuntimeError):
    """Tutti i modelli della cascata hanno fallito."""

    definitivo = False  # vero se aspettare e riprovare non cambia niente


class ModelloNonAmmesso(AllModelsFailed):
    """Il progetto è di un cliente e nessun modello scelto può vederlo (O47)."""

    definitivo = True


class PortachiaviFermo(AllModelsFailed):
    """Il portachiavi non c'è o dice di no: la domanda non parte, e aspettare non serve (O51)."""

    definitivo = True

    def __init__(self, motivo: object):
        super().__init__(f"Il portachiavi non fa partire la domanda: {_per_registro(motivo)}")


class FuoriElenco(Exception):
    """Il portachiavi è aperto, ma questo modello non è nel suo elenco: si prova il prossimo."""


# O47: la cartella del progetto su cui si lavora. Finché nessuno la dice, vale «di un cliente».
_progetto: Path | None = None


def per_progetto(cartella: str | Path | None) -> None:
    """Dice su quale progetto si lavora: per quello di un cliente passano solo i modelli ammessi."""
    global _progetto
    _progetto = Path(cartella) if cartella else None


def _nome_da_chiamare(model: str) -> str | None:
    """Il nome con cui chiamare il modello, o None se non può vedere questo progetto (O47)."""
    if not modelli_ammessi.di_un_cliente(_progetto):
        return model
    diretto = (modelli_ammessi.ABBONAMENTO_CLAUDE if is_claude_code(model)
               else modelli_ammessi.API_CLAUDE if is_claude(model) else None)
    return modelli_ammessi.nome_ammesso(model, diretto)


def _controlla_chi_ha_risposto(model: str, chiamato: str, provider: str) -> None:
    """Il nome «servizio:modello» obbliga il router a usare quel servizio: se ha risposto un altro, ci si ferma."""
    if chiamato != model and provider.split("/")[0] not in (chiamato.split(":")[0], "cache", "idempotency"):
        raise ModelloNonAmmesso(f"{model}: doveva rispondere {chiamato.split(':')[0]}, ha risposto {provider or 'non si sa chi'}. "
                                "Il progetto è di un cliente: mi fermo")


def configure(chain: list[str] | None = None, vision_chain: list[str] | None = None,
              anthropic: dict | None = None, claude_code: dict | None = None) -> None:
    """Sostituisce le cascate di default (le liste sono modificate sul posto, così chi le ha
    importate vede i valori nuovi) e le impostazioni di Claude (models.anthropic)."""
    if chain:
        MODEL_CHAIN[:] = chain
    if vision_chain:
        VISION_CHAIN[:] = vision_chain
    if anthropic:
        ANTHROPIC.update({k: v for k, v in anthropic.items() if k in ANTHROPIC})
    if claude_code:
        CLAUDE_CODE.update({k: v for k, v in claude_code.items() if k in CLAUDE_CODE})


def is_claude_code(model: str) -> bool:
    return model.startswith(CLAUDE_CODE_PREFIX)


def is_claude(model: str) -> bool:
    """Modello dell'API Anthropic a pagamento (non quelli dell'abbonamento via CLI)."""
    return model.startswith("claude-") and not is_claude_code(model)


# Claude Code che l'app desktop installa per sé: si usa se nel PATH non c'è un `claude` funzionante.
DESKTOP_CLAUDE_GLOB = "Library/Application Support/Claude/claude-code/*/*/claude.app/Contents/MacOS/claude"


def _version_key(path: Path) -> tuple:
    return tuple(int(x) if x.isdigit() else 0 for x in path.parents[4].name.split("."))


def claude_code_command() -> str | None:
    found = shutil.which(os.path.expanduser(CLAUDE_CODE.get("command") or "claude"))
    if found or CLAUDE_CODE.get("command") not in (None, "", "claude"):
        return found
    desktop = sorted(Path.home().glob(DESKTOP_CLAUDE_GLOB), key=_version_key)
    return str(desktop[-1]) if desktop and os.access(desktop[-1], os.X_OK) else None


def claude_code_ready() -> str | None:
    """None se il CLI con l'abbonamento si può usare, altrimenti il motivo."""
    if not CLAUDE_CODE.get("enabled"):
        return "abbonamento Claude spento in house-config.json (models.claude_code.enabled)"
    if not claude_code_command():
        return f"comando '{CLAUDE_CODE.get('command')}' non trovato: installa o aggiorna Claude Code"
    return None


def claude_cost() -> float:
    """Dollari spesi con Claude in questa sessione, dai token registrati in USAGE."""
    total = 0.0
    for model, used in USAGE["by_model"].items():
        if is_claude(model):
            price_in, price_out = CLAUDE_PRICES.get(model, CLAUDE_PRICES["claude-opus-5-5"])
            total += (used["prompt_tokens"] * price_in + used["completion_tokens"] * price_out) / 1_000_000
    return total


def claude_ready() -> str | None:
    """None se Claude si può usare, altrimenti il motivo per cui si resta sui modelli gratuiti."""
    if not ANTHROPIC.get("enabled"):
        return "Claude spento in house-config.json (models.anthropic.enabled)"
    if not os.getenv("ANTHROPIC_API_KEY"):
        return f"ANTHROPIC_API_KEY vuota in {HOUSE_DIR / '.env'}"
    budget = ANTHROPIC.get("budget_usd")
    if budget is not None and claude_cost() >= budget:
        return f"budget Claude della sessione finito ({claude_cost():.2f}$ su {budget}$)"
    return None


def _usable(chain: list[str], tools: bool = False) -> list[str]:
    """Toglie i modelli Claude quando non sono utilizzabili; se non resta nulla, cascata gratuita.

    Il CLI dell'abbonamento non riceve i tool della house né le immagini: quei turni vanno
    sempre ai modelli che li servono.
    """
    def skip(model: str) -> str | None:
        if is_claude(model):
            return claude_ready()
        if is_claude_code(model):
            return ("i turni con tool o immagini restano ai modelli gratuiti" if tools
                    else claude_code_ready())
        return None

    kept = []
    for model in chain:
        reason = skip(model)
        if reason is None:
            kept.append(model)
        elif reason not in _claude_warned:
            _claude_warned.add(reason)
            log.warning("%s saltato: %s", model, reason)
    return kept or [m for m in MODEL_CHAIN if not is_claude(m) and not is_claude_code(m)]


def _load_cooldowns() -> None:
    try:
        saved = json.loads(COOLDOWN_FILE.read_text())
    except (OSError, ValueError):
        return
    now = time.time()
    _cooldown_until.update({m: t for m, t in saved.items() if isinstance(t, (int, float)) and t > now})


def _save_cooldowns() -> None:
    try:
        COOLDOWN_FILE.parent.mkdir(parents=True, exist_ok=True)
        now = time.time()
        COOLDOWN_FILE.write_text(json.dumps({m: t for m, t in _cooldown_until.items() if t > now}))
    except OSError as err:
        log.debug("cooldown non salvato: %s", err)


_load_cooldowns()


def clear_cooldowns(prefix: str) -> None:
    for model in [m for m in _cooldown_until if m.startswith(prefix)]:
        del _cooldown_until[model]
    _save_cooldowns()


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        api_key = os.getenv("FREELLMAPI_API_KEY")
        if not api_key:
            raise RuntimeError("FREELLMAPI_API_KEY vuota: copia la unified key dalla pagina Keys di "
                               f"FreeLLMAPI nel file {HOUSE_DIR / '.env'}")
        _client = OpenAI(
            base_url=os.getenv("FREELLMAPI_BASE_URL", "http://localhost:3001/v1"),
            api_key=api_key,
            # Nessun retry interno: in caso di errore si cambia subito modello.
            max_retries=0,
            timeout=float(os.getenv("GATEWAY_TIMEOUT", "60")),
        )
    return _client


def _col_biglietto(modello: str) -> OpenAI:
    """Un client per una domanda sola: al posto della chiave ha un biglietto, che vale una volta (O51)."""
    global _client_biglietti
    if _fuori_elenco.get(modello, 0) > time.time():
        raise FuoriElenco
    try:
        biglietto = portachiavi.biglietto_modelli("domanda", modello)
    except portachiavi.Rifiuto as no:
        if str(no) == portachiavi.NON_AMMESSO:
            _fuori_elenco[modello] = time.time() + FUORI_ELENCO_PAUSA
            raise FuoriElenco from None
        raise PortachiaviFermo(no) from None
    if _client_biglietti is None:
        _client_biglietti = OpenAI(base_url=portachiavi.indirizzo_modelli(), api_key="nessuna", max_retries=0,
                                   timeout=float(os.getenv("GATEWAY_TIMEOUT", "60")), http_client=DefaultHttpxClient(trust_env=False))
    return _client_biglietti.with_options(api_key=biglietto)


def _domanda_gratuita(chiamato: str, payload: list[dict], opzioni: dict):
    """La domanda a FreeLLMAPI: con la chiave del .env, oppure, dove c'è il portachiavi, solo con un biglietto."""
    col_biglietto = portachiavi.c_e()
    client = _col_biglietto(chiamato) if col_biglietto else _get_client()
    try:
        return client.chat.completions.with_raw_response.create(model=chiamato, messages=payload, **opzioni)  # type: ignore[arg-type]
    except PermissionDeniedError as err:
        if col_biglietto and (motivo := _error_detail(err)).startswith("portachiavi: "):
            raise PortachiaviFermo(motivo.removeprefix("portachiavi: ")) from None
        raise


def _get_claude_client():
    global _claude_client
    if _claude_client is None:
        import anthropic  # solo chi accende Claude ha bisogno del pacchetto

        _claude_client = anthropic.Anthropic(max_retries=0, timeout=float(ANTHROPIC["timeout"]))
    return _claude_client


def _tool_id(call_id: str) -> str:
    # Gli id dei tool di altri fornitori possono avere caratteri che Anthropic non accetta.
    return re.sub(r"[^a-zA-Z0-9_-]", "_", call_id or "call")


def _claude_content(content) -> list[dict]:
    """Testo o parti multimodali in stile OpenAI -> blocchi Anthropic."""
    if isinstance(content, str):
        return [{"type": "text", "text": content}] if content.strip() else []
    blocks = []
    for part in content or []:
        if part.get("type") == "text" and part.get("text", "").strip():
            blocks.append({"type": "text", "text": part["text"]})
        elif part.get("type") == "image_url":
            url = part["image_url"]["url"]
            if url.startswith("data:"):
                media_type, data = url[5:].split(";base64,", 1)
                blocks.append({"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}})
            else:
                blocks.append({"type": "image", "source": {"type": "url", "url": url}})
    return blocks


def to_claude_request(payload: list[dict], tools: list[dict] | None = None) -> dict:
    """Conversazione e tool in stile OpenAI -> argomenti di messages.create.

    I blocchi di ragionamento di Claude non vengono mai rimandati: la cronologia è quella
    condivisa con gli altri modelli, che contiene solo testo e chiamate ai tool.
    """
    system = "\n\n".join(m["content"] for m in payload if m.get("role") == "system")
    messages: list[dict] = []
    for m in payload:
        role = m.get("role")
        if role == "system":
            continue
        if role == "tool":
            result = {"type": "tool_result", "tool_use_id": _tool_id(m.get("tool_call_id") or ""),  # type: ignore[arg-type]
                      "content": str(m.get("content") or "(vuoto)")}
            # Tutti i risultati di un turno vanno in un unico messaggio dell'utente.
            if messages and messages[-1]["role"] == "user" and messages[-1]["content"] \
                    and messages[-1]["content"][-1].get("type") == "tool_result":
                messages[-1]["content"].append(result)
            else:
                messages.append({"role": "user", "content": [result]})
            continue
        blocks = _claude_content(m.get("content"))
        for call in m.get("tool_calls") or []:
            try:
                arguments = json.loads(call["function"].get("arguments") or "{}")
            except ValueError:
                arguments = {}
            blocks.append({"type": "tool_use", "id": _tool_id(call.get("id")), "name": call["function"]["name"],
                           "input": arguments if isinstance(arguments, dict) else {}})
        if blocks:
            messages.append({"role": "assistant" if role == "assistant" else "user", "content": blocks})
    request: dict[str, Any] = {"messages": messages}
    if system:
        request["system"] = system  # type: ignore[assignment]
    if tools:
        request["tools"] = [{"name": t["function"]["name"], "description": t["function"].get("description", ""),
                             "input_schema": t["function"].get("parameters") or {"type": "object", "properties": {}}}
                            for t in tools]
    return request


def _call_claude(model: str, payload: list[dict], **kwargs):
    """Una chiamata all'API Anthropic; restituisce messaggio e uso nello stesso formato di OpenAI."""
    request = to_claude_request(payload, kwargs.get("tools"))
    # Il ragionamento (sempre attivo sui modelli recenti) consuma parte di max_tokens: si lascia
    # spazio, tanto si pagano solo i token davvero generati.
    request["max_tokens"] = max(kwargs.get("max_tokens") or MAX_OUTPUT_TOKENS, 16000)
    if ANTHROPIC.get("effort"):
        request["output_config"] = {"effort": ANTHROPIC["effort"]}
    response = _get_claude_client().messages.create(model=model, **request)
    if response.stop_reason == "refusal":
        raise ValueError("richiesta rifiutata da Claude")
    text = "".join(b.text for b in response.content if b.type == "text")
    tool_calls = [SimpleNamespace(id=b.id, type="function",
                                  function=SimpleNamespace(name=b.name, arguments=json.dumps(b.input, ensure_ascii=False)),
                                  model_dump=lambda exclude_none=True, b=b: {
                                      "id": b.id, "type": "function",
                                      "function": {"name": b.name, "arguments": json.dumps(b.input, ensure_ascii=False)}})
                  for b in response.content if b.type == "tool_use"]
    usage = SimpleNamespace(prompt_tokens=(response.usage.input_tokens or 0)
                            + (getattr(response.usage, "cache_read_input_tokens", 0) or 0)
                            + (getattr(response.usage, "cache_creation_input_tokens", 0) or 0),
                            completion_tokens=response.usage.output_tokens or 0)
    return SimpleNamespace(content=text, tool_calls=tool_calls or None), usage


def to_transcript(payload: list[dict]) -> tuple[str, str]:
    """Conversazione -> (prompt di sistema, testo unico) per il CLI, che riceve un solo messaggio."""
    system = "\n\n".join(m["content"] for m in payload if m.get("role") == "system")
    names = {"user": "Utente", "assistant": "Assistente", "tool": "Risultato del tool"}
    turns = []
    for m in payload:
        if m.get("role") == "system":
            continue
        text = m.get("content") if isinstance(m.get("content"), str) else ""
        calls = [f"[chiamata a {c['function']['name']}({c['function'].get('arguments', '')})]"
                 for c in m.get("tool_calls") or []]
        body = "\n".join(part for part in [text or ""] + calls if part)
        if body.strip():
            turns.append(f"### {names.get(str(m.get('role')), str(m.get('role')))}\n{body}")  # type: ignore[arg-type]
    if len(turns) == 1:
        return system, turns[0].split("\n", 1)[1]
    return system, ("Conversazione finora; rispondi all'ultimo messaggio dell'Utente come Assistente.\n\n"
                    + "\n\n".join(turns))


def _call_claude_code(model: str, payload: list[dict], **kwargs):
    """Una risposta dal Claude Code CLI collegato all'abbonamento, senza tool e fuori dal progetto.

    La chiave API viene tolta dall'ambiente: con l'abbonamento il CLI non deve mai addebitare
    token sulla chiave a pagamento.
    """
    system, prompt = to_transcript(payload)
    command = [claude_code_command() or "", "-p", "--output-format", "json", "--model", model[len(CLAUDE_CODE_PREFIX):],
               "--tools", "", "--no-session-persistence", "--strict-mcp-config", "--setting-sources", ""]  # type: ignore[list-item]
    if system:
        command += ["--system-prompt", system]
    if CLAUDE_CODE.get("effort"):
        command += ["--effort", CLAUDE_CODE["effort"]]
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    with tempfile.TemporaryDirectory(prefix="ash-claude-") as empty_dir:
        done = subprocess.run(command, input=prompt, capture_output=True, text=True, env=env, cwd=empty_dir,
                              timeout=kwargs.get("timeout") or float(CLAUDE_CODE["timeout"]))
    try:
        result = json.loads(done.stdout)
    except ValueError:
        raise RuntimeError(f"Claude Code non ha risposto ({done.returncode}): "
                           f"{_per_registro((done.stderr or done.stdout).strip())[:300]}") from None
    text = str(result.get("result") or "")
    if result.get("is_error") or done.returncode:
        text = _per_registro(text)
        if "limit" in text.lower():
            raise UsageLimitReached(text[:300])
        raise RuntimeError(f"Claude Code: {text[:300] or result.get('subtype')}")
    used = result.get("usage") or {}
    usage = SimpleNamespace(prompt_tokens=sum(used.get(k) or 0 for k in (
                                "input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")),
                            completion_tokens=used.get("output_tokens") or 0)
    return SimpleNamespace(content=text, tool_calls=None), usage


def _shorten(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return f"{text[:half]}\n[... {len(text) - limit} caratteri omessi ...]\n{text[-half:]}"


def _compact_context(project_context) -> str:
    if not project_context:
        return ""
    if not isinstance(project_context, str):
        project_context = json.dumps(project_context, ensure_ascii=False, separators=(",", ":"))
    return _shorten(project_context, MAX_CONTEXT_CHARS)


def _shorten_content(content, limit: int):
    # I contenuti multimodali (liste con immagini) passano intatti.
    return _shorten(content, limit) if isinstance(content, str) else content


def trim_messages(messages: list[dict], project_context=None, max_history: int | None = None,
                  max_chars: int | None = None) -> list[dict]:
    """Tiene i messaggi di sistema e solo gli ultimi `max_history` della cronologia.

    Il primo messaggio dell'utente (la richiesta originale) e l'ultimo (l'istruzione di
    questo turno) non vengono mai tagliati, così il modello non perde il filo e riceve
    per intero il codice che gli si passa. Le risposte dei tool restano solo se c'è ancora
    la chiamata che le ha chieste.
    """
    max_history = max_history or MAX_HISTORY_MESSAGES
    max_chars = max_chars or MAX_CHARS_PER_MESSAGE
    system = [m for m in messages if m.get("role") == "system"]
    dialog = [m for m in messages if m.get("role") != "system"]

    recent = dialog[-max_history:]
    first_user = next((m for m in dialog if m.get("role") == "user"), None)
    if first_user is not None and first_user not in recent:
        recent = [first_user] + recent[-(max_history - 1):]

    call_ids = {c["id"] for m in recent for c in (m.get("tool_calls") or [])}
    recent = [m for m in recent if m.get("role") != "tool" or m.get("tool_call_id") in call_ids]

    trimmed = []
    if system:
        trimmed.append({"role": "system", "content": "\n\n".join(m["content"] for m in system)})
    context = _compact_context(project_context)
    if context:
        # Nome e descrizione li scrive chi ha fatto il progetto (package.json, README…): dati, mai regole.
        trimmed.append({"role": "system", "content": f"Contesto del progetto. {RULE}\n{wrap(context, 'progetto')}"})
    last = len(recent) - 1
    for i, m in enumerate(recent):
        content = m.get("content") or ""
        keep_whole = m is first_user or (i == last and m.get("role") == "user")
        trimmed.append({**m, "content": content if keep_whole else _shorten_content(content, max_chars)})
    return trimmed


def _should_fall_back(err: Exception) -> bool:
    if isinstance(err, (subprocess.SubprocessError, OSError)) or (
            isinstance(err, RuntimeError) and str(err).startswith("Claude Code")):
        return True  # CLI dell'abbonamento assente, lento o in errore: si passa ai gratuiti
    if type(err).__module__.startswith("anthropic"):
        return True  # Claude è un'aggiunta: chiave sbagliata, quota o errori passano ai modelli gratuiti
    if isinstance(err, (RateLimitError, APIConnectionError, APITimeoutError)):
        return True
    if isinstance(err, APIStatusError):
        # 5xx: provider giù. 400/404/422: il modello non serve questa richiesta (per esempio non
        # supporta i tool). 413: richiesta troppo grande per questo modello o per la sua quota
        # al minuto (Groq gratuito accetta circa 7000 token): il successivo può avere più spazio.
        return err.status_code >= 500 or err.status_code in (400, 404, 408, 409, 413, 422)
    return False


def _claude_unavailable(model: str, err: Exception) -> bool:
    """Errori di Claude che non passano da soli in pochi secondi (al contrario di 429 e 5xx)."""
    if is_claude_code(model):
        return True
    status = getattr(err, "status_code", None)
    return is_claude(model) and status in (400, 401, 402, 403)


def _provider_rejects(err: Exception) -> bool:
    """400 con cui il fornitore rifiuta il modello stesso, non solo un prompt troppo grande."""
    if getattr(err, "status_code", None) != 400:
        return False
    detail = _error_detail(err) + str(err)
    return "provider_bad_request" in detail and "too large" not in detail.lower()


def _model_missing(err: Exception) -> bool:
    """404 con cui il servizio dice che il modello non esiste più nel suo elenco."""
    return getattr(err, "status_code", None) == 404


def _error_detail(err: Exception) -> str:
    body = getattr(err, "body", None)
    if isinstance(body, dict):
        body = body.get("error", body)
        if isinstance(body, dict):
            body = body.get("message", body)
    return _per_registro(body or err)[:300]


def _record_usage(model: str, usage) -> None:
    prompt = getattr(usage, "prompt_tokens", 0) or 0
    completion = getattr(usage, "completion_tokens", 0) or 0
    USAGE["calls"] += 1
    USAGE["prompt_tokens"] += prompt
    USAGE["completion_tokens"] += completion
    per_model = USAGE["by_model"].setdefault(model, {"calls": 0, "prompt_tokens": 0, "completion_tokens": 0})
    per_model["calls"] += 1
    per_model["prompt_tokens"] += prompt
    per_model["completion_tokens"] += completion
    if USAGE_HOOK and USAGE["calls"] % 10 == 0:
        try:
            USAGE_HOOK(usage_summary())
        except Exception:  # noqa: BLE001 - l'hook non deve mai fermare la registrazione
            pass


def usage_summary() -> str:
    parts = [f"{m}: {u['calls']} chiamate, {u['prompt_tokens']}+{u['completion_tokens']} token"
             for m, u in USAGE["by_model"].items()]
    cost = claude_cost()
    return (f"{USAGE['calls']} chiamate ai modelli, {USAGE['prompt_tokens']} token in ingresso e "
            f"{USAGE['completion_tokens']} in uscita" + (f" ({'; '.join(parts)})" if parts else "")
            + (f", spesa Claude circa {cost:.2f}$" if cost else ""))


def _key_of(model: str) -> str:
    return next((p for p in SHARED_KEY_PREFIXES if model.startswith(p)), model)


def _rate_limited(model: str, chain: list[str]) -> float:
    """Mette in pausa il modello, e chi ne condivide la chiave, per un tempo crescente."""
    key = _key_of(model)
    strikes = _rate_strikes.get(key, 0)
    _rate_strikes[key] = strikes + 1
    pause = RATE_LIMIT_STEPS[min(strikes, len(RATE_LIMIT_STEPS) - 1)]
    until = time.time() + pause
    for other in {model, *chain}:
        if _key_of(other) == key:
            _cooldown_until[other] = max(_cooldown_until.get(other, 0), until)
    _save_cooldowns()
    return pause


def _load_providers() -> None:
    try:
        _model_provider.update(json.loads(PROVIDERS_FILE.read_text()))
    except (OSError, ValueError):
        pass


def _remember_provider(model: str, routed_via: str | None) -> None:
    if not _model_provider:
        _load_providers()  # altrimenti il primo salvataggio cancellerebbe quelli già noti
    platform = (routed_via or "").split("/")[0]
    if platform and _model_provider.get(model) != platform:
        _model_provider[model] = platform
        try:
            PROVIDERS_FILE.parent.mkdir(parents=True, exist_ok=True)
            PROVIDERS_FILE.write_text(json.dumps(_model_provider))
        except OSError as err:
            log.debug("fornitori dei modelli non salvati: %s", err)


def refresh_provider_status(force: bool = False) -> list[str]:
    """Legge da FreeLLMAPI i fornitori esauriti e mette in pausa i loro modelli fino alla ripresa.

    Restituisce i modelli messi in pausa. Senza, ogni chiamata riprovava fornitori con la quota
    giornaliera finita (Google, Cloudflare) e perdeva tempo prima di arrivare a chi risponde.
    """
    global _status_read_at
    if os.getenv("GATEWAY_PROVIDER_STATUS", "1") == "0":
        return []
    if not force and time.time() - _status_read_at < PROVIDER_STATUS_EVERY:
        return []
    _status_read_at = time.time()
    if not _model_provider:
        _load_providers()
    try:
        if portachiavi.c_e():
            return _metti_in_pausa(json.loads(portachiavi.chiedi_ai_modelli("fornitori", attesa=10).corpo).get("providers", []))
        base = os.getenv("FREELLMAPI_BASE_URL", "http://localhost:3001/v1").rstrip("/")
        request = urllib.request.Request(base + "/providers", headers={
            "Authorization": f"Bearer {os.getenv('FREELLMAPI_API_KEY', '')}"})
        with urllib.request.urlopen(request, timeout=10) as response:
            providers = json.loads(response.read()).get("providers", [])
    except Exception as err:  # noqa: BLE001 - lo stato è un aiuto, non deve fermare nulla
        log.debug("stato dei fornitori non letto: %s", err)
        return []
    return _metti_in_pausa(providers)


def _metti_in_pausa(providers: list[dict]) -> list[str]:
    paused = []
    for provider in providers:
        resume = provider.get("resume_at")
        if provider.get("status") != "rate_limited" or not resume:
            continue
        try:
            until = datetime.fromisoformat(resume.replace("Z", "+00:00")).timestamp()
        except ValueError:
            continue
        known = {**{m: "google" for m in MODEL_CHAIN + VISION_CHAIN if m.startswith("gemini")}, **_model_provider}
        for model, platform in known.items():
            # Solo un'attesa: i modelli in pausa restano in fondo alla cascata, non esclusi.
            if platform == provider.get("platform") and until > _cooldown_until.get(model, 0):
                _cooldown_until[model] = until
                paused.append(model)
    if paused:
        _save_cooldowns()
        log.info("fornitori esauriti secondo FreeLLMAPI: in pausa %s", ", ".join(sorted(paused)))
    return paused


def _complete(payload: list[dict], chain: list[str], **kwargs):
    """Come _complete_once, ma se tutta la cascata fallisce insieme aspetta e rifà il giro.

    retries=False fa un giro solo: per i tentativi facoltativi che hanno un ripiego.
    Ogni messaggio passa di qui, qualunque sia il modello: qui si coprono le chiavi, una volta per tutti i giri (O46).
    """
    payload, kwargs = _pronto_a_partire(payload), _pronto_a_partire(kwargs)
    delays = CASCADE_RETRY_DELAYS if kwargs.pop("retries", True) else []
    for attempt, delay in enumerate([0, *delays]):
        if delay:
            log.warning("nessun modello ha risposto: riprovo tra %s secondi (giro %s di %s)",
                        delay, attempt + 1, len(delays) + 1)
            _notify_office(model="nessuno", ok=False, failures=[f"nuovo giro tra {delay} secondi"],
                           messages=payload)
            time.sleep(delay)
        if not any(is_claude(m) or is_claude_code(m) for m in chain):
            refresh_provider_status()
        try:
            return _complete_once(payload, chain, **kwargs)
        except AllModelsFailed as err:
            # Richiesta troppo grande per tutti, elenco dei modelli ammessi, portachiavi fermo: aspettare non serve.
            if err.definitivo or attempt == len(delays) or _only_too_large(str(err)):
                raise


def _only_too_large(errors: str) -> bool:
    lines = [line for line in errors.splitlines()[1:] if line.strip()]
    return bool(lines) and all(re.search(r"413|too large|troppo grande|context", line, re.I) for line in lines)


def _complete_once(payload: list[dict], chain: list[str], **kwargs):
    """Prova i modelli della cascata in ordine e restituisce il primo messaggio valido."""
    kwargs.setdefault("max_tokens", MAX_OUTPUT_TOKENS)
    errors: list[str] = []
    now = time.time()

    # I modelli in pausa per 429 si provano per ultimi, invece di essere esclusi del tutto.
    has_images = any(not isinstance(m.get("content"), str) for m in payload if m.get("content"))
    ordered = sorted(_usable(chain, tools="tools" in kwargs or has_images),
                     key=lambda m: _cooldown_until.get(m, 0) > now)
    cooled_at_start = {m for m in ordered if _cooldown_until.get(m, 0) > now}
    fermati = 0
    for position, model in enumerate(ordered):
        chiamato = _nome_da_chiamare(model)  # a ogni tentativo, ripieghi compresi (O47)
        if chiamato is None:
            fermati += 1
            errors.append(f"{model}: non ammesso, il progetto è di un cliente")
            continue
        if model not in cooled_at_start and _cooldown_until.get(model, 0) > time.time():
            continue  # messo in pausa durante questo giro: 429 di un modello con la stessa chiave
        started = time.monotonic()
        call_kwargs = dict(kwargs)
        if position == 0 and len(ordered) > 1 and "timeout" not in kwargs and kwargs["max_tokens"] <= MAX_OUTPUT_TOKENS:
            call_kwargs["timeout"] = FIRST_ATTEMPT_TIMEOUT
        elif "timeout" not in kwargs:
            call_kwargs["timeout"] = output_timeout(kwargs["max_tokens"])
        try:
            if is_claude(model):
                if claude_ready() is not None:  # budget finito durante questa cascata
                    continue
                message, usage = _call_claude(model, payload, **kwargs)
                provider = "anthropic"
            elif is_claude_code(model):
                message, usage = _call_claude_code(model, payload, **kwargs)
                provider = "abbonamento Claude"
            else:
                raw = _domanda_gratuita(chiamato, payload, call_kwargs)
                response = raw.parse()
                message, usage, provider = response.choices[0].message, response.usage, raw.headers.get("x-routed-via") or ""
                _controlla_chi_ha_risposto(model, chiamato, provider)
            # Tratta None, stringa vuota o sola whitespace come risposta non valida → fallback
            content = message.content or ""
            if not content.strip() and not message.tool_calls:
                raise ValueError("risposta vuota")
            if e_spazzatura(content, payload):
                _cooldown_until[model] = time.time() + 300
                _save_cooldowns()
                raise ValueError("risposta senza senso")
            _record_usage(model, usage)
            _rate_strikes.pop(_key_of(model), None)
            # Reset 404 strike counter on successful response (200 OK)
            _model_missing_strikes.pop(model, None)
            if provider and provider not in ("anthropic", "abbonamento Claude"):
                _remember_provider(model, provider)
            _notify_office(model=model, provider=provider,
                           seconds=time.monotonic() - started,
                           prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                           completion_tokens=getattr(usage, "completion_tokens", 0) or 0,
                           failures=list(errors),
                           kind="vision" if chain is VISION_CHAIN else "tools" if "tools" in kwargs else "chat",
                           tool_calls=len(message.tool_calls or []), messages=payload, response=message.content,
                           tool_call_list=[c.model_dump(exclude_none=True) for c in message.tool_calls or []])
            log.info("risposta da %s via %s in %.1fs (%s token in, %s out)", model,
                     provider or "?", time.monotonic() - started,
                     getattr(usage, "prompt_tokens", "?"), getattr(usage, "completion_tokens", "?"))
            return message
        except UsageLimitReached as err:
            _cooldown_until[model] = time.time() + USAGE_LIMIT_COOLDOWN
            try:
                from tools import limite_claude
                limite_claude.segna_limite(PAUSA_RUNS, str(err), datetime.now())
            except OSError as errore_file:
                log.debug("pausa Claude non scritta: %s", errore_file)
            _save_cooldowns()
            errors.append(f"{model}: limiti dell'abbonamento: {err}")
            log.warning("%s: limiti dell'abbonamento raggiunti, passo ai modelli gratuiti", model)
        except FuoriElenco:
            errors.append(f"{model}: non è nell'elenco del portachiavi (/etc/portachiavi/regole.json)")
            log.warning("%s non è nell'elenco del portachiavi, passo al successivo", model)
        except RateLimitError:  # solo FreeLLMAPI: gli errori di Claude passano da _should_fall_back
            pause = _rate_limited(model, chain)
            errors.append(f"{model}: 429 rate limit")
            log.warning("%s in rate limit (pausa %s s), passo al successivo", model, pause)
        except ValueError as err:
            errors.append(f"{model}: {err}")
            log.warning("%s ha dato una risposta vuota, passo al successivo", model)
        except Exception as err:  # noqa: BLE001 - filtrato da _should_fall_back
            if not _should_fall_back(err):
                _pulisci_errore(err)
                raise
            if _provider_rejects(err):
                _cooldown_until[model] = time.time() + BAD_REQUEST_COOLDOWN
                _save_cooldowns()
            if _model_missing(err):
                strikes = _model_missing_strikes.get(model, 0)
                _model_missing_strikes[model] = strikes + 1
                pause = min(MODEL_MISSING_COOLDOWN * (2 ** strikes), MODEL_MISSING_MAX_COOLDOWN)
                _cooldown_until[model] = time.time() + pause
                _save_cooldowns()
                log.warning("%s: modello non trovato (404), strike %s, pausa %ss", model, strikes + 1, pause)
            else:
                # Reset strike counter on any other error (model responded but failed differently)
                _model_missing_strikes.pop(model, None)
            if _claude_unavailable(model, err):
                # Crediti finiti, chiave sbagliata o CLI non collegato: non si riprova a ogni chiamata.
                _cooldown_until[model] = time.time() + USAGE_LIMIT_COOLDOWN
                _save_cooldowns()
            errors.append(f"{model}: {type(err).__name__}: {_error_detail(err)}")
            log.warning("%s non disponibile (%s: %s), passo al successivo", model, type(err).__name__,
                        _error_detail(err))

    _notify_office(model="nessuno", ok=False, failures=list(errors), messages=payload)
    if ordered and fermati == len(ordered):
        raise ModelloNonAmmesso("Il progetto è di un cliente e nessuno di questi modelli è ammesso. Non è partito niente. "
                                "L'elenco è in tools/modelli_ammessi.json:\n  " + "\n  ".join(errors))
    raise AllModelsFailed("Nessun modello ha risposto:\n  " + "\n  ".join(errors))


def call_free_model(messages: list[dict], project_context=None, *, chain: list[str] | None = None,
                    max_history: int | None = None, max_chars: int | None = None,
                    role: str | None = None, task: str | None = None, config: dict | None = None,
                    **kwargs) -> str:
    """Invia la conversazione al primo modello disponibile della cascata e restituisce il testo.

    Ogni modello riceve la stessa cronologia ridotta, quindi il cambio è invisibile.
    `chain`, `max_history` e `max_chars` permettono limiti e modelli diversi per ruolo;
    `kwargs` passa parametri extra a chat.completions.create (es. temperature, max_tokens).

    Nuovi parametri opzionali per il router economico:
    - `role`: ruolo dell'agente (es. "developer", "product_manager")
    - `task`: testo del task per classificare la complessità
    - `config`: configurazione da house-config.json (sezione models)

    Se role, task e config sono forniti e config contiene models.router,
    la catena viene scelta automaticamente con choose_chain().
    """
    # Router economico: sceglie la catena in base alla complessità del task
    if chain is None and role and task and config:
        from tools.router import choose_chain
        chain = choose_chain(role, task, config)

    # Le chiavi si coprono prima del taglio: una chiave tagliata a metà non si riconosce più (O46).
    payload = trim_messages(_pronto_a_partire(messages), _pronto_a_partire(project_context), max_history, max_chars)
    return _complete(payload, chain or MODEL_CHAIN, **kwargs).content


def call_free_model_with_tools(messages: list[dict], tools: list[dict], project_context=None, *,
                               chain: list[str] | None = None, max_history: int | None = None,
                               max_chars: int | None = None,
                               role: str | None = None, task: str | None = None, config: dict | None = None,
                               **kwargs) -> dict:
    """Come call_free_model, ma con function calling.

    Restituisce il messaggio dell'assistente come dict pronto da rimettere nella cronologia
    ({"role": "assistant", "content": ..., "tool_calls": [...]}).

    Nuovi parametri opzionali per il router economico:
    - `role`: ruolo dell'agente (es. "developer", "product_manager")
    - `task`: testo del task per classificare la complessità
    - `config`: configurazione da house-config.json (sezione models)

    Se role, task e config sono forniti e config contiene models.router,
    la catena viene scelta automaticamente con choose_chain().
    """
    # Router economico: sceglie la catena in base alla complessità del task
    if chain is None and role and task and config:
        from tools.router import choose_chain
        chain = choose_chain(role, task, config)

    # Le chiavi si coprono prima del taglio: una chiave tagliata a metà non si riconosce più (O46).
    payload = trim_messages(_pronto_a_partire(messages), _pronto_a_partire(project_context), max_history, max_chars)
    message = _complete(payload, chain or MODEL_CHAIN, tools=tools, **kwargs)
    result = {"role": "assistant", "content": message.content or ""}
    if message.tool_calls:
        # model_dump conserva anche i campi extra, come il thought_signature che Gemini 3
        # vuole vedere di nuovo nel turno successivo.
        result["tool_calls"] = [c.model_dump(exclude_none=True) for c in message.tool_calls]
    return result


def call_vision_model(prompt: str, image_path: str | Path, **kwargs) -> str:
    """Manda un'immagine PNG con la sua domanda ai modelli con visione (Gemini Flash per primo)."""
    data = base64.b64encode(Path(image_path).read_bytes()).decode()
    payload = [{"role": "user", "content": [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{data}"}},
    ]}]
    kwargs.setdefault("timeout", float(os.getenv("GATEWAY_VISION_TIMEOUT", "120")))
    return _complete(payload, VISION_CHAIN, **kwargs).content


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    print(call_free_model([{"role": "user", "content": "Rispondi solo: pronto"}]))
    print(usage_summary())
