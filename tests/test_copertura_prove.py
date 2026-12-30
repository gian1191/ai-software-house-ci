# prova-di-regola
"""Per un lavoro di sole prove il 100% si conta davvero: righe nuove di tests/ eseguite nella suite, senza scorciatoie."""
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools import copertura_prove

RADICE = Path(__file__).resolve().parent.parent
BUONO = "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(1)\n"
AVVIO = '\n\nif __name__ == "__main__":\n    unittest.main()\n'
MAI = "\n\ndef mai():\n    return 1\n"
SALTATA = "\n    @unittest.skip('qui no')\n    def test_b(self):\n        self.assertTrue(2)\n"


class CoperturaProveTest(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.casa = Path(cartella.name).resolve()
        self.git("init", "-q")
        # le impostazioni vere: se un domani le prove uscissero dai dati, qui si vede
        self.scrivi({"pyproject.toml": (RADICE / "pyproject.toml").read_text(encoding="utf-8"), ".gitignore": ".coverage\n__pycache__/\n",
                     "tests/__init__.py": "", "tests/test_a.py": BUONO, "tools/x.py": "A = 1\n",
                     "tests/dati.txt": "a\n"})

    def git(self, *argomenti):
        nome = ("-c", "user.name=prova", "-c", "user.email=prova@example.invalid")
        subprocess.run(["git", *nome, *argomenti], cwd=self.casa, check=True, capture_output=True)

    def scrivi(self, file):
        for nome, testo in file.items():
            percorso = self.casa / nome
            percorso.parent.mkdir(exist_ok=True)
            percorso.write_text(testo, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "passo")

    def lancia(self, *argomenti):
        uscita = io.StringIO()
        with contextlib.chdir(self.casa), contextlib.redirect_stdout(uscita):
            esito = copertura_prove.main(list(argomenti))
        return esito, uscita.getvalue()

    def giro(self, file):
        """Salva il lavoro, fa la suite con la misura e chiede il conto: (esito, testo)."""
        self.scrivi(file)
        ambiente = {k: v for k, v in os.environ.items() if not k.startswith("COVERAGE_")}
        subprocess.run([sys.executable, "-m", "coverage", "run", "-m", "unittest", "discover", "-s", "tests"],
                       cwd=self.casa, env=ambiente, check=True, capture_output=True)
        return self.lancia("--base", "HEAD~1")

    def test_tutte_le_righe_eseguite_fanno_cento(self):
        esito, testo = self.giro({"tests/test_nuovo.py": BUONO + AVVIO})
        self.assertEqual(esito, 0, testo)
        self.assertIn("100.0% (5 su 5", testo)

    def test_una_riga_mai_eseguita_ferma_e_si_dice_quale(self):
        esito, testo = self.giro({"tests/test_a.py": BUONO + MAI})
        self.assertEqual(esito, 1)
        self.assertIn("tests/test_a.py:10", testo)
        self.assertNotIn("100.0%", testo)

    def test_le_scorciatoie_non_passano(self):
        # ogni caso porta anche una riga buona: se la scorciatoia valesse, il conto sarebbe 100% e non «niente da contare»
        casi = {"pragma": BUONO + MAI.replace("mai():", "mai():  # pragma: no cover") + "\n\nC = 3\n",
                "unittest.main() fuori dal suo posto": BUONO + MAI.replace("return 1", "unittest.main()"),
                "saltata": BUONO + SALTATA,
                "avvio con altro dentro": BUONO + AVVIO.replace("    unittest", "    print()\n    unittest")}
        for nome, testo in casi.items():
            with self.subTest(nome):
                self.assertEqual(self.giro({"tests/test_a.py": testo})[0], 1)

    def test_un_comando_su_piu_righe_si_conta_anche_se_cambia_solo_in_fondo(self):
        lungo = BUONO + "\n    def test_b(self):\n        self.assertIn(\n            1,\n            [1])\n"
        saltato = lungo.replace("    def test_b", "    @unittest.skip('qui no')\n    def test_b")
        for nome, prima, atteso, frase in (("eseguito", lungo, 0, "100.0% (1 su 1"), ("saltato", saltato, 1, "50.0% (1 su 2")):
            with self.subTest(nome):
                self.scrivi({"tests/test_a.py": prima})
                dopo = prima.replace("[1])", "[1, 2])") + ("\n\nC = 3\n" if atteso else "")
                esito, testo = self.giro({"tests/test_a.py": dopo})
                self.assertEqual(esito, atteso, testo)
                self.assertIn(frase, testo)

    def test_un_foglio_che_nessuno_carica_ferma(self):
        self.assertEqual(self.giro({"tests/aiuto.py": "B = 2\n"})[0], 1)

    def test_senza_righe_da_contare_un_lavoro_di_sole_prove_non_passa(self):
        esito, testo = self.giro({"tests/test_a.py": BUONO + "# nota\n"})
        self.assertEqual(esito, 1)
        self.assertIn("nessuna riga nuova", testo)

    def test_un_lavoro_misto_si_stampa_ma_lo_giudica_sonar(self):
        esito, testo = self.giro({"tests/test_a.py": BUONO + MAI, "tools/x.py": "A = 2\n"})
        self.assertEqual(esito, 0)
        self.assertIn("quello di Sonar", testo)
        self.assertEqual(self.giro({"tools/x.py": "A = 3\n"})[0], 0)

    def test_senza_dati_o_senza_base_non_e_mai_verde(self):
        self.scrivi({"tests/test_a.py": BUONO + MAI})
        for base in ("HEAD~1", "non-esiste", "--output=x"):
            with self.subTest(base):
                esito, testo = self.lancia("--base", base)
                self.assertEqual(esito, 1)
                self.assertIn("non misurata", testo)
        self.assertEqual(self.lancia()[0], 2)

    def test_che_cosa_e_un_lavoro_di_sole_prove(self):
        self.assertTrue(copertura_prove.solo_prove([("M", "tests/test_a.py"), ("A", "tests/b.py")]))
        for altro in (("D", "tests/test_b.py"), ("M", "tests/dati.txt"), ("M", "tools/x.py"), ("T", "tests/test_b.py")):
            with self.subTest(altro):
                self.assertFalse(copertura_prove.solo_prove([("M", "tests/test_a.py"), altro]))
        self.assertFalse(copertura_prove.solo_prove([]))


class PassoDelGiroTest(unittest.TestCase):
    def test_il_giro_conta_le_prove_dopo_la_suite_e_si_ferma(self):
        testo = (RADICE / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        prima, passo = testo.split("- name: Copertura dei fogli di prova\n")
        passo = passo.split("- name:")[0]
        self.assertIn("coverage run -m unittest discover -s tests", prima)
        self.assertIn('python -m tools.copertura_prove --base "$BASE_CONTROLLI"', passo)
        self.assertIn("github.event_name == 'pull_request'", passo)
        self.assertNotIn("continue-on-error", passo)
        self.assertNotIn("||", passo)


if __name__ == "__main__":
    unittest.main()
