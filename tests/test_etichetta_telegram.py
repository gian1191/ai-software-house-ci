"""Etichetta Telegram: «non fallito» dentro una promozione riuscita non la fa passare per fallita."""
import importlib.util
import unittest
from pathlib import Path

VERO = Path.home() / ".house-notify" / "telegram_notifica.py"


@unittest.skipUnless(VERO.exists(), "script Telegram non installato")
class EtichettaPromozione(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("tg_etichetta", VERO)
        cls.tg = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.tg)

    def test_promozione_riuscita_con_voci_che_parlano_di_fallimenti(self):
        testo = ("Promozione in main fatta: entra Messaggi in tre righe (attesa = «In attesa», non fallito, senza…); "
                 "Prova: titolo quando gh manca o fallisce\nEsito: riuscito (commit 5020cbb8)")
        self.assertIn("In main", self.tg.classifica("Casa: promozione", testo))

    def test_gli_esiti_negativi_restano_negativi(self):
        for testo in ("Promozione non riuscita: x", "promozione NON fatta, main resta com'è: y", "Land t NON pubblicato: test falliti"):
            self.assertIn("Fallito", self.tg.classifica("Casa", testo) or "", testo)


if __name__ == "__main__":
    unittest.main()
