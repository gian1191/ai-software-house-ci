"""Una novità non deve rompere ciò che c'è già in main. Tre controlli sul diff rispetto al ramo base:

  1. simboli tolti: una funzione o classe di primo livello sparisce ma altri file la usano ancora;
  2. prove tolte: spariscono più prove (`def test_`) di quante ne arrivano, senza `test-prove-tolte: <motivo>` in un commit;
  3. dipendenti: per ogni file cambiato partono anche le prove dei file che lo importano.

    python -m tools.non_rompere [base]      # base predefinita: origin/main
Esce con 1 se c'è un problema (usato da tools/land_checks.py).
"""
from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

RIFERIMENTO = re.compile(r"^[\w./-]{1,100}$")
ESENZIONE_PROVE = re.compile(r"test-prove-tolte:\s*\S+")
MAX_DIPENDENTI = 40


def _git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False, cwd=cwd).stdout


def nomi_primo_livello(testo: str) -> set[str]:
    """Nomi pubblici (senza _) di funzioni e classi di primo livello."""
    try:
        albero = ast.parse(testo)
    except SyntaxError:
        return set()
    return {n.name for n in albero.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and not n.name.startswith("_")}


def simboli_tolti(vecchio: str, nuovo: str) -> set[str]:
    return nomi_primo_livello(vecchio) - nomi_primo_livello(nuovo)


def ancora_usati(nome: str, percorso: str, file_python: dict[str, str]) -> list[str]:
    """File (diversi da quello che li definiva) che nominano ancora il simbolo e anche il suo modulo.

    Senza il modulo la parola è un caso: «pronta» o «prossima» stanno in tanti testi che non c'entrano."""
    parola = re.compile(rf"\b{re.escape(nome)}\b")
    modulo = re.compile(rf"\b{re.escape(Path(percorso).stem)}\b")
    return sorted(p for p, testo in file_python.items()
                  if p != percorso and parola.search(testo) and modulo.search(testo))


def prove_nette(vecchi: dict[str, str], nuovi: dict[str, str]) -> int:
    """Prove arrivate meno prove sparite (negativo = ne sono sparite)."""
    conta = lambda testo: len(re.findall(r"^\s*(?:async\s+)?def test_", testo, re.MULTILINE))  # noqa: E731
    return sum(conta(t) for t in nuovi.values()) - sum(conta(t) for t in vecchi.values())


def _file_python(cartella: Path) -> dict[str, str]:
    tutti = [*cartella.glob("tools/*.py"), *cartella.glob("*.py"), *cartella.glob("tests/*.py")]
    return {p.relative_to(cartella).as_posix(): p.read_text(encoding="utf-8", errors="replace") for p in tutti}


def dipendenti(cambiati: list[str], file_python: dict[str, str]) -> list[str]:
    """Moduli di prova che nominano un file che importa uno dei file cambiati (un livello)."""
    prove = {p: t for p, t in file_python.items() if p.startswith("tests/")}
    trovati: set[str] = set()
    for percorso in cambiati:
        if not percorso.endswith(".py") or percorso.startswith("tests/"):
            continue
        nome = Path(percorso).stem
        importa = re.compile(rf"(?:from\s+tools\s+import\s+[^\n]*\b{re.escape(nome)}\b|(?:from|import)\s+tools\.{re.escape(nome)}\b"
                             rf"|^\s*(?:from|import)\s+{re.escape(nome)}\b)", re.MULTILINE)
        for altro, testo in file_python.items():
            if altro == percorso or altro.startswith("tests/") or not importa.search(testo):
                continue
            parola = re.compile(rf"\b{re.escape(Path(altro).stem)}\b")
            trovati.update(Path(p).stem for p, t in prove.items() if parola.search(t))
    return sorted(trovati)


def problemi(base: str, cartella: Path | None = None) -> list[str]:
    cartella = cartella or Path.cwd()
    cambiati = [r for r in _git("diff", "--name-only", "--diff-filter=AMD", f"{base}...HEAD", cwd=cartella).splitlines() if r]
    messaggi = _git("log", "--format=%B", f"{base}..HEAD", cwd=cartella)
    file_python = _file_python(cartella)
    out: list[str] = []
    for percorso in cambiati:
        if not percorso.endswith(".py") or percorso.startswith("tests/") or "/" in percorso.replace("tools/", "", 1):
            continue
        vecchio = _git("show", f"{base}:{percorso}", cwd=cartella)
        nuovo = file_python.get(percorso, "")
        for nome in sorted(simboli_tolti(vecchio, nuovo)):
            usi = ancora_usati(nome, percorso, file_python)
            if usi:
                out.append(f"{percorso}: `{nome}` è stato tolto ma lo usano ancora {', '.join(usi[:3])}")
    vecchi = {p: _git("show", f"{base}:{p}", cwd=cartella) for p in cambiati if p.startswith("tests/") and p.endswith(".py")}
    nuovi = {p: file_python.get(p, "") for p in vecchi}
    if prove_nette(vecchi, nuovi) < 0 and not ESENZIONE_PROVE.search(messaggi):
        out.append("spariscono più prove di quante ne arrivano (scrivi `test-prove-tolte: <motivo>` nel commit se è voluto)")
    return out


def prove_dipendenti(base: str, cartella: Path | None = None) -> list[str]:
    cartella = cartella or Path.cwd()
    cambiati = [r for r in _git("diff", "--name-only", "--diff-filter=AM", f"{base}...HEAD", cwd=cartella).splitlines() if r]
    return dipendenti(cambiati, _file_python(cartella))[:MAX_DIPENDENTI]


def main(base: str = "origin/main") -> int:
    if not RIFERIMENTO.match(base):
        print(f"riferimento non valido: {base}")
        return 2
    trovati = problemi(base)
    moduli = prove_dipendenti(base)
    if moduli:
        print(f"Prove dei file che dipendono da quelli cambiati: {len(moduli)}")
        if subprocess.run([sys.executable, "-m", "unittest", *[f"tests.{m}" for m in moduli]], check=False).returncode != 0:
            trovati.append("una prova di un file che dipende da quelli cambiati è rossa: la novità rompe qualcosa che c'era")
    if not trovati:
        print("Niente di già consolidato risulta rotto.")
        return 0
    print("Questa modifica rischia di rompere cose già in main:")
    for riga in trovati:
        print(f"  {riga}")
    return 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:2]))
