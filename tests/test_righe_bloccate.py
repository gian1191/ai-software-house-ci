"""Prove per tools/righe_bloccate.py: solo righe in memoria, nessun file."""
import unittest

from tools import righe_bloccate


class TestNomiBloccati(unittest.TestCase):
    def test_nessuna_riga(self):
        self.assertEqual(righe_bloccate.nomi_bloccati([]), [])

    def test_solo_le_attese_marcate_in_ordine(self):
        righe = [
            "a.txt",
            "# b.txt (IN ATTESA: dopo a in main; BLOCCATO-FINO-OK-TITOLARE)",
            "# c.txt (IN ATTESA: dopo a in main)",
            "# nota libera BLOCCATO-FINO-OK-TITOLARE",
            "# d.txt (IN ATTESA: BLOCCATO-FINO-OK-TITOLARE)",
        ]
        self.assertEqual(righe_bloccate.nomi_bloccati(righe), ["b.txt", "d.txt"])


if __name__ == "__main__":
    unittest.main()
