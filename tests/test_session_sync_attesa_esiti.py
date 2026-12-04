"""Il land aspetta il lock di main fino a 25 minuti e lascia traccia dell'esito in runs/land-esiti.log."""
import re
import subprocess
import unittest
from pathlib import Path

SCRIPT = Path(__file__).parent.parent / "tools" / "session_sync.sh"


class AttesaEdEsitiTest(unittest.TestCase):
    def setUp(self):
        self.testo = SCRIPT.read_text(encoding="utf-8")

    def test_attesa_del_lock_almeno_25_minuti(self):
        tentativi = int(re.search(r'"\$tries" -le (\d+)', self.testo).group(1))
        self.assertGreaterEqual(tentativi * 2, 25 * 60)

    def test_esito_scritto_su_riuscita_e_su_rinuncia(self):
        self.assertIn("land-esiti.log", self.testo)
        self.assertIn('esito_land "pubblicato', self.testo)
        self.assertIn('esito_land "NON pubblicato', self.testo)

    def test_sintassi_valida(self):
        self.assertEqual(subprocess.run(["bash", "-n", str(SCRIPT)]).returncode, 0)


if __name__ == "__main__":
    unittest.main()
