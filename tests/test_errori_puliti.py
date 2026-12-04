import unittest

from tools import errori_puliti

NOTA = "tests/test_x.py:106: note: By default the bodies of untyped functions are not checked, consider using --check-untyped-defs  [annotation-unchecked]"
ERRORE = "tools/y.py:11: error: Module \"tools\" has no attribute \"z\"  [attr-defined]"


class ErroriPulitiTest(unittest.TestCase):
    def test_toglie_la_nota_e_tiene_l_errore(self):
        pulito = errori_puliti.senza_note_inutili("\n".join([NOTA, NOTA, ERRORE]))
        self.assertEqual(pulito, ERRORE)

    def test_tiene_le_altre_note_di_mypy(self):
        utile = "tools/y.py:11: note: Did you mean \"zeta\"?"
        self.assertIn(utile, errori_puliti.senza_note_inutili(f"{ERRORE}\n{utile}"))

    def test_testo_vuoto(self):
        self.assertEqual(errori_puliti.senza_note_inutili(""), "")

    def test_report_ripulito_senza_toccare_l_originale(self):
        report = {"passed": False, "output": f"{NOTA}\n{ERRORE}", "failures": NOTA, "exit_code": 1}
        nuovo = errori_puliti.pulisci_report(report)
        self.assertEqual(nuovo["output"], ERRORE)
        self.assertEqual(nuovo["failures"], "")
        self.assertIn(NOTA, report["output"])


if __name__ == "__main__":
    unittest.main()
