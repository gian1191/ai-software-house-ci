import unittest

from tools import ci_verde


class TestCiVerde(unittest.TestCase):
    def test_nessun_giro_e_sconosciuto(self):
        self.assertEqual(ci_verde.esito_da_giri([]), ci_verde.SCONOSCIUTO)

    def test_tutto_riuscito_e_verde(self):
        giri = [{"status": "completed", "conclusion": "success"}]
        self.assertEqual(ci_verde.esito_da_giri(giri), ci_verde.VERDE)

    def test_un_fallimento_e_rosso(self):
        giri = [{"status": "completed", "conclusion": "success"}, {"status": "completed", "conclusion": "failure"}]
        self.assertEqual(ci_verde.esito_da_giri(giri), ci_verde.ROSSO)

    def test_giro_non_finito_e_in_corso(self):
        self.assertEqual(ci_verde.esito_da_giri([{"status": "in_progress", "conclusion": None}]), ci_verde.IN_CORSO)


if __name__ == "__main__":
    unittest.main()
