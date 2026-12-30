"""Il 100% vero per i lavori di sole prove: le righe nuove dei fogli in tests/ devono essere state eseguite nel giro.

Sonar non misura mai la copertura dei file di prova: per un lavoro che cambia solo quelli scrive «0.0%», che vuol dire
«niente da misurare». Qui quelle righe si contano davvero, con i dati della stessa suite del giro pubblico.
Il lavoro è «di sole prove» se aggiunge o cambia solo file .py in tests/. Per ogni altro lavoro il 100% resta quello
di Sonar: qui il conto si stampa ma non ferma. Una prova saltata nel giro non esegue le sue righe: contano come scoperte.

Uso, dopo `python -m coverage run …`: python -m tools.copertura_prove --base <commit>
Esito 1 se un lavoro di sole prove ha righe nuove non eseguite, o se non c'è niente da misurare.
"""
from __future__ import annotations

import sys
from pathlib import Path

from coverage import CoverageData, CoverageException
from coverage.parser import PythonParser

from tools import copertura_righe_nuove, riferimento_git, workspace

AVVIO = 'if __name__ == "__main__":'
LANCIO = "unittest.main()"


class NonMisurato(RuntimeError):
    """Il conto non si può fare: vale come rosso, mai come 100%."""


def _git(*argomenti: str) -> str:
    r = workspace.lancia_git(Path.cwd(), *argomenti, text=True, errors="replace")
    if r.returncode != 0:
        raise NonMisurato(f"git {argomenti[0]} non risponde: {r.stderr.strip()}")
    return r.stdout


def file_cambiati(base: str) -> list[tuple[str, str]]:
    """(lettera di git, percorso) di ogni file cambiato da `base`: A nuovo, M cambiato, D tolto, T altro tipo."""
    pezzi = _git("diff", "--name-status", "--no-renames", "-z", riferimento_git.sicuro(base), "HEAD").split("\0")
    return list(zip(pezzi[::2], pezzi[1::2]))


def solo_prove(cambiati: list[tuple[str, str]]) -> bool:
    """Vero se il lavoro aggiunge o cambia soltanto file .py in tests/. Un foglio tolto non è «solo prove»."""
    return bool(cambiati) and all(
        lettera in ("A", "M") and nome.startswith("tests/") and nome.endswith(".py") for lettera, nome in cambiati)


def _dati(cartella: Path) -> CoverageData:
    """I dati scritti dalla suite. Si leggono e basta: aprire una misura nuova cambierebbe quella in corso."""
    dati = CoverageData(str(cartella / ".coverage"))
    dati.read()
    if not dati.measured_files():
        raise NonMisurato("mancano i dati della suite")
    return dati


def _lettura(testo: str) -> PythonParser:
    """Quali righe si possono eseguire. Senza esclusioni: un «pragma: no cover» non può nascondere una riga."""
    lettura = PythonParser(text=testo)
    lettura.parse_source()
    return lettura


def _riga_di_avvio(righe: list[str], numero: int) -> bool:
    """La sola riga che nel giro non può partire: «unittest.main()» subito sotto «if __name__ == "__main__":»."""
    return numero > 1 and righe[numero - 1].strip() == LANCIO and righe[numero - 2] == AVVIO


def conta(nuove: dict[str, set[int]], cartella: Path) -> tuple[int, list[str]]:
    """(righe nuove che si possono eseguire, elenco «file:riga» di quelle mai eseguite)."""
    totale, scoperte = 0, []
    dati = _dati(cartella)
    for nome, numeri in sorted(nuove.items()):
        testo = (cartella / nome).read_text(encoding="utf-8")
        lettura, righe = _lettura(testo), testo.splitlines()
        eseguite = lettura.translate_lines(dati.lines(nome) or [])
        # un comando scritto su più righe vale per la sua prima riga, anche quando è cambiata una delle altre
        comandi = lettura.first_lines(numeri).intersection(lettura.statements)
        contate = {n for n in comandi if not _riga_di_avvio(righe, n)}
        totale += len(contate)
        scoperte += [f"{nome}:{n}" for n in sorted(contate - eseguite)]
    return totale, scoperte


def esito(base: str, cartella: Path) -> int:
    solo = solo_prove(file_cambiati(base))
    diff = _git(*riferimento_git.diff_testo("-U0", "--no-renames", riferimento_git.sicuro(base), "HEAD", "--", "tests/*.py"))
    totale, scoperte = conta(copertura_righe_nuove.righe_nuove(diff), cartella)
    if not totale:
        print("Copertura delle prove: nessuna riga nuova da misurare.")
        return 1 if solo else 0
    valore = (totale - len(scoperte)) * 100 / totale
    # troncato, mai arrotondato: 99,96% non deve sembrare 100%
    print(f"Copertura delle prove: {int(valore * 10) / 10:.1f}% ({totale - len(scoperte)} su {totale} righe nuove eseguite).")
    for voce in scoperte[:50]:
        print(f"  mai eseguita nel giro: {voce}")
    if not solo:
        print("Il lavoro non è di sole prove: il 100% che conta è quello di Sonar.")
        return 0
    return 1 if scoperte else 0


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] != "--base":
        print("Uso: python -m tools.copertura_prove --base <commit>")
        return 2
    try:
        return esito(argv[1], Path.cwd())
    except (NonMisurato, CoverageException, OSError, ValueError) as errore:
        print(f"Copertura delle prove: non misurata ({errore}).")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
