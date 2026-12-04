import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import doc_giro_settimanale


def commit(d, nome, file):
    p = Path(d, file); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(nome)
    for a in (("add", "."), ("commit", "-m", nome)):
        subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t", *a], cwd=d, check=True, capture_output=True)


def repo(n_codice, n_con_doc=0):
    d = tempfile.mkdtemp()
    subprocess.run(["git", "init", "-b", "main"], cwd=d, check=True, capture_output=True)
    for i in range(n_codice):
        commit(d, f"codice {i}", f"tools/m{i}.py")
    for i in range(n_con_doc):
        p = Path(d, "tools", f"d{i}.py"); p.parent.mkdir(exist_ok=True); p.write_text("x")
        Path(d, "docs", "architettura").mkdir(parents=True, exist_ok=True)
        Path(d, "docs", "architettura", f"{i}.md").write_text("x"); Path(d, "docs", "GUIDA_SEMPLICE.md").write_text(str(i))
        for a in (("add", "."), ("commit", "-m", f"con docs {i}")):
            subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t", *a], cwd=d, check=True, capture_output=True)
    return Path(d)


class GiroTest(unittest.TestCase):
    def test_quattro_commit_senza_documenti_scrivono_il_file(self):
        d = repo(4)
        self.assertEqual(len(doc_giro_settimanale.giro(d)), 4)
        self.assertIn("4 commit", (d / "runs" / "doc-in-ritardo.txt").read_text())

    def test_due_commit_non_scrivono(self):
        d = repo(2)
        doc_giro_settimanale.giro(d)
        self.assertFalse((d / "runs" / "doc-in-ritardo.txt").exists())

    def test_i_commit_con_documenti_non_contano_e_il_file_vecchio_sparisce(self):
        d = repo(1, n_con_doc=3)
        (d / "runs").mkdir(); (d / "runs" / "doc-in-ritardo.txt").write_text("vecchio")
        self.assertEqual(len(doc_giro_settimanale.giro(d)), 1)
        self.assertFalse((d / "runs" / "doc-in-ritardo.txt").exists())


if __name__ == "__main__":
    unittest.main()
