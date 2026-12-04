import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent

import re
import sys

sys.path.insert(0, str(BASE))
from tools import sanitize  # noqa: E402

VECCHIA = re.compile(r"<!--.*?-->|<(/?)([a-zA-Z][\w-]*)([^>]*?)(/?)>", re.S)
ESEMPI = ["<p>", "</p>", "<br/>", "<br />", '<a href="x/y">', '<img src="a.png"/>', "<!-- nota -->", "<div class='a'>", "<hr>"]


class TestSonarSanitizeTag(unittest.TestCase):
    def test_stessi_gruppi_della_regola_vecchia(self):
        for esempio in ESEMPI:
            vecchio, nuovo = VECCHIA.match(esempio), sanitize.TAG_RE.match(esempio)
            self.assertIsNotNone(nuovo, esempio)
            self.assertEqual(vecchio.groups(), nuovo.groups(), esempio)

    def test_testo_lungo_senza_chiusura(self):
        self.assertIsNone(sanitize.TAG_RE.match("<a" + " x" * 30000))


if __name__ == "__main__":
    unittest.main()
