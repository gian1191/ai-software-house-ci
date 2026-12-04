import json
import shutil
import subprocess
import unittest
from pathlib import Path

OFFICE = Path(__file__).resolve().parent.parent / "templates" / "office"


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestDiagnosiScript(unittest.TestCase):
    def test_la_frase_elenca_gli_script_e_la_barra(self):
        espressione = ("t.stato({document: {getElementById: () => null, querySelector: () => ({}), "
                       "scripts: [{src: 'http://a/static/office.js'}, {src: 'http://a/static/claude_sala.js'}, {src: ''}]}})")
        script = f"const t = require(process.argv[1]); console.log(JSON.stringify({espressione}))"
        out = subprocess.run(["node", "-e", script, str(OFFICE / "diagnosi.js")], capture_output=True, text=True, check=True)
        frase = json.loads(out.stdout)
        self.assertIn("barra=sì, stanza=no", frase)
        self.assertIn("script=office.js,claude_sala.js", frase)


if __name__ == "__main__":
    unittest.main()
