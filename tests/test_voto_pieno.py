import unittest
from unittest import mock

from tools import controlli_pubblici, segnalazioni_nuove, sonar_copertura
from tools import voto_pieno as vp


class VotoPienoTest(unittest.TestCase):
    def voto(self, gate, motivo):
        with mock.patch.object(controlli_pubblici, "gate_di", return_value=gate), \
                mock.patch.object(sonar_copertura, "carica_token", return_value="t"), \
                mock.patch.object(segnalazioni_nuove, "motivo", return_value=motivo):
            return vp.voto_pieno(7, "c")

    def test_gate_ok_con_segnalazioni_non_e_ok(self):
        self.assertEqual(self.voto("OK", "1 cose"), "OK, con 1 cose")

    def test_pulito(self):
        self.assertEqual(self.voto("OK", None), "OK")

    def test_non_ancora_analizzato(self):
        self.assertIsNone(self.voto(None, None))


if __name__ == "__main__":
    unittest.main()
