import os
import subprocess
import tempfile
import unittest

from tools import promuovi

MANIFESTO = "tools/\ndocs/\nREADME.md\n!tools/segreto.py\n# commento\n"


class TestRegole(unittest.TestCase):
    def test_cartelle_file_ed_esclusioni(self):
        scelti = promuovi.filtra(
            ["tools/a.py", "tools/segreto.py", "docs/x/y.md", "README.md", "analisi/piano.md", "altro.txt"],
            MANIFESTO,
        )
        self.assertEqual(scelti, ["tools/a.py", "docs/x/y.md", "README.md"])

    def test_esclusione_con_asterisco(self):
        self.assertFalse(promuovi.e_di_produzione("tools/__pycache__/a.pyc", ["tools/"], ["**/__pycache__/*"]))

    def test_manifesto_vero_tiene_fuori_il_lavoro(self):
        testo = open(promuovi.MANIFESTO, encoding="utf-8").read()
        self.assertEqual(promuovi.filtra(["analisi/x.md", "skills-sorgenti/a/SKILL.md", "regole/non-approvate-1.md"], testo), [])
        self.assertEqual(promuovi.filtra(["tools/promuovi.py", "tests/test_promuovi.py"], testo), ["tools/promuovi.py", "tests/test_promuovi.py"])


class TestPromozione(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.cwd = os.getcwd()
        os.chdir(self.d.name)
        self.g("init", "-q", "-b", "sviluppo")
        self.g("config", "user.email", "a@b.c")
        self.g("config", "user.name", "t")
        os.makedirs("tools")
        os.makedirs("analisi")
        open(promuovi.MANIFESTO, "w").write(MANIFESTO)
        open("tools/a.py", "w").write("x = 1\n")
        open("analisi/piano.md", "w").write("lavoro\n")
        self.g("add", "-A")
        self.g("commit", "-qm", "base")
        self.g("branch", "main")

    def tearDown(self):
        os.chdir(self.cwd)
        self.d.cleanup()

    def g(self, *a):
        return subprocess.run(["git", *a], capture_output=True, text=True, check=True).stdout

    def test_albero_senza_lavoro(self):
        albero = promuovi.albero_filtrato("sviluppo")
        elenco = self.g("ls-tree", "-r", "--name-only", albero).split()
        self.assertEqual(elenco, ["tools/a.py", "tools/produzione_manifesto.txt"])

    def test_promozione_mostra_la_differenza_e_non_scrive(self):
        esito = promuovi.promuovi("sviluppo", "main")
        self.assertIn("da promuovere", esito)
        self.assertEqual(self.g("rev-list", "--count", "main").strip(), "1")

    def test_niente_da_promuovere_se_uguale(self):
        self.g("checkout", "-q", "main")
        self.g("rm", "-rq", "analisi")
        self.g("commit", "-qm", "main solo produzione")
        self.assertIn("niente da promuovere", promuovi.promuovi("sviluppo", "main"))
