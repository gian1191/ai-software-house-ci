import tempfile
import unittest
from pathlib import Path

from tools import workspace

BASE = "def a():\n    return 1\n\n\ndef b():\n    return 2\n"


class BlocchiNuoviTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.wt = Path(self.tmp.name)
        (self.wt / "m.py").write_text(BASE)
        (self.wt / "s.sh").write_text("echo uno\necho due\n")

    def parse(self, risposta):
        rifiutati: list[str] = []
        return workspace.parse_edits(risposta, rifiutati), rifiutati

    def applica(self, risposta):
        edits, _ = self.parse(risposta)
        return workspace.apply_edits(self.wt, edits, [])

    def test_funzione_sostituisce(self):
        self.applica("FILE: m.py\nFUNZIONE: b\ndef b():\n    return 20\n>>>>>>> FINE\n")
        self.assertEqual((self.wt / "m.py").read_text(), BASE.replace("return 2\n", "return 20\n"))

    def test_funzione_inesistente_aggiunge_in_coda(self):
        self.applica("FILE: m.py\nFUNZIONE: c\ndef c():\n    return 3\n>>>>>>> FINE\n")
        self.assertTrue((self.wt / "m.py").read_text().endswith("\n\n\ndef c():\n    return 3\n"))

    def test_ancora_dopo(self):
        self.applica("FILE: s.sh\nANCORA: echo uno\nDOPO:\necho nuovo\n>>>>>>> FINE\n")
        self.assertEqual((self.wt / "s.sh").read_text(), "echo uno\necho nuovo\necho due\n")

    def test_ancora_sostituisci(self):
        self.applica("FILE: s.sh\nANCORA: echo due\nSOSTITUISCI:\necho DUE\n>>>>>>> FINE\n")
        self.assertEqual((self.wt / "s.sh").read_text(), "echo uno\necho DUE\n")

    def test_ancora_duplicata(self):
        (self.wt / "s.sh").write_text("x = 1\nx = 1\n")
        with self.assertRaises(ValueError) as cm:
            self.applica("FILE: s.sh\nANCORA: x = 1\nDOPO:\ny\n>>>>>>> FINE\n")
        self.assertIn("volte", str(cm.exception))

    def test_senza_fine_rifiutato(self):
        edits, rifiutati = self.parse("FILE: m.py\nFUNZIONE: b\ndef b():\n    return 20\n")
        self.assertEqual(edits, [])
        self.assertEqual(len(rifiutati), 1)

    def test_search_e_funzione_insieme(self):
        risposta = ("FILE: s.sh\n<<<<<<< SEARCH\necho uno\n=======\necho UNO\n>>>>>>> REPLACE\n"
                    "FILE: m.py\nFUNZIONE: a\ndef a():\n    return 10\n>>>>>>> FINE\n")
        self.applica(risposta)
        self.assertIn("echo UNO", (self.wt / "s.sh").read_text())
        self.assertIn("return 10", (self.wt / "m.py").read_text())

    def test_search_da_solo_come_prima(self):
        edits, rifiutati = self.parse("FILE: s.sh\n<<<<<<< SEARCH\necho uno\n=======\necho UNO\n>>>>>>> REPLACE\n")
        self.assertEqual(len(edits), 1)
        self.assertEqual((edits[0].funzione, edits[0].ancora), ("", ""))
        self.assertEqual(rifiutati, [])

    def test_riscrittura_ignora_i_blocchi_nuovi(self):
        edits, _ = self.parse("FILE: m.py\nFUNZIONE: b\ndef b():\n    return 20\n>>>>>>> FINE\n")
        self.assertEqual(workspace.apply_rewrites(self.wt, edits, {"m.py"}, []), [])
        self.assertEqual((self.wt / "m.py").read_text(), BASE)


if __name__ == "__main__":
    unittest.main()
