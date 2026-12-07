import re
import unittest
from pathlib import Path

HTML = (Path(__file__).resolve().parent.parent / "templates" / "office" / "index.html").read_text(encoding="utf-8")
PEZZI = re.search(r'/static/tutto\.js\?p=([^"]+)"', HTML).group(1).split(",")  # U02: i programmi arrivano in un pacco solo


class TestDiagnosiTempiPagina(unittest.TestCase):
    def test_ordine_script_diagnosi_tempi(self):
        # diagnosi.js deve essere il primo pezzo del pacco
        self.assertEqual(PEZZI[0], "diagnosi.js")

        # diagnosi_tempi.js deve venire dopo diagnosi.js e prima di office.js
        self.assertGreater(PEZZI.index("diagnosi_tempi.js"), PEZZI.index("diagnosi.js"))
        self.assertLess(PEZZI.index("diagnosi_tempi.js"), PEZZI.index("office.js"))


if __name__ == "__main__":
    unittest.main()
