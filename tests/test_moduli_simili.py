"""Il Developer sa quali moduli esistono già, così non crea doppioni."""
import tempfile
import unittest
from pathlib import Path

from tools import moduli_simili

RADICE = Path(__file__).resolve().parent.parent


class ModuliSimili(unittest.TestCase):
    def test_trova_i_moduli_di_pulizia_gia_esistenti(self):
        trovati = [n for n, _ in moduli_simili.simili("pulizia automatica dei rami", RADICE)]
        self.assertIn("tools.pulizia_automatica", trovati)

    def test_nessun_simile_nessuna_istruzione(self):
        self.assertEqual(moduli_simili.istruzione("zzz qqq", RADICE), "")

    def test_istruzione_cita_nome_e_descrizione(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "tools").mkdir()
            (Path(d) / "tools" / "svuota_cestino_sessioni.py").write_text('"""Svuota il cestino."""\n')
            testo = moduli_simili.istruzione("svuota il cestino delle sessioni", Path(d))
        self.assertIn("tools.svuota_cestino_sessioni: Svuota il cestino.", testo)

    def test_orchestrator_la_usa(self):
        self.assertIn("moduli_simili.istruzione(", (RADICE / "orchestrator.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
