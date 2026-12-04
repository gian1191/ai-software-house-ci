import unittest
import tempfile
import json
from pathlib import Path

from tools.revisione_firma import scrivi, verifica


class TestRevisioneFirmaFile(unittest.TestCase):
    """Test per le funzioni scrivi e verifica del file di revisione."""

    def setUp(self):
        """Imposta una directory temporanea e una chiave di prova."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.radice = self.temp_dir.name
        self.chiave = b"chiave-di-prova"
        self.tema = "test-tema"
        self.commit = "abc123"
        self.impronta = "impronta123"
        self.esito_approvato = {"approvato": True, "note": "ok"}
        self.esito_bocciato = {"approvato": False, "motivo": "non va bene"}

    def tearDown(self):
        """Pulisce la directory temporanea."""
        self.temp_dir.cleanup()

    def _percorso_file(self, tema: str | None = None) -> Path:
        """Restituisce il percorso del file di revisione per il tema dato."""
        t = tema or self.tema
        return Path(self.radice) / "runs/revisioni" / f"{t}.json"

    def test_scrivi_e_verifica_stessi_dati_successo(self):
        """scrivi + verifica con stessi dati -> (True, '')."""
        scrivi(self.radice, self.tema, self.commit, self.impronta, self.esito_approvato, self.chiave)
        
        ok, motivo = verifica(self.radice, self.tema, self.commit, self.impronta, self.chiave)
        
        self.assertTrue(ok)
        self.assertEqual(motivo, "")
        
        # Verifica che il file esista e abbia i campi corretti
        percorso = self._percorso_file()
        self.assertTrue(percorso.exists())
        dati = json.loads(percorso.read_text(encoding="utf-8"))
        self.assertEqual(dati["tema"], self.tema)
        self.assertEqual(dati["commit"], self.commit)
        self.assertEqual(dati["impronta"], self.impronta)
        self.assertEqual(dati["esito"], self.esito_approvato)
        self.assertIn("firma", dati)
        self.assertEqual(len(dati["firma"]), 64)

    def test_verifica_impronta_diversa_fallisce_cambiato(self):
        """verifica con impronta diversa -> False e motivo contiene 'cambiato'."""
        scrivi(self.radice, self.tema, self.commit, self.impronta, self.esito_approvato, self.chiave)
        
        ok, motivo = verifica(self.radice, self.tema, self.commit, "impronta-diversa", self.chiave)
        
        self.assertFalse(ok)
        self.assertIn("cambiato", motivo.lower())

    def test_verifica_commit_diverso_fallisce_cambiato(self):
        """verifica con commit diverso -> False e motivo contiene 'cambiato'."""
        scrivi(self.radice, self.tema, self.commit, self.impronta, self.esito_approvato, self.chiave)
        
        ok, motivo = verifica(self.radice, self.tema, "commit-diverso", self.impronta, self.chiave)
        
        self.assertFalse(ok)
        self.assertIn("cambiato", motivo.lower())

    def test_verifica_file_modificato_a_mano_fallisce_manomesso(self):
        """File modificato a mano (cambia impronta nel JSON) -> False e 'manomesso'."""
        scrivi(self.radice, self.tema, self.commit, self.impronta, self.esito_approvato, self.chiave)
        
        # Modifica il file a mano: cambia l'impronta nel JSON
        percorso = self._percorso_file()
        dati = json.loads(percorso.read_text(encoding="utf-8"))
        dati["impronta"] = "impronta-manomessa"
        percorso.write_text(json.dumps(dati, ensure_ascii=False, indent=2), encoding="utf-8")
        
        ok, motivo = verifica(self.radice, self.tema, self.commit, self.impronta, self.chiave)
        
        self.assertFalse(ok)
        self.assertIn("manomesso", motivo.lower())

    def test_verifica_esito_bocciato_fallisce_bocciato(self):
        """esito {'approvato': False} firmato bene -> False e 'bocciato'."""
        scrivi(self.radice, self.tema, self.commit, self.impronta, self.esito_bocciato, self.chiave)
        
        ok, motivo = verifica(self.radice, self.tema, self.commit, self.impronta, self.chiave)
        
        self.assertFalse(ok)
        self.assertIn("bocciato", motivo.lower())

    def test_verifica_file_assente_fallisce_manca_revisione(self):
        """File assente -> False e 'manca la revisione'."""
        ok, motivo = verifica(self.radice, "tema-inesistente", self.commit, self.impronta, self.chiave)
        
        self.assertFalse(ok)
        self.assertIn("manca la revisione", motivo.lower())

    def test_verifica_chiave_none_fallisce_chiave(self):
        """chiave None -> False e 'chiave'."""
        ok, motivo = verifica(self.radice, self.tema, self.commit, self.impronta, None)
        
        self.assertFalse(ok)
        self.assertIn("chiave", motivo.lower())

    def test_verifica_json_rotto_fallisce_rotto(self):
        """JSON rotto (testo non JSON nel file) -> False e 'rotto'."""
        # Crea la cartella e un file non-JSON
        cartella = Path(self.radice) / "runs/revisioni"
        cartella.mkdir(parents=True, exist_ok=True)
        percorso = cartella / f"{self.tema}.json"
        percorso.write_text("questo non è json valido", encoding="utf-8")
        
        ok, motivo = verifica(self.radice, self.tema, self.commit, self.impronta, self.chiave)
        
        self.assertFalse(ok)
        self.assertIn("rotto", motivo.lower())


if __name__ == "__main__":
    unittest.main()
