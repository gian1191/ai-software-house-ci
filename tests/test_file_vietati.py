import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import file_vietati

TASK = ("Non modificare altri file. Non toccare tools/unione_giro.py, start_house.py, "
        "orchestrator.py, tests/test_house.py né la fila.")


class FileVietatiTest(unittest.TestCase):
    def test_trova_i_percorsi_vietati(self):
        self.assertEqual(
            file_vietati.file_vietati(TASK),
            ["tools/unione_giro.py", "start_house.py", "orchestrator.py", "tests/test_house.py"],
        )

    def test_senza_divieti_lista_vuota(self):
        self.assertEqual(file_vietati.file_vietati("Crea tools/nuovo.py"), [])

    def test_da_ripristinare_filtra_i_modificati(self):
        modificati = ["tools/unione_tra_ordini.py", "tools/unione_giro.py"]
        self.assertEqual(file_vietati.da_ripristinare(TASK, modificati), ["tools/unione_giro.py"])

    def test_ripristina_rimette_il_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args):
                subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)

            git("init")
            git("config", "user.name", "T")
            git("config", "user.email", "t@t")
            (repo / "a.py").write_text("originale\n")
            git("add", ".")
            git("commit", "-m", "i")
            git("update-ref", "refs/remotes/origin/main", "HEAD")
            (repo / "a.py").write_text("rotto\n")
            self.assertEqual(file_vietati.ripristina(repo, ["a.py", "manca.py"]), ["a.py"])
            self.assertEqual((repo / "a.py").read_text(), "originale\n")

    def test_ripristina_vietati_solo_quelli_dell_ordine(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args):
                subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)

            git("init")
            git("config", "user.name", "T")
            git("config", "user.email", "t@t")
            (repo / "tools").mkdir()
            (repo / "tools" / "unione_giro.py").write_text("originale\n")
            git("add", ".")
            git("commit", "-m", "i")
            git("update-ref", "refs/remotes/origin/main", "HEAD")
            (repo / "tools" / "unione_giro.py").write_text("rotto\n")
            (repo / "tools" / "nuovo.py").write_text("nuovo\n")
            rimessi = file_vietati.ripristina_vietati(repo, TASK)
            self.assertEqual(rimessi, ["tools/unione_giro.py"])
            self.assertEqual((repo / "tools" / "unione_giro.py").read_text(), "originale\n")
            self.assertTrue((repo / "tools" / "nuovo.py").exists())


if __name__ == "__main__":
    unittest.main()
