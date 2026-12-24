import unittest
import tempfile
import os
from pathlib import Path
from unittest.mock import patch

from tools.revisione_firma import (
    percorso_chiave,
    leggi_chiave,
    impronta,
    firma,
)


class TestRevisioneFirmaBase(unittest.TestCase):
    """Test base per la libreria di firma delle revisioni."""

    def test_legge_chiave_file_assente_ritorna_none_e_non_crea(self):
        """leggi_chiave() senza file ritorna None e non crea il file."""
        with tempfile.TemporaryDirectory() as tmpdir:
            key_path = Path(tmpdir) / "chiave-finta"
            with patch.dict(os.environ, {"REVISORE_CHIAVE": str(key_path)}, clear=True):
                risultato = leggi_chiave(crea=False)
                self.assertIsNone(risultato)
                self.assertFalse(key_path.exists())

    def test_legge_chiave_crea_true_genera_32_byte_permessi_600_e_ritorna_stessi_byte(self):
        """leggi_chiave(crea=True) crea file 32 byte con permessi 0o600; seconda chiamata identica."""
        with tempfile.TemporaryDirectory() as tmpdir:
            key_path = Path(tmpdir) / "chiave-finta"
            with patch.dict(os.environ, {"REVISORE_CHIAVE": str(key_path)}, clear=True):
                # Prima chiamata: crea la chiave
                chiave1 = leggi_chiave(crea=True)
                self.assertIsNotNone(chiave1)
                self.assertEqual(len(chiave1), 32)
                self.assertTrue(key_path.exists())
                # Verifica permessi 0o600
                mode = os.stat(key_path).st_mode & 0o777
                self.assertEqual(mode, 0o600)
                
                # Seconda chiamata: ritorna gli stessi byte
                chiave2 = leggi_chiave(crea=False)
                self.assertEqual(chiave1, chiave2)

    def test_percorso_chiave_senza_variabile_usa_default(self):
        """percorso_chiave() senza REVISORE_CHIAVE termina con revisore.key."""
        # HOME resta: nel recinto del Mac il sistema non dice qual è la cartella personale di chi lavora
        with patch.dict(os.environ, {"HOME": "/casa-finta"}, clear=True):
            # Rimuove REVISORE_CHIAVE se presente
            if "REVISORE_CHIAVE" in os.environ:
                del os.environ["REVISORE_CHIAVE"]
            percorso = percorso_chiave()
            self.assertTrue(str(percorso).endswith("revisore.key"))
            self.assertIn(".config", str(percorso))
            self.assertIn("ai-house", str(percorso))
            self.assertTrue(percorso.is_relative_to("/casa-finta"))

    def test_impronta_deterministica_64_caratteri_diversa_per_input_diversi(self):
        """impronta('a') == impronta('a') e != impronta('b') e ha 64 caratteri."""
        impronta_a1 = impronta("a")
        impronta_a2 = impronta("a")
        impronta_b = impronta("b")
        
        self.assertEqual(impronta_a1, impronta_a2)
        self.assertNotEqual(impronta_a1, impronta_b)
        self.assertEqual(len(impronta_a1), 64)
        self.assertEqual(len(impronta_b), 64)
        # Verifica che sia esadecimale valido
        int(impronta_a1, 16)
        int(impronta_b, 16)

    def test_firma_deterministica_cambia_con_chiave_tema_commit_impronta(self):
        """firma() uguale a se stessa, cambia se varia chiave, tema, commit, impronta o esito."""
        chiave = b"k" * 32
        tema = "t"
        commit = "c"
        impronta_diff = "i"
        esito = {"approvato": False}
        
        # Stessa firma per stessi input
        firma1 = firma(chiave, tema, commit, impronta_diff, esito)
        self.assertEqual(firma(chiave, tema, commit, impronta_diff, esito), firma1)

        # Cambia chiave
        self.assertNotEqual(firma(b"k2" * 16, tema, commit, impronta_diff, esito), firma1)

        # Cambia tema
        self.assertNotEqual(firma(chiave, "t2", commit, impronta_diff, esito), firma1)

        # Cambia commit
        self.assertNotEqual(firma(chiave, tema, "c2", impronta_diff, esito), firma1)

        # Cambia impronta
        self.assertNotEqual(firma(chiave, tema, commit, "i2", esito), firma1)

        # Cambia esito (B02: il verdetto è dentro la firma)
        self.assertNotEqual(firma(chiave, tema, commit, impronta_diff, {"approvato": True}), firma1)

        # Lunghezza 64 caratteri (HMAC-SHA256 hex)
        self.assertEqual(len(firma1), 64)
        self.assertTrue(all(c in "0123456789abcdef" for c in firma1))


if __name__ == "__main__":
    unittest.main()
