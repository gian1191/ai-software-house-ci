"""Squadra a diamante per domande difficili: Planner → Researcher → Skeptic → Synthesizer.

Quattro ruoli in sequenza, ognuno con il proprio prompt breve in italiano.
Se lo Skeptic segnala errori gravi, il Researcher rifà le sotto-domande interessate una volta sola.
"""

from __future__ import annotations

import logging
from typing import Callable

from tools import visual_office

log = logging.getLogger("squad")

# Tipo per la funzione iniettabile: (ruolo: str, messaggi: list[dict]) -> str
ChiamataModello = Callable[[str, list[dict]], str]

PLANNER_PROMPT = (
    "Sei un Planner. Scomponi la domanda dell'utente in 3-5 sotto-domande precise e autonome, "
    "ciascuna risposta a una parte necessaria per la risposta finale. "
    "Rispondi SOLO con un JSON: {\"sotto_domande\": [\"...\", \"...\", \"...\"]}. "
    "Niente testo extra."
)

RESEARCHER_PROMPT = (
    "Sei un Researcher. Rispondi a OGNI sotto-domanda usando ESCLUSIVAMENTE il contesto fornito. "
    "Se il contesto non basta, dichiara esplicitamente cosa manca. "
    "Rispondi SOLO con un JSON: {\"risposte\": [{\"sotto_domanda\": \"...\", \"risposta\": \"...\", \"fonti\": [\"...\"]}, ...]}. "
    "Niente testo extra."
)

SKEPTIC_PROMPT = (
    "Sei uno Skeptic. Cerca errori, affermazioni senza fonte e contraddizioni nelle risposte del Researcher. "
    "Per ogni problema trovato indica: sotto-domanda, tipo (errore/omissione/contraddizione), dettaglio. "
    "Rispondi SOLO con un JSON: {\"problemi\": [{\"sotto_domanda\": \"...\", \"tipo\": \"errore|omissione|contraddizione\", \"dettaglio\": \"...\"}, ...], \"gravi\": true|false}. "
    "gravi = true se c'è almeno un errore o contraddizione. Niente testo extra. "
    "Regole: usa le virgolette doppie, scrivi true o false (non sì/no), il campo \"problemi\" c'è sempre "
    "(lista vuota se non trovi nulla), il campo \"sotto_domanda\" ricopia il testo esatto della sotto-domanda. "
    "Esempio completo: {\"problemi\": [{\"sotto_domanda\": \"Quanti file servono?\", \"tipo\": \"omissione\", "
    "\"dettaglio\": \"non dice quale file creare\"}], \"gravi\": false}"
)

SYNTHESIZER_PROMPT = (
    "Sei un Synthesizer. Scrivi la risposta finale in italiano tenendo conto delle obiezioni dello Skeptic. "
    "Integra le risposte valide, correggi o segnala ciò che resta incerto. "
    "Dichiara esplicitamente alla fine: \"Incerto: ...\" se qualcosa non è risolto. "
    "Rispondi con testo libero (niente JSON)."
)


# I modelli che ragionano ad alta voce finivano i 1500 token di default prima di scrivere il JSON.
TOKEN_RISPOSTA_RUOLO = 6000


def _default_chiamata_modello(ruolo: str, messaggi: list[dict]) -> str:
    """Default che usa model_gateway.call_free_model con il nome del ruolo come project_context."""
    from model_gateway import call_free_model
    return call_free_model(messaggi, project_context={"name": ruolo}, max_tokens=TOKEN_RISPOSTA_RUOLO)


def _estrai_json(testo: str) -> dict:
    """Estrae il primo oggetto JSON valido dal testo."""
    import json
    import re
    # Prova a parsare direttamente
    try:
        return json.loads(testo)
    except json.JSONDecodeError:
        pass
    # Cerca un blocco JSON tra ```json ... ``` o { ... }
    match = re.search(r"```json\s*(\{.*?\})\s*```", testo, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
    # Cerca il primo { ... } bilanciato
    brace_count = 0
    start = None
    for i, ch in enumerate(testo):
        if ch == "{":
            if brace_count == 0:
                start = i
            brace_count += 1
        elif ch == "}":
            if brace_count > 0:
                brace_count -= 1
                if brace_count == 0 and start is not None:
                    try:
                        return json.loads(testo[start:i+1])
                    except json.JSONDecodeError:
                        pass
    from tools.json_troncato import ripara_json_troncato
    if (recuperato := ripara_json_troncato(testo)) is not None:  # risposta tagliata a metà: si salva il salvabile
        return recuperato
    raise ValueError(f"Nessun JSON valido trovato nella risposta: {testo[:200]}...")


def _con_lista(chiave: str):
    """Controllo pronto: il campo `chiave` della risposta deve essere una lista."""
    def controllo(dati: dict) -> None:
        if not isinstance(dati.get(chiave), list):
            raise ValueError(f"il campo {chiave} deve essere una lista")
    return controllo


def _chiedi_json(chiama_modello: ChiamataModello, ruolo: str, messaggi: list[dict], controllo, tentativi: int = 3) -> dict:
    """Chiede una risposta JSON allo stesso ruolo; se è scritta male o incompleta la richiede dicendo cosa non andava.

    Nessun ruolo viene saltato: dopo l'ultimo tentativo fallito alza ValueError.
    """
    ultimo_errore = ""
    for numero in range(tentativi):
        aggiunta = []
        if ultimo_errore:
            aggiunta = [{"role": "user", "content": (
                f"La tua risposta precedente non andava bene: {ultimo_errore}. "
                "Rispondi di nuovo SOLO con il JSON nel formato richiesto, senza altro testo.")}]
        testo = chiama_modello(ruolo, messaggi + aggiunta)
        try:
            dati = _estrai_json(testo)
            controllo(dati)
            return dati
        except (ValueError, KeyError, TypeError, AttributeError) as err:
            ultimo_errore = str(err)[:200]
            log.warning("%s: risposta da correggere (tentativo %d di %d): %s", ruolo, numero + 1, tentativi, ultimo_errore)
    raise ValueError(f"{ruolo}: risposta non valida dopo {tentativi} tentativi: {ultimo_errore}")


def run_squad(
    domanda: str,
    contesto: str,
    chiama_modello: ChiamataModello | None = None
) -> dict:
    """
    Esegue la squadra a diamante su una domanda difficile.

    Args:
        domanda: La domanda dell'utente.
        contesto: Il contesto informativo (documenti, trascrizioni, ecc.) su cui basarsi.
        chiama_modello: Funzione iniettabile (ruolo, messaggi) -> testo.
                        Default: model_gateway.call_free_model con project_context={"name": ruolo}.

    Returns:
        Dizionario con chiavi:
        - "planner": lista di sotto-domande
        - "researcher": lista di dict {sotto_domanda, risposta, fonti}
        - "skeptic": dict {problemi: [...], gravi: bool}
        - "synthesizer": risposta finale (stringa)
        - "final_answer": alias di synthesizer per comodità
    """
    if chiama_modello is None:
        chiama_modello = _default_chiamata_modello

    # ---- PLANNER ----
    log.info("Squad: Planner")
    planner_messages = [
        {"role": "system", "content": PLANNER_PROMPT},
        {"role": "user", "content": f"Domanda: {domanda}\n\nContesto:\n{contesto}"}
    ]
    visual_office.emit("Planner", "start", visual_office.START_TEXT["Planner"])
    def controlla_piano(dati: dict) -> None:
        elenco = dati.get("sotto_domande")
        if not isinstance(elenco, list) or not elenco or not all(isinstance(x, str) for x in elenco):
            raise ValueError("serve una lista non vuota di sotto-domande scritte come testo")

    planner_out = _chiedi_json(chiama_modello, "Planner", planner_messages, controlla_piano)
    visual_office.emit("Planner", "end", "fatto")
    sotto_domande = planner_out["sotto_domande"]
    if len(sotto_domande) < 3 or len(sotto_domande) > 5:
        log.warning("Planner ha prodotto %d sotto-domande (attese 3-5): %s", len(sotto_domande), sotto_domande)

    # ---- RESEARCHER (primo passaggio) ----
    log.info("Squad: Researcher (passaggio 1)")
    researcher_messages = [
        {"role": "system", "content": RESEARCHER_PROMPT},
        {"role": "user", "content": (
            f"Domanda originale: {domanda}\n"
            f"Sotto-domande: {sotto_domande}\n\n"
            f"Contesto:\n{contesto}"
        )}
    ]
    visual_office.emit("Researcher", "start", visual_office.START_TEXT["Researcher"])
    def controlla_risposte(dati: dict) -> None:
        elenco = dati.get("risposte")
        if (not isinstance(elenco, list) or len(elenco) != len(sotto_domande)
                or not all(isinstance(x, dict) and "sotto_domanda" in x for x in elenco)):
            raise ValueError(f"servono {len(sotto_domande)} risposte, una per sotto-domanda, ciascuna con il campo sotto_domanda")

    researcher_out = _chiedi_json(chiama_modello, "Researcher", researcher_messages, controlla_risposte)
    visual_office.emit("Researcher", "end", "fatto")
    risposte = researcher_out["risposte"]

    # ---- SKEPTIC ----
    log.info("Squad: Skeptic")
    skeptic_messages = [
        {"role": "system", "content": SKEPTIC_PROMPT},
        {"role": "user", "content": (
            f"Domanda originale: {domanda}\n"
            f"Risposte del Researcher:\n"
            f"{risposte}\n\n"
            f"Contesto:\n{contesto}"
        )}
    ]
    visual_office.emit("Skeptic", "start", visual_office.START_TEXT["Skeptic"])
    skeptic_out = _chiedi_json(chiama_modello, "Skeptic", skeptic_messages, _con_lista("problemi"))
    visual_office.emit("Skeptic", "end", "fatto")
    problemi = skeptic_out["problemi"]
    gravi = skeptic_out.get("gravi", False)

    # ---- RESEARCHER (secondo passaggio, solo se problemi gravi) ----
    if gravi and problemi:
        log.info("Squad: Researcher (passaggio 2 - correzione problemi gravi)")
        # Identifica le sotto-domande con problemi gravi (errore o contraddizione)
        sd_con_problemi_gravi = {
            p["sotto_domanda"] for p in problemi
            if p.get("tipo") in ("errore", "contraddizione")
        }
        if sd_con_problemi_gravi:
            # Filtra solo le risposte da rifare
            risposte_da_rifare = [
                r for r in risposte if r["sotto_domanda"] in sd_con_problemi_gravi
            ]
            researcher2_messages = [
                {"role": "system", "content": RESEARCHER_PROMPT},
                {"role": "user", "content": (
                    f"Domanda originale: {domanda}\n"
                    f"Sotto-domande da rifare (lo Skeptic ha trovato errori/contraddizioni):\n"
                    f"{[r['sotto_domanda'] for r in risposte_da_rifare]}\n\n"
                    f"Obiezioni dello Skeptic:\n{problemi}\n\n"
                    f"Contesto:\n{contesto}\n\n"
                    f"Rispondi SOLO per le sotto-domande indicate, nello stesso formato JSON."
                )}
            ]
            visual_office.emit("Researcher", "start", visual_office.START_TEXT["Researcher"])
            researcher2_out = _chiedi_json(chiama_modello, "Researcher", researcher2_messages, _con_lista("risposte"))
            visual_office.emit("Researcher", "end", "fatto")
            nuove_risposte = researcher2_out["risposte"]
            # Sostituisci quelle rifatte
            nuove_per_sd = {r["sotto_domanda"]: r for r in nuove_risposte}
            risposte = [
                nuove_per_sd.get(r["sotto_domanda"], r) for r in risposte
            ]

            # ---- SKEPTIC (secondo passaggio: verifica correzioni) ----
            log.info("Squad: Skeptic (passaggio 2 - verifica correzioni)")
            skeptic2_messages = [
                {"role": "system", "content": SKEPTIC_PROMPT},
                {"role": "user", "content": (
                    f"Domanda originale: {domanda}\n"
                    f"Risposte del Researcher (dopo correzione):\n"
                    f"{risposte}\n\n"
                    f"Contesto:\n{contesto}"
                )}
            ]
            visual_office.emit("Skeptic", "start", visual_office.START_TEXT["Skeptic"])
            skeptic2_out = _chiedi_json(chiama_modello, "Skeptic", skeptic2_messages, _con_lista("problemi"))
            visual_office.emit("Skeptic", "end", "fatto")
            problemi = skeptic2_out["problemi"]
            gravi = skeptic2_out.get("gravi", False)

    # ---- SYNTHESIZER ----
    log.info("Squad: Synthesizer")
    synthesizer_messages = [
        {"role": "system", "content": SYNTHESIZER_PROMPT},
        {"role": "user", "content": (
            f"Domanda originale: {domanda}\n"
            f"Risposte del Researcher (finali):\n{risposte}\n\n"
            f"Obiezioni dello Skeptic:\n{problemi}\n\n"
            f"Contesto:\n{contesto}"
        )}
    ]
    visual_office.emit("Synthesizer", "start", visual_office.START_TEXT["Synthesizer"])
    synthesizer_out = chiama_modello("Synthesizer", synthesizer_messages)
    visual_office.emit("Synthesizer", "end", "fatto")

    return {
        "planner": sotto_domande,
        "researcher": risposte,
        "skeptic": {"problemi": problemi, "gravi": gravi},
        "synthesizer": synthesizer_out,
        "final_answer": synthesizer_out,
    }

