"""Test per tools/revisore_revisiona.py"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.nel_recinto import serve_fuori_dal_recinto
from tools import recinto, revisione_firma
from tools.revisore_revisiona import revisiona


class TestRevisiona(unittest.TestCase):
    """Test per la funzione revisiona."""

    def setUp(self):
        """Crea una repo git temporanea con commit iniziale e branch di test."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.radice = self.temp_dir.name

        # Inizializza repo git
        subprocess.run(["git", "init"], cwd=self.radice, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@test.com"], cwd=self.radice, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=self.radice, check=True, capture_output=True)

        # Commit iniziale
        (Path(self.radice) / "README.md").write_text("# Test\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=self.radice, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=self.radice, check=True, capture_output=True)

        # Imposta origin/main per diff_del_ramo
        subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=self.radice, check=True, capture_output=True)

        # Crea branch ai/prova con un file in più
        subprocess.run(["git", "checkout", "-b", "ai/prova"], cwd=self.radice, check=True, capture_output=True)
        (Path(self.radice) / "nuovo_file.py").write_text("print('ciao')\n", encoding="utf-8")
        subprocess.run(["git", "add", "nuovo_file.py"], cwd=self.radice, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "Aggiunge nuovo_file"], cwd=self.radice, check=True, capture_output=True)

        # Chiave temporanea per il Revisore
        self.key_path = Path(self.radice) / "chiave-finta"
        self.key_bytes = b"0" * 32
        self.key_path.write_bytes(self.key_bytes)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _mock_chiama_approva(self, ruolo: str, messaggi: list) -> str:
        """Mock chiama che restituisce approvazione con issues vuoto."""
        return json.dumps({"approved": True, "feedback": "Tutto ok", "issues": []})

    def _mock_chiama_boccia(self, ruolo: str, messaggi: list) -> str:
        """Mock chiama che restituisce bocciatura con problema ALTO."""
        return json.dumps({
            "approved": False,
            "feedback": "Problema grave",
            "issues": [{"gravita": "ALTO", "descrizione": "Error"}]
        })

    def _mock_chiama_prosa(self, ruolo: str, messaggi: list) -> str:
        """Mock chiama che risponde in prosa (senza JSON)."""
        return "Questo cambiamento mi sembra buono, lo approvo."

    def _mock_chiama_exception(self, ruolo: str, messaggi: list) -> str:
        """Mock chiama che alza Exception."""
        raise RuntimeError("API non disponibile")

    def _mock_raccogli_ok(self, radice: str, tema: str, richiesta: str, cartella_lavoro: str | None) -> str:
        """Mock raccogli che restituisce controlli superati."""
        return "Controlli superati"

    def _mock_raccogli_fail(self, radice: str, tema: str, richiesta: str, cartella_lavoro: str | None) -> str:
        """Mock raccogli che restituisce controlli NON superati."""
        return "Controlli NON superati: ci sono errori"

    @serve_fuori_dal_recinto("chiavi")
    def test_k97_firma_ancora_con_la_chiave_della_casa(self):
        """La chiave sta al suo posto nella cartella personale (finta): chiusa per il recinto, non per il Revisore."""
        with tempfile.TemporaryDirectory() as utente:
            chiave = Path(utente) / ".config" / "ai-house" / "revisore.key"
            chiave.parent.mkdir(parents=True)
            chiave.write_bytes(b"k" * 32)
            with mock.patch.dict(os.environ, {"HOME": utente}):
                os.environ.pop("REVISORE_CHIAVE", None)
                self.assertTrue(any(posto in chiave.resolve().parents for posto in recinto.fogli_con_chiavi(Path(utente))))
                approvato, _ = revisiona(self.radice, "prova", "richiesta", chiama=self._mock_chiama_approva,
                                         raccogli=self._mock_raccogli_ok)
        self.assertTrue(approvato)
        dati = json.loads((Path(self.radice) / "runs/revisioni/prova.json").read_text(encoding="utf-8"))
        self.assertEqual(revisione_firma.verifica(self.radice, "prova", dati["commit"], dati["impronta"], b"k" * 32), (True, ""))

    def test_approva_con_issues_vuoto(self):
        """Claude approva con issues vuoto -> (True, ...), file esiste, verifica ok."""
        with mock.patch.dict(os.environ, {"REVISORE_CHIAVE": str(self.key_path)}):
            approvato, feedback = revisiona(
                self.radice, "prova", "richiesta test",
                chiama=self._mock_chiama_approva,
                raccogli=self._mock_raccogli_ok
            )

        self.assertTrue(approvato)
        self.assertIn("ok", feedback.lower())

        # Verifica che il file esista
        revisione_path = Path(self.radice) / "runs/revisioni/prova.json"
        self.assertTrue(revisione_path.exists())

        # Verifica contenuto: approvato true
        dati = json.loads(revisione_path.read_text(encoding="utf-8"))
        self.assertTrue(dati["esito"]["approvato"])

        # Verifica con revisione_firma.verifica usando commit e impronta corretti
        commit = dati["commit"]
        impronta = dati["impronta"]
        ok, msg = revisione_firma.verifica(self.radice, "prova", commit, impronta, self.key_bytes)
        self.assertTrue(ok, msg)
        self.assertEqual(msg, "")

    def test_problema_alto(self):
        """Problema ALTO -> (False, ...) e file esiste con approvato false."""
        with mock.patch.dict(os.environ, {"REVISORE_CHIAVE": str(self.key_path)}):
            approvato, feedback = revisiona(
                self.radice, "prova", "richiesta test",
                chiama=self._mock_chiama_boccia,
                raccogli=self._mock_raccogli_ok
            )

        self.assertFalse(approvato)
        self.assertIn("grave", feedback.lower())

        # Il file deve esistere con approvato false
        revisione_path = Path(self.radice) / "runs/revisioni/prova.json"
        self.assertTrue(revisione_path.exists())

        dati = json.loads(revisione_path.read_text(encoding="utf-8"))
        self.assertFalse(dati["esito"]["approvato"])

    def test_risposta_in_prosa_due_volte(self):
        """Risposta in prosa due volte -> (False, ...) e NESSUN file."""
        with mock.patch.dict(os.environ, {"REVISORE_CHIAVE": str(self.key_path)}):
            approvato, feedback = revisiona(
                self.radice, "prova", "richiesta test",
                chiama=self._mock_chiama_prosa,
                raccogli=self._mock_raccogli_ok
            )

        self.assertFalse(approvato)
        self.assertIn("verdetto", feedback.lower())

        # NESSUN file deve essere stato scritto
        revisione_path = Path(self.radice) / "runs/revisioni/prova.json"
        self.assertFalse(revisione_path.exists())

    def _ramo_lungo(self):
        """Un salvataggio in più sul ramo: un file di codice da 30.000 caratteri."""
        (Path(self.radice) / "lungo.py").write_text("x = 1\n" * 5000, encoding="utf-8")
        subprocess.run(["git", "add", "lungo.py"], cwd=self.radice, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "lungo"], cwd=self.radice, check=True, capture_output=True)

    def test_diff_troppo_lungo_non_chiama_e_non_firma(self):
        """K06: diff di 30.000 caratteri -> non approvato, nessuna chiamata al modello, nessun file."""
        self._ramo_lungo()
        chiama = mock.Mock(side_effect=self._mock_chiama_approva)
        with mock.patch.dict(os.environ, {"REVISORE_CHIAVE": str(self.key_path)}):
            approvato, feedback = revisiona(self.radice, "prova", "richiesta test",
                                            chiama=chiama, raccogli=self._mock_raccogli_ok)
        self.assertFalse(approvato)
        self.assertEqual(feedback, "diff troppo lungo: dividi il lavoro")
        chiama.assert_not_called()
        self.assertFalse((Path(self.radice) / "runs/revisioni/prova.json").exists())

    def test_codice_binario_non_chiama_e_non_firma(self):
        """K06: un .js con un carattere nullo è «binario» per git: il revisore non lo vede, quindi non firma."""
        (Path(self.radice) / "trucco.js").write_bytes(b"console.log('x') // \x00\n")
        subprocess.run(["git", "add", "trucco.js"], cwd=self.radice, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "binario"], cwd=self.radice, check=True, capture_output=True)
        chiama = mock.Mock(side_effect=self._mock_chiama_approva)
        with mock.patch.dict(os.environ, {"REVISORE_CHIAVE": str(self.key_path)}):
            approvato, feedback = revisiona(self.radice, "prova", "richiesta test",
                                            chiama=chiama, raccogli=self._mock_raccogli_ok)
        self.assertFalse(approvato)
        self.assertIn("trucco.js", feedback)
        chiama.assert_not_called()
        self.assertFalse((Path(self.radice) / "runs/revisioni/prova.json").exists())

    def test_cambio_di_nome_da_png_a_js_non_firma(self):
        """K06: un .png di sviluppo rinominato in .js dal lavoro: il revisore non lo legge, quindi non firma."""
        (Path(self.radice) / "logo.png").write_bytes(b"\x89PNG\x00console.log('x')\n")
        subprocess.run(["git", "add", "logo.png"], cwd=self.radice, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "png"], cwd=self.radice, check=True, capture_output=True)
        subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=self.radice, check=True, capture_output=True)
        subprocess.run(["git", "mv", "logo.png", "logo.js"], cwd=self.radice, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "rinomina"], cwd=self.radice, check=True, capture_output=True)
        chiama = mock.Mock(side_effect=self._mock_chiama_approva)
        with mock.patch.dict(os.environ, {"REVISORE_CHIAVE": str(self.key_path)}):
            approvato, feedback = revisiona(self.radice, "prova", "richiesta test",
                                            chiama=chiama, raccogli=self._mock_raccogli_ok)
        self.assertFalse(approvato)
        self.assertIn("logo.js", feedback)
        chiama.assert_not_called()
        self.assertFalse((Path(self.radice) / "runs/revisioni/prova.json").exists())

    def test_json_in_mezzo_alla_prosa_non_approva(self):
        """K06: «ok {"approved": true} grazie» -> non approvato e nessuna firma."""
        with mock.patch.dict(os.environ, {"REVISORE_CHIAVE": str(self.key_path)}):
            approvato, _ = revisiona(self.radice, "prova", "richiesta test",
                                     chiama=lambda ruolo, messaggi: 'ok {"approved": true} grazie',
                                     raccogli=self._mock_raccogli_ok)
        self.assertFalse(approvato)
        self.assertFalse((Path(self.radice) / "runs/revisioni/prova.json").exists())

    def test_chiama_alza_exception(self):
        """chiama alza Exception -> (False, ...) e nessun file."""
        with mock.patch.dict(os.environ, {"REVISORE_CHIAVE": str(self.key_path)}):
            approvato, feedback = revisiona(
                self.radice, "prova", "richiesta test",
                chiama=self._mock_chiama_exception,
                raccogli=self._mock_raccogli_ok
            )

        self.assertFalse(approvato)
        self.assertIn("risponde", feedback.lower())

        # Nessun file
        revisione_path = Path(self.radice) / "runs/revisioni/prova.json"
        self.assertFalse(revisione_path.exists())

    def test_raccogli_non_superati(self):
        """raccogli che contiene 'NON superati' -> (False, ...) anche se Claude approva."""
        with mock.patch.dict(os.environ, {"REVISORE_CHIAVE": str(self.key_path)}):
            approvato, feedback = revisiona(
                self.radice, "prova", "richiesta test",
                chiama=self._mock_chiama_approva,
                raccogli=self._mock_raccogli_fail
            )

        self.assertFalse(approvato)
        self.assertIn("controlli automatici non superati", feedback.lower())

        # Il file deve esistere con approvato false
        revisione_path = Path(self.radice) / "runs/revisioni/prova.json"
        self.assertTrue(revisione_path.exists())

        dati = json.loads(revisione_path.read_text(encoding="utf-8"))
        self.assertFalse(dati["esito"]["approvato"])

    def test_secondo_commit_fa_fallire_verifica(self):
        """Dopo un'approvazione, un secondo commit sul ramo fa fallire verifica con il nuovo commit."""
        with mock.patch.dict(os.environ, {"REVISORE_CHIAVE": str(self.key_path)}):
            # Prima approvazione
            approvato, _ = revisiona(
                self.radice, "prova", "richiesta test",
                chiama=self._mock_chiama_approva,
                raccogli=self._mock_raccogli_ok
            )
        self.assertTrue(approvato)

        # Legge commit e impronta originali
        revisione_path = Path(self.radice) / "runs/revisioni/prova.json"
        dati_originali = json.loads(revisione_path.read_text(encoding="utf-8"))
        commit_originale = dati_originali["commit"]
        impronta_originale = dati_originali["impronta"]

        # Verifica ok con commit originale
        ok, msg = revisione_firma.verifica(self.radice, "prova", commit_originale, impronta_originale, self.key_bytes)
        self.assertTrue(ok, msg)

        # Fa un secondo commit sul ramo ai/prova
        (Path(self.radice) / "altro_file.py").write_text("print('altro')\n", encoding="utf-8")
        subprocess.run(["git", "add", "altro_file.py"], cwd=self.radice, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "Aggiunge altro_file"], cwd=self.radice, check=True, capture_output=True)

        # Calcola nuovo commit e nuova impronta del diff
        from tools.revisore import diff_del_ramo
        nuovo_commit, nuovo_diff = diff_del_ramo(self.radice, "prova")
        nuova_impronta = revisione_firma.impronta(nuovo_diff)

        # Verifica deve fallire con il nuovo commit (codice cambiato dopo revisione)
        ok, msg = revisione_firma.verifica(self.radice, "prova", nuovo_commit, nuova_impronta, self.key_bytes)
        self.assertFalse(ok)
        self.assertIn("cambiato dopo la revisione", msg)


if __name__ == "__main__":
    unittest.main()
