"""Test di regressione e performance per step_title (evita regex super-lineari)."""
import unittest
import time
from tools.visual_office import step_title


class TestStepTitle(unittest.TestCase):
    """Verifica che step_title mantenga lo stesso comportamento dopo la riscrittura senza regex."""

    def test_prefisso_obiettivo(self):
        """Caso con prefisso 'Obiettivo:' (case-insensitive)."""
        body = "Obiettivo: Creare una nuova funzione per l'autenticazione. File: auth.py"
        result = step_title(body)
        self.assertEqual(result, "Creare una nuova funzione per l'autenticazione")

    def test_numero_iniziale(self):
        """Caso con numero iniziale tipo '1. '."""
        body = "1. Implementare il login utente con JWT. Files: login.py, token.py"
        result = step_title(body)
        self.assertEqual(result, "Implementare il login utente con JWT")

    def test_file_marker(self):
        """Caso con marker ' File:' che tronca il testo."""
        body = "Aggiungere validazione input. File: validator.py - dettagli implementazione"
        result = step_title(body)
        self.assertEqual(result, "Aggiungere validazione input")

    def test_senza_punteggiatura(self):
        """Caso senza punteggiatura finale: restituisce tutto il testo pulito."""
        body = "Aggiornare la documentazione del progetto"
        result = step_title(body)
        self.assertEqual(result, "Aggiornare la documentazione del progetto")

    def test_stringa_vuota(self):
        """Caso stringa vuota: restituisce stringa vuota o fallback."""
        body = ""
        result = step_title(body)
        self.assertEqual(result, "")

    def test_performance_5000_chars(self):
        """Input da 5000 caratteri deve completare in < 1 secondo (no super-linear)."""
        # Costruisce un testo lungo con pattern che potrebbero causare backtracking nelle vecchie regex
        long_text = "Obiettivo: " + "A" * 4980 + " File: test.py"
        start = time.perf_counter()
        # Passa un limit grande per evitare il troncamento a 200 caratteri (comportamento identico all'originale)
        result = step_title(long_text, limit=5000)
        elapsed = time.perf_counter() - start
        self.assertLess(elapsed, 1.0, f"step_title ha impiegato {elapsed:.3f}s, deve essere < 1s")
        # Il risultato deve essere la stringa di A (senza prefisso, senza " File: ...", senza troncamento)
        self.assertEqual(result, "A" * 4980)


if __name__ == "__main__":
    unittest.main()
