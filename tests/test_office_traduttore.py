"""Il traduttore dell'ufficio scrive in italiano semplice."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"

CASI = {
    "Fatto il commit sul branch e poi merge": "Fatto il salvataggio sul ramo di lavoro e poi unione",
    "Rebase finito": "Riallineamento finito",
    "pullover e brancher": "pullover e brancher",
    "Modificato tools/office/app.py": "Modificato il file «app.py»",
    "Pubblico ai/traduttore-ufficio": "Pubblico il ramo di lavoro «traduttore-ufficio»",
    "3 passed, 1 failed": "3 superati, 1 falliti",
    "Vai su https://example.com/a/b.html": "Vai su https://example.com/a/b.html",
    "": "",
}


def semplifica(testi):
    script = "const t = require(process.argv[1]); console.log(JSON.stringify(JSON.parse(process.argv[2]).map(t.semplifica)))"
    out = subprocess.run(["node", "-e", script, str(OFFICE / "traduttore.js"), json.dumps(testi)],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestTraduttore(unittest.TestCase):
    def test_casi(self):
        for originale, atteso in zip(CASI, semplifica(list(CASI))):
            with self.subTest(originale):
                self.assertEqual(atteso, CASI[originale])

    def test_errori_in_parole_semplici(self):
        a, b = semplifica(["TimeoutError: boom", "FileNotFoundError: x"])
        self.assertIn("troppo tempo", a)
        self.assertIn("file non trovato", b)

    def test_dizionario_ben_formato(self):
        dati = json.loads((OFFICE / "traduttore.json").read_text(encoding="utf-8"))
        self.assertTrue(all(len(voce) == 2 and all(voce) for voce in dati))


if __name__ == "__main__":
    unittest.main()
