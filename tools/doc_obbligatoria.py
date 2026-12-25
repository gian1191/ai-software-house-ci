"""Documentazione obbligatoria: se cambia il codice devono cambiare anche i documenti (tecnico e semplice).

Un solo controllo per tutte le porte (S24): `session_sync.sh land`, le unioni della casa (`tools/unione_pr.py`), i
controlli di ogni richiesta sulla copia pubblica (`tools/controlli_pubblici.py` e il passo in ci.yml) e il guardiano
di Claude quando si apre una richiesta (`tools/hooks/documentazione.py`). Nessuna porta ha il modo «solo avviso».
Uso: python -m tools.doc_obbligatoria [base]              (base predefinita: origin/main)
     python -m tools.doc_obbligatoria --richiesta <base>  (il passo di ci.yml, dentro una richiesta di unione)
Esito 1 se manca qualcosa, o se git non sa dire che cosa è cambiato.

Nella copia pubblica le pagine tecniche non viaggiano e la base è un'altra: lì il conto non si può rifare. Lo fa chi
manda il lavoro, sul progetto privato, e lo scrive nell'ultima riga del commit («Guide mancanti: …», vedi `segno`).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ESTENSIONI = (".py", ".js", ".sh")
ESCLUSI = ("tests/", "docs/", "runs/", "work/", "tools/hooks/")
# la base arriva dalla riga di comando e finisce negli argomenti di git: niente trattino iniziale, niente «..» (Sonar S8705)
BASE_VALIDA = re.compile(r"[A-Za-z0-9_][\w./-]{0,99}")


def e_codice(percorso: str) -> bool:
    return percorso.endswith(ESTENSIONI) and not percorso.startswith(ESCLUSI)


GUIDE = {
    "tecnica": ("docs/ARCHITETTURA.md", "docs/architettura/",
                "la documentazione tecnica (docs/ARCHITETTURA.md o docs/architettura/)"),
    "semplice": ("docs/GUIDA_SEMPLICE.md", "docs/guida/",
                 "la guida in parole semplici (docs/GUIDA_SEMPLICE.md o docs/guida/)"),
}
NESSUNA = "nessuna"
SEGNO = "Guide mancanti: "
NON_LETTO = "Non riesco a leggere quali file sono cambiati: nel dubbio la documentazione vale come mancante."


def guide_mancanti(file_cambiati) -> list[str]:
    """Quali delle due guide mancano («tecnica», «semplice»); lista vuota se il codice non cambia o ci sono tutte e due."""
    file_cambiati = list(file_cambiati)
    if not any(e_codice(f) for f in file_cambiati):
        return []
    return [nome for nome, (pagina, cartella, _) in GUIDE.items()
            if not any(f == pagina or f.startswith(cartella) for f in file_cambiati)]


def frase(mancanti: list[str]) -> str:
    """Che cosa manca, in parole semplici."""
    return ("Il codice è cambiato ma manca la documentazione: aggiorna "
            + " e ".join(GUIDE[nome][2] for nome in mancanti) + ".")


def manca_documentazione(file_cambiati) -> list[str]:
    """Le frasi di ciò che manca; lista vuota se non c'è codice cambiato o i documenti ci sono."""
    mancanti = guide_mancanti(file_cambiati)
    return [frase(mancanti)] if mancanti else []


def segno(mancanti: list[str]) -> str:
    """Le guide mancanti in una parola sola, per la copia pubblica: «nessuna», «tecnica», «semplice», «tecnica,semplice»."""
    return ",".join(mancanti) or NESSUNA


SEGNI = tuple(map(segno, ([], ["tecnica"], ["semplice"], ["tecnica", "semplice"])))


def leggi_segno(messaggio: str) -> str | None:
    """Il segno nell'ultima riga del messaggio di un commit della copia pubblica; None se non c'è.

    La prima riga è il titolo, che è una frase libera: lì il segno non vale."""
    righe = messaggio.strip().splitlines()[1:]
    valore = righe[-1].removeprefix(SEGNO) if righe and righe[-1].startswith(SEGNO) else None
    return valore if valore in SEGNI else None


def _git(argomenti: list[str], cwd: str | None = None) -> str | None:
    """L'uscita di git, o None se non risponde."""
    from tools import workspace  # solo quando serve: i guardiani di Claude caricano questo modulo a ogni comando

    try:
        esito = workspace.lancia_git(Path(cwd or "."), *argomenti, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    return esito.stdout if esito.returncode == 0 else None


def leggi_cambiati(base: str, cwd: str | None = None) -> list[str] | None:
    """File cambiati da `base` a HEAD; None se git non risponde o la base non è valida.

    Un file spostato conta con il nome vecchio e con quello nuovo, e i nomi con gli accenti arrivano interi."""
    if not isinstance(base, str) or not BASE_VALIDA.fullmatch(base) or ".." in base:
        return None
    uscita = _git(["diff", "--name-only", "--no-renames", "-z", f"{base}...HEAD"], cwd)
    return None if uscita is None else [nome for nome in uscita.split("\0") if nome]


def file_cambiati_da(base: str, cwd: str | None = None) -> list[str]:
    """Come `leggi_cambiati`, ma lista vuota se git non risponde o la base non è valida."""
    return leggi_cambiati(base, cwd) or []


def controlla(base: str) -> int:
    """Esito 1, con la frase, se dal punto `base` il codice è cambiato senza le due guide (o non si riesce a saperlo)."""
    cambiati = leggi_cambiati(base)
    frasi = [NON_LETTO] if cambiati is None else manca_documentazione(cambiati)
    for riga in frasi:
        print(riga)
    return 1 if frasi else 0


def controlla_richiesta(base: str) -> int:
    """Il passo dei controlli automatici di una richiesta (.github/workflows/ci.yml), rosso se mancano le guide.

    Verso `sviluppo` (progetto privato) si guardano i file cambiati. Verso `main` arrivano due cose: la promozione, che
    porta lavori già controllati uno per uno, e i lavori della copia pubblica, che nel commit hanno il segno."""
    if os.environ.get("BASE_REF") != "main":
        return controlla(base)
    # HEAD è l'unione di prova di GitHub: il lavoro è il suo secondo genitore
    scritto = leggi_segno(_git(["log", "-1", "--format=%B", "HEAD^2"]) or "")
    if scritto is None:
        print("Guide: qui non c'è il segno di chi ha mandato il lavoro (promozione, o invio di prima dell'ordine S24).")
        return 0
    if scritto == NESSUNA:
        print("Guide: a posto.")
        return 0
    print(frase(scritto.split(",")))
    return 1


def main(argv: list[str]) -> int:
    if argv[1:2] == ["--richiesta"]:
        return controlla_richiesta(argv[2] if len(argv) > 2 else "")
    return controlla(argv[1] if len(argv) > 1 else "origin/main")


if __name__ == "__main__":
    sys.exit(main(sys.argv))
