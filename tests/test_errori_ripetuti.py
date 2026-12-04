"""Test per il modulo errori_ripetuti."""
import unittest
from tools.errori_ripetuti import firma, ripetuti, istruzione


class TestErroriRipetuti(unittest.TestCase):
    def test_firma_ignora_numero_riga(self):
        """Stesso errore a riga 9 e a riga 12 = stessa firma."""
        feedback1 = "tools/a.py:9: error: Argument 1 has incompatible type \"int\"; expected \"str\"  [arg-type]"
        feedback2 = "tools/a.py:12: error: Argument 1 has incompatible type \"int\"; expected \"str\"  [arg-type]"

        f1 = firma(feedback1)
        f2 = firma(feedback2)

        self.assertEqual(f1, f2)
        self.assertEqual(len(f1), 1)
        file_path, codice_messaggio = next(iter(f1))
        self.assertEqual(file_path, "tools/a.py")
        self.assertIn("arg-type", codice_messaggio)
        self.assertIn("incompatible type", codice_messaggio)

    def test_firma_ignora_note(self):
        """Le righe 'note:' vengono ignorate."""
        feedback = (
            "tools/a.py:10: error: Missing return statement  [return-value]\n"
            "tools/a.py:10: note: Function is missing a return statement\n"
            "tools/b.py:5: error: Unused import  [unused-import]"
        )

        f = firma(feedback)

        self.assertEqual(len(f), 2)
        file_paths = {fp for fp, _ in f}
        self.assertEqual(file_paths, {"tools/a.py", "tools/b.py"})

    def test_ripetuti_due_firme_uguali_torna_file(self):
        """Con due firme uguali nello storico, torna il file."""
        f1 = frozenset([("tools/a.py", "E302 expected 2 blank lines")])
        f2 = frozenset([("tools/a.py", "E302 expected 2 blank lines")])
        storico = [f1, f2]

        risultato = ripetuti(storico, minimo=2)

        self.assertEqual(risultato, ["tools/a.py"])

    def test_ripetuti_una_sola_firma_torna_vuoto(self):
        """Con una sola firma nello storico, torna lista vuota."""
        f1 = frozenset([("tools/a.py", "E302 expected 2 blank lines")])
        storico = [f1]

        risultato = ripetuti(storico, minimo=2)

        self.assertEqual(risultato, [])

    def test_ripetuti_firme_diverse_torna_vuoto(self):
        """Con firme diverse nello storico, torna lista vuota."""
        f1 = frozenset([("tools/a.py", "E302 expected 2 blank lines")])
        f2 = frozenset([("tools/a.py", "E303 too many blank lines")])
        storico = [f1, f2]

        risultato = ripetuti(storico, minimo=2)

        self.assertEqual(risultato, [])

    def test_istruzione_lista_vuota_torna_vuoto(self):
        """istruzione con lista vuota torna stringa vuota."""
        self.assertEqual(istruzione([]), "")

    def test_istruzione_lista_non_vuota_contiene_per_intero_e_nome(self):
        """istruzione con lista non vuota contiene 'PER INTERO' e il nome del file."""
        risultato = istruzione(["tools/a.py"])
        self.assertIn("PER INTERO", risultato)
        self.assertIn("tools/a.py", risultato)
        self.assertIn("riscrivi", risultato.lower())


if __name__ == "__main__":
    unittest.main()
