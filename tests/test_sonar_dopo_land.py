import unittest
from unittest import mock

from tools import sonar_dopo_land

COMMIT = "a" * 40


class TestSonarDopoLand(unittest.TestCase):
    def test_commit_non_valido_uso_e_codice_2(self):
        self.assertEqual(sonar_dopo_land.main(["xyz"]), 2)
        self.assertEqual(sonar_dopo_land.main([]), 2)

    def test_aspetta_finche_il_commit_e_analizzato(self):
        with mock.patch.object(sonar_dopo_land.sonar_main, "analizzato", side_effect=[False, True]), \
                mock.patch.object(sonar_dopo_land.time, "sleep"):
            self.assertTrue(sonar_dopo_land.aspetta_analisi("t", COMMIT, 600, 0))

    def test_tempo_scaduto_non_e_verde(self):
        with mock.patch.object(sonar_dopo_land.sonar_main, "analizzato", return_value=False), \
                mock.patch.object(sonar_dopo_land.time, "sleep"):
            self.assertFalse(sonar_dopo_land.aspetta_analisi("t", COMMIT, 0, 0))

    def test_gate_rosso_esce_con_1(self):
        with mock.patch.object(sonar_dopo_land, "aspetta_analisi", return_value=True), \
                mock.patch.dict("os.environ", {"SONAR_TOKEN": "x"}), \
                mock.patch.object(sonar_dopo_land.sonar_gate_condizioni, "main", return_value=1):
            self.assertEqual(sonar_dopo_land.main([COMMIT]), 1)

    def test_nessuna_analisi_esce_con_1(self):
        with mock.patch.object(sonar_dopo_land, "aspetta_analisi", return_value=False), \
                mock.patch.dict("os.environ", {"SONAR_TOKEN": "x"}):
            self.assertEqual(sonar_dopo_land.main([COMMIT]), 1)

    def test_gate_verde_ma_duplicazione_salita_esce_con_1(self):
        with mock.patch.object(sonar_dopo_land, "aspetta_analisi", return_value=True), \
                mock.patch.dict("os.environ", {"SONAR_TOKEN": "x"}), \
                mock.patch.object(sonar_dopo_land.sonar_gate_condizioni, "main", return_value=0), \
                mock.patch.object(sonar_dopo_land.sonar_duplicazione, "main", return_value=1):
            self.assertEqual(sonar_dopo_land.main([COMMIT]), 1)

    def test_gate_verde_e_duplicazione_ok_esce_con_0(self):
        with mock.patch.object(sonar_dopo_land, "aspetta_analisi", return_value=True), \
                mock.patch.dict("os.environ", {"SONAR_TOKEN": "x"}), \
                mock.patch.object(sonar_dopo_land.sonar_gate_condizioni, "main", return_value=0), \
                mock.patch.object(sonar_dopo_land.sonar_duplicazione, "main", return_value=0):
            self.assertEqual(sonar_dopo_land.main([COMMIT]), 0)


if __name__ == "__main__":
    unittest.main()
