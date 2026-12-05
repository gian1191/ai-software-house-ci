"""La fila come la vede l'ufficio: «in coda» solo ciò che la fila lancerà davvero, con la sua stessa regola.

Prima la pagina chiamava «in coda» ogni riga con uno stato che non riconosceva (saltato, diviso) e mostrava
in cima sempre le stesse schede, che non sarebbero mai partite. Non chiama modelli.
"""
from __future__ import annotations

from pathlib import Path

from tools import fila_casa, fila_precedenza, fila_prossimo, ordine_da_eseguire, ordine_gia_fatto, ordine_semplice, spezzatore

ULTIMI_FINITI = 8
FATTO = "fatto"  # diviso, approvato o già in main: non è un ordine che aspetta qualcosa


def _testo(cartella: Path, ordine: str) -> str | None:
    percorso = (cartella / ordine).resolve()
    if not percorso.is_relative_to(cartella.resolve()):
        return None
    try:
        return percorso.read_text(encoding="utf-8")
    except OSError:
        return None


def _motivo(ultima: str) -> str:
    """Perché un ordine che la fila non lancia è fermo, in parole semplici."""
    if " SALTATO " in ultima:
        return "Saltato: " + ultima.split(" SALTATO ", 1)[1][20:].strip()
    if "non approvat" in ultima:
        return "Bocciato: aspetta di essere diviso in ordini più piccoli"
    return "La fila non lo rilancia da solo"


def sorte(voce: dict, righe_stato: list[str], runs_dir: Path) -> tuple[str, str]:
    """(stato, motivo) vero di un ordine che non è in corso: «in coda», «da riprovare», «fermo» o «fatto»."""
    nome = voce["nome"]
    mie = [r for r in righe_stato if r.startswith(f"{nome}:")]
    ultima = mie[-1] if mie else ""
    if voce["stato"] == "interrotto":
        return "fermo", "Interrotto a metà e mai chiuso"
    if ": spezzato" in ultima or (" finito " in ultima and "✅" in ultima):
        return FATTO, ""
    testo = _testo(runs_dir / fila_casa.CARTELLA, voce["ordine"])
    if testo is None:
        return "fermo", "Manca il file dell'ordine"
    if ordine_gia_fatto.gia_fatto(testo, lambda p: (runs_dir.parent / p).is_file()):
        return FATTO, ""
    parte = (ordine_da_eseguire.da_eseguire(nome, righe_stato, fila_prossimo.TENTATIVI)
             or ordine_semplice.riammesso(nome, testo, righe_stato)
             or ("freno serie" in ultima and " SALTATO " in ultima))
    if not parte:
        return "fermo", _motivo(ultima)
    nuovo = not mie or fila_casa.mai_provato(ultima.split(":", 1)[1].strip())
    return ("in coda" if nuovo else "da riprovare"), ""


def _descrizione(runs_dir: Path, nome: str) -> str:
    file = spezzatore.trova_file(runs_dir / fila_casa.CARTELLA, nome)
    return fila_casa.descrizione(runs_dir, str(file.relative_to(runs_dir / fila_casa.CARTELLA))) if file else ""


def elenco(runs_dir: Path, viva: bool | None = None) -> list[dict]:
    """In corso, poi la coda nell'ordine di lancio, poi i fermi con il motivo, poi gli ultimi finiti (dal più vecchio)."""
    viva = fila_casa.casa_viva() if viva is None else viva
    percorso = runs_dir / fila_casa.CARTELLA / "fila-stato.txt"
    righe = percorso.read_text(encoding="utf-8").splitlines() if percorso.is_file() else []
    stati = fila_casa.leggi_stato(runs_dir)
    corso, coda, fermi = [], [], []
    for voce in fila_casa.con_descrizioni(runs_dir, viva):
        if voce["stato"] in ("in corso", "in attesa"):
            corso.append(voce)
            continue
        stato, motivo = sorte(voce, righe, runs_dir)
        if stato == "fermo":
            fermi.append({**voce, "stato": stato, "motivo": motivo})
        elif stato != FATTO:
            coda.append({**voce, "stato": stato})
    avviati = [r.split(":", 1)[0] for r in righe if ": avviato " in r]
    ultimo = avviati[-1] if avviati else ""
    # l'ordine che sta girando si vede anche se la sua riga è stata tolta o commentata nel frattempo
    if viva and stati.get(ultimo, "").startswith("avviato") and ultimo not in {v["nome"] for v in corso}:
        corso.append({"ordine": "", "nome": ultimo, "stato": "in corso",
                      "dettaglio": stati[ultimo][len("avviato"):].strip(), "descrizione": _descrizione(runs_dir, ultimo)})
    occupati = {v["nome"] for v in [*corso, *coda, *fermi]}
    finiti = sorted(((v[len("finito"):].strip(), n) for n, v in stati.items()
                     if v.startswith("finito") and n not in occupati))[-ULTIMI_FINITI:]
    ultimi = [{"ordine": "", "nome": n, "stato": "finito", "dettaglio": d, "descrizione": _descrizione(runs_dir, n)}
              for d, n in finiti]
    coda = sorted(coda, key=lambda v: not fila_precedenza.e_rifacimento(v["ordine"]))
    return [*corso, *coda, *fermi, *ultimi]
