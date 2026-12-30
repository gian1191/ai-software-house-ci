"""Pulizia dei rami locali inutili che le altre pulizie lasciano stare.

Due casi, per rami `ai/*` e `ai-house/*`:
  a) la casa ha già unito il lavoro con il commit «Unione PR N (ramo)» in origin/main
     (poi main è cambiato e la prova «unirlo non cambia niente» dà conflitto);
  b) la PR del ramo è chiusa senza unione da almeno 24 ore (superata o rifiutata),
     senza PR aperte, senza processo vivo e senza ordini in fila che citano il ramo;
     solo se la PR ha visto tutto il lavoro del ramo (la punta del ramo è il suo commit, o uno di prima).

Prima di ogni cancellazione il ramo si salva nel tag `archivio/<ramo>`: senza copia non si cancella.

Mai toccati: lavoro recente (ultimo commit < 24 ore), PR aperta o unita, processo vivo,
cartella in uso o non pulita, rami senza PR con lavoro non in main.
Ogni ramo lasciato è scritto con il suo motivo (una riga per motivo, per non riempire il registro).
"""
from __future__ import annotations

import calendar
import json
import re
import subprocess
import time
from pathlib import Path

from tools import pulizia_rami_locali as locali
from tools.ramo_base import riferimento
from tools import ramo_superato
from tools.pulizia_rami_pr_chiusa import decidi_pr_chiusa

PREFISSI = locali.PREFISSI
ORE_MINIME = 24.0
_UNIONE = re.compile(r"^Unione PR (\d+) \((.+)\)$")


def _git(args, cartella: Path, esegui=subprocess.run):
    return esegui(["git", *args], cwd=str(cartella), capture_output=True, text=True, timeout=120)


def unioni_in_main(cartella: Path, esegui=subprocess.run) -> dict[int, tuple[str, int]]:
    """PR unite dalla casa: numero -> (nome ramo senza prefisso, data del commit di unione)."""
    esito = _git(["log", riferimento(), "--format=%ct\t%s"], cartella, esegui)
    unioni: dict[int, tuple[str, int]] = {}
    for riga in (esito.stdout or "").splitlines():
        data, _, titolo = riga.partition("\t")
        m = _UNIONE.match(titolo.strip())
        if m and data.isdigit():
            unioni[int(m.group(1))] = (m.group(2), int(data))
    return unioni


def leggi_pr(cartella: Path, esegui=subprocess.run) -> list[dict] | None:
    """Tutte le PR (aperte, chiuse, unite). None se gh non risponde."""
    esito = esegui(["gh", "pr", "list", "--state", "all", "--limit", "500", "--json",
                    "number,state,headRefName,headRefOid,closedAt,mergedAt"],
                   cwd=str(cartella), capture_output=True, text=True, timeout=120)
    if esito.returncode != 0:
        return None
    try:
        return json.loads(esito.stdout or "[]")
    except ValueError:
        return None


def _ore_da(data_iso: str | None, adesso: float | None = None) -> float:
    if not data_iso:
        return 0.0
    try:
        t = calendar.timegm(time.strptime(data_iso, "%Y-%m-%dT%H:%M:%SZ"))
    except ValueError:
        return 0.0
    return ((adesso if adesso is not None else time.time()) - t) / 3600.0


def numero_pr_del_ramo(ramo: str) -> int | None:
    """`ai/pr-380` è la preparazione dell'unione della PR 380."""
    m = re.fullmatch(r"ai/pr-(\d+)", ramo)
    return int(m.group(1)) if m else None


def unito_dalla_casa(ramo: str, ts_ultimo_commit: int, unioni: dict[int, tuple[str, int]]) -> bool:
    """Vero se origin/main ha il commit «Unione PR N» di questo ramo, non più vecchio dell'ultimo commit del ramo."""
    n = numero_pr_del_ramo(ramo)
    if n is not None:
        return n in unioni and unioni[n][1] >= ts_ultimo_commit
    nome = ramo.split("/", 1)[1]
    return any(r == nome and t >= ts_ultimo_commit for r, t in unioni.values())


def pr_del_ramo(ramo: str, pr: list[dict]) -> list[dict]:
    n = numero_pr_del_ramo(ramo)
    return [p for p in pr if (p["number"] == n if n is not None else p["headRefName"] == ramo)]


def chiusa_non_unita_da(ramo: str, pr: list[dict]) -> tuple[bool, float, bool]:
    """(c'è una PR chiusa senza unione, ore dalla chiusura più recente, c'è una PR aperta o unita)."""
    mie = pr_del_ramo(ramo, pr)
    aperta_o_unita = any(p["state"] in ("OPEN", "MERGED") for p in mie)
    chiuse = [p for p in mie if p["state"] == "CLOSED" and not p.get("mergedAt")]
    if not chiuse:
        return False, 0.0, aperta_o_unita
    return True, min(_ore_da(p.get("closedAt")) for p in chiuse), aperta_o_unita


def _cartella_runs(cartella: Path, esegui=subprocess.run) -> Path:
    comune = _git(["rev-parse", "--path-format=absolute", "--git-common-dir"], cartella, esegui).stdout.strip()
    return (Path(comune).parent if comune else cartella) / "runs"


def ordini_in_fila(runs: Path) -> str:
    """Testo degli ordini ancora in fila (per cercarci dentro il nome di un ramo)."""
    try:
        from tools.fila_casa import leggi_fila
        from tools.percorsi_ordini import cartella_ordini
        base = cartella_ordini(runs)
        testi = []
        for voce in leggi_fila(runs):
            f = base / voce
            if f.is_file():
                testi.append(f.read_text(encoding="utf-8", errors="replace"))
        return "\n".join(testi)
    except OSError:
        return ""


def _non_visto(ramo: str, pr: list[dict], cartella: Path, esegui=subprocess.run) -> str | None:
    """Perché il ramo resta anche se la sua PR è chiusa; None se una PR chiusa ha visto tutto il suo lavoro."""
    punta = _punta(ramo, cartella, esegui)
    visti = [p.get("headRefOid") for p in pr_del_ramo(ramo, pr) if p["state"] == "CLOSED" and p.get("headRefOid")]
    if not punta or not visti:
        return "non so che lavoro ha visto la richiesta chiusa"
    if punta in visti:
        return None
    esiti = [_git(["merge-base", "--is-ancestor", punta, visto], cartella, esegui).returncode for visto in visti]
    if 0 in esiti:
        return None
    # 1 = non è un antenato; altro = git non conosce il commit della richiesta
    return "ha lavoro che la richiesta non ha visto" if set(esiti) == {1} else "non so che lavoro ha visto la richiesta chiusa"


def _punta(ramo: str, cartella: Path, esegui=subprocess.run) -> str:
    """Il commit in punta al ramo locale; "" se git non lo dice."""
    esito = _git(["rev-parse", "--verify", "-q", f"refs/heads/{ramo}"], cartella, esegui)
    return esito.stdout.strip() if esito.returncode == 0 else ""


def _copia(ramo: str, cartella: Path, esegui=subprocess.run) -> bool:
    """Salva il ramo nel tag `archivio/<ramo>` (il lavoro si rivede con `git show archivio/<ramo>`).

    Se quel nome tiene già una copia diversa non la sovrascrive: aggiunge le prime 8 cifre del commit."""
    punta = _punta(ramo, cartella, esegui)
    if not punta:
        return False
    for tag in (f"archivio/{ramo}", f"archivio/{ramo}-{punta[:8]}"):
        presente = _git(["rev-parse", "--verify", "-q", f"refs/tags/{tag}^{{commit}}"], cartella, esegui)
        if presente.returncode == 0 and presente.stdout.strip() == punta:
            return True
        if presente.returncode != 0:
            return _git(["tag", tag, punta], cartella, esegui).returncode == 0
    return False


def _motivo_per_togliere(ramo, ultimo, unioni, pr, fila, superato=None, non_visto=None):
    """Ritorna (motivo per togliere, None) oppure (None, motivo per lasciare).

    `superato`: funzione ramo -> motivo|None, usata solo per i rami senza PR e fermi da più di 72 ore.
    `non_visto`: funzione ramo -> motivo per lasciare|None, chiesta prima di togliere un ramo con la PR chiusa."""
    if unito_dalla_casa(ramo, ultimo, unioni):
        return "la casa l'ha già unito in main («Unione PR»)", None
    if pr is None:
        return None, "gh non risponde"
    chiusa, ore, aperta_o_unita = chiusa_non_unita_da(ramo, pr)
    if aperta_o_unita:
        return None, "PR aperta o unita"
    if not chiusa:
        if superato and (time.time() - ultimo) / 3600.0 >= ramo_superato.ORE_MINIME_SUPERATO:
            motivo = superato(ramo)
            if motivo:
                return motivo, None
        return None, "senza PR, lavoro non in main (da rilanciare, non cancello)"
    if not decidi_pr_chiusa(ramo, True, ore, False, False, ramo in fila):
        return None, "PR chiusa da poco o ramo citato da un ordine in fila"
    lascia = non_visto(ramo) if non_visto else None
    return (None, lascia) if lascia else ("la sua PR è chiusa senza unione (superata o rifiutata)", None)


def passo(cartella: Path, esegui=subprocess.run, applica: bool = True) -> list[str]:
    """Toglie i rami locali inutili. Con applica=False dice solo cosa toglierebbe."""
    if _git(["rev-parse", "--verify", riferimento()], cartella, esegui).returncode != 0:
        return [f"rami inutili: {riferimento()} non trovato, non tolgo niente"]
    elenco = _git(["for-each-ref", "--format=%(refname:short) %(committerdate:unix)", "refs/heads"], cartella, esegui)
    if elenco.returncode != 0:
        return ["rami inutili: non riesco a leggere i rami locali, non tolgo niente"]
    corrente = Path(_git(["rev-parse", "--show-toplevel"], cartella, esegui).stdout.strip()).resolve()
    worktree = locali._worktree_per_ramo(cartella, esegui)
    unioni = unioni_in_main(cartella, esegui)
    pr = leggi_pr(cartella, esegui)
    fila = ordini_in_fila(_cartella_runs(cartella, esegui))
    righe: list[str] = []
    lasciati: dict[str, list[str]] = {}

    for riga in elenco.stdout.splitlines():
        ramo, _, ts = riga.strip().rpartition(" ")
        if not ramo.startswith(PREFISSI):
            continue
        ultimo = int(ts) if ts.isdigit() else int(time.time())
        percorso = worktree.get(ramo)
        lascia = None
        togli = None
        if (time.time() - ultimo) / 3600.0 < ORE_MINIME:
            lascia = "lavoro recente (meno di 24 ore)"
        elif locali._sessione_viva(ramo, esegui):
            lascia = "sessione viva"
        elif percorso and Path(percorso).resolve() == corrente:
            lascia = "cartella in uso"
        else:
            togli, lascia = _motivo_per_togliere(
                ramo, ultimo, unioni, pr, fila, lambda r: ramo_superato.ramo_superato(r, cartella, esegui),
                lambda r: _non_visto(r, pr or [], cartella, esegui))
        if togli and percorso:
            stato = _git(["status", "--porcelain"], Path(percorso), esegui)
            if stato.returncode != 0 or stato.stdout.strip():
                togli, lascia = None, "cartella non pulita"
        if not togli:
            lasciati.setdefault(lascia or "motivo sconosciuto", []).append(ramo)
            continue
        if not applica:
            dove = f"la cartella {percorso} e " if percorso else ""
            righe.append(f"Toglierei {dove}il ramo {ramo}: {togli}.")
            continue
        if not _copia(ramo, cartella, esegui):
            lasciati.setdefault("non riesco a fare la copia di sicurezza", []).append(ramo)
            continue
        if percorso:
            if _git(["worktree", "remove", percorso], cartella, esegui).returncode != 0:
                lasciati.setdefault("non riesco a togliere la cartella", []).append(ramo)
                continue
            righe.append(f"Tolta la cartella {percorso}.")
        if _git(["branch", "-D", ramo], cartella, esegui).returncode == 0:
            righe.append(f"Cancellato il ramo locale {ramo}: {togli}.")
        else:
            lasciati.setdefault("git non lo cancella", []).append(ramo)
    for motivo, rami in sorted(lasciati.items()):
        righe.append(f"Lascio {len(rami)} rami ({motivo}): {', '.join(sorted(rami))}")
    return righe


if __name__ == "__main__":
    for riga in passo(Path.cwd(), applica=False):
        print(riga)
