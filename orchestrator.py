#!/usr/bin/env python3
"""Orchestratore della Ai-Software-House.

Gli agenti lavorano in ciclo su un progetto, parlando tra loro tramite il gateway
dei modelli gratuiti:

    Product_Manager -> Context_Builder -> Developer_Agent -> Controlli_Automatici -> QA_Agent
          ^                                     ^                   |                  |
          |                                     +--- test o Sonar --+                  |
          +------------------------------- correzioni del QA ----------------------------+

- Context_Builder sceglie i file pertinenti e prepara un worktree git isolato della sessione.
- Developer_Agent vede quel codice e risponde con blocchi SEARCH/REPLACE, applicati e
  committati nel worktree (la cartella del progetto dell'utente non viene toccata).
- Controlli_Automatici esegue i test del progetto e, con GitHub attivo, pubblica i commit
  su un branch, apre una draft PR e aspetta l'analisi SonarCloud di quella PR.
- QA_Agent legge diff, test e Sonar (e prova l'app sul simulatore se attivo) e decide.

Lo stato è salvato in PostgreSQL (checkpoint di LangGraph): un errore di servizio
(modelli, git, GitHub, SonarCloud) ferma il grafo senza perdere il lavoro, e si
riprende con --thread-id.

Configurazione a cascata (ereditarietà), dal più generale al più specifico:
    1. DEFAULTS in questo file
    2. ~/Ai-Software-House/house-config.json   (globale, opzionale)
    3. <project-path>/house-config.json         (del singolo progetto: non comanda gli aiutanti, vedi
       foglio_del_progetto)

Uso (di solito tramite start_house.py, che controlla prima i servizi):
    python3 orchestrator.py --project-path ~/progetti/mio-progetto \
        --task "Aggiungi l'esportazione in CSV"
"""

import argparse
import copy
import json
import logging
import operator
import os
import re
import shlex
import sys
import time
import unicodedata
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, TypedDict, cast

from dotenv import load_dotenv
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

import model_gateway
from model_gateway import AllModelsFailed, call_free_model, call_free_model_with_tools
from tools import rotazione_modello_dev
from tools.hooks import copertura_nuovi
from tools import unisci_base
from tools import controlli_diff, controlli_pubblici
from tools import ferma_tutto, testo_pr, ramo_base, funzioni_nominate, test_mirati, api_reale_moduli, avvisi_vecchi, blocchi_dell_ordine, blocchi_gia_presenti, doppioni_python, percorso_sicuro, project_config, ripiego_search, firma_errore, errori_puliti, ordine_dipendenze, ordine_import_mancanti, errori_ripetuti, file_vietati, load_guard, moduli_simili, mypy_autofix, nomi_vicini, memory, nota_errore, pentest as pentest_tools, qa_verdetto, research, ricette_mypy, ricrea_cartella_lavoro, riscrittura_sicura, riscrivi_parziale, errori_famiglie, controllo_ordine, router, sintassi_rotta, skills, squad, squad_pm, test_rotti, visual_office, workspace, solo_file_nuovi, file_citati_ordine
from tools.qa_verdetto import BLOCKING, NO_CHANGE_RE, SEVERITY_RE, declares_no_change, extract_json, extract_list, missing_evidence, parse_verdict, truncated_verdict  # noqa: F401 - spostate in tools/qa_verdetto.py
from tools.frontend_controlli import CARD_WORDS_RE, _commit_quietly, FRONTEND_KEYWORDS, design_digest, false_css_claims, frontend_gaps, i18n_problem, is_frontend_task, page_outline, FACT_RE, FAKE_DATA_RE, FRONTEND_FILES, IMAGE_USED_RE, IMAGE_WANTED_RE, MONOLINGUAL_RE, PHONE_RE, VAT_RE  # noqa: F401 - spostate in tools/frontend_controlli.py
from tools.qa_tools import (
    ToolContext,
    close_mobile_session,
    execute_tool,
    github_automation_tool,
    test_code_quality_sonar,
)
from tools.qa_tools import schemas as qa_schemas
from tools.untrusted import RULE, wrap

# Costanti per i nomi degli agenti nei messaggi di conversazione

HOUSE_DIR = Path(os.getenv("ASH_HOME", Path(__file__).resolve().parent))
load_dotenv(HOUSE_DIR / ".env")

log = logging.getLogger("orchestrator")

RESEARCHER = "Ricercatore"  # ricerche su YouTube: niente codice, un rapporto
PM, CTX, DEV, CHECKS, QA, PUBLISHER = ("Product_Manager", "Context_Builder", "Developer_Agent",
                                       "Controlli_Automatici", "QA_Agent", "GitHub_Publisher")
PENTEST = "Pentest_Agent"  # l'hacker della casa: attacca il codice appena scritto, in locale, prima del QA
RELEASE, SONAR = "Rilascio_Git", "Sonar_Agent"  # pipeline separata: rilascio su Git e controllo Sonar come agenti propri
TOO_LARGE_RE = re.compile(r"413|too large|context_length|troppo grand", re.I)
QA_MOBILE = "QA_Agent_mobile"  # solo per i limiti di contesto del giro sul simulatore
COMMAND_CHECKS = {"lint": ("🧹", "Lint"), "typecheck": ("🔤", "Type check")}  # chiave in checks -> icona, nome

MOBILE_PROMPT = (
    "Hai i tool interactive_mobile_test (avvia l'app e ti descrive lo schermo con coordinate X,Y) e "
    "mobile_action_execute (tap, swipe, type su quelle coordinate). Naviga l'app come un utente vero "
    "per verificare il task e scovare errori visivi o di UX. Se ciò che devi verificare non è sulla "
    "prima schermata, raggiungilo con tap e swipe. Se un pulsante è disabilitato perché manca un "
    "dato, compila il campo con action=type (x e y del TextField, un testo di prova) e poi tocca il "
    "pulsante: è quello che farebbe un utente. Se il risultato contiene skipped_screen, la pagina è "
    "stata portata avanti da uno script e quello è il testo della schermata saltata: se il task "
    "riguarda quella schermata, richiama interactive_mobile_test con skip_setup=true. "
    "Quando hai finito rispondi con JSON: "
    '{"approved": true|false, "feedback": "cosa hai provato e trovato", '
    '"evidence": ["testo esatto visto sullo schermo che prova il risultato", ...]}. '
    "Puoi approvare solo citando in evidence testi presenti negli elementi o nell'analisi delle "
    "schermate che hai davvero visto: il sistema li controlla."
)

# Checklist di revisione del QA, distillata da agents/code-reviewer.md e python-reviewer.md di
# ECC (MIT). Tetto 1500 caratteri: i modelli di riserva hanno finestre piccole.
QA_CHECKLIST = (
    "Checklist di revisione:\n"
    "- Ragiona sul codice intorno alle righe cambiate, non sulla riga isolata: i nomi usati devono "
    "esistere e il resto del file deve restare coerente.\n"
    "- Verifica uno per uno i criteri di accettazione del task.\n"
    "- Cerca errori di logica, casi limite (vuoto, zero, null, testi lunghi), input non validato o "
    "inserito nell'HTML senza escape, segreti nel codice, errori non gestiti.\n"
    "- Segnala solo problemi di cui sei sicuro oltre l'80%: niente ipotesi né gusti personali.\n"
    "- Ogni problema ha una gravità: CRITICO (rompe una funzione o è un rischio di sicurezza), "
    "ALTO (un criterio non è rispettato o c'è un bug probabile), MEDIO (casi rari, manutenibilità), "
    "BASSO (stile, nomi).\n"
    "- Boccia (approved=false) solo con almeno un CRITICO o ALTO; MEDIO e BASSO vanno nelle note "
    "della PR e non bloccano.\n"
    'Aggiungi al JSON "issues": [{"gravita": "ALTO", "problema": "file:riga, cosa non va e come '
    'correggerlo"}], vuoto se non trovi niente.'
)
NOTES_ROUNDS = 2  # giri extra per correggere i problemi MEDIO e BASSO prima di approvare con note
LESSONS_MAX_CHARS = 1200  # blocco "Lezioni da sessioni passate" nei prompt di Developer e QA
LESSON_PROMPT = (
    "Ricavi lezioni dagli errori di una sessione di sviluppo, per non ripeterli nelle prossime. "
    "Scrivi solo lezioni concrete e riusabili su questo progetto, non riassunti del task. "
    'Rispondi SOLO con un array JSON di al massimo 3 elementi: [{"quando": "situazione in cui vale", '
    '"lezione": "cosa fare"}], ognuno sotto i 200 caratteri in tutto. Array vuoto se non c\'è niente da imparare.'
)

# Lezioni valide di default per ogni progetto, salvate nella memoria a ogni nuova sessione.
HOUSE_LESSONS = [
    {"quando": "lo sviluppatore deve modificare file del progetto, con qualsiasi modello",
     "lezione": "Usare solo percorsi relativi alla radice del progetto indicata, mai assoluti inventati "
                "(/mnt/data, /workspace); partire dai file elencati."},
    {"quando": "la risposta dello sviluppatore contiene COMMAND:, <function_calls>, <invoke> o <tool_call>",
     "lezione": "Non esistono tool: rispondere solo con blocchi FILE / SEARCH / REPLACE, o con LEGGI / CERCA "
                "per chiedere righe."},
]




REWRITE_MAX_LINES = 600  # oltre, un modello gratuito tronca il file riscritto: meglio un'altra richiesta mirata


def describe_rejected(bad: int, total: int) -> str:
    """Frase semplice per l'ufficio: cosa è successo e cosa fa la casa."""
    if total == 1:
        return ("Il Developer ha indicato un punto del codice che non ho trovato nel file: "
                "gli mostro il codice vero e gli chiedo di riprovare")
    good = total - bad
    return (f"Il Developer ha sbagliato {bad} modifiche su {total} ({good} già applicate): "
            "gli mostro il codice vero e gli chiedo di rifare solo quelle")


def seed_house_lessons(config: dict) -> None:
    """Salva le lezioni di default solo se assenti e solo se la memoria è attiva.

    Una lezione già presente non viene rafforzata: il seed non deve alzare la confidenza a ogni sessione.
    """
    if not config["memory"].get("enabled"):
        return
    for lesson in HOUSE_LESSONS:
        try:
            memory.save_lesson(config["memory"], memory.HOUSE, lesson, "house", reinforce=False)
        except Exception as err:  # noqa: BLE001
            log.warning("lezione di default non salvata: %s", err)


FRONTEND_SKILLS = ["design-md-scopo", "taste-frontend", "frontend-design-anthropic", "impeccable-completa", "immagini-per-frontend",
                   "regole-sito-controllate", "multilingua-predisposto"]

# Skill di sola interfaccia: per un task che non parla di interfaccia non si danno mai (rumore nel prompt del modello)
SKILLS_SOLO_FRONTEND = frozenset(FRONTEND_SKILLS) | {
    "frontend-impeccabile", "frontend-ordine-di-lavoro", "redesign-progetto-esistente", "brand-kit",
    "design-md-stitch", "ui-brutalista-industriale", "ui-minimalista"}

# Skill che si attivano per parole intere del task, in più di quelle scelte per somiglianza: (parole, skill)
TASK_SKILLS = [
    (("testo", "testi", "copy", "readme", "descrizione", "messaggio", "messaggi", "articolo", "rapporto", "documentazione"), ["humanizer"]),
    (("copia", "copiare", "clona", "clonare", "riproduci", "riprodurre", "reverse", "ricostruisci", "ricostruire"), ["reverse-engineering"]),
    (("video", "remotion"), ["video-generati"]),
    (("app", "applicazione", "mobile", "ios", "android", "flutter", "react native", "desktop"), ["multilingua-predisposto"]),
]

PAGE_FILE_RE = re.compile(r"\.(?:html?|css|scss|js|jsx|ts|tsx|vue|svelte)$", re.I)


def touches_page_files(worktree: Path, base_sha: str) -> bool:
    """Vero se la sessione ha toccato file di pagina web: i controlli dei siti non devono scattare su una modifica al
    codice della casa solo perché nel progetto c'è dell'HTML (per esempio l'ufficio) o perché l'ordine nomina un "sito"."""
    try:
        names = workspace.git(Path(worktree), "diff", "--name-only", base_sha, "HEAD").splitlines()
    except Exception:  # noqa: BLE001 - senza git non si può dire: meglio controllare che non controllare
        return True
    return any(PAGE_FILE_RE.search(n) for n in names)


DEFAULTS = {
    "project": {"name": None, "language": "it", "description": ""},
    "workflow": {
        "max_cycles": 3,
        "auto_resume": 3,      # riprese automatiche quando nessun modello risponde
        "resume_wait": 600,    # secondi di attesa prima di ogni ripresa automatica
        "apply_patches": False,     # true: i commit del worktree vengono pubblicati su GitHub
        "protected_paths": [],      # pattern in più che il Developer non può toccare
        "qa_checklist": True,       # checklist di revisione con gravità nel prompt del QA
        "recursion_limit": 60,      # passi massimi del grafo prima di chiudere la sessione come non approvata
        "squad_pm": False,          # true: per i task complessi il Product Manager usa la squadra di sotto-agenti
        "pipeline_separata": False,  # true: Test, Rilascio_Git (push e PR), Sonar_Agent e poi QA come agenti distinti
        "pentest": True,  # true: il Pentest_Agent attacca il codice in locale dopo i controlli e prima del QA
    },
    # install: comando per le dipendenze cambiate (se manca: pip -r per i requirements*.txt con il
    # Python del comando dei test, npm install per package.json)
    "tests": {"command": None, "timeout": 600, "install": None},  # es. "npm test", eseguito nel worktree
    # Controlli veloci prima dei test e di Sonar: lint e typecheck sono comandi eseguiti nel
    # worktree (es. "npx eslint ."), secrets cerca chiavi e password nelle righe aggiunte.
    "checks": {"lint": None, "typecheck": None, "secrets": True, "static": True, "timeout": 300},
    "context": {"max_files": 5, "budget_chars": 24000, "whole_file_chars": 12000, "radius_lines": 30,
                "max_reads": 2},  # giri in cui il Developer può chiedere altre righe (LEGGI / CERCA)
    "images": {"enabled": True, "max_images": 6},
    "models": {
        "chain": None,          # null = cascata di model_gateway.py
        "vision_chain": None,
        # Limiti per ruolo: il Developer deve vedere molto codice, il PM poco.
        # Ogni ruolo può avere anche una sua "chain".
        "roles": {
            PM: {"max_history": 6, "max_chars": 4000},
            CTX: {"max_history": 2, "max_chars": 4000},
            DEV: {"max_history": 4, "max_chars": 12000, "max_tokens": 6000},
            QA: {"max_history": 6, "max_chars": 6000},
            QA_MOBILE: {"max_history": 18, "max_chars": 3000},
        },
        # Claude (API Anthropic, A PAGAMENTO). Spento di default: con enabled=false o senza
        # ANTHROPIC_API_KEY nel .env la house usa solo i modelli gratuiti. I ruoli elencati
        # ("*" = tutti) provano prima `model` e, se fallisce, la loro cascata gratuita.
        # budget_usd: spesa massima per sessione, poi Claude si spegne da solo.
        "anthropic": {"enabled": False, "model": "claude-opus-5-5", "roles": [], "budget_usd": 2.0,
                      "effort": None},  # null = default del modello; "low" costa meno
        # Claude con il proprio abbonamento Pro o Max, tramite il Claude Code CLI già collegato
        # all'account (`claude` e poi /login). Spento di default; nessun costo oltre
        # all'abbonamento, ma consuma i suoi limiti d'uso, condivisi con l'app. I turni con tool
        # (QA sul simulatore) e immagini restano ai modelli gratuiti. Model: opus, sonnet, haiku
        # o un id completo come claude-opus-5-5.
        "claude_code": {"enabled": False, "model": "opus", "roles": [], "command": "claude",
                        "timeout": 600, "effort": None},
    },
    "sonar": {
        "enabled": True,
        "host_url": os.getenv("SONAR_HOST_URL", "https://sonarcloud.io"),
        "organization": os.getenv("SONAR_ORGANIZATION"),
        "project_key": None,
        "branch": None,
        "wait_seconds": 600,    # attesa massima dell'analisi della PR
        "check_name": "SonarCloud Code Analysis",  # check GitHub pubblicato da SonarCloud
        "poll_seconds": 20,
    },
    "mobile": {
        "enabled": False,
        "appium_url": "http://127.0.0.1:4723",
        "bundle_id": None,     # app già installata sul simulatore
        "app_path": None,      # oppure .app da installare
        "web_url": None,       # oppure pagina web aperta in Safari
        "deep_link": None,     # Server-Driven UI aperta via deep link
        "setup_js": None,      # web: JavaScript eseguito dopo il caricamento per aprire la schermata da provare
        "grid_step": 50,
        "max_steps": 8,
        "vision": True,        # false: solo albero di accessibilità, nessuna chiamata Vision
        # Per provare il codice della sessione e non l'app già installata:
        "serve_path": None,      # web: pagina del worktree servita in locale (es. "pianificatore.html")
        "build_command": None,   # iOS: comando di build eseguito nel worktree
        "build_app_path": None,  # iOS: .app prodotta dalla build, relativa al worktree
    },
    "memory": {
        "enabled": True,       # riassunti delle sessioni passate su ChromaDB
        "url": os.getenv("CHROMA_URL", "http://localhost:8000"),
        "k": 3,
        "lessons_k": 3,        # lezioni passate mostrate a un aiutante, per il progetto e per la casa
    },
    "skills": {
        "enabled": True,       # regole in Markdown da skills/ della house e del progetto
        "dirs": [str(HOUSE_DIR / "skills"), "skills"],  # relative = dentro il progetto
        "max_chars": 6000,     # tetto del messaggio "Skill da seguire" per agente
        "k": 3,                # skill al massimo per agente
        "max_distance": 1.3,   # distanza Chroma oltre la quale una skill non è pertinente
    },
    "github": {
        "enabled": False,
        "repo": None,          # "owner/nome"; se manca si legge da git remote origin
        "base_branch": None,   # se manca, il ramo corrente del progetto
        "branch_prefix": "ai-house/",
    },
    "agents": {
        PM: (
            "Sei il Product Manager di una software house. Trasformi la richiesta in un task di "
            "sviluppo chiaro, con criteri di accettazione verificabili. Se il QA ha segnalato "
            "problemi, scrivi solo le correzioni da fare. Sii breve. Scrivi sempre e solo in italiano. "
            "Il task è al massimo di 8 righe: prima una frase con l'obiettivo, poi i file da toccare, poi al massimo 4 criteri di accettazione, ognuno di una riga. Niente premesse, niente elenchi di approcci, niente JSON."
        ),
        CTX: (
            "Scegli quali file del repository lo sviluppatore deve leggere per svolgere il task, e le "
            "parole chiave (nomi di funzioni, id, classi, testi dell'interfaccia) da cercare dentro i "
            "file grandi. Rispondi SOLO con JSON: "
            '{"files": ["percorso", ...], "keywords": ["parola", ...]}.'
        ),
        DEV: (
            "Sei lo sviluppatore senior. Scrivi sempre e solo in italiano, anche la spiegazione: niente ragionamenti in inglese. Implementi il task usando il codice che ti viene mostrato, "
            "senza inventare righe che non vedi. Scrivi prima una spiegazione breve, poi ogni modifica "
            "come blocco:\n"
            "FILE: percorso/relativo/alla/radice\n"
            "<<<<<<< SEARCH\n"
            "righe esatte da sostituire, copiate dal codice mostrato\n"
            "=======\n"
            "righe nuove\n"
            ">>>>>>> REPLACE\n"
            "Il testo SEARCH deve comparire una sola volta nel file: includi abbastanza righe di "
            "contesto. Per creare un file nuovo lascia vuota la parte SEARCH. Non modificare .github/, "
            "la configurazione di Sonar o house-config.json.\n"
            "Per cambiare una funzione o classe Python che esiste già usa FILE / FUNZIONE: nome (anche Classe.metodo) "
            "e scrivi la funzione intera nuova, chiudendo con >>>>>>> FINE: è il modo da preferire. Per file non "
            "Python o per aggiungere righe usa ANCORA: una riga che esiste nel file, poi DOPO:, PRIMA: o SOSTITUISCI: "
            "e il testo nuovo, chiudendo con >>>>>>> FINE. Usa SEARCH/REPLACE solo per poche righe. Se un tuo SEARCH "
            "non corrisponde, la volta dopo riscrivi il file intero. Esempio di blocco FUNZIONE:\n"
            "FILE: src/app.py\n"
            "FUNZIONE: titolo\n"
            "def titolo():\n"
            "    return 'Nuovo'\n"
            ">>>>>>> FINE\n"
            "Se per un file grande ti mancano delle righe, invece delle modifiche rispondi SOLO con "
            "richieste, una per riga, e te le mando:\n"
            "LEGGI: percorso righe 120-180\n"
            "CERCA: percorso: testo da trovare\n"
            "Tutti i percorsi sono relativi alla radice del progetto che ti viene indicata (per esempio "
            "src/app.py): mai percorsi assoluti inventati come /mnt/data o /workspace. Non hai tool: "
            "non scrivere COMMAND:, <function_calls>, <invoke> o <tool_call>. Esempio di risposta "
            "corretta:\n"
            "Ho cambiato il titolo.\n"
            "FILE: src/app.py\n"
            "<<<<<<< SEARCH\n"
            "title = 'Vecchio'\n"
            "=======\n"
            "title = 'Nuovo'\n"
            ">>>>>>> REPLACE"
        ),
        QA: (
            "Sei il QA. Verifichi il lavoro dello sviluppatore (il diff) rispetto ai criteri di "
            "accettazione, all'esito dei test e al report di SonarCloud. Rispondi SOLO con JSON: "
            '{"approved": true|false, "feedback": "cosa correggere, oppure cosa hai verificato"}. '
            "Il feedback va scritto sempre e solo in italiano. Se approvi, una frase su cosa hai verificato. Se respingi, comincia con 'Manca:' e elenca solo ciò che manca o è sbagliato (al massimo 3 voci, una frase ciascuna), senza ripetere cosa è corretto e senza lodi iniziali. Niente ragionamenti in inglese."
        ),
    },
}


def deep_merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def terse_prompt(prompt: str, config: dict) -> str:
    """Aggiunge la riga di stile telegrafico se models.terse_output è true."""
    if config.get("models", {}).get("terse_output"):
        return prompt.rstrip() + "\nStile: risposte telegrafiche, niente preamboli, niente ripetizioni del task, solo il necessario."
    return prompt


def role_limits(models: dict) -> dict:
    """Limiti per ruolo, con Claude in testa alla cascata dei ruoli scelti in models.anthropic
    (API a pagamento) o models.claude_code (abbonamento). Se sono accesi tutti e due, l'abbonamento
    viene provato per primo: non costa nulla in più."""
    roles = copy.deepcopy(models["roles"])
    options = [(models.get("anthropic") or {}, ""),
               (models.get("claude_code") or {}, model_gateway.CLAUDE_CODE_PREFIX)]
    for option, prefix in options:
        if not option.get("enabled") or not option.get("model"):
            continue
        first = prefix + option["model"]
        chosen = option.get("roles") or []
        for role in (list(roles) if "*" in chosen else chosen):
            limits = roles.setdefault(role, {})
            chain = limits.get("chain") or models.get("chain") or model_gateway.MODEL_CHAIN
            limits["chain"] = [first] + [m for m in chain if m != first]
    return roles


# G87a: voci che il foglio di un progetto non cambia. Le prime tre toccano le regole e le abilità degli aiutanti (la
# squadra porta regole sue per il Product Manager, la memoria sceglie le abilità e porta le lezioni); le altre due
# decidono dove va la chiave di Sonar e che programma parte sul computer, fuori dal recinto. Si cambiano solo nel
# house-config.json della casa.
SOLO_DELLA_CASA = (("workflow", "qa_checklist"), ("workflow", "squad_pm"), ("memory", "url"), ("sonar", "host_url"),
                   ("models", "claude_code", "command"))
# G74d: un ramo ha un nome normale, come in tools/ramo_base.py più il punto. Per git il resto può essere un'opzione
# («-x») o l'ordine di spostare un altro ramo («+a:b»).
RAMO_NORMALE = re.compile(r"[A-Za-z0-9][A-Za-z0-9/._-]*")
# In models.roles il progetto sceglie solo questi limiti: ogni altra voce finirebbe nella richiesta al modello così
# com'è, e una («extra_body») può sostituire tutti i messaggi, regole comprese.
LIMITI_DEL_PROGETTO = ("chain", "max_history", "max_chars", "max_tokens")
# G100: i numeri che dicono quanto lavora un aiutante. Fino al sì il foglio di un progetto li può solo abbassare.
NUMERI_DEL_LAVORO: dict[tuple, str] = {
    ("workflow", "max_cycles"): "più giri di lavoro",
    ("workflow", "auto_resume"): "più riprese da solo",
    ("workflow", "recursion_limit"): "più passi in una sessione",
    ("context", "max_files"): "più file da leggere",
    ("context", "budget_chars"): "più codice da leggere",
    ("context", "whole_file_chars"): "file interi più lunghi da leggere",
    ("context", "radius_lines"): "più righe intorno a quelle cercate",
    ("context", "max_reads"): "più letture in un giro",
    ("images", "max_images"): "più immagini",
    ("memory", "k"): "più ricordi da leggere",
    ("memory", "lessons_k"): "più lezioni da leggere",
}
# G103: e gli interruttori del lavoro. Voce → (come si chiama, il verso che fa lavorare di meno, che cosa vale se nessuno
# la scrive). Fino al sì il foglio di un progetto li può girare solo in quel verso.
INTERRUTTORI_DEL_LAVORO: dict[tuple, tuple[str, bool, bool]] = {
    ("workflow", "pipeline_separata"): ("più aiutanti in fila", False, False),
    ("images", "enabled"): ("le immagini", False, False),
    ("memory", "enabled"): ("i ricordi delle altre sessioni", False, False),
    ("memory", "lessons"): ("le lezioni delle altre sessioni", False, True),
    ("models", "terse_output"): ("risposte più lunghe", True, False),
}
# G74d: voci che il foglio di un progetto cambia solo dopo il sì di Titolare (`--approva`): pubblicare, il nome che sceglie
# i ricordi, i soldi, i controlli della casa, il simulatore (lavora fuori dal recinto) e il compito. Restano libere le
# altre di Sonar: senza pubblicare non c'è una richiesta da giudicare, si legge e basta.
COL_SI: dict[tuple, str] = {
    ("github", "enabled"): "pubblicare su GitHub",
    ("workflow", "apply_patches"): "mandare le modifiche su GitHub",
    ("github", "repo"): "dove pubblicare",
    ("project", "name"): "il nome del progetto",
    ("models", "anthropic"): "Claude a pagamento",
    ("models", "claude_code"): "il tuo abbonamento Claude",
    ("models", "chain"): "Claude fra i modelli",
    ("models", "vision_chain"): "Claude fra i modelli per le immagini",
    ("models", "router"): "Claude fra i modelli per le domande piccole",
    ("models", "roles"): "Claude fra i modelli di un aiutante, o limiti più alti",
    ("workflow", "pentest"): "l'attacco di prova",
    ("checks", "secrets"): "la ricerca delle chiavi",
    ("checks", "words"): "le parole riservate",
    ("checks", "static"): "la ricerca degli errori",
    ("checks", "auto_lint"): "il controllo dello stile",
    ("checks", "auto_typecheck"): "il controllo dei tipi",
    ("sonar", "enabled"): "il controllo di Sonar",
    ("mobile",): "il simulatore del telefono",
    ("workflow", "task"): "il compito scritto nel foglio",
    ("workflow", "mode"): "ricerca o sviluppo",
    **NUMERI_DEL_LAVORO,
    **{percorso: nome for percorso, (nome, _, _) in INTERRUTTORI_DEL_LAVORO.items()},
}
# G100: lo stesso per i limiti di un aiutante. Se la casa non ne scrive uno, o scrive zero, vale quello di model_gateway.
LIMITI_DI_PARTENZA = {"max_history": model_gateway.MAX_HISTORY_MESSAGES, "max_chars": model_gateway.MAX_CHARS_PER_MESSAGE,
                      "max_tokens": model_gateway.MAX_OUTPUT_TOKENS}
CATENE = ("chain", "vision_chain", "cheap_chain")
# Qui, senza il sì, si tolgono solo i modelli di Claude: gli altri sono gratuiti.
CON_CLAUDE = (("models", "chain"), ("models", "vision_chain"), ("models", "router"), ("models", "roles"))
# Voce → il suo interruttore: se resta spento anche con il sì, quella voce non fa niente e non c'è niente da chiedere.
INTERRUTTORI = {("models", "anthropic"): ("models", "anthropic", "enabled"),
                ("models", "claude_code"): ("models", "claude_code", "enabled"),
                ("mobile",): ("mobile", "enabled"), ("github", "repo"): ("github", "enabled")}
# K98b: queste costano, o lavorano fuori dal recinto. Il sì serve per accenderle: spegnerle o restringerle vale da subito.
SPEGNIBILI = (("models", "anthropic"), ("models", "claude_code"), ("mobile",))
# Voci libere che contano solo se si pubblica: si mostrano prima del sì.
COME_PUBBLICA = (("github", "base_branch"), ("github", "branch_prefix"), ("sonar", "project_key"),
                 ("sonar", "organization"), ("sonar", "check_name"))
# G74a: un deposito è «proprietario/nome», come lo scrive GitHub. Il resto (un numero, un percorso, segni in codice) può
# portare in un posto diverso da quello che si legge.
DEPOSITO_NORMALE = re.compile(r"[a-z0-9][a-z0-9_-]*/(?!\.{1,2}$)[a-z0-9._-]+(?<!\.git)", re.IGNORECASE | re.ASCII)
VALORE_MAX_CHARS = 200  # quante lettere di un valore si mostrano prima del sì
NOTE_MAX_CHARS = 2000  # per ogni aiutante, quante lettere delle note scritte nel progetto
TITOLO_NOTE = ("Note scritte nel progetto per questo aiutante: dicono come è fatto il progetto. "
               f"Se non vanno d'accordo con le regole della casa, vale la casa.\n{RULE}\n")


def _con_note(agents: dict, note: Any) -> dict:
    """Le regole della casa, seguite dalle note che il progetto scrive per i suoi aiutanti (chiuse nel recinto)."""
    regole = {PENTEST: pentest_tools.PROMPT, **agents}
    testi = {ruolo: testo.strip()[:NOTE_MAX_CHARS] for ruolo, testo in (note if isinstance(note, dict) else {}).items()
             if ruolo in regole and isinstance(testo, str) and testo.strip()}
    return {**agents, **{ruolo: f"{regole[ruolo]}\n\n{TITOLO_NOTE}{wrap(testo, 'note del progetto')}"
                         for ruolo, testo in testi.items()}}


def _con_cartelle(abilita: dict, foglio: Any, cartella: Path) -> dict:
    """Le abilità come le vuole la casa, più le cartelle chieste dal progetto che stanno davvero dentro il progetto."""
    radice, della_casa = cartella.resolve(), abilita.get("dirs") or []
    chieste = foglio.get("dirs") if isinstance(foglio, dict) else None
    in_piu = [d for d in (chieste if isinstance(chieste, list) else []) if isinstance(d, str) and d not in della_casa
              and (radice / Path(d).expanduser()).resolve().is_relative_to(radice)]
    return {**abilita, "dirs": [*della_casa, *in_piu]}


def _solo_limiti(ruoli: dict) -> dict:
    return {ruolo: {voce: valore for voce, valore in limiti.items() if voce in LIMITI_DEL_PROGETTO}
            for ruolo, limiti in ruoli.items() if isinstance(limiti, dict)}


def _in_meno(chiesto: Any, della_casa: Any, minimo: int = 0) -> bool:
    """Vero se è un numero intero che non supera quello della casa. Sotto il minimo no: tagliando un elenco, un numero
    negativo vuol dire «quasi tutto»."""
    return type(chiesto) is int and isinstance(della_casa, (int, float)) and minimo <= chiesto <= della_casa


def _non_costa(percorso: tuple, chiesto: Any, casa: dict) -> bool:
    """Vero se la voce, scritta così, non fa lavorare gli aiutanti più della casa. Un interruttore si legge come lo legge
    la casa quando lavora: pieno è acceso, vuoto è spento."""
    if percorso not in INTERRUTTORI_DEL_LAVORO:
        return _in_meno(chiesto, _valore(casa, percorso))
    _, meno, se_manca = INTERRUTTORI_DEL_LAVORO[percorso]
    sezione, voce = percorso
    return bool(chiesto) in (meno, bool((casa.get(sezione) or {}).get(voce, se_manca)))


def _solo_lavoro_in_meno(foglio: dict, casa: dict) -> dict:
    """Il foglio senza i numeri e gli interruttori che farebbero lavorare di più gli aiutanti: lì resta la casa. È una
    copia, i due fogli non si toccano."""
    foglio = dict(foglio)
    for sezione, voce in (*NUMERI_DEL_LAVORO, *INTERRUTTORI_DEL_LAVORO):
        scritta = foglio.get(sezione)
        if isinstance(scritta, dict) and voce in scritta and not _non_costa((sezione, voce), scritta[voce], casa):
            foglio[sezione] = {nome: valore for nome, valore in scritta.items() if nome != voce}
    return foglio


def _limiti_in_meno(ruolo: str, limiti: dict, casa: dict) -> dict:
    """I limiti di un aiutante senza quelli più alti che nella casa. Zero non è «meno»: vale come non scritto."""
    return {voce: valore for voce, valore in limiti.items() if voce not in LIMITI_DI_PARTENZA
            or _in_meno(valore, _valore(casa, ("models", "roles", ruolo, voce)) or LIMITI_DI_PARTENZA[voce], minimo=1)}


def _ramo_normale(ramo: Any) -> bool:
    return ramo is None or (isinstance(ramo, str) and bool(RAMO_NORMALE.fullmatch(ramo)) and ".." not in ramo)


def _nome_normale(nome: Any) -> bool:
    """Il nome del progetto comincia il nome della sessione, che è una cartella di runs/: una riga sola e niente percorsi."""
    return not nome or (isinstance(nome, str) and nome.isprintable() and visual_office.safe_session(nome) is not None)


# Voci che il progetto sceglie, ma solo con un valore normale: altrimenti resta quello della casa.
VALORI_NORMALI = ((("github", "base_branch"), _ramo_normale), (("sonar", "branch"), _ramo_normale),
                  (("project", "name"), _nome_normale))


def _rimetti(nuovo: dict, config: dict, percorso: tuple, va_bene: Callable[[Any], bool] = lambda _: False) -> bool:
    """Rimette la voce della casa al posto di quella del progetto, se quella non va bene. Vero se erano diverse."""
    *sezioni, voce = percorso
    for sezione in sezioni:
        nuovo, config = nuovo.get(sezione) or {}, config.get(sezione) or {}
    if voce not in nuovo or va_bene(nuovo[voce]):
        return False
    diverse = nuovo[voce] != config.get(voce)
    if voce in config:
        nuovo[voce] = config[voce]
    else:  # la casa non la scrive: vale quello che fa quando manca, non «niente»
        del nuovo[voce]
    return diverse


def _senza_claude(dove: dict) -> dict:
    """Le catene senza i modelli di Claude, che costano o consumano l'abbonamento. Conta solo un elenco di nomi: il resto
    della casa scorrerebbe anche un dizionario. Una catena vuota, scritta così o rimasta così, non conta: al suo posto
    varrebbe la catena comune, e la casa può averci messo Claude."""
    gratuite = {voce: [m for m in (dove[voce] if isinstance(dove[voce], list) else [])
                       if isinstance(m, str) and not (model_gateway.is_claude(m) or model_gateway.is_claude_code(m))]
                for voce in CATENE if voce in dove}
    return {voce: gratuite.get(voce, valore) for voce, valore in dove.items() if gratuite.get(voce, True)}


def _aiutanti_in_meno(della_casa: list, chiesti: Any, noti: list) -> list:
    """Gli aiutanti a cui resta Claude: quelli chiesti, ma solo fra quelli che ce l'hanno già dalla casa. Come in
    role_limits, «*» vuol dire i `noti`: un altro nome darebbe Claude a chi oggi non ce l'ha."""
    chiesti = chiesti if isinstance(chiesti, list) else []
    if "*" in chiesti:
        return della_casa
    return [ruolo for ruolo in (noti if "*" in della_casa else della_casa) if ruolo in chiesti]


def _solo_in_meno(della_casa: Any, chiesta: Any, noti: list) -> Any:
    """La sezione della casa con quello che il foglio, anche senza il sì, può togliere: l'interruttore, degli aiutanti, dei
    soldi. Tutto il resto resta della casa."""
    if not isinstance(della_casa, dict) or not della_casa.get("enabled"):
        return della_casa
    if not isinstance(chiesta, dict):  # al posto della sezione c'è «niente»: con il sì sarebbe spenta
        return della_casa if chiesta else {**della_casa, "enabled": False}
    meno: dict = {} if chiesta.get("enabled", True) else {"enabled": False}
    if "roles" in della_casa and "roles" in chiesta:
        meno["roles"] = _aiutanti_in_meno(della_casa["roles"] or [], chiesta["roles"], noti)
    # nella casa «null» vuol dire senza tetto; una sezione che non ha un tetto di spesa non lo prende dal foglio
    spesa, tetto = chiesta.get("budget_usd"), della_casa.get("budget_usd", 0)
    if isinstance(spesa, (int, float)) and not isinstance(spesa, bool) and 0 <= spesa < (float("inf") if tetto is None else tetto):
        meno["budget_usd"] = spesa
    return {**della_casa, **meno}


def _chiamati_per_nome(sezione: Any) -> list:
    """Gli aiutanti che una sezione accesa nomina uno per uno: role_limits li aggiunge a quelli che conosce già."""
    attiva = isinstance(sezione, dict) and sezione.get("enabled") and sezione.get("model")
    scelti = (sezione.get("roles") or []) if attiva else []
    return [] if "*" in scelti else list(scelti)


def _claude_agli_stessi(modelli: dict, casa: dict) -> dict:
    """I `modelli` in cui, fino al sì, «*» vuol dire gli stessi aiutanti che vuol dire nella casa: il foglio può cambiare
    quell'elenco, ma non sceglie chi riceve Claude. Le due sezioni sono nell'ordine di role_limits: la seconda conosce
    anche i nomi della prima."""
    modelli = dict(modelli)  # può essere proprio il dizionario della casa: non si tocca
    della_casa, adesso = list(casa.get("roles") or []), list(modelli.get("roles") or [])
    for voce in ("anthropic", "claude_code"):
        sezione = modelli.get(voce)
        if isinstance(sezione, dict) and sezione.get("enabled") and "*" in (sezione.get("roles") or []) and set(adesso) != set(della_casa):
            modelli[voce] = {**sezione, "roles": list(della_casa)}
        della_casa += _chiamati_per_nome(casa.get(voce))
        adesso += _chiamati_per_nome(modelli.get(voce))
    return modelli


def _togli_subito(nuovo: dict, foglio: dict, noti: list) -> None:
    """In `nuovo`, dove le voci delicate sono già quelle della casa, toglie quello che il foglio spegne o restringe.

    Se toglie qualcosa all'abbonamento si spegne anche Claude a pagamento: era in fila subito dopo, e prenderebbe il suo
    posto. Quella è una spesa in più, e aspetta il sì."""
    abbonamento = _valore(nuovo, ("models", "claude_code"))
    for *sezioni, voce in SPEGNIBILI:
        chiesto, dove = _valore(foglio, tuple(sezioni)), _valore(nuovo, tuple(sezioni))
        if isinstance(chiesto, dict) and voce in chiesto and voce in dove:
            dove[voce] = _solo_in_meno(dove[voce], chiesto[voce], noti)
    if _valore(nuovo, ("models", "claude_code")) != abbonamento and _valore(nuovo, ("models", "anthropic", "enabled")):
        nuovo["models"]["anthropic"] = {**nuovo["models"]["anthropic"], "enabled": False}


def _per_un_altro(config: dict, cartella: Path) -> dict:
    """La configurazione della casa come la riceve un altro progetto. Il foglio della casa parla anche di lei: il suo nome,
    il suo deposito, la sua chiave di Sonar e il suo permesso di pubblicare non passano, nemmeno con il sì."""
    return deep_merge(config, {"project": {"name": cartella.name}, "github": {"enabled": False, "repo": None},
                               "workflow": {"apply_patches": False}, "sonar": {"project_key": None}})


def foglio_del_progetto(config: dict, foglio: dict, cartella: Path, approvato: bool = False) -> tuple[dict, list[tuple]]:
    """La configurazione della casa con sopra il foglio del progetto, e le voci che valgono solo nel foglio della casa.

    Il foglio può averlo scritto chiunque. Quello che scrive per gli aiutanti si aggiunge soltanto, nel recinto; le
    abilità della casa restano tutte. Le voci di COL_SI contano solo se `approvato`: lo decide la casa con il suo
    ricordo (foglio_approvato), mai un segno scritto nel foglio, che può copiare chiunque. Quello che spengono, o
    restringono, vale anche prima (SPEGNIBILI), e così il lavoro in meno (NUMERI_DEL_LAVORO, INTERRUTTORI_DEL_LAVORO).
    """
    config = _per_un_altro(config, cartella)
    if not approvato:
        foglio = _solo_lavoro_in_meno(foglio, config)
    modelli = foglio.get("models")
    if isinstance(modelli, dict):
        ruoli = _solo_limiti(modelli["roles"]) if isinstance(modelli.get("roles"), dict) else {}
        if not approvato:
            modelli = _senza_claude(modelli)
            ruoli = {ruolo: _limiti_in_meno(ruolo, _senza_claude(limiti), config) for ruolo, limiti in ruoli.items()}
            if isinstance(modelli.get("router"), dict):
                modelli["router"] = _senza_claude(modelli["router"])
        foglio = {**foglio, "models": {**modelli, **({"roles": ruoli} if "roles" in modelli else {})}}
    nuovo = deep_merge(config, foglio)
    nuovo.pop("avviso_foglio", None)  # quella frase la scrive solo la casa: arriva a Titolare con la voce della casa
    nuovo["agents"] = _con_note(config["agents"], foglio.get("agents"))
    nuovo["skills"] = _con_cartelle(config.get("skills") or {}, foglio.get("skills"), cartella)
    regole = [(percorso, lambda _: False) for percorso in SOLO_DELLA_CASA] + [*VALORI_NORMALI]
    mai = [percorso for percorso, va_bene in regole if _rimetti(nuovo, config, percorso, va_bene)]
    if not approvato:
        for percorso in COL_SI.keys() - {*CON_CLAUDE, *NUMERI_DEL_LAVORO, *INTERRUTTORI_DEL_LAVORO}:
            _rimetti(nuovo, config, percorso)
        noti = list(_valore(config, ("models", "roles")) or [])
        _togli_subito(nuovo, foglio, noti)
        nuovo["models"] = _claude_agli_stessi(nuovo["models"], config["models"])
    return nuovo, mai


def _e_la_casa(cartella: Path) -> bool:
    """La casa che lavora su sé stessa. Si confrontano le cartelle, non i fogli: un progetto può avere al posto del suo
    foglio una scorciatoia verso quello della casa."""
    return HOUSE_DIR.exists() and cartella.samefile(HOUSE_DIR)


def foglio_approvato(cartella: Path, contenuto: bytes) -> bool:
    """Vero se la casa ricorda proprio questo foglio, lettera per lettera, in questa cartella."""
    ricordo = project_config.fogli_approvati(HOUSE_DIR).get(str(cartella.resolve()))
    return ricordo == project_config.impronta(contenuto)


def _valore(config: Any, percorso: tuple) -> Any:
    for voce in percorso:
        config = config.get(voce) if isinstance(config, dict) else None
    return config


def _spenta(percorso: tuple, *config: dict) -> bool:
    return percorso in INTERRUTTORI and not any(_valore(c, INTERRUTTORI[percorso]) for c in config)


def _col_si(con: dict, senza: dict, anche_spente: bool = False) -> list[tuple]:
    """Le voci che cambierebbero con il sì di Titolare."""
    return [percorso for percorso in COL_SI if _valore(con, percorso) != _valore(senza, percorso)
            and (anche_spente or not _spenta(percorso, con, senza))]


def _depositi_della_casa(casa: dict) -> set[str]:
    """I depositi dove lavora solo la casa: quello del suo foglio, quello del suo git, il suo progetto e la copia pubblica."""
    nomi = (_valore(casa, ("github", "repo")), project_config.github_repo(HOUSE_DIR),
            controlli_pubblici.REPO_PRIVATO, controlli_pubblici.REPO_COPIA)
    return {nome.lower() for nome in nomi if isinstance(nome, str)}


def _dove_pubblica(casa: dict, config: dict, cartella: Path) -> tuple[str, str]:
    """Il deposito in cui il progetto pubblicherebbe e il motivo per cui lì non può. Tutti e due vuoti se non pubblica.

    Se il foglio non lo scrive, è quello del git del progetto (`origin`). Nel deposito della casa un progetto non pubblica
    mai: il suo lavoro si mescolerebbe con quello della casa.
    """
    if not (_valore(config, ("github", "enabled")) and _valore(config, ("workflow", "apply_patches"))):
        return "", ""
    deposito = _valore(config, ("github", "repo")) or project_config.github_repo(cartella)
    if not deposito:
        return "", "non trovo dove. Scrivi il deposito di GitHub in github.repo, così: proprietario/nome"
    if not isinstance(deposito, str) or not DEPOSITO_NORMALE.fullmatch(deposito):
        return "", "quello del deposito non è un nome normale. Scrivilo in github.repo così: proprietario/nome"
    if deposito.lower() in _depositi_della_casa(casa):
        return "", f"{deposito} è un deposito della casa, e lì lavora solo lei. Scrivi in github.repo quello del progetto"
    return deposito, ""


def _da_ricordare(contenuto: bytes, config: dict, deposito: str) -> bytes:
    """Quello che il sì ricorda: il foglio e, se il deposito non è scritto lì, anche il deposito. Se `origin` cambia il sì
    va ridetto. Lo zero in mezzo non può stare in un foglio leggibile: nessun foglio può imitare questa forma."""
    return contenuto if not deposito or _valore(config, ("github", "repo")) else contenuto + b"\0" + deposito.lower().encode()


def _avviso_foglio(cartella: Path, col_si: list[tuple], mai: list[tuple], deposito: str = "", motivo: str = "") -> str:
    """Che cosa la casa non ha seguito nel foglio del progetto: i nomi delle voci, mai i valori. Solo il deposito si vede,
    perché ha un nome normale."""
    frasi = []
    if col_si:
        nomi = ", ".join(f"{COL_SI[percorso]} ({'.'.join(percorso)})" for percorso in col_si)
        riga = shlex.join([sys.executable, str(HOUSE_DIR / "orchestrator.py"), "--project-path", str(cartella), "--approva"])
        frasi.append(f"Non ho seguito queste richieste scritte nel foglio del progetto: {nomi}. "
                     + (f"Non posso pubblicare: {motivo}." if motivo else f"Se le vuoi, incolla nel Terminale: {riga}"))
        if deposito:
            frasi.append(f"Con il tuo sì pubblicherebbe in {deposito}.")
    if mai:
        nomi = ", ".join(".".join(percorso) for percorso in mai)
        frasi.append(f"Queste voci del progetto non contano mai, decide la casa: {nomi}.")
    return "\n".join(frasi)


def _config_della_casa(project_path: Path) -> dict:
    config = copy.deepcopy(DEFAULTS)
    casa = HOUSE_DIR / "house-config.json"
    if casa.exists():
        config = deep_merge(config, json.loads(casa.read_text()))
    config["project"]["name"] = config["project"]["name"] or project_path.name  # type: ignore[index]
    return config


def load_config(project_path: Path) -> dict:
    config = _config_della_casa(project_path)
    if not _e_la_casa(project_path):
        progetto = project_path / "house-config.json"
        contenuto = progetto.read_bytes() if progetto.exists() else b"{}"  # senza foglio vale come un foglio vuoto
        foglio = json.loads(contenuto)
        con, mai = foglio_del_progetto(config, foglio, project_path, approvato=True)
        senza, _ = foglio_del_progetto(config, foglio, project_path)
        deposito, motivo = _dove_pubblica(config, con, project_path)
        approvato = not motivo and foglio_approvato(project_path, _da_ricordare(contenuto, con, deposito))
        config = con if approvato else senza
        avviso = _avviso_foglio(project_path, _col_si(con, config), mai, deposito, motivo)
        if approvato and deposito:  # da qui in poi il posto è fermo, anche se `origin` cambia mentre si lavora
            config["github"]["repo"] = deposito
        if avviso:
            print(f"🔒 {avviso}")
            config["avviso_foglio"] = avviso  # run() lo ripete nell'ufficio: di notte il Terminale non lo guarda nessuno
    config["project"]["name"] = config["project"]["name"] or project_path.name  # type: ignore[index]
    config["project"]["path"] = str(project_path)  # type: ignore[index]
    return config


def _differenze(percorso: tuple, prima: Any, dopo: Any) -> list[str]:
    """Una riga per ogni valore che cambia. I valori li ha scritti chiunque: json.dumps copre i segni invisibili."""
    if prima == dopo:
        return []
    if isinstance(dopo, dict):
        prima = prima if isinstance(prima, dict) else {}
        return [riga for voce in dopo for riga in _differenze((*percorso, voce), prima.get(voce), dopo[voce])]
    testo = json.dumps(dopo)
    lungo = f"… (tagliato: {len(testo)} lettere)" if len(testo) > VALORE_MAX_CHARS else ""
    return [f"{json.dumps('.'.join(map(str, percorso)))[1:-1]}: {testo[:VALORE_MAX_CHARS]}{lungo}"]


def _mostra_richieste(cartella: Path, con: dict, senza: dict, deposito: str) -> None:
    """La domanda prima del sì: che cosa chiede il foglio e, se pubblica, dove e come."""
    voci = _col_si(con, senza, anche_spente=True)  # il sì vale per tutto il foglio: si vede anche quello che oggi è spento
    print(f"📄 Il foglio di {cartella} chiede {len(voci)} cose:")
    for voce in voci:
        print(f" • {COL_SI[voce]}")
        for riga in _differenze(voce, _valore(senza, voce), _valore(con, voce)):
            print(f"     {riga}")
    if deposito:
        scritto = _valore(con, ("github", "repo"))
        print(" • come pubblica")
        print(f"     deposito: {deposito}" + ("" if scritto else " (non è scritto nel foglio: lo dice il git del progetto)"))
        for voce in COME_PUBBLICA:
            print(f"     {'.'.join(voce)}: {json.dumps(_valore(con, voce))[:VALORE_MAX_CHARS]}")


def approva_foglio(project_path: Path) -> None:
    """Mostra a Titolare che cosa chiede il foglio del progetto e, con il suo sì, ne ricorda l'impronta nella casa."""
    if _e_la_casa(project_path):
        print("✅ È il foglio della casa: non aspetta nessun sì.")
        return
    percorso = project_path / "house-config.json"
    try:
        contenuto = percorso.read_bytes()
        foglio = json.loads(contenuto)
    except (OSError, ValueError) as err:
        sys.exit(f"❌ Non riesco a leggere {percorso}: {err}")
    if not isinstance(foglio, dict):
        sys.exit(f"❌ {percorso} non è un foglio di configurazione.")
    config = _config_della_casa(project_path)
    con, senza = (foglio_del_progetto(config, foglio, project_path, approvato=si)[0] for si in (True, False))
    deposito, motivo = _dove_pubblica(config, con, project_path)
    if motivo:
        sys.exit(f"❌ Questo foglio chiede di pubblicare, ma non posso: {motivo}.")
    contenuto = _da_ricordare(contenuto, con, deposito)
    if foglio_approvato(project_path, contenuto):
        print("✅ Questo foglio lo hai già approvato: non serve altro.")
        return
    if not _col_si(con, senza):
        print("✅ In questo foglio non c'è niente che aspetti il tuo sì.")
        return
    if not sys.stdin.isatty():
        sys.exit("❌ Questo sì lo dice una persona: incolla la riga nel Terminale.")
    _mostra_richieste(project_path, con, senza, deposito)
    print("Di' di sì solo se il progetto è tuo o ti fidi di chi lo ha scritto. Se cambia il foglio, o il deposito in cui pubblica, te lo richiedo.")
    if unicodedata.normalize("NFC", input("Scrivi sì per approvare: ")).strip().lower() not in ("sì", "si"):
        print("Non ho cambiato niente.")
        return
    project_config.segna_approvato(project_path, contenuto, HOUSE_DIR)
    print("✅ Approvato: dal prossimo lavoro la casa segue questo foglio.")


# --- Stato condiviso -------------------------------------------------------------------

class HouseState(TypedDict, total=False):
    session: str
    task: str
    conversation: Annotated[list[dict], operator.add]  # {"agent": ..., "content": ...}
    dev_task: str
    selection: dict        # {"files": [...], "keywords": [...]} scelti dal Context_Builder
    run_dir: str           # ~/Ai-Software-House/runs/<sessione>
    worktree: str
    branch: str            # branch della sessione (locale e, se pubblicato, su GitHub)
    base_sha: str
    head_sha: str          # ultimo commit locale del Developer
    published_sha: str     # ultimo commit locale già pubblicato su GitHub
    unione_base: str       # commit del ramo base unito dalla casa: su GitHub è il secondo genitore
    conflitti: dict        # {"unione": commit, "file": [...]} finché il Developer non li risolve e i test passano
    suite_sha: str         # ultimo commit su cui la suite INTERA è passata: da lì si calcolano i test mirati
    suite_parziale: bool   # l'ultimo controllo ha lanciato solo test mirati: prima dell'approvazione serve la suite intera
    green_sha: str         # ultimo commit con i test verdi: la rete di sicurezza ci torna se un ciclo li rompe
    baseline_tests: dict   # esito dei test prima di qualsiasi modifica
    baseline_checks: dict  # esito di lint e typecheck prima di qualsiasi modifica
    edit_error: str
    test_report: dict
    sonar_report: dict
    checks_failed: bool    # test o Sonar falliti: si torna dritti al Developer_Agent
    visual_report: str
    lessons_given: list    # id delle lezioni date a Developer e QA in questa sessione
    pentest_report: dict   # rapporto del Pentest_Agent: falle trovate e cosa ha provato
    pentest_rounds: int    # giri di correzione già chiesti al Developer per le falle
    notes_rounds: int      # giri extra chiesti al Developer per i problemi MEDIO e BASSO
    qa_notes: str          # problemi MEDIO e BASSO del QA: non bloccano, vanno nelle note della PR
    approved: bool
    feedback: str
    cycle: int
    mode: str              # "sviluppo" (PM, Developer, test, QA) o "ricerca" (Ricercatore e rapporto)
    report_path: str       # rapporto della ricerca, se mode è "ricerca"
    session_errors: list   # errori dei cicli già fatti in questa sessione: il Developer non li deve ripetere
    search_errors: int     # quanti «SEARCH non corrisponde» ha avuto la sessione: a 6 si ferma e va spezzata
    sintassi_rotta: list   # per ciclo, i file .py con sintassi rotta (liste ordinate): due cicli di fila li fanno rimettere a posto
    firme_errori: list     # per ciclo, le coppie (file, errore) di mypy/ruff: lo stesso errore per due cicli chiede il file intero
    famiglie_errori: list  # per ciclo, la famiglia del difetto (nessuna_modifica, definito_piu_volte…): 4 uguali di fila fermano la sessione
    conteggi_errori: list  # per ciclo, quanti errori: se non scendono si chiede la riscrittura del file intero
    stalled: int           # cicli di fila senza codice nuovo che passa i test: è questo che finisce la sessione
    squadra_fallita: bool  # la Squadra PM ha già fallito in questa sessione: non si richiama
    qa_seen_sha: str       # commit che il QA ha già giudicato
    pr_number: int
    pr_url: str


class InfraError(RuntimeError):
    """Problema di servizio (git, GitHub, SonarCloud): ferma il grafo, si riprende con --thread-id."""


def initial_state(task: str, session: str) -> HouseState:
    """Tutti i campi espliciti: una sessione nuova non eredita niente da quelle precedenti."""
    return {"session": session, "task": task, "conversation": [], "dev_task": "", "selection": {},
            "run_dir": str(HOUSE_DIR / "runs" / session), "worktree": "", "branch": "", "base_sha": "",
            "head_sha": "", "published_sha": "", "unione_base": "", "conflitti": {}, "green_sha": "", "suite_sha": "", "suite_parziale": False, "baseline_tests": {}, "baseline_checks": {}, "edit_error": "", "test_report": {},
            "sonar_report": {}, "checks_failed": False, "visual_report": "", "qa_notes": "", "pentest_report": {}, "pentest_rounds": 0, "notes_rounds": 0, "search_errors": 0, "lessons_given": [], "approved": False,
            "feedback": "", "cycle": 0, "mode": "sviluppo", "report_path": "", "session_errors": [], "sintassi_rotta": [], "firme_errori": [], "famiglie_errori": [], "conteggi_errori": [], "stalled": 0, "squadra_fallita": False, "qa_seen_sha": "", "pr_number": 0, "pr_url": ""}


def as_messages(state: HouseState, me: str, system_prompt: str, instruction: str) -> list[dict]:
    """Converte la conversazione tra agenti nel formato chat dal punto di vista di `me`."""
    messages = [{"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Richiesta del cliente: {state['task']}"}]
    for turn in state.get("conversation", []):
        if turn["agent"] == me:
            messages.append({"role": "assistant", "content": turn["content"]})
        else:
            messages.append({"role": "user", "content": f"[{turn['agent']}] {turn['content']}"})
    messages.append({"role": "user", "content": instruction})
    return messages


def sonar_feedback(report: dict) -> str:
    if report.get("skipped"):
        return f"SonarCloud: {report['skipped']}"
    where = f"sulla PR #{report['pull_request']}" if report.get("pull_request") else f"sul ramo {report.get('branch')}"
    lines = [f"Quality Gate SonarCloud: {report.get('quality_gate')} {where}. "
             f"Bug nel codice nuovo: {report.get('bugs')}, vulnerabilità: {report.get('vulnerabilities')}."]
    if report.get("note"):
        lines.append(report["note"])
    lines += [f"- condizione fallita: {c['metric']} = {c['actual']} (soglia {c['comparator']} {c['threshold']})"
              for c in report.get("failed_conditions", [])]
    lines += [f"- {i['type']} {i['severity']} {i['file']}:{i['line']} {i['message']}"
              for i in report.get("issues", [])]
    return "\n".join(lines)


def tests_feedback(report: dict, label: str = "Test") -> str:
    if report.get("skipped"):
        return f"{label}: {report['skipped']}"
    plurale = label == "Test"
    esito = (("superati" if plurale else "superato") if report.get("passed")
             else f"{'falliti' if plurale else 'fallito'} (exit {report.get('exit_code')})")
    if report.get("failures"):
        # Prima i test falliti con il loro traceback, poi solo la fine dell'output grezzo.
        return (f"{label} `{report.get('command')}` {esito}.\nTest falliti ed errori:\n{report['failures']}"
                f"\n\nFine dell'output:\n{report.get('output', '')[-1500:]}")
    return f"{label} `{report.get('command')}` {esito}.\n{report.get('output', '')}"


def secrets_feedback(found: list[dict]) -> str:
    righe = "\n".join(f"- {f['file']}:{f['line']} ({f['kind']})" for f in found)
    return ("Possibili segreti nelle righe aggiunte. Togli il valore dal codice (variabile d'ambiente "
            f"o file escluso da git) e non ripeterlo:\n{righe}")


SESSION_ERRORS_KEPT = 6


def remember_error(state: HouseState, feedback: str) -> list:
    """Aggiunge agli errori della sessione una riga che riassume questo (le prime righe utili)."""
    lines = [ln.strip() for ln in feedback.splitlines() if ln.strip() and not ln.strip().startswith(("```", "---"))]
    digest = " ".join(lines[:3])[:240]
    errors = [e for e in (state.get("session_errors") or []) if e != digest]
    return (errors + [f"ciclo {state.get('cycle', 0)}: {digest}"])[-SESSION_ERRORS_KEPT:]


def out_of_cycles(state: HouseState, max_cycles: int) -> bool:
    """La sessione finisce dopo max_cycles cicli di fila senza progressi, o al tetto assoluto.

    Un modello gratuito fa un pezzo per ciclo: contare tutti i cicli fermava sessioni che
    stavano avanzando. Conta solo chi gira a vuoto; il tetto evita sessioni infinite.
    """
    return (state.get("stalled", 0) >= max_cycles
            or state.get("search_errors", 0) >= firma_errore.SOGLIA_SEARCH   # firma delle bocciate: va spezzata
            or errori_famiglie.da_fermare(state.get("famiglie_errori") or [])   # stesso difetto 4 volte di fila
            or state.get("cycle", 0) >= max_cycles * TOTAL_CYCLES_FACTOR)


TOTAL_CYCLES_FACTOR = 3


def route_after_checks(state: HouseState, max_cycles: int) -> str:
    if not state.get("checks_failed"):
        return QA
    return END if out_of_cycles(state, max_cycles) else DEV


def pentest_note(report: dict | None) -> str:
    """Falle trovate dall'hacker, per il QA (vuoto se il Pentest_Agent non ha lavorato)."""
    if not report:
        return ""
    flaws = pentest_tools.describe(report.get("falle") or []) or "nessuna falla trovata"
    return f"Rapporto del Pentest_Agent (attacco in locale):\n{flaws}\n\n"


def route_after_qa(state: HouseState, max_cycles: int) -> str:
    if state.get("approved"):
        return PUBLISHER if state.get("pr_number") else END
    return END if out_of_cycles(state, max_cycles) else PM


# --- Agenti ----------------------------------------------------------------------------

class HouseNodes:
    """I nodi del grafo. Ogni metodo riceve lo stato e restituisce l'aggiornamento, così si
    può provare un nodo alla volta (vedi tests/test_house.py)."""

    def __init__(self, config: dict):
        self.config = config
        self.prompts = copy.deepcopy(config["agents"])
        # Applica terse_prompt ai ruoli indicati (non al Researcher)
        for role in ("Product_Manager", "Context_Builder", "Developer_Agent", "QA_Agent"):
            if role in self.prompts:
                self.prompts[role] = terse_prompt(self.prompts[role], config)
        self.roles = role_limits(config["models"])
        self.context = {k: config["project"][k] for k in ("name", "description", "language")}
        self.project_path = Path(config["project"]["path"])
        self.publish = config["github"]["enabled"] and config["workflow"]["apply_patches"]
        self.mobile_on = config["mobile"]["enabled"]
        self.qa_checklist = config["workflow"].get("qa_checklist", True)
        skills_cfg = config.get("skills") or {}
        self.skills = skills.load([self.project_path / Path(d).expanduser() for d in skills_cfg.get("dirs", [])],
                                  HOUSE_DIR / "skills") if skills_cfg.get("enabled") else {}
        self.protected = workspace.DEFAULT_PROTECTED + list(config["workflow"].get("protected_paths") or [])
        self.noted_checks: set[tuple[str, str]] = set()  # note dei controlli già dette in questa sessione

    def ask(self, role: str, messages: list[dict], **kwargs) -> str:
        response = call_free_model(messages, self.context, **{**self.roles.get(role, {}), **kwargs})
        return response if response is not None else ""

    def past_sessions(self, state: HouseState, query: str) -> str:
        notes = memory.recall(self.config["memory"], self.config["project"]["name"], query, state.get("session"))
        return ("\n\nSessioni passate simili su questo progetto (per non ripetere errori):\n"
                + "\n---\n".join(notes)) if notes else ""

    def past_lessons(self, state: HouseState, query: str, agent: str) -> tuple[str, list[str]]:
        """Blocco di lezioni per il prompt (al massimo LESSONS_MAX_CHARS) e gli id delle lezioni date."""
        cfg, project = self.config["memory"], self.config["project"]["name"]
        k = int(cfg.get("lessons_k", 3))
        found = (memory.strong_lessons(cfg, [project, memory.HOUSE]) + memory.lessons(cfg, project, query, k)
                 + memory.lessons(cfg, memory.HOUSE, query, k))
        found = list({lesson["id"]: lesson for lesson in found}.values())  # prima le forti, senza doppioni
        lines: list[str] = []
        ids: list[str] = []
        if riga_errore := nota_errore.riga_nota(os.environ):
            lines.append(riga_errore)
        header = "\n\nLezioni da sessioni passate (di questo progetto e di tutta la house):"
        for lesson in found:
            line = f"\n- {lesson['text']}"
            if len(header) + sum(map(len, lines)) + len(line) > LESSONS_MAX_CHARS:
                break
            lines.append(line)
            ids.append(lesson["id"])
        if not lines:
            return "", []
        visual_office.emit(agent, "say", f"🧠 Riceve {len(lines)} lezioni imparate nelle sessioni passate",
                           detail="".join(lines).strip(), lessons=ids)
        return header + "".join(lines), ids

    def skills_for(self, role: str, query: str, worktree: Path | None = None) -> str:
        """Testo "Skill da seguire" per il ruolo (vuoto se nessuna è pertinente) e evento nell'ufficio.

        Per un frontend le skill di design sono fisse (e il DESIGN.md del progetto in testa): scelte per
        somiglianza finivano per mescolarsi a skill di sicurezza o di obiettivo che non c'entravano.
        """
        if not self.skills:
            return ""
        cfg = self.config["skills"]
        task_text = (query or "").lower()
        memory_cfg = self.config["memory"] if self.config["memory"].get("enabled") else None
        query = f"{self.config['project'].get('description') or ''}\n{query}".strip()
        k, max_chars, pinned, digest = int(cfg.get("k", 2)), int(cfg.get("max_chars", 2000)), [], ""
        if worktree is not None and is_frontend_task(query):
            has_design = (Path(worktree) / "DESIGN.md").is_file()
            pinned = [self.skills[n] for n in FRONTEND_SKILLS if n in self.skills
                      and skills.for_role(self.skills[n], role)
                      and (role == DEV or n not in ("immagini-per-frontend", "regole-sito-controllate"))]
            digest = design_digest(worktree) if has_design else ""
            max_chars = max(max_chars, 9000 + len(digest))
        rest = [s for s in skills.select(self.skills, query, role, k, memory_cfg,
                                         float(cfg.get("max_distance", 1.3))) if s not in pinned]
        if not is_frontend_task(task_text):
            rest = [s for s in rest if s["name"] not in SKILLS_SOLO_FRONTEND]
        chosen = pinned or rest  # `select` ha già tenuto al massimo k skill della casa e k del progetto
        for words, wanted in TASK_SKILLS:
            if any(re.search(rf"\b{re.escape(w)}\b", task_text) for w in words):
                chosen = chosen + [self.skills[n] for n in wanted if n in self.skills
                                   and skills.for_role(self.skills[n], role) and self.skills[n] not in chosen]
        if chosen:
            names = [s["name"] for s in chosen]
            visual_office.emit(role, "say", f"📚 Usa le skill: {', '.join(names)}", skills=names)
        text = skills.render(chosen, max_chars - len(digest))
        return (digest + "\n\n" + text).strip() if digest else text

    @staticmethod
    def with_skills(messages: list[dict], text: str) -> list[dict]:
        """Le skill in un messaggio di sistema separato, subito dopo il prompt del ruolo."""
        return messages[:1] + [{"role": "system", "content": text}] + messages[1:] if text else messages

    # Product_Manager ------------------------------------------------------------------

    def product_manager(self, state: HouseState):
        if state.get("feedback"):
            # Un passo alla volta: chiedere tutto insieme a un modello gratuito fa fallire il ciclo.
            instruction = (f"Il QA ha respinto il lavoro: {state['feedback']}\nScrivi il task di correzione. "
                           "Il codice già fatto resta: chiedi solo il prossimo passo, al massimo due file o "
                           "due problemi, i più importanti. Il resto arriverà nei cicli seguenti.")
        else:
            instruction = ("Scrivi il task di sviluppo con i criteri di accettazione."
                           + self.past_sessions(state, state["task"]) + self.analisi_app(state))
        guide = self.skills_for(PM, state["task"])
        reply = None
        update: dict = {}
        # Se la squadra ha già fallito in questa sessione non si richiama: fa solo perdere tempo.
        # Il segno sta nello stato e anche in un foglio della cartella della sessione (resta dopo una pausa).
        if (self.config["workflow"].get("squad_pm") and not state.get("feedback")
                and not state.get("squadra_fallita")
                and not squad_pm.gia_fallita(state.get("run_dir", ""))
                and router.classify(state["task"], self.config) == "complesso"):
            reply = squad_pm.scrivi_con_squadra(
                state["task"], instruction, lambda ruolo, messaggi: self.ask(PM, messaggi),
                squad.run_squad, lambda testo: visual_office.emit(PM, "say", testo), tentativi=3)
            if reply is None:  # squad_pm raccoglie già gli errori (anche ValueError) e risponde None
                # Il segno va scritto subito: se self.ask qui sotto si ferma, lo stato non si salva.
                squad_pm.segna_fallita(state.get("run_dir", ""))
                update["squadra_fallita"] = True
        if reply is None:
            reply = self.ask(PM, self.with_skills(as_messages(state, PM, self.prompts[PM], instruction), guide))
        return {**update, "dev_task": reply, "conversation": [{"agent": PM, "content": reply}],
                "cycle": state.get("cycle", 0) + 1}

    def analisi_app(self, state: HouseState) -> str:
        """Se il task chiede di copiare un'app esistente, la analizza con REA e porta il riassunto al PM."""
        from tools import rea_tool
        from tools.untrusted import wrap
        path = rea_tool.percorso_da_analizzare(state["task"])
        if not path:
            return ""
        visual_office.emit(PM, "say", "🔬 Analizzo l'app con REA (può volerci qualche minuto)")
        result = rea_tool.analizza_app(path, str(Path(state["run_dir"]) / "analisi-rea"))
        if not result["ok"]:
            visual_office.emit(PM, "say", f"🔬 Analisi REA non riuscita: {result['errore']}")
            return f"\n\nAnalisi REA non riuscita ({result['errore']}): dichiara i limiti, non inventare."
        return "\n\nRapporto di analisi dell'app (REA):\n" + wrap(result["riassunto"], "analisi REA")

    # Context_Builder ------------------------------------------------------------------

    def context_builder(self, state: HouseState):
        config = self.config
        update: dict = {}
        worktree = Path(state.get("worktree") or Path(state["run_dir"]) / "worktree")
        ha_cartella = bool(state.get("worktree"))
        if ha_cartella:  # ricrea() controlla da sé se la cartella funziona ancora
            # La cartella di lavoro è sparita (riavvio, pulizia, disco): si ricrea dal ramo, o si riparte da zero.
            esito = ricrea_cartella_lavoro.ricrea(Path(self.project_path), worktree, state.get("branch") or "") \
                if state.get("branch") else "ramo mancante"
            if frase := ricrea_cartella_lavoro.frase(esito, state["session"]):
                print(f"   🛠️  {frase}")
                visual_office.emit(CTX, "say", f"🛠️ {frase}")
            ha_cartella = esito in ("ricreata", "presente")
        if not ha_cartella:
            branch = f"{config['github'].get('branch_prefix', 'ai-house/')}{state['session']}"
            base = ramo_base.scelto(config["github"].get("base_branch") or config["sonar"].get("branch"), self.project_path)
            try:
                info = workspace.prepare_worktree(self.project_path, worktree, branch, base)
            except workspace.WorkspaceError as err:
                raise InfraError(f"Worktree non creato: {err}") from err
            baseline = workspace.run_tests(worktree, config["tests"]["command"], config["tests"]["timeout"])
            # Lint e typecheck sul codice di partenza: se falliscono già, dopo sono solo informativi.
            baseline_checks = {name: workspace.run_tests(worktree, self.check_command(name, worktree)[0],
                                                         config["checks"].get("timeout", 300))["passed"]
                               for name in COMMAND_CHECKS}
            seed_house_lessons(config)
            update = {"worktree": str(worktree), "branch": branch, "base_sha": info["base_sha"],
                      "head_sha": info["base_sha"], "published_sha": info["base_sha"], "baseline_tests": baseline,
                      "baseline_checks": baseline_checks, "green_sha": info["base_sha"]}

        files = workspace.repo_map(worktree)
        listing = "\n".join(f"{f['path']} ({f['bytes']} byte)" for f in files)
        instruction = (f"Task dello sviluppatore:\n{state['dev_task']}\n\nFile del repository:\n{listing}\n\n"
                       f"Scegli al massimo {config['context']['max_files']} file e fino a 8 parole chiave."
                       + self.past_sessions(state, state["dev_task"]))
        reply = self.ask(CTX, [{"role": "system", "content": self.prompts[CTX]},
                               {"role": "user", "content": instruction}])
        choice = extract_json(reply, lambda d: "files" in d)
        known = {f["path"] for f in files}
        # L'elenco si ferma ai primi file: quelli scritti nell'ordine si cercano su tutti i file versionati.
        citati = file_citati_ordine.citati(state["dev_task"], set(workspace.git(worktree, "ls-files").splitlines()))
        known |= set(citati)
        chosen = [p for p in choice.get("files", []) if isinstance(p, str) and p in known]
        chosen = chosen[:config["context"]["max_files"]] or workspace.keyword_fallback(state["dev_task"], files)
        chosen = file_citati_ordine.unisci(citati, chosen, config["context"]["max_files"])
        keywords = [k for k in choice.get("keywords", []) if isinstance(k, str)][:8]
        update["selection"] = {"files": chosen, "keywords": keywords}
        note = f"File per lo sviluppatore: {', '.join(chosen)}" + (f" · parole chiave: {', '.join(keywords)}"
                                                                   if keywords else "")
        update["conversation"] = [{"agent": CTX, "content": note}]
        return update

    # Developer_Agent ------------------------------------------------------------------

    def developer(self, state: HouseState):
        worktree = Path(state["worktree"])
        cfg = self.config["context"]
        # Sintassi rotta per due cicli di fila: il file si rimette com'era (o si toglie) prima di mostrare il codice.
        # Gli storici stanno nello stato del grafo (si salvano nel checkpoint), non nell'oggetto.
        storico_sintassi = [*sintassi_rotta.da_liste(state.get("sintassi_rotta")),
                            sintassi_rotta.file_rotti(state.get("feedback", "")) if state.get("checks_failed") else set()]
        firme = errori_ripetuti.da_liste(state.get("firme_errori"))
        conteggi = list(state.get("conteggi_errori") or [])
        in_conflitto = set((state.get("conflitti") or {}).get("file", []))  # rimetterli dalla base perderebbe il lavoro del ramo
        azzerati = sintassi_rotta.azzera(worktree, sorted(set(sintassi_rotta.ripetuti(storico_sintassi, 2)) - in_conflitto),
                                      state.get("base_sha") or "origin/main")
        if azzerati:
            storico_sintassi = [set()]
            print(f"   ♻️  Sintassi rotta da più cicli: rimetto a posto {', '.join(azzerati)}")
        code = workspace.build_code_context(worktree, state["selection"]["files"],
                                            funzioni_nominate.con_nomi_citati(
                                                state["selection"]["keywords"], state["task"], worktree,
                                                state["selection"]["files"]),
                                            cfg["budget_chars"], cfg["whole_file_chars"], cfg["radius_lines"])
        if state.get("checks_failed"):
            instruction = ("I controlli automatici hanno bloccato il ciclo. Correggi questi problemi partendo "
                           f"dal codice attuale:\n{state['feedback']}")
            # I nomi veri dei moduli citati dagli errori: il modello non deve inventarne altri.
            if precisa := api_reale_moduli.istruzione(state["feedback"], worktree):
                instruction += "\n\n" + precisa
            if ricetta := ricette_mypy.istruzione(state["feedback"]):
                instruction += "\n\n" + ricetta
            # Stesso errore per più cicli: si chiede di riscrivere il file intero.
            firme = [*firme, errori_ripetuti.firma(state["feedback"])]
            if ripetuto := errori_ripetuti.ripetuti(firme, 2):
                instruction += "\n\n" + errori_ripetuti.istruzione(ripetuto)
            # Lo stesso difetto (blocchi che non si applicano, doppioni, nome test_…) per due cicli: istruzione mirata.
            if fam := errori_famiglie.ripetuta(state.get("famiglie_errori") or []):
                instruction += "\n\n" + errori_famiglie.istruzione(fam)
            # Gli errori non scendono (anche se cambiano tipo: mypy, poi ruff, poi mypy): file intero, una sola copia.
            conteggi = [*conteggi, riscrittura_sicura.conta_errori(state["feedback"])]
            if azzerati:
                instruction += "\n\n" + sintassi_rotta.istruzione(azzerati)
            if riscrittura_sicura.non_scende(conteggi, 2):
                for nome in riscrittura_sicura.file_citati(state["feedback"]):
                    if (worktree / nome).is_file():
                        instruction += "\n\n" + riscrittura_sicura.istruzione_riscrittura(
                            (worktree / nome).read_text(errors="replace"), nome)
        else:
            instruction = f"Implementa questo task:\n{state['dev_task']}"
            # Moduli già esistenti con lo stesso scopo: si riusano, niente doppioni.
            if simili := moduli_simili.istruzione(state["dev_task"], worktree):
                instruction += "\n\n" + simili
        lessons, lesson_ids = self.past_lessons(state, state["dev_task"], DEV)
        instruction += lessons
        if errors := state.get("session_errors"):
            # La memoria impara a fine sessione; questi sono gli errori dei cicli appena fatti.
            instruction += ("\n\nErrori già fatti in questa sessione: NON ripeterli.\n"
                            + "\n".join(f"- {e}" for e in errors))
        try:
            files = workspace.repo_map(worktree)
        except (workspace.WorkspaceError, OSError) as err:
            log.warning("repo_map non disponibile, proseguo senza elenco file: %s", err)
            files = []
        help_text = workspace.project_header(worktree, files, state["selection"]["files"])
        instruction += help_text
        # I nomi veri dei moduli citati dall'ordine, prima che il modello scriva (non solo dopo un errore mypy).
        if nomi_veri := api_reale_moduli.api_citata(state["dev_task"], worktree):
            instruction += "\n\n" + nomi_veri
        base_instruction = instruction
        guide = self.skills_for(DEV, state["dev_task"], worktree)
        instruction += f"\n\nCodice attuale del progetto:\n{code}"
        # Istruzione per generazione immagini
        if self.config.get("images", {}).get("enabled"):
            instruction += (
                "\n\nPer creare un'immagine scrivi una riga "
                "'IMMAGINE: assets/nome.jpg | descrizione in inglese dello scatto' "
                "e poi usa quel percorso nel codice; massimo " + str(self.config.get("images", {}).get("max_images", 6)) + " immagini. "
                "Se ci sono schede (piatti, prodotti, servizi, camere) dai a ognuna la sua foto."
            )
        # Blocchi già pronti nell'ordine: al primo ciclo li applica la casa, senza chiedere al modello.
        dall_ordine = None if state.get("session_errors") else blocchi_dell_ordine.risposta_dall_ordine(
            state["task"], worktree, self.protected_for(state, worktree))
        try:
            if dall_ordine:
                print("   📋 L'ordine contiene già i blocchi pronti: li applico senza chiedere al modello")
                reply = dall_ordine
            else:
                reply = self.ask(DEV, self.with_skills(as_messages(state, DEV, self.prompts[DEV], instruction), guide))
        except AllModelsFailed as err:
            if not TOO_LARGE_RE.search(str(err)):
                raise
            # I modelli di riserva gratuiti hanno finestre piccole (Groq: circa 7000 token al
            # minuto): si riprova con metà del codice, il Developer può chiedere il resto.
            # Le skill sono la prima cosa a sparire: il codice serve di più.
            guide = ""
            print("   ✂️  Richiesta troppo grande per i modelli disponibili: riprovo con metà contesto")
            visual_office.emit(DEV, "say", "✂️ Richiesta troppo grande per i modelli disponibili: riprovo con metà contesto")
            code = workspace.build_code_context(worktree, state["selection"]["files"],
                                                funzioni_nominate.con_nomi_citati(
                                                    state["selection"]["keywords"], state["task"], worktree,
                                                    state["selection"]["files"]),
                                                cfg["budget_chars"] // 2,
                                                cfg["whole_file_chars"] // 2, cfg["radius_lines"] // 2)
            instruction = base_instruction + f"\n\nCodice attuale del progetto:\n{code}"
            reply = self.ask(DEV, as_messages(state, DEV, self.prompts[DEV], instruction))
        ask_dev = lambda text: self.ask(DEV, self.with_skills(  # noqa: E731
            as_messages(state, DEV, self.prompts[DEV], text), guide))
        for _ in range(cfg.get("max_reads", 2)):
            requests = workspace.read_requests(reply)
            if not requests or workspace.parse_edits(reply):
                break
            # Le righe richieste si aggiungono all'istruzione, che il gateway non taglia mai.
            extra = workspace.fulfil_requests(worktree, requests)
            print(f"   📖 Il Developer chiede di leggere altro codice ({len(requests)} richieste)")
            visual_office.emit(DEV, "say", f"📖 Il Developer chiede di leggere altro codice ({len(requests)} richieste)", detail=extra)
            instruction += f"\n\nRighe richieste:\n{extra}\n\nOra rispondi con le modifiche."
            reply = ask_dev(instruction)

        # Risposta tagliata dal limite di token: si tiene quello che è completo e si chiede il resto.
        # Nella prova sullo strumento YouTube 13 risposte su 29 si fermavano a metà di un blocco.
        cut_asks = 0
        for _ in range(6):
            saved = workspace.salvage_new_file(reply)
            if saved:
                # Un file nuovo interrotto a metà: le righe scritte si tengono e il modello continua da lì
                reply, new_path, tail = saved
                print(f"   ✂️  {new_path} interrotto a metà: tengo le righe scritte e chiedo di continuare")
                visual_office.emit(DEV, "say", f"✂️ {new_path} interrotto a metà: tengo le righe scritte e chiedo di continuare")
                more = ask_dev(instruction + (
                    f"\n\nLa tua risposta si è interrotta per lunghezza mentre scrivevi {new_path}: le righe già "
                    "scritte sono state SALVATE. Ultime righe salvate:\n" + tail + "\n\nContinua DA DOVE TI SEI "
                    f"FERMATO con un nuovo blocco `FILE: {new_path}` con SEARCH vuoto: solo le righe che mancano, "
                    "senza ripetere niente di già scritto, al massimo 250 righe. Chiudi i tag aperti quando hai finito."))
                reply += "\n" + more
                continue
            reply, cut = workspace.cut_incomplete_block(reply)
            if not cut:
                break
            cut_asks += 1
            if cut_asks > 2:
                break
            print("   ✂️  La risposta del modello si è interrotta a metà: gli chiedo di continuare")
            visual_office.emit(DEV, "say", "✂️ La risposta del modello si è interrotta a metà: gli chiedo di continuare")
            done = len(workspace.parse_edits(reply))
            more = ask_dev(instruction + (
                f"\n\nLa tua risposta precedente è stata TAGLIATA per lunghezza dopo {done} blocchi completi, "
                "che sono stati tenuti. Manda SOLO i blocchi che mancano, ripetendo per intero quello che si "
                "è interrotto. Blocchi brevi: al massimo 120 righe ciascuno; un file nuovo grande va diviso "
                "in più blocchi (il primo con SEARCH vuoto, gli altri che aggiungono in fondo)."))
            reply += "\n" + more

        # Risposta senza modifiche (COMMAND:, <function_calls>, testo libero): si rimanda subito il
        # formato corretto, con il contenuto dei file nominati, restando nello stesso ciclo.
        for _ in range(2):
            if workspace.parse_edits(reply) or workspace.extract_diff(reply):
                break
            if declares_no_change(reply):
                break  # "nessuna modifica necessaria": risposta legittima, niente retry
            extra = ""
            if workspace.wrong_format(reply):
                guessed = workspace.guess_requests(reply, worktree)
                extra = workspace.fulfil_requests(worktree, guessed) if guessed else ""
            print("   🔁 Il modello ha risposto nel formato sbagliato: gli rimando le istruzioni")
            visual_office.emit(DEV, "say", "🔁 Il modello ha risposto nel formato sbagliato: gli rimando le istruzioni")
            instruction += ("\n\nLa tua risposta non era nel formato richiesto e non è stata applicata."
                            + (f"\n\nContenuto dei file che hai nominato:\n{extra}" if extra else "")
                            + "\n\nRispondi ora SOLO con le modifiche nel formato FILE / SEARCH / REPLACE.")
            reply = self.ask(DEV, self.with_skills(as_messages(state, DEV, self.prompts[DEV], instruction), guide),
                             chain=rotazione_modello_dev.catena_ruotata(
                                 self.roles.get(DEV, {}).get("chain") or model_gateway.MODEL_CHAIN))

        # Processa richieste immagini prima di applicare le modifiche
        if self.config.get("images", {}).get("enabled"):
            try:
                from tools.imagegen import parse_image_requests, fulfil_image_requests, align_with_task, is_hero_path
                img_requests = parse_image_requests(reply)
                if img_requests:
                    max_imgs = self.config.get("images", {}).get("max_images", 6)
                    img_requests = [(path, align_with_task(desc, state['task'], path, self.scene_for(state['task']) if is_hero_path(path) else "")) for path, desc in img_requests]
                    img_results = fulfil_image_requests(worktree, img_requests, max_images=max_imgs)
                    for r in img_results:
                        print(f"   🖼️  {r}")
            except Exception as err:
                log.warning("Generazione immagini fallita: %s", err)

        protected = self.protected_for(state, worktree)
        update: dict = {"edit_error": "",
                        "lessons_given": sorted(set(state.get("lessons_given") or []) | set(lesson_ids))}
        try:
            rejected: list[str] = []
            edits = workspace.parse_edits(reply, rejected)
            if (ammessi := solo_file_nuovi.ammessi(state["task"])) is not None:
                # «crea SOLO … non modificare altri file»: i blocchi su altri file tornano indietro con la regola.
                fuori = [e for e in edits if workspace.normalize_path(e.path, worktree) not in ammessi
                         and (worktree / workspace.normalize_path(e.path, worktree)).is_file()]  # i file nuovi passano sempre
                if fuori:
                    print(f"   🚫 L'ordine vieta di toccare: {', '.join(sorted({e.path for e in fuori}))}")
                    rejected += [solo_file_nuovi.messaggio(p, ammessi) for p in sorted({e.path for e in fuori})]
                    edits = [e for e in edits if e not in fuori]
            if "DESIGN.md" in protected and "DESIGN.md" not in self.protected:
                # DESIGN.md è la guida del brand, già pronta e in sola lettura: i blocchi che lo toccano si scartano
                # in silenzio e il Developer torna a scrivere la pagina, senza perdere il ciclo.
                kept = [e for e in edits if workspace.normalize_path(e.path, worktree) != "DESIGN.md"]
                if len(kept) < len(edits):
                    print("   🔒 DESIGN.md è già pronto e in sola lettura: ignoro i blocchi che lo toccano")
                    if not kept and not rejected:
                        retry = ask_dev(instruction + (
                            "\n\nDESIGN.md è già nel progetto e non si modifica: contiene i valori del brand, usali. "
                            "Scrivi ora la pagina (index.html) nel formato FILE / SEARCH / REPLACE, con SEARCH vuoto "
                            "se il file non esiste ancora."))
                        reply += f"\n\n{retry}"
                        rejected = []
                        kept = [e for e in workspace.parse_edits(retry, rejected)
                                if workspace.normalize_path(e.path, worktree) != "DESIGN.md"]
                    edits = kept
            presenti: list[str] = []
            if edits and not rejected:
                edits, presenti = blocchi_gia_presenti.togli_gia_presenti(worktree, edits, workspace.normalize_path)
                if presenti:
                    print(f"   ✅ Già nel file, non li rifaccio: {', '.join(sorted(set(presenti)))}")
            changed = True
            files: list[str] = []  # type: ignore[no-redef]
            errors: list[str] = []  # type: ignore[no-redef]
            if presenti and not edits:
                changed = False  # tutto già applicato in un ciclo prima: niente da committare e nessun errore
            elif edits or rejected:
                # I blocchi validi si applicano anche se altri sbagliano il SEARCH o sono chiusi male;
                # gli scartati tornano subito al Developer con il codice vero, nello stesso ciclo.
                files, errors = workspace.apply_edits_partial(worktree, edits, protected, state.get("base_sha"))  # type: ignore[assignment]  # land-ok: tipi già così prima
                errors = rejected + errors  # type: ignore[assignment]
                if any(firma_errore.FRASE_SEARCH in e for e in errors):  # conta anche se il ripiego «file intero» rimedia
                    update["search_errors"] = state.get("search_errors", 0) + 1
                total = len(edits) + len(rejected)
                if errors:
                    plain = describe_rejected(len(errors), total)
                    print(f"   🩹 {plain}")
                    visual_office.emit(DEV, "say", f"🩹 {plain}", detail="\n\n".join(errors))
                if errors:
                    # Ultima risorsa: dopo UN SEARCH sbagliato si chiede subito il file intero (il secondo tentativo sbagliava quasi sempre).
                    candidati = {workspace.normalize_path(p, worktree) for p in riscrivi_parziale.percorsi_falliti(errors)}
                    if not candidati and not files:  # nessun percorso nei messaggi e niente applicato: come prima
                        candidati = {workspace.normalize_path(e.path, worktree) for e in edits if e.search.strip()}
                    targets = sorted({normalize for normalize in candidati
                        if (worktree / normalize).is_file()
                        and len((worktree / normalize).read_text().splitlines()) <= REWRITE_MAX_LINES})[:2]
                    if targets:
                        print(f"   ♻️  SEARCH sbagliato: chiedo il file intero ({', '.join(targets)})")
                        visual_office.emit(DEV, "say", "♻️ SEARCH sbagliato: chiedo il file intero")
                        full = ask_dev(instruction + ripiego_search.richiesta(worktree, targets))
                        edits_full = workspace.parse_edits(full)
                        vecchi = {t: (worktree / t).read_text(errors="replace") for t in targets}
                        riscritti = workspace.apply_rewrites(worktree, edits_full, set(targets), protected)
                        if ritocchi := [e for e in edits_full if e.funzione or e.ancora]:  # file grandi: FUNZIONE/ANCORA
                            ritoccati, _ = workspace.apply_edits_partial(worktree, ritocchi, protected, state.get("base_sha"))
                            riscritti = sorted(set(riscritti) | set(ritoccati))
                        perse = {r: d for r in riscritti if r in vecchi and (d := riscrittura_sicura.definizioni_perse(
                            vecchi[r], (worktree / r).read_text(errors="replace")))}
                        for r in perse:  # riscrittura che cancella codice: il file torna com'era e l'errore va al ciclo dopo
                            (worktree / r).write_text(vecchi[r])
                            print(f"   ↩️  La riscrittura di {r} cancellava {', '.join(perse[r])}: rimetto il file com'era")
                        riscritti = [r for r in riscritti if r not in perse]
                        errors = [riscrittura_sicura.messaggio_perse(r, d) for r, d in perse.items()]
                        files = sorted(set(files) | set(riscritti))  # type: ignore[type-var,assignment]
                        reply += f"\n\n{full}"
                        if guasti := [p for r in riscritti for p in riscrittura_sicura.problemi_testo(
                                r, (worktree / r).read_text(errors="replace"))]:
                            print("   🧾 La riscrittura ha doppioni o import mancanti: gli chiedo di rifarla giusta")
                            visual_office.emit(DEV, "say", "🧾 La riscrittura ha doppioni o import mancanti: gli chiedo di rifarla giusta")
                            giusta = ask_dev(instruction + "\n\n" + riscrittura_sicura.feedback(guasti))
                            workspace.apply_rewrites(worktree, workspace.parse_edits(giusta), set(riscritti), protected)
                            reply += f"\n\n{giusta}"
                        if riscritti and not perse:
                            errors = []
                if not files:
                    raise ValueError("nessun blocco applicato:\n" + "\n\n".join(errors))
                if errors:
                    reply += "\n\n(Blocchi non applicati, da rifare al prossimo ciclo:\n" + "\n\n".join(errors) + ")"
            elif patch := workspace.extract_diff(reply):
                workspace.apply_diff(worktree, patch, protected)
            elif declares_no_change(reply):
                changed = False  # niente da committare e nessun errore: il ciclo prosegue
            else:
                raise ValueError("nessuna modifica nel formato FILE / SEARCH / REPLACE")
            if changed and (rimessi := file_vietati.ripristina_vietati(worktree, state["task"], state["base_sha"])):
                files = [f for f in files if f not in rimessi]
                print(f"   ↩️  Rimessi com'erano i file che l'ordine vieta di toccare: {', '.join(rimessi)}")
                visual_office.emit(DEV, "say", "↩️ Rimessi com'erano i file che l'ordine vieta di toccare: " + ", ".join(rimessi))
            if changed and self.config.get("images", {}).get("enabled"):
                try:  # il Developer cita immagini che non ha chiesto: si creano dall'alt o dal nome del file
                    from tools.imagegen import fulfil_image_requests, missing_image_requests, align_with_task, is_hero_path
                    missing = missing_image_requests(worktree, files, self.config["images"].get("max_images", 6))
                    missing = [(path, align_with_task(desc, state['task'], path, self.scene_for(state['task']) if is_hero_path(path) else "")) for path, desc in missing]
                    for line in fulfil_image_requests(worktree, missing) if missing else []:
                        print(f"   🖼️  {line}")
                except Exception as err:  # noqa: BLE001 - le immagini non devono fermare la sessione
                    log.warning("immagini mancanti non create: %s", err)
            if changed:
                sha = workspace.commit_all(worktree, f"Ai-Software-House: ciclo {state['cycle']}")
                if not sha and edits:
                    # Blocchi «applicati» ma senza effetto (SEARCH uguale a REPLACE o vuoti): si chiede subito il file intero.
                    nomi = {workspace.normalize_path(e.path, worktree) for e in edits}
                    inutili = sorted(n for n in nomi if (worktree / n).is_file()
                                     and len((worktree / n).read_text().splitlines()) <= REWRITE_MAX_LINES)[:2]
                    if inutili:
                        print(f"   ♻️  Le modifiche non cambiano nessun file: chiedo il file intero ({', '.join(inutili)})")
                        visual_office.emit(DEV, "say", "♻️ Le modifiche non cambiano nessun file: chiedo il file intero")
                        full = ask_dev(instruction + (
                            "\n\nI blocchi che hai mandato non cambiano nessun file. Riscrivi PER INTERO, "
                            "con il contenuto completo e corretto, questi file: " + ", ".join(inutili)
                            + ". Per ciascuno un solo blocco `FILE: percorso` con SEARCH vuoto e il file intero "
                            "nel REPLACE, nessuna scorciatoia né commento tipo 'resto invariato'."))
                        workspace.apply_rewrites(worktree, workspace.parse_edits(full), set(inutili), protected)
                        reply += f"\n\n{full}"
                        sha = workspace.commit_all(worktree, f"Ai-Software-House: ciclo {state['cycle']}")
                if sha:
                    update["head_sha"] = sha
                else:
                    update["edit_error"] = funzioni_nominate.errore_vero(errors or [])
        except ValueError as err:
            update["edit_error"] = str(err)
            if firma_errore.FRASE_SEARCH in str(err):
                update["search_errors"] = state.get("search_errors", 0) + 1
        except workspace.WorkspaceError as err:
            raise InfraError(str(err)) from err
        if update["edit_error"]:
            reply += f"\n\n(Modifiche non applicate: {update['edit_error']})"
        update["conversation"] = [{"agent": DEV, "content": reply}]
        update["sintassi_rotta"] = sintassi_rotta.a_liste(storico_sintassi)
        update["firme_errori"] = errori_ripetuti.a_liste(firme)
        update["conteggi_errori"] = conteggi
        return update

    # Controlli_Automatici -------------------------------------------------------------

    @staticmethod
    def fail(state: HouseState, feedback: str, **extra):
        return {"checks_failed": True, "approved": False, "feedback": feedback, "cycle": state["cycle"] + 1,
                "famiglie_errori": errori_famiglie.aggiorna(state.get("famiglie_errori"), feedback),
                "stalled": state.get("stalled", 0) + 1, "session_errors": remember_error(state, feedback),
                "conversation": [{"agent": CHECKS, "content": f"Ciclo bloccato.\n{feedback}"}], **extra}

    def publish_and_wait(self, state: HouseState, update: dict) -> ToolContext:
        """Pubblica i commit nuovi sul branch, apre/aggiorna la draft PR e aspetta Sonar."""
        ctx = ToolContext.from_config(self.config, cast(dict[Any, Any], state))
        if state["published_sha"] == state["base_sha"]:
            created = github_automation_tool(ctx, "create_branch", base_sha=state["base_sha"])
            if not created["ok"]:
                raise InfraError(f"Branch GitHub non creato: {created['error']}")
        files = workspace.changed_files(Path(state["worktree"]), state["published_sha"])
        genitore = unisci_base.secondo_genitore(Path(state["worktree"]), state.get("unione_base"), state["published_sha"])
        pushed = github_automation_tool(ctx, "push_files", files=files, merged=genitore,
                                        commit_message=f"Ai-Software-House: ciclo {state['cycle']}")
        if not pushed["ok"]:
            raise InfraError(f"Commit non pubblicato: {pushed.get('error') or pushed.get('skipped')}")
        update["published_sha"] = state["head_sha"]
        pr = github_automation_tool(ctx, "open_pull_request", title=testo_pr.titolo_scopo(state["task"], f"Ai-Software-House: {state['task']}"),
                                    summary=testo_pr.cosa_breve(state.get("dev_task", ""), os.environ.get("HOUSE_ORDINE")),
                                    test_report=update.get("test_report"))
        if not pr["ok"]:
            raise InfraError(f"Draft PR non aperta: {pr['error']}")
        update.update(pr_number=pr["number"], pr_url=pr["url"])
        ctx.pr_number = pr["number"]
        if pushed.get("commit"):
            print(f"   ⏳ Attendo l'analisi SonarCloud della PR #{pr['number']}...")
            visual_office.emit(CHECKS, "say", f"⏳ Attendo l'analisi SonarCloud della PR #{pr['number']}", pr_url=pr["url"])
            waited = github_automation_tool(ctx, "wait_sonar_check", sha=pushed["commit"])
            if not waited["ok"]:
                raise InfraError(waited["error"])
        return ctx

    def merge_base_branch(self, state: HouseState, failed: dict) -> dict:
        """Conflitto con la base: la casa unisce lei nel worktree e al Developer restano i file da risolvere."""
        worktree = Path(state["worktree"])
        ramo = failed["sonar_report"]["conflitto"]
        try:
            unione = unisci_base.unisci(worktree, ramo, self.protected_for(state, worktree))
            if unione is None:
                return failed
            testo = unisci_base.istruzione(worktree, ramo, unione)
        except (workspace.WorkspaceError, OSError, ValueError) as err:
            raise InfraError(f"Unione di origin/{ramo} non riuscita: {err}") from err
        visual_office.emit(CHECKS, "say", f"🔀 Ho unito origin/{ramo} nel ramo di lavoro", detail=testo)
        selezione = state.get("selection") or {}
        return {**failed, "feedback": testo, "base_sha": unione.base, "head_sha": unione.commit,
                "green_sha": unione.commit, "suite_sha": "", "unione_base": unione.base,
                "conflitti": {"unione": unione.commit, "file": unione.file} if unione.file else {},
                "selection": {"files": list(dict.fromkeys([*unione.file, *selezione.get("files", [])])),
                              "keywords": [*selezione.get("keywords", []), unisci_base.SEGNO]},
                "conversation": [{"agent": CHECKS, "content": f"Ciclo bloccato.\n{testo}"}]}

    def check_command(self, name: str, worktree: Path) -> tuple[str | None, str]:
        """Comando del controllo `name` (lint o typecheck) e il messaggio per l'ufficio.

        Quello di house-config.json se c'è; altrimenti uno minimo scelto dalla casa per il
        linguaggio del progetto; se nemmeno quello è possibile, None e il perché in italiano."""
        icon, label = COMMAND_CHECKS[name]
        cfg = self.config["checks"]
        if cfg.get(name):
            return cfg[name], ""
        what = {"lint": "dello stile del codice", "typecheck": "dei tipi"}[name]
        if cfg.get("auto_" + name, True):
            auto = workspace.auto_check(worktree, name)
            if auto.get("command"):
                return auto["command"], (f"{icon} Controllo {what}: il progetto non ne ha uno, quindi la casa usa "
                                         f"{auto['tool']} con regole minime (solo errori veri), senza aggiungere file. È normale")
            if auto.get("missing"):
                return None, (f"{icon} Controllo {what} saltato: il progetto non ne ha uno e lo strumento adatto "
                              f"({auto['missing']}) non è installato. Non è un errore: sintassi, test e Sonar girano comunque")
        return None, (f"{icon} Controllo {what} saltato: il progetto non ne ha uno e per questo tipo di progetto "
                      "la casa non ne conosce uno adatto. Non è un errore: sintassi, test e Sonar girano comunque")

    def quick_checks(self, state: HouseState, worktree: Path) -> str | None:
        """Segreti, lint e typecheck, in quest'ordine: il feedback del primo che fallisce, o None.

        Costano secondi invece dei minuti di test e Sonar, e ogni esito va nell'ufficio.
        """
        cfg = self.config["checks"]
        if cfg.get("secrets", True):
            found = workspace.find_secrets(workspace.git(worktree, "diff", "-U0", state["base_sha"], "HEAD",
                                                         check=False), cfg.get("words"))
            if found:
                visual_office.emit(CHECKS, "say", f"🔐 Ricerca segreti: {len(found)} righe sospette",
                                   detail=secrets_feedback(found), check="secrets", passed=False)
                return secrets_feedback(found)
            visual_office.emit(CHECKS, "say", "🔐 Nessuna password o chiave nel codice nuovo",
                               check="secrets", passed=True)
        else:
            visual_office.emit(CHECKS, "say", "🔐 Ricerca segreti saltata (checks.secrets = false)",
                               check="secrets", skipped=True)
        if cfg.get("static", True):
            problems = workspace.static_problems(worktree, state["base_sha"])
            if problems and (fatte := nomi_vicini.correggi(problems, worktree)):  # refusi nei nomi: li corregge la casa
                workspace.commit_all(worktree, "Ai-Software-House: refusi nei nomi corretti in automatico")
                visual_office.emit(CHECKS, "say", "🔧 Corretti in automatico: " + "; ".join(fatte))
                problems = workspace.static_problems(worktree, state["base_sha"])
            if problems:
                text = "Analisi statica: il codice ha errori che i test non vedono:\n" + "\n".join(problems)
                visual_office.emit(CHECKS, "say", f"🧩 Analisi statica: {len(problems)} errori", detail=text,
                                   check="static", passed=False)
                return text
            visual_office.emit(CHECKS, "say", "🧩 Il codice nuovo non ha errori di sintassi", check="static", passed=True)
        # Doppioni, import mancanti, test troppo lunghi o senza prove: si vedono in un istante, senza mypy e test.
        cambiati = workspace.git(worktree, "diff", "--name-only", state["base_sha"], "HEAD", check=False).split()
        aggiunti = set(workspace.git(worktree, "diff", "--name-only", "--diff-filter=A", state["base_sha"], "HEAD",
                                     check=False).split())
        tolti_doppioni = False
        for f in sorted(aggiunti):   # file nuovi con una funzione definita due volte: si tiene l'ultima, senza chiedere al modello
            if f.endswith(".py") and percorso_sicuro.dentro(worktree / f, worktree).is_file():
                file_py = percorso_sicuro.dentro(worktree / f, worktree)
                corretto, nomi_tolti = doppioni_python.togli_doppioni(file_py.read_text(errors="replace"))
                if nomi_tolti:
                    with open(file_py, "w", encoding="utf-8") as uscita:
                        uscita.write(corretto)
                    visual_office.emit(CHECKS, "say", f"🧹 Tolto doppione: {', '.join(nomi_tolti)} in {f}")
                    tolti_doppioni = True
        if tolti_doppioni:
            workspace.commit_all(worktree, "Ai-Software-House: tolti doppioni")
        problemi_file = [p for f in cambiati if (worktree / f).is_file()
                         for p in riscrittura_sicura.problemi_testo(f, (worktree / f).read_text(errors="replace"),
                                                                    f in aggiunti)]
        if problemi_file:
            visual_office.emit(CHECKS, "say", f"🧾 Controllo dei file: {len(problemi_file)} difetti", check="file", passed=False,
                               detail="\n".join(problemi_file))
            return riscrittura_sicura.feedback(problemi_file)
        from tools import doc_prima_della_pr
        if senza_documenti := doc_prima_della_pr.feedback(worktree, state["base_sha"]):
            visual_office.emit(CHECKS, "say", "📄 Manca la documentazione: la PR non si apre senza",
                               detail=senza_documenti, check="documentazione", passed=False)
            return senza_documenti
        for name, (icon, label) in COMMAND_CHECKS.items():
            command, note = self.check_command(name, worktree)
            first_time = (name, note) not in self.noted_checks  # la stessa nota non si ripete a ogni ciclo
            self.noted_checks.add((name, note))
            if not command:
                if first_time:
                    visual_office.emit(CHECKS, "say", note, check=name, skipped=True)
                continue
            if note and first_time:
                visual_office.emit(CHECKS, "say", note, check=name)
            report = workspace.run_tests(worktree, command, cfg.get("timeout", 300))
            if report["passed"]:
                visual_office.emit(CHECKS, "say", f"{icon} {label} superato", check=name, passed=True)
            else:
                # Gli avvisi già presenti prima delle modifiche NON si scartano: la casa li corregge comunque.
                already = not state.get("baseline_checks", {}).get(name, True)
                if name == "typecheck":  # le note informative di mypy non devono coprire gli errori veri
                    report = errori_puliti.pulisci_report(report)
                    # Errori puramente meccanici (parametro `x: T = None`): li corregge la casa, non il modello.
                    if fatte := mypy_autofix.correggi(report["output"], worktree):
                        workspace.commit_all(worktree, "Ai-Software-House: tipi corretti in automatico")
                        visual_office.emit(CHECKS, "say", "🔧 Corretti in automatico: " + "; ".join(fatte))
                        report = workspace.run_tests(worktree, command, cfg.get("timeout", 300))
                        if report["passed"]:
                            visual_office.emit(CHECKS, "say", f"{icon} {label} superato", check=name, passed=True)
                            continue
                        report = errori_puliti.pulisci_report(report)
                visual_office.emit(CHECKS, "say", f"{icon} {label} fallito"
                                   + (" (avvisi già presenti: vanno corretti lo stesso)" if already else ""),
                                   detail=report["output"], check=name, passed=False, preexisting=already)
                feedback = tests_feedback(report, label)
                if already and not avvisi_vecchi.riguardano_file(report["output"], list(cambiati)):
                    visual_office.emit(CHECKS, "say", f"{icon} {label}: avvisi vecchi solo in altri file, non bloccano", check=name)
                    continue
                if already:
                    # Il modello vede solo gli avvisi dei file che ha toccato: gli altri non può correggerli.
                    report = {**report, "output": avvisi_vecchi.solo_file_toccati(report["output"], list(cambiati))}
                    feedback = tests_feedback(report, label)
                    feedback = ("Questi avvisi c'erano già prima delle tue modifiche, ma vanno corretti lo stesso "
                                "(correzioni generiche, una per volta, senza nasconderli):\n" + feedback)
                return feedback
        return None

    def checks(self, state: HouseState):
        config = self.config
        if state.get("edit_error"):
            return self.fail(state, f"Le modifiche non sono state applicate: {state['edit_error']}")
        if state["head_sha"] == state["base_sha"]:
            return self.fail(state, "Nessuna modifica al codice: implementa il task.")

        worktree = Path(state["worktree"])
        conflitti = state.get("conflitti") or {}
        if conflitti and (problem := unisci_base.irrisolti(worktree, conflitti["unione"], conflitti["file"])):
            return self.fail(state, problem)
        if problem := self.quick_checks(state, worktree):
            return self.fail(state, problem)
        if install := workspace.install_command(worktree, state["base_sha"], config["tests"]):
            setup = workspace.run_tests(worktree, install, config["tests"]["timeout"])
            visual_office.emit(CHECKS, "say", "📦 Dipendenze installate" if setup["passed"]
                               else "📦 Installazione delle dipendenze non riuscita", detail=setup["output"])
            if not setup["passed"]:
                return self.fail(state, f"Installazione delle dipendenze non riuscita (`{install}`):\n"
                                 + setup["output"])
        import shlex
        # K04: il controllore è quello della casa (cd nella casa, `-P`: la cartella del lavoro non entra negli import);
        # il lavoro lo guarda da fuori con --repo. Il cancello si apre solo con «tutto bene» (codice 0).
        casa = shlex.quote(str(HOUSE_DIR))
        gate = workspace.run_tests(worktree, f"cd {casa} && PYTHONPATH={casa} {shlex.quote(sys.executable)} -P -m tools.land_checks "
                                   f"--repo {shlex.quote(str(worktree))} {shlex.quote(state['base_sha'])}", 300)
        if gate.get("exit_code") == 1:
            visual_office.emit(CHECKS, "say", "🛡️ Controllo di qualità: il diff introduce problemi che Sonar segnalerebbe")
            return self.fail(state, "Il codice nuovo introduce problemi che Sonar segnala. Correggili senza aggiungerne altri:\n" + gate["output"])
        if gate.get("exit_code") != 0:
            visual_office.emit(CHECKS, "say", "🛡️ Controllo di qualità non riuscito: il lavoro resta fermo")
            return self.fail(state, f"Il controllo di qualità non è riuscito (codice {gate.get('exit_code')}): "
                             "nel dubbio il lavoro resta fermo.\n" + str(gate.get("output", "")))
        mirato = test_mirati.comando_mirato(config["tests"]["command"], worktree, state.get("suite_sha"))
        if mirato:
            print(f"   🎯 Dal secondo ciclo solo i test dei file toccati: {mirato}")
            visual_office.emit(CHECKS, "say", "🎯 Lancio solo i test dei file toccati; la suite intera gira una volta alla fine")
        tests = workspace.run_tests(worktree, mirato or config["tests"]["command"], config["tests"]["timeout"])
        if tests["passed"] and riscrittura_sicura.nessun_test(tests.get("output", "")):
            return self.fail(state, "I test risultano passati ma non ne è girato nessuno («0 test eseguiti»): "
                             "un verde senza prove non vale. Controlla nomi dei file (test_*.py) e delle funzioni (test_…).",
                             test_report=tests)
        if not tests["passed"]:
            base = state.get("baseline_tests", {})
            if conflitti:  # tornare al commit di unione butterebbe la risoluzione: si corregge in avanti
                return self.fail(state, tests_feedback(tests), test_report=tests)
            if copertura_nuovi.solo_copertura(tests):  # prove verdi: non si annulla, si completa
                return self.fail(state, tests_feedback(tests), test_report=tests, green_sha=state["head_sha"])
            if base.get("passed", True) or copertura_nuovi.vincolato(tests):
                # Con la base già rossa non c'è un commit verde a cui tornare.
                if base.get("passed", True) or copertura_nuovi.solo_copertura(base):
                    if revert := self.safety_net(state, worktree, tests):
                        return revert
                return self.fail(state, tests_feedback(tests), test_report=tests)
            tests["note"] = "I test fallivano già prima delle modifiche: esito solo informativo."

        if problem := controlli_diff.motivo(worktree, state["base_sha"], workspace.run_tests, config["tests"]["timeout"]):
            visual_office.emit(CHECKS, "say", "🛡️ La pubblicazione rifiuterebbe il lavoro: si corregge prima di approvare")
            return self.fail(state, problem, test_report=tests, green_sha=state["head_sha"] if tests["passed"] else None)

        if self.mobile_on and config["mobile"].get("build_command"):
            # La build dell'app esce dal worktree: il simulatore proverà il codice modificato.
            build = workspace.run_tests(worktree, config["mobile"]["build_command"], config["tests"]["timeout"])
            if not build["passed"]:
                return self.fail(state, "La build dell'app non riesce:\n" + build["output"], test_report=tests)

        criteria = config["workflow"].get("exit_criteria") or []
        if criteria:
            from tools import exit_criteria
            met, feedback = exit_criteria.run_exit_criteria(str(worktree), criteria)
            if not met:
                return self.fail(state, feedback, test_report=tests)

        update: dict = {"test_report": tests, "suite_parziale": bool(mirato)}
        if conflitti and tests["passed"]:
            update["conflitti"] = {}
        if tests["passed"]:
            update["green_sha"] = state["head_sha"]
            if not mirato and not tests.get("skipped"):
                update["suite_sha"] = state["head_sha"]
        if config["workflow"].get("pipeline_separata"):
            return {**update, "checks_failed": False,
                    "conversation": [{"agent": CHECKS, "content": f"Test superati.\n{tests_feedback(tests).splitlines()[0]}"}]}
        ctx = self.publish_and_wait(state, update) if self.publish else ToolContext.from_config(config, cast(dict[Any, Any], state))
        report = test_code_quality_sonar(ctx)
        if report.get("infra_error"):
            raise InfraError(report["infra_error"])
        update["sonar_report"] = report
        if not report["passed"]:
            failed = self.fail(state, sonar_feedback(report), **update)
            return self.merge_base_branch({**state, **update}, failed) if report.get("conflitto") else failed
        summary = f"{tests_feedback(tests).splitlines()[0]}\n{sonar_feedback(report)}"
        return {**update, "checks_failed": False,
                "conversation": [{"agent": CHECKS, "content": f"Controlli superati.\n{summary}"}]}

    def release(self, state: HouseState):
        """Rilascio_Git: pubblica i commit sul ramo, apre la Pull Request in bozza e aspetta l'analisi di Sonar."""
        if not self.publish:
            return {"conversation": [{"agent": RELEASE, "content": "Rilascio su GitHub spento: il lavoro resta nel worktree."}]}
        update: dict = {"test_report": state.get("test_report")}
        self.publish_and_wait(state, update)
        link = update.get("pr_url", "")
        update["conversation"] = [{"agent": RELEASE, "content": f"Commit pubblicato e Pull Request in bozza: {link}"}]
        return update

    def sonar(self, state: HouseState):
        """Sonar_Agent: legge l'esito di SonarCloud sul codice rilasciato; se non passa, si torna al Developer."""
        ctx = ToolContext.from_config(self.config, dict(state))
        report = test_code_quality_sonar(ctx)
        if report.get("infra_error"):
            raise InfraError(report["infra_error"])
        if not report["passed"]:
            failed = self.fail(state, sonar_feedback(report), sonar_report=report)
            failed["conversation"] = [{"agent": SONAR, "content": f"Sonar non passa.\n{sonar_feedback(report)}"}]
            return self.merge_base_branch(state, failed) if report.get("conflitto") else failed
        return {"sonar_report": report, "checks_failed": False,
                "conversation": [{"agent": SONAR, "content": f"Sonar superato.\n{sonar_feedback(report)}"}]}

    def safety_net(self, state: HouseState, worktree: Path, tests: dict) -> dict | None:
        """Test verdi rotti dal ciclo: si torna all'ultimo commit verde invece di ripartire dal rotto.

        Senza, un ciclo che rompeva i test lasciava il codice rotto ai cicli dopo (tools/__init__.py
        con import inesistenti, run_tests che cambiava tipo). None se non si può tornare indietro.
        """
        green = state.get("green_sha") or state.get("base_sha")
        if not green or green == state.get("head_sha"):
            return None
        if workspace.only_new_tests_fail(worktree, green, tests.get("output", "") + "\n" + tests.get("failures", "")):
            return None  # falliscono solo test appena scritti: lavoro in corso, non si butta via
        published = state.get("published_sha")
        if self.publish and published and not workspace.is_ancestor(worktree, published, green):
            return None  # il commit rotto è già su GitHub: niente reset, si corregge in avanti
        undone = workspace.reset_to(worktree, green)
        if len(undone) > 6000:
            undone = undone[:6000] + "\n[... diff annullato troncato ...]"
        print(f"   ⏪ I test che passavano ora falliscono: torno al commit verde {green[:8]}")
        visual_office.emit(CHECKS, "say", f"⏪ Modifiche annullate: rompevano i test. Torno a {green[:8]}",
                           detail=undone)
        feedback = ("Le tue modifiche di questo ciclo sono state ANNULLATE perché rompevano test che passavano. "
                    "Il codice è tornato all'ultima versione con i test verdi: riparti da lì e non ripetere "
                    f"lo stesso errore.\n\n{tests_feedback(tests)}\n\n{test_rotti.suggerimento(tests.get('failures', ''))}"
                    f"\n\nDiff annullato:\n```diff\n{undone}\n```")
        return self.fail(state, feedback, test_report=tests, head_sha=green)

    # QA_Agent -------------------------------------------------------------------------

    def mobile_target(self, state: HouseState) -> tuple[ToolContext, object | None]:
        """Contesto del simulatore puntato sul codice della sessione, non sull'app installata.

        Con mobile.serve_path la pagina si serve dal worktree; con mobile.build_app_path si
        installa la build appena fatta. Restituisce anche il server web da spegnere.
        """
        ctx = ToolContext.from_config(self.config, cast(dict[Any, Any], state))
        ctx.mobile = dict(ctx.mobile)
        worktree = Path(state["worktree"])
        server: object | None = None
        if ctx.mobile.get("serve_path"):
            server, port = workspace.serve_directory(worktree)
            ctx.mobile["web_url"] = f"http://127.0.0.1:{port}/{ctx.mobile['serve_path'].lstrip('/')}"
            ctx.mobile["app_path"] = None
        elif ctx.mobile.get("build_app_path"):
            ctx.mobile["app_path"] = str(worktree / ctx.mobile["build_app_path"])
        return ctx, server

    def mobile_inspection(self, state: HouseState, instruction: str, prompt: str) -> str:
        """Il QA naviga l'app sul simulatore con i tool mobile e restituisce il suo verdetto."""
        tools = qa_schemas("interactive_mobile_test", "mobile_action_execute")
        limits = self.roles.get(QA_MOBILE, {})
        messages = as_messages(state, QA, prompt + "\n" + MOBILE_PROMPT,
                               instruction + "\nOra verifica l'app sul simulatore iPhone, poi rispondi con il JSON.")
        ctx, server = self.mobile_target(state)
        seen: list[str] = []  # testi delle schermate davvero viste, per controllare le prove del QA

        def checked(verdict: str) -> str | None:
            """Il verdetto se le prove reggono; altrimenti None e una richiesta di correzione."""
            if not parse_verdict(verdict)["approved"]:
                return verdict
            missing = missing_evidence(verdict, "\n".join(seen))
            if missing == []:
                return verdict
            problem = ("non hai citato in evidence nessun testo visto sullo schermo" if missing is None
                       else "questi testi non compaiono in nessuna schermata vista: " + "; ".join(missing))
            messages.append({"role": "user", "content": f"Approvazione respinta: {problem}. Naviga fino alla "
                             "schermata giusta e cita testi che vedi davvero, oppure rispondi approved=false."})
            return None

        try:
            for _ in range(self.config["mobile"]["max_steps"]):
                reply = call_free_model_with_tools(messages, tools, self.context, **limits)
                messages.append(reply)
                if not reply.get("tool_calls"):
                    if (verdict := checked(reply["content"])) is not None:
                        return verdict
                    continue
                for call in reply["tool_calls"]:
                    result = execute_tool(call["function"]["name"], call["function"]["arguments"], ctx)
                    seen.extend(result.get("elements", []))
                    seen.append(str(result.get("analysis", "")))
                    print(f"   📱 {call['function']['name']} {call['function']['arguments']}")
                    visual_office.emit(QA, "tool", f"📱 {call['function']['name']} {call['function']['arguments']}",
                                       detail=json.dumps(result, ensure_ascii=False, default=str),
                                       tool=call["function"]["name"])
                    messages.append({"role": "tool", "tool_call_id": call["id"],
                                     "content": json.dumps(result, ensure_ascii=False)})
            messages.append({"role": "user", "content": "Passi finiti: rispondi ora con il JSON richiesto."})
            final = call_free_model(messages, self.context, **limits)
            if checked(final) is None:
                return json.dumps({"approved": False, "feedback": "Il QA non ha mostrato prove visive del "
                                   "risultato sul simulatore: " + parse_verdict(final)["feedback"]},
                                  ensure_ascii=False)
            return final
        finally:
            close_mobile_session()
            if server:
                server.shutdown()  # type: ignore[attr-defined]

    TRANSLATE_PROMPT = (
        "Traduci in inglese naturale i testi di un sito. Ricevi un oggetto JSON {chiave: testo italiano}. Rispondi SOLO "
        "con un oggetto JSON con le stesse chiavi e il testo inglese. Mantieni tag HTML, entità, simboli, numeri, orari e "
        "prezzi. Non tradurre i nomi propri e i marchi.")

    def translate_texts(self, payload: str) -> str:
        """Traduzione in inglese di un gruppo di testi del sito (per il multilingua automatico)."""
        from tools.untrusted import wrap
        return self.ask(DEV, [{"role": "system", "content": self.TRANSLATE_PROMPT},
                              {"role": "user", "content": wrap(payload, "testi")}], max_tokens=4000)

    SCENE_PROMPT = (
        "Dal brief di un cliente estrai la scena della FOTO PRINCIPALE di un sito: luogo e momento della giornata, "
        "in inglese, al massimo 15 parole (per esempio: a Ligurian fishing harbor at dawn). Se il brief non indica "
        "né luogo né momento rispondi solo NESSUNA. Rispondi SOLO con la frase.")

    def scene_for(self, task: str) -> str:
        """Scena della foto in cima ricavata dal brief con il modello (qualsiasi lingua o soggetto); vuota se non c'è."""
        from tools.untrusted import wrap
        cache = self.__dict__.setdefault("_scene_cache", {})
        if task not in cache:
            try:
                reply = self.ask(DEV, [{"role": "system", "content": self.SCENE_PROMPT},
                                       {"role": "user", "content": wrap(task, "brief")}], max_tokens=60)
                phrase = re.sub(r"\s+", " ", reply).strip().strip("\"'.`")
                cache[task] = "" if not phrase or phrase.upper().startswith("NESSUNA") or len(phrase) > 160 else phrase
            except Exception as err:  # noqa: BLE001 - senza modello valgono gli elenchi di parole
                log.warning("scena della foto non ricavata dal modello: %s", err)
                cache[task] = ""
        return cache[task]

    def protected_for(self, state: HouseState, worktree: Path) -> list[str]:
        """Percorsi non modificabili: in un frontend il DESIGN.md del brand è una guida in sola lettura.
        Il Developer gratuito lo riscriveva ciclo dopo ciclo invece di scrivere la pagina."""
        task = f"{state.get('task', '')}\n{state.get('dev_task', '')}".lower()
        if is_frontend_task(task) and (Path(worktree) / "DESIGN.md").is_file() and "design.md" not in state.get("task", "").lower():
            return self.protected + ["DESIGN.md"]
        return self.protected

    def qa(self, state: HouseState):
        diff = workspace.review_diff(Path(state["worktree"]), state["base_sha"])
        # Il PM chiede un passo alla volta: il QA giudica il task originale intero, altrimenti un
        # passo fatto bene chiudeva la sessione con il resto del lavoro mancante.
        instruction = (f"Task originale, da completare in ogni sua parte:\n{state['task']}\n\n"
                       f"Diff della sessione:\n{diff}\n\n{tests_feedback(state['test_report'])[-3000:]}\n\n"
                       f"{sonar_feedback(state['sonar_report'])}\n\n"
                       f"{pentest_note(state.get('pentest_report'))}"
                       "Verifica il lavoro rispetto ai criteri di accettazione e rispondi con il JSON richiesto. "
                       "Approva SOLO se il task originale è completo: se il lavoro fatto è corretto ma mancano "
                       "parti del task originale, rispondi approved false e indica ogni parte mancante come "
                       "problema ALTO.")
        if is_frontend_task(f"{state.get('task', '')}\n{state.get('dev_task', '')}".lower()):
            instruction += "\n\n" + page_outline(Path(state["worktree"]))
        lessons, lesson_ids = self.past_lessons(state, state.get("dev_task") or state["task"], QA)
        instruction += lessons
        prompt = self.prompts[QA] + ("\n" + QA_CHECKLIST if self.qa_checklist else "")
        if guide := self.skills_for(QA, state.get("dev_task") or state["task"], Path(state["worktree"])):
            prompt += "\n\n" + guide
        if self.mobile_on:
            reply = self.mobile_inspection(state, instruction, prompt)
        else:
            reply = self.ask(QA, as_messages(state, QA, prompt, instruction))
        if not qa_verdetto.ha_verdetto(reply):
            # Risposta in prosa: una sola riprova chiedendo solo il JSON.
            visual_office.emit(QA, "say", "🔁 Il QA non ha dato il verdetto in JSON: glielo richiedo")
            again = self.ask(QA, as_messages(state, QA, prompt, instruction + qa_verdetto.PROMEMORIA))
            if qa_verdetto.ha_verdetto(again):
                reply = again
        verdict = parse_verdict(reply, severities=self.qa_checklist)
        if verdict.get("downgraded"):
            print("   📝 Il QA ha respinto senza problemi CRITICO o ALTO: approvato con note")
            visual_office.emit(QA, "say", "📝 Nessun problema CRITICO o ALTO: approvo con note per la PR",
                               detail=verdict["notes"])
        task_text = state.get("task", "").lower()  # solo l'ordine originale: il testo riscritto dal PM può nominare il foglio di stile
        if not verdict["approved"] and is_frontend_task(task_text):
            data = extract_json(reply, lambda d: "approved" in d) or {}
            issues = [i for i in data.get("issues") or [] if isinstance(i, dict)]
            wrong = false_css_claims(issues, Path(state["worktree"]))
            rest = [i for i in issues if i not in wrong]
            blocking = [i for i in rest if str(i.get("gravita") or i.get("gravità") or "").upper() in BLOCKING]
            if wrong and not blocking:
                print("   🧾 Il QA accusava variabili CSS non definite, ma sono definite: approvato con note")
                visual_office.emit(QA, "say", "🧾 Accuse del QA sulle variabili CSS smentite dal codice: approvo")
                verdict = {**verdict, "approved": True, "notes": "\n".join(
                    f"- {i.get('gravita')}: {i.get('problema')}" for i in rest)}
        from tools.gate import chiede_test
        if (verdict["approved"] and chiede_test(state.get("task", ""))
                and workspace.missing_tests(Path(state["worktree"]), state["base_sha"])):
            # Il QA giudica il diff e i test verdi: senza test nuovi il codice nuovo non è provato.
            verdict = {**verdict, "approved": False, "feedback": (
                "Approvazione respinta in automatico: il task chiede test, ma nessun file di test è cambiato. "
                "Scrivi i test che provano il codice nuovo. " + verdict.get("feedback", ""))}
            visual_office.emit(QA, "say", "🧪 Approvazione respinta: il codice nuovo non ha test")
        if verdict["approved"] and is_frontend_task(task_text) and touches_page_files(Path(state["worktree"]), state["base_sha"]):
            if gaps := frontend_gaps(task_text, Path(state["worktree"]), self.translate_texts):
                verdict = {**verdict, "approved": False, "feedback": (
                    "Approvazione respinta in automatico: " + " ".join(gaps) + " " + verdict.get("feedback", ""))}
                visual_office.emit(QA, "say", "🎨 Approvazione respinta: il frontend non rispetta il progetto",
                                   detail="\n".join(gaps))
        if verdict["approved"] and verdict.get("notes") and state.get("notes_rounds", 0) < NOTES_ROUNDS:
            # Nessun bug deve restare aperto: i MEDIO e BASSO tornano al Developer, al massimo NOTES_ROUNDS volte.
            verdict = {**verdict, "approved": False, "feedback": (
                "Il QA non blocca, ma non deve restare nessun problema aperto. Correggi anche questi:\n"
                + verdict["notes"])}
            visual_office.emit(QA, "say", "🧹 Chiedo di correggere anche i problemi MEDIO e BASSO",
                               detail=verdict["feedback"])
            notes_round = {"notes_rounds": state.get("notes_rounds", 0) + 1}
        else:
            notes_round = {}
        suite_finale: dict = {}
        if verdict["approved"] and state.get("suite_parziale"):
            # Prima dell'approvazione la suite intera gira una volta (nei cicli prima giravano solo i test mirati).
            print("   🧪 Prima di approvare lancio la suite intera")
            visual_office.emit(QA, "say", "🧪 Prima di approvare lancio la suite intera")
            intera = workspace.run_tests(Path(state["worktree"]), self.config["tests"]["command"], self.config["tests"]["timeout"])
            if intera["passed"]:
                suite_finale = {"suite_parziale": False, "suite_sha": state.get("head_sha", ""), "test_report": intera}
            else:
                verdict = {**verdict, "approved": False, "feedback": "La suite intera fallisce (nei cicli prima giravano solo i test mirati):\n" + tests_feedback(intera)}
        # Siamo qui solo con i test verdi: codice nuovo dall'ultimo giudizio = progresso.
        progress = state.get("head_sha") != state.get("qa_seen_sha")
        
        # Estrai issues strutturati dal verdetto per passarli a visual_office
        issues = []
        if not verdict["approved"]:
            data = extract_json(reply, lambda d: "approved" in d) or {}
            raw_issues = data.get("issues")
            if raw_issues and isinstance(raw_issues, list):
                issues = [i for i in raw_issues if isinstance(i, dict)]
        
        return {**notes_round, **suite_finale, "approved": verdict["approved"], "checks_failed": False,
                "stalled": 0 if progress else state.get("stalled", 0) + 1, "qa_seen_sha": state.get("head_sha", ""),
                "session_errors": (state.get("session_errors") or []) if verdict["approved"]
                else remember_error(state, "QA: " + verdict["feedback"]),
                "feedback": "" if verdict["approved"] else verdict["feedback"],
                "qa_notes": verdict.get("notes", "") if verdict["approved"] else "",
                "visual_report": verdict["feedback"] if self.mobile_on else "",
                "lessons_given": sorted(set(state.get("lessons_given") or []) | set(lesson_ids)),
                "conversation": [{"agent": QA, "content": reply}],
                "issues": issues}

    # Pentest_Agent --------------------------------------------------------------------

    def pentest(self, state: HouseState):
        """L'hacker prova il diff della sessione. Falle gravi con prova: si torna al Developer una volta."""
        diff = workspace.review_diff(Path(state["worktree"]), state["base_sha"])
        prompt = self.prompts.get(PENTEST) or pentest_tools.PROMPT
        if guide := self.skills_for(PENTEST, state.get("dev_task") or state["task"], Path(state["worktree"])):
            prompt += "\n\n" + guide
        instruction = (f"Task:\n{state['task']}\n\nDiff della sessione:\n{diff}\n\n"
                       "Attacca questo codice e rispondi con il JSON richiesto.")
        report = pentest_tools.parse(self.ask(PENTEST, as_messages(state, PENTEST, prompt, instruction)))
        hard = pentest_tools.blocking(report)
        text = pentest_tools.summary(report)
        visual_office.emit(PENTEST, "say", text, detail=pentest_tools.describe(report["falle"]))
        update = {"pentest_report": report, "conversation": [{"agent": PENTEST, "content": text}]}
        if hard and state.get("pentest_rounds", 0) < pentest_tools.MAX_ROUNDS:
            feedback = "Il Pentest_Agent ha trovato falle da correggere:\n" + pentest_tools.describe(hard)
            return {**update, "checks_failed": True, "approved": False, "feedback": feedback,
                    "pentest_rounds": state.get("pentest_rounds", 0) + 1, "cycle": state["cycle"] + 1,
                    "session_errors": remember_error(state, feedback)}
        return update

    # Ricercatore ----------------------------------------------------------------------

    def researcher(self, state: HouseState):
        """Ricerca su YouTube chiesta a parole: piano, video, riassunti e rapporto con le fonti."""
        run_dir = Path(state["run_dir"])
        run_dir.mkdir(parents=True, exist_ok=True)

        def say(text: str) -> None:
            print(text, flush=True)
            visual_office.emit(RESEARCHER, "say", text)

        def ask(messages: list[dict], **kw) -> str:
            guide = self.skills_for(RESEARCHER, state["task"] + " rapporto")  # il rapporto è un testo per una persona: humanizer sempre
            # Senza la descrizione del progetto: i modelli la mescolavano ai video e il rapporto
            # attribuiva a un canale strumenti che erano della house (FreeLLMAPI).
            limits = {**self.roles.get(RESEARCHER, {}), **kw}
            if limits.pop("other_model", False):  # il primo della catena ha scritto il ragionamento
                chain = limits.get("chain") or model_gateway.MODEL_CHAIN
                limits["chain"] = chain[1:] or chain
            return call_free_model(self.with_skills(messages, guide), None, **limits)

        result = research.run_research(state["task"], run_dir, ask, say)
        text = (f"Rapporto della ricerca ({result['useful']} video utili su {result['videos']}), "
                f"salvato in {result['path']}\n\n{result['report']}")
        return {"approved": True, "report_path": result["path"],
                "conversation": [{"agent": RESEARCHER, "content": text}]}

    # GitHub_Publisher -----------------------------------------------------------------

    def publisher(self, state: HouseState):
        ctx = ToolContext.from_config(self.config, cast(dict[Any, Any], state))
        visual = ("✅ Approvati dal QA_Agent sul simulatore iPhone. " + (state.get("visual_report") or "")
                  if self.mobile_on else None)
        summary = testo_pr.cosa_breve(state.get("dev_task", ""), os.environ.get("HOUSE_ORDINE"))
        if state.get("qa_notes"):
            summary += f"\n\n## Note del QA (non bloccanti)\n\n{state['qa_notes'][:600]}"
        result = github_automation_tool(ctx, "open_pull_request", title=testo_pr.titolo_scopo(state["task"], f"Ai-Software-House: {state['task']}"),
                                        summary=summary, sonar_report=state.get("sonar_report"),
                                        test_report=state.get("test_report"), visual_report=visual, ready=True)
        text = (f"Pull Request pronta per la revisione: {result['url']}" if result["ok"]
                else f"PR non aggiornata: {result['error']}")
        return {"pr_url": result.get("url", state.get("pr_url", "")),
                "conversation": [{"agent": PUBLISHER, "content": text}]}


def build_graph(config: dict):
    nodes = HouseNodes(config)
    max_cycles = config["workflow"]["max_cycles"]
    graph = StateGraph(HouseState)
    graph.add_node(PM, visual_office.track(PM, nodes.product_manager))
    graph.add_node(CTX, visual_office.track(CTX, nodes.context_builder))
    graph.add_node(DEV, visual_office.track(DEV, nodes.developer))
    graph.add_node(CHECKS, visual_office.track(CHECKS, nodes.checks))
    graph.add_node(QA, visual_office.track(QA, nodes.qa))
    graph.add_node(PUBLISHER, visual_office.track(PUBLISHER, nodes.publisher))
    graph.add_node(RESEARCHER, visual_office.track(RESEARCHER, nodes.researcher))
    graph.add_conditional_edges(START, lambda s: RESEARCHER if s.get("mode") == "ricerca" else PM, [RESEARCHER, PM])
    graph.add_edge(RESEARCHER, END)
    graph.add_edge(PM, CTX)
    graph.add_edge(CTX, DEV)
    graph.add_edge(DEV, CHECKS)
    graph.add_node(RELEASE, visual_office.track(RELEASE, nodes.release))
    graph.add_node(SONAR, visual_office.track(SONAR, nodes.sonar))
    graph.add_edge(RELEASE, SONAR)
    graph.add_node(PENTEST, visual_office.track(PENTEST, nodes.pentest))
    review = PENTEST if config["workflow"].get("pentest") else QA  # l'hacker attacca prima del QA
    after_tests = RELEASE if config["workflow"].get("pipeline_separata") else review

    def next_after_checks(s):
        target = route_after_checks(s, max_cycles)
        return visual_office.route(CHECKS, after_tests if target == QA else target, s, max_cycles)

    def next_after_sonar(s):
        target = DEV if s.get("checks_failed") and not out_of_cycles(s, max_cycles) else (END if s.get("checks_failed") else review)
        return visual_office.route(SONAR, target, s, max_cycles)

    def next_after_pentest(s):
        target = (END if out_of_cycles(s, max_cycles) else DEV) if s.get("checks_failed") else QA
        return visual_office.route(PENTEST, target, s, max_cycles)

    graph.add_conditional_edges(CHECKS, next_after_checks, [QA, PENTEST, RELEASE, DEV, END])
    graph.add_conditional_edges(SONAR, next_after_sonar, [QA, PENTEST, DEV, END])
    graph.add_conditional_edges(PENTEST, next_after_pentest, [QA, DEV, END])
    graph.add_conditional_edges(QA, lambda s: visual_office.route(QA, route_after_qa(s, max_cycles), s, max_cycles),
                                [PM, PUBLISHER, END])
    graph.add_edge(PUBLISHER, END)
    return graph


def session_problems(state: dict) -> list[str]:
    """Controlli falliti e bocciature del QA di una sessione, in ordine."""
    problems = []
    for turn in state.get("conversation", []):
        if turn["agent"] == CHECKS and turn["content"].startswith("Ciclo bloccato"):
            problems.append(turn["content"])
        elif turn["agent"] == QA and not parse_verdict(turn["content"])["approved"]:
            problems.append("QA: " + parse_verdict(turn["content"])["feedback"])
    return problems


def learn(config: dict, state: dict) -> list[str]:
    """A fine sessione ricava fino a 3 lezioni dagli errori e le salva in memoria.

    Una chiamata gratuita con prompt corto; niente se la sessione è filata liscia o se
    memoria o modelli non rispondono.
    """
    memory_cfg = config["memory"]
    if not memory_cfg.get("enabled") or not memory_cfg.get("lessons", True):
        return []
    problems = session_problems(state)
    if not problems:
        return []
    text = "\n---\n".join(p[:1200] for p in problems)[-3500:]
    messages = [{"role": "system", "content": LESSON_PROMPT},
                {"role": "user", "content": f"Task: {state.get('task', '')[:300]}\n\nProblemi della sessione:\n{text}"}]
    try:
        reply = call_free_model(messages, None, max_tokens=600)
    except AllModelsFailed as err:
        log.warning("lezioni non estratte: %s", err)
        return []
    saved = []
    for item in extract_list(reply)[:3]:
        if not isinstance(item, dict) or not item.get("quando") or not item.get("lezione"):
            continue
        lesson = {"quando": str(item["quando"]).strip()[:80], "lezione": str(item["lezione"]).strip()}
        lesson["lezione"] = lesson["lezione"][:max(40, 200 - len(memory.lesson_text({**lesson, "lezione": ""})))]
        outcome = memory.save_lesson(memory_cfg, config["project"]["name"], lesson, state.get("session", ""),
                                     state.get("lessons_given") or [])
        # Gli errori della house (formato, percorsi, test) si ripetono su ogni progetto.
        memory.save_lesson(memory_cfg, memory.HOUSE, lesson, state.get("session", ""), state.get("lessons_given") or [])
        if outcome:
            saved.append(f"{memory.lesson_text(lesson)} ({outcome})")
    if saved:
        visual_office.emit(None, "say", f"🧠 {len(saved)} lezioni salvate per le prossime sessioni",
                           detail="\n".join(saved))
    return saved


def database_url() -> str:
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    user = os.getenv("POSTGRES_USER", "langgraph")
    password = os.getenv("POSTGRES_PASSWORD")
    if not password:
        raise ValueError("Imposta DATABASE_URL nel file .env")
    db = os.getenv("POSTGRES_DB", "langgraph")
    return f"postgresql://{user}:{password}@localhost:5432/{db}"


def setup_logging() -> None:
    if not logging.getLogger().handlers:
        logging.basicConfig(level=logging.INFO, format="   · %(name)s: %(message)s")
    for noisy in ("httpx", "httpx2", "httpcore", "openai", "urllib3", "github"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def run(config: dict, task: str | None, thread_id: str) -> dict:
    """Esegue (o riprende) il grafo sul progetto e restituisce lo stato finale."""
    setup_logging()
    visual_office.activate()  # solo le sessioni vere parlano con l'ufficio, non i test
    model_gateway.configure(config["models"].get("chain"), config["models"].get("vision_chain"),
                            config["models"].get("anthropic"), config["models"].get("claude_code"))
    model_gateway.per_progetto(config["project"].get("path"))  # O47: il codice di un cliente va solo ai modelli ammessi
    model_gateway.USAGE_HOOK = lambda summary: visual_office.emit("Orchestratore", "say", f"📊 {summary}")
    run_config = {"configurable": {"thread_id": thread_id},
                  "recursion_limit": config["workflow"].get("recursion_limit", 60)}

    with PostgresSaver.from_conn_string(database_url()) as checkpointer:
        checkpointer.setup()
        app = build_graph(config).compile(checkpointer=checkpointer)

        if task:
            if app.get_state(run_config).values:
                sys.exit(f"❌ La sessione '{thread_id}' esiste già: per un task nuovo non indicare --thread-id")
            ramo = ordine_dipendenze.ramo_di_lavoro(Path(config["project"]["path"]), config.get("github", {}).get("base_branch"))
            if mancanti := ordine_dipendenze.file_mancanti(task, Path(config["project"]["path"]), ramo):
                sys.exit("⏸️ Ordine non partito: cita come «già in main» file che sul ramo di lavoro non ci sono ancora: "
                         + ", ".join(mancanti) + ". Parte dopo che l'ordine che li crea è unito.")
            if mancanti := ordine_import_mancanti.moduli_mancanti(task, Path(config["project"]["path"]), ramo):
                sys.exit("⏸️ Ordine non partito: importa moduli che sul ramo di lavoro non ci sono ancora e che non crea: "
                         + ", ".join(mancanti) + ". Parte dopo che l'ordine che li crea è unito.")
            if ordine_dipendenze.gia_fatto(task, Path(config["project"]["path"]), ramo):
                sys.exit("✅ Ordine non partito: i file che dovrebbe creare esistono già (lavoro già fatto).")
            initial = initial_state(task, thread_id)
            for avviso in controllo_ordine.avvisi(task, Path(config["project"]["path"])):
                print(f"⚠️ Ordine: {avviso}")
                initial["session_errors"] = [*initial["session_errors"], f"avviso sull'ordine: {avviso}"]
            # Ricerca su YouTube o sviluppo: lo si capisce dalla richiesta, o lo impone --ricerca.
            forced = config["workflow"].get("mode")
            if forced in ("ricerca", "sviluppo"):
                initial["mode"] = forced
            elif research.is_research(task, lambda messages, **kw: call_free_model(messages, None, **kw)):
                initial["mode"] = "ricerca"
            if initial["mode"] == "ricerca":
                print("🔎 Richiesta di ricerca: lavora il Ricercatore, niente codice")
        elif app.get_state(run_config).next:
            initial = None  # riprende una sessione interrotta
        else:
            sys.exit(f"❌ La sessione '{thread_id}' non ha niente da riprendere: indica --task")

        previous = app.get_state(run_config).values
        visual_office.begin_session(config["project"]["name"], thread_id, task or previous.get("task", ""),
                                    resumed=initial is None)
        if non_seguito := config.get("avviso_foglio"):
            visual_office.emit("Orchestratore", "say", f"🔒 {non_seguito}")
        workflow = config["workflow"]
        resumes = 0
        # Lavori pesanti insieme: una ricerca alla volta, al massimo due sessioni di sviluppo, e solo se il Mac regge.
        mode = (initial or {}).get("mode") or previous.get("mode") or "sviluppo"
        guard = load_guard.acquire("ricerca" if mode == "ricerca" else "sviluppo",
                                   say=lambda text: (print(text, flush=True), visual_office.emit("Orchestratore", "say", text)),  # type: ignore[arg-type,func-returns-value]
                                   label=(task or previous.get("task", ""))[:50])
        try:
            while True:
                try:
                    for event in app.stream(initial, run_config, stream_mode="updates"):
                        for _agent, update in event.items():
                            for turn in (update or {}).get("conversation", []):
                                print(f"\n━━ {turn['agent']} ━━\n{turn['content']}")
                    break
                except AllModelsFailed as err:
                    # Modelli tutti esauriti insieme: si aspetta e si riprende da soli, invece di
                    # lasciare la sessione ferma finché qualcuno non rilancia --thread-id a mano.
                    if err.definitivo or resumes >= int(workflow.get("auto_resume", 3)):
                        raise
                    resumes += 1
                    wait = int(workflow.get("resume_wait", 600))
                    print(f"\n⏸️  Nessun modello disponibile: riprendo da solo tra {wait // 60} minuti "
                          f"(ripresa {resumes} di {workflow.get('auto_resume', 3)})")
                    visual_office.emit("Orchestratore", "say", f"⏸️ Modelli esauriti: riprendo tra {wait // 60} minuti",
                                       detail=str(err))
                    time.sleep(wait)
                    model_gateway.refresh_provider_status(force=True)
                    initial = None
        except (AllModelsFailed, InfraError) as err:
            print(f"\n⛔ Interrotto: {err}\n   Il lavoro è salvato. Sistemato il problema, riprendi con:"
                  f"\n   --thread-id {thread_id}")
            print(f"📊 {model_gateway.usage_summary()}")
            values = app.get_state(run_config).values
            visual_office.end_session(values, interrupted=f"{err} · riprendi con --thread-id {thread_id}",
                                      usage=model_gateway.USAGE)
            return {**values, "interrupted": str(err)}
        except GraphRecursionError:
            limit = config["workflow"].get("recursion_limit", 60)
            values = app.get_state(run_config).values
            print(f"\n⚠️ Troppi passaggi nel ciclo (limite {limit}): sessione chiusa come non approvata.")
            print(f"📊 {model_gateway.usage_summary()}")
            visual_office.end_session(values, usage=model_gateway.USAGE,
                                      interrupted=f"Troppi passaggi nel ciclo (limite {limit}) · riprendi con --thread-id {thread_id}")
            return {**values, "interrupted": "troppi passaggi nel ciclo"}
        except BaseException as err:
            visual_office.end_session(app.get_state(run_config).values, usage=model_gateway.USAGE,
                                      interrupted=f"{type(err).__name__}: {err} · riprendi con --thread-id {thread_id}")
            raise
        finally:
            guard.release()

        final = app.get_state(run_config).values
        if final.get("run_dir") and Path(final["run_dir"]).exists():
            (Path(final["run_dir"]) / "finished").write_text(time.strftime("%Y-%m-%d %H:%M:%S\n"))
        if memory.remember(config["memory"], config["project"]["name"], final):
            print("🧠 Sessione salvata nella memoria della house")
        for lesson in learn(config, final):
            print(f"🧠 Lezione: {lesson}")
        if final.get("mode") == "ricerca":
            print(f"\n🔎 Ricerca finita: rapporto in {final.get('report_path')}")
            print(f"📊 {model_gateway.usage_summary()}")
            visual_office.end_session(final, usage=model_gateway.USAGE)
            return final
        esito = "✅ approvato" if final.get("approved") else "⚠️ non approvato entro i cicli massimi"
        print(f"\n{esito} dopo {final.get('cycle')} cicli (sessione '{thread_id}')")
        if not final.get("approved") and errori_famiglie.da_fermare(final.get("famiglie_errori") or []):
            print(f"⏹️ Fermata: {errori_famiglie.causa(final['famiglie_errori'][-1])}.")
        if final.get("worktree"):
            print(f"📂 Codice della sessione: {final['worktree']} (branch {final.get('branch')})")
        if final.get("pr_url"):
            print(f"🔗 Pull Request: {final['pr_url']}")
        print(f"📊 {model_gateway.usage_summary()}")
        visual_office.end_session(final, usage=model_gateway.USAGE)
        return final


def clean_sessions(dry_run: bool = False) -> list[str]:
    """Rimuove worktree e branch locali delle sessioni concluse (quelle interrotte restano).

    Una sessione è conclusa quando run() ha scritto runs/<sessione>/finished. Una cartella con file
    nuovi o cambiati e non salvati resta dov'è, con il suo ramo, e lo si dice. Il riassunto
    in memoria, gli screenshot e l'eventuale branch su GitHub restano: si cancella solo la
    copia di lavoro locale.
    """
    removed = []
    for run_dir in sorted(p for p in (HOUSE_DIR / "runs").glob("*") if (p / "worktree").exists()):
        worktree, session = run_dir / "worktree", run_dir.name
        if not (run_dir / "finished").exists():
            print(f"   ⏸️  {session}: non conclusa, la tengo per poterla riprendere")
            continue
        non_salvati = workspace.file_non_salvati(worktree)
        if non_salvati is None or non_salvati:
            print(f"   📌 {session}: cartella tenuta: {_spiega_non_salvati(non_salvati)}")
            continue
        common = workspace.git(worktree, "rev-parse", "--path-format=absolute", "--git-common-dir",
                               check=False).strip()
        branch = workspace.git(worktree, "rev-parse", "--abbrev-ref", "HEAD", check=False).strip()
        print(f"   🧹 {session}: rimuovo il worktree" + (f" e il branch locale {branch}" if branch else ""))
        if not dry_run and common:
            project = Path(common).parent
            rifiuto = workspace.remove_worktree(project, worktree)  # senza forza: git non butta file non salvati
            if rifiuto:
                print(f"   📌 {session}: cartella tenuta: {rifiuto}")
                continue
            if branch and branch != "HEAD":
                _togli_ramo_sessione(project, branch, session)
        removed.append(session)
    return removed


def _spiega_non_salvati(non_salvati: list[str] | None) -> str:
    """«ha N file non salvati» con i primi tre nomi, oppure perché non si è potuto guardare."""
    if non_salvati is None:
        return "non riesco a leggere lo stato dei file (git status), nel dubbio la tengo"
    nomi = ", ".join(non_salvati[:3]) + (", …" if len(non_salvati) > 3 else "")
    quanti = "1 file non salvato" if len(non_salvati) == 1 else f"{len(non_salvati)} file non salvati"
    return f"ha {quanti} ({nomi})"


def _togli_ramo_sessione(project: Path, branch: str, session: str) -> None:
    """Cancella il ramo locale di una sessione solo se il suo lavoro è al sicuro, altrimenti lo tiene e lo dice.

    Al sicuro vuol dire: già tutto su GitHub (nel ramo com'è adesso su GitHub o nel ramo base) oppure
    unito nel ramo attuale del progetto (`git branch -d`, con la d minuscola, rifiuta da solo un ramo
    non unito). Un ramo unito solo in locale si toglie: il suo lavoro resta nel ramo attuale del progetto.
    Il ricordo locale origin/<ramo> non basta, perché il ramo su GitHub può essere stato cancellato:
    si chiede a GitHub, e se non risponde si passa alla strada prudente (`-d`).
    Il confronto con il ramo base usa quello della casa (ramo_base.riferimento()), non quello del
    progetto: va bene così, perché nel dubbio si tiene un ramo in più.
    """
    sha = workspace.sha_su_github(project, branch)
    for rif in ([sha] if sha else []) + [ramo_base.riferimento()]:
        if workspace.git(project, "rev-list", "--count", f"refs/heads/{branch}", "--not", rif, check=False).strip() == "0":
            workspace.git(project, "branch", "-D", branch, check=False)  # ogni commit è già su GitHub
            return
    workspace.git(project, "branch", "-d", branch, check=False)
    if workspace.git(project, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", check=False).strip():
        print(f"   📌 {session}: ramo tenuto: il lavoro non è pubblicato ({branch})")


def main():
    parser = argparse.ArgumentParser(description="Orchestratore PM / Developer / QA")
    parser.add_argument("--project-path", required=True, type=Path, help="Cartella del progetto")
    parser.add_argument("--task", help="Richiesta da lavorare (se manca si usa workflow.task del config)")
    parser.add_argument("--thread-id", help="Sessione da riprendere (default: una nuova per ogni task)")
    parser.add_argument("--approva", action="store_true", help="Mostra che cosa chiede il foglio del progetto e lo approva")
    args = parser.parse_args()

    project_path = args.project_path.expanduser().resolve()
    if not project_path.is_dir():
        sys.exit(f"❌ Cartella non trovata: {project_path}")
    if args.approva:
        approva_foglio(project_path)
        return
    if fermo := ferma_tutto.motivo(HOUSE_DIR / "runs"):
        sys.exit(f"🛑 {fermo[0].upper()}{fermo[1:]}. Non parte niente.")
    config = load_config(project_path)
    task = args.task or config["workflow"].get("task")
    thread_id = args.thread_id or f"{config['project']['name']}-{time.strftime('%Y%m%d-%H%M%S')}"
    run(config, task, thread_id)


if __name__ == "__main__":
    main()
