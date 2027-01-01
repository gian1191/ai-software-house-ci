#!/usr/bin/env python3
"""Punto di ingresso della Ai-Software-House.

Controlla che i servizi locali siano pronti, carica il house-config.json del progetto
(se manca lo crea dall'esempio, deducendo dal progetto quello che può) e avvia il ciclo
Product_Manager -> Developer_Agent -> QA_Agent di orchestrator.py.

Uso:
    ~/Ai-Software-House/.venv/bin/python ~/Ai-Software-House/start_house.py \
        --project-path ~/progetti/mio-progetto \
        --task "Aggiungi l'esportazione in CSV"

Ogni --task apre una sessione nuova. Per riprendere una sessione interrotta:
    ... start_house.py --project-path ... --thread-id Pianificatore-20261021-1048

Per togliere i worktree delle sessioni concluse (runs/<sessione>/worktree):
    ... start_house.py --clean
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import psycopg
import requests
from dotenv import load_dotenv

HOUSE_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(HOUSE_DIR))
# Se la casa parte da un servizio (l'ufficio, un avvio automatico) può avere un PATH povero e non trovare gh, git o node:
# si aggiungono in fondo le cartelle dei programmi di Homebrew.
for _cartella in ("/opt/homebrew/bin", "/usr/local/bin"):
    if _cartella not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = os.pathsep.join(filter(None, [os.environ.get("PATH", ""), _cartella]))
load_dotenv(HOUSE_DIR / ".env")

from orchestrator import clean_sessions, database_url, load_config, run  # noqa: E402
from tools import ferma_tutto, portachiavi, project_config  # noqa: E402

COMPOSE_HINT = f"docker compose -f {HOUSE_DIR / 'databases' / 'docker-compose.yml'} up -d"


DATABASE_URL_ROTTO = ("l'indirizzo del database (DATABASE_URL) non è scritto bene: i caratteri speciali della password "
                      "vanno scritti con il codice %, per esempio %20 per lo spazio e %25 per il segno %")


def check_postgres() -> str:
    try:
        collegamento = psycopg.connect(database_url(), connect_timeout=5)
    except psycopg.ProgrammingError:  # B96: il messaggio di psycopg contiene la password: se ne dice uno fisso
        raise RuntimeError(DATABASE_URL_ROTTO) from None
    with collegamento as conn:
        row = conn.execute("SHOW server_version").fetchone()
        assert row is not None
        version = row[0]
    return f"PostgreSQL {version}"


def check_chromadb() -> str:
    url = os.getenv("CHROMA_URL", "http://localhost:8000")
    requests.get(f"{url}/api/v2/heartbeat", timeout=5).raise_for_status()
    return f"ChromaDB su {url}"


def _elenco_con_la_chiave() -> dict:
    base = os.getenv("FREELLMAPI_BASE_URL", "http://localhost:3001/v1").rstrip("/")
    key = os.getenv("FREELLMAPI_API_KEY")
    if not key:
        raise RuntimeError("FREELLMAPI_API_KEY vuota nel .env")
    requests.get(f"{base.removesuffix('/v1')}/api/ping", timeout=5).raise_for_status()
    models = requests.get(f"{base}/models", headers={"Authorization": f"Bearer {key}"}, timeout=10)
    models.raise_for_status()
    return models.json()


def _elenco_col_biglietto() -> dict:
    """Dove c'è il portachiavi la casa non deve avere la chiave: se la trova non parte, e dice di toglierla (O51)."""
    if os.getenv("FREELLMAPI_API_KEY"):
        raise RuntimeError("su questa macchina le chiavi le tiene il portachiavi: togli FREELLMAPI_API_KEY dal file .env")
    return json.loads(portachiavi.chiedi_ai_modelli("elenco", attesa=10).corpo)


def check_freellmapi(config: dict) -> str:
    elenco = _elenco_col_biglietto() if portachiavi.c_e() else _elenco_con_la_chiave()
    import model_gateway

    model_gateway.configure(config["models"].get("chain"), config["models"].get("vision_chain"),
                            config["models"].get("anthropic"), config["models"].get("claude_code"))
    MODEL_CHAIN = [m for m in model_gateway.MODEL_CHAIN
                   if not model_gateway.is_claude(m) and not model_gateway.is_claude_code(m)]
    available = {m["id"] for m in elenco["data"] if m.get("available")}
    missing = [m for m in MODEL_CHAIN if m not in available]
    if len(missing) == len(MODEL_CHAIN):
        raise RuntimeError(f"nessun modello della cascata è disponibile: {', '.join(missing)}")
    note = f" (non disponibili: {', '.join(missing)})" if missing else ""
    return f"FreeLLMAPI, {len(MODEL_CHAIN) - len(missing)}/{len(MODEL_CHAIN)} modelli pronti{note}"


def check_claude(config: dict) -> str:
    """Solo informativo: Claude è un'aggiunta a pagamento, la sua assenza non ferma la house."""
    import model_gateway

    claude = config["models"].get("anthropic") or {}
    model_gateway.configure(anthropic=claude)
    reason = model_gateway.claude_ready()
    if reason:
        return f"Claude non in uso, solo modelli gratuiti ({reason})"
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return "Claude non in uso: manca il pacchetto anthropic (pip install -r requirements.txt)"
    roles = ", ".join(claude.get("roles") or []) or "nessun ruolo"
    return (f"💳 Claude A PAGAMENTO attivo: {claude.get('model')} per {roles}, "
            f"budget {claude.get('budget_usd')}$ a sessione")


def check_claude_code(config: dict) -> str:
    """Solo informativo: l'abbonamento è facoltativo, senza si usano i modelli gratuiti."""
    import model_gateway

    option = config["models"].get("claude_code") or {}
    model_gateway.configure(claude_code=option)
    reason = model_gateway.claude_code_ready()
    if reason:
        return f"Abbonamento Claude non in uso ({reason})"
    command = model_gateway.claude_code_command()
    assert command is not None
    status = subprocess.run([command, "auth", "status"], capture_output=True,
                            text=True, timeout=30,
                            env={k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"})
    try:
        logged_in = json.loads(status.stdout).get("loggedIn")
    except ValueError:
        logged_in = False
    if not logged_in:
        return ("⚠️  Abbonamento Claude acceso ma Claude Code non è collegato: lancia start_house.py --claude-login "
                "(fino ad allora si usano i modelli gratuiti)")
    roles = ", ".join(option.get("roles") or []) or "nessun ruolo"
    return f"Abbonamento Claude attivo: {option.get('model')} per {roles} (consuma i limiti del piano)"


def check_appium(config: dict) -> str:
    url = config["mobile"]["appium_url"]
    requests.get(f"{url}/status", timeout=5).raise_for_status()
    return f"Appium su {url}"


def preflight(config: dict) -> bool:
    checks = [("PostgreSQL", check_postgres, COMPOSE_HINT),
              ("ChromaDB", check_chromadb, COMPOSE_HINT),
              ("FreeLLMAPI", lambda: check_freellmapi(config),
               "guarda lo stato: sudo python3 -I /opt/portachiavi/portachiavi.py stato" if portachiavi.c_e()
               else "apri http://localhost:3001 e controlla chiavi e modelli")]
    checks.append(("Claude", lambda: check_claude(config), "controlla ANTHROPIC_API_KEY nel .env"))
    checks.append(("Abbonamento Claude", lambda: check_claude_code(config), "lancia start_house.py --claude-login"))
    if config["mobile"]["enabled"]:
        checks.append(("Appium", lambda: check_appium(config), "avvia 'appium' in un terminale"))

    print("🔎 Controllo dei servizi locali")
    ok = True
    for name, check, hint in checks:
        try:
            print(f"   ✅ {check()}")
        except Exception as err:  # noqa: BLE001
            ok = False
            print(f"   ❌ {name}: {err}\n      → {hint}")
    return ok


def apply_model_choice(config: dict, claude: str | None, roles: str, free: bool) -> None:
    """Scelta dei modelli per questa sessione, dalla riga di comando: house-config.json non cambia."""
    if free:
        config["models"]["anthropic"]["enabled"] = False
        config["models"]["claude_code"]["enabled"] = False
    elif claude:
        config["models"]["claude_code"].update(
            enabled=True, model=claude, roles=[r.strip() for r in roles.split(",") if r.strip()] or ["*"])
        import model_gateway

        model_gateway.clear_cooldowns(model_gateway.CLAUDE_CODE_PREFIX)  # chiesto a mano: si riprova subito


def background_argv(args: argparse.Namespace) -> list[str]:
    """Costruisce argv per il processo in background dai valori parsati da argparse.

    Esclude --sfondo per evitare ricorsione. Mantiene lo stesso ordine della costruzione inline originale.
    """
    new_argv: list[str] = []
    if args.project_path:
        new_argv.extend(["--project-path", str(args.project_path)])
    if args.task:
        new_argv.extend(["--task", args.task])
    if args.thread_id:
        new_argv.extend(["--thread-id", args.thread_id])
    if getattr(args, "thread_claude", None):
        new_argv.extend(["--thread-claude", args.thread_claude])
    if args.claude:
        new_argv.extend(["--claude", args.claude])
        new_argv.extend(["--claude-ruoli", args.claude_ruoli])
    if args.free:
        new_argv.append("--free")
    if args.ricerca:
        new_argv.append("--ricerca")
    if args.sviluppo:
        new_argv.append("--sviluppo")
    if args.claude_login:
        new_argv.append("--claude-login")
    if args.clean:
        new_argv.append("--clean")
    return new_argv


def main():
    parser = argparse.ArgumentParser(description="Avvia la Ai-Software-House su un progetto")
    parser.add_argument("--project-path", type=Path, help="Cartella del progetto")
    parser.add_argument("--task", help="L'ordine da eseguire")
    parser.add_argument("--thread-id", help="Riprende questa sessione invece di aprirne una nuova")
    parser.add_argument("--thread-claude", help="Nome del thread di Claude che ha lanciato il lavoro (si vede nell'ufficio)")
    parser.add_argument("--clean", action="store_true", help="Rimuove i worktree delle sessioni concluse")
    parser.add_argument("--claude", metavar="MODELLO",
                        help="Solo per questa sessione usa Claude con il tuo abbonamento (opus, sonnet, haiku), "
                             "poi i modelli gratuiti se non risponde. Vince su house-config.json")
    parser.add_argument("--claude-ruoli", default="*",
                        help="Agenti che usano Claude con --claude, separati da virgola (default: tutti)")
    parser.add_argument("--claude-login", action="store_true",
                        help="Collega una volta Claude Code al tuo abbonamento (si apre il browser)")
    parser.add_argument("--free", action="store_true",
                        help="Solo per questa sessione usa soltanto i modelli gratuiti, anche se Claude è acceso")
    parser.add_argument("--ricerca", action="store_true",
                        help="Tratta il task come ricerca su YouTube (di solito lo capisce da sola)")
    parser.add_argument("--sviluppo", action="store_true",
                        help="Tratta il task come sviluppo anche se parla di video o canali")
    parser.add_argument("--sfondo", action="store_true",
                        help="Lavora in un processo staccato che sopravvive al terminale o alla sessione che "
                             "l'ha lanciato; l'uscita va in runs/house-<ora>.log")
    args = parser.parse_args()
    # Con l'uscita rediretta su file Python la tiene in un buffer: l'avanzamento non si vedeva nel log.
    sys.stdout.reconfigure(line_buffering=True)

    if not args.claude_login and (fermo := ferma_tutto.motivo(HOUSE_DIR / "runs")):
        sys.exit(f"🛑 {fermo[0].upper()}{fermo[1:]}. Non parte niente.")

    if args.sfondo:
        log = HOUSE_DIR / "runs" / f"house-{time.strftime('%Y%m%d-%H%M%S')}.log"
        log.parent.mkdir(exist_ok=True)
        # Costruisci argv dai valori parsati da argparse (non da sys.argv) per evitare
        # problemi di sicurezza (S8705) e shell injection. Esclude --sfondo.
        new_argv = background_argv(args)
        with open(log, "w") as out:
            # Sessione di processo propria: chiudere chi l'ha lanciata non la ferma più.
            proc = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), *new_argv], cwd=HOUSE_DIR,
                                    stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                    start_new_session=True)
        print(f"🌙 La house lavora in sottofondo (processo {proc.pid}), log in {log}")
        return

    if args.claude_login:
        import model_gateway

        command = model_gateway.claude_code_command()
        if not command:
            sys.exit("❌ Claude Code non trovato: installalo con curl -fsSL https://claude.ai/install.sh | bash")
        env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
        sys.exit(subprocess.run([command, "auth", "login", "--claudeai"], env=env).returncode)
    if args.clean:
        removed = clean_sessions()
        print(f"✅ {len(removed)} sessioni pulite")
        return
    if not args.project_path:
        parser.error("--project-path è obbligatorio (tranne con --clean)")

    project_path = args.project_path.expanduser().resolve()
    if not project_path.is_dir():
        sys.exit(f"❌ Cartella non trovata: {project_path}")
    # Progetto senza configurazione: la si crea dall'esempio, con quello che si deduce dal progetto.
    created = project_config.ensure_config(project_path)
    if created:
        print(f"🆕 Creato {project_path / 'house-config.json'} dedotto dal progetto (controllalo):\n"
              f"{project_config.summary(created)}")
    if not args.task and not args.thread_id:
        sys.exit("❌ Indica --task (nuovo lavoro) oppure --thread-id (riprende una sessione)")

    config = load_config(project_path)
    apply_model_choice(config, args.claude, args.claude_ruoli, args.free)
    if args.ricerca or args.sviluppo:
        config["workflow"]["mode"] = "ricerca" if args.ricerca else "sviluppo"
    print(f"🏠 Progetto: {config['project']['name']} ({project_path})")
    if not preflight(config):
        sys.exit("\n❌ Servizi non pronti: sistemali e rilancia.")

    # Una sessione nuova per ogni task, così non eredita conversazione e branch del precedente.
    if args.thread_claude:
        os.environ["HOUSE_THREAD_CLAUDE"] = args.thread_claude[:80]  # lo legge l'ufficio all'inizio della sessione
    thread_id = args.thread_id or f"{config['project']['name']}-{time.strftime('%Y%m%d-%H%M%S')}"
    print(f"🧵 Sessione: {thread_id}\n🚀 Task: {args.task or '(ripresa)'}")
    final = run(config, args.task, thread_id)
    sys.exit(0 if final.get("approved") and not final.get("interrupted") else 1)


if __name__ == "__main__":
    main()
