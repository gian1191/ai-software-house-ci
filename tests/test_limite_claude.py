import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from tools import limite_claude, limite_claude_giro

ADESSO = datetime(2026, 11, 24, 12, 0)


class RilevaLimite(unittest.TestCase):
    def test_testi_veri(self):
        for testo in ("Claude usage limit reached", "You've hit your limit · resets 5pm", "5-hour limit reached"):
            self.assertTrue(limite_claude.rileva_limite(testo), testo)

    def test_testi_falsi(self):
        self.assertFalse(limite_claude.rileva_limite("tutto bene"))
        self.assertFalse(limite_claude.rileva_limite(""))

    def test_fine_con_ora(self):
        self.assertEqual(limite_claude.fine_limite("resets at 5pm", ADESSO), datetime(2026, 11, 24, 17, 0))
        self.assertEqual(limite_claude.fine_limite("resets 17:30", ADESSO), datetime(2026, 11, 24, 17, 30))
        self.assertEqual(limite_claude.fine_limite("resets 9am", ADESSO), datetime(2026, 11, 25, 9, 0))

    def test_fine_senza_ora(self):
        self.assertEqual(limite_claude.fine_limite("limit reached", ADESSO), ADESSO + timedelta(minutes=30))


class PausaSuFile(unittest.TestCase):
    def setUp(self):
        self.runs = Path(tempfile.mkdtemp())

    def test_segna_attiva_e_toglie(self):
        limite_claude.segna_limite(self.runs, "usage limit reached", ADESSO)
        self.assertEqual(limite_claude.pausa_attiva(self.runs, ADESSO + timedelta(minutes=10)),
                         (True, ADESSO + timedelta(minutes=30)))
        self.assertEqual(limite_claude.pausa_attiva(self.runs, ADESSO + timedelta(minutes=31)), (False, None))
        limite_claude.togli_pausa(self.runs)
        self.assertFalse((self.runs / limite_claude.NOME_FILE).exists())

    def test_file_rotto(self):
        (self.runs / limite_claude.NOME_FILE).write_text("{rotto", encoding="utf-8")
        self.assertEqual(limite_claude.pausa_attiva(self.runs, ADESSO), (False, None))

    def test_giro(self):
        notifica = mock.Mock()
        self.assertEqual(limite_claude_giro.giro(self.runs, ADESSO, True, notifica), "nessuna pausa")
        limite_claude.segna_limite(self.runs, "usage limit", ADESSO)
        self.assertIn("in pausa fino alle 12:30", limite_claude_giro.giro(self.runs, ADESSO, True, notifica))
        dopo = ADESSO + timedelta(hours=1)
        self.assertIn("scaduta", limite_claude_giro.giro(self.runs, dopo, False, notifica))
        notifica.assert_not_called()
        self.assertEqual(limite_claude_giro.giro(self.runs, dopo, True, notifica), "casa riattivata")
        notifica.assert_called_once()
        self.assertFalse((self.runs / limite_claude.NOME_FILE).exists())


class Aggancio(unittest.TestCase):
    def test_fila_salta_in_pausa(self):
        from tools import fila_guardie
        radice = Path(tempfile.mkdtemp())
        self.assertEqual(fila_guardie.decidi("a", "Crea tools/x_nuovo.py con una funzione.", [], radice), "esegui")
        limite_claude.segna_limite(radice / "runs", "usage limit", datetime.now())
        self.assertTrue(fila_guardie.decidi("a", "Crea tools/x_nuovo.py con una funzione.", [], radice)
                        .startswith("salta: casa in pausa"))

    def test_revisore_rimandato(self):
        from tools import revisore
        runs = Path(revisore.__file__).resolve().parent.parent / "runs"
        with mock.patch.object(limite_claude, "pausa_attiva", return_value=(True, datetime(2026, 11, 24, 17, 0))):
            with self.assertRaisesRegex(RuntimeError, "revisione rimandata"):
                revisore.chiama_claude("Revisore", [])
        self.assertTrue(runs.name == "runs")


if __name__ == "__main__":
    unittest.main()
