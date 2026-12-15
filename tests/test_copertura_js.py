import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import copertura_js as cj

LCOV = "SF:templates/office/a.js\nDA:1,1\nDA:2,0\nDA:3,2\nSF:tests/js/x.test.js\nDA:1,1\nSF:templates/office/b.js\nDA:1,0\n"
RADICE = Path(__file__).resolve().parent.parent


class TestCoperturaJs(unittest.TestCase):
    def test_leggi_lcov_solo_templates(self):
        letto = cj.leggi_lcov(LCOV)
        self.assertEqual(sorted(letto), ["templates/office/a.js", "templates/office/b.js"])
        self.assertEqual(letto["templates/office/a.js"], {1: 1, 2: 0, 3: 2})

    def test_percentuale(self):
        self.assertAlmostEqual(cj.percentuale({1: 1, 2: 0}), 50.0)
        self.assertEqual(cj.percentuale({}), 0.0)

    def test_righe_nuove_scoperte(self):
        copertura = cj.leggi_lcov(LCOV)
        cambiate = {"templates/office/a.js": {1: "x", 2: "y"}, "templates/office/nuovo.js": {1: "// solo commento", 2: "let a = 1;"}}
        self.assertEqual(cj.righe_nuove_scoperte(cambiate, copertura), ["templates/office/a.js:2", "templates/office/nuovo.js:2"])

    def test_sotto_la_base(self):
        copertura = cj.leggi_lcov(LCOV)
        self.assertEqual(cj.sotto_la_base(copertura, {"templates/office/a.js": 90.0}, ["templates/office/a.js"]),
                         ["templates/office/a.js: copertura 66.7% sotto la base 90.0%"])
        self.assertEqual(cj.sotto_la_base(copertura, {"templates/office/a.js": 60.0}, ["templates/office/a.js"]), [])

    def test_shell_sintassi_e_prova(self):
        with tempfile.TemporaryDirectory() as d:
            radice = Path(d)
            (radice / "tests").mkdir()
            (radice / "buono.sh").write_text("echo ok\n", encoding="utf-8")
            (radice / "rotto.sh").write_text("if then\n", encoding="utf-8")
            (radice / "tests" / "test_a.py").write_text("buono.sh\n", encoding="utf-8")
            self.assertEqual(cj.problemi_shell(["buono.sh", "x.py", "sparito.sh"], radice), [])
            problemi = cj.problemi_shell(["rotto.sh"], radice)
            self.assertEqual(len(problemi), 2)

    def test_main_riferimento_non_valido(self):
        self.assertEqual(cj.main(["a b"]), 2)

    def test_main_senza_node_si_ferma(self):
        with mock.patch("tools.land_checks.git", return_value="templates/office/a.js\n"), \
                mock.patch.object(cj.shutil, "which", return_value=None):
            self.assertEqual(cj.main(["origin/main"]), 1)

    def test_main_nulla_da_controllare(self):
        with mock.patch("tools.land_checks.git", return_value="docs/a.md\n"):
            self.assertEqual(cj.main(["origin/main"]), 0)

    def test_main_riga_scoperta_blocca_e_coperta_passa(self):
        copertura = cj.leggi_lcov(LCOV)
        with mock.patch("tools.land_checks.git", return_value="templates/office/a.js\n"), \
                mock.patch.object(cj.shutil, "which", return_value="/usr/bin/node"), \
                mock.patch.object(cj, "misura", return_value=copertura), \
                mock.patch.object(cj, "tutti_i_js", return_value=["templates/office/a.js"]):
            with mock.patch("tools.land_checks.added_lines", return_value={"templates/office/a.js": {2: "x"}}):
                self.assertEqual(cj.main(["origin/main"]), 1)
        # riga coperta e nessuna base registrata: passa
        with mock.patch("tools.land_checks.git", return_value="templates/office/a.js\n"), \
                mock.patch.object(cj.shutil, "which", return_value="/usr/bin/node"), \
                mock.patch.object(cj, "misura", return_value=copertura), \
                mock.patch.object(cj, "tutti_i_js", return_value=["templates/office/a.js"]), \
                mock.patch("tools.land_checks.added_lines", return_value={"templates/office/a.js": {1: "x"}}), \
                mock.patch.object(cj, "BASE_JSON", Path("/nonesiste.json")):
            self.assertEqual(cj.main(["origin/main"]), 0)

    def test_main_prova_rossa_blocca(self):
        with mock.patch("tools.land_checks.git", return_value="tests/js/x.test.js\n"), \
                mock.patch.object(cj.shutil, "which", return_value="/usr/bin/node"), \
                mock.patch.object(cj, "misura", side_effect=RuntimeError("rossa")):
            self.assertEqual(cj.main(["origin/main"]), 1)

    @unittest.skipIf(shutil.which("node") is None, "node non installato")
    def test_node_parte_senza_la_memoria_dei_programmi_gia_letti(self):
        # K62: il node della copertura gira fuori dal recinto: non usa la memoria della cartella provvisoria.
        chiamate = []

        def finto(argv, **opzioni):
            chiamate.append(opzioni.get("env"))
            return subprocess.CompletedProcess(argv, 0, "", "")

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict("os.environ", {"NODE_COMPILE_CACHE": "/tmp/memoria-avvelenata",
                                               # G44: a «0», così non conta su quello che il computer ha già acceso.
                                               "NODE_DISABLE_COMPILE_CACHE": "0"}), \
                mock.patch.object(cj.subprocess, "run", side_effect=finto):
            (Path(d) / "tests" / "js").mkdir(parents=True)
            (Path(d) / "tests" / "js" / "a.test.js").write_text("")
            cj.misura(Path(d))
        self.assertEqual(len(chiamate), 1)
        self.assertEqual(chiamate[0]["NODE_DISABLE_COMPILE_CACHE"], "1")
        self.assertNotIn("NODE_COMPILE_CACHE", chiamate[0])
        self.assertIn("PATH", chiamate[0])

    def test_le_prove_javascript_passano(self):
        esito = subprocess.run(["node", "--test", *sorted(str(p) for p in (RADICE / "tests" / "js").glob("*.test.js"))],
                               cwd=RADICE, capture_output=True, text=True, check=False)
        self.assertEqual(esito.returncode, 0, esito.stdout[-1500:])

    @unittest.skipIf(shutil.which("node") is None, "node non installato")
    def test_la_base_registrata_vale_ancora(self):
        copertura = cj.misura()
        base = json.loads(cj.BASE_JSON.read_text(encoding="utf-8"))
        self.assertEqual(cj.sotto_la_base(copertura, base, cj.tutti_i_js()), [])


if __name__ == "__main__":
    unittest.main()
