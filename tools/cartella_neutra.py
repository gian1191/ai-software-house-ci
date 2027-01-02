"""La cartella condivisa non resta sul ramo main (con quel nome l'app attacca la PR 633 ai thread).

Due ripari: un gancio git «post-checkout» che la riporta subito sul ramo neutro e il giro di pulizia, che installa il
gancio se manca e rimette a posto la cartella.

Il giro di pulizia la tiene anche aggiornata: dopo una pubblicazione in main non si aspetta il prossimo ordine della
fila per usare il codice nuovo. Se non può farlo senza disturbare, scrive perché e quando lo farà.
"""
from __future__ import annotations

import os
import subprocess
from datetime import datetime
from pathlib import Path

from tools import fila_appesi, notifica_esito, si_per_main, sistema, workspace
from tools.percorsi import cartella_ordini

PERCORSO_GANCIO = "hooks/post-checkout"
SALVATO = "tools/git-hooks/post-checkout"  # dove sta nel progetto quando arriva salvato in git
SEGNO = "# gancio-cartella-neutra"
NEUTRO = "cartella-condivisa"
AVVISI = "ai-software-house-senza-si.json"  # le versioni senza il sì già dette a Titolare (O53)
# Sta tutto qui (non chiama file del progetto): deve funzionare anche dopo il checkout di un commit vecchio.
# Agisce solo nella cartella principale (non nei worktree) e solo in avanti: mai commit persi.
GANCIO = f"""#!/bin/sh
{SEGNO}: scritto da tools/cartella_neutra.py, non modificare a mano
[ "$3" = 1 ] || exit 0
[ "$(git rev-parse --absolute-git-dir)" = "$(cd "$(git rev-parse --git-common-dir)" && pwd -P)" ] || exit 0
[ "$(git symbolic-ref -q --short HEAD)" = main ] || exit 0
n=cartella-condivisa
if ! git rev-parse -q --verify "refs/heads/$n" >/dev/null; then
  git switch -q -c "$n"
elif git merge-base --is-ancestor "$n" main; then
  git branch -q -f "$n" main && git switch -q "$n"
elif git merge-base --is-ancestor main "$n"; then
  git switch -q "$n" && git branch -q -f main "$n"
fi
if [ "$(git symbolic-ref -q --short HEAD)" = "$n" ]; then
  git branch -q --set-upstream-to=origin/main "$n" 2>/dev/null
  echo "Cartella condivisa: resta sul ramo $n, che segue main (con il nome main l'app attacca la PR 633)." >&2
else
  echo "ATTENZIONE: la cartella condivisa resta su main: $n ha commit diversi." >&2
fi
exit 0
"""


def _git(cwd: Path, esegui, *argomenti: str) -> str:
    return esegui(["git", *argomenti], cwd=cwd, capture_output=True, text=True, timeout=60).stdout.strip()


def _ramo(cwd: Path, esegui) -> str:
    return _git(cwd, esegui, "rev-parse", "--abbrev-ref", "HEAD")


def installa(cwd: Path, applica: bool = True, esegui=subprocess.run) -> list[str]:
    """Scrive il gancio se manca o è vecchio; un gancio scritto da altri non si tocca."""
    percorso = _git(cwd, esegui, "rev-parse", "--git-path", PERCORSO_GANCIO)
    if not percorso:
        return []
    file = cwd / percorso
    attuale = file.read_text(encoding="utf-8") if file.exists() else ""
    if attuale == GANCIO and os.access(file, os.X_OK):
        return []
    if attuale and SEGNO not in attuale:
        return [f"Gancio della cartella condivisa NON installato: {file} esiste già ed è di altri."]
    if not applica:
        return ["Installerei il gancio che tiene la cartella condivisa fuori dal ramo main."]
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(GANCIO, encoding="utf-8")
    file.chmod(0o755)
    return ["Installato il gancio che tiene la cartella condivisa fuori dal ramo main."]


def _motivo(esito) -> str:
    righe = (esito.stdout + esito.stderr).strip().splitlines()
    errori = [r for r in righe if r.startswith(("fatal:", "error:"))]
    return (errori or righe or ["nessun messaggio"])[0 if errori else -1]


def _indietro(cwd: Path, esegui) -> int:
    """Quante pubblicazioni di origin/main mancano alla cartella."""
    return int(_git(cwd, esegui, "rev-list", "--count", "--first-parent", "HEAD..origin/main") or 0)


def _ordine_in_corso(cwd: Path, viva) -> str:
    """Nome dell'ordine della fila ancora al lavoro, o «». Un «avviato» rimasto appeso con la casa spenta non conta."""
    try:
        righe = (cartella_ordini(cwd / "runs") / "fila-stato.txt").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    chiusura = fila_appesi.riga_di_chiusura(righe.splitlines(), datetime.now())
    return chiusura.split(":", 1)[0] if chiusura and viva() else ""


def _pubblicazione_in_corso(cwd: Path, esegui) -> bool:
    """Vero se un land tiene il blocco: «sync-main» starebbe ad aspettarlo. Un blocco di un processo morto non conta."""
    comune = _git(cwd, esegui, "rev-parse", "--git-common-dir")
    try:
        os.kill(int((cwd / comune / "session-sync.lock" / "pid").read_text(encoding="utf-8")), 0)
    except (OSError, ValueError):
        return False
    return True


def _cede_il_posto(cwd: Path, esegui) -> Path | None:
    """G95: toglie il gancio scritto da `installa` se quello salvato in git sta per arrivare; dice quale file ha tolto.

    Git non passa sopra a un file non salvato nemmeno quando è uguale: senza questo passo la cartella condivisa
    resterebbe ferma alla pubblicazione di prima. Si toglie solo un gancio identico al nostro, mai quello di altri.
    Si guarda sempre il posto nel progetto: con il lucchetto acceso da fuori (G57b) git usa un'altra cartella, ma una
    copia rimasta lì da prima fermerebbe lo stesso l'aggiornamento.
    """
    file = cwd / SALVATO
    if _git(cwd, esegui, "ls-files", "--", SALVATO) or not _git(cwd, esegui, "ls-tree", "origin/main", "--", SALVATO):
        return None  # è già salvato in git, oppure non sta arrivando
    if not file.is_file() or file.read_bytes() != GANCIO.encode("utf-8"):
        return None
    file.unlink()
    return file


def _solo_con_il_si(cwd: Path, esegui, pubblica: bytes):
    """O53: porta la cartella proprio alla versione controllata, non a quella che potrebbe arrivare un attimo dopo."""
    def lancia(*parole: str):
        comando, ambiente = workspace.git_sicuro(*parole)
        return esegui(comando, cwd=cwd, capture_output=True, text=True, timeout=300, env=ambiente)

    git = si_per_main.git_di(lancia)
    arrivo = ""
    try:
        git("fetch", "--quiet", "origin", "+refs/heads/main:refs/remotes/origin/main", "+refs/heads/sviluppo:refs/remotes/origin/sviluppo")
        arrivo = git("rev-parse", "--verify", "origin/main").strip()
        si_per_main.controlla_arrivo(git, git("rev-parse", "--verify", "HEAD").strip(), arrivo, pubblica)
    except si_per_main.NonVale as errore:
        if arrivo and not isinstance(errore, si_per_main.NonLeggo):
            notifica_esito.manda_una_volta(f"senza-si-{arrivo}", "Serve te: main senza il tuo sì",
                                           f"In main c'è una versione che il Mac non usa ({arrivo[:8]}): {errore}. Tengo quella di prima.\n"
                                           "Tu: guarda su GitHub chi l'ha messa", sistema.cartella_registri() / AVVISI)
        return subprocess.CompletedProcess([], 1, "", f"error: {errore}")
    if _ramo(cwd, esegui) == "main":
        lancia("switch", "--quiet", *([] if _git(cwd, esegui, "rev-parse", "--verify", "--quiet", f"refs/heads/{NEUTRO}") else ["-c"]), NEUTRO)
    return lancia("merge", "--ff-only", "--quiet", arrivo)


def _sincronizza(cwd: Path, esegui):
    try:
        pubblica = si_per_main.chiave()
    except si_per_main.NonLeggo as errore:
        return subprocess.CompletedProcess([], 1, "", f"error: {errore}")
    tolto = _cede_il_posto(cwd, esegui)
    try:
        if pubblica is not None:
            return _solo_con_il_si(cwd, esegui, pubblica)
        # RAMO_BASE=main: con l'interruttore su sviluppo «sync-main» da solo non farebbe niente
        return esegui(["bash", "tools/session_sync.sh", "sync-main"], cwd=cwd, capture_output=True, text=True,
                      env={**os.environ, "RAMO_BASE": "main"}, timeout=300)
    finally:
        if tolto and not tolto.exists():  # l'aggiornamento non è arrivato: il gancio torna subito al suo posto
            installa(cwd, esegui=esegui)


def _aggiorna(cwd: Path, applica: bool, esegui, viva) -> list[str]:
    """Porta la cartella all'ultima pubblicazione, solo se è pulita e nessuno ci sta lavorando."""
    if applica:  # la prova senza applicare non va in rete: guarda quello che ha già
        preso = esegui(["git", "fetch", "--quiet", "origin", "main"], cwd=cwd, capture_output=True, text=True,
                       timeout=120)
        if preso.returncode:
            return [f"Lascio la cartella condivisa com'è: non riesco a leggere le novità da GitHub ({_motivo(preso)})."
                    " Riprovo al prossimo giro."]
    quante = _indietro(cwd, esegui)
    if not quante:
        return []
    indietro = f"Lascio la cartella condivisa indietro di {quante} pubblicazion{'e' if quante == 1 else 'i'}"
    if _git(cwd, esegui, "status", "--porcelain", "--untracked-files=no"):
        return [f"{indietro}: ha modifiche non salvate, si aggiorna quando non ci sono più."]
    ordine = _ordine_in_corso(cwd, viva)
    if ordine:
        return [f"{indietro}: si aggiorna quando finisce {ordine}."]
    if _pubblicazione_in_corso(cwd, esegui):
        return [f"{indietro}: si aggiorna quando finisce la pubblicazione in corso."]
    if not applica:
        return [f"Aggiornerei la cartella condivisa: è indietro di {quante}."]
    esito = _sincronizza(cwd, esegui)
    if _indietro(cwd, esegui):
        return [f"{indietro}: l'aggiornamento non è riuscito ({_motivo(esito)})."]
    return ["Cartella condivisa aggiornata all'ultima pubblicazione in main."]


def passo(cwd: Path, applica: bool = False, esegui=subprocess.run, viva=fila_appesi.casa_viva) -> list[str]:
    """Il riallineamento lo fa «session_sync.sh sync-main»: non tocca niente se la cartella ha modifiche non committate."""
    righe = installa(cwd, applica, esegui)
    ramo = _ramo(cwd, esegui)
    if ramo == NEUTRO:
        try:
            return righe + _aggiorna(cwd, applica, esegui, viva)
        except (OSError, subprocess.SubprocessError, ValueError) as errore:
            return righe + [f"Aggiornamento della cartella condivisa non riuscito: {errore}"]
    if ramo != "main":
        return righe
    if not applica:
        return righe + ["Rimetterei la cartella condivisa sul ramo cartella-condivisa: ora è su main."]
    esito = _sincronizza(cwd, esegui)
    if _ramo(cwd, esegui) != "main":
        return righe + ["Cartella condivisa rimessa sul ramo cartella-condivisa: qualcuno l'aveva riportata su main."]
    motivo = (esito.stdout + esito.stderr).strip().splitlines()
    return righe + [f"Cartella condivisa ancora su main: {motivo[-1] if motivo else 'nessun messaggio'}"]
