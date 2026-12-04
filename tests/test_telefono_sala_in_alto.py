import unittest
from pathlib import Path

FOGLIO = (Path(__file__).resolve().parent.parent / "templates" / "office" / "office.css").read_text(encoding="utf-8")


class TestTelefonoSalaInAlto(unittest.TestCase):
    def test_sul_telefono_la_sala_controllo_e_per_prima(self):
        self.assertIn(".room-panel { order: -1; }", FOGLIO)
        self.assertNotIn(".room-panel { order: 5; }", FOGLIO)

    def test_la_regola_sta_nel_blocco_del_telefono(self):
        inizio = FOGLIO.index("@media (max-width: 760px) {")
        self.assertLess(inizio, FOGLIO.index(".room-panel { order: -1; }"))


if __name__ == "__main__":
    unittest.main()
