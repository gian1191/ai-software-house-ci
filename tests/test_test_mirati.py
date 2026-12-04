import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import test_mirati

CMD = ".venv/bin/python -m unittest discover -s tests"


def git(wt, *a):
    subprocess.run(["git", *a], cwd=wt, check=True, capture_output=True)


class TestMirati(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.wt = Path(self.dir.name)
        (self.wt / "tools").mkdir()
        (self.wt / "tests").mkdir()
        (self.wt / "tools" / "alfa.py").write_text("X = 1\n")
        (self.wt / "tools" / "beta.py").write_text("Y = 1\n")
        (self.wt / "tests" / "test_alfa.py").write_text("from tools import alfa\n")
        (self.wt / "tests" / "test_altro.py").write_text("import unittest\n")
        git(self.wt, "init", "-q")
        git(self.wt, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
        git(self.wt, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
        self.base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.wt, capture_output=True, text=True).stdout.strip()

    def tearDown(self):
        self.dir.cleanup()

    def commit(self):
        git(self.wt, "-c", "user.name=t", "-c", "user.email=t@t", "add", "-A")
        git(self.wt, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "c")

    def test_sorgente_con_test_che_lo_nomina(self):
        (self.wt / "tools" / "alfa.py").write_text("X = 2\n")
        self.commit()
        self.assertEqual(test_mirati.comando_mirato(CMD, self.wt, self.base),
                         ".venv/bin/python -m unittest tests.test_alfa")

    def test_file_di_test_cambiato(self):
        (self.wt / "tests" / "test_altro.py").write_text("import unittest\n# x\n")
        self.commit()
        self.assertIn("tests.test_altro", test_mirati.comando_mirato(CMD, self.wt, self.base))

    def test_sorgente_senza_test_vuole_la_suite_intera(self):
        (self.wt / "tools" / "beta.py").write_text("Y = 2\n")
        self.commit()
        self.assertIsNone(test_mirati.comando_mirato(CMD, self.wt, self.base))

    def test_file_non_python_vuole_la_suite_intera_ma_il_markdown_si_ignora(self):
        (self.wt / "dati.json").write_text("{}")
        self.commit()
        self.assertIsNone(test_mirati.comando_mirato(CMD, self.wt, self.base))

    def test_senza_suite_precedente_o_comando_sconosciuto(self):
        self.assertIsNone(test_mirati.comando_mirato(CMD, self.wt, None))
        self.assertIsNone(test_mirati.comando_mirato("npm test", self.wt, self.base))

    def test_riferimento_git_che_sembra_un_opzione_viene_rifiutato(self):
        for cattivo in ("--output=/tmp/x", "-p", "abc; rm -rf /", "a b", ""):
            self.assertIsNone(test_mirati.comando_mirato(CMD, self.wt, cattivo))
        with self.assertRaises(ValueError):
            test_mirati.file_cambiati(self.wt, "--output=/tmp/x")


if __name__ == "__main__":
    unittest.main()
