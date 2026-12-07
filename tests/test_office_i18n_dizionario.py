import unittest

from tools.office_i18n_dizionario import dizionario
from tools.office_i18n_voci import VOCI


class DizionarioTest(unittest.TestCase):
    def test_ha_le_due_lingue(self):
        self.assertEqual(set(dizionario()), {"it", "en"})

    def test_stesse_chiavi_nelle_due_lingue(self):
        diz = dizionario()
        self.assertEqual(set(diz["it"]), set(diz["en"]))
        self.assertEqual(len(diz["it"]), len(VOCI))

    def test_valori_noti(self):
        diz = dizionario()
        self.assertEqual(diz["it"]["salva"], "Salva")
        self.assertEqual(diz["en"]["salva"], "Save")
        self.assertEqual(diz["it"]["benvenuto"], "Benvenuto nell'ufficio virtuale")
        self.assertEqual(diz["en"]["esci"], "Logout")

    def test_chiamate_indipendenti(self):
        primo = dizionario()
        primo["it"]["salva"] = "X"
        self.assertEqual(dizionario()["it"]["salva"], "Salva")


if __name__ == "__main__":
    unittest.main()
