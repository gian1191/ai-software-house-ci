import tempfile
import unittest
from pathlib import Path

from tools import fila_guardie

BOCC = "x: finito 2026-11-20 10:00:00 ⚠️ non approvato"


class FilaGuardieTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        (Path(self.d.name) / "tools").mkdir()
        (Path(self.d.name) / "tools" / "esiste.py").write_text("x", encoding="utf-8")
        self.r = Path(self.d.name)

    def tearDown(self):
        self.d.cleanup()

    def _ordine(self, rel, testo):
        f = self.r / "runs" / "cotti-ordini" / (rel + ".txt")
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(testo, encoding="utf-8")

    def test_freno_solo_se_tocca_gli_stessi_file(self):
        self._ordine("a/1_x", "crea tools/nuovo.py e tests/test_nuovo.py")
        stato = ["a-1_x: finito 1 ⚠️ non approvato", "a-1_x: finito 2 ⚠️ non approvato"]
        self.assertTrue(fila_guardie.decidi("n", "modifica tools/nuovo.py", stato, self.r).startswith("salta: freno"))
        self.assertEqual(fila_guardie.decidi("n", "modifica tools/esiste.py", stato, self.r), "esegui")

    def test_freno_se_dipende_dall_ordine_bocciato(self):
        self._ordine("a/1_x", "crea tools/nuovo.py")
        stato = ["a-1_x: finito 1 ⚠️ non approvato", "a-1_x: finito 2 ⚠️ non approvato"]
        testo = "IN ATTESA: dopo a/1_x in main. Collega altro."
        self.assertIn("dipende", fila_guardie.decidi("n", testo, stato, self.r))

    def test_senza_bocciati_o_con_approvato_in_mezzo_si_esegue(self):
        self._ordine("a/1_x", "crea tools/nuovo.py")
        ok = "y: finito 3 ✅ approvato"
        stato = ["a-1_x: finito 1 ⚠️ non approvato", "a-1_x: finito 2 ⚠️ non approvato", ok]
        self.assertEqual(fila_guardie.decidi("n", "modifica tools/nuovo.py", stato, self.r), "esegui")
        self.assertEqual(fila_guardie.decidi("n", "modifica tools/nuovo.py", [], self.r), "esegui")

    def test_ordine_bocciato_due_volte_va_spezzato(self):
        stato = ["n: finito 1 ⚠️ non approvato", "n: finito 2 ⚠️ non approvato"]
        self.assertTrue(fila_guardie.decidi("n", "crea tools/nuovo.py", stato, self.r).startswith("salta"))


if __name__ == "__main__":
    unittest.main()
