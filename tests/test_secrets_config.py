import re
import unittest
from pathlib import Path


class TestSecretsConfig(unittest.TestCase):
    def test_orchestrator_passa_le_parole_riservate(self):
        text = (Path(__file__).resolve().parent.parent / "orchestrator.py").read_text()
        self.assertTrue(re.search(r'find_secrets\(.*?cfg\.get\("words"\)\)', text, re.S))


if __name__ == "__main__":
    unittest.main()
