"""Una novità non deve rompere ciò che c'è già in main. Tre controlli sul diff rispetto al ramo base:

  1. cose tolte: un nome (funzione, classe, metodo, valore, import) o un programma sparisce ma qualcuno lo usa ancora,
     anche in modo indiretto (tools/usi_simboli.py): nel dubbio blocca. Un dubbio, mai un uso certo, si chiude con
     `uso-controllato: modulo.nome <motivo>` in un commit;
  2. prove tolte: spariscono più prove (`def test_`) di quante ne arrivano, senza `test-prove-tolte: <motivo>` in un commit;
  3. dipendenti: per ogni file cambiato partono anche le prove dei file che lo importano.

    python -m tools.non_rompere [base]      # base predefinita: origin/main
Esce con 1 se c'è un problema (usato da tools/land_checks.py).
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from tools import ambiente_pulito, percorsi, usi_simboli

RIFERIMENTO = re.compile(r"^[\w./-]{1,100}$")
ESENZIONE_PROVE = re.compile(r"test-prove-tolte:\s*\S+")
MAX_DIPENDENTI = 40
MAX_BYTE = 1_000_000
PERCORSO_SCRIPT = re.compile(r"""["'>]((?:~|\$HOME|\$\{HOME\}|/)[^"'<>\n]*?\.(?:py|sh|command))(?=["'<])"""
                             r"""|((?:~|\$HOME|\$\{HOME\}|/Users)/[^\s"'<>;)]+\.(?:py|sh|command))""")


def _git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False, cwd=cwd).stdout


def simboli_tolti(vecchio: str, nuovo: str) -> dict[str, str]:
    """Nomi spariti da un sorgente, con il loro tipo. I metodi di una classe sparita non si ripetono."""
    prima, dopo = usi_simboli.definiti(vecchio) or {}, usi_simboli.definiti(nuovo) or {}
    tolti = {n: t for n, t in prima.items() if n not in dopo}
    return {n: t for n, t in tolti.items() if t != "metodo" or n.split(".")[0] not in tolti}


def prove_nette(vecchi: dict[str, str], nuovi: dict[str, str]) -> int:
    """Prove arrivate meno prove sparite (negativo = ne sono sparite)."""
    conta = lambda testo: len(re.findall(r"^\s*(?:async\s+)?def test_", testo, re.MULTILINE))  # noqa: E731
    return sum(conta(t) for t in nuovi.values()) - sum(conta(t) for t in vecchi.values())


def _file_python(cartella: Path) -> dict[str, str]:
    tutti = [*cartella.glob("tools/*.py"), *cartella.glob("*.py"), *cartella.glob("tests/*.py")]
    return {p.relative_to(cartella).as_posix(): p.read_text(encoding="utf-8", errors="replace") for p in tutti}


def _tutti_i_file(cartella: Path) -> dict[str, str]:
    """Ogni file di git in cui un nome può essere chiamato: anche hook, script, configurazioni e sottocartelle."""
    percorsi = [r for r in _git("ls-files", "-z", cwd=cartella).split("\0") if r and usi_simboli.leggibile(r)]
    return {r: (cartella / r).read_text(encoding="utf-8", errors="replace") for r in percorsi
            if (cartella / r).is_file()}


def _radice_principale(cartella: Path) -> Path:
    """La cartella principale del repo (da un worktree, `runs/` sta lì)."""
    comune = _git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cartella).strip()
    return Path(comune).parent if comune else cartella


def _script_citati(testo: str, casa: Path) -> list[Path]:
    """Percorsi di programmi scritti in un avvio automatico o in uno script (anche con spazi, `~` o `$HOME`)."""
    trovati = [m.group(1) or m.group(2) for m in PERCORSO_SCRIPT.finditer(testo)]
    return [Path(re.sub(r"^(~|\$HOME|\$\{HOME\})", str(casa), t)) for t in trovati]


def _da_leggere(percorso: Path, casa: Path, radice: Path) -> bool:
    """Solo roba di casa; del repo solo `runs/` (il resto è già in git o è una copia vecchia in `work/`)."""
    if "skills-sorgenti" in percorso.parts or ".venv" in percorso.parts or not percorso.is_relative_to(casa):
        return False
    if percorso.is_relative_to(radice) and not percorso.is_relative_to(radice / "runs"):
        return False
    return percorso.is_file() and percorso.stat().st_size <= MAX_BYTE


def _fuori_dal_repo(casa: Path, radice: Path) -> dict[str, str]:
    """Chi chiama il repo senza starci dentro: avvii automatici del Mac, hook personali, gli script che questi
    lanciano (e quelli che quelli lanciano), gli script di `runs/` e di `~/.house-notify`."""
    da_vedere = [*casa.glob("Library/LaunchAgents/*.plist"), casa / ".claude" / "settings.json"]
    for cartella in (radice / "runs" / "avvisi", percorsi.cartella_ordini(radice / "runs"), casa / ".house-notify",
                     *casa.glob(".house-notify/*/")):
        da_vedere += [p for e in ("*.py", "*.sh", "*.command") for p in cartella.glob(e)]
    letti: dict[str, str] = {}
    while da_vedere:
        percorso = da_vedere.pop()
        if str(percorso) in letti or not _da_leggere(percorso, casa, radice):
            continue
        letti[str(percorso)] = percorso.read_text(encoding="utf-8", errors="replace")
        da_vedere += _script_citati(letti[str(percorso)], casa)
    return letti


def _esentato(percorso: str, nome: str, messaggi: str) -> bool:
    chiave = re.escape(f"{Path(percorso).stem}.{nome}")
    return re.search(rf"uso-controllato:[ \t]*{chiave}[ \t]+\S+", messaggi) is not None


def _riga_uso(percorso: str, nome: str, trovati: list[usi_simboli.Uso]) -> str:
    dove = "; ".join(f"{u.file} {u.motivo}" for u in trovati[:3])
    altri = f" (e altri {len(trovati) - 3})" if len(trovati) > 3 else ""
    if trovati[0].livello == usi_simboli.CERTO:
        return f"{percorso}: `{nome}` è stato tolto ma lo usano ancora: {dove}{altri}"
    return (f"{percorso}: `{nome}` è stato tolto e NON sono sicuro che non serva: {dove}{altri}. Controlla: se serve "
            f"rimettilo, se non serve scrivi `uso-controllato: {Path(percorso).stem}.{nome} <motivo>` in un commit")


def _nomi_ancora_usati(percorso: str, vecchio: str, file: dict[str, str], messaggi: str) -> list[str]:
    nuovo = file.get(percorso, "")
    if usi_simboli.definiti(nuovo) is None:
        return [f"{percorso}: non riesco a leggerlo (errore di sintassi), quindi non so cosa è stato tolto"]
    out: list[str] = []
    for nome, tipo in sorted(simboli_tolti(vecchio, nuovo).items()):
        trovati = usi_simboli.usi(nome, tipo, percorso, file)
        if trovati and not (trovati[0].livello == usi_simboli.DUBBIO and _esentato(percorso, nome, messaggi)):
            out.append(_riga_uso(percorso, nome, trovati))
    return out


def _cose_tolte(base: str, cartella: Path, messaggi: str, casa: Path) -> list[str]:
    righe = _git("diff", "--name-status", "--no-renames", "--diff-filter=MD", f"{base}...HEAD", cwd=cartella).splitlines()
    out: list[str] = []
    if not righe:
        return out
    file = {**_tutti_i_file(cartella), **_fuori_dal_repo(casa, _radice_principale(cartella))}
    for stato, percorso in (r.split("\t", 1) for r in righe if r):
        if percorso.startswith("tests/") or not usi_simboli.leggibile(percorso):
            continue
        if stato == "D" and percorso.endswith((".py", ".sh", ".command")):
            chi = usi_simboli.richiami_file(percorso, file)
            if chi:
                out.append(f"{percorso}: il file è stato cancellato ma lo chiamano ancora {', '.join(chi[:3])}")
        if percorso.endswith(".py"):
            vecchio = _git("show", f"{base}:{percorso}", cwd=cartella)
            out += _nomi_ancora_usati(percorso, vecchio, file, messaggi)
    return out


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


def problemi(base: str, cartella: Path | None = None, casa: Path | None = None) -> list[str]:
    cartella = cartella or Path.cwd()
    cambiati = [r for r in _git("diff", "--name-only", "--diff-filter=AMD", f"{base}...HEAD", cwd=cartella).splitlines() if r]
    messaggi = _git("log", "--format=%B", f"{base}..HEAD", cwd=cartella)
    file_python = _file_python(cartella)
    out = _cose_tolte(base, cartella, messaggi, casa or Path.home())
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
        if ambiente_pulito.lancia_coperto([sys.executable, "-m", "unittest", *[f"tests.{m}" for m in moduli]]) != 0:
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
