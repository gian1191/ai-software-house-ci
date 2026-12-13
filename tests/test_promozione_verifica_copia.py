"""G15 punto 6: la promozione prova tutti i file da promuovere, anche quelli con «export-ignore» nel foglietto.

Con `git archive` un file marcato `export-ignore` nel foglietto `.gitattributes` non arrivava nella copia
provata: una prova rossa (o un file senza prove) passava la promozione senza farsi vedere. Git vero.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import promozione_verifica

AMBIENTE_GIT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def run(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True,
                          env={**os.environ, **AMBIENTE_GIT}).stdout


class CopiaDellaPromozione(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        run(self.repo, "init", "-q", "-b", "main")
        file = {
            "tools/nuovo.py": "A = 1\n",
            "tests/test_rosso.py": "import unittest\nclass R(unittest.TestCase):\n    def test_r(self):\n        self.fail()\n",
            ".gitattributes": "tests/test_rosso.py export-ignore\ntools/nuovo.py export-ignore\n",
        }
        for nome, testo in file.items():
            (self.repo / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / nome).write_text(testo)
        run(self.repo, "add", "-A")
        run(self.repo, "commit", "-qm", "da promuovere")
        self.albero = run(self.repo, "rev-parse", "HEAD^{tree}").strip()

    def test_i_file_con_export_ignore_arrivano_nella_copia_provata(self):
        visti: list[str] = []

        def esegui(cmd, *a, **k):
            if "compileall" in cmd:  # la copia è pronta: si guarda cosa c'è e ci si ferma qui
                cartella = Path(cmd[-1])
                visti.extend(sorted(p.relative_to(cartella).as_posix() for p in cartella.rglob("*") if p.is_file()))
                return subprocess.CompletedProcess(cmd, 1, "fermo qui", "")
            return subprocess.run(cmd, *a, **k)

        esito = promozione_verifica.verifica(self.albero, self.repo, esegui, mirati=False)
        self.assertIn("fermo qui", esito)
        self.assertEqual(visti, [".gitattributes", "tests/test_rosso.py", "tools/nuovo.py"])
        self.assertEqual(run(self.repo, "status", "--porcelain"), "", "l'indice del progetto non si tocca")


if __name__ == "__main__":
    unittest.main()
