"""Il controllo del canale unico guarda anche gli script dei job fuori dal repo; il suono non sporca il titolo."""
import unittest

from tools import controllo_canale_notifiche as controllo
from tools import notifica_cliccabile


class Canale(unittest.TestCase):
    def test_guarda_le_cartelle_dei_job(self):
        nomi = {c.name for c in controllo.cartelle()}
        self.assertLessEqual({"cotti-ordini", "AiSoftwareHouse"}, nomi)

    def test_titolo_senza_suono(self):
        script = 'display ' 'notification "ciao" with title "Casa ripartita" sound name "Glass"'
        self.assertEqual(notifica_cliccabile.voce(["osascript", "-e", script]), ("Casa ripartita", "ciao"))


if __name__ == "__main__":
    unittest.main()
