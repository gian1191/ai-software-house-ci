import tempfile
import unittest
from pathlib import Path

from tools import funzioni_nominate, workspace


class FunzioniNominateTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.wt = Path(self.dir.name)
        (self.wt / "a.py").write_text("def passi_pr():\n    return 1\n\n\ndef altro():\n    return 2\n")
        (self.wt / "b.md").write_text("def finta():\n")

    def tearDown(self):
        self.dir.cleanup()

    def test_trova_solo_funzioni_definite_nei_file_letti(self):
        nomi = funzioni_nominate.nomi_citati("Cambia «dentro passi_pr» e anche finta e inesistente", self.wt, ["a.py", "b.md"])
        self.assertEqual(nomi, ["passi_pr"])

    def test_nessun_doppione_e_ordine_dei_nomi_citati(self):
        kw = funzioni_nominate.con_nomi_citati(["altro", "passi_pr"], "usa passi_pr", self.wt, ["a.py"])
        self.assertEqual(kw, ["passi_pr", "altro"])

    def test_la_funzione_nominata_entra_intera_nel_contesto(self):
        grande = "\n".join(f"# riga {i} " + "x" * 80 for i in range(300))
        (self.wt / "g.py").write_text(grande + "\n\ndef passi_pr():\n    return 'corpo_vero'\n")
        kw = funzioni_nominate.con_nomi_citati([], "dentro passi_pr", self.wt, ["g.py"])
        codice = workspace.build_code_context(self.wt, ["g.py"], kw, 6000, 1000, 5)
        self.assertIn("corpo_vero", codice)

    def test_errore_vero_o_frase_di_prima(self):
        self.assertEqual(funzioni_nominate.errore_vero([]), "le modifiche non cambiano nessun file")
        self.assertIn("SEARCH non trovato", funzioni_nominate.errore_vero(["SEARCH non trovato in x.py"]))


if __name__ == "__main__":
    unittest.main()
