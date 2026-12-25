import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import file_vietati, workspace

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


class DivietiScrittiInAltriModiTest(unittest.TestCase):
    """B99: il divieto vale anche tra apici, dopo i due punti, in un elenco e per una cartella."""

    def test_tra_apici_inversi(self):
        self.assertEqual(file_vietati.file_vietati("Non toccare `tools/x.py`."), ["tools/x.py"])

    def test_dopo_i_due_punti(self):
        self.assertEqual(file_vietati.file_vietati("non toccare: tools/x.py, tools/y.py"),
                         ["tools/x.py", "tools/y.py"])

    def test_tra_apici_semplici_con_punto(self):
        self.assertEqual(file_vietati.file_vietati("non modificare 'tools/x.py'."), ["tools/x.py"])

    def test_virgolette_e_parentesi(self):
        self.assertEqual(file_vietati.file_vietati('Non toccare «tools/x.py» ("tools/y.py") [tools/z.py];'),
                         ["tools/x.py", "tools/y.py", "tools/z.py"])

    def test_cartella_intera(self):
        self.assertEqual(file_vietati.file_vietati("non toccare tools/hooks/"), ["tools/hooks/"])
        self.assertEqual(file_vietati.da_ripristinare("non toccare tools/hooks/",
                                                      ["tools/hooks/a.py", "tools/hooks_altro.py", "tools/b.py"]),
                         ["tools/hooks/a.py"])

    def test_elenco_dopo_a_capo(self):
        task = "Non toccare:\n- tools/x.py\n- `tools/y.py`\n* tools/z/\n\nCrea tools/nuovo.py"
        self.assertEqual(file_vietati.file_vietati(task), ["tools/x.py", "tools/y.py", "tools/z/"])

    def test_riga_dopo_a_capo_senza_elenco(self):
        self.assertEqual(file_vietati.file_vietati("Non toccare:\ntools/x.py, tools/y.py\nCrea tools/nuovo.py"),
                         ["tools/x.py", "tools/y.py"])

    def test_due_punti_senza_niente_sotto(self):
        self.assertEqual(file_vietati.file_vietati("Non toccare:"), [])
        self.assertEqual(file_vietati.file_vietati("Non toccare:\n\ntools/x.py"), [])

    def test_file_con_il_punto_davanti(self):
        self.assertEqual(file_vietati.file_vietati("non toccare `.claude/settings.json`"),
                         [".claude/settings.json"])

    def test_frase_senza_divieto(self):
        self.assertEqual(file_vietati.file_vietati("Cambia `tools/x.py`: aggiungi una riga a tools/hooks/."), [])
        self.assertEqual(file_vietati.file_vietati("Non toccare niente oltre il necessario."), [])

    def test_senza_divieti_non_si_chiede_niente_a_git(self):
        with tempfile.TemporaryDirectory() as tmp:  # non è un progetto git: chiedendo, ci si fermerebbe
            self.assertEqual(file_vietati.ripristina_vietati(tmp, "Crea tools/nuovo.py"), [])
            with self.assertRaises(workspace.WorkspaceError):
                file_vietati.ripristina_vietati(tmp, "Non toccare tools/x.py")

    def test_tra_apici_si_rimette_a_posto(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def git(*args):
                return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout

            git("init", "-q")
            git("config", "user.name", "T")
            git("config", "user.email", "t@t")
            (repo / "tools" / "hooks").mkdir(parents=True)
            (repo / "tools" / "x.py").write_text("originale\n")
            (repo / "tools" / "hooks" / "a.py").write_text("gancio\n")
            git("add", ".")
            git("commit", "-qm", "i")
            base = git("rev-parse", "HEAD").strip()
            (repo / "tools" / "x.py").write_text("rotto\n")
            (repo / "tools" / "hooks" / "a.py").write_text("rotto\n")
            rimessi = file_vietati.ripristina_vietati(repo, "Non toccare `tools/x.py` e 'tools/hooks/'.", base)
            self.assertEqual(sorted(rimessi), ["tools/hooks/a.py", "tools/x.py"])
            self.assertEqual((repo / "tools" / "x.py").read_text(), "originale\n")
            self.assertEqual((repo / "tools" / "hooks" / "a.py").read_text(), "gancio\n")


if __name__ == "__main__":
    unittest.main()
