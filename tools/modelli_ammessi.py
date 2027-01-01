#!/usr/bin/env python3
"""Quali modelli possono vedere il codice di un cliente (ordine O47).

Il foglio `tools/modelli_ammessi.json` lo cambia solo Titolare: è un file protetto. Dice due cose:
- `servizi`: chi promette per iscritto di non addestrare sui testi e di non farli leggere ad altri. Di ognuno c'è la
  pagina ufficiale, il giorno in cui è stata letta e, per ogni modello, il nome esatto con cui chiamarlo;
- `progetti_miei`: le cartelle dei progetti che NON sono di un cliente («.» è la casa). Tutto il resto lo è.

Ogni dubbio vale «no»: foglio che manca o rovinato, data che manca, futura o più vecchia di sei mesi.

FreeLLMAPI può dare lo stesso modello a servizi diversi. Solo il nome «servizio:modello» lo obbliga a usarne uno, senza
ripieghi: per questo il foglio scrive quel nome, e uno diverso non è ammesso.
"""
import json
import logging
from datetime import date
from pathlib import Path

CASA = Path(__file__).resolve().parent.parent
FOGLIO = Path(__file__).resolve().with_suffix(".json")
VALE_GIORNI = 183  # sei mesi: poi la pagina ufficiale va riletta
# Questi due non passano da FreeLLMAPI: il modello si chiama con il suo nome, senza il servizio davanti.
API_CLAUDE = "anthropic"
ABBONAMENTO_CLAUDE = "abbonamento-claude"
DIRETTI = (API_CLAUDE, ABBONAMENTO_CLAUDE)

log = logging.getLogger("modelli_ammessi")


def _leggi(voce: str) -> list:
    """Una lista del foglio. Se il foglio manca o è rovinato la lista è vuota: nessun modello e nessun progetto passa."""
    try:
        elenco = json.loads(FOGLIO.read_text(encoding="utf-8"))[voce]
    except (OSError, ValueError, KeyError, TypeError, RecursionError) as err:
        log.warning("foglio dei modelli ammessi non letto (%s): nessuno è ammesso", type(err).__name__)
        return []
    return elenco if isinstance(elenco, list) else []


def _in_regola(servizio, oggi: date) -> bool:
    """Le due promesse, la pagina ufficiale e una lettura degli ultimi sei mesi."""
    if not isinstance(servizio, dict) or not isinstance(servizio.get("modelli"), dict):
        return False
    if servizio.get("non_addestra") is not True or servizio.get("non_fa_leggere") is not True:
        return False
    if not str(servizio.get("pagina") or "").startswith("https://"):
        return False
    try:
        letta = date.fromisoformat(servizio["letta_il"])
    except (KeyError, TypeError, ValueError):
        return False
    return 0 <= (oggi - letta).days <= VALE_GIORNI


def nome_ammesso(modello: str, diretto: str | None = None, oggi: date | None = None) -> str | None:
    """Il nome con cui chiamare il modello per il progetto di un cliente, oppure None se non è ammesso.

    `diretto` è il servizio, quando il modello non passa da FreeLLMAPI (uno di DIRETTI).
    """
    for servizio in _leggi("servizi"):
        if not _in_regola(servizio, oggi or date.today()):
            continue
        nome, chiamato = servizio.get("nome"), servizio["modelli"].get(modello)
        if not isinstance(nome, str) or not nome or not isinstance(chiamato, str):
            continue
        if diretto:
            if nome == diretto and chiamato == modello:
                return chiamato
        elif nome not in DIRETTI and chiamato.startswith(f"{nome}:") and chiamato != f"{nome}:":
            return chiamato
    return None


def di_un_cliente(progetto: Path | None) -> bool:
    """Falso solo per le cartelle scritte in `progetti_miei`. Quello che il progetto dice di sé non conta."""
    if progetto is None:
        return True
    for scritto in _leggi("progetti_miei"):
        if not isinstance(scritto, str) or not (scritto == "." or scritto.startswith(("~/", "/"))):
            continue
        try:
            mio = CASA if scritto == "." else Path(scritto).expanduser()
            if Path(progetto).samefile(mio):
                return False
        except (OSError, ValueError, RuntimeError):
            continue  # una cartella che qui non c'è: su Mac e Oracle i posti sono diversi
    return True
