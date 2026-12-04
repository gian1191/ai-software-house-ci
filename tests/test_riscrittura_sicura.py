"""Cinque difese per i modelli gratuiti che riscrivono file (sessione 235441)."""
import unittest
from pathlib import Path

from tools import riscrittura_sicura as r, workspace

RADICE = Path(__file__).resolve().parent.parent

DOPPIO = "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n"


class Doppioni(unittest.TestCase):
    def test_classe_doppia(self):
        self.assertEqual(r.doppioni(DOPPIO), ["«T» è definito più volte nel file"])

    def test_metodo_doppio_nella_classe(self):
        self.assertTrue(r.doppioni("class A:\n    def f(self): pass\n    def f(self): pass\n"))

    def test_setter_e_overload_non_sono_doppioni(self):
        self.assertEqual(r.doppioni("class A:\n    @property\n    def x(self): return 1\n    @x.setter\n    def x(self, v): pass\n"), [])

    def test_file_pulito(self):
        self.assertEqual(r.doppioni("def a(): pass\ndef b(): pass\n"), [])

    def test_sintassi_rotta_non_esplode(self):
        self.assertEqual(r.doppioni("def (:"), [])


class Import(unittest.TestCase):
    def test_shutil_non_importato(self):
        self.assertEqual(r.import_mancanti('X = shutil.which("node")\n'), ["shutil"])

    def test_shutil_importato(self):
        self.assertEqual(r.import_mancanti('import shutil\nX = shutil.which("node")\n'), [])

    def test_nome_locale_non_e_modulo(self):
        self.assertEqual(r.import_mancanti("def f(json):\n    return json\n"), [])

    def test_import_persi(self):
        vecchio = "import os\nimport shutil\nimport sys\n"
        nuovo = "import os\nprint(shutil.which('x'), sys.argv)\n"
        self.assertEqual(r.import_persi(vecchio, nuovo), ["shutil", "sys"])

    def test_import_tolto_e_non_usato_va_bene(self):
        self.assertEqual(r.import_persi("import os\n", "x = 1\n"), [])


class Dimensione(unittest.TestCase):
    def test_test_troppo_lungo(self):
        self.assertIn("righe", r.troppo_lungo("tests/test_a.py", "x\n" * 301))

    def test_codice_lungo_non_e_un_test(self):
        self.assertEqual(r.troppo_lungo("tools/a.py", "x\n" * 900), "")

    def test_file_test_senza_prove(self):
        self.assertTrue(r.senza_prove("tests/test_a.py", "import os\n"))

    def test_problemi_file_esistente_ignora_lunghezza(self):
        lungo = "def test_a(): pass\n" + "x = 1\n" * 400
        self.assertEqual(r.problemi_testo("tests/test_a.py", lungo, nuovo=False), [])
        self.assertTrue(r.problemi_testo("tests/test_a.py", lungo, nuovo=True))

    def test_feedback_vuoto_senza_problemi(self):
        self.assertEqual(r.feedback([]), "")
        self.assertIn("PER INTERO", r.feedback(["x"]))


class Andamento(unittest.TestCase):
    def test_conta_mypy_e_ruff(self):
        testo = 'a.py:3: error: x  [no-redef]\nb.py:4: error: y  [list-item]\nF821 Undefined name `shutil`\n'
        self.assertEqual(r.conta_errori(testo), 3)

    def test_conta_test_falliti(self):
        self.assertEqual(r.conta_errori("FAIL: test_a (x)\nERROR: test_b (y)\n"), 2)

    def test_non_scende_cambiando_tipo(self):
        self.assertTrue(r.non_scende([2, 2, 3]))
        self.assertTrue(r.non_scende([3, 1, 1, 1]))

    def test_scende(self):
        self.assertFalse(r.non_scende([5, 3, 1]))

    def test_pochi_cicli(self):
        self.assertFalse(r.non_scende([1, 1]))

    def test_file_citati(self):
        self.assertEqual(r.file_citati("tests/test_x.py:3: error\n/Users/g/.venv/lib/site-packages/a.py:1\ntests/test_x.py:9"), ["tests/test_x.py"])


class ZeroTest(unittest.TestCase):
    def test_zero_test(self):
        self.assertTrue(r.nessun_test("Ran 0 tests in 0.000s\n\nNO TESTS RAN"))

    def test_test_normali(self):
        self.assertFalse(r.nessun_test("Ran 12 tests in 1s\n\nOK"))


class Riscrittura(unittest.TestCase):
    def test_istruzione_elenca_import_e_nomi(self):
        t = r.istruzione_riscrittura("import shutil\nclass A: pass\n", "tests/test_a.py")
        self.assertIn("shutil", t)
        self.assertIn("A", t)
        self.assertIn("UNA sola volta", t)

    def test_ripartenza_non_e_un_seguito(self):
        corrente = "import os\n\nclass A:\n    pass\n"
        self.assertTrue(r.e_ripartenza(corrente, "import os\nimport shutil\n\nclass A:\n    x = 1\n"))
        self.assertFalse(r.e_ripartenza(corrente, "class B:\n    pass\n"))

    def test_secondo_blocco_con_classe_gia_presente_sostituisce(self):
        """Il vero bug: il secondo blocco a SEARCH vuoto veniva aggiunto in coda e raddoppiava il file."""
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            wt = Path(d)
            prima = workspace.Edit("tests/test_n.py", "", "import os\n\nclass A:\n    def test_a(self):\n        pass\n")
            seconda = workspace.Edit("tests/test_n.py", "", "import os\nimport shutil\n\nclass A:\n    def test_a(self):\n        shutil.which('x')\n")
            workspace.apply_edits(wt, [prima, seconda], [])
            testo = (wt / "tests/test_n.py").read_text()
            self.assertEqual(testo.count("class A"), 1)
            self.assertIn("import shutil", testo)

    def test_secondo_blocco_nuovo_si_aggiunge_ancora(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            wt = Path(d)
            prima = workspace.Edit("m.py", "", "def a():\n    return 1\n")
            seconda = workspace.Edit("m.py", "", "\ndef b():\n    return 2\n")
            workspace.apply_edits(wt, [prima, seconda], [])
            testo = (wt / "m.py").read_text()
            self.assertIn("def a", testo)
            self.assertIn("def b", testo)


class Aggancio(unittest.TestCase):
    def test_orchestrator_usa_le_difese(self):
        src = (RADICE / "orchestrator.py").read_text(encoding="utf-8")
        for pezzo in ("riscrittura_sicura.problemi_testo", "riscrittura_sicura.non_scende",
                      "riscrittura_sicura.nessun_test", "riscrittura_sicura.istruzione_riscrittura"):
            self.assertIn(pezzo, src)

    def test_controllo_file_prima_dei_comandi_lunghi(self):
        src = (RADICE / "orchestrator.py").read_text(encoding="utf-8")
        self.assertLess(src.index("riscrittura_sicura.problemi_testo"), src.index("for name, (icon, label) in COMMAND_CHECKS.items()"))


if __name__ == "__main__":
    unittest.main()
