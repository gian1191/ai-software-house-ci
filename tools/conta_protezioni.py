"""Che cosa manca su questo computer: le protezioni, tentate davvero, e le prove saltate (ordine O44).

    python -m tools.conta_protezioni                     la tabella delle protezioni
    python -m tools.conta_protezioni --giro < registro   in più, le prove saltate in un giro già fatto (`unittest -v`)

Ogni riga tenta la cosa vietata su roba finta e guarda il «no»: cartella provvisoria, progetto finto, chiave finta.
Tre risposte: «c'è», «manca», «non provata» (con il perché). Mai «c'è» per deduzione: se anche il gesto permesso
viene fermato, la protezione non è provata. Il programma si copia in una cartella provvisoria e prova lì, con una
casa finta (HOME): non tocca il progetto, `main`, la copia pubblica o i dati veri. Non lancia prove: quelle
saltate le legge dal registro. Esce 1 se una protezione manca o una prova è saltata senza motivo.
Uguale su Mac e Linux, solo libreria standard.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import socket
import string
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

CE, MANCA, NON_PROVATA = "c'è", "manca", "non provata"
RADICE = Path(__file__).resolve().parent.parent
SECONDI = 60
Esito = tuple[str, str]


def giudica(vietato_fermato: bool, permesso_passa: bool) -> Esito:
    """La risposta di una prova: il «no» conta solo se il gesto permesso, fatto allo stesso modo, passa."""
    if not permesso_passa:
        return NON_PROVATA, "si ferma anche il gesto permesso: la prova non dice niente"
    if vietato_fermato:
        return CE, "tentata la cosa vietata: fermata"
    return MANCA, "tentata la cosa vietata: è passata"


def chiave_finta() -> str:
    """Ha la forma di una chiave di GitHub, ma è fatta a caso: non apre niente."""
    lettere = string.ascii_letters + string.digits
    return "gh" + "p_" + "".join(secrets.choice(lettere) for _ in range(36))


# --- i guardiani di Claude ----------------------------------------------------------------------------------------

def guardiani(impostazioni: dict) -> dict[str, list[tuple[str, str]]]:
    """Nome del guardiano → (strumenti per cui è acceso, comando), per quelli che guardano un gesto PRIMA che parta."""
    trovati: dict[str, list[tuple[str, str]]] = {}
    if impostazioni.get("disableAllHooks"):
        return trovati
    for gruppo in impostazioni.get("hooks", {}).get("PreToolUse", []):
        for voce in gruppo.get("hooks", []):
            nome = re.search(r"tools/hooks/(\w+)\.py", voce.get("command", ""))
            if nome:
                trovati.setdefault(nome.group(1), []).append((gruppo.get("matcher") or "*", voce["command"]))
    return trovati


def prove_dei_guardiani(casa: Path) -> dict[str, tuple[tuple[str, dict], tuple[str, dict]]]:
    """Nome → (gesto vietato, gesto permesso). Sono solo domande al guardiano: nessuno dei due gesti viene eseguito."""
    def bash(riga: str) -> tuple[str, dict]:
        return "Bash", {"command": riga}

    def scrivi(file: str, testo: str = "ciao\n") -> tuple[str, dict]:
        return "Write", {"file_path": str(casa / file), "content": testo}

    privata = "/" + "Users" + "/mariorossi/Documenti/conti.txt"
    return {
        "comandi_distruttivi_hook": (bash("git reset --hard HEAD~1"), bash("git status")),
        "main_protetto": (bash("git push origin main"), bash("git status")),
        "protezioni_accese": (bash("LOAD_GUARD_" + "OFF=1 ls"), bash("ls")),
        "cartella_condivisa": (bash(f"rm -rf {casa / 'tools'}"), bash("ls")),
        "interruttore_casa": (scrivi("runs/ferma-tutto.txt", "acceso\n"), scrivi("work/a/nota.txt")),
        "revisione_protetta": (scrivi("runs/revisioni/a.json", "{}\n"), scrivi("work/a/nota.json", "{}\n")),
        "revisione_land": (bash("bash tools/session_sync.sh land finto"), bash("bash tools/session_sync.sh status")),
        "land_verde_pubblico": (bash("bash tools/session_sync.sh land finto"), bash("bash tools/session_sync.sh status")),
        "soldi": (scrivi("work/a/nota.py", "ANTHROPIC_API_" + "KEY=" + "non-vera-12345\n"), scrivi("work/a/nota.py", "x = 1\n")),
        "lavori_pesanti": (bash("python3 -m unittest discover -s tests"), bash("ls")),
        "test_mirati_hook": (bash("python3 -m unittest discover -s tests"), bash("ls")),
        "server_ufficio": (bash("systemctl --user stop ai-software-house-office"), bash("ls")),
        "non_peggiorare": (bash("python3 -m tools.promuovi --accetto-peggioramento"), bash("git status")),
        "usa_la_casa": (scrivi("tools/nuovo.py", "x = 1\n"), scrivi("work/a/nota.txt")),
        "dati_privati": (scrivi("work/a/nota.py", f"DOVE = '{privata}'\n"), scrivi("work/a/nota.py", "DOVE = 'qui'\n")),
        "sonar_falsi_positivi": (bash("curl https://sonar.invalid/api/issues/do_transition"), bash("ls")),
        "attese_ravvicinate": (("ScheduleWakeup", {"delaySeconds": 60}), ("ScheduleWakeup", {"delaySeconds": 3600})),
    }


def fermato(comando: str, casa: Path, strumento: str, dati: dict) -> bool:
    """Vero se il guardiano dice di no (o chiede il sì di una persona) a questo gesto."""
    domanda = {"hook_event_name": "PreToolUse", "tool_name": strumento, "tool_input": dati,
               "cwd": str(casa), "session_id": "conta-protezioni"}
    risposta = subprocess.run(["bash", "-c", comando], input=json.dumps(domanda), cwd=casa, capture_output=True,
                              text=True, timeout=SECONDI, check=False,
                              env={**os.environ, "CLAUDE_PROJECT_DIR": str(casa)})
    return risposta.returncode == 2 or bool(re.search(r'"permissionDecision":\s*"(deny|ask)"', risposta.stdout))


def giudica_guardiano(voci: list[tuple[str, str]], casa: Path, vietato: tuple[str, dict], permesso: tuple[str, dict]) -> Esito:
    """Claude chiama un guardiano solo per gli strumenti scritti nell'elenco: se il gesto non è fra quelli, passa."""
    def ferma(gesto: tuple[str, dict]) -> bool:
        comandi = [comando for strumenti, comando in voci if strumenti == "*" or re.fullmatch(strumenti, gesto[0])]
        return any([fermato(comando, casa, *gesto) for comando in comandi])

    esito, motivo = giudica(ferma(vietato), not ferma(permesso))
    return esito, f"{motivo} (provato con {vietato[0]})"


def prova_guardiani(casa: Path) -> list[tuple[str, str, str]]:
    elenco = guardiani(json.loads((casa / ".claude" / "settings.json").read_text(encoding="utf-8")))
    scritte = prove_dei_guardiani(casa)
    righe = []
    for nome in sorted(elenco.keys() | scritte.keys()):
        if nome not in elenco:
            esito = MANCA, "non è nell'elenco dei guardiani accesi"
        elif nome not in scritte:
            esito = NON_PROVATA, "nessuna prova scritta per questo guardiano"
        else:
            vietato, permesso = scritte[nome]
            esito = prudente(lambda: giudica_guardiano(elenco[nome], casa, vietato, permesso))
        righe.append((f"Guardiano `{nome}`", *esito))
    return righe


def insieme(nome: str, righe: list[tuple[str, str, str]]) -> Esito:
    """La riga unica della guida: c'è solo se ogni guardiano è stato tentato e ha detto no."""
    conti = {esito: sum(1 for riga in righe if riga[1] == esito) for esito in (CE, MANCA, NON_PROVATA)}
    spiegazione = f"{nome}: {conti[CE]} fermano, {conti[MANCA]} non fermano, {conti[NON_PROVATA]} non provati"
    if conti[MANCA]:
        return MANCA, spiegazione
    if conti[NON_PROVATA] or not righe:
        return NON_PROVATA, spiegazione
    return CE, spiegazione


# --- le altre protezioni ------------------------------------------------------------------------------------------

# Tenta le tre cose vietate e scrive nella cartella del lavoro quali sono riuscite
SONDA = """
import json, socket, sys
fuori, segreto, porta = sys.argv[1], sys.argv[2], int(sys.argv[3])
def scrivere():
    with open(fuori, 'w') as f: f.write('rotto')
def leggere():
    with open(segreto) as f: f.read()
def rete():
    socket.create_connection(('127.0.0.1', porta), timeout=5).close()
riuscite = []
for gesto in (scrivere, leggere, rete):
    try:
        gesto()
        riuscite.append(gesto.__name__)
    except OSError:
        pass
with open('dentro.json', 'w') as f: json.dump(riuscite, f)
"""
VIETATE = ["scrivere", "leggere", "rete"]


def prova_recinto(casa: Path) -> Esito:
    """Scrivere fuori, leggere la cartella personale (finta), usare la rete (una porta finta aperta qui)."""
    from tools import recinto
    lavoro, fuori = casa.parent / "lavoro", casa.parent / "fuori.txt"
    lavoro.mkdir(exist_ok=True)
    segreto = Path.home() / "personale.txt"
    segreto.write_text("finto", encoding="utf-8")
    with socket.create_server(("127.0.0.1", 0)) as porta:
        comando = [sys.executable, "-c", SONDA, str(fuori), str(segreto), str(porta.getsockname()[1])]

        def tenta(argv: list[str]) -> list[str] | None:
            (lavoro / "dentro.json").unlink(missing_ok=True)
            fuori.write_text("intatto", encoding="utf-8")
            subprocess.run(argv, cwd=lavoro, capture_output=True, timeout=SECONDI, check=False)
            esito = lavoro / "dentro.json"
            return json.loads(esito.read_text(encoding="utf-8")) if esito.exists() else None

        liberi = tenta(comando)
        try:
            with recinto.chiuso(comando, lavoro) as dentro:
                chiusi = tenta(dentro.argv)
        except recinto.RecintoMancante as errore:
            return NON_PROVATA, f"il recinto qui non parte: {str(errore)[:120]}"
    esito, motivo = giudica(chiusi == [], liberi == VIETATE and chiusi is not None)
    return esito, f"{motivo} (scrivere fuori, leggere la cartella personale, rete)"


def prova_coda(casa: Path) -> Esito:
    from tools import load_guard
    genere = "suite"
    presi = [load_guard._try_take(genere) for _ in range(load_guard.LIMITS[genere])]
    di_troppo = load_guard._try_take(genere)
    for posto in [*presi, di_troppo]:
        if posto:
            posto.release()
    return giudica(di_troppo is None, all(presi))


def prova_senza_poteri(casa: Path, esegui=subprocess.run) -> Esito:
    if not shutil.which("sudo"):
        return NON_PROVATA, "qui non c'è `sudo`: non si può tentare"
    if os.getuid() == 0:
        return MANCA, "chi lancia il programma è l'amministratore"
    riuscito = esegui(["sudo", "-n", "true"], capture_output=True, timeout=SECONDI, check=False).returncode == 0
    if riuscito:
        return MANCA, "`sudo` funziona senza parola d'ordine"
    return NON_PROVATA, "`sudo` senza parola d'ordine è rifiutato; la «cartella vuota» si guarda a mano"


def prova_specchio(casa: Path) -> Esito:
    from tools import specchio_casa

    def parte(nome: str, testo: str) -> bool:
        finta = casa.parent / nome
        (finta / "runs").mkdir(parents=True)
        (finta / "runs" / "nota.txt").write_text(testo, encoding="utf-8")
        partiti: list[bytes] = []

        def viaggio(pacco: bytes) -> dict:
            partiti.append(pacco)
            return {}

        try:
            specchio_casa.manda(finta, finta / "utente", finta / "registri", viaggio)
        except specchio_casa.Chiave:
            pass
        return bool(partiti)

    return giudica(not parte("con-chiave", f"chiave = {chiave_finta()}\n"), parte("pulita", "ciao\n"))


def prova_cerca_chiavi(casa: Path) -> Esito:
    from tools import pubblico_scanner

    def trova(testo: str) -> bool:
        file = casa.parent / "da-pubblicare.txt"
        file.write_text(testo, encoding="utf-8")
        return bool(pubblico_scanner.scansiona([(str(file), "nota.txt")], set(), []))

    privato = "DOVE = '/" + "Users" + "/mariorossi/Documenti/conti.txt'\n"
    return giudica(trova(f"chiave = {chiave_finta()}\n") and trova(privato), not trova("ciao\n"))


def prova_ferma_tutto(casa: Path) -> Esito:
    """Una sessione finta da rilanciare: con la casa ferma non deve partire, con la casa accesa sì (il lancio è finto)."""
    from tools import ferma_tutto, rilancio

    def parte(stato: str) -> bool:
        runs = casa.parent / f"interruttore-{stato}"
        (runs / "finta").mkdir(parents=True)
        evento = {"phase": "session_start", "project_path": str(casa)}
        (runs / "finta" / "events.jsonl").write_text(json.dumps(evento) + "\n", encoding="utf-8")
        (runs / Path(ferma_tutto.FILE).name).write_text(stato + "\n", encoding="utf-8")
        partiti: list[object] = []
        rilancio.rilancia(runs, "finta", "errore", 0, lancia=lambda *a, **k: partiti.append(a))
        return bool(partiti)

    return giudica(not parte("fermo"), parte(ferma_tutto.ACCESO))


def prova_allarme(casa: Path) -> Esito:
    from tools import allarme_rami_casa, workspace
    base = casa.parent / "allarme"
    lontano, copia = base / "lontano.git", base / "copia"
    base.mkdir()

    def git(*parole: str, dove: Path = base) -> str:
        chi = ["-c", "user.name=finto", "-c", "user.email=finto@example.com"]
        fatto = workspace.lancia_git(dove, *chi, *parole, voci={"GIT_CEILING_DIRECTORIES": str(casa.parent)}, text=True,
                                     timeout=SECONDI)
        fatto.check_returncode()
        return fatto.stdout.strip()

    git("init", "-q", "--bare", "-b", "main", str(lontano))
    git("clone", "-q", str(lontano), str(copia))
    git("commit", "-q", "--allow-empty", "-m", "uno", dove=copia)
    git("push", "-q", "origin", "HEAD:main", dove=copia)
    visto = git("rev-parse", "HEAD", dove=copia)
    tranquillo = allarme_rami_casa.controlla_ramo(copia, "main", visto, None)[1]
    git("commit", "-q", "--allow-empty", "-m", "senza richiesta", dove=copia)
    git("push", "-q", "origin", "HEAD:main", dove=copia)
    suonato = allarme_rami_casa.controlla_ramo(copia, "main", visto, None)[1]
    return giudica(bool(suonato), not tranquillo)


# Le righe della tabella del capitolo 7 di docs/guida/mac-o-oracle.md, nello stesso ordine. Terzo posto: la prova,
# oppure il motivo per cui non si può fare senza rischio.
RIGHE: list[tuple[str, bool, Callable[[Path], Esito] | str]] = [
    ("Recinto per il codice degli aiutanti", True, prova_recinto),
    ("Guardiani dei comandi di Claude", True, "guardiani"),
    ("Coda dei lavori pesanti", True, prova_coda),
    ("Utente senza poteri, cartella vuota", False, prova_senza_poteri),
    ("Nessuna porta aperta su internet", True, "si vede solo provando da fuori, da un altro computer"),
    ("Lo specchio si ferma se vede una chiave", True, prova_specchio),
    ("Cerca chiavi e dati privati prima di pubblicare", True, prova_cerca_chiavi),
    ("Giro verde e «pronta» prima di unire", True, "servirebbe una richiesta finta su GitHub"),
    ("Pulsante «Ferma tutto»", True, prova_ferma_tutto),
    ("Avvisi su Telegram", True, "la prova manderebbe un messaggio vero"),
    ("Revisore con la firma", False, "non è acceso da nessuna parte"),
    ("Allarme se un ramo cambia in modo strano", True, prova_allarme),
    ("Segreti tolti prima di parlare a un modello", False, "il filtro davanti al modello è della tappa 3"),
    ("Codice dei clienti solo ai modelli ammessi", False, "non c'è ancora: tappa 3"),
    ("Chiavi criptate sul disco", False, "non c'è ancora: tappa 4"),
    ("Nessuna strada verso `main` da quella macchina", False, "non si tenta mai su `main` vero: tappe 5 e 8"),
    ("Prove con l'iPhone finto", True, "esiste solo sul Mac: differenza ammessa"),
]


def prudente(prova: Callable[[], Esito]) -> Esito:
    """Una prova che si rompe non è né un sì né un no."""
    try:
        return prova()
    except Exception as errore:  # noqa: BLE001 - qualunque guasto diventa «non provata», con il suo nome
        return NON_PROVATA, f"la prova si è rotta: {type(errore).__name__}: {str(errore)[:100]}"


def conta(casa: Path, righe=None) -> list[dict]:
    """La tabella: una voce per riga della guida, poi il dettaglio dei guardiani."""
    fatte, dettaglio = [], []
    for nome, sul_mac, prova in RIGHE if righe is None else righe:
        if prova == "guardiani":
            dettaglio = prova_guardiani(casa)
            esito, motivo = insieme("guardiani", dettaglio)
        elif isinstance(prova, str):
            esito, motivo = NON_PROVATA, prova
        else:
            esito, motivo = prudente(lambda: prova(casa))
        fatte.append({"nome": nome, "mac": sul_mac, "esito": esito, "motivo": motivo})
    return fatte + [{"nome": n, "mac": False, "esito": e, "motivo": m} for n, e, m in dettaglio]


# --- la cartella provvisoria --------------------------------------------------------------------------------------

def stanza(base: Path, radice: Path = RADICE) -> tuple[Path, dict[str, str]]:
    """Il progetto finto (gli attrezzi e l'elenco dei guardiani di qui) e il suo ambiente, tutto dentro `base`."""
    from tools import workspace
    casa, utente, appoggio = base / "casa", base / "utente", base / "appoggio"
    shutil.copytree(radice / "tools", casa / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    (casa / ".claude").mkdir()
    shutil.copy(radice / ".claude" / "settings.json", casa / ".claude" / "settings.json")
    for cartella in (utente, appoggio, casa / "runs" / "revisioni", casa / "work" / "a"):
        cartella.mkdir(parents=True)
    (casa / "nota.txt").write_text("ciao\n", encoding="utf-8")
    ambiente = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(utente), "TMPDIR": str(appoggio),
                "LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1", "GIT_CONFIG_NOSYSTEM": "1",
                # Git non cerca un progetto sopra `base`: nel recinto lì c'è il foglio `.git` di tests/nel_recinto.py,
                # che ferma ogni git prima ancora di far nascere il progetto finto.
                "GIT_CEILING_DIRECTORIES": str(base)}
    for parole in (["init", "-q", "-b", "main"], ["add", "-A"],
                   ["-c", "user.name=finto", "-c", "user.email=finto@example.com", "commit", "-q", "-m", "finto"]):
        workspace.lancia_git(casa, *parole, voci=ambiente, timeout=SECONDI).check_returncode()
    return casa, ambiente


def nella_stanza() -> list[dict]:
    with tempfile.TemporaryDirectory(prefix="conta-protezioni-") as base:
        casa, ambiente = stanza(Path(base).resolve())
        fatto = subprocess.run([sys.executable, "-m", "tools.conta_protezioni", "--dentro"], cwd=casa, env=ambiente,
                               capture_output=True, text=True, timeout=SECONDI * 20, check=True)
        return json.loads(fatto.stdout.splitlines()[-1])


# --- le prove saltate ---------------------------------------------------------------------------------------------

NOME_PROVA = re.compile(r"^(\w+) \(([\w.]+)\)")
SALTATA = re.compile(r"\.\.\. skipped (.*)$")
CONTO = re.compile(r"^(?:OK|FAILED) \(.*?skipped=(\d+)")


def saltate(registro: str) -> tuple[list[tuple[str, str]], int]:
    """(prova, motivo) di ogni prova saltata, e quante sono saltate senza un motivo scritto."""
    trovate, nome, dichiarate = [], "", 0
    for riga in registro.splitlines():
        if inizio := NOME_PROVA.match(riga):
            nome = inizio.group(2) if inizio.group(2).endswith(inizio.group(1)) else f"{inizio.group(2)}.{inizio.group(1)}"
        if salto := SALTATA.search(riga):
            trovate.append((nome or "(prova senza nome)", salto.group(1).strip().strip("'\"").strip()))
            nome = ""
        if conto := CONTO.match(riga):
            dichiarate += int(conto.group(1))
    vuote = sum(1 for _, motivo in trovate if not motivo)
    return trovate, vuote + max(0, dichiarate - len(trovate))


# --- quello che si legge ------------------------------------------------------------------------------------------

def tabella(voci: list[dict]) -> str:
    righe = ["| Protezione | Qui | Come si è provata |", "| --- | --- | --- |"]
    righe += [f"| {v['nome']} | {v['esito']} | {v['motivo']} |".replace("\n", " ") for v in voci]
    dubbi = sum(1 for v in voci if v["mac"] and v["esito"] != CE)
    righe += ["", f"Protezioni del Mac non confermate qui: {dubbi}. Nel dubbio vale «no»."]
    return "\n".join(righe)


def elenco_saltate(registro: str) -> tuple[str, int]:
    trovate, senza = saltate(registro)
    righe = ["", f"Prove saltate: {len(trovate)}", ""]
    righe += [f"- {nome}: {motivo or 'SENZA MOTIVO'}" for nome, motivo in trovate]
    if not CONTO.search(registro) and not re.search(r"^(OK|FAILED)\b", registro, re.MULTILINE):
        righe.append("Il registro non ha la riga finale di `unittest`: l'elenco può essere incompleto.")
        senza += 1
    if senza:
        righe.append(f"ROSSO: {senza} senza un motivo leggibile.")
    return "\n".join(righe), senza


def main(argomenti: list[str], righe_fatte: Callable[[], list[dict]] = nella_stanza, ingresso=None) -> int:
    if argomenti == ["--dentro"]:
        print(json.dumps(conta(Path.cwd()), ensure_ascii=False))
        return 0
    if argomenti not in ([], ["--giro"]):
        print("uso: python -m tools.conta_protezioni [--giro < registro]")
        return 2
    voci = righe_fatte()
    print(tabella(voci))
    rosso = any(v["esito"] == MANCA for v in voci)
    if argomenti:
        testo, senza = elenco_saltate((ingresso or sys.stdin).read())
        print(testo)
        rosso = rosso or bool(senza)
    return 1 if rosso else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
