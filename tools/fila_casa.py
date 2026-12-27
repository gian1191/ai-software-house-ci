from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from tools.ordine_da_eseguire import SERVIZI_NON_PRONTI

CARTELLA = "cotti-ordini"


def leggi_fila(runs_dir: Path) -> list[str]:
    """
    Legge runs_dir/CARTELLA/fila.txt.
    Salta righe vuote e quelle che iniziano con #.
    Restituisce la lista dei percorsi nell'ordine in cui appaiono.
    Se il file non esiste restituisce [].
    """
    path = runs_dir / CARTELLA / "fila.txt"
    if not path.is_file():
        return []
    righe = path.read_text(encoding="utf-8").splitlines()
    res = []
    for r in righe:
        r = r.strip()
        if not r or r.startswith("#"):
            continue
        res.append(r)
    return res


def nome_ordine(percorso: str) -> str:
    """
    Sostituisce '/' con '-' e toglie '.txt' finale.
    Esempio: "revisore/3a-controlli.txt" -> "revisore-3a-controlli"
    """
    nome = percorso.replace("/", "-")
    if nome.endswith(".txt"):
        nome = nome[:-4]
    return nome


def leggi_stato(runs_dir: Path) -> dict[str, str]:
    """
    Legge runs_dir/CARTELLA/fila-stato.txt.
    Ogni riga ha la forma "nome: avviato DATA" oppure "nome: finito DATA ESITO".
    Per ogni nome tiene l'ultima riga.
    Restituisce dizionario nome -> parte dopo i due punti (strip).
    Se il file non esiste restituisce {}.
    """
    path = runs_dir / CARTELLA / "fila-stato.txt"
    if not path.is_file():
        return {}
    righe = path.read_text(encoding="utf-8").splitlines()
    stato = {}
    for r in righe:
        r = r.strip()
        if not r:
            continue
        if ":" not in r:
            continue
        nome, resto = r.split(":", 1)
        stato[nome.strip()] = resto.strip()
    return stato


def mai_provato(valore: str) -> bool:
    """Vero se l'ultimo esito è «Servizi non pronti»: la casa non è partita, l'ordine aspetta ancora il suo turno."""
    return valore.startswith("finito") and SERVIZI_NON_PRONTI in valore


def casa_viva() -> bool:
    """Vero se una sessione della casa sta girando davvero (stesso controllo che usa la fila per aspettare)."""
    try:
        return subprocess.run(["pgrep", "-f", "start_house.py --project"], capture_output=True).returncode == 0
    except OSError:
        return False


def situazione(runs_dir: Path, viva: bool | None = None) -> list[dict]:
    """
    Per ogni ordine della fila restituisce:
    {
        "ordine": percorso,
        "nome": nome_ordine(percorso),
        "stato": "in coda" | "in corso" | "in attesa" | "interrotto" | "finito",
        "dettaglio": testo dopo "avviato" o "finito"
    }
    «in corso» solo se la casa sta girando davvero; l'ultimo «avviato» senza sessione viva è «in attesa».
    """
    viva = casa_viva() if viva is None else viva
    fila = leggi_fila(runs_dir)
    stato_dict = leggi_stato(runs_dir)
    avviati = [n for n, v in stato_dict.items() if v.startswith("avviato")]
    ultimo_avviato = avviati[-1] if avviati else None
    risultato = []
    for percorso in fila:
        nome = nome_ordine(percorso)
        if nome not in stato_dict or mai_provato(stato_dict[nome]):
            risultato.append({
                "ordine": percorso,
                "nome": nome,
                "stato": "in coda",
                "dettaglio": ""
            })
            continue
        valore = stato_dict[nome]
        if valore.startswith("avviato"):
            dettaglio = valore[len("avviato"):].strip()
            risultato.append({
                "ordine": percorso,
                "nome": nome,
                "stato": ("in corso" if viva else "in attesa") if nome == ultimo_avviato else "interrotto",
                "dettaglio": dettaglio
            })
        elif valore.startswith("finito"):
            dettaglio = valore[len("finito"):].strip()
            risultato.append({
                "ordine": percorso,
                "nome": nome,
                "stato": "finito",
                "dettaglio": dettaglio
            })
        else:
            # Formato non riconosciuto: trattiamo come in coda
            risultato.append({
                "ordine": percorso,
                "nome": nome,
                "stato": "in coda",
                "dettaglio": ""
            })
    # i finiti vanno dal più vecchio al più recente (il dettaglio comincia con la data): l'ufficio mostra gli ultimi
    finiti = iter(sorted((v for v in risultato if v["stato"] == "finito"), key=lambda v: v["dettaglio"]))
    return [next(finiti) if v["stato"] == "finito" else v for v in risultato]


def metti_in_testa(runs_dir: Path, ordine: str) -> bool:
    """Porta un ordine ancora in coda in cima alla fila: parte per primo appena la casa è libera. Falso se non c'è o è già partito."""
    path = runs_dir / CARTELLA / "fila.txt"
    if not path.is_file():
        return False
    righe = path.read_text(encoding="utf-8").splitlines()
    attive = [i for i, r in enumerate(righe) if r.strip() and not r.strip().startswith("#")]
    scelte = [i for i in attive if righe[i].strip() == ordine]
    valore = leggi_stato(runs_dir).get(nome_ordine(ordine))
    if not scelte or (valore is not None and not mai_provato(valore)):
        return False
    righe.insert(attive[0], righe.pop(scelte[0]))
    temporaneo = path.with_suffix(".tmp")
    temporaneo.write_text("\n".join(righe) + "\n", encoding="utf-8")
    temporaneo.replace(path)
    return True


def descrizione(runs_dir: Path, ordine: str) -> str:
    """La spiegazione semplice con cui comincia l'ordine (prima frase), per far capire di cosa si tratta."""
    percorso = (runs_dir / CARTELLA / ordine).resolve()
    if not percorso.is_relative_to((runs_dir / CARTELLA).resolve()):
        return ""
    try:
        testo = percorso.read_text(encoding="utf-8")[:600]
    except OSError:
        return ""
    return testo.removeprefix("SPIEGAZIONE SEMPLICE:").strip().split(". ")[0][:200]


def con_descrizioni(runs_dir: Path, viva: bool | None = None) -> list[dict]:
    """La situazione della fila, con in più di cosa parla ogni ordine."""
    return [{**voce, "descrizione": descrizione(runs_dir, voce["ordine"])} for voce in situazione(runs_dir, viva)]


def in_testa_da_richiesta(runs_dir: Path, corpo: bytes, intestazione: str | None) -> tuple[int, dict]:
    """Risposta alla richiesta dell'ufficio «metti questo ordine per primo»: (codice, dati). Solo richieste dall'ufficio."""
    try:
        ordine = json.loads(corpo or b"{}").get("ordine")
    except (ValueError, AttributeError):
        ordine = None
    if intestazione != "1" or not isinstance(ordine, str):
        return 400, {"ok": False, "testo": "Richiesta non valida."}
    # Validazione contro path traversal
    if ".." in ordine or "\\" in ordine or ordine.startswith("/"):
        return 400, {"ok": False, "testo": "Nome ordine non valido."}
    if not metti_in_testa(runs_dir, ordine):
        return 409, {"ok": False, "testo": "Questo ordine non è più in coda: è già partito o non c'è."}
    return 200, {"ok": True, "testo": "Fatto: questo ordine parte per primo appena la casa è libera. Non parte insieme agli altri."}
