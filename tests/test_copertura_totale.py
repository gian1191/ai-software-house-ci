"""Il controllo di copertura al 100% su piccoli progetti finti: Python, JavaScript, shell e un linguaggio inventato."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "hooks"))
import copertura_totale as ct  # noqa: E402

PY = "def doppio(x):\n    if x:\n        return x * 2\n    return 0\n\n\nif __name__ == '__main__':\n    doppio(1)\n"
PY_PROVA = ("import sys, unittest\nsys.path.insert(0, 'src')\nimport calcolo\n\n\nclass T(unittest.TestCase):\n"
            "    def test_a(self):\n        self.assertEqual(calcolo.doppio(2), 4)\n")
PY_ZERO = "    def test_b(self):\n        self.assertEqual(calcolo.doppio(0), 0)\n"
JS = "exports.segno = (x) => {\n  if (x < 0) {\n    return -1;\n  }\n  return 1;\n};\n"
JS_PROVA = ("const test = require('node:test');\nconst assert = require('node:assert');\n"
            "const { segno } = require('../src/segno.js');\ntest('segno', () => { assert.equal(segno(2), 1);{altro} });\n")
SH = """#!/usr/bin/env bash
set -euo pipefail
saluta() {
  echo "ciao $1"
}
case "${1:-}" in
  tutti)
    saluta "a" ;;
  *) saluta \\
       "b" ;;
esac
cat <<FINE
testo
FINE
x=$(
  echo y
)
"""
# un «linguaggio nuovo»: lo strumento di copertura è un finto che scrive il rapporto lcov
MISURA = ("import sys\nfrom pathlib import Path\nvolte = sys.argv[1]\n"
          "Path('rapporto.info').write_text(f'SF:app.zig\\nDA:1,{volte}\\nend_of_record\\n')\n")


class Progetti(unittest.TestCase):
    def progetto(self, file):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        radice = Path(tmp.name).resolve()
        for nome, testo in file.items():
            percorso = radice / nome
            percorso.parent.mkdir(parents=True, exist_ok=True)
            percorso.write_text(testo, encoding="utf-8")
        subprocess.run(["git", "init", "-q"], cwd=radice, check=True)
        return radice

    def controlla(self, file):
        radice = self.progetto(file)
        pulito = {k: v for k, v in os.environ.items() if not k.startswith(("COVERAGE", "NODE_TEST", "BASH_ENV"))}
        with mock.patch.dict(os.environ, pulito, clear=True), redirect_stdout(io.StringIO()):
            return ct.controlla(radice)

    def test_progetto_vuoto(self):
        self.assertEqual(self.controlla({"README.md": "x", "LICENSE": "y"}), (0, []))

    def test_python(self):
        mezzo = {"src/calcolo.py": PY, "tests/test_a.py": PY_PROVA}
        codice, mancanti = self.controlla(mezzo)
        self.assertEqual(codice, ct.SOTTO)
        self.assertTrue(any("calcolo.py" in m for m in mancanti), mancanti)
        self.assertEqual(self.controlla({**mezzo, "tests/test_a.py": PY_PROVA + PY_ZERO}), (0, []))

    def test_python_file_mai_importato_e_pragma(self):
        codice, mancanti = self.controlla({"src/calcolo.py": PY, "pacco/solo.py": "y = 1  # pragma: no cover\n",
                                           "tests/test_a.py": PY_PROVA + PY_ZERO})
        self.assertEqual(codice, ct.SOTTO)
        self.assertTrue(any("solo.py" in m for m in mancanti), mancanti)

    def test_python_senza_prove_o_rosse(self):
        self.assertEqual(self.controlla({"a.py": "x = 1\n"})[0], ct.SOTTO)
        self.assertEqual(self.controlla({"tests/test_a.py": "raise ValueError\n", "a.py": "x = 1\n"})[0], ct.ROSSO)

    @unittest.skipUnless(shutil.which("node"), "serve node")
    def test_javascript(self):
        file = {"src/segno.js": JS, "tests/segno.test.js": JS_PROVA.replace("{altro}", "")}
        codice, mancanti = self.controlla(file)
        self.assertEqual(codice, ct.SOTTO)
        self.assertIn("src/segno.js: righe non eseguite", mancanti[0])
        file["tests/segno.test.js"] = JS_PROVA.replace("{altro}", " assert.equal(segno(-2), -1);")
        self.assertEqual(self.controlla({**file, "vite.config.js": "x"}), (0, []))
        self.assertIn("nessuna prova lo misura", self.controlla({**file, "src/altro.js": "let a = 1;\n"})[1][0])
        self.assertEqual(self.controlla({**file, "tests/rotta.test.js": "throw new Error('no');\n"})[0], ct.ROSSO)

    def test_shell(self):
        file = {"bin/ciao.sh": SH, "tests/ciao.test.sh": "bash bin/ciao.sh\n"}
        codice, mancanti = self.controlla(file)
        self.assertEqual(codice, ct.SOTTO)
        self.assertEqual([m.split(":")[1] for m in mancanti], ["8"])
        file["tests/ciao.test.sh"] += "cd bin && bash ../bin/ciao.sh tutti\n"
        self.assertEqual(self.controlla(file), (0, []))
        self.assertEqual(self.controlla({**file, "tests/no.test.sh": "exit 1\n"})[0], ct.ROSSO)

    def test_linguaggio_nuovo(self):
        base = {"app.zig": "x\n", "misura.py": "", "tests/t.zig": "y\n"}
        codice, mancanti = self.controlla(base)
        self.assertTrue(any("linguaggio .zig senza misura" in m for m in mancanti), mancanti)

        def dichiara(volte, **altro):
            voce = {"estensioni": [".zig"], "comando": f"{sys.executable} tests/misura.py {volte}",
                    "lcov": "rapporto.info", **altro}
            return {"app.zig": "x\n", "tests/misura.py": MISURA, "copertura.json": json.dumps({"misure": [voce]})}

        self.assertEqual(self.controlla(dichiara(1, prepara=f"{sys.executable} -V")), (0, []))
        self.assertEqual(self.controlla(dichiara(0))[1], ["app.zig: righe non eseguite 1"])
        self.assertEqual(self.controlla(dichiara(1, comando="comando-che-non-esiste"))[0], ct.ROSSO)
        self.assertIn("non ha scritto", self.controlla(dichiara(1, comando=f"{sys.executable} -V"))[1][0])
        self.assertIn("dentro il progetto", self.controlla(dichiara(1, lcov="../fuori.info"))[1][0])
        self.assertIn("non valido", self.controlla({"copertura.json": "{}"})[1][0])
        self.assertIn("non valido", self.controlla({"copertura.json": json.dumps(
            {"misure": [{"estensioni": [".z"], "comando": " ", "lcov": "a"}]})})[1][0])

    def test_vie_di_fuga_e_tipi(self):
        radice = self.progetto({"p.html": "<script>alert(1)</script>", "c.js": "/* node:coverage disable */\n",
                                "q.html": "<script src='x.js'></script><script type='application/json'>{}</script>",
                                "avvia": "#!/usr/bin/env bash\n", "altro": "#!/usr/bin/env python3\n"})
        tipi = {n: ct.tipo(radice, n) for n in ct.file_del_progetto(radice)}
        self.assertEqual((tipi["avvia"], tipi["altro"]), (".sh", "(script senza estensione)"))
        self.assertEqual([p.split(":")[0] for p in ct.vie_di_fuga(radice, tipi)], ["c.js", "p.html"])

    def test_senza_git_e_senza_node(self):
        radice = self.progetto({"a.py": ""})
        shutil.rmtree(radice / ".git")
        self.assertEqual(ct.file_del_progetto(radice), ["a.py"])
        with redirect_stdout(io.StringIO()):
            self.assertEqual(ct.prova_js(radice, ["t.test.js"], [], radice, {"PATH": ""}), (False, []))

    def test_messaggi(self):
        for esito, atteso in (((0, []), "ok"), ((ct.ROSSO, []), "FAIL: almeno"), ((ct.SOTTO, ["x"] * 31), "e altre 1")):
            with mock.patch.object(ct, "controlla", return_value=esito), redirect_stdout(io.StringIO()) as uscita:
                self.assertEqual(ct.main([]), esito[0])
            self.assertIn(atteso, uscita.getvalue())

    def test_hook_del_progetto_ferma_il_push(self):
        push = json.dumps({"tool_input": {"command": "git -C . push origin main"}})
        with mock.patch.object(ct, "controlla", return_value=(ct.SOTTO, ["a.py"])) as controllo:
            self.assertEqual(ct.hook(json.dumps({"tool_input": {"command": "git status"}}), Path(".")), (0, ""))
            self.assertEqual(ct.hook("non è json", Path(".")), (0, ""))
            controllo.assert_not_called()
            with mock.patch("sys.stdin", io.StringIO(push)), redirect_stderr(io.StringIO()) as errore:
                self.assertEqual(ct.main(["--hook"]), 2)
            self.assertIn("a.py", errore.getvalue())
        with mock.patch.object(ct, "controlla", return_value=(0, [])):
            with mock.patch("sys.stdin", io.StringIO(push)):
                self.assertEqual(ct.main(["--hook"]), 0)
