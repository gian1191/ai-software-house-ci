"""Dà una fine al lavoro archiviato come «scartato», senza chiedere niente a nessuno.

Rifà una volta i lavori piccoli, manda allo spezzatore quelli grandi o già falliti, chiude gli altri.
Le scelte restano in runs/pulizia-archivio-destini.json e nel registro della pulizia.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

from tools import archivio_destino_lavoro as lavoro
from tools import archivio_destino_regole as regole
from tools import pulizia_automatica, rimetti_non_pronti, spezzatore, spezzatore_tetto
from tools import pulizia_sessioni_archivia as pa
from tools.percorsi_ordini import cartella_ordini

PREFISSO = "rilavora-arch-"
PR_MASSIME = 5
SPEZZATE_PER_GIRO = 2


def nome_nuovo(sessione: str) -> str:
    return PREFISSO + re.sub(r"[^a-z0-9]+", "-", sessione.lower())[-15:].strip("-")


def scrivi_ordine(runs: Path, sessione: str, testo: str) -> str:
    """Salva il testo e scrive l'ordine nuovo. Ritorna il suo nome."""
    lavoro.scrivi_file(runs / lavoro.TESTI / f"{sessione}.txt", testo)
    nome = nome_nuovo(sessione)
    intro = ("SPIEGAZIONE SEMPLICE: lavoro ripreso da solo dall'archivio. Era rimasto a metà: va rifatto "
             "partendo dal codice di oggi. Se è già presente, non rifarlo.\n\n"
             f"Copia di sicurezza del vecchio tentativo: archivio/{sessione}.\n\n")
    lavoro.scrivi_file(cartella_ordini(runs) / f"{nome}.txt", intro + testo + "\n")
    return nome


def in_cima(fila: Path, riga: str) -> None:
    """Mette la riga prima del primo ordine attivo."""
    righe = fila.read_text(encoding="utf-8").splitlines() if fila.is_file() else []
    primo = next((i for i, r in enumerate(righe) if r.strip() and not r.startswith("#")), len(righe))
    righe.insert(primo, riga)
    lavoro.scrivi_file(fila, "\n".join(righe) + "\n")


def rifacimento_in_corso(cartella: Path, righe_stato: list[str]) -> bool:
    """Vero se in fila c'è già una rilavorazione d'archivio non ancora finita."""
    fila = pa._testo(cartella / "fila.txt")
    for nome in re.findall(rf"^(?:# )?({PREFISSO}[a-z0-9-]+)\.txt", fila, re.MULTILINE):
        if not any(r.startswith(f"{nome}: ") and (": finito" in r or ": spezzato" in r) for r in righe_stato):
            return True
    return False


def rilavora(runs: Path, voce: dict, testo: str) -> str:
    nome = scrivi_ordine(runs, voce["sessione"], testo)
    in_cima(cartella_ordini(runs) / "fila.txt", f"{nome}.txt")
    return nome


def rimetti(cwd: Path):
    """Al posto dello spezzatore diretto: un lavoro piccolo mai rifatto torna in fila intero, gli altri si spezzano."""
    def scegli(cartella: Path, ordine: str, righe_stato: list[str]) -> str:
        runs = cwd / "runs"
        voci = [v for v in pa.leggi_registro(runs) if v["ordine"] == ordine and v["tipo"] == pa.RIMESSA]
        if voci and not rifacimento_in_corso(cartella, righe_stato):
            caso = lavoro.caso_di(cwd, voci[-1], righe_stato)
            if regole.decidi(caso)[0] == regole.RILAVORA:
                nome = rilavora(runs, voci[-1], caso["testo"])
                lavoro.segna(runs, voci[-1]["sessione"], ordine=ordine, destino=regole.RILAVORA, chiuso=True)
                with (cartella / "fila-stato.txt").open("a", encoding="utf-8") as f:
                    f.write(f"{ordine}: spezzato rifatto intero come {nome}\n")
                return f"spezzato: no, rifatto intero come {nome}"
        return pa.spezza_ordine(cartella, ordine, righe_stato)
    return scegli


def _agisci(cwd: Path, voce: dict, azione: str, caso: dict, giro: dict) -> tuple[str, bool]:
    """(cosa è successo, chiuso). Testo vuoto: per ora si aspetta."""
    runs, cartella = cwd / "runs", cartella_ordini(cwd / "runs")
    if azione in (regole.FATTO, regole.SCARTA):
        return azione, True
    if not giro["libero"]:
        return "", False
    if azione == regole.RILAVORA:
        if rifacimento_in_corso(cartella, caso["righe_stato"]):
            return "", False
        return f"{azione} ({rilavora(runs, voce, caso['testo'])})", True
    if giro["spezzate"] >= SPEZZATE_PER_GIRO or not spezzatore_tetto.rimaste(cartella / "spezzatore-tetto"):
        return "", False
    giro["spezzate"] += 1
    nome = scrivi_ordine(runs, voce["sessione"], caso["testo"])
    esito = pa.spezza_ordine(cartella, nome, caso["righe_stato"], giro["chiama"])
    if esito.startswith("spezzato"):
        return f"{azione} ({esito})", True
    lavoro.segna(runs, voce["sessione"], tentativi=caso["tentativi"] + 1)
    return f"{azione} non riuscito, riprovo ({esito})", False


def passo(cwd: Path, oggi: str, applica: bool = False, esegui=subprocess.run,
          chiama=spezzatore.chiedi_a_claude) -> list[str]:
    """Un giro sulle voci «scartata» ancora senza destino."""
    runs = cwd / "runs"
    destini = lavoro.leggi_destini(runs)
    # «in fila» all'archiviazione: se l'ordine nel frattempo è uscito dalla fila, va deciso come una scartata
    # (se è ancora in fila, la regola «in attesa» più sotto lo lascia fermo).
    voci = [v for v in pa.leggi_registro(runs) if v["tipo"] in (pa.SCARTATA, pa.IN_FILA) and v["stato"] == pa.IN_ARCHIVIO
            and not destini.get(v["sessione"], {}).get("chiuso")]
    if not voci:
        return []
    cartella = cartella_ordini(runs)
    aperte = rimetti_non_pronti.pr_aperte(cwd, esegui)
    giro = {"libero": aperte is not None and aperte < PR_MASSIME, "spezzate": 0, "chiama": chiama}
    righe: list[str] = []
    for voce in voci:
        stato = pa._testo(cartella / "fila-stato.txt").splitlines()
        caso = lavoro.caso_di(cwd, voce, stato)
        caso["fatto"] = lavoro.gia_fatto(cwd, voce, stato, esegui)
        caso["in_fila"] = bool(voce["ordine"]) and pa._in_fila(cartella, voce["ordine"])
        azione, perche = regole.decidi(caso)
        if azione == regole.ATTESA:
            continue
        testa = f"Archivio {voce['sessione']} (ordine {voce['ordine'] or 'sconosciuto'})"
        if not applica:
            righe.append(f"{testa}: sarebbe {azione}, {perche}.")
            continue
        fatto, chiuso = _agisci(cwd, voce, azione, caso, giro)
        if not fatto:
            continue
        lavoro.segna(runs, voce["sessione"], ordine=voce["ordine"], destino=azione, perche=perche, data=oggi, chiuso=chiuso)
        righe.append(f"{testa}: {fatto}, {perche}.")
    if applica and righe:
        pulizia_automatica.registra(cwd, righe)
    return righe
