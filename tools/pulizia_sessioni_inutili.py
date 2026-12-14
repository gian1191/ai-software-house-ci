"""Pulizia delle sessioni inutili: ne deve restare UNA per ordine. Di base mostra soltanto; con --esegui le mette nel cestino.

Una sessione è inutile se non è approvata, non è in corso, non ha una PR aperta e:
- (doppione) lo stesso ordine ha una sessione più nuova o approvata;
- (vuota) non ha né cartella di lavoro né ramo: non c'è lavoro da perdere;
- (già in main) il suo ramo non porta niente che main non abbia già (anche se unito con squash).

Regole sicure: il ramo con lavoro NON in main non si cancella mai (si toglie solo la cartella, se pulita);
una cartella con modifiche non salvate non si tocca; la cartella della sessione va nel cestino (mai cancellata)
e nel suo elenco resta scritto a che commit puntava il ramo.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import time
from pathlib import Path

from tools import pulizia_automatica, sessione_unica_togli, sessioni_scartate, sessioni_superate
from tools.pulizia_rami_remoti import non_si_toglie
from tools.ramo_base import ramo_base, riferimento
from tools.rami_protetti import comando_cancella
from tools.percorsi_ordini import cartella_ordini
from tools.sessione_unica import stato_di

PREFISSO = sessioni_superate.PREFISSO
ORE_MINIME = 3.0      # sotto queste ore dall'ultima attività la sessione potrebbe essere ancora viva
GIORNI_VECCHIA = 7.0  # oltre, se resta, lo scrivo (non la tolgo: ha lavoro solo suo)


def _git(esegui, cwd: Path, *args: str):
    return esegui(["git", *args], cwd=str(cwd), capture_output=True, text=True)


def _testo_ordine(info: dict) -> dict:
    """Copia del sommario con il testo dell'ordine senza l'intestazione «SPIEGAZIONE SEMPLICE (...):».

    Serve a riconoscere lo stesso ordine anche se la casa ha cambiato solo l'intestazione.
    """
    testo = str(info.get("task") or "")
    testa, due_punti, resto = testo.partition(":")
    if due_punti and len(testa) <= 60 and resto.strip():
        testo = resto
    return dict(info, task=testo)


def doppioni(sommari: list[dict], escluse: set[str]) -> list[dict]:
    """{"session", "motivo"} delle sessioni dello stesso ordine che non sono quella da tenere."""
    candidate = [_testo_ordine(s) for s in sommari]
    return [v for v in sessione_unica_togli.da_togliere(candidate) if v["session"] not in escluse]


def _vivo(pid) -> bool:
    try:
        os.kill(int(pid), 0)
    except (TypeError, ValueError, ProcessLookupError, OverflowError):
        return False
    except PermissionError:
        return True
    return True


def _punta_a(esegui, cwd: Path, ramo: str) -> tuple[str, str]:
    """(riferimento, sha) del ramo: prima quello locale, poi quello su origin. ('', '') se non esiste."""
    for rif in (f"refs/heads/{ramo}", f"refs/remotes/origin/{ramo}"):
        esito = _git(esegui, cwd, "rev-parse", "--verify", "-q", rif)
        if esito.returncode == 0 and esito.stdout.strip():
            return rif, esito.stdout.strip()
    return "", ""


def _ramo_gia_in_main(esegui, cwd: Path, rif: str) -> bool:
    """Vero se unire il ramo in main non cambierebbe niente (cherry, poi albero: vale anche per squash). Nel dubbio no."""
    cherry = _git(esegui, cwd, "cherry", riferimento(), rif)
    if cherry.returncode != 0:
        return False
    if not any(r.startswith("+") for r in cherry.stdout.splitlines()):
        return True
    unione = _git(esegui, cwd, "merge-tree", "--write-tree", riferimento(), rif)
    if unione.returncode != 0 or not unione.stdout.strip():
        return False
    albero = _git(esegui, cwd, "rev-parse", riferimento() + "^{tree}").stdout.strip()
    return bool(albero) and unione.stdout.splitlines()[0].strip() == albero


def fatti_sessione(cwd: Path, nome: str, esegui=subprocess.run) -> dict:
    """Cosa c'è davvero: ramo (rif, sha), cartella di lavoro, se il ramo è già in main."""
    ramo = PREFISSO + nome
    rif, sha = _punta_a(esegui, cwd, ramo)
    lavoro = cwd / "runs" / nome / "worktree"
    return {"ramo": ramo, "rif": rif, "sha": sha, "cartella": lavoro.is_dir(),
            "in_main": bool(rif) and _ramo_gia_in_main(esegui, cwd, rif)}


def _pr_aperte(cwd: Path, esegui) -> set[str] | None:
    """Rami con PR aperta. None se gh non risponde: senza saperlo non si toglie niente."""
    esito = esegui(["gh", "pr", "list", "--state", "open", "--limit", "500", "--json", "headRefName"],
                   cwd=str(cwd), capture_output=True, text=True)
    if esito.returncode != 0:
        return None
    try:
        return {p["headRefName"] for p in json.loads(esito.stdout or "[]")}
    except (ValueError, KeyError, TypeError):
        return None


def da_togliere(sommari: list[dict], fatti, pr_aperte: set[str], runs_dir: Path | None = None,
                adesso: float | None = None, vivo=_vivo, sostituite=()) -> tuple[list[dict], list[dict]]:
    """Ritorna (da_togliere, vecchie_che_restano). Ogni voce: {"session", "motivo"}.

    `fatti(nome)` dà ramo/cartella/in_main. Mai: sessioni approvate, in corso (anche nel file di stato),
    con processo vivo, con PR aperta, attive da meno di ORE_MINIME ore.
    """
    adesso = time.time() if adesso is None else adesso
    superate = {v["session"] for v in sessioni_superate.superate(sommari, lambda _n: False, sostituite, runs_dir)}
    intoccabili = set()
    for info in sommari:
        nome = info["session"]
        recente = (adesso - (info.get("last") or 0)) / 3600 < ORE_MINIME
        if (stato_di(info) != "non approvata" or recente or sessioni_superate.da_tenere(runs_dir, nome)
                or (info.get("pid") and vivo(info["pid"])) or PREFISSO + nome in pr_aperte):
            intoccabili.add(nome)
    voci: dict[str, dict] = {}
    for v in doppioni(sommari, superate):
        if v["session"] not in intoccabili:
            voci[v["session"]] = {"session": v["session"], "motivo": f"doppione ({v['motivo']})"}
    vecchie: list[dict] = []
    for info in sommari:
        nome = info["session"]
        if nome in intoccabili or nome in voci or nome in superate:
            continue
        f = fatti(nome)
        if not f["rif"] and not f["cartella"]:
            voci[nome] = {"session": nome, "motivo": "non approvata, senza cartella né ramo: non c'è lavoro da perdere"}
        elif f["rif"] and f["in_main"]:
            voci[nome] = {"session": nome, "motivo": "non approvata, il suo ramo non ha niente che main non abbia già"}
        elif (adesso - (info.get("last") or 0)) / 86400 >= GIORNI_VECCHIA:
            vecchie.append({"session": nome, "motivo": f"vecchia di più di {int(GIORNI_VECCHIA)} giorni con lavoro solo suo: la decide la pulizia di archivio"})
    return list(voci.values()), vecchie


def _cartella_non_sua(esegui, lavoro: Path, ramo: str) -> bool:
    """Vero se la cartella non è più un repository git, oppure è sul ramo di un'altra sessione."""
    testa = _git(esegui, lavoro, "rev-parse", "--abbrev-ref", "HEAD")
    if testa.returncode != 0:
        return True
    attuale = testa.stdout.strip()
    return bool(attuale) and attuale != ramo


def _togli(voce: dict, cwd: Path, fatti, esegui) -> str | None:
    """Toglie cartella di lavoro (solo se pulita) e ramo (solo se non porta lavoro suo). None se non si può."""
    nome = voce["session"]
    f = fatti(nome)
    lavoro = cwd / "runs" / nome / "worktree"
    if f["cartella"]:
        if _cartella_non_sua(esegui, lavoro, f["ramo"]):
            # rotta o sul ramo di un'altra sessione: le «modifiche» non sono lavoro di questa; il suo lavoro è nel ramo
            _git(esegui, cwd, "worktree", "prune")
        else:
            stato = _git(esegui, lavoro, "status", "--porcelain")
            if stato.returncode != 0 or stato.stdout.strip():
                return None  # modifiche non salvate: non si tocca
            if _git(esegui, cwd, "worktree", "remove", str(lavoro)).returncode != 0:
                return None
    nota = ""
    if f["rif"]:
        nota = f" [ramo {f['ramo']} a {f['sha']}]"
        rifiuto = non_si_toglie(f["ramo"]) if f["in_main"] else None
        if rifiuto:  # K60: col nome insolito si cancellerebbe un altro ramo; i protetti non si toccano mai
            nota += f" ({rifiuto})"
        elif f["in_main"]:
            _git(esegui, cwd, "branch", "-D", f["ramo"])
            esegui(comando_cancella(f["ramo"]), cwd=str(cwd), capture_output=True, text=True)
    return nota


def passo(cwd: Path, oggi: str, applica: bool = False, sommari=None, fatti=None, pr_aperte=None,
          esegui=subprocess.run, registra=None, adesso: float | None = None) -> list[str]:
    """Righe «Toglierei/Tolgo la sessione X: motivo.» e «Tengo la sessione X: motivo.»; il registro solo con applica."""
    runs_dir = cwd / "runs"
    if sommari is None:
        from tools.visual_office import Office
        ufficio = Office(runs_dir)
        ufficio.scan()
        sommari = ufficio.summaries()
    if pr_aperte is None:
        pr_aperte = _pr_aperte(cwd, esegui)
        if pr_aperte is None:
            return ["Non riesco a leggere le PR con gh: non tocco nessuna sessione."]
    if fatti is None:
        _git(esegui, cwd, "fetch", "-q", "origin", ramo_base())

        def fatti(nome: str) -> dict:
            return fatti_sessione(cwd, nome, esegui)
    sostituite = sessioni_scartate.elenco(cartella_ordini(runs_dir) / "sessioni-sostituite.txt")
    voci, vecchie = da_togliere(sommari, fatti, pr_aperte, runs_dir, adesso, sostituite=sostituite)
    righe: list[str] = []
    if not applica:
        righe = [f"Toglierei la sessione {v['session']}: {v['motivo']}." for v in voci]
    else:
        pronte: list[dict] = []
        for v in voci:
            nota = _togli(v, cwd, fatti, esegui)
            if nota is None:
                righe.append(f"Non ho potuto togliere la sessione {v['session']}: {v['motivo']} (cartella con modifiche o git non risponde).")
            else:
                pronte.append({"session": v["session"], "motivo": v["motivo"] + nota})
        spostate = sessione_unica_togli.sposta_nel_cestino(runs_dir, pronte, oggi)
        motivi = {v["session"]: v["motivo"] for v in voci}
        righe += [f"Tolgo la sessione {n}: {motivi[n]}." for n in spostate]
    righe += [f"Tengo la sessione {v['session']}: {v['motivo']}." for v in vecchie]
    if applica and righe:
        (registra or (lambda r: pulizia_automatica.registra(cwd, r)))(righe)
    return righe


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sessioni inutili nel cestino: ne resta una per ordine")
    parser.add_argument("--esegui", action="store_true", help="Le sposta davvero nel cestino")
    parser.add_argument("--cwd", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    righe = passo(args.cwd.resolve(), time.strftime("%Y%m%d"), applica=args.esegui)
    print("\n".join(righe) if righe else "Niente da togliere.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
