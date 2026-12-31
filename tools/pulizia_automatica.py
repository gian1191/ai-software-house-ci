#!/usr/bin/env python3
"""Modulo per la pulizia automatica di rami e PR già uniti in main."""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Optional, List, Dict, Any, Tuple
from tools import log_tetto, ramo_base, rami_protetti, sessioni_del_piano
from tools.ramo_base import riferimento


# launchd parte con un PATH minimo: senza questo `gh` (Homebrew) non si trova.
_PATH_EXTRA = "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"


def _env() -> Dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = _PATH_EXTRA + os.pathsep + env.get("PATH", "")
    return env


def _run(cmd: List[str], cwd: Path, check: bool = False) -> subprocess.CompletedProcess:
    """Esegue un comando. Se il programma manca non solleva: ritorna un esito con errore.

    PermissionError: il programma manca e nel PATH c'è una cartella che non si può leggere (così nel recinto)."""
    try:
        return subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, check=check, env=_env())
    except (FileNotFoundError, PermissionError):
        return subprocess.CompletedProcess(cmd, 127, "", f"programma non trovato: {cmd[0]}")


def file_registro(cwd: Path) -> Path:
    """File con quello che la pulizia ha fatto (o non ha potuto fare). Sta in runs/ (non versionato)."""
    radice = Path(_run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd).stdout.strip() or ".git").parent
    cartella = radice / "runs"
    cartella.mkdir(exist_ok=True)
    return cartella / "pulizia-automatica.log"


def registra(cwd: Path, righe: List[str]) -> None:
    """Aggiunge le righe al registro con data e ora (tetto 2 MB). Non fa mai fallire la pulizia.

    Una riga «Tengo la sessione X: …» o «Lascio …» già scritta di recente non si ripete: si scrive solo quando cambia qualcosa.
    """
    if not righe:
        return
    try:
        percorso = file_registro(cwd)
        recenti = {r.partition(" ")[2].partition(" ")[2] for r in log_tetto.coda(percorso).splitlines()}
        nuove = [r for r in righe if not (r.startswith(("Tengo la sessione ", "Lascio ")) and r in recenti)]
        if not nuove:
            return
        marca = time.strftime("%Y-%m-%d %H:%M:%S")
        log_tetto.aggiungi(percorso, "".join(f"{marca} {r}\n" for r in nuove))
    except OSError:
        pass


def decidi(ramo: str, senza_lavoro_nuovo: bool, eta_ore: float, sessione_viva: bool, pr_aperta: bool) -> Optional[Tuple[str, str]]:
    """
    Decide se un ramo va pulito.

    Ritorna None se:
    - il ramo è main/master/HEAD
    - ha lavoro non ancora in main (senza_lavoro_nuovo=False)
    - una sessione della casa è ancora viva
    - l'ultimo commit ha meno di 2 ore

    Altrimenti ritorna:
    - ('chiudi_pr', 'il lavoro è già in <ramo base>') se c'è una PR aperta
    - ('cancella', 'il lavoro è già in <ramo base>') se non c'è PR
    """
    # Rami protetti
    if ramo in ramo_base.PROTETTI:
        return None

    # Lavoro non ancora in main
    if not senza_lavoro_nuovo:
        return None

    # Sessione viva
    if sessione_viva:
        return None

    # Commit troppo recente (< 2 ore)
    if eta_ore < 2:
        return None

    # Tutto ok: decidiamo l'azione
    motivo = f"il lavoro è già in {ramo_base.ramo_base()}"  # oggi è sviluppo: dire «main» prima della promozione è falso
    return ("chiudi_pr" if pr_aperta else "cancella", motivo)


def _get_remote_branches(cwd: Path) -> List[str]:
    """Ottiene la lista dei rami remoti (origin/*)."""
    result = _run(["git", "branch", "-r", "--format=%(refname:short)"], cwd)
    if result.returncode != 0:
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _coperto_da_main(cwd: Path, branch_name: str) -> bool:
    """Vero se unire il ramo in main non cambierebbe nulla (vale anche per unioni con squash)."""
    unione = _run(["git", "merge-tree", "--write-tree", riferimento(), f"origin/{branch_name}"], cwd)
    if unione.returncode != 0 or not unione.stdout.strip():
        return False  # conflitto o errore: meglio non toccare
    albero_main = _run(["git", "rev-parse", f"{riferimento()}^{{tree}}"], cwd).stdout.strip()
    return bool(albero_main) and unione.stdout.splitlines()[0].strip() == albero_main


def _has_new_work(cwd: Path, branch: str) -> bool:
    """Verifica se il ramo ha lavoro non ancora in origin/main (git cherry, poi confronto sull'albero)."""
    # rimuovi 'origin/' se presente
    branch_name = branch.replace("origin/", "", 1)
    result = _run(["git", "cherry", riferimento(), f"origin/{branch_name}"], cwd)
    if result.returncode != 0:
        return True  # in caso di errore, assumiamo che ci sia lavoro nuovo
    # Nessuna riga che inizia con '+' = niente lavoro nuovo
    for line in result.stdout.splitlines():
        if line.startswith("+"):
            return not _coperto_da_main(cwd, branch_name)
    return False


def _get_last_commit_age_hours(cwd: Path, branch: str) -> float:
    """Ottiene l'età in ore dell'ultimo commit del ramo."""
    branch_name = branch.replace("origin/", "", 1)
    result = _run(["git", "log", "-1", "--format=%ct", f"origin/{branch_name}"], cwd)
    if result.returncode != 0 or not result.stdout.strip():
        return 0.0
    try:
        timestamp = int(result.stdout.strip())
        return (time.time() - timestamp) / 3600.0
    except ValueError:
        return 0.0


def _is_session_alive(cwd: Path, branch: str) -> bool:
    """Verifica se esiste un processo che nomina la sessione (ultimo pezzo dopo '/')."""
    from tools import sessione_attiva
    branch_name = branch.replace("origin/", "", 1)
    session_name = branch_name.split("/")[-1]
    if not session_name:
        return False
    try:
        result = _run(["ps", "aux"], cwd)
        if result.returncode != 0:
            return sessione_attiva.eventi_recenti(session_name)
        return session_name in result.stdout or sessione_attiva.eventi_recenti(session_name)
    except Exception:
        return False


def _get_open_prs(cwd: Path) -> Optional[Dict[str, int]]:
    """Ottiene le PR aperte: mappa headRefName -> number. Se gh fallisce scrive perché e ritorna None."""
    result = _run(["gh", "pr", "list", "--state", "open", "--limit", "500", "--json", "number,headRefName"], cwd)
    if result.returncode != 0:
        registra(cwd, [f"Non riesco a leggere le PR con gh ({result.stderr.strip() or 'errore senza testo'}): non tocco niente."])
        return None
    try:
        prs = json.loads(result.stdout)
        return {pr["headRefName"]: pr["number"] for pr in prs}
    except (ValueError, KeyError, TypeError) as e:
        registra(cwd, [f"Risposta di gh illeggibile ({e}): non tocco niente."])
        return None


def _get_local_worktrees(cwd: Path) -> List[Dict[str, str]]:
    """Ottiene la lista dei worktree locali dal output porcellana."""
    result = _run(["git", "worktree", "list", "--porcelain"], cwd)
    if result.returncode != 0:
        return []
    worktrees = []
    current: Dict[str, str] = {}
    for line in result.stdout.splitlines():
        if not line:
            if current:
                worktrees.append(current)
                current = {}
            continue
        if line.startswith("worktree "):
            current["path"] = line[9:]
        elif line.startswith("branch "):
            current["branch"] = line[7:]
        elif line.startswith("HEAD "):
            current["head"] = line[5:]
    if current:
        worktrees.append(current)
    return worktrees


def piano(cwd: Path) -> List[Dict[str, Any]]:
    """
    Analizza i rami remoti e restituisce una lista di dizionari con:
    {ramo, azione, motivo, pr}
    O29: il ramo di una sessione ancora aperta nel piano non si tocca, anche se è vuoto.
    Non modifica nulla.
    """
    # Fetch con prune
    _run(["git", "fetch", "--prune", "origin"], cwd)

    remote_branches = _get_remote_branches(cwd)
    open_prs = _get_open_prs(cwd)
    if open_prs is None:
        return []  # senza sapere quali PR sono aperte non si cancella nulla
    concluse = sessioni_del_piano.finite(cwd, lambda comando, **_altro: _run(comando, cwd))
    lavori = []

    for branch in remote_branches:
        # Salta HEAD e rami non origin/
        if branch == "origin/HEAD" or not branch.startswith("origin/"):
            continue

        branch_short = branch.replace("origin/", "", 1)

        # Salta main/master
        if branch_short in ramo_base.PROTETTI:
            continue

        senza_lavoro_nuovo = not _has_new_work(cwd, branch)
        eta_ore = _get_last_commit_age_hours(cwd, branch)
        sessione_viva = _is_session_alive(cwd, branch)
        pr_number = open_prs.get(branch_short)
        pr_aperta = pr_number is not None

        decisione = decidi(branch_short, senza_lavoro_nuovo, eta_ore, sessione_viva, pr_aperta)
        if decisione and not sessioni_del_piano.aperta(branch_short, concluse):
            azione, motivo = decisione
            lavori.append({
                "ramo": branch_short,
                "azione": azione,
                "motivo": motivo,
                "pr": pr_number
            })

    return lavori


def _commit_solo_locali(cwd: Path, ramo: str, sha_remoto: str) -> bool:
    """Vero se il ramo locale ha commit che non sono né nel ramo base né nel commit remoto (o se non si può sapere)."""
    esclusi = [riferimento()] + ([sha_remoto] if sha_remoto else [])
    conta = _run(["git", "rev-list", "--count", f"refs/heads/{ramo}", "--not", *esclusi], cwd)
    return conta.returncode != 0 or conta.stdout.strip() != "0"


def esegui(lavori: List[Dict[str, Any]], cwd: Path, scrivi=print) -> List[str]:
    """
    Esegue la pulizia per ogni lavoro.
    Scrive prima cosa toglie, poi chiude PR e cancella ramo remoto.
    Se un passo fallisce lo scrive e lascia com'è quel ramo.
    Poi pulisce worktree e ramo locale se puliti e diversi da cwd.
    Ritorna le righe scritte.
    """
    righe = []
    worktrees = _get_local_worktrees(cwd)
    cwd_resolved = cwd.resolve()

    for lavoro in lavori:
        ramo = lavoro["ramo"]
        azione = lavoro["azione"]
        motivo = lavoro["motivo"]
        pr_number = lavoro.get("pr")
        if rami_protetti.protetto(ramo):  # mai chiudere la PR né cancellare: sviluppo/main restano
            righe.append(f"Ramo {ramo} protetto: lo lascio com'è.")
            continue

        # Messaggio iniziale
        if pr_number:
            msg = f"Tolgo la PR #{pr_number} e il ramo {ramo}: {motivo}."
        else:
            msg = f"Tolgo il ramo {ramo}: {motivo}."
        scrivi(msg)
        righe.append(msg)

        successo = True

        # Chiudi PR se presente
        if pr_number:
            result = _run(["gh", "pr", "close", str(pr_number), "--comment", f"Chiusa automaticamente: {motivo}"], cwd)
            if result.returncode != 0:
                err_msg = f"  Fallita chiusura PR #{pr_number}: {result.stderr.strip()}"
                scrivi(err_msg)
                righe.append(err_msg)
                successo = False
            else:
                righe.append(f"  PR #{pr_number} chiusa.")

        # Il commit del ramo su GitHub, preso prima di cancellarlo: serve a riconoscere i commit solo locali
        sha_remoto = _run(["git", "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{ramo}"], cwd).stdout.strip()

        # Cancella ramo remoto
        if successo:
            result = _run(rami_protetti.comando_cancella(ramo), cwd)
            if result.returncode != 0:
                err_msg = f"  Fallita cancellazione ramo remoto {ramo}: {result.stderr.strip()}"
                scrivi(err_msg)
                righe.append(err_msg)
                successo = False
            else:
                righe.append(f"  Ramo remoto {ramo} cancellato.")

        # Pulizia locale: worktree e ramo locale
        if successo:
            for wt in worktrees:
                wt_path = wt.get("path", "")
                wt_branch = wt.get("branch", "")
                if wt_branch == f"refs/heads/{ramo}" and wt_path:
                    wt_path_resolved = Path(wt_path).resolve()
                    # Solo se diversa da cwd e "pulita" (nessun cambiamento)
                    if wt_path_resolved != cwd_resolved:
                        # Verifica se pulita
                        status_result = _run(["git", "status", "--porcelain"], Path(wt_path))
                        if status_result.returncode == 0 and not status_result.stdout.strip():
                            if _commit_solo_locali(cwd, ramo, sha_remoto):
                                msg_tieni = f"Lascio la cartella {wt_path}: ha commit non spinti (ramo {ramo})"
                                scrivi(msg_tieni)
                                righe.append(msg_tieni)
                                continue
                            # Rimuovi worktree
                            rm_result = _run(["git", "worktree", "remove", wt_path], cwd)
                            if rm_result.returncode == 0:
                                msg_wt = f"  Rimosso worktree locale {wt_path}"
                                scrivi(msg_wt)
                                righe.append(msg_wt)
                                # Cancella ramo locale
                                br_result = _run(["git", "branch", "-d", ramo], cwd)
                                if br_result.returncode == 0:
                                    msg_br = f"  Cancellato ramo locale {ramo}"
                                    scrivi(msg_br)
                                    righe.append(msg_br)
                                else:
                                    err_br = f"  Fallita cancellazione ramo locale {ramo}: {br_result.stderr.strip()}"
                                    scrivi(err_br)
                                    righe.append(err_br)
                            else:
                                err_wt = f"  Fallita rimozione worktree {wt_path}: {rm_result.stderr.strip()}"
                                scrivi(err_wt)
                                righe.append(err_wt)

    registra(cwd, righe)
    return righe


def main():
    parser = argparse.ArgumentParser(description="Pulizia automatica rami e PR già uniti in main")
    parser.add_argument("--esegui", action="store_true", help="Esegue la pulizia davvero")
    parser.add_argument("--cwd", type=Path, default=Path.cwd(), help="Directory di lavoro (default: cwd)")
    args = parser.parse_args()

    cwd = args.cwd.resolve()

    if not (cwd / ".git").exists():
        print("Non è una repository git", file=sys.stderr)
        sys.exit(1)

    if args.esegui:
        from tools import sviluppo_rosso
        registra(cwd, sviluppo_rosso.passo(cwd, lambda comando: _run(comando, cwd)))
        from tools import promozione_giro
        for riga in promozione_giro.passo(cwd):
            print(riga)
            registra(cwd, [riga])
        from tools import pulizia_superate
        for riga in pulizia_superate.passo(cwd):
            print(riga)
            registra(cwd, [riga])
        from tools import pulizia_rami_locali
        for riga in pulizia_rami_locali.passo(cwd):
            print(riga)
            registra(cwd, [riga])
        from tools import pulizia_rami_inutili
        for riga in pulizia_rami_inutili.passo(cwd):
            print(riga)
            registra(cwd, [riga])
        from tools import pulizia_runs
        # esegui_runs scrive già nel registro
        pulizia_runs.esegui_runs(pulizia_runs.piano_runs(cwd), cwd)
        from tools import pulizia_fila
        for riga in pulizia_fila.passo(cwd, time.strftime("%Y%m%d"), applica=True):
            print(riga)
        from tools import pulizia_non_pronti
        for riga in pulizia_non_pronti.passo(cwd, time.strftime("%Y%m%d"), applica=True):
            print(riga)
        from tools import pulizia_sessioni_inutili, pulizia_sessioni_superate
        for riga in pulizia_sessioni_superate.passo(cwd / "runs", time.strftime("%Y%m%d"), applica=True):
            print(riga)
        for riga in pulizia_sessioni_inutili.passo(cwd, time.strftime("%Y%m%d"), applica=True):
            print(riga)
        from tools import copertura_non_peggiora
        registra(cwd, copertura_non_peggiora.passo(cwd, lambda comando: _run(comando, cwd)))
        from tools import pulizia_cestino
        for riga in pulizia_cestino.passo(cwd, time.strftime("%Y%m%d"), applica=True):
            print(riga)
    else:
        from tools import pulizia_rami_inutili, pulizia_rami_locali, pulizia_runs
        for riga in pulizia_rami_locali.passo(cwd, applica=False):
            print(riga)
        for riga in pulizia_rami_inutili.passo(cwd, applica=False):
            print(riga)
        for nome in pulizia_runs.piano_runs(cwd):
            print(f"Toglierei la cartella runs/{nome}.")
        from tools import pulizia_fila
        for riga in pulizia_fila.passo(cwd, time.strftime("%Y%m%d")):
            print(riga)
        from tools import pulizia_non_pronti
        for riga in pulizia_non_pronti.passo(cwd, time.strftime("%Y%m%d")):
            print(riga)
        from tools import pulizia_sessioni_inutili
        for riga in pulizia_sessioni_inutili.passo(cwd, time.strftime("%Y%m%d")):
            print(riga)
        from tools import pulizia_cestino
        for riga in pulizia_cestino.passo(cwd, time.strftime("%Y%m%d")):
            print(riga)
    lavori = piano(cwd)

    if not lavori:
        print("Niente da togliere.")
        return

    if args.esegui:
        esegui(lavori, cwd)
    else:
        for lavoro in lavori:
            ramo = lavoro["ramo"]
            azione = lavoro["azione"]
            motivo = lavoro["motivo"]
            pr = lavoro.get("pr")
            if pr:
                print(f"Toglierei la PR #{pr} e il ramo {ramo}: {motivo}.")
            else:
                print(f"Toglierei il ramo {ramo}: {motivo}.")


if __name__ == "__main__":
    main()
