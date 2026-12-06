import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import controlli_pubblici, pulizia_tutta


class FaseCopiaPubblicaTest(unittest.TestCase):
    def setUp(self):
        self.cwd = Path(tempfile.mkdtemp())

    def prova(self, applica, accesi, chiuse=("casa/a",)):
        with mock.patch.object(controlli_pubblici, "attivi", return_value=accesi), \
                mock.patch.object(controlli_pubblici, "pulisci", return_value=list(chiuse)) as pulisci, \
                mock.patch("tools.pulizia_automatica.registra") as registra:
            righe = pulizia_tutta._fase_copia_pubblica(self.cwd, "o", applica, None)
        return righe, pulisci, registra

    def test_senza_esegui_non_chiude_niente(self):
        righe, pulisci, _ = self.prova(False, True)
        self.assertEqual(righe, [])
        pulisci.assert_not_called()

    def test_controlli_pubblici_spenti_non_chiude_niente(self):
        righe, pulisci, _ = self.prova(True, False)
        self.assertEqual(righe, [])
        pulisci.assert_not_called()

    def test_chiude_e_registra(self):
        righe, pulisci, registra = self.prova(True, True)
        pulisci.assert_called_once()
        self.assertEqual(len(righe), 1)
        self.assertIn("casa/a", righe[0])
        registra.assert_called_once_with(self.cwd, righe)

    def test_la_fase_è_nell_elenco(self):
        self.assertIn(pulizia_tutta._fase_copia_pubblica, [f for _, f in pulizia_tutta.FASI])


if __name__ == "__main__":
    unittest.main()
