"""I rami `ai/…` su GitHub fermi da più di 7 giorni e senza richiesta aperta (ordine O29).

Per i primi 7 giorni fa soltanto l'elenco. Poi toglie i rami solo se Claude ha guardato l'elenco e l'ha trovato giusto:

    python -m tools.pulizia_rami_fermi                       mostra l'elenco e la sua impronta
    python -m tools.pulizia_rami_fermi guardato <impronta>   l'elenco è tutto giusto: da ora toglie da sola
    python -m tools.pulizia_rami_fermi sbagliato "<perché>"  c'è un errore: resta solo l'elenco

Un ramo già in `main` si toglie; uno che non c'è si toglie solo dopo aver riletto da GitHub la sua etichetta `archivio/…`
sullo stesso commit. Prima di ogni cancellazione scrive in `runs/rami-tolti.log` come rifare il ramo. Se GitHub rifiuta una
cancellazione si ferma, avvisa e non riprova finché qualcuno non ha guardato. Nel dubbio il ramo resta.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from tools import notifica_mac, pulizia_automatica, ramo_cervello, rami_protetti, sessioni_del_piano
from tools import pulizia_rami_inutili as inutili
from tools import pulizia_rami_locali as locali
from tools import pulizia_rami_remoti as remoti

GIORNI = 7
GIORNO = 86400.0
PER_GIRO = 5
STATO, REGISTRO = "rami-fermi.json", "rami-tolti.log"
MAIN = "refs/remotes/origin/main"
# solo nomi semplici: il nome finisce nella riga del registro che qualcuno incollerà in un terminale
_NOME = re.compile(r"ai/[A-Za-z0-9][A-Za-z0-9._/-]*")
GIA_IN_MAIN = "è già in main"
NON_RISPONDE = "rami fermi su GitHub: git o gh non rispondono, non tolgo niente"


# --- la memoria ---------------------------------------------------------------------------------------------------

def leggi_stato(runs: Path, adesso: float) -> dict:
    """La memoria della pulizia. Se manca o è rovinata si riparte da capo, cioè da 7 giorni di solo elenco."""
    return leggi_memoria(runs, STATO, {"inizio": float(adesso), "visti": {}, "elenco": {}, "guardato": False, "fermata": "", "avvisato": False})


def leggi_memoria(runs: Path, nome: str, nuovo: dict) -> dict:
    """La memoria scritta in `nome`, o `nuovo` se manca o non ha la sua forma. Serve anche alle copie finite (O32)."""
    try:
        letto = json.loads((runs / nome).read_text(encoding="utf-8"))
        if {chiave: type(letto[chiave]) for chiave in nuovo} == {chiave: type(valore) for chiave, valore in nuovo.items()}:
            return letto
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return nuovo


def salva_stato(runs: Path, stato: dict, nome: str = STATO) -> None:
    runs.mkdir(exist_ok=True)
    provvisorio = runs / f"{nome}.nuovo"
    provvisorio.write_text(json.dumps(stato, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(provvisorio, runs / nome)


def impronta(stato: dict) -> str:
    """Cambia se nell'elenco cambia un ramo o un commit."""
    return hashlib.sha256(json.dumps(stato["elenco"], sort_keys=True).encode("utf-8")).hexdigest()[:8]


def settimana_finita(stato: dict, adesso: float) -> bool:
    return adesso - stato["inizio"] >= GIORNI * GIORNO


def accesa(stato: dict, adesso: float) -> bool:
    return stato["guardato"] and not stato["fermata"] and settimana_finita(stato, adesso)


# --- quali rami ---------------------------------------------------------------------------------------------------

def _data_del_commit(cwd: Path, esegui, ramo: str, sha: str) -> float | None:
    """La data dell'ultimo commit; None se non si legge."""
    if remoti._git(esegui, cwd, "cat-file", "-e", f"{sha}^{{commit}}").returncode != 0:
        remoti._git(esegui, cwd, "fetch", "-q", "origin", f"refs/heads/{ramo}")
    esito = remoti._git(esegui, cwd, "log", "-1", "--format=%ct", sha)
    testo = esito.stdout.strip()
    return float(testo) if esito.returncode == 0 and testo.isdigit() else None


def _motivo(cwd: Path, esegui, sha: str, giorni: int) -> str | None:
    """Perché il ramo si può togliere; None se git non sa dire se è in main."""
    esito = remoti._git(esegui, cwd, "merge-base", "--is-ancestor", sha, MAIN).returncode
    return {0: GIA_IN_MAIN, 1: f"non è in main, è fermo da {giorni} giorni e non ha una richiesta aperta"}.get(esito)


def candidati(cwd: Path, esegui, adesso: float) -> tuple[dict[str, str], dict[str, dict]] | None:
    """(tutti i rami ai/… → commit, quelli da togliere → commit e motivo). None se manca anche una sola lettura."""
    main = remoti._git(esegui, cwd, "fetch", "-q", "--no-write-fetch-head", "origin", f"+refs/heads/main:{MAIN}")
    if main.returncode != 0 or not ramo_cervello.prendi(cwd, esegui):
        return None
    rami = remoti.rami_remoti(cwd, esegui)
    aperte = remoti.rami_di_pr_aperte(cwd, esegui)
    concluse = sessioni_del_piano.finite(cwd, esegui)
    if rami is None or aperte is None or concluse is None:
        return None
    fila = inutili.ordini_in_fila(inutili._cartella_runs(cwd, esegui))
    nostri = {ramo: sha for ramo, sha in sorted(rami.items()) if _NOME.fullmatch(ramo) and not remoti.non_si_toglie(ramo)}
    scelti = {}
    for ramo, sha in nostri.items():
        if ramo in aperte or ramo in fila or sessioni_del_piano.aperta(ramo, concluse):
            continue
        data = _data_del_commit(cwd, esegui, ramo, sha)
        if data is None or adesso - data < GIORNI * GIORNO or locali._sessione_viva(ramo, esegui):
            continue
        motivo = _motivo(cwd, esegui, sha, int((adesso - data) // GIORNO))
        if motivo:
            scelti[ramo] = {"sha": sha, "motivo": motivo}
    return nostri, scelti


def _aggiorna_visti(stato: dict, rami: dict[str, str], adesso: float) -> None:
    """Da quando ogni ramo è fermo su quel commit: un commit vecchio spinto oggi è un ramo toccato oggi."""
    prima = stato["visti"]
    stato["visti"] = {ramo: prima[ramo] if prima.get(ramo, [""])[0] == sha else [sha, adesso] for ramo, sha in rami.items()}


# --- togliere -----------------------------------------------------------------------------------------------------

def _come_rifarlo(ramo: str, sha: str, tag: str) -> str:
    prendi = f"git fetch origin tag {tag}" if tag else "git fetch origin main"
    return f"{prendi} && git push origin {sha}:refs/heads/{ramo}"


def _scrivi_registro(runs: Path, riga: str, nome: str = REGISTRO) -> bool:
    """Falso se la riga non è arrivata sul disco: allora non si cancella. Questo registro non si accorcia mai."""
    try:
        with open(runs / nome, "a", encoding="utf-8") as registro:
            registro.write(riga + "\n")
            registro.flush()
            os.fsync(registro.fileno())
        return True
    except OSError:
        return False


def togli(cwd: Path, esegui, ramo: str, voce: dict, runs: Path) -> tuple[str, bool]:
    """(riga per il registro della pulizia, vero se si può andare avanti con il ramo dopo)."""
    sha, tag = voce["sha"], ""
    resta = f"Non tolgo il ramo {ramo} su GitHub: "
    if voce["motivo"] != GIA_IN_MAIN:
        tag = remoti._salva_tag(esegui, cwd, ramo, sha)
        if not tag:
            return resta + "non riesco a salvare la sua etichetta.", True
    aperte = remoti.rami_di_pr_aperte(cwd, esegui)
    if aperte is None or ramo in aperte:
        return resta + "ora ha una richiesta aperta, o GitHub non risponde.", True
    if remoti._sul_remoto(esegui, cwd, f"refs/heads/{ramo}") != sha:
        return resta + "è cambiato nel frattempo.", True
    quando = time.strftime("%Y-%m-%d %H:%M:%S")
    if not _scrivi_registro(runs, f"{quando} | {ramo} | {sha} | {voce['motivo']} | per rifarlo: {_come_rifarlo(ramo, sha, tag)}"):
        return resta + "non riesco a scrivere il registro.", False
    comando = rami_protetti.comando_cancella(ramo)
    comando.insert(2, f"--force-with-lease=refs/heads/{ramo}:{sha}")  # GitHub cancella solo se il ramo è ancora su quel commit
    esito = esegui(comando, cwd=str(cwd), capture_output=True, text=True, timeout=120)
    if esito.returncode == 0:
        copia = f" Copia nell'etichetta {tag}." if tag else ""
        return f"Tolto il ramo {ramo} su GitHub: {voce['motivo']}.{copia} Come rifarlo: runs/{REGISTRO}.", True
    rimasto = remoti._sul_remoto(esegui, cwd, f"refs/heads/{ramo}")
    if rimasto == sha:
        voce["rifiutato"] = True
    return resta + "GitHub non l'ha cancellato.", rimasto not in (sha, None)


def _togli_i_primi(cwd: Path, esegui, stato: dict, scelti: dict[str, dict], runs: Path, adesso: float) -> list[str]:
    righe: list[str] = []
    pronti = [ramo for ramo in scelti if adesso - stato["visti"][ramo][1] >= GIORNI * GIORNO]
    for ramo in pronti[:PER_GIRO]:
        riga, avanti = togli(cwd, esegui, ramo, scelti[ramo], runs)
        righe.append(riga)
        if scelti[ramo].get("rifiutato"):
            stato["avvisato"] = False
            stato["fermata"] = f"GitHub ha rifiutato di togliere il ramo {ramo}"
            righe.append("La pulizia dei rami fermi si ferma: resta solo l'elenco finché Claude non guarda perché.")
        if not avanti:
            break
    return righe


# --- il giro ------------------------------------------------------------------------------------------------------

def _solo_elenco(stato: dict, scelti: dict[str, dict]) -> list[str]:
    """Aggiunge all'elenco e dà le righe dei soli rami nuovi. Chi esce resta scritto: si guarda la settimana intera."""
    nuovi = {ramo: voce for ramo, voce in scelti.items() if stato["elenco"].get(ramo, {}).get("sha") != voce["sha"]}
    stato["elenco"].update(nuovi)
    return [f"Solo elenco: toglierei il ramo {ramo} su GitHub: {voce['motivo']}." for ramo, voce in nuovi.items()]


def _da_dire(stato: dict, adesso: float) -> str:
    if stato["fermata"]:
        return f"La pulizia dei rami vecchi si è fermata: {stato['fermata']}. Tu: chiedi a Claude di guardare."
    if settimana_finita(stato, adesso) and not stato["guardato"]:
        return "L'elenco dei rami vecchi è pronto da 7 giorni. Tu: chiedi a Claude di guardarlo (ordine O29)."
    return ""


def passo(cwd: Path, esegui=subprocess.run, applica: bool = False, adesso: float | None = None,
          avvisa=notifica_mac.manda_ovunque) -> list[str]:
    """Con applica=False mostra e basta: non scrive niente, né qui né su GitHub."""
    ora = time.time() if adesso is None else adesso
    letti = candidati(cwd, esegui, ora)
    if letti is None:
        return [NON_RISPONDE]
    rami, scelti = letti
    if not applica:
        return [f"Toglierei il ramo {ramo} su GitHub: {voce['motivo']}." for ramo, voce in scelti.items()]
    runs = inutili._cartella_runs(cwd, esegui)
    stato = leggi_stato(runs, ora)
    _aggiorna_visti(stato, rami, ora)
    righe = _togli_i_primi(cwd, esegui, stato, scelti, runs, ora) if accesa(stato, ora) else _solo_elenco(stato, scelti)
    frase = _da_dire(stato, ora)
    if frase and not stato["avvisato"]:
        stato["avvisato"] = avvisa("Rami vecchi su GitHub", frase) != "nessuno"
    salva_stato(runs, stato)
    return righe


def fase(cwd: Path, _oggi: str, applica: bool, esegui) -> list[str]:
    """La fase della pulizia tutta."""
    righe = passo(cwd, esegui, applica=applica)
    if applica:
        pulizia_automatica.registra(cwd, righe)
    return righe


# --- chi guarda l'elenco ------------------------------------------------------------------------------------------

def _mostra(stato: dict, adesso: float) -> list[str]:
    righe = [f"{ramo}  {voce['sha'][:8]}  {voce['motivo']}" for ramo, voce in sorted(stato["elenco"].items())]
    giorni = int((adesso - stato["inizio"]) // GIORNO)
    come = "accesa: toglie da sola" if accesa(stato, adesso) else f"solo elenco, da {giorni} giorni"
    fermata = [f"Fermata: {stato['fermata']}."] if stato["fermata"] else []
    return [*righe, *fermata, f"La pulizia è {come}. Impronta dell'elenco: {impronta(stato)}"]


def rispondi(argv: list[str], stato: dict, ora: float, uso: str | None) -> tuple[int, str]:
    """Segna nella memoria «guardato» o «sbagliato». (come uscire, che cosa dire); con 0 la memoria va salvata."""
    if len(argv) != 2 or argv[0] not in ("guardato", "sbagliato") or not argv[1].strip():
        return 2, uso or ""
    if argv[0] == "sbagliato":
        stato.update(guardato=False, fermata=argv[1].strip(), avvisato=False)
        return 0, "Resta solo l'elenco. Dillo a Titolare."
    if not settimana_finita(stato, ora):
        return 1, "I 7 giorni di solo elenco non sono ancora finiti: non accendo niente."
    if argv[1] != impronta(stato):
        return 1, "L'elenco è cambiato da quando l'hai guardato: riguardalo."
    stato.update(guardato=True, fermata="", avvisato=False)
    return 0, "Accesa: dal prossimo giro toglie da sola. Dillo a Titolare."


def main(argv: list[str], cwd: Path | None = None, adesso: float | None = None) -> int:
    ora = time.time() if adesso is None else adesso
    runs = inutili._cartella_runs(cwd or Path.cwd())
    stato = leggi_stato(runs, ora)
    if not argv:
        print("\n".join(_mostra(stato, ora)))
        return 0
    esito, frase = rispondi(argv, stato, ora, __doc__)
    if esito == 0:
        salva_stato(runs, stato)
    print(frase)
    return esito


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
