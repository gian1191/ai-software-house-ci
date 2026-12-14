"""G14: ogni programma della casa che lancia Node passa dalla funzione unica `ambiente_pulito.per_node`.

Node tiene una memoria dei programmi già letti nella cartella provvisoria e la prende per buona chiunque
l'abbia scritta. `per_node` gli dice di non usarla. Questa prova legge tutti i file `tools/**/*.py` e diventa
rossa se uno lancia Node (usa `subprocess` e scrive un comando che comincia con `"node"` o con
`shutil.which("node", …)`) senza che nello stesso file compaia `per_node`.
"""
# prova-di-regola
from __future__ import annotations

import ast
import shutil
import tempfile
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
FUNZIONE = "per_node"
# File che possono lanciare Node senza la funzione: nessuno. Chi aggiunge una voce scrive accanto il perché.
ECCEZIONI: set[str] = set()


def _e_which_node(nodo: ast.AST) -> bool:
    return (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute) and nodo.func.attr == "which"
            and isinstance(nodo.func.value, ast.Name) and nodo.func.value.id == "shutil" and bool(nodo.args)
            and isinstance(nodo.args[0], ast.Constant) and nodo.args[0].value == "node")


def _valori(nome: str, ambito: ast.AST) -> list[ast.AST]:
    """I valori dati al nome `nome` dentro la funzione (o il modulo) che contiene la chiamata."""
    return [n.value for n in ast.walk(ambito) if isinstance(n, ast.Assign)
            and any(isinstance(b, ast.Name) and b.id == nome for b in n.targets)]


def _e_node(nodo: ast.AST, ambito: ast.AST, profondita: int = 0) -> bool:
    """Vero se `nodo` è il programma node: il testo "node", shutil.which("node", …), un `or` fra i due, o un nome
    che dentro la stessa funzione riceve uno di questi."""
    if profondita > 3:
        return False
    if isinstance(nodo, ast.Constant):
        return nodo.value == "node"
    if isinstance(nodo, ast.BoolOp):
        return any(_e_node(v, ambito, profondita + 1) for v in nodo.values)
    if isinstance(nodo, ast.Name):
        return any(_e_node(v, ambito, profondita + 1) for v in _valori(nodo.id, ambito))
    return _e_which_node(nodo)


def _usa_subprocess(albero: ast.AST) -> bool:
    return any(isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "subprocess"
               for n in ast.walk(albero))


def lanci_di_node(testo: str) -> list[int]:
    """Le righe dei comandi che cominciano con node (una lista o tupla: `["node", …]`, `[shutil.which("node"), …]`)
    in un file che usa `subprocess`. Si guarda il comando ovunque sia scritto, non solo dentro `subprocess.run(…)`:
    spesso passa da una variabile o da una funzione di appoggio prima di arrivare a subprocess."""
    albero = ast.parse(testo)
    if not _usa_subprocess(albero):
        return []
    ambiti = [n for n in ast.walk(albero) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))] + [albero]
    return sorted({lista.lineno for ambito in ambiti for lista in ast.walk(ambito)
                   if isinstance(lista, (ast.List, ast.Tuple)) and lista.elts and _e_node(lista.elts[0], ambito)})


def senza_protezione(radice: Path) -> list[str]:
    """I file `tools/**/*.py` che lanciano Node e non nominano mai `per_node`, con le righe."""
    trovati = []
    for percorso in sorted((radice / "tools").rglob("*.py")):
        nome = percorso.relative_to(radice).as_posix()
        if nome in ECCEZIONI:
            continue
        testo = percorso.read_text(encoding="utf-8", errors="replace")
        righe = lanci_di_node(testo)
        if righe and FUNZIONE not in testo:
            trovati.append(f"{nome}: righe {', '.join(map(str, righe))}")
    return trovati


class TestNodeSempreProtetto(unittest.TestCase):
    def test_nessun_lancio_di_node_senza_la_funzione_unica(self):
        self.assertEqual(senza_protezione(RADICE), [],
                         "questi file lanciano Node senza ambiente_pulito.per_node (G14)")

    def test_i_lanci_che_conosciamo_sono_visti(self):
        # Se la prova smettesse di vedere i lanci veri, resterebbe verde per sempre senza controllare niente.
        for nome in ("tools/copertura_js.py", "tools/mutazioni_tutte.py", "tools/hooks/copertura_totale.py"):
            self.assertTrue(lanci_di_node((RADICE / nome).read_text(encoding="utf-8")), nome)

    def test_un_file_nuovo_senza_protezione_e_rosso_con_il_suo_nome(self):
        with tempfile.TemporaryDirectory() as d:
            copia = Path(d)
            shutil.copytree(RADICE / "tools", copia / "tools",
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules"))
            (copia / "tools" / "nuovo_lancio.py").write_text(
                'import subprocess\n\n\ndef via():\n    subprocess.run(["node", "x.js"])\n', encoding="utf-8")
            self.assertEqual(senza_protezione(copia), ["tools/nuovo_lancio.py: righe 5"])

    def test_forme_del_comando(self):
        casi = {
            'import subprocess\nsubprocess.run(["node", "x.js"])\n': [2],
            'import subprocess\nsubprocess.Popen(args=("node",))\n': [2],
            'import shutil, subprocess\nsubprocess.run([shutil.which("node", path="/b") or "node", "-v"])\n': [2],
            'import shutil, subprocess\n\n\ndef f():\n    n = shutil.which("node")\n    a = [n, "--test"]\n'
            '    subprocess.run(a)\n': [6],
            'import subprocess\n\n\ndef f(p):\n    return ["node", p]\n\n\ndef g():\n    subprocess.run(f(1))\n': [5],
            'import subprocess\nsubprocess.run(["python", "node"])\nsubprocess.run([])\nsubprocess.run(cmd)\n': [],
            'import subprocess\nsubprocess.run([x.node])\nsubprocess.run([shutil.which("python")])\n': [],
            'import os\nx = ["node", "a.js"]\nos.system("node")\n': [],
        }
        for testo, righe in casi.items():
            self.assertEqual(lanci_di_node(testo), righe, testo)

if __name__ == "__main__":
    unittest.main()
