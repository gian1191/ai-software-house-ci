import unittest
from unittest.mock import patch
from tools import revisione_land_firmata

class TestRevisioneLandFirmata(unittest.TestCase):

    @patch("tools.revisione_firma.verifica")
    def test_comando_senza_land_restituisce_none_e_non_chiama_verifica(self, mock_verifica):
        # Comando costruito in due pezzi come richiesto
        comando = "bash tools/session_sync.sh " + "sync"
        risultato = revisione_land_firmata.controlla(comando, "/tmp/radice", "commit123", "impronta456", b"chiave")
        self.assertIsNone(risultato)
        mock_verifica.assert_not_called()

    @patch("tools.revisione_firma.verifica")
    def test_land_con_verifica_ok_restituisce_none(self, mock_verifica):
        mock_verifica.return_value = (True, "")
        comando = "bash tools/session_sync.sh " + "land uno"
        risultato = revisione_land_firmata.controlla(comando, "/tmp/radice", "commit123", "impronta456", b"chiave")
        self.assertIsNone(risultato)
        mock_verifica.assert_called_once_with("/tmp/radice", "uno", "commit123", "impronta456", b"chiave")

    @patch("tools.revisione_firma.verifica")
    def test_land_con_verifica_fallita_restituisce_blocco_con_messaggio(self, mock_verifica):
        mock_verifica.return_value = (False, "firma diversa")
        comando = "bash tools/session_sync.sh " + "land uno"
        risultato = revisione_land_firmata.controlla(comando, "/tmp/radice", "commit123", "impronta456", b"chiave")
        
        self.assertIsNotNone(risultato)
        self.assertEqual(risultato[0], "blocca")
        self.assertIn("firma diversa", risultato[1])
        self.assertIn("Rilancia il Revisore", risultato[1])
        mock_verifica.assert_called_once_with("/tmp/radice", "uno", "commit123", "impronta456", b"chiave")

    @patch("tools.revisione_firma.verifica")
    def test_tema_estrato_correttamente_e_passato_a_verifica(self, mock_verifica):
        mock_verifica.return_value = (True, "")
        comando = "bash tools/session_sync.sh " + "land tema_complesso.123"
        revisione_land_firmata.controlla(comando, "/tmp/radice", "commit123", "impronta456", b"chiave")
        
        # Verifica che il tema passato a verifica sia esattamente quello estratto dalla regex
        args, _ = mock_verifica.call_args
        self.assertEqual(args[1], "tema_complesso.123")

if __name__ == "__main__":
    unittest.main()
