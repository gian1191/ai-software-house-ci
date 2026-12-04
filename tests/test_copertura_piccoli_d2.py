import io
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import api_reale_moduli, doc_obbligatoria, revisore_testo, riscrittura_sicura, smistatore_sessioni


class TestRevisoreTesto(unittest.TestCase):
    def test_vuoto_json_rotto_e_issues_non_lista(self):
        self.assertIsNone(revisore_testo.leggi_verdetto(""))
        self.assertIsNone(revisore_testo.leggi_verdetto("testo {non json} fine"))
        r = revisore_testo.leggi_verdetto('{"approved": true, "issues": "no"}')
        self.assertIsNotNone(r)


class TestRiscritturaSicura(unittest.TestCase):
    def test_testo_non_python_da_liste_vuote(self):
        rotto = "def (:\n"
        self.assertEqual(riscrittura_sicura.import_mancanti(rotto), [])
        self.assertEqual(riscrittura_sicura.import_alto_livello(rotto), set())
        self.assertEqual(riscrittura_sicura.import_persi("import os\n", rotto), [])

    def test_nome_dell_eccezione_conta_come_legato(self):
        testo = "try:\n    pass\nexcept OSError as shutil:\n    print(shutil)\n"
        self.assertEqual(riscrittura_sicura.import_mancanti(testo), [])


class TestSmistatore(unittest.TestCase):
    def test_fila_assente_e_ordine_non_trovato(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(smistatore_sessioni._nomi_in_fila(Path(d) / "manca.txt"), set())
            self.assertIsNone(smistatore_sessioni.percorso_ordine(Path(d), "nessuno"))


class TestApiRealeModuli(unittest.TestCase):
    def test_modulo_illeggibile_e_tetto_di_moduli(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "tools").mkdir()
            for n in ("a", "b"):
                (Path(d) / "tools" / f"{n}.py").write_text(f"def f_{n}(x):\n    return x\n")
            ordine = "usa tools/a.py e tools/b.py"
            self.assertIn("f_a", api_reale_moduli.api_citata(ordine, Path(d), massimo_moduli=1))
            self.assertNotIn("f_b", api_reale_moduli.api_citata(ordine, Path(d), massimo_moduli=1))
            with mock.patch.object(Path, "read_text", side_effect=OSError("no")):
                self.assertEqual(api_reale_moduli.api_citata(ordine, Path(d)), "")


class TestDocObbligatoria(unittest.TestCase):
    def test_git_si_rompe(self):
        with mock.patch.object(doc_obbligatoria.subprocess, "run", side_effect=OSError("git")):
            self.assertEqual(doc_obbligatoria.file_cambiati_da("origin/main"), [])

    def test_come_script(self):
        with mock.patch.object(sys, "argv", ["x"]), mock.patch("subprocess.run", side_effect=OSError("git")), \
                redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as c:
            runpy.run_module("tools.doc_obbligatoria", run_name="__main__")
        self.assertIn(c.exception.code, (0, 1))


if __name__ == "__main__":
    unittest.main()
