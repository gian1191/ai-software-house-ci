import unittest
from pathlib import Path


class TestUnioniSenzaAvvioFila(unittest.TestCase):
    def test_no_nohup_and_avvio_fila_unica(self):
        script_path = Path(__file__).parent.parent / "tools" / "unioni_automatiche.sh"
        content = script_path.read_text()
        self.assertNotIn("nohup", content)
        self.assertNotIn("avvio fila-unica", content)
        self.assertIn("giro finito", content)


if __name__ == "__main__":
    unittest.main()
