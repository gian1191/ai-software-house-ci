import unittest

from tools import ci_attesa, ci_verde


def finto_stato(risposte):
    coda = list(risposte)
    return lambda commit: coda.pop(0) if len(coda) > 1 else coda[0]


class TestCiAttesa(unittest.TestCase):
    def test_diventa_verde(self):
        esito = ci_attesa.aspetta_verde("abc", stato=finto_stato([ci_verde.IN_CORSO, ci_verde.VERDE]), dorme=lambda s: None)
        self.assertEqual(esito, ci_verde.VERDE)

    def test_rosso_si_ferma(self):
        esito = ci_attesa.aspetta_verde("abc", stato=finto_stato([ci_verde.ROSSO]), dorme=lambda s: None)
        self.assertEqual(esito, ci_verde.ROSSO)

    def test_github_muto_non_blocca(self):
        attese = []
        esito = ci_attesa.aspetta_verde("abc", stato=finto_stato([ci_verde.SCONOSCIUTO]), dorme=attese.append)
        self.assertEqual(esito, ci_verde.SCONOSCIUTO)
        self.assertLessEqual(len(attese), 4)

    def test_sempre_in_corso_finisce_dopo_il_tempo(self):
        attese = []
        esito = ci_attesa.aspetta_verde("abc", minuti=2, stato=finto_stato([ci_verde.IN_CORSO]), dorme=attese.append)
        self.assertEqual(esito, ci_verde.IN_CORSO)
        self.assertEqual(len(attese), 2)


if __name__ == "__main__":
    unittest.main()
