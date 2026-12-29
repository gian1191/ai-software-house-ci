"""Blocco «non deve peggiorare»: copertura dei test e sicurezza di sviluppo mai peggio di main.

Legge la copertura da SonarCloud (progetto gian1191_ai-software-house) e BLOCCA, senza passare in silenzio, quando:
  - manca SONAR_TOKEN, Sonar non risponde o non ha misurato la copertura;
  - la copertura della PR sviluppo→main (analizzata da Sonar) è più bassa di quella di main (tolleranza zero);
  - la PR ha segnalazioni nuove aperte o punti di sicurezza da rivedere;
  - alla promozione: sviluppo ha anche una sola riga nuova scoperta (le elenca);
  - al land: la copertura di sviluppo, già analizzata da Sonar nella PR, è più bassa di main, oppure un file di codice
    toccato non ha nessun test che lo nomina (le righe nuove resterebbero scoperte);
  - al land: misurando con coverage i test dei file toccati, resta scoperta anche una sola riga nuova o cambiata
    (questo blocco non si scavalca con SONAR_CORREZIONE=1 né perché la modifica porta test). Si misura in una copia
    fatta come quella pubblica (solo i file dell'elenco approvato della base), la stessa che Sonar misura alla
    promozione: se la copia non si fa, «non misurato» e si blocca.
Con sviluppo già peggiorato al land passa solo una correzione (SONAR_CORREZIONE=1 o una modifica che porta test),
con avviso e riga in runs/land-forzati.log; a Claude l'hook chiede conferma per SONAR_CORREZIONE=1. In main
non entra comunque: lì il blocco della promozione si scavalca solo con --accetto-peggioramento.

Uso:
    python -m tools.sonar_copertura land [base]   # prima di pubblicare (base predefinita: origin/main)
    python -m tools.sonar_copertura righe <base>  # le sessioni, prima di chiedere l'unione (senza Sonar)
    python -m tools.sonar_copertura promozione    # prima di promuovere sviluppo in main
Quando la misura non riesce a pesare (prove di misura cadute, coverage o rapporto mancanti, recinto mancante sul Mac) il
messaggio è un altro, «LA MISURA NON RIESCE A PESARE», e Titolare riceve un avviso (tools/misura_rotta.py, S22).
Con land e righe, dopo le righe nuove parte anche la prova del lavoro come la fa la pubblicazione (G25).
Per le correzioni (aggiungere test a un ramo già sotto) si lancia con SONAR_CORREZIONE=1.
"""
from __future__ import annotations

import ast
import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import requests
from dotenv import dotenv_values

from tools import (ambiente_pulito, copertura_righe_nuove, load_guard, misura_rotta, promozione_verifica, promuovi,
                   prove_di_regola, recinto, riferimento_git, sistema, telegram_testi, test_mirati, workspace)

BASE = "https://sonarcloud.io/api"
PROGETTO = "gian1191_ai-software-house"
CASA = Path(__file__).resolve().parent.parent
METRICHE = "coverage,lines_to_cover,uncovered_lines"
NON_ANALIZZATO = "Sonar non ha ancora analizzato il commit"
RICHIESTE = "sonar-rianalisi.txt"  # commit di sviluppo per cui la CI è già stata rilanciata
ESCLUSI = ("tests/", "docs/", "runs/", "work/", "riferimenti/", "skills-sorgenti/", "templates/")
# gli stessi file che misura la CI ([tool.coverage.run] in pyproject.toml)
MISURATI = ("tools/", "youtube_tool/")
MISURATI_SINGOLI = ("orchestrator.py", "model_gateway.py", "start_house.py", "scripts/check_ios_simulator.py")
ELENCO_MASSIMO = 50
NON_MISURATO = "non misurato"
NON_PESATE = "non pesate qui"
SOLO_FUORI = "provata solo da una prova che nella copia pubblica si salta"


class CoperturaNonLetta(Exception):
    """Sonar non ha dato una copertura utilizzabile: il messaggio dice perché, in parole semplici."""


class MisuraRotta(CoperturaNonLetta):
    """La misura non è riuscita a pesare: non è una riga scoperta, è la bilancia ferma (S22)."""


class Misure(dict):
    """Le righe misurate (file -> {riga: quante volte}) e, a parte, le prove che nel recinto si sono saltate."""

    def __init__(self, righe: dict[str, dict[int, int]], saltate: dict[str, list[str]]):
        super().__init__(righe)
        self.saltate = saltate


@contextlib.contextmanager
def su_progetto(nome: str):
    """Per la durata del blocco le letture vanno su un altro progetto Sonar (la copia pubblica)."""
    global PROGETTO
    prima, PROGETTO = PROGETTO, nome
    try:
        yield
    finally:
        PROGETTO = prima


def _token_dal_foglio(foglio: Path) -> str:
    """Solo SONAR_TOKEN dal .env: le altre chiavi del foglio non entrano mai nell'ambiente (B42)."""
    try:
        return (dotenv_values(foglio).get("SONAR_TOKEN") or "").strip()
    except (OSError, UnicodeError):
        return ""


def carica_token(cartelle: tuple[Path, ...] | None = None) -> str:
    """SONAR_TOKEN dall'ambiente o dal .env (anche quello del checkout condiviso, se si è in un worktree).

    B42: dal .env si prende solo SONAR_TOKEN, senza caricare il foglio in os.environ: le chiavi dei modelli, di
    Telegram e di GitHub non arrivano così ai programmi lanciati dopo (per esempio le prove misurate)."""
    token = os.environ.get("SONAR_TOKEN", "").strip()
    for cartella in (CASA, CASA.parent.parent) if cartelle is None else cartelle:
        token = token or _token_dal_foglio(cartella / ".env")
    if not token:
        raise CoperturaNonLetta("manca SONAR_TOKEN: senza non posso leggere la copertura di Sonar, quindi non pubblico")
    return token


def _chiedi(token: str, percorso: str, **parametri) -> dict:
    # O22: senza chiave niente autenticazione, perché a una chiave vuota Sonar risponde 401. Lo usa solo Oracle, per la copia pubblica
    try:
        r = requests.get(f"{BASE}/{percorso}", params=parametri, auth=(token, "") if token else None, timeout=30)
        r.raise_for_status()
        return r.json()
    except (requests.RequestException, ValueError) as errore:
        raise CoperturaNonLetta(f"Sonar non risponde ({type(errore).__name__}): non posso leggere la copertura") from errore


def copertura(token: str, **ramo) -> float:
    """Copertura generale in percentuale (da righe coperte/da coprire, più precisa del valore con un decimale)."""
    dati = _chiedi(token, "measures/component", component=PROGETTO, metricKeys=METRICHE, **ramo)
    try:
        misure = {m["metric"]: float(m["value"]) for m in dati.get("component", {}).get("measures", []) if "value" in m}
    except (KeyError, TypeError, ValueError) as errore:
        raise CoperturaNonLetta("Sonar ha risposto con numeri che non capisco") from errore
    da_coprire = misure.get("lines_to_cover")
    if not da_coprire:
        raise CoperturaNonLetta("Sonar non ha misurato la copertura (rapporto dei test non ricevuto)")
    return 100.0 * (da_coprire - misure.get("uncovered_lines", 0.0)) / da_coprire


def confronto(candidata: float, di_main: float, nome: str, tolleranza: float = 0.0) -> str | None:
    """None se la copertura regge; altrimenti il motivo del blocco."""
    # Si confronta alla precisione mostrata (due decimali): 99.996 e 99.998 sono entrambi «100.00%».
    if round(candidata, 2) + tolleranza + 1e-9 >= round(di_main, 2):
        return None
    return f"la copertura di {nome} ({candidata:.2f}%) è più bassa di quella di main ({di_main:.2f}%): aggiungi i test mancanti"


def _dove(voci) -> str:
    """File, riga e regola delle segnalazioni, così si sa subito cosa correggere."""
    try:
        return _elenco([f"{v['component'].split(':', 1)[-1]}:{v.get('line', '?')} {v['rule']}" for v in voci or []])
    except (KeyError, TypeError, AttributeError):
        return ""


def nuovi_problemi(token: str, numero: str, chi: str = "sviluppo") -> str | None:
    """Segnalazioni aperte e punti di sicurezza da rivedere che la PR porta in più rispetto a main.

    È la misura della porta di main e (K15) anche di quella di sviluppo: `chi` dice soltanto di chi si parla."""
    segnalazioni = _chiedi(token, "issues/search", componentKeys=PROGETTO, pullRequest=numero, resolved="false", ps=ELENCO_MASSIMO)
    punti = _chiedi(token, "hotspots/search", projectKey=PROGETTO, pullRequest=numero, status="TO_REVIEW", ps=1)
    try:
        quante, da_rivedere = int(segnalazioni["total"]), int(punti["paging"]["total"])
    except (KeyError, TypeError, ValueError) as errore:
        raise CoperturaNonLetta("Sonar ha risposto con segnalazioni che non capisco") from errore
    if quante == 0 and da_rivedere == 0:
        return None
    totale = quante + da_rivedere
    dove = _dove(segnalazioni.get("issues"))
    return (f"{chi} porta {totale} {'problema nuovo' if totale == 1 else 'problemi nuovi'} su Sonar "
            f"({quante} segnalazioni nuove e {da_rivedere} punti di sicurezza da rivedere): correggili"
            + (f" ({dove})" if dove else ""))


def copertura_nuova(token: str, numero: str) -> float | None:
    """Copertura del codice nuovo della PR (new_coverage); None se Sonar non la dà (per esempio: niente righe nuove)."""
    dati = _chiedi(token, "measures/component", component=PROGETTO, metricKeys="new_coverage", pullRequest=numero)
    try:
        for misura in dati["component"].get("measures", []):
            if misura.get("metric") != "new_coverage":
                continue
            valore = misura.get("value", misura.get("period", {}).get("value"))
            if valore is None and misura.get("periods"):
                valore = misura["periods"][0].get("value")
            return None if valore is None else float(valore)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as errore:
        raise CoperturaNonLetta("Sonar ha risposto con una copertura del codice nuovo che non capisco") from errore
    return None


def peggioramenti(token: str, numero: str, di_main: float) -> str | None:
    """None se sviluppo non è peggio di main per copertura e sicurezza; altrimenti tutti i motivi."""
    motivi = [confronto(copertura(token, pullRequest=numero), di_main, "sviluppo"), nuovi_problemi(token, numero)]
    return "; ".join(m for m in motivi if m) or None


def _elenco(voci: list[str]) -> str:
    resto = len(voci) - ELENCO_MASSIMO
    return ", ".join(voci[:ELENCO_MASSIMO]) + (f" e altre {resto}" if resto > 0 else "")


def _file_della_pr(token: str, numero: str) -> list[dict]:
    """Tutti i file della PR con la misura delle righe nuove scoperte (a pagine da 500)."""
    trovati: list[dict] = []
    pagina = 1
    while True:
        dati = _chiedi(token, "measures/component_tree", component=PROGETTO, pullRequest=numero,
                       metricKeys="new_uncovered_lines", qualifiers="FIL", ps=500, p=pagina)
        trovati.extend(dati["components"])
        if pagina * 500 >= int(dati["paging"]["total"]):
            return trovati
        pagina += 1


def righe_scoperte(token: str, numero: str) -> str | None:
    """None se la PR non ha righe nuove scoperte; altrimenti quali sono (file:riga)."""
    voci: list[str] = []
    totale = 0
    try:
        for file in _file_della_pr(token, numero):
            quante = 0
            for misura in file.get("measures", []):
                periodi = misura.get("periods") or [misura.get("period") or misura]
                quante += int(float(periodi[0].get("value", 0)))
            if not quante:
                continue
            totale += quante
            righe = _chiedi(token, "sources/lines", key=file["key"], pullRequest=numero)["sources"]
            numeri = [f"{file['path']}:{r['line']}" for r in righe if r.get("isNew") and r.get("lineHits") == 0]
            voci.extend(numeri or [f"{file['path']} ({quante} righe)"])
    except (KeyError, TypeError, ValueError, AttributeError) as errore:
        raise CoperturaNonLetta("Sonar ha risposto sulle righe scoperte in modo che non capisco") from errore
    if not totale:
        return None
    return f"sviluppo ha {totale} righe nuove scoperte da nessuna prova: {_elenco(voci)}. Aggiungi le prove, poi si promuove"


def pr_sviluppo(token: str) -> tuple[str, str] | None:
    """(numero, commit analizzato) della PR sviluppo→main che Sonar analizza, o None se non ce n'è."""
    for pr in _chiedi(token, "project_pull_requests/list", project=PROGETTO).get("pullRequests", []):
        if pr.get("branch") == "sviluppo" and pr.get("base") == "main":
            return str(pr["key"]), str(pr.get("commit", {}).get("sha", ""))
    return None


def motivo_promozione(commit: str, token: str | None = None) -> str | None:
    """Prima di promuovere: None se la PR sviluppo→main (sul commit dato) non peggiora copertura e sicurezza."""
    try:
        token = token or carica_token()
        trovata = pr_sviluppo(token)
        if trovata is None:
            return "Sonar non ha la PR sviluppo→main: non posso leggere la copertura, riprovo al prossimo giro"
        if trovata[1] != commit:
            return f"{NON_ANALIZZATO} {commit[:8]} di sviluppo: riprovo al prossimo giro"
        motivi = [righe_scoperte(token, trovata[0]), peggioramenti(token, trovata[0], copertura(token, branch="main"))]
        return "; ".join(m for m in motivi if m) or None
    except CoperturaNonLetta as errore:
        return str(errore)


def conflitto_con_main(cartella: Path, esegui=subprocess.run) -> str | None:
    """Frase se la richiesta sviluppo→main ha conflitti (e per questo la CI non parte), altrimenti None."""
    r = esegui(["gh", "pr", "view", "sviluppo", "--json", "mergeable,mergeStateStatus"],
               cwd=str(cartella), capture_output=True, text=True)
    if r.returncode != 0:
        return None
    pr = json.loads(r.stdout or "{}")
    if pr.get("mergeable") == "CONFLICTING" or pr.get("mergeStateStatus") == "DIRTY":
        return "Sonar non ha analizzato sviluppo perché la richiesta sviluppo→main ha dei conflitti con main: vanno sistemati prima, poi la CI riparte"
    return None


def rianalizza(commit: str, cartella: Path, esegui=subprocess.run) -> str | None:
    """Sonar non ha analizzato sviluppo: Sonar guarda la richiesta (pull_request) verso main, non il giro push.
    Rilancia, una volta sola per commit, il giro pull_request già finito di quel commit. Se un giro pull_request non
    c'è, guarda la richiesta sviluppo→main: se ha conflitti la CI non parte, e lo dice con una frase (nessun rilancio).
    Il giro push non si rilancia mai: Sonar non lo legge."""
    registro = Path(cartella) / "runs" / RICHIESTE
    try:
        if registro.is_file() and commit in registro.read_text(encoding="utf-8").split():
            return None
        r = esegui(["gh", "run", "list", "--workflow", "CI", "--branch", "sviluppo", "--event", "pull_request", "--commit", commit,
                    "--json", "databaseId,status"], cwd=str(cartella), capture_output=True, text=True)
        if r.returncode != 0:
            return None
        giri = json.loads(r.stdout or "[]")
        if not giri:
            return conflitto_con_main(cartella, esegui)
        if giri[0].get("status") != "completed":
            return None
        c = esegui(["gh", "run", "rerun", str(int(giri[0]["databaseId"]))], cwd=str(cartella), capture_output=True, text=True)
        if c.returncode != 0:
            return None
        registro.parent.mkdir(parents=True, exist_ok=True)
        with registro.open("a", encoding="utf-8") as righe:
            righe.write(commit + "\n")
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return f"rilanciata la CI di sviluppo ({commit[:8]}) perché Sonar lo analizzi"


def senza_test(worktree: Path, base: str) -> list[str]:
    """File di codice toccati che nessun test nomina: le loro righe nuove resterebbero scoperte."""
    mancanti = []
    for percorso in test_mirati.file_cambiati(worktree, base):
        if not percorso.endswith(".py") or percorso.startswith(ESCLUSI) or not (worktree / percorso).is_file():
            continue
        # non test_mirati.moduli_di_test: dà None anche per i file nominati da troppe prove (orchestrator.py)
        if not prove_dei_file(worktree, [percorso]):
            mancanti.append(percorso)
    return mancanti


def e_misurato(percorso: str) -> bool:
    return percorso.endswith(".py") and (percorso.startswith(MISURATI) or percorso in MISURATI_SINGOLI)


def righe_da_coprire(worktree: Path, base: str) -> dict[str, set[int]]:
    """Righe nuove o cambiate da `base` nei file di codice misurati."""
    argomenti = riferimento_git.diff_testo("-U0", "--no-renames", riferimento_git.sicuro(base), "HEAD", "--", "*.py")
    r = workspace.lancia_git(worktree, *argomenti, text=True, errors="replace")
    if r.returncode != 0:
        raise CoperturaNonLetta(f"git non mi dà le righe cambiate rispetto a {base}: non posso misurare la copertura")
    nuove = copertura_righe_nuove.righe_nuove(r.stdout)
    return {nome: numeri for nome, numeri in nuove.items() if e_misurato(nome) and (worktree / nome).is_file()}


def prove_dei_file(worktree: Path, file: list[str]) -> list[str]:
    """Moduli di test che nominano i file, più i test cambiati: senza tetto, per non lasciare righe non misurate."""
    testi = {t.stem: t.read_text(errors="replace") for t in sorted((worktree / "tests").glob("test_*.py"))}
    scelti: set[str] = set()
    for percorso in file:
        p = Path(percorso)
        if p.parts[0] == "tests":
            scelti.update({p.stem} & set(testi))
            continue
        parola = re.compile(rf"\b{re.escape(p.stem)}\b")
        scelti.update(nome for nome, testo in testi.items() if parola.search(testo))
    return [f"tests.{nome}" for nome in sorted(scelti)]


def ha_istruzioni(file: Path) -> bool:
    """Falso per i file di soli commenti o testo di presentazione: non hanno righe da coprire."""
    try:
        corpo = ast.parse(file.read_text(encoding="utf-8")).body
    except (SyntaxError, ValueError):
        return True
    return any(not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)) for n in corpo)


@contextlib.contextmanager
def _casa_del_recinto(lavoro: Path):
    """Se il lavoro è la cartella da cui gira questo codice (una sessione in work/<tema>), per il recinto la casa è
    la cartella principale del progetto, come per le prove di regola (K46): altrimenti il recinto lo rifiuterebbe.
    Negli altri casi (la copia pubblica, il land dalla copia fidata) la casa resta quella di sempre."""
    casa = None
    if Path(lavoro).resolve() == recinto.casa_della_casa():
        casa = prove_di_regola.casa_per_il_recinto(Path(lavoro))
    prima = os.environ.get("ASH_HOME")
    if casa is not None:
        os.environ["ASH_HOME"] = str(casa)
    try:
        yield
    finally:
        if casa is not None:
            if prima is None:
                os.environ.pop("ASH_HOME", None)
            else:
                os.environ["ASH_HOME"] = prima


def _nel_recinto(comando: list[str], worktree: Path, aggiunte: dict[str, str], esegui):
    """B42: un passo della misura nel recinto, con l'ambiente pulito e la casa finta come HOME: il codice del lavoro
    non vede le chiavi della casa né la cartella personale. Se il recinto manca alza recinto.RecintoMancante."""
    with recinto.chiuso(comando, worktree) as dentro:
        ambiente = {**ambiente_pulito.ambiente(dentro.casa_finta), **aggiunte}
        return esegui(dentro.argv, cwd=worktree, env=ambiente, capture_output=True, text=True, check=False)


def _rotta(spiegazione: str, errore: str, fogli: list[str] | None = None, fare: str = misura_rotta.DILLO,
           prova: str = "") -> MisuraRotta:
    """Suona il campanello (una volta per causa) e prepara l'errore col messaggio suo."""
    misura_rotta.avvisa(fogli or [], errore, fare, prova=prova)
    return MisuraRotta(f"{misura_rotta.messaggio(fogli or [], errore)}\n{spiegazione}")


def _controlla_prove(prove) -> None:
    """Alza MisuraRotta se le prove della misura non sono finite bene: senza, il peso non vale niente."""
    if "No module named coverage" in prove.stderr:
        raise _rotta("manca coverage: installalo con `.venv/bin/pip install coverage==7.17.5`, poi rilancia",
                     "manca coverage, il programma che pesa")
    if prove.returncode != 0:
        uscita = prove.stdout + prove.stderr
        coda = "\n".join(uscita.splitlines()[-30:])
        raise _rotta(f"le prove usate per misurare la copertura falliscono:\n{coda}", misura_rotta.primo_errore(uscita),
                     misura_rotta.fogli_caduti(uscita), telegram_testi.CLAUDE, misura_rotta.prima_prova(uscita))


def _senza_recinto(errore: recinto.RecintoMancante) -> CoperturaNonLetta:
    """Sul Mac il recinto c'è sempre: se manca è un guasto e si avvisa. Altrove (cloud) è «non misurato» e basta."""
    testo = f"{NON_MISURATO}: le prove si misurano solo nel recinto ({errore})"
    return _rotta(testo, f"recinto: {errore}") if sistema.nome() == "mac" else CoperturaNonLetta(testo)


def misura_locale(worktree: Path, moduli: list[str], esegui=subprocess.run) -> dict[str, dict[int, int]]:
    """Lancia i test indicati sotto coverage (in coda come ogni suite) e ritorna le righe misurate.

    B42: le prove girano nel recinto con l'ambiente di tools/ambiente_pulito.py, mai con os.environ: niente chiavi
    dei modelli, di Telegram, di GitHub o di Sonar. Senza recinto: «non misurato», e il land si ferma.
    S22: con `-v` unittest scrive anche quali prove si saltano perché vogliono stare fuori dal recinto."""
    try:
        with _casa_del_recinto(worktree), \
                tempfile.TemporaryDirectory(prefix=".misura-", dir=worktree) as cartella:  # il recinto scrive solo qui
            # il posto «suite» lo tengo io: se le prove rifacessero la coda aspetterebbero sé stesse
            aggiunte = {"COVERAGE_FILE": os.path.join(cartella, "dati"), "LOAD_GUARD_OFF": "1"}
            rapporto = Path(cartella) / "rapporto.xml"
            coverage = [sys.executable, "-m", "coverage"]
            with load_guard.slot("suite", say=lambda t: print(t, flush=True), label="copertura righe nuove", lower=False):
                prove = _nel_recinto([*coverage, "run", "-m", "unittest", "-v", *moduli], worktree, aggiunte, esegui)
            _controlla_prove(prove)
            saltate = misura_rotta.prove_saltate(prove.stdout + prove.stderr)
            xml = _nel_recinto([*coverage, "xml", "-o", str(rapporto)], worktree, aggiunte, esegui)
            if "No data to report" in xml.stdout + xml.stderr:
                return Misure({}, saltate)
            if xml.returncode != 0 or not rapporto.is_file():
                raise _rotta("coverage non ha scritto il rapporto: non posso misurare le righe nuove",
                             "coverage non ha scritto il rapporto")
            return Misure(copertura_righe_nuove.righe_misurate(rapporto.read_text(encoding="utf-8")), saltate)
    except recinto.RecintoMancante as errore:
        raise _senza_recinto(errore) from errore


def _cartella_per_la_copia() -> Path:
    """Dove nasce la copia: mai nelle cartelle provvisorie in comune del Mac (le prove del recinto rifiutano una
    casa che sta lì); in quel caso runs/copie-misura della casa. Non runs/.provvisorie: le prove della copia girano
    nel recinto (B42), che non accetta un lavoro in una cartella col punto sotto runs/."""
    comune = Path(tempfile.gettempdir()).resolve()
    if not any(comune == Path(p) or Path(p) in comune.parents for p in recinto.PROVVISORIE_COMUNI):
        return comune
    cartella = recinto.casa_della_casa() / "runs" / "copie-misura"
    cartella.mkdir(parents=True, exist_ok=True)
    return cartella


def _estrai(worktree: Path, albero: str, cartella: Path) -> None:
    """Scrive i file dell'albero nella cartella con un indice provvisorio (mai quello del lavoro). Non `git archive`:
    ubbidisce a .gitattributes del lavoro (export-ignore), che così potrebbe nascondere i suoi file alla misura."""
    with tempfile.TemporaryDirectory() as appoggio:
        indice = {"GIT_INDEX_FILE": os.path.join(appoggio, "indice")}
        for comando in (["read-tree", albero], ["checkout-index", "-a", f"--prefix={cartella}{os.sep}"]):
            r = workspace.lancia_git(worktree, *comando, voci=indice, text=True)
            if r.returncode != 0:
                raise RuntimeError(f"git {comando[0]}: {r.stderr.strip()}")


def _mancanti(worktree: Path, albero: str, cartella: Path) -> list[str]:
    """I file dell'albero che nella copia non ci sono."""
    r = workspace.lancia_git(worktree, "ls-tree", "-r", "-z", "--name-only", albero, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git ls-tree: {r.stderr.strip()}")
    return [nome for nome in r.stdout.split("\0") if nome and not (cartella / nome).is_file()]


@contextlib.contextmanager
def copia_pubblica(worktree: Path, base: str, commit: str = "HEAD"):
    """Il lavoro (`commit`) come sarà nella copia pubblica: solo i file dell'elenco già approvato della base (la stessa strada
    di controlli_pubblici.albero), scritto in una cartella nuova e tolto alla fine. Se manca anche un file: rosso."""
    cartella = None
    try:
        with contextlib.chdir(worktree):
            albero = promuovi.albero_filtrato(commit, manifesto_da=riferimento_git.sicuro(base))
        cartella = Path(tempfile.mkdtemp(prefix="copia-pubblica-", dir=_cartella_per_la_copia()))
        _estrai(worktree, albero, cartella)
        if mancanti := _mancanti(worktree, albero, cartella):
            raise RuntimeError("nella copia mancano " + _elenco(mancanti))
    except (RuntimeError, OSError) as errore:
        if cartella is not None:
            shutil.rmtree(cartella, ignore_errors=True)
        raise CoperturaNonLetta(f"{NON_MISURATO}: non riesco a fare la copia come quella pubblica ({errore})") from errore
    try:
        yield cartella
    finally:
        shutil.rmtree(cartella, ignore_errors=True)


def _eseguita(misure: dict[str, dict[int, int]], nome: str, righe) -> bool:
    return any(misure.get(nome, {}).get(riga, 0) > 0 for riga in righe)


def _saltate_per(worktree: Path, nome: str, saltate: dict[str, list[str]]) -> list[str]:
    """Le prove saltate nel recinto che potrebbero eseguire quel file: quelle dei fogli che lo nominano."""
    if not saltate:
        return []
    return [f"{modulo}.{prova}" for modulo in prove_dei_file(worktree, [nome]) for prova in saltate.get(modulo, [])]


def _frase_righe(worktree: Path, nuove: dict[str, set[int]], scoperte: list[str], mai: list[str],
                 fuori: dict[str, dict[int, int]], saltate: dict[str, list[str]]) -> str:
    """Cosa manca, in due parti: le righe scoperte, e quelle che qui non si possono pesare (S22).

    «Non pesata qui»: nessuna prova la esegue nel recinto, ma una prova di quel file nel recinto si salta e forse la
    esegue fuori. Non conta mai come provata: blocca anche lei, con i nomi delle prove saltate."""
    righe = {voce: (voce.rpartition(":")[0], [int(voce.rpartition(":")[2])]) for voce in scoperte}
    righe |= {f"{nome} (mai eseguito dalle prove)": (nome, sorted(nuove[nome])) for nome in mai}
    voci: list[str] = []
    non_pesate: list[str] = []
    prove: dict[str, None] = {}  # un elenco senza doppioni, nell'ordine in cui si trovano
    for voce, (nome, numeri) in righe.items():
        if _eseguita(fuori, nome, numeri):
            voci.append(f"{voce[:-1]}; {SOLO_FUORI})" if voce.endswith(")") else f"{voce} ({SOLO_FUORI})")
        elif candidate := _saltate_per(worktree, nome, saltate):
            non_pesate.append(voce)
            prove.update(dict.fromkeys(candidate))
        else:
            voci.append(voce)
    frasi = []
    if voci:
        frasi.append(f"righe nuove o cambiate non coperte da nessuna prova nella copia pubblica: {_elenco(voci)}. "
                     "Aggiungi le prove, poi rilancia")
    if non_pesate:
        frasi.append(f"righe nuove o cambiate non coperte da una prova che gira nel recinto, quindi {NON_PESATE}: "
                     f"{_elenco(non_pesate)}. Nel recinto si saltano le prove che forse le eseguono: "
                     f"{_elenco(list(prove))}. Aggiungi una prova che giri anche nel recinto, poi rilancia")
    return "; ".join(frasi)


def motivo_righe_nuove(worktree: Path, base: str, misura=misura_locale) -> str | None:
    """None se ogni riga nuova o cambiata è eseguita da una prova nella copia pubblica; altrimenti quali mancano.
    Per le righe che nel progetto intero invece sono eseguite lo dice: la prova che le esegue nella copia si salta."""
    try:
        nuove = righe_da_coprire(worktree, base)
        if not nuove:
            return None
        cambiati = test_mirati.file_cambiati(worktree, base)
        moduli = prove_dei_file(worktree, [*nuove, *(c for c in cambiati if c.startswith("tests/"))])
        with copia_pubblica(worktree, base) as copia:
            nuove = {n: r for n, r in nuove.items() if (copia / n).is_file()}  # Sonar misura solo i file pubblici
            presenti = [m for m in moduli if (copia / (m.replace(".", "/") + ".py")).is_file()]
            print(f"Copertura delle righe nuove nella copia pubblica: {len(nuove)} file, {len(presenti)} moduli di test ...",
                  flush=True)
            misure = misura(copia, presenti) if nuove and presenti else {}
        _, _, scoperte = copertura_righe_nuove.calcola(nuove, misure)
        mai = [n for n in sorted(nuove) if n not in misure and ha_istruzioni(worktree / n)]
        if not scoperte and not mai:
            return None
        fuori = misura(worktree, moduli) if moduli else {}
    except (CoperturaNonLetta, OSError, ValueError) as errore:
        return str(errore)
    return _frase_righe(worktree, nuove, scoperte, mai, fuori, getattr(misure, "saltate", {}))


def registra_passaggio(motivo: str, perche: str) -> None:
    """Un land che passa nonostante il peggioramento si vede a schermo e resta scritto in runs/land-forzati.log."""
    riga = f"ATTENZIONE, LAND LASCIATO PASSARE ({perche}) anche se: {motivo}"
    print(riga)
    radice = CASA.parent.parent if CASA.parent.name == "work" else CASA
    (radice / "runs").mkdir(exist_ok=True)
    with (radice / "runs" / "land-forzati.log").open("a", encoding="utf-8") as registro:
        registro.write(riga + "\n")


def _motivo_del_land(worktree: Path, base: str, token: str, di_main: float) -> str | None:
    if mancanti := senza_test(worktree, base):
        return "questi file di codice non hanno nessun test che li nomina, la copertura scenderebbe: " + ", ".join(mancanti)
    trovata = pr_sviluppo(token)
    return peggioramenti(token, trovata[0], di_main) if trovata else None


def motivo_land(worktree: Path, base: str, correzione: bool = False, token: str | None = None) -> str | None:
    """Prima di pubblicare: None se si può, altrimenti il motivo (anche Sonar muto o token mancante)."""
    from tools import copia_accesa, promozione_pubblica  # qui dentro: evitano cicli di import

    if PROGETTO != promozione_pubblica.PROGETTO and copia_accesa.accesa(worktree):
        with su_progetto(promozione_pubblica.PROGETTO):  # il Sonar privato è fermo: si confronta con la copia
            return motivo_land(worktree, base, correzione, token)
    try:
        token = token or carica_token()
        di_main = copertura(token, branch="main")
        print(f"Copertura Sonar di main: {di_main:.2f}% (non deve scendere).")
        motivo = _motivo_del_land(worktree, base, token, di_main)
        if motivo is None:
            return None
        if correzione:
            registra_passaggio(motivo, "SONAR_CORREZIONE=1")
            return None
        # sviluppo già peggiorato: passa chi porta test, altrimenti la correzione non entrerebbe mai
        if motivo.startswith("questi file") or not any(p.startswith("tests/") for p in test_mirati.file_cambiati(worktree, base)):
            return motivo
        registra_passaggio(motivo, "la modifica porta test")
    except CoperturaNonLetta as errore:
        return str(errore)
    return None


def motivo_diff(worktree: Path, base: str) -> str | None:
    """La parte del controllo che non chiede niente a Sonar: la casa la fa prima di approvare."""
    if mancanti := senza_test(worktree, base):
        return "questi file di codice non hanno nessun test che li nomina, la copertura scenderebbe: " + ", ".join(mancanti)
    return motivo_righe_nuove(worktree, base)


def come_la_pubblicazione(base: str) -> str | None:
    """G25: dopo le righe nuove, la stessa prova della pubblicazione (copia nella provvisoria), così le sessioni e il
    land hanno un comando solo e una prova rossa solo lì si vede prima di entrare."""
    print("Prova del lavoro come la fa la pubblicazione (copia nella cartella provvisoria) ...", flush=True)
    return promozione_verifica.come_la_pubblicazione(Path.cwd(), main=base)


def main(argv: list[str]) -> int:
    modo = argv[0] if argv else ""
    if modo == "land":
        base = argv[1] if len(argv) > 1 else "origin/main"
        motivo = motivo_land(Path.cwd(), base, correzione=os.environ.get("SONAR_CORREZIONE") == "1")
        motivo = motivo or motivo_righe_nuove(Path.cwd(), base) or come_la_pubblicazione(base)
    elif modo == "righe" and len(argv) > 1:
        motivo = motivo_diff(Path.cwd(), argv[1]) or come_la_pubblicazione(argv[1])
    elif modo == "promozione":
        commit = workspace.lancia_git(Path.cwd(), "rev-parse", "origin/sviluppo", text=True).stdout.strip()
        motivo = motivo_promozione(commit)
    else:
        print("Uso: python -m tools.sonar_copertura land [base] | righe <base> | promozione")
        return 2
    if motivo:
        # la bilancia ferma ha già il suo titolo: non è un peggioramento
        print(motivo if motivo.startswith(misura_rotta.TITOLO) else f"SONAR BLOCCA (non deve peggiorare): {motivo}")
        return 1
    print("Sonar: copertura e sicurezza non peggiorano.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
