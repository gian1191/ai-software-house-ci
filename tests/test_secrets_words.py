"""Test per il rilevamento di parole riservate in find_secrets."""
import unittest
from tools.workspace import find_secrets


class TestSecretsWords(unittest.TestCase):
    def test_parola_riservata_rilevata_con_words(self):
        """Una riga aggiunta contenente 'Acme' viene segnalata con words=['acme'].""" 
        diff = """--- a/project.py
+++ b/project.py
@@ -1,3 +1,4 @@
 def hello():
     print("Hello")
+    # Acme Corp project
     return 42
"""
        result = find_secrets(diff, words=["acme"])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["file"], "project.py")
        self.assertEqual(result[0]["line"], 3)
        self.assertEqual(result[0]["kind"], "parola riservata")

    def test_parola_riservata_non_rilevata_senza_words(self):
        """Stesso diff ma senza words non produce 'parola riservata'."""
        diff = """--- a/project.py
+++ b/project.py
@@ -1,3 +1,4 @@
 def hello():
     print("Hello")
+    # Acme Corp project
     return 42
"""
        result = find_secrets(diff, words=None)
        # Deve non contenere nessun elemento con kind "parola riservata"
        reserved = [r for r in result if r["kind"] == "parola riservata"]
        self.assertEqual(len(reserved), 0)

    def test_parola_mai_nel_risultato(self):
        """La parola riservata non appare mai in nessun valore del risultato."""
        diff = """--- a/file.txt
+++ b/file.txt
@@ -1 +1,2 @@
 existing
+Acme secret data
"""
        result = find_secrets(diff, words=["acme"])
        for item in result:
            for val in item.values():
                self.assertNotIn("acme", str(val).lower())
                self.assertNotIn("Acme", str(val))


if __name__ == "__main__":
    unittest.main()
