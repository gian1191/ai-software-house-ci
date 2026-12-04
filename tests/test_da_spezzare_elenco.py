"""Test per il modulo da_spezzare_elenco."""
import unittest
from unittest.mock import patch
from pathlib import Path
import tempfile

import tools.da_spezzare_elenco as dse


class TestDaSpezzareElenco(unittest.TestCase):
    def test_import_modulo_non_fallisce(self):
        """Verifica che l'import del modulo non sollevi eccezioni."""
        # Se l'import fallisce, il test fallisce automaticamente
        self.assertTrue(hasattr(dse, "nomi"))
        self.assertTrue(hasattr(dse, "da_spezzare"))

    def test_nomi_senza_doppioni_in_ordine(self):
        """nomi() restituisce i nomi univoci nell'ordine di prima comparsa."""
        with tempfile.TemporaryDirectory() as d:
            percorso = Path(d) / "fila-stato.txt"
            percorso.write_text("a\nb\na\nc\nb\n", encoding="utf-8")
            self.assertEqual(dse.nomi(percorso), ["a", "b", "c"])

    def test_da_spezzare_con_regola_patch(self):
        """da_spezzare usa la regola azione e filtra correttamente."""
        with tempfile.TemporaryDirectory() as d:
            percorso = Path(d) / "fila-stato.txt"
            # Due ordini: 'a' con 2 righe, 'b' con 3 righe
            percorso.write_text("a riga1\na riga2\nb riga1\nb riga2\nb riga3\n", encoding="utf-8")

            # Patch: azione restituisce "spezza" solo per 'b'
            with patch("tools.da_spezzare_elenco.spezza_dopo_bocciature.azione") as mock_azione:
                mock_azione.side_effect = lambda nome, righe: "spezza" if nome == "b" else "mantieni"
                self.assertEqual(dse.da_spezzare(percorso), ["b"])

    def test_registro_vuoto_restituisce_lista_vuota(self):
        """File inesistente o vuoto -> lista vuota per entrambe le funzioni."""
        with tempfile.TemporaryDirectory() as d:
            percorso = Path(d) / "inesistente.txt"
            self.assertEqual(dse.nomi(percorso), [])
            self.assertEqual(dse.da_spezzare(percorso), [])

            # File vuoto
            percorso.write_text("", encoding="utf-8")
            self.assertEqual(dse.nomi(percorso), [])
            self.assertEqual(dse.da_spezzare(percorso), [])

            # Solo spazi
            percorso.write_text("   \n\n\t  \n", encoding="utf-8")
            self.assertEqual(dse.nomi(percorso), [])
            self.assertEqual(dse.da_spezzare(percorso), [])


if __name__ == "__main__":
    unittest.main()

