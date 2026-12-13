"""G15: il controllo del registro delle novità conta le righe nuove anche se il foglietto dice «binario».

Git vero: un «origin/main» finto in un progetto con `*.md -diff` nel foglietto `.gitattributes`.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "hooks"))
import registro_novita  # noqa: E402

REGISTRO = "docs/architettura/07-novita-reverse-e-controlli.md"
AMBIENTE_GIT = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}


def run(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env={**os.environ, **AMBIENTE_GIT})


class RegistroNascosto(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        run(self.root, "init", "-q", "-b", "main")
        (self.root / "docs" / "architettura").mkdir(parents=True)
        (self.root / REGISTRO).write_text("# Novità\n")
        (self.root / ".gitattributes").write_text("*.md -diff\n")
        (self.root / "tools").mkdir()
        (self.root / "tools" / "a.py").write_text("A = 1\n")
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "base")
        run(self.root, "update-ref", "refs/remotes/origin/main", "HEAD")
        run(self.root, "checkout", "-q", "-b", "tema")
        (self.root / "tools" / "a.py").write_text("A = 2\n")

    def evento(self) -> tuple | None:
        run(self.root, "add", "-A")
        run(self.root, "commit", "-qm", "lavoro")
        with mock.patch.dict(os.environ, {"RAMO_BASE": "main"}):
            return registro_novita.da_evento({"tool_input": {"command": "tools/session_sync.sh land x"},
                                              "cwd": str(self.root)})

    def test_riga_nel_registro_vista_anche_se_il_foglietto_dice_binario(self):
        (self.root / REGISTRO).write_text("# Novità\n- una riga nuova\n")
        self.assertIsNone(self.evento())

    def test_senza_riga_nel_registro_si_blocca(self):
        esito = self.evento()
        self.assertEqual(esito[0], "blocca")


if __name__ == "__main__":
    unittest.main()
