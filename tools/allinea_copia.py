"""La copia della casa su Oracle segue `main` da sola, e controlla di essere un clone che dorme e senza chiavi (O20).

    python -m tools.allinea_copia

Lo lancia ogni 10 minuti il servizio `ai-software-house-allinea` (`tools/servizi_installa.sh installa clone`). Prende da
GitHub quello che è già in `main` e va avanti SOLO in avanti veloce e SOLO se la copia è pulita: se non può lascia tutto
com'è, scrive perché e avvisa. Con la casa ferma (tools/ferma_tutto.py) non prende niente, ma i controlli li fa lo stesso.
Non butta mai via niente e non tocca `work/` e `runs/`. I guardiani che fermano i comandi
pericolosi stanno in questa copia: per questo si aggiorna per prima. Usa solo pezzi di Python di base, così funziona anche
quando le librerie della casa sono a metà.
"""
from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

from tools import cerca_chiavi, ferma_tutto, notifica_esito, notifica_mac, programmi_voluti, servizi_elenco, si_per_main, sistema, workspace

RADICE = Path(__file__).resolve().parent.parent
RAMI = ("main", "cartella-condivisa")  # il secondo segue main con un nome suo (tools/session_sync.sh)
STATO = "ai-software-house-allinea.json"
AVVISI = "ai-software-house-allinea-avvisi.json"
TITOLO = "La casa su Oracle"
TESTIMONE = "testimone.txt"  # in runs/: chi lavora, «mac» o «linux»; se manca lavora il Mac
VISTI = "specchio-visti.txt"  # in runs/: le impronte delle finte chiavi già guardate da Titolare
PORTA_N8N = 5678
LIBRERIE = "requirements.txt"
ATTESA_GIT, ATTESA_LIBRERIE = 300, 1800  # secondi
SALTATE = {".git", ".venv", "venv", "node_modules", "__pycache__"}


class Fermo(Exception):
    """La copia resta com'è. `tipo`: «rete» può passare da solo, gli altri no."""

    def __init__(self, tipo: str, frase: str):
        super().__init__(frase)
        self.tipo = tipo


def leggi_json(file: Path) -> dict:
    try:
        dati = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return dati if isinstance(dati, dict) else {}


def scrivi_json(file: Path, dati: dict) -> None:
    file.parent.mkdir(parents=True, exist_ok=True)
    provvisorio = file.with_name(f"{file.name}.{os.getpid()}")
    provvisorio.write_text(json.dumps(dati, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    provvisorio.replace(file)


def chi_lavora(casa: Path) -> str:
    """Chi ha il testimone: «mac» o «linux». Finché nessuno lo passa (ordine O08) è il Mac."""
    try:
        scritto = (casa / "runs" / TESTIMONE).read_text(encoding="utf-8").strip()
    except OSError:
        return "mac"
    return "linux" if scritto == "linux" else "mac"


# --- 1. il codice -------------------------------------------------------------------------------------------------

def _git(casa: Path, *argomenti: str) -> subprocess.CompletedProcess:
    return workspace.lancia_git(casa, *argomenti, text=True, timeout=ATTESA_GIT)


def _testa(casa: Path, nome: str = "HEAD") -> str:
    return _git(casa, "rev-parse", "--verify", "--quiet", nome).stdout.strip()


def _ferma_se_non_si_puo(casa: Path) -> None:
    ramo = _git(casa, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
    if ramo not in RAMI:
        raise Fermo("ramo", f"la copia non è sul ramo main (è su «{ramo or 'nessun ramo'}»)")
    stato = _git(casa, "status", "--porcelain", "--untracked-files=no")
    if stato.returncode or stato.stdout.strip():
        raise Fermo("sporca", "la copia ha modifiche non salvate")
    if _git(casa, "merge-base", "--is-ancestor", "HEAD", "origin/main").returncode:
        raise Fermo("storia", "la storia di main non è la continuazione di quella che c'è qui")


def testa_di_main(casa: Path) -> str:
    """L'ultimo main che questo computer conosce, senza chiedere a GitHub."""
    return _testa(casa, "origin/main")


def _serve_il_si(casa: Path, arrivo: str) -> None:
    """O53: se il sì è obbligatorio, `Fermo` quando la versione nuova non ha quello di Titolare."""
    try:
        if (pubblica := si_per_main.chiave()) is None:
            return
        git = si_per_main.git_di(lambda *parole: _git(casa, *parole))
        git("fetch", "--quiet", "origin", "+refs/heads/sviluppo:refs/remotes/origin/sviluppo")  # lì c'è la versione firmata
        si_per_main.controlla_arrivo(git, _testa(casa), arrivo, pubblica)
    except si_per_main.NonLeggo as errore:
        raise Fermo("rete", f"non riesco a controllare il sì di Titolare per il main nuovo: {errore}") from None
    except si_per_main.NonVale as errore:
        raise Fermo("firma", f"in main c'è una versione che non uso ({arrivo[:8]}): {errore}. Tengo quella di prima") from None


def aggiorna_codice(casa: Path) -> str:
    """Porta la copia a `main` e dice a che punto è. `Fermo` se non si può: la copia resta com'era."""
    if _git(casa, "fetch", "--quiet", "origin", "+refs/heads/main:refs/remotes/origin/main").returncode:
        raise Fermo("rete", "non riesco a leggere le novità da GitHub")
    _ferma_se_non_si_puo(casa)
    arrivo = testa_di_main(casa)
    if _testa(casa) != arrivo:
        _serve_il_si(casa, arrivo)
    if _testa(casa) != arrivo and _git(casa, "merge", "--ff-only", "--quiet", arrivo).returncode:  # proprio la versione controllata
        raise Fermo("unione", "git non riesce ad andare avanti (forse un file non salvato sta al posto di uno nuovo)")
    return _testa(casa)


def _impronta_librerie(casa: Path) -> str:
    try:
        return hashlib.sha256((casa / LIBRERIE).read_bytes()).hexdigest()
    except OSError:
        return ""


def aggiorna_librerie(casa: Path, fatta: str | None, esegui=subprocess.run) -> str:
    """Se l'elenco delle librerie è cambiato dall'ultima volta le rifà. Dice l'impronta dell'elenco installato."""
    adesso = _impronta_librerie(casa)
    if adesso == fatta:
        return adesso
    python = str(casa / ".venv" / "bin" / "python")
    comando = [python, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "-r", str(casa / LIBRERIE)]
    try:
        riuscito = esegui(comando, cwd=casa, capture_output=True, text=True, timeout=ATTESA_LIBRERIE, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        riuscito = False
    if not riuscito:
        raise Fermo("librerie", "il codice è nuovo ma non riesco a rifare le librerie: riprovo al prossimo giro")
    return adesso


# --- 2. il clone dorme e non ha chiavi ----------------------------------------------------------------------------

def _n8n_risponde() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", PORTA_N8N), timeout=2):
            return True
    except OSError:
        return False


def accesi(gestore: str, esegui=subprocess.run, n8n=_n8n_risponde) -> list[str]:
    """I programmi della casa accesi su questo computer Linux (i tre servizi e n8n)."""
    trovati = []
    if gestore == "systemd":
        for nome, _ in servizi_elenco.nomi(gestore, Path()):
            try:
                if esegui(["systemctl", "--user", "is-active", "--quiet", nome], timeout=30, check=False).returncode == 0:
                    trovati.append(nome)
            except (OSError, subprocess.SubprocessError):
                continue
    return trovati + (["n8n"] if n8n() else [])


def visti(casa: Path) -> set[str]:
    try:
        return {riga.split()[0] for riga in (casa / "runs" / VISTI).read_text(encoding="utf-8").splitlines() if riga.strip()}
    except OSError:
        return set()


def _con_una_chiave(file: Path, rel: str, impronte: set[str]) -> bool:
    if not rel.startswith("runs/") and "/" in rel:  # il codice del progetto lo guarda già lo scanner della pubblicazione
        return False
    try:
        casi, _ = cerca_chiavi.nei_dati(rel, file.read_bytes(), visti=impronte)
    except OSError:
        return False
    return any(caso.forte for caso in casi)


def chiavi_in_casa(casa: Path, conosciuti: dict | None = None) -> tuple[list[str], dict]:
    """I file della casa con una chiave (dal nome o dal contenuto) e il ricordo dei file già guardati, per il giro dopo."""
    prima, impronte = conosciuti or {}, visti(casa)
    dopo: dict[str, list[int] | None] = {}
    for cartella, sotto, file in os.walk(casa):
        sotto[:] = sorted(nome for nome in sotto if nome not in SALTATE)
        for nome in sorted(file):
            intero = Path(cartella) / nome
            rel = intero.relative_to(casa).as_posix()
            if cerca_chiavi.nome_da_chiave(rel):  # basta il nome: il file può anche non lasciarsi guardare
                dopo[rel] = None
                continue
            try:
                info = intero.lstat()
            except OSError:
                continue
            segno = [info.st_size, info.st_mtime_ns]
            vecchio = prima.get(rel)
            pulito = vecchio == segno
            if not pulito and (intero.is_symlink() or not _con_una_chiave(intero, rel, impronte)):
                pulito = True
            dopo[rel] = segno if pulito else None
    return [rel for rel, segno in dopo.items() if segno is None], dopo


# --- il giro ------------------------------------------------------------------------------------------------------

def avvisa(causa: str, testo: str, registri: Path, invia=None) -> bool:
    """Un avviso, una volta sola per la stessa causa."""
    invia = invia or (lambda titolo, corpo: notifica_mac.manda_ovunque(titolo, corpo) != "nessuno")
    return notifica_esito.manda_una_volta(causa, TITOLO, testo, registri / AVVISI, invia=invia)


def _codice(casa: Path, stato: dict, adesso: float, esegui) -> str | None:
    """Allinea codice e librerie e aggiorna `stato`. Dice il problema, se c'è."""
    try:
        if os.path.lexists(si_per_main.FOGLIO):  # la firma si legge con una libreria: se l'ultima volta è rimasta a metà, prima lei
            stato["librerie"] = aggiorna_librerie(casa, stato.get("librerie"), esegui)
        stato["testa"] = aggiorna_codice(casa)
        stato["librerie"] = aggiorna_librerie(casa, stato.get("librerie"), esegui)
    except Fermo as fermo:
        return _segna(stato, adesso, fermo.tipo, str(fermo))
    except (OSError, subprocess.SubprocessError, workspace.WorkspaceError):
        return _segna(stato, adesso, "git", "git non risponde")
    stato.update(allineato=adesso, problema=None, tipo=None, dal=None)
    return None


def _segna(stato: dict, adesso: float, tipo: str, frase: str) -> str:
    dal = stato.get("dal") if stato.get("tipo") == tipo else None
    stato.update(problema=frase, tipo=tipo, dal=dal or adesso)
    return frase


def _allarme_dell_aiutante() -> str | None:
    """O22: una frase se chi manda i giri pubblici da qui ha scritto qualcosa che non è nostro (o se l'allarme non vede)."""
    from tools import giri_da_oracle  # qui dentro: quel modulo legge lo stato scritto da questo
    if notifica_mac.sotto_prova():
        return None
    try:
        return giri_da_oracle.sorveglia()
    except giri_da_oracle.ReteMuta:  # la rete spesso torna da sola: si riguarda al giro dopo
        return None
    except giri_da_oracle.NonPronto as guaio:
        return str(guaio)


def giro(casa: Path = RADICE, registri: Path | None = None, esegui=subprocess.run, adesso: float | None = None,
         gestore: str | None = None, invia=None, n8n=_n8n_risponde, allarme=_allarme_dell_aiutante) -> list[str]:
    """Un giro intero. Dice le righe rosse (nessuna: tutto bene) e scrive lo stato per chi lo chiede."""
    adesso = time.time() if adesso is None else adesso
    registri = registri or sistema.cartella_registri()
    stato = leggi_json(registri / STATO)
    rosse = []
    # O45: con «Ferma tutto» il codice non si muove; le chiavi e l'allarme si guardano sempre
    if problema := None if ferma_tutto.ferma(casa / "runs") else _codice(casa, stato, adesso, esegui):
        frase = f"Il codice resta com'è: {problema}."
        rosse.append(frase)
        if stato["tipo"] != "rete" or adesso - stato["dal"] > 3600:  # la rete spesso torna da sola
            avvisa(f"codice-{stato['tipo']}-{stato['dal']:.0f}", frase, registri, invia)
    stato["programmi"] = programmi_voluti.vecchi(esegui)
    for riga in stato["programmi"]:
        avvisa(f"programma-{riga}", f"{riga}. Non lo aggiorno da solo.", registri, invia)
    if guaio := allarme():  # va fra le frasi che il Mac legge e manda a Titolare: da qui gli avvisi non partono
        stato["programmi"] = [*stato["programmi"], guaio]
        rosse.append(f"Giri pubblici: {guaio}.")
    dorme = chi_lavora(casa) != "linux"
    stato["accesi"] = accesi(gestore or sistema.gestore_servizi(), esegui, n8n) if dorme else []
    stato["chiavi"], stato["guardati"] = chiavi_in_casa(casa, stato.get("guardati")) if dorme else ([], {})
    if stato["accesi"]:
        rosse.append(f"Questa copia deve dormire, ma qui sono accesi: {', '.join(stato['accesi'])}.")
    if stato["chiavi"]:
        rosse.append(f"Questa copia deve stare senza chiavi, ma ne vedo in {len(stato['chiavi'])} file: "
                     f"{', '.join(stato['chiavi'][:5])}.")
    for riga in rosse[1 if problema else 0:]:
        avvisa(f"{riga}{time.strftime('%Y%m%d', time.localtime(adesso))}", riga, registri, invia)
    stato["giro"] = adesso
    scrivi_json(registri / STATO, stato)
    return rosse


def main() -> int:
    rosse = giro()
    ora = time.strftime("%Y-%m-%d %H:%M:%S")
    for riga in rosse or [ferma_tutto.motivo() or "La copia è allineata a main."]:
        print(f"{ora} {riga}")
    return 1 if rosse else 0


if __name__ == "__main__":
    sys.exit(main())
