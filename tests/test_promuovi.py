import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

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
        testo = Path(promuovi.MANIFESTO).read_text(encoding="utf-8")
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
        Path(promuovi.MANIFESTO).write_text(MANIFESTO, encoding="utf-8")
        Path("tools/a.py").write_text("x = 1\n", encoding="utf-8")
        Path("analisi/piano.md").write_text("lavoro\n", encoding="utf-8")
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


class TestCollegamentiFuori(unittest.TestCase):
    """Ordine K26: collegamenti (120000) e progetti annidati (160000) non entrano mai nella copia pubblica."""

    setUp, tearDown, g = TestPromozione.setUp, TestPromozione.tearDown, TestPromozione.g

    FRASE = "collegamento lasciato fuori dalla copia pubblica: "

    def albero_e_registro(self):
        errori = io.StringIO()
        with contextlib.redirect_stderr(errori):
            albero = promuovi.albero_filtrato("sviluppo")
        return self.g("ls-tree", "-r", "--name-only", albero).split(), errori.getvalue()

    def test_collegamento_lasciato_fuori_e_detto(self):
        Path(promuovi.MANIFESTO).write_text("tools/\n", encoding="utf-8")
        os.symlink("/tmp/x", "tools/segreto.py")
        self.g("add", "-A")
        self.g("commit", "-qm", "collegamento")
        self.assertIn("120000", self.g("ls-tree", "sviluppo", "tools/segreto.py"))
        elenco, registro = self.albero_e_registro()
        self.assertNotIn("tools/segreto.py", elenco)
        self.assertIn("tools/a.py", elenco)
        self.assertIn(self.FRASE + "tools/segreto.py", registro)

    def test_progetto_annidato_lasciato_fuori_e_detto(self):
        commit = self.g("rev-parse", "HEAD").strip()
        self.g("update-index", "--add", "--cacheinfo", f"160000,{commit},tools/annidato")
        self.g("commit", "-qm", "annidato")
        elenco, registro = self.albero_e_registro()
        self.assertNotIn("tools/annidato", elenco)
        self.assertIn(self.FRASE + "tools/annidato", registro)

    def test_file_normali_come_prima_e_nessuna_frase(self):
        elenco, registro = self.albero_e_registro()
        self.assertEqual(elenco, ["tools/a.py", "tools/produzione_manifesto.txt"])
        self.assertEqual(registro, "")


class TestRigheDaSaltare(unittest.TestCase):
    def test_righe_vuote_e_commenti_non_cambiano_l_elenco(self):
        """C69: una riga vuota o un commento in mezzo al manifesto non diventa una regola."""
        self.assertEqual(promuovi.leggi_regole("tools/\n\n   \n# commento\n!runs/\n"),
                         promuovi.leggi_regole("tools/\n!runs/\n"))
