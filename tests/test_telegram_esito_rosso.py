"""Un avviso che dice «non è su sviluppo» non può avere sotto «Esito: riuscito»."""
import unittest

from tools import telegram_testi


class EsitoRosso(unittest.TestCase):
    def _esito(self, testo):
        return telegram_testi.semplifica("Casa: controllo cancellazioni", testo)[1].splitlines()[0]

    def test_controlli_rossi(self):
        self.assertEqual(self._esito("NON è su sviluppo: controlli rossi. Scrivi nel thread."), "Esito: NON riuscito")

    def test_ancora_in_coda(self):
        self.assertEqual(self._esito("lavoro: NON è ancora su sviluppo: la copia è in coda."), "Esito: in attesa")


if __name__ == "__main__":
    unittest.main()
