"""K09: un aiutante non può leggere o scrivere file fuori dalla sua cartella passando da un link simbolico."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import qa_tools, workspace

PATCH_LINK = ("diff --git a/porta b/porta\n"
              "new file mode 120000\n"
              "index 0000000..1111111\n"
              "--- /dev/null\n"
              "+++ b/porta\n"
              "@@ -0,0 +1 @@\n"
              "+/etc\n"
              "\\ No newline at end of file\n")


class LinkSimbolici(unittest.TestCase):
    def setUp(self):
        self._cartella = tempfile.TemporaryDirectory()
        base = Path(self._cartella.name)
        self.fuori = base / "fuori"
        (self.fuori / "cfg").mkdir(parents=True)
        (self.fuori / "cfg" / ".env").write_text("CHIAVE=segretissima\n", encoding="utf-8")
        self.wt = base / "lavoro"
        self.wt.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=self.wt, check=True)
        (self.wt / "a.py").write_text("x = 1\n", encoding="utf-8")

    def tearDown(self):
        self._cartella.cleanup()

    def test_patch_che_crea_un_link_respinta(self):
        with self.assertRaises(ValueError) as errore:
            workspace.apply_diff(self.wt, PATCH_LINK, workspace.DEFAULT_PROTECTED)
        self.assertIn("link simbolico", str(errore.exception))
        self.assertFalse(os.path.lexists(self.wt / "porta"))

    def test_lettura_attraverso_un_link_respinta(self):
        os.symlink(self.fuori / "cfg", self.wt / "cfg")
        with self.assertRaises(ValueError) as errore:
            workspace.normalize_path("cfg/.env", self.wt)
        self.assertIn("percorso con link simbolico", str(errore.exception))
        testo = workspace.fulfil_requests(self.wt, [("read", "cfg/.env", 1, 10)])
        self.assertNotIn("segretissima", testo)
        self.assertIn("link simbolico", testo)

    def test_percorso_assoluto_attraverso_un_link_respinto(self):
        os.symlink(self.fuori / "cfg", self.wt / "cfg")
        with self.assertRaises(ValueError):
            workspace.normalize_path(str(self.wt / "cfg" / ".env"), self.wt)

    def test_file_che_e_un_link_respinto(self):
        os.symlink(self.fuori / "cfg" / ".env", self.wt / "chiavi.txt")
        with self.assertRaises(ValueError):
            workspace.apply_edits(self.wt, [workspace.Edit("chiavi.txt", "", "rubato\n")], [])
        self.assertEqual((self.fuori / "cfg" / ".env").read_text(encoding="utf-8"), "CHIAVE=segretissima\n")

    def test_scrittura_normale_riesce(self):
        cambiati = workspace.apply_edits(self.wt, [workspace.Edit("nuova/b.py", "", "y = 2\n"),
                                                   workspace.Edit("a.py", "x = 1", "x = 3")], [])
        self.assertEqual(cambiati, ["a.py", "nuova/b.py"])
        self.assertEqual((self.wt / "nuova" / "b.py").read_text(encoding="utf-8"), "y = 2\n")
        self.assertEqual((self.wt / "a.py").read_text(encoding="utf-8"), "x = 3\n")

    def test_scrittura_ricontrolla_prima_di_scrivere(self):
        # Il link compare dopo il controllo dei percorsi: _write lo vede e non scrive fuori.
        os.symlink(self.fuori / "cfg", self.wt / "cfg")
        with self.assertRaises(ValueError):
            workspace._write(self.wt, {"cfg/.env": "rubato\n"})
        self.assertEqual((self.fuori / "cfg" / ".env").read_text(encoding="utf-8"), "CHIAVE=segretissima\n")

    def test_patch_con_rinomina_o_copia_respinta(self):
        for parola in ("rename", "copy"):
            patch = (f"diff --git a/a.py b/b.py\nsimilarity index 100%\n"
                     f"{parola} from a.py\n{parola} to b.py\n")
            with self.subTest(parola=parola), self.assertRaises(ValueError):
                workspace.apply_diff(self.wt, patch, [])
        self.assertTrue((self.wt / "a.py").exists())

    def test_percorsi_della_riga_diff_git_controllati(self):
        patch = ('diff --git "a/\\056github/workflows/ci.yml" "b/\\056github/workflows/ci.yml"\n'
                 "new file mode 100644\n"
                 "--- /dev/null\n"
                 '+++ "b/\\056github/workflows/ci.yml"\n'
                 "@@ -0,0 +1 @@\n"
                 "+name: finta\n")
        with self.assertRaises(ValueError) as errore:
            workspace.apply_diff(self.wt, patch, workspace.DEFAULT_PROTECTED)
        self.assertIn("protetto", str(errore.exception))
        self.assertFalse((self.wt / ".github").exists())

    def test_patch_normale_passa(self):
        patch = ("diff --git a/a.py b/a.py\n"
                 "--- a/a.py\n"
                 "+++ b/a.py\n"
                 "@@ -1 +1 @@\n"
                 "-x = 1\n"
                 "+x = 5\n")
        self.assertEqual(workspace.apply_diff(self.wt, patch, workspace.DEFAULT_PROTECTED), ["a.py"])
        self.assertEqual((self.wt / "a.py").read_text(encoding="utf-8"), "x = 5\n")


class PubblicazioneLink(unittest.TestCase):
    def test_push_rifiuta_i_link(self):
        repo = mock.MagicMock()
        files = [{"path": "porta", "mode": "120000", "content": b"/etc"}]
        esito = qa_tools._push_files(repo, "ramo", files, "lavoro")
        self.assertFalse(esito["ok"])
        self.assertIn("link simbolico", esito["error"])
        repo.create_git_blob.assert_not_called()


if __name__ == "__main__":
    unittest.main()
