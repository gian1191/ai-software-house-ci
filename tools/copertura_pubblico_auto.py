"""La casa si corregge da sola quando la copertura del codice nuovo è troppo bassa sul repo pubblico.

Caso tipico: il Quality Gate di Sonar sulla copia pubblica è rosso solo perché alcune righe nuove non hanno
nessuna prova. Qui si leggono quali righe (con le letture di Sonar già presenti in sonar_copertura), si scrive
in automatico un ordine di test mirati e lo si mette in cima alla fila. Quando l'ordine è finito, i controlli
della copia girano di nuovo da soli. Niente Claude e niente polling: lo chiama controlli_pubblici dopo ogni esame.

Per un singolo lavoro già approvato (ramo ai-house/*) le righe scoperte non sono ancora nella base: si rimette in fila
il lavoro originale, con le righe da coprire.

Si spegne creando il file runs/copertura-auto-spenta.txt. Al massimo 3 ordini per ramo, uno alla volta; il conto
riparte da zero quando il ramo torna verde.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from tools import fila_prossimo
from tools import promozione_pubblica as copia
from tools import sonar_copertura
from tools.archivio_destino import in_cima
from tools.archivio_destino_lavoro import scrivi_file
from tools.percorsi_ordini import cartella_ordini

_QUI = Path(__file__).resolve().parent.parent
CASA = _QUI.parent.parent if _QUI.parent.name == "work" else _QUI
SPENTA = "copertura-auto-spenta.txt"
STATO = "copertura-auto.json"
TENTATIVI_MASSIMI = 3
FILE_PER_ORDINE = 5
PREFISSO = "rilavora-copertura-"  # «rilavora-»: la fila fa passare davanti i rifacimenti
RILANCIO = re.compile(rf"{PREFISSO}lavoro-(.+)-\d+")
ORIGINALE = "ORDINE ORIGINALE:\n"
VERDE, ROSSO = "verde", "rosso"


def spenta(runs: Path) -> bool:
    return (runs / SPENTA).exists()


def _nuove_scoperte(file: dict) -> int:
    quante = 0
    for misura in file.get("measures", []):
        periodi = misura.get("periods") or [misura.get("period") or misura]
        quante += int(float(periodi[0].get("value", 0)))
    return quante


def righe_per_file(token: str, numero: int) -> dict[str, list[int]]:
    """File della PR della copia pubblica -> righe nuove senza nessuna prova (da Sonar, progetto della copia)."""
    trovate: dict[str, list[int]] = {}
    with sonar_copertura.su_progetto(copia.PROGETTO):
        for file in sonar_copertura._file_della_pr(token, str(numero)):
            if not _nuove_scoperte(file):
                continue
            righe = sonar_copertura._chiedi(token, "sources/lines", key=file["key"], pullRequest=str(numero))["sources"]
            numeri = [r["line"] for r in righe if r.get("isNew") and r.get("lineHits") == 0]
            if numeri:
                trovate[file["path"]] = numeri
    return trovate


def nome_ordine(ramo: str, tentativo: int) -> str:
    return f"{PREFISSO}{re.sub(r'[^a-z0-9]+', '-', ramo.lower()).strip('-')}-{tentativo}"


def testo_ordine(ramo: str, numero: int, scoperte: dict[str, list[int]]) -> str:
    elenco = "\n".join(f"- {file}: righe {', '.join(map(str, righe))}" for file, righe in scoperte.items())
    return (
        "SPIEGAZIONE SEMPLICE: la copia pubblica ha bloccato il lavoro perché alcune righe nuove non hanno nessuna prova "
        f"(copertura del codice nuovo sotto l'80%). Ordine scritto dalla casa in automatico per il ramo {ramo} "
        f"(PR pubblica {numero}).\n\n"
        "COSA FARE: aggiungi prove mirate che eseguano davvero le righe elencate, una nuova prova per file "
        "(file di test NUOVI, nomi con trattini bassi). Non cambiare il codice di produzione e non togliere righe "
        "per far salire la percentuale. Lancia solo i test toccati, mai la suite intera.\n\n"
        f"RIGHE SCOPERTE:\n{elenco}\n"
    )


def _carica(runs: Path) -> dict:
    try:
        return json.loads((runs / STATO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def azzera(ramo: str, runs: Path | None = None) -> None:
    """Il ramo è tornato verde: i tentativi ripartono da zero."""
    runs = runs or CASA / "runs"
    stato = _carica(runs)
    if stato.pop(ramo, None) is not None:
        scrivi_file(runs / STATO, json.dumps(stato, indent=1) + "\n")


def _in_fila(fila: Path, nome: str) -> bool:
    try:
        testo = fila.read_text(encoding="utf-8")
    except OSError:
        return False
    return any(r.strip() == f"{nome}.txt" for r in testo.splitlines())


def correggi(ramo: str, numero: int, runs: Path | None = None, token: str | None = None) -> str | None:
    """Scrive l'ordine di test mirati e lo mette in cima alla fila. Ritorna il suo nome, o None se non serve."""
    runs = runs or CASA / "runs"
    if spenta(runs) or not numero:
        return None
    stato = _carica(runs)
    voce = stato.get(ramo, {"tentativi": 0, "nome": ""})
    fila = cartella_ordini(runs) / "fila.txt"
    if (voce["nome"] and _in_fila(fila, voce["nome"])) or voce["tentativi"] >= TENTATIVI_MASSIMI:
        return None  # il precedente non è ancora finito, oppure i tentativi sono finiti
    scoperte = righe_per_file(token or sonar_copertura.carica_token(), numero)
    if not scoperte:
        return None  # il rosso non è per la copertura
    scoperte = dict(list(scoperte.items())[:FILE_PER_ORDINE])
    tentativo = voce["tentativi"] + 1
    nome = nome_ordine(ramo, tentativo)
    scrivi_file(cartella_ordini(runs) / f"{nome}.txt", testo_ordine(ramo, numero, scoperte))
    in_cima(fila, f"{nome}.txt")
    stato[ramo] = {"tentativi": tentativo, "nome": nome}
    scrivi_file(runs / STATO, json.dumps(stato, indent=1) + "\n")
    return nome


def ordine_approvato(sessione: str, righe_stato: list[str]) -> str:
    """Nome dell'ordine finito approvato con quella sessione; vuoto se non c'è."""
    segno = f"(sessione '{sessione}')"
    return next((r.split(":", 1)[0] for r in reversed(righe_stato) if "✅ approvato" in r and segno in r), "")


def testo_originale(cartella: Path, nome: str) -> str:
    """Testo dell'ordine «nome» (anche in una sottocartella); se è già un rilancio, solo il lavoro di partenza."""
    righe = (cartella / "fila.txt").read_text(encoding="utf-8").splitlines()
    parole = (r.removeprefix("#").split() for r in righe)
    riga = next((p[0] for p in parole if p and fila_prossimo.nome_ordine(p[0]) == nome), f"{nome}.txt")
    return (cartella / riga).read_text(encoding="utf-8").split(ORIGINALE)[-1]


def testo_rilancio(ordine: str, numero: int, scoperte: dict[str, list[int]], originale: str) -> str:
    elenco = "\n".join(f"- {file}: righe {', '.join(map(str, righe))}" for file, righe in scoperte.items())
    return (
        f"SPIEGAZIONE SEMPLICE: il lavoro dell'ordine {ordine} era approvato, ma la copia pubblica lo blocca perché alcune "
        f"righe nuove non hanno nessuna prova (PR pubblica {numero}). Rifai lo stesso lavoro partendo dal ramo di adesso "
        "e aggiungi, in file di test NUOVI, prove che eseguano davvero le righe elencate (i numeri sono quelli della "
        "versione bloccata). Non togliere righe per far salire la percentuale e non lanciare la suite intera.\n\n"
        f"RIGHE SCOPERTE:\n{elenco}\n\n{ORIGINALE}{originale}"
    )


def rilancia(ramo: str, numero: int, toccati, runs: Path | None = None, token: str | None = None) -> str | None:
    """Singolo lavoro approvato ma bloccato per righe scoperte: lo rimette in cima alla fila.

    Una volta sola per sessione e al massimo 3 per lavoro di partenza. `toccati()` dà i file cambiati dal ramo:
    le righe scoperte di altri file (già in sviluppo) non fanno rifare questo lavoro.
    """
    runs = runs or CASA / "runs"
    if spenta(runs) or not numero:
        return None
    cartella, sessione = cartella_ordini(runs), ramo.removeprefix("ai-house/")
    ordine = ordine_approvato(sessione, (cartella / "fila-stato.txt").read_text(encoding="utf-8").splitlines())
    if not ordine:
        return None  # ancora da rifare o finito senza approvazione: ci pensano già la fila e rilavora_senza_esito
    precedente = RILANCIO.fullmatch(ordine)
    radice = precedente[1] if precedente else re.sub(r"[^a-z0-9]+", "-", ordine.lower()).strip("-")
    stato = _carica(runs)
    chiave = f"lavoro:{radice}"
    voce = stato.get(chiave, {"tentativi": 0, "sessioni": []})
    if sessione in voce["sessioni"] or voce["tentativi"] >= TENTATIVI_MASSIMI:
        return None
    file_del_ramo = set(toccati())
    scoperte = {f: r for f, r in righe_per_file(token or sonar_copertura.carica_token(), numero).items() if f in file_del_ramo}
    if not scoperte:
        return None
    originale = testo_originale(cartella, ordine)
    tentativo = voce["tentativi"] + 1
    nome = nome_ordine(f"lavoro-{radice}", tentativo)
    scrivi_file(cartella / f"{nome}.txt", testo_rilancio(ordine, numero, scoperte, originale))
    in_cima(cartella / "fila.txt", f"{nome}.txt")
    stato[chiave] = {"tentativi": tentativo, "sessioni": [*voce["sessioni"], sessione]}
    scrivi_file(runs / STATO, json.dumps(stato, indent=1) + "\n")
    return nome


def dopo_esame_lavoro(esito, ramo: str, toccati, runs: Path | None = None, token: str | None = None) -> str | None:
    """Come `dopo_esame`, per l'esame di un singolo ramo della casa."""
    if esito.stato != ROSSO or not esito.analizzato:
        return None
    try:
        return rilancia(ramo, esito.pr, toccati, runs, token)
    except (sonar_copertura.CoperturaNonLetta, OSError, RuntimeError, KeyError, TypeError, ValueError,
            subprocess.SubprocessError):
        return None


def dopo_esame(esito, ramo: str, runs: Path | None = None, token: str | None = None) -> str | None:
    """Da chiamare con l'esito dei controlli della copia: se è rosso prova a mettere in fila la correzione."""
    try:
        if esito.stato == VERDE:
            azzera(ramo, runs)
        if esito.stato != ROSSO or not esito.analizzato:
            return None
        return correggi(ramo, esito.pr, runs, token)
    except (sonar_copertura.CoperturaNonLetta, OSError, KeyError, TypeError, ValueError):
        return None  # la correzione automatica non deve mai nascondere il rosso vero
