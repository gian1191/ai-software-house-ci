import json
import unittest
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]


def comandi_pre_tool_use():
    impostazioni = json.loads((RADICE / ".claude" / "settings.json").read_text(encoding="utf-8"))
    gruppi = impostazioni["hooks"]["PreToolUse"]
    return [(g["matcher"], h["command"]) for g in gruppi for h in g["hooks"]]


class TestRegistroNovitaCablato(unittest.TestCase):
    def test_acceso_su_bash(self):
        trovati = [m for m, c in comandi_pre_tool_use() if "registro_novita.py" in c]
        self.assertEqual(len(trovati), 1)
        self.assertEqual(trovati[0], "Bash")

    def test_file_esiste(self):
        self.assertTrue((RADICE / "tools" / "hooks" / "registro_novita.py").is_file())


if __name__ == "__main__":
    unittest.main()
