import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import doc_obbligatoria


class DocObbligatoriaTest(unittest.TestCase):
    def test_solo_codice_manca_tutto(self):
        frasi = doc_obbligatoria.manca_documentazione(["tools/x.py"])
        self.assertEqual(len(frasi), 1)
        self.assertIn("tecnica", frasi[0])
        self.assertIn("parole semplici", frasi[0])

    def test_con_i_due_documenti_va_bene(self):
        self.assertEqual(doc_obbligatoria.manca_documentazione(
            ["tools/x.py", "docs/architettura/05-qualita-e-rilascio.md", "docs/GUIDA_SEMPLICE.md"]), [])

    def test_manca_solo_la_guida(self):
        frasi = doc_obbligatoria.manca_documentazione(["orchestrator.py", "docs/ARCHITETTURA.md"])
        self.assertIn("parole semplici", frasi[0])
        self.assertNotIn("tecnica", frasi[0])

    def test_senza_codice_non_serve_niente(self):
        for file in (["docs/x.md"], ["tests/test_a.py"], ["tools/hooks/h.py"], ["runs/a.py"], []):
            self.assertEqual(doc_obbligatoria.manca_documentazione(file), [])

    def test_stesse_regole_dell_hook(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "hooks"))
        import documentazione
        for file in (["tools/x.py"], ["tools/x.py", "docs/GUIDA_SEMPLICE.md"], ["docs/a.md"], ["tests/t.py"], ["a.sh", "docs/architettura/a.md"]):
            hook = documentazione.decidi("tools/session_sync.sh land x", file)
            self.assertEqual(bool(hook), bool(doc_obbligatoria.manca_documentazione(file)), file)

    def test_base_non_valida_non_arriva_a_git(self):
        with mock.patch("subprocess.run") as run:
            for cattiva in ("--evil; rm", "-p", "a..b", "../x", ""):
                self.assertEqual(doc_obbligatoria.file_cambiati_da(cattiva), [], cattiva)
        run.assert_not_called()

    def test_esito_e_modo_avviso(self):
        with mock.patch.object(doc_obbligatoria, "file_cambiati_da", return_value=["tools/x.py"]):
            with mock.patch.dict(os.environ, {"DOC_OBBLIGATORIA": ""}):
                self.assertEqual(doc_obbligatoria.main(["x"]), 1)
            with mock.patch.dict(os.environ, {"DOC_OBBLIGATORIA": "avviso"}):
                self.assertEqual(doc_obbligatoria.main(["x"]), 0)
        with mock.patch.object(doc_obbligatoria, "file_cambiati_da", return_value=["docs/a.md"]):
            self.assertEqual(doc_obbligatoria.main(["x"]), 0)

    def test_su_un_repo_vero(self):
        with tempfile.TemporaryDirectory() as d:
            def g(*a):
                subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t", *a], cwd=d, check=True, capture_output=True)
            g("init", "-b", "main"); Path(d, "a.txt").write_text("1"); g("add", "."); g("commit", "-m", "uno")
            g("checkout", "-b", "x"); Path(d, "tools").mkdir(); Path(d, "tools", "n.py").write_text("x = 1\n")
            g("add", "."); g("commit", "-m", "due")
            self.assertEqual(doc_obbligatoria.file_cambiati_da("main", cwd=d), ["tools/n.py"])


if __name__ == "__main__":
    unittest.main()
