import unittest
from pathlib import Path


class TestPuliziaAggancio(unittest.TestCase):
    def test_aggancio_pulizia_superate(self):
        """Verifica che pulizia_superate.passo(cwd) sia chiamato prima di piano(cwd) dentro if args.esegui."""
        testo = Path("tools/pulizia_automatica.py").read_text()

        # Trova la posizione di if args.esegui:
        idx_if = testo.find("if args.esegui:")
        self.assertNotEqual(idx_if, -1, "Manca 'if args.esegui:' in pulizia_automatica.py")

        # Trova la posizione di pulizia_superate.passo(cwd)
        idx_passo = testo.find("pulizia_superate.passo(cwd)")
        self.assertNotEqual(idx_passo, -1, "Manca 'pulizia_superate.passo(cwd)' in pulizia_automatica.py")

        # Trova la posizione di lavori = piano(cwd)
        idx_piano = testo.find("lavori = piano(cwd)")
        self.assertNotEqual(idx_piano, -1, "Manca 'lavori = piano(cwd)' in pulizia_automatica.py")

        # Verifica l'ordine: if args.esegui: -> pulizia_superate.passo(cwd) -> lavori = piano(cwd)
        self.assertLess(idx_if, idx_passo, "'if args.esegui:' deve precedere 'pulizia_superate.passo(cwd)'")
        self.assertLess(idx_passo, idx_piano, "'pulizia_superate.passo(cwd)' deve precedere 'lavori = piano(cwd)'")

        # Verifica che pulizia_superate.passo(cwd) sia dentro il blocco if args.esegui:
        # (deve apparire dopo if args.esegui: e prima del prossimo blocco allo stesso livello)
        self.assertGreater(idx_passo, idx_if, "'pulizia_superate.passo(cwd)' deve essere dentro if args.esegui:")


if __name__ == "__main__":
    unittest.main()


class AggancioPuliziaRunsTest(unittest.TestCase):
    def test_main_con_esegui_chiama_pulizia_runs(self):
        testo = (Path(__file__).resolve().parent.parent / "tools" / "pulizia_automatica.py").read_text()
        self.assertIn("pulizia_runs.esegui_runs(pulizia_runs.piano_runs(cwd), cwd)", testo)
