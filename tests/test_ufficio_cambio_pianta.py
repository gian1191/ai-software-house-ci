import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
TESTO = (BASE / "templates" / "office" / "office.js").read_text(encoding="utf-8")


class TestUfficioCambioPianta(unittest.TestCase):
    def test_il_cambio_pianta_ricarica_lo_stato(self):
        self.assertIn('PHONE_QUERY.addEventListener("change", () => load(current)', TESTO)

    def test_non_svuota_piu_senza_ricaricare(self):
        self.assertNotIn('addEventListener("change", resetOffice)', TESTO)


if __name__ == "__main__":
    unittest.main()
