import tempfile
import unittest
from pathlib import Path

from tools import pulizia_non_pronti as pn

NP = "finito 2026-11-23 22:00:00 ❌ Servizi non pronti: sistemali e rilancia."
ORDINE = "FILE NUOVO tools/uno.py\n"


class PuliziaNonProntiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = Path(self.tmp.name)
        self.cartella = self.cwd / "runs" / "cotti-ordini"
        self.cartella.mkdir(parents=True)

    def prepara(self, fila, ordini, stato):
        (self.cartella / "fila.txt").write_text(fila, encoding="utf-8")
        (self.cartella / "fila-stato.txt").write_text(stato, encoding="utf-8")
        for nome, testo in ordini.items():
            (self.cartella / nome).write_text(testo, encoding="utf-8")

    def passo(self, applica=False, main=None, pr=None):
        return pn.passo(self.cwd, "20261124", applica, leggi=lambda p: (main or {}).get(p),
                        stato_pr=lambda n: (pr or {}).get(n), registra=lambda r: None)

    def test_pr_unita_si_toglie(self):
        self.prepara("rilavora-pr-5.txt\n", {"rilavora-pr-5.txt": "testo"}, f"rilavora-pr-5: {NP}\n")
        righe = self.passo(pr={5: "MERGED"})
        self.assertIn("rilavora-pr-5.txt", righe[0])
        self.assertIn("unita", righe[0])

    def test_pr_chiusa_resta(self):
        self.prepara("rilavora-pr-5.txt\n", {"rilavora-pr-5.txt": "testo"}, f"rilavora-pr-5: {NP}\n")
        self.assertEqual(self.passo(pr={5: "CLOSED"}), [])

    def test_pr_sconosciuta_resta(self):
        self.prepara("rilavora-pr-5.txt\n", {"rilavora-pr-5.txt": "testo"}, f"rilavora-pr-5: {NP}\n")
        self.assertEqual(self.passo(), [])

    def test_lavoro_in_main_si_toglie(self):
        self.prepara("a.txt\n", {"a.txt": ORDINE}, f"a: {NP}\n")
        self.assertEqual(len(self.passo(main={"tools/uno.py": "x"})), 1)

    def test_file_mancante_si_toglie(self):
        self.prepara("sparito.txt\n", {}, f"sparito: {NP}\n")
        self.assertIn("non c'è più", self.passo()[0])

    def test_ordine_mai_partito_non_si_tocca(self):
        self.prepara("a.txt\n", {"a.txt": ORDINE}, "")
        self.assertEqual(self.passo(main={"tools/uno.py": "x"}), [])

    def test_approvato_non_si_tocca(self):
        self.prepara("a.txt\n", {"a.txt": ORDINE}, "a: finito 2026-11-23 10:00:00 ✅ approvato\n")
        self.assertEqual(self.passo(main={"tools/uno.py": "x"}), [])

    def test_senza_esegui_non_scrive(self):
        self.prepara("a.txt\n", {"a.txt": ORDINE}, f"a: {NP}\n")
        self.passo(main={"tools/uno.py": "x"})
        self.assertEqual((self.cartella / "fila.txt").read_text(encoding="utf-8"), "a.txt\n")

    def test_esegui_archivia_e_toglie(self):
        self.prepara("a.txt\nb.txt\n", {"a.txt": ORDINE, "b.txt": "altro"}, f"a: {NP}\n")
        self.passo(applica=True, main={"tools/uno.py": "x"})
        self.assertEqual((self.cartella / "fila.txt").read_text(encoding="utf-8").strip(), "b.txt")
        self.assertTrue((self.cartella / "archivio-ordini-inutili-20261124" / "a.txt").is_file())
        self.assertFalse((self.cartella / "a.txt").exists())


if __name__ == "__main__":
    unittest.main()
