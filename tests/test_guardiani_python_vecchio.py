# prova-di-regola
"""I guardiani si caricano anche con un Python vecchio (sul Mac quello di sistema è il 3.9).

Un'annotazione scritta `str | None` senza `from __future__ import annotations` fa cadere il file al caricamento
con Python 3.9, e un guardiano che cade lascia passare tutto. `test_hook_come_processo` lo vede solo dove c'è un
Python vecchio: questa prova legge il testo dei file, quindi è rossa su ogni computer.

Controlla i file di tools/hooks/ e i moduli di tools/ che quei file importano: un livello solo (gli import
di quei moduli non sono seguiti).
"""
import ast
import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]

# File protetti dove restano solo `list[...]`/`dict[...]`, che il 3.9 capisce: si correggono con il sì di Titolare.
# Una `|` è rossa anche qui.
PROTETTI_IN_ATTESA = {"tools/hooks/registro_novita.py"}


def _albero(file):
    return ast.parse(file.read_text(encoding="utf-8"), filename=str(file))


def _moduli_importati(radice, albero):
    nomi = []
    for nodo in ast.walk(albero):
        if isinstance(nodo, ast.Import):
            nomi += [a.name for a in nodo.names]
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            nomi += [nodo.module] + [f"{nodo.module}.{a.name}" for a in nodo.names]
    file = (radice.joinpath(*nome.split(".")).with_suffix(".py") for nome in nomi if nome.startswith("tools."))
    return {f for f in file if f.is_file()}


def file_da_controllare(radice):
    guardiani = set((radice / "tools" / "hooks").glob("*.py"))
    importati = set()
    for file in guardiani:
        importati |= _moduli_importati(radice, _albero(file))
    return sorted(guardiani | importati)


def _annotazioni(albero):
    for nodo in ast.walk(albero):
        if isinstance(nodo, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = nodo.args
            for arg in (*a.posonlyargs, *a.args, a.vararg, *a.kwonlyargs, a.kwarg):
                if arg is not None and arg.annotation is not None:
                    yield arg.annotation
            if nodo.returns is not None:
                yield nodo.returns
        elif isinstance(nodo, ast.AnnAssign):
            yield nodo.annotation


def _forma_nuova(nodo):
    if isinstance(nodo, ast.BinOp) and isinstance(nodo.op, ast.BitOr):
        return "|"
    if isinstance(nodo, ast.Subscript) and isinstance(nodo.value, ast.Name) and nodo.value.id in ("list", "dict"):
        return f"{nodo.value.id}[...]"
    return None


def righe_nuove(file):
    """[(riga, forma)] delle annotazioni che il file non può scrivere senza `from __future__ import annotations`."""
    albero = _albero(file)
    if any(isinstance(n, ast.ImportFrom) and n.module == "__future__" and any(a.name == "annotations" for a in n.names)
           for n in albero.body):
        return []
    return sorted({(nodo.lineno, forma) for annotazione in _annotazioni(albero)
                   for nodo in ast.walk(annotazione) if (forma := _forma_nuova(nodo))})


def errori(radice):
    trovati = []
    for file in file_da_controllare(radice):
        nome = file.relative_to(radice).as_posix()
        for riga, forma in righe_nuove(file):
            if forma == "|" or nome not in PROTETTI_IN_ATTESA:
                trovati.append(f"{nome}:{riga} usa {forma} senza «from __future__ import annotations»")
    return trovati


class GuardianiConPythonVecchio(unittest.TestCase):
    def test_guardiani_e_moduli_importati(self):
        self.assertEqual(errori(RADICE), [])

    def test_si_controllano_guardiani_e_moduli_importati(self):
        nomi = {f.relative_to(RADICE).as_posix() for f in file_da_controllare(RADICE)}
        self.assertIn("tools/hooks/registro_novita.py", nomi)
        self.assertIn("tools/riferimento_git.py", nomi)

    def test_nomina_file_e_riga_in_un_progetto_finto(self):
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            (radice / "tools" / "hooks").mkdir(parents=True)
            (radice / "tools" / "hooks" / "guardia.py").write_text(
                "from tools import uno\nimport tools.due\nfrom tools.tre import x\n", encoding="utf-8")
            (radice / "tools" / "uno.py").write_text("def f(a: str) -> str | None:\n    pass\n", encoding="utf-8")
            (radice / "tools" / "due.py").write_text("x: list[str] = []\n", encoding="utf-8")
            (radice / "tools" / "tre.py").write_text(
                "from __future__ import annotations\n\ndef x(*a: int | str, **k: dict[str, int]): pass\n",
                encoding="utf-8")
            trovati = errori(radice)
        self.assertEqual([e.split(" senza ")[0] for e in trovati],
                         ["tools/due.py:1 usa list[...]", "tools/uno.py:1 usa |"])


if __name__ == "__main__":
    unittest.main()
