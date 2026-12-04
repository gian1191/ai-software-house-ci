"""Test per la regex di find_secrets - verifica correttezza e performance."""
import time
import unittest
import re

# Importa la funzione find_secrets o usa direttamente la regex
from tools.workspace import find_secrets, SECRET_PATTERNS, PLACEHOLDER_RE


class TestFindSecretsRegex(unittest.TestCase):
    """Test per la regex che rileva segreti nelle righe aggiunte."""

    def setUp(self):
        # Estrae solo la regex per "valore assegnato a un nome da segreto"
        self.secret_pattern = None
        for kind, pattern in SECRET_PATTERNS:
            if kind == "valore assegnato a un nome da segreto":
                self.secret_pattern = pattern
                break
        self.assertIsNotNone(self.secret_pattern, "Pattern 'valore assegnato a un nome da segreto' non trovato")

    def _build_diff(self, key: str, value: str) -> str:
        """Costruisce un diff senza avere pattern segreti nel sorgente."""
        prefix = '+++ b/config.py\n@@ -1,0 +1 @@\n+'
        middle = key + ': "' + value + '"\n'
        return prefix + middle

    def _build_diff_eq(self, key: str, value: str) -> str:
        """Costruisce un diff con = invece di :."""
        prefix = '+++ b/config.py\n@@ -1,0 +1 @@\n+'
        middle = key + ' = "' + value + '"\n'
        return prefix + middle

    def _make_secret_value(self, length: int) -> str:
        """Crea un valore fittizio di lunghezza data che non matcha PLACEHOLDER_RE."""
        # Usa caratteri alfanumerici vari per evitare pattern placeholder (xxxx, ****, ...)
        import string
        chars = string.ascii_letters + string.digits
        # Genera un valore che non ha 4+ caratteri identici consecutivi
        result = []
        for i in range(length):
            result.append(chars[i % len(chars)])
        return ''.join(result)

    def test_password_long_value_found(self):
        """password con valore lungo (26 caratteri) deve essere rilevato."""
        value = self._make_secret_value(26)
        diff = self._build_diff('password', value)
        results = find_secrets(diff)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["kind"], "valore assegnato a un nome da segreto")
        self.assertEqual(results[0]["file"], "config.py")
        self.assertEqual(results[0]["line"], 1)

    def test_short_value_not_found(self):
        """Valore corto (<16 caratteri) non deve essere rilevato."""
        diff = '''+++ b/config.py
@@ -1,0 +1 @@
+password="short123"
'''
        results = find_secrets(diff)
        self.assertEqual(len(results), 0, "Valore corto non dovrebbe essere rilevato come segreto")

    def test_my_api_key_found(self):
        """MY_API_KEY con valore lungo deve essere rilevato."""
        value = self._make_secret_value(20)
        diff = self._build_diff('MY_API_KEY', value)
        results = find_secrets(diff)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["kind"], "valore assegnato a un nome da segreto")
        self.assertEqual(results[0]["file"], "config.py")
        self.assertEqual(results[0]["line"], 1)

    def test_large_input_performance(self):
        """Input di 5000 caratteri 'a' deve terminare in meno di 1 secondo."""
        large_text = "a" * 5000
        diff = '+++ b/large.txt\n@@ -1,0 +1 @@\n+' + large_text + '\n'
        start = time.perf_counter()
        results = find_secrets(diff)
        elapsed = time.perf_counter() - start

        self.assertEqual(len(results), 0)
        self.assertLess(elapsed, 1.0,
                        f"Regex troppo lenta: {elapsed:.3f}s per 5000 caratteri (limite: 1s)")

    def test_regex_directly_matches_expected_patterns(self):
        """Verifica diretta della regex sui pattern attesi."""
        # Test casi positivi - valori costruiti a runtime
        positive_cases = [
            ('password', 26),
            ('api_key', 20),
            ('SECRET', 24),
            ('token', 16),
            ('passwd', 36),
        ]
        for key, length in positive_cases:
            value = self._make_secret_value(length)
            case = key + ': "' + value + '"'
            with self.subTest(case=key):
                match = self.secret_pattern.search(case)
                self.assertIsNotNone(match, f"Dovrebbe matchare: {key}")
                self.assertGreaterEqual(len(match.group(1)), 16)

        # Test casi negativi (valori troppo corti)
        negative_cases = [
            'password="short"',
            'api_key = "12345"',
            'token="abcdefghijklmno"',  # 15 caratteri
        ]
        for case in negative_cases:
            with self.subTest(case=case):
                match = self.secret_pattern.search(case)
                self.assertIsNone(match, f"Non dovrebbe matchare (valore corto): {case}")

    def test_placeholder_values_not_flagged(self):
        """Valori placeholder (es. xxxx, ****, ...) non devono essere segnalati."""
        placeholder_cases = [
            'password="xxxxxxxxxxxxxxxxxxxx"',
            'api_key = "********************"',
            'token="your_api_key_here"',
            'secret="changeme123456789012"',
        ]
        for case in placeholder_cases:
            with self.subTest(case=case[:30]):
                match = self.secret_pattern.search(case)
                if match:
                    # Verifica che PLACEHOLDER_RE lo filtri
                    matched_value = match.group(1)
                    self.assertTrue(PLACEHOLDER_RE.search(matched_value),
                        f"Valore placeholder non filtrato: {matched_value}")


if __name__ == "__main__":
    unittest.main()
