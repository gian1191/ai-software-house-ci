import tempfile
import unittest
from pathlib import Path

from tools import nomi_vicini


class TestNomiVicini(unittest.TestCase):
    def test_nome_vicino_unico(self):
        self.assertEqual(nomi_vicini.nome_vicino("decid_ai", ["decidi_ai", "esegui"]), "decidi_ai")

    def test_nessun_vicino_o_due_vicini_non_si_tocca(self):
        self.assertIsNone(nomi_vicini.nome_vicino("calcola", ["decidi_ai", "esegui"]))
        self.assertIsNone(nomi_vicini.nome_vicino("decid_ai", ["decidi_ai", "decida_ai"]))

    def test_correggi_riscrive_il_test(self):
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            (radice / "tools").mkdir()
            (radice / "tests").mkdir()
            (radice / "tools" / "pra.py").write_text("def decidi_ai(x):\n    return x\n", encoding="utf-8")
            (radice / "tests" / "test_pra.py").write_text(
                "import tools.pra as pra\npra.decid_ai(1)\npra.decid_ai(2)\n", encoding="utf-8")
            problema = "tests/test_pra.py:2: pra.decid_ai non esiste in tools/pra.py: scrivila o usa una funzione esistente"
            fatte = nomi_vicini.correggi([problema, problema.replace(":2:", ":3:")], radice)
            self.assertEqual(len(fatte), 1)
            testo = (radice / "tests" / "test_pra.py").read_text(encoding="utf-8")
            self.assertNotIn("decid_ai", testo)
            self.assertEqual(testo.count("pra.decidi_ai"), 2)

    def test_percorso_fuori_dalla_radice_si_ignora(self):
        with tempfile.TemporaryDirectory() as tmp:
            problema = "../x.py:1: a.b non esiste in ../y.py: scrivila"
            self.assertEqual(nomi_vicini.correggi([problema], Path(tmp)), [])


if __name__ == "__main__":
    unittest.main()
