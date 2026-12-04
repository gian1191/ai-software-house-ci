"""Un solo posto che dice se un «rilavora-pr-N» sarebbe il doppione di un ordine già in fila.

Usato da `rilavora_senza_esito` prima di accodare e, per le righe aggiunte da `allinea-pr.sh`, da
`unioni_automatiche.sh` subito dopo il giro delle PR:
    python -m tools.rifacimento_doppio <cartella-ordini> <fila-com-era-prima>
Toglie solo le righe nuove doppie (annotate in fila-doppioni.txt); quelle che c'erano già non si toccano.
"""
from __future__ import annotations

import re
import sys
import time
from pathlib import Path

from tools import fila_prossimo, ordine_da_eseguire, percorso_sicuro, spezzatore

ORIGINI = (re.compile(r"ORDINE ORIGINALE DELLA PR (\d+)"),
           re.compile(r"\b[Rr]ifare (?:la )?PR #?(\d+)"),
           re.compile(r"\b[Ll]a PR (\d+) (?:non è entrata|originale|è rimasta)"))
REGISTRO = re.compile(r"<details>.*?(?:</details>|\Z)", re.DOTALL)  # i log dei test non dicono l'origine
RAMO_PR = re.compile(r"\(ramo ai-house/([A-Za-z0-9._-]+)\)")
RIFACIMENTO = re.compile(r"^rilavora-pr-(\d+)\.txt$")
NEL_NOME = re.compile(r"^rilavora-pr-(\d+)(?!\d)")
DOPPIONI = "fila-doppioni.txt"


def ordine_della_sessione(cartella: Path, sessione: str) -> str:
    """Nome dell'ordine il cui registro nomina la sessione; vuoto se non si trova."""
    cercata = re.compile(rf"Sessione: {re.escape(sessione)}(?![\w.-])")
    for registro in sorted(cartella.glob("fila-*.log")):
        try:
            testo = registro.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if cercata.search(testo):
            return registro.stem.removeprefix("fila-")
    return ""


def origini(testo: str) -> set[int]:
    """Numeri delle PR che il testo dichiara di rifare."""
    pulito = REGISTRO.sub("", testo)
    return {int(n) for modello in ORIGINI for n in modello.findall(pulito)}


def attive(testo_fila: str) -> list[str]:
    return [r.strip() for r in testo_fila.splitlines() if r.strip() and not r.strip().startswith("#")]


def in_attesa(nome: str, righe_stato: list[str]) -> bool:
    """Vero se l'ordine sta girando o la fila lo deve ancora lanciare."""
    sue = [r for r in righe_stato if r.startswith(f"{nome}:")]
    if sue and " avviato " in sue[-1]:
        return True
    return ordine_da_eseguire.da_eseguire(nome, righe_stato, fila_prossimo.TENTATIVI)


def _testo(cartella: Path, riga: str) -> str:
    try:
        return percorso_sicuro.dentro(cartella / riga, cartella).read_text(encoding="utf-8", errors="replace")
    except (OSError, ValueError):
        return ""


def doppione(cartella: Path, numero: int, testo: str, righe_fila: list[str], righe_stato: list[str],
             sorgente: str) -> str:
    """La riga di fila che fa già questo lavoro; vuota se il rifacimento della PR `numero` serve."""
    # Il pezzo di un ordine spezzato ha un lavoro suo: i fratelli rifanno la stessa PR ma non lo sostituiscono.
    mie = {numero} if "-spezzato-" in sorgente else {numero} | origini(testo)
    for riga in righe_fila:
        nome = fila_prossimo.nome_ordine(riga)
        if riga == f"rilavora-pr-{numero}.txt" or not in_attesa(nome, righe_stato):
            continue
        if sorgente and (nome == sorgente or nome.startswith((f"{sorgente}-", f"{spezzatore.nome_gruppo(sorgente)}-"))):
            return riga
        loro = origini(_testo(cartella, riga)) | {int(n) for n in NEL_NOME.findall(nome)}
        if mie & loro:
            return riga
    return ""


def ritira(cartella: Path, prima: str) -> list[str]:
    """Toglie dalla fila i rifacimenti aggiunti rispetto a `prima` che sono doppioni; ritorna le frasi di esito."""
    fila = percorso_sicuro.dentro(cartella / "fila.txt", cartella)
    testo_fila = fila.read_text(encoding="utf-8")
    stato = cartella / "fila-stato.txt"
    righe_stato = stato.read_text(encoding="utf-8").splitlines() if stato.is_file() else []
    c_erano = set(attive(prima))
    nuove = [r for r in attive(testo_fila) if r not in c_erano and RIFACIMENTO.match(r)]
    buone = [r for r in attive(testo_fila) if r not in nuove]
    tolte: dict[str, str] = {}
    for riga in nuove:
        testo = _testo(cartella, riga)
        ramo = RAMO_PR.search(testo)
        sorgente = ordine_della_sessione(cartella, ramo.group(1)) if ramo else ""
        gia = doppione(cartella, int(RIFACIMENTO.findall(riga)[0]), testo, buone, righe_stato, sorgente)
        if gia:
            tolte[riga] = gia
        else:
            buone.append(riga)
    if not tolte:
        return []
    provvisorio = fila.with_name("fila.txt.doppioni")
    provvisorio.write_text("".join(f"{r}\n" for r in testo_fila.splitlines() if r.strip() not in tolte),
                           encoding="utf-8")
    provvisorio.replace(fila)
    frasi = [f"{riga} non accodato: lo stesso lavoro è già in fila con {gia}" for riga, gia in tolte.items()]
    with (cartella / DOPPIONI).open("a", encoding="utf-8") as scritto:
        scritto.writelines(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {f}\n" for f in frasi)
    return frasi


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print(__doc__)
        return 2
    try:
        cartella = percorso_sicuro.dentro(argv[1])
        prima = percorso_sicuro.dentro(argv[2]).read_text(encoding="utf-8")
        frasi = ritira(cartella, prima)
    except (OSError, ValueError) as errore:
        print(f"controllo doppioni non possibile: {errore}")
        return 1
    for frase in frasi:
        print(frase)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
