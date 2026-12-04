import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html").read_text(encoding="utf-8")


class TestRilanciataNelFiltro(unittest.TestCase):
    def test_il_filtro_per_stato_ha_rilanciata(self):
        self.assertIn('<option value="rilanciata">Rilanciata</option>', HTML)

    def test_gli_altri_stati_ci_sono_ancora(self):
        for stato in ("in corso", "errore", "interrotta", "approvata"):
            self.assertIn(f'<option value="{stato}">', HTML)


if __name__ == "__main__":
    unittest.main()
