import os
import tempfile
import unittest
from pathlib import Path

from tools import esito_interrotta as e

LOG = (
    "qualcosa\n"
    "⛔ Interrotto: Draft PR non aperta: PR non pubblicata, difetti: titolo più lungo di 70 caratteri\n"
    "   Il lavoro è salvato. Sistemato il problema, riprendi con:\n"
    "   --thread-id Ai-Software-House-20261201-141758\n"
    "📊 6 chiamate ai modelli\n"
)


class EsitoInterrottaTest(unittest.TestCase):
    def test_riga_esito_con_motivo_corto(self):
        riga = e.riga_esito(LOG)
        self.assertTrue(riga.startswith("⛔ interrotta: Draft PR non aperta"))
        self.assertLessEqual(len(riga), len("⛔ interrotta: ") + e.MOTIVO_MAX)

    def test_senza_interruzione_niente(self):
        self.assertEqual(e.riga_esito("✅ approvato dopo 1 cicli"), "")
        self.assertEqual(e.sessione_da_riprendere("✅ approvato dopo 1 cicli"), "")
        self.assertEqual(e.riga_esito(""), "")

    def test_sessione_da_riprendere(self):
        self.assertEqual(e.sessione_da_riprendere(LOG), "Ai-Software-House-20261201-141758")

    def test_interruzione_senza_sessione(self):
        self.assertEqual(e.sessione_da_riprendere("⛔ Interrotto: rete assente\n"), "")

    def test_conta_l_ultima_interruzione(self):
        log = LOG + "⛔ Interrotto: altro motivo\n   --thread-id Ai-Software-House-20261201-999999\n"
        self.assertEqual(e.sessione_da_riprendere(log), "Ai-Software-House-20261201-999999")
        self.assertIn("altro motivo", e.riga_esito(log))

    def test_main_legge_il_file(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "log.txt"
            p.write_text(LOG, encoding="utf-8")
            self.addCleanup(os.chdir, os.getcwd())
            os.chdir(t)
            self.assertEqual(e.main(["x", "esito", str(p)]), 0)
            self.assertEqual(e.main(["x", "sessione", str(Path(t) / "manca.txt")]), 0)
            self.assertEqual(e.main(["x", "boh", str(p)]), 2)
            self.assertEqual(e.main(["x", "esito", "../fuori.txt"]), 1)
            os.chdir(Path(__file__).parent)  # fuori dalla cartella temporanea prima che sparisca


if __name__ == "__main__":
    unittest.main()
