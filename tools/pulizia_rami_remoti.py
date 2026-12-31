"""Rami su GitHub: li salva come etichetta (tag archivio/...) e poi li toglie. Di base mostra soltanto.

Il tag viene spinto e controllato su GitHub prima di cancellare. Se git o gh non rispondono non si tocca niente.
Il lavoro si recupera con: git fetch origin tag archivio/<nome>.
"""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from tools import pulizia_automatica, rami_protetti, sessioni_del_piano
from tools import pulizia_rami_inutili as inutili
from tools import pulizia_rami_locali as locali
from tools import pulizia_rami_remoti_regole as regole


def _git(esegui, cwd: Path, *args: str):
    return esegui(["git", *args], cwd=str(cwd), capture_output=True, text=True, timeout=120)


def _sul_remoto(esegui, cwd: Path, rif: str) -> str | None:
    """Il commit del riferimento su origin, "" se non c'è, None se git non risponde."""
    esito = _git(esegui, cwd, "ls-remote", "origin", rif)
    if esito.returncode != 0:
        return None
    for riga in esito.stdout.splitlines():
        sha, _tab, trovato = riga.partition("\t")
        if trovato.strip() == rif:
            return sha.strip()
    return ""


def rami_remoti(cwd: Path, esegui) -> dict[str, str] | None:
    """Nome del ramo su origin -> commit. None se git non risponde."""
    esito = _git(esegui, cwd, "ls-remote", "--heads", "origin")
    if esito.returncode != 0:
        return None
    coppie = (riga.partition("\t") for riga in esito.stdout.splitlines())
    return {rif.removeprefix("refs/heads/"): sha for sha, _tab, rif in coppie}


def rami_di_pr_aperte(cwd: Path, esegui) -> set[str] | None:
    """Origine e destinazione di ogni PR aperta. None se gh non risponde."""
    esito = esegui(["gh", "pr", "list", "--state", "open", "--limit", "200", "--json", "headRefName,baseRefName"],
                   cwd=str(cwd), capture_output=True, text=True, timeout=120)
    if esito.returncode != 0:
        return None
    try:
        return {p[chiave] for p in json.loads(esito.stdout or "[]") for chiave in ("headRefName", "baseRefName")}
    except (ValueError, KeyError, TypeError):
        return None


def _salva_tag(esegui, cwd: Path, ramo: str, sha: str) -> str:
    """Il nome del tag che su origin punta a sha; "" se non si riesce. Un tag esistente non si sovrascrive."""
    for tag in (regole.nome_tag(ramo), f"{regole.nome_tag(ramo)}-{sha[:8]}"):
        rif = f"refs/tags/{tag}"
        presente = _sul_remoto(esegui, cwd, rif)
        if presente == "":
            _git(esegui, cwd, "push", "-q", "origin", f"{sha}:{rif}")
            presente = _sul_remoto(esegui, cwd, rif)
        if presente == sha:
            return tag
        if not presente:
            return ""
    return ""


def non_si_toglie(ramo: str) -> str | None:
    """K60: la frase se il ramo non va toccato (protetto, o nome scritto in modo insolito); None se si può togliere.

    Copia, ricontrollo e cancellazione devono parlare dello stesso ramo: con «heads/ai/x» si cancellerebbe «ai/x»."""
    if rami_protetti.protetto(ramo):
        return f"Non tolgo il ramo {ramo} su GitHub: è protetto."
    if rami_protetti.nome_semplice(ramo) != ramo:
        return f"Non tolgo il ramo {ramo} su GitHub: nome non riconosciuto."
    return None


def togli(esegui, cwd: Path, ramo: str, sha: str, motivo: str) -> str:
    """Copia come tag, ricontrolla che il ramo sia fermo allo stesso commit, poi lo cancella."""
    rifiuto = non_si_toglie(ramo)
    if rifiuto:
        return rifiuto
    _git(esegui, cwd, "fetch", "-q", "origin", f"refs/heads/{ramo}")
    tag = _salva_tag(esegui, cwd, ramo, sha)
    if not tag:
        return f"Non tolgo il ramo {ramo} su GitHub: non riesco a salvare il tag."
    if _sul_remoto(esegui, cwd, f"refs/heads/{ramo}") != sha:
        return f"Non tolgo il ramo {ramo} su GitHub: è cambiato nel frattempo."
    # nome completo (lo dà comando_cancella): il tag appena creato si chiama come il ramo archivio/... e il corto sarebbe ambiguo
    comando = rami_protetti.comando_cancella(ramo)
    if esegui(comando, cwd=str(cwd), capture_output=True, text=True, timeout=120).returncode != 0:
        return f"Non ho potuto togliere il ramo {ramo} su GitHub (copia nel tag {tag})."
    return f"Tolto il ramo {ramo} su GitHub: {motivo}. Copia nel tag {tag}."


def _ore_dal_commit(esegui, cwd: Path, ramo: str, sha: str, adesso: float) -> float:
    """Ore dall'ultimo commit del ramo; 0 se non si riesce a leggerlo (così resta)."""
    _git(esegui, cwd, "fetch", "-q", "origin", f"refs/heads/{ramo}")
    esito = _git(esegui, cwd, "log", "-1", "--format=%ct", sha)
    testo = esito.stdout.strip()
    return (adesso - int(testo)) / 3600.0 if esito.returncode == 0 and testo.isdigit() else 0.0


def passo(cwd: Path, esegui=subprocess.run, applica: bool = False, adesso: float | None = None) -> list[str]:
    """Righe «Toglierei il ramo» o «Tolto il ramo». Con applica=False non scrive niente su GitHub."""
    rami = rami_remoti(cwd, esegui)
    aperte = rami_di_pr_aperte(cwd, esegui)
    pr = inutili.leggi_pr(cwd, esegui)
    if rami is None or aperte is None or pr is None:
        return ["rami su GitHub: git o gh non rispondono, non tolgo niente"]
    fila = inutili.ordini_in_fila(inutili._cartella_runs(cwd, esegui))
    ora = time.time() if adesso is None else adesso
    concluse = sessioni_del_piano.finite(cwd, esegui)
    righe = []
    for ramo, sha in sorted(rami.items()):
        if not regole.candidato(ramo, aperte) or sessioni_del_piano.aperta(ramo, concluse):
            continue
        copia = ramo.startswith(regole.ARCHIVIO)
        ore = 0.0 if copia else _ore_dal_commit(esegui, cwd, ramo, sha, ora)
        motivo = regole.motivo_per_togliere(ramo, ore, pr, fila)
        if not motivo or (not copia and locali._sessione_viva(ramo, esegui)):
            continue
        if applica:
            righe.append(togli(esegui, cwd, ramo, sha, motivo))
        else:
            righe.append(f"Toglierei il ramo {ramo} su GitHub: {motivo} (copia nel tag {regole.nome_tag(ramo)}).")
    return righe


def fase(cwd: Path, oggi: str, applica: bool, esegui) -> list[str]:
    """La fase della pulizia tutta: con applica agisce e scrive nel registro."""
    righe = passo(cwd, esegui, applica=applica)
    if applica:
        pulizia_automatica.registra(cwd, righe)
    return righe


if __name__ == "__main__":
    for riga in passo(Path.cwd()):
        print(riga)
