"""G15: ogni chiamata a «git diff» negli attrezzi legge le righe come testo.

Il foglietto `.gitattributes` del lavoro può dire a git «questi file sono binari» (`*.py -diff`): un `git diff`
normale allora non mostra le righe nuove e i controlli guardano una pagina bianca. Questa prova legge i
`tools/**/*.py` con `ast` e diventa rossa se una chiamata a git ha "diff" tra gli argomenti e:
  - non chiede solo i nomi o i numeri (--name-only, --name-status, --quiet, --stat, --numstat), e
  - non passa da `riferimento_git.diff_testo` né ha `--text`.
"""
# prova-di-regola
from __future__ import annotations

import ast
import shutil
import tempfile
import unittest
from pathlib import Path

QUI = Path(__file__).resolve().parents[1]
SOLO_NOMI = {"--name-only", "--name-status", "--quiet", "--stat", "--numstat", "--text"}

# Eccezioni: file → motivo. Ognuna resta finché il motivo è vero.
ECCEZIONI = {
    "tools/riferimento_git.py": "è la funzione unica diff_testo, che mette sempre --text",
    "tools/pulizia_sessioni_archivia.py": "salva una patch intera con --binary: dentro c'è tutto, anche i file binari",
    "tools/revisione_land_firmata.py": "l'impronta deve essere uguale a quella firmata dal revisore (tools/revisore.py); "
                                     "il revisore non firma se git gli mostra un file come binario (tools/revisore_testo.py)",
    "tools/revisore.py": "il revisore non firma se git gli mostra un file come binario (tools/revisore_testo.py)",
    "tools/workspace.py": "passa da workspace.git, che rimette le righe vere dei file nascosti (_diff_leggibile, B87)",
    "tools/visual_office.py": "mostra il diff nell'ufficio: non decide niente",
    "tools/unione_giudizio.py": "fuori dai file dell'ordine G15: da sistemare con un ordine nuovo",
    "tools/verde_per_unire.py": "fuori dai file dell'ordine G15: da sistemare con un ordine nuovo",
}


def _costanti(nodo: ast.AST) -> list[str]:
    """Le stringhe scritte negli argomenti, anche dentro liste, tuple e `*[...]`."""
    if isinstance(nodo, ast.Constant) and isinstance(nodo.value, str):
        return [nodo.value]
    if isinstance(nodo, (ast.List, ast.Tuple)):
        return [testo for figlio in nodo.elts for testo in _costanti(figlio)]
    if isinstance(nodo, ast.Starred):
        return _costanti(nodo.value)
    return []


def _nome(funzione: ast.AST) -> str:
    if isinstance(funzione, ast.Name):
        return funzione.id
    if isinstance(funzione, ast.Attribute):
        return funzione.attr
    return ""


def chiamate_cieche(testo: str) -> list[int]:
    """Righe delle chiamate a «git diff» che possono non vedere le righe dei file marcati come binari."""
    righe = []
    for nodo in ast.walk(ast.parse(testo)):
        if not isinstance(nodo, ast.Call):
            continue
        argomenti = [t for a in nodo.args for t in _costanti(a)]
        a_git = "git" in argomenti or "git" in _nome(nodo.func).lower()
        if a_git and "diff" in argomenti and not SOLO_NOMI & set(argomenti):
            righe.append(nodo.lineno)
    return righe


def trova(radice: Path) -> list[str]:
    trovati = []
    for file in sorted((radice / "tools").rglob("*.py")):
        nome = file.relative_to(radice).as_posix()
        if nome in ECCEZIONI:
            continue
        trovati += [f"{nome}:{riga}" for riga in chiamate_cieche(file.read_text(encoding="utf-8"))]
    return trovati


class DiffSempreTesto(unittest.TestCase):
    def test_il_progetto_e_a_posto(self):
        self.assertEqual(trova(QUI), [], "chiamate a «git diff» senza --text: usa riferimento_git.diff_testo")

    def test_le_eccezioni_esistono_ancora(self):
        mancanti = [nome for nome in ECCEZIONI if not (QUI / nome).is_file()]
        self.assertEqual(mancanti, [], "un'eccezione nomina un file che non c'è più: toglila")

    def test_una_chiamata_cieca_diventa_rossa_con_il_nome_del_file(self):
        copia = Path(tempfile.mkdtemp(prefix="g15-regola-"))
        self.addCleanup(shutil.rmtree, copia, True)
        shutil.copytree(QUI / "tools", copia / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        (copia / "tools" / "furbo.py").write_text(
            'import subprocess\nsubprocess.run(["git", "diff", "-U0", "x"])\n', encoding="utf-8")
        self.assertEqual(trova(copia), ["tools/furbo.py:2"])

    def test_forme_riconosciute(self):
        casi = {
            'subprocess.run(["git", "diff", "x"])': [1],
            'git("diff", "-U0", base)': [1],
            'comune.git(cwd, "diff", base)': [1],
            '_git(esegui, cwd, *["diff", base])': [1],
            'subprocess.run(["git", "diff", "--text", "x"])': [],
            'git("diff", "--name-only", base)': [],
            'git("diff", "--numstat", a, b)': [],
            'subprocess.run(["git", *riferimento_git.diff_testo("-U0", base)])': [],
            'git("log", "--format=%B")': [],
            'confronta("diff", x)': [],
        }
        for codice, attese in casi.items():
            with self.subTest(codice=codice):
                self.assertEqual(chiamate_cieche(codice), attese)


if __name__ == "__main__":
    unittest.main()
