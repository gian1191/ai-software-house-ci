"""Su Telegram l'elenco di cosa è entrato in main non si taglia (prima si fermava a 100 caratteri)."""
import unittest

from tools import telegram_testi as t


class PubblicazioneLunga(unittest.TestCase):
    def test_l_elenco_lungo_resta_intero(self):
        elenco = "; ".join(f"Lavoro numero {n} con un titolo abbastanza lungo" for n in range(1, 9))
        riga1, _ = t._pubblicazione_main("Pubblicato in main", f"File cambiati: 3. In main ora c'è abc12345: {elenco}")
        self.assertTrue(riga1.endswith(elenco))
        self.assertNotIn("…", riga1)


if __name__ == "__main__":
    unittest.main()
