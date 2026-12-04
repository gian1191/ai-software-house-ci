import subprocess
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "rami_locali_pubblica.sh"


class TestRamiLocaliPubblica(unittest.TestCase):
    def test_la_sintassi_e_corretta(self):
        r = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_usa_revisione_firmata_e_land(self):
        testo = SCRIPT.read_text(encoding="utf-8")
        self.assertIn("tools.revisore_cli", testo)
        self.assertIn("session_sync.sh land", testo)
        self.assertIn("rami-da-rivedere.txt", testo)
        self.assertIn("rami-stato.txt", testo)

    def test_non_forza_e_non_unisce_a_mano(self):
        testo = SCRIPT.read_text(encoding="utf-8")
        self.assertNotIn("--force", testo)
        self.assertNotIn("git merge", testo)


if __name__ == "__main__":
    unittest.main()
