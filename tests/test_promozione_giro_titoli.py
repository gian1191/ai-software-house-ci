"""La promozione non si ferma sui commit che lascia lei stessa in main (anche la PR sviluppo→main)."""
import subprocess
import unittest
from pathlib import Path

from tools import promozione_giro as pg


def finto(righe):
    return lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "\n".join(righe), "")


class TestTitoliDiPromozione(unittest.TestCase):
    def ferma(self, righe):
        return pg.main_ha_lavoro_non_in_sviluppo(Path("."), finto(righe))

    def test_promozioni_non_fermano(self):
        self.assertFalse(self.ferma(["Promozione da sviluppo ab12cd34", "Promozione sviluppo → main (controllo Sonar) (#624)"]))

    def test_lavoro_vero_ferma(self):
        self.assertTrue(self.ferma(["Promozione da sviluppo ab12cd34", "Correzione diretta in main"]))


if __name__ == "__main__":
    unittest.main()
