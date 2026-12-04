"""L'orchestratore chiede alla squadra del PM fino a tre tentativi."""

import inspect
import unittest
from pathlib import Path

import orchestrator


class TestSquadraTreTentativi(unittest.TestCase):
    def test_la_chiamata_alla_squadra_chiede_tre_tentativi(self):
        testo = Path(inspect.getfile(orchestrator)).read_text(encoding="utf-8")
        inizio = testo.index("squad_pm.scrivi_con_squadra(")
        self.assertIn("tentativi=3", testo[inizio:inizio + 400])


if __name__ == "__main__":
    unittest.main()
