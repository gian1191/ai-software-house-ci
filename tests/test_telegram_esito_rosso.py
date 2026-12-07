"""Un avviso che dice «non è su sviluppo» non può avere sotto un titolo da successo."""
import unittest

from tools import telegram_testi


class EsitoRosso(unittest.TestCase):
    def _esito(self, testo):
        return telegram_testi.semplifica("Casa: controllo cancellazioni", testo)[0]

    def test_controlli_rossi(self):
        self.assertEqual(self._esito("NON è su sviluppo: controlli rossi. Scrivi nel thread."), "NON pubblicato: controllo cancellazioni")

    def test_ancora_in_coda(self):
        self.assertEqual(self._esito("NON è ancora su sviluppo: la copia è in coda."), "In attesa: controllo cancellazioni")


if __name__ == "__main__":
    unittest.main()
