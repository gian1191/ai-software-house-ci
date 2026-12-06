import unittest

from tools import segnalazioni_voci as sv

VECCHIA = sv.Voce("python:S1", "uno", "vecchia", 3)


class VociTest(unittest.TestCase):
    def test_lettura_e_testo(self):
        voce = sv.da_sonar({"rule": "python:S1", "component": "p:uno", "message": "vecchia", "line": 3}, "rule")
        self.assertEqual(voce, VECCHIA)
        self.assertEqual(voce.testo(), "python:S1 in uno riga 3: vecchia")

    def test_riga_spostata_non_e_nuova(self):
        self.assertEqual(sv.aggiunte([sv.Voce("python:S1", "uno", "vecchia", 30)], [VECCHIA]), [])

    def test_due_uguali_valgono_due(self):
        self.assertEqual(sv.aggiunte([VECCHIA, VECCHIA], [VECCHIA]), [VECCHIA])


if __name__ == "__main__":
    unittest.main()
