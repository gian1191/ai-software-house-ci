import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path

from tools import land_checks


def run(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                   env={**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})


class LandChecksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        run(self.root, "init", "-q", "-b", "main")
        (self.root / "old.py").write_text("import re\nBAD = re.compile(r'(a+)+b')\n")
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "base")
        run(self.root, "checkout", "-q", "-b", "tema")
        self.cwd = os.getcwd()
        os.chdir(self.root)

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()

    def check(self, files: dict) -> tuple[int, str]:
        for name, text in files.items():
            (self.root / name).write_text(text)
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "tema")
        out = StringIO()
        with redirect_stdout(out):
            code = land_checks.main("main")
        return code, out.getvalue()

    def test_clean_diff_passes_even_if_old_code_has_problems(self):
        code, out = self.check({"new.py": "x = 1\n", "run.sh": "if [[ -n $1 ]]; then echo ok; fi\n"})
        self.assertEqual(code, 0, out)

    def test_new_problems_block_and_are_explained_in_italian(self):
        code, out = self.check({
            "a.py": "import re\nP = re.compile(r'(x+)+y')\nU = 'http://api.esempio.org/v1'\nprint(nome_inesistente)\n",
            "b.py": "def f(self):\n    return open(self.path).read()\n",
            "c.sh": "if [ -n \"$1\" ]; then echo ok; fi\n",
        })
        self.assertEqual(code, 1)
        for expected in ("a.py:2", "lentissima", "a.py:3", "https://", "a.py:4", "b.py:2", "percorso", "c.sh:1", "[["):
            self.assertIn(expected, out)

    def test_local_http_and_guarded_paths_and_waiver_pass(self):
        code, out = self.check({"ok.py": (
            "A = 'http://localhost:8000/x'\n"
            "B = 'http://127.0.0.1/y'\n"
            "def f(self, root):\n"
            "    return (root / self.path).resolve().read_text()\n"
            "C = 'http://vecchio.esempio.org'  # land-ok\n")})
        self.assertEqual(code, 0, out)

    def test_argomento_di_comando_non_controllato_blocca(self):
        cattivo = "import subprocess\n\n\ndef f(rif):\n    return subprocess.run(['git', 'diff', rif])\n"
        code, out = self.check({"nuovo.py": cattivo})
        self.assertEqual(code, 1)
        self.assertIn("S8705", out)

    def test_argomento_validato_o_con_waiver_passa(self):
        valido = ("import re\nimport subprocess\n\n\ndef f(rif):\n    if not re.match(r'^[a-z]+$', rif):\n        raise ValueError(rif)\n"
                  "    return subprocess.run(['git', 'diff', rif])\n")
        waiver = "import subprocess\n\n\ndef g(rif):\n    return subprocess.run(['git', 'diff', rif])  # land-ok\n"
        code, out = self.check({"ok.py": valido, "ok2.py": waiver})
        self.assertEqual(code, 0, out)

    def test_type_error_on_added_line_blocks(self):
        code, out = self.check({"t.py": "def f(x: int) -> str:\n    return x\n"})
        self.assertEqual(code, 1)
        self.assertIn("t.py:2", out)
        self.assertIn("tipi", out)


if __name__ == "__main__":
    unittest.main()
