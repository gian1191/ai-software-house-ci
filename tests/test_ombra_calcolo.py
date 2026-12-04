"""Test per tools/ombra_calcolo.py — copre tutti i rami della funzione ombra."""
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from tools import ombra_calcolo


class TestOmbraCalcolo(unittest.TestCase):
    def setUp(self):
        self.worktree = Path("/tmp/worktree")
        self.base = "main"

    @patch("tools.ombra_calcolo.test_mirati.file_cambiati")
    def test_nessun_file_cambiato_restituisce_suite_intera(self, mock_file_cambiati):
        mock_file_cambiati.return_value = []
        risultato = ombra_calcolo.ombra(self.base, self.worktree)
        self.assertEqual(risultato["moduli"], [])
        self.assertTrue(risultato["suite_intera"])
        self.assertEqual(risultato["motivo"], "non calcolabile")

    @patch("tools.ombra_calcolo.test_mirati.file_cambiati")
    @patch("tools.ombra_calcolo.test_mirati.moduli_di_test")
    def test_file_condiviso_restituisce_suite_intera(self, mock_moduli_di_test, mock_file_cambiati):
        # Simula un file che è in FILE_CONDIVISI
        mock_file_cambiati.return_value = ["tools/condiviso.py"]
        mock_moduli_di_test.return_value = ["tests/test_condiviso.py"]
        with patch("tools.ombra_calcolo.land_senza_rifare.FILE_CONDIVISI", {"tools/condiviso.py"}):
            with patch("tools.ombra_calcolo.land_senza_rifare.CARTELLE_CONDIVISE", ("shared/",)):
                risultato = ombra_calcolo.ombra(self.base, self.worktree)
        self.assertEqual(risultato["moduli"], [])
        self.assertTrue(risultato["suite_intera"])
        self.assertIn("file condiviso tools/condiviso.py", risultato["motivo"])

    @patch("tools.ombra_calcolo.test_mirati.file_cambiati")
    @patch("tools.ombra_calcolo.test_mirati.moduli_di_test")
    def test_cartella_condivisa_restituisce_suite_intera(self, mock_moduli_di_test, mock_file_cambiati):
        mock_file_cambiati.return_value = ["shared/utils.py"]
        mock_moduli_di_test.return_value = ["tests/test_utils.py"]
        with patch("tools.ombra_calcolo.land_senza_rifare.FILE_CONDIVISI", set()):
            with patch("tools.ombra_calcolo.land_senza_rifare.CARTELLE_CONDIVISE", ("shared/",)):
                risultato = ombra_calcolo.ombra(self.base, self.worktree)
        self.assertEqual(risultato["moduli"], [])
        self.assertTrue(risultato["suite_intera"])
        self.assertIn("file condiviso shared/utils.py", risultato["motivo"])

    @patch("tools.ombra_calcolo.test_mirati.file_cambiati")
    @patch("tools.ombra_calcolo.test_mirati.moduli_di_test")
    def test_file_senza_test_restituisce_suite_intera(self, mock_moduli_di_test, mock_file_cambiati):
        mock_file_cambiati.return_value = ["tools/nuovo.py"]
        mock_moduli_di_test.return_value = []
        with patch("tools.ombra_calcolo.land_senza_rifare.FILE_CONDIVISI", set()):
            with patch("tools.ombra_calcolo.land_senza_rifare.CARTELLE_CONDIVISE", ("shared/",)):
                risultato = ombra_calcolo.ombra(self.base, self.worktree)
        self.assertEqual(risultato["moduli"], [])
        self.assertTrue(risultato["suite_intera"])
        self.assertEqual(risultato["motivo"], "file senza test")

    @patch("tools.ombra_calcolo.test_mirati.file_cambiati")
    @patch("tools.ombra_calcolo.test_mirati.moduli_di_test")
    def test_file_con_test_restituisce_moduli_mirati(self, mock_moduli_di_test, mock_file_cambiati):
        mock_file_cambiati.return_value = ["tools/calcolo.py"]
        mock_moduli_di_test.return_value = ["tests/test_calcolo.py", "tests/test_extra.py"]
        with patch("tools.ombra_calcolo.land_senza_rifare.FILE_CONDIVISI", set()):
            with patch("tools.ombra_calcolo.land_senza_rifare.CARTELLE_CONDIVISE", ("shared/",)):
                risultato = ombra_calcolo.ombra(self.base, self.worktree)
        self.assertEqual(risultato["moduli"], ["tests/test_calcolo.py", "tests/test_extra.py"])
        self.assertFalse(risultato["suite_intera"])
        self.assertEqual(risultato["motivo"], "")

    @patch("tools.ombra_calcolo.test_mirati.file_cambiati")
    def test_eccezione_value_error_restituisce_suite_intera(self, mock_file_cambiati):
        mock_file_cambiati.side_effect = ValueError("errore")
        risultato = ombra_calcolo.ombra(self.base, self.worktree)
        self.assertEqual(risultato["moduli"], [])
        self.assertTrue(risultato["suite_intera"])
        self.assertEqual(risultato["motivo"], "non calcolabile")

    @patch("tools.ombra_calcolo.test_mirati.file_cambiati")
    def test_eccezione_os_error_restituisce_suite_intera(self, mock_file_cambiati):
        mock_file_cambiati.side_effect = OSError("errore filesystem")
        risultato = ombra_calcolo.ombra(self.base, self.worktree)
        self.assertEqual(risultato["moduli"], [])
        self.assertTrue(risultato["suite_intera"])
        self.assertEqual(risultato["motivo"], "non calcolabile")

    def test_funzione_esito_struttura_corretta(self):
        esito = ombra_calcolo._esito(["a", "b"], True, "motivo test")
        self.assertEqual(esito, {"moduli": ["a", "b"], "suite_intera": True, "motivo": "motivo test"})

    @patch("tools.ombra_calcolo.land_senza_rifare.FILE_CONDIVISI", {"a.py"})
    @patch("tools.ombra_calcolo.land_senza_rifare.CARTELLE_CONDIVISE", ("shared/",))
    def test_file_condiviso_primo_trovato(self):
        # _file_condiviso deve restituire il primo file che matcha
        cambiati = ["b.py", "a.py", "shared/x.py"]
        risultato = ombra_calcolo._file_condiviso(cambiati)
        self.assertEqual(risultato, "a.py")

    @patch("tools.ombra_calcolo.land_senza_rifare.FILE_CONDIVISI", set())
    @patch("tools.ombra_calcolo.land_senza_rifare.CARTELLE_CONDIVISE", ("shared/",))
    def test_cartella_condivisa_primo_trovato(self):
        cambiati = ["b.py", "shared/x.py", "shared/y.py"]
        risultato = ombra_calcolo._file_condiviso(cambiati)
        self.assertEqual(risultato, "shared/x.py")

    @patch("tools.ombra_calcolo.land_senza_rifare.FILE_CONDIVISI", set())
    @patch("tools.ombra_calcolo.land_senza_rifare.CARTELLE_CONDIVISE", ("shared/",))
    def test_nessun_file_condiviso_restituisce_none(self):
        cambiati = ["a.py", "b.py"]
        risultato = ombra_calcolo._file_condiviso(cambiati)
        self.assertIsNone(risultato)


if __name__ == "__main__":
    unittest.main()
