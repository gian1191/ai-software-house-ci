"""Le copie di lavoro finite di giri e prove, `work/giro*`, `prova*`, `controll*`, `misur*` (ordine O32).

Una volta al giorno le conta, le pesa e dice quali si possono togliere. Per i primi 7 giorni fa soltanto l'elenco. Poi
toglie solo se Claude ha guardato l'elenco e l'ha trovato giusto:

    python -m tools.pulizia_copie_finite                       mostra l'elenco e la sua impronta
    python -m tools.pulizia_copie_finite guardato <impronta>   l'elenco è tutto giusto: da ora toglie da sola
    python -m tools.pulizia_copie_finite sbagliato "<perché>"  c'è un errore: resta solo l'elenco

Si toglie solo una copia ferma da più di 7 giorni, senza file non salvati, con ogni salvataggio in un ramo, senza
lucchetto e senza programmi accesi. Prima scrive in `runs/copie-tolte.log` come rifarla, poi usa `git worktree remove`,
mai con la forza. Se git rifiuta si ferma, avvisa e torna al solo elenco. Nel dubbio la copia resta.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from tools import ferma_tutto, notifica_mac, pulizia_automatica, recinto, workspace
from tools import pulizia_rami_fermi as fermi
from tools import pulizia_rami_inutili as inutili
from tools import pulizia_rami_remoti as remoti

GIORNI, GIORNO = fermi.GIORNI, fermi.GIORNO
PER_GIRO = 20  # al giorno
STATO, REGISTRO = "copie-finite.json", "copie-tolte.log"
# solo nomi semplici: il nome finisce nella riga del registro che qualcuno incollerà in un terminale
_NOME = re.compile(r"(?:giro|prova|controll|misur)[A-Za-z0-9._-]*")
# quello che le prove lasciano e rifanno da sole: il resto dei file che git ignora conta come «non salvato»
_RESTI = {"__pycache__", ".venv", "venv", "node_modules", ".mypy_cache", ".ruff_cache", ".pytest_cache"}
_RESTI_RUNS = ("runs/.load-guard/", "runs/.provvisorie/", "runs/copie-misura/")
_A_META = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "BISECT_LOG", "rebase-merge", "rebase-apply")

DA_TOGLIERE, NON_SALVATI, SENZA_RAMO = "da togliere", "con file non salvati", "con salvataggi che non stanno in nessun ramo"
RECENTE, ACCESA, LUCCHETTO = "ferme da meno di 7 giorni", "con un programma acceso", "chiuse con il lucchetto"
NON_SO = "che non riesco a leggere"
ORDINE = (DA_TOGLIERE, NON_SALVATI, SENZA_RAMO, RECENTE, ACCESA, LUCCHETTO, NON_SO)


# --- la memoria ---------------------------------------------------------------------------------------------------

def leggi_stato(runs: Path, adesso: float) -> dict:
    """Se la memoria manca o è rovinata si riparte da capo, cioè da 7 giorni di solo elenco."""
    nuovo = {"inizio": float(adesso), "giorno": "", "elenco": {}, "conti": [], "guardato": False, "fermata": "", "avvisato": False}
    try:
        letto = json.loads((runs / STATO).read_text(encoding="utf-8"))
        if {chiave: type(letto[chiave]) for chiave in nuovo} == {chiave: type(valore) for chiave, valore in nuovo.items()}:
            return letto
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return nuovo


def salva_stato(runs: Path, stato: dict) -> None:
    runs.mkdir(exist_ok=True)
    provvisorio = runs / f"{STATO}.nuovo"
    provvisorio.write_text(json.dumps(stato, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(provvisorio, runs / STATO)


# --- quali copie --------------------------------------------------------------------------------------------------

def _git(dove: Path, *argomenti: str, **altro) -> subprocess.CompletedProcess:
    # senza i lucchetti facoltativi `git status` non riscrive l'indice: guardare una copia non la fa sembrare usata oggi
    return workspace.lancia_git(dove, *argomenti, voci={"GIT_OPTIONAL_LOCKS": "0"}, text=True, timeout=120, **altro)


def rami_veri(casa: Path, esegui=subprocess.run) -> list[str] | None:
    """I salvataggi in cima ai rami che su GitHub ci sono adesso e che questo computer ha. Un `origin/…` ricordato ma già
    tolto da GitHub non conta. None se GitHub non risponde (allora non si toglie niente)."""
    try:
        rami = remoti.rami_remoti(casa, esegui)
    except (OSError, subprocess.SubprocessError):
        rami = None
    if rami is None:
        return None
    domanda = "".join(f"{sha}\n" for sha in sorted(set(rami.values())))
    esito = _git(casa, "cat-file", "--batch-check=%(objectname) %(objecttype)", input=domanda)
    return [riga.split()[0] for riga in esito.stdout.splitlines() if riga.endswith(" commit")]


def copie(casa: Path) -> dict[str, dict] | None:
    """Nome → {sha, lucchetto} delle copie di lavoro di giri e prove che stanno proprio in `work/`. None se git non risponde."""
    esito = _git(casa, "worktree", "list", "--porcelain", "-z")
    if esito.returncode != 0:
        return None
    trovate = {}
    for blocco in esito.stdout.split("\0\0"):
        voci = dict((riga.split(" ", 1) + [""])[:2] for riga in blocco.split("\0") if riga)
        posto = Path(voci.get("worktree", ""))
        if posto.parent == casa / "work" and _NOME.fullmatch(posto.name) and posto.is_dir() and posto.resolve() == posto:
            trovate[posto.name] = {"sha": voci.get("HEAD", ""), "lucchetto": "locked" in voci}
    return trovate


def programmi(esegui=subprocess.run) -> list[str] | None:
    """I comandi accesi e le cartelle dove lavorano. None se non si riesce a vederli (allora non si toglie niente)."""
    try:
        accesi = recinto._processi(esegui)
    except recinto.ProgrammaRimastoAcceso:
        return None
    cartelle = recinto._cartelle_di_lavoro([uno.pid for uno in accesi])
    if os.getpid() not in cartelle:  # non vede nemmeno sé stesso: le cartelle degli altri non si sanno
        return None
    return [uno.comando for uno in accesi] + [str(cartella) for cartella in cartelle.values()]


def _usata(nome: str, accesi: list[str]) -> bool:
    intero = re.compile(rf"(?<![\w.-]){re.escape(nome)}(?![\w.-])")
    return any(intero.search(testo) for testo in accesi)


def _ultimo_uso(copia: Path, dati: Path) -> float:
    """L'ultima volta che è cambiato qualcosa: la cartella, quello che c'è in cima e i fogli di git di quella copia."""
    fogli = [copia, *copia.iterdir(), dati / "HEAD", dati / "index", dati / "logs" / "HEAD"]
    return max(foglio.lstat().st_mtime for foglio in fogli if os.path.lexists(foglio))


def _un_resto(percorso: str) -> bool:
    pezzi = percorso.rstrip("/").split("/")
    return bool(_RESTI.intersection(pezzi)) or percorso.startswith(_RESTI_RUNS) or pezzi[-1] == ".DS_Store"


def _tutto_salvato(copia: Path, dati: Path) -> bool:
    """Nessun file cambiato, nuovo o ignorato, tranne i resti delle prove; e nessuna unione lasciata a metà."""
    esito = _git(copia, "status", "--porcelain", "-z", "--untracked-files=all", "--ignored", "--ignore-submodules=none")
    righe = [riga for riga in esito.stdout.split("\0") if riga]
    return esito.returncode == 0 and all(riga.startswith("!! ") and _un_resto(riga[3:]) for riga in righe) \
        and not any((dati / nome).exists() for nome in _A_META)


def _tutto_in_un_ramo(copia: Path, sha: str, dati: Path, rami: list[str]) -> bool:
    """Ogni salvataggio su cui la copia è passata sta in un ramo, di qui o di GitHub. Se git non ne trova uno: no."""
    passati = {sha}
    if (dati / "logs" / "HEAD").exists():  # tolta la copia, questo elenco sparisce con lei
        for riga in (dati / "logs" / "HEAD").read_text(encoding="utf-8", errors="replace").splitlines():
            passati.update(riga.split(" ", 2)[:2])
    passati.discard("0" * 40)
    esito = _git(copia, "rev-list", "--max-count=1", *sorted(passati), "--not", "--branches", *rami, "--")
    return esito.returncode == 0 and not esito.stdout.strip()


def _peso(copia: Path) -> int:
    """I byte occupati sul disco, senza seguire i collegamenti."""
    totale = 0
    for cartella, _sotto, file in os.walk(copia):
        for nome in file:
            try:
                totale += os.lstat(os.path.join(cartella, nome)).st_blocks * 512
            except OSError:  # sparito mentre si contava
                continue
    return totale


def giudica(casa: Path, nome: str, voce: dict, accesi: list[str], rami: list[str], adesso: float) -> str:
    """Che cosa è questa copia: una delle voci di ORDINE. Solo DA_TOGLIERE si può togliere."""
    copia = casa / "work" / nome
    if voce["lucchetto"]:
        return LUCCHETTO
    if _usata(nome, accesi):
        return ACCESA
    try:
        esito = _git(copia, "rev-parse", "--absolute-git-dir")
        dati = Path(esito.stdout.strip())
        if esito.returncode != 0 or dati.parent.name != "worktrees":
            return NON_SO
        if not _tutto_salvato(copia, dati):
            return NON_SALVATI
        if not _tutto_in_un_ramo(copia, voce["sha"], dati, rami):
            return SENZA_RAMO
        return DA_TOGLIERE if adesso - _ultimo_uso(copia, dati) > GIORNI * GIORNO else RECENTE
    except (OSError, subprocess.SubprocessError, workspace.WorkspaceError):
        return NON_SO


# --- l'elenco -----------------------------------------------------------------------------------------------------

def _mb(byte: int) -> str:
    return f"{byte / 1_000_000:.0f} MB"


def conti(gruppi: dict[str, dict[str, int]]) -> list[str]:
    """Quante copie, quanto pesano e, gruppo per gruppo, quali."""
    tutte = [peso for gruppo in gruppi.values() for peso in gruppo.values()]
    righe = [f"Copie di giri e prove in work/: {len(tutte)}, pesano {_mb(sum(tutte))}."]
    return righe + [f"Copie {cosa}: {len(gruppi[cosa])}, {_mb(sum(gruppi[cosa].values()))} ({', '.join(sorted(gruppi[cosa]))})."
                    for cosa in ORDINE if gruppi[cosa]]


# --- togliere -----------------------------------------------------------------------------------------------------

def _scrivi_registro(runs: Path, riga: str) -> bool:
    """Falso se la riga non è arrivata sul disco: allora non si toglie."""
    try:
        with open(runs / REGISTRO, "a", encoding="utf-8") as registro:
            registro.write(riga + "\n")
            registro.flush()
            os.fsync(registro.fileno())
        return True
    except OSError:
        return False


def togli(casa: Path, nome: str, sha: str, runs: Path, adesso: float, accesi=programmi, rami=rami_veri) -> tuple[str, str]:
    """(riga per il registro della pulizia, perché fermarsi: vuoto se si può andare avanti). Ricontrolla tutto un attimo prima."""
    resta = f"Non tolgo la copia work/{nome}: "
    voce, vivi, veri = (copie(casa) or {}).get(nome), accesi(), rami(casa)
    if voce is None or vivi is None or veri is None or voce["sha"] != sha \
            or giudica(casa, nome, voce, vivi, veri, adesso) != DA_TOGLIERE:
        return resta + "è cambiata nel frattempo.", ""
    quando = time.strftime("%Y-%m-%d %H:%M:%S")
    if not _scrivi_registro(runs, f"{quando} | {nome} | {sha} | per rifarla: git worktree add --detach work/{nome} {sha}"):
        return resta + "non riesco a scrivere il registro.", "non riesco a scrivere il registro delle copie tolte"
    try:
        tolta = _git(casa, "worktree", "remove", str(casa / "work" / nome)).returncode == 0
    except (OSError, subprocess.SubprocessError, workspace.WorkspaceError):
        tolta = False
    if not tolta:
        return resta + "git ha rifiutato.", f"git ha rifiutato di togliere la copia work/{nome}"
    return f"Tolta la copia work/{nome}: era finita. Come rifarla: runs/{REGISTRO}.", ""


def _togli_le_prime(casa: Path, stato: dict, scelte: dict[str, str], runs: Path, adesso: float, accesi, rami) -> list[str]:
    righe: list[str] = []
    for nome in sorted(scelte)[:PER_GIRO]:
        # «sbagliato» e «Ferma tutto» valgono anche a metà del giro
        if not fermi.accesa(leggi_stato(runs, adesso), adesso) or ferma_tutto.ferma(runs):
            break
        riga, fermata = togli(casa, nome, scelte[nome], runs, adesso, accesi, rami)
        righe.append(riga)
        if fermata:
            stato.update(fermata=fermata, avvisato=False)
            return [*righe, "La pulizia delle copie finite si ferma: resta solo l'elenco finché Claude non guarda perché."]
    return righe


# --- il giro ------------------------------------------------------------------------------------------------------

def _da_dire(stato: dict, adesso: float) -> str:
    if stato["fermata"]:
        return f"La pulizia delle copie finite si è fermata: {stato['fermata']}. Tu: chiedi a Claude di guardare."
    if fermi.settimana_finita(stato, adesso) and not stato["guardato"]:
        return f"{stato['conti'][0]} L'elenco di quelle finite è pronto da 7 giorni. Tu: chiedi a Claude di guardarlo (ordine O32)."
    return ""


def passo(cwd: Path, esegui=subprocess.run, applica: bool = False, adesso: float | None = None,
          avvisa=notifica_mac.manda_ovunque, accesi=programmi, rami=rami_veri) -> list[str]:
    """Con applica=False mostra e basta: non scrive e non toglie niente. Con applica=True lavora una volta al giorno."""
    ora = time.time() if adesso is None else adesso
    oggi = time.strftime("%Y%m%d", time.localtime(ora))
    casa = inutili._cartella_runs(cwd, esegui).parent.resolve()
    runs = casa / "runs"
    if applica and (ferma_tutto.ferma(runs) or leggi_stato(runs, ora)["giorno"] == oggi):
        return []
    trovate, vivi, veri = copie(casa), accesi(), rami(casa)
    if trovate is None or vivi is None or veri is None:
        return ["Copie di giri e prove: non riesco a vedere le copie, i rami o i programmi accesi, non tolgo niente."]
    gruppi: dict[str, dict[str, int]] = {cosa: {} for cosa in ORDINE}
    for nome, voce in trovate.items():
        gruppi[giudica(casa, nome, voce, vivi, veri, ora)][nome] = _peso(casa / "work" / nome)
    righe = conti(gruppi)
    if not applica:
        return righe
    scelte = {nome: trovate[nome]["sha"] for nome in gruppi[DA_TOGLIERE]}
    stato = leggi_stato(runs, ora)  # contare è lento: la memoria si legge dopo, così vale l'ultima parola di Claude
    stato.update(giorno=oggi, conti=righe)
    if fermi.accesa(stato, ora):
        righe = righe + _togli_le_prime(casa, stato, scelte, runs, ora, accesi, rami)
    else:  # chi esce dall'elenco resta scritto: si guarda la settimana intera
        stato["elenco"].update(scelte)
    ultima = leggi_stato(runs, ora)
    if ultima["fermata"] and not stato["fermata"]:
        stato.update(guardato=False, fermata=ultima["fermata"], avvisato=False)
    if (frase := _da_dire(stato, ora)) and not stato["avvisato"]:
        stato["avvisato"] = avvisa("Copie finite di giri e prove", frase) != "nessuno"
    salva_stato(runs, stato)
    return righe


def fase(cwd: Path, _oggi: str, applica: bool, esegui) -> list[str]:
    """La fase della pulizia tutta. Sulla macchina Oracle, dove la pulizia è spenta, la chiama il servizio dei giri."""
    righe = passo(cwd, esegui, applica=applica)
    if applica:
        pulizia_automatica.registra(cwd, righe)
    return righe


# --- chi guarda l'elenco ------------------------------------------------------------------------------------------

def _mostra(stato: dict, adesso: float) -> list[str]:
    righe = [f"work/{nome}  {sha[:8]}" for nome, sha in sorted(stato["elenco"].items())]
    giorni = int((adesso - stato["inizio"]) // GIORNO)
    come = "accesa: toglie da sola" if fermi.accesa(stato, adesso) else f"solo elenco, da {giorni} giorni"
    fermata = [f"Fermata: {stato['fermata']}."] if stato["fermata"] else []
    return [*stato["conti"], "Elenco di tutta la settimana:", *righe, *fermata,
            f"La pulizia è {come}. Impronta dell'elenco: {fermi.impronta(stato)}"]


def main(argv: list[str], cwd: Path | None = None, adesso: float | None = None) -> int:
    ora = time.time() if adesso is None else adesso
    runs = inutili._cartella_runs(cwd or Path.cwd())
    stato = leggi_stato(runs, ora)
    if not argv:
        print("\n".join(_mostra(stato, ora)))
        return 0
    if len(argv) != 2 or argv[0] not in ("guardato", "sbagliato") or not argv[1].strip():
        print(__doc__)
        return 2
    if argv[0] == "sbagliato":
        stato.update(guardato=False, fermata=argv[1].strip(), avvisato=False)
        frase = "Resta solo l'elenco. Dillo a Titolare."
    elif not fermi.settimana_finita(stato, ora):
        print("I 7 giorni di solo elenco non sono ancora finiti: non accendo niente.")
        return 1
    elif argv[1] != fermi.impronta(stato):
        print("L'elenco è cambiato da quando l'hai guardato: riguardalo.")
        return 1
    else:
        stato.update(guardato=True, fermata="", avvisato=False, giorno="")
        frase = "Accesa: dal prossimo giro toglie da sola. Dillo a Titolare."
    salva_stato(runs, stato)
    print(frase)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
