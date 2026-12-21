"""G21: le righe nuove si misurano nella copia pubblica (solo i file dell'elenco approvato), come fa Sonar.

Repository finto con git, unittest e coverage veri: l'elenco dei file pubblici lascia fuori docs/, quindi una
prova che legge docs/pagina.md nella copia si salta e la riga che solo lei esegue resta scoperta."""
import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_sonar_copertura_ambiente import con_recinto_finto
from tools import promuovi, recinto
from tools import sonar_copertura as sc

CODICE = "def segno(n):\n    if n > 0:\n        return 1\n    return -1\n"
PROVA_CON_DOCS = (
    "import unittest\nfrom pathlib import Path\n\nfrom tools import conto\n\n"
    "PAGINA = Path(__file__).resolve().parent.parent / 'docs' / 'pagina.md'\n\n\n"
    "class T(unittest.TestCase):\n"
    "    def test_segno(self):\n"
    "        if not PAGINA.is_file():\n"
    "            self.skipTest('docs non viaggia nella copia pubblica')\n"
    "        self.assertEqual(conto.segno(2), 1)\n"
    "        self.assertEqual(conto.segno(-2), -1)\n")
PROVA_IMPORTA_DENTRO = PROVA_CON_DOCS.replace("from tools import conto\n\n", "").replace(
    "        self.assertEqual(conto.segno(2), 1)\n",
    "        from tools import conto\n        self.assertEqual(conto.segno(2), 1)\n")
PROVA_SENZA_DOCS = (
    "import unittest\n\nfrom tools import conto\n\n\nclass T(unittest.TestCase):\n"
    "    def test_segno(self):\n"
    "        self.assertEqual(conto.segno(2), 1)\n"
    "        self.assertEqual(conto.segno(-2), -1)\n")


class CopiaPubblicaDaVero(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.radice = Path(tmp.name).resolve()
        ambiente = mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "1"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        con_recinto_finto(self, vero=True)  # B42: la misura passa dal recinto, che non c'è dappertutto
        self.git("init", "-q", "-b", "main")
        self.scrivi("tools/__init__.py", "")
        self.scrivi("tests/__init__.py", "")
        self.scrivi(promuovi.MANIFESTO, "tools/\ntests/\n")  # docs/ resta fuori, come docs/architettura
        self.scrivi("docs/pagina.md", "una pagina che nella copia pubblica non c'è\n")
        self.salva("base")
        self.git("tag", "base")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=p", "-c", "user.email=p@example.com", "-c", "commit.gpgsign=false",
                        *args], cwd=self.radice, check=True, capture_output=True)

    def scrivi(self, nome, testo):
        file = self.radice / nome
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(testo, encoding="utf-8")

    def salva(self, messaggio):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", messaggio)

    def motivo(self, base="base"):
        with contextlib.redirect_stdout(io.StringIO()):
            return sc.motivo_righe_nuove(self.radice, base)

    def test_riga_provata_solo_da_una_prova_che_nella_copia_si_salta(self):
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tests/test_conto.py", PROVA_CON_DOCS)
        self.salva("provata solo con docs")
        motivo = self.motivo()
        self.assertIn("righe nuove o cambiate non coperte", motivo)
        self.assertIn(f"tools/conto.py:3 ({sc.SOLO_FUORI})", motivo)
        self.assertIn(f"tools/conto.py:4 ({sc.SOLO_FUORI})", motivo)

    def test_prova_che_non_dipende_da_docs_passa(self):
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tests/test_conto.py", PROVA_SENZA_DOCS)
        self.salva("provata ovunque")
        self.assertIsNone(self.motivo())

    def test_riga_scoperta_anche_nel_progetto_intero_non_ha_la_frase(self):
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tests/test_conto.py", PROVA_SENZA_DOCS.replace("        self.assertEqual(conto.segno(-2), -1)\n", ""))
        self.salva("con un buco vero")
        motivo = self.motivo()
        self.assertIn("tools/conto.py:4", motivo)
        self.assertNotIn(sc.SOLO_FUORI, motivo)

    def test_file_mai_eseguito_nella_copia(self):
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tests/test_conto.py", PROVA_IMPORTA_DENTRO)
        self.salva("importato solo dalla prova che si salta")
        self.assertIn(f"tools/conto.py (mai eseguito dalle prove; {sc.SOLO_FUORI})", self.motivo())

    def test_prova_che_non_viaggia_nella_copia_non_si_lancia(self):
        self.scrivi(promuovi.MANIFESTO, "tools/\ntests/\n!tests/test_conto.py\n")
        self.salva("la prova resta fuori dalla copia")
        self.git("tag", "base2", "-f")
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tests/test_conto.py", PROVA_SENZA_DOCS)
        self.salva("provata solo fuori")
        self.assertIn(f"tools/conto.py (mai eseguito dalle prove; {sc.SOLO_FUORI})", self.motivo("base2"))

    def test_codice_che_non_viaggia_nella_copia_non_si_misura(self):
        self.scrivi(promuovi.MANIFESTO, "tests/\n")
        self.salva("tools fuori dalla copia")
        self.git("tag", "base3", "-f")
        self.scrivi("tools/conto.py", CODICE)
        self.salva("codice solo privato")
        self.assertIsNone(self.motivo("base3"))

    def test_copia_che_non_si_costruisce_e_rossa(self):
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tests/test_conto.py", PROVA_SENZA_DOCS)
        self.salva("lavoro")
        with mock.patch.object(promuovi, "albero_filtrato", side_effect=RuntimeError("git ls-tree: rotto")):
            motivo = self.motivo()
        self.assertIn(sc.NON_MISURATO, motivo)
        self.assertIn("rotto", motivo)

    def test_base_senza_elenco_dei_file_pubblici_e_rossa(self):
        self.git("rm", "-q", promuovi.MANIFESTO)
        self.salva("senza elenco")
        self.git("tag", "vuota")
        self.scrivi("tools/conto.py", CODICE)
        self.salva("lavoro")
        self.assertIn(sc.NON_MISURATO, self.motivo("vuota"))

    def test_archivio_che_git_non_da_e_rosso(self):
        self.scrivi("tools/conto.py", CODICE)
        self.salva("lavoro")
        with mock.patch.object(promuovi, "albero_filtrato", return_value="0" * 40):
            self.assertIn(sc.NON_MISURATO, self.motivo())

    def test_file_nascosto_con_gitattributes_resta_misurato(self):
        self.scrivi(promuovi.MANIFESTO, "tools/\ntests/\n.gitattributes\n")
        self.scrivi(".gitattributes", "*.md text\n")
        self.salva("elenco con .gitattributes")
        self.git("tag", "base4")
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi(".gitattributes", "*.md text\ntools/conto.py export-ignore\n")
        self.salva("prova a nascondere il codice alla copia")
        motivo = self.motivo("base4")
        self.assertIsNotNone(motivo)
        self.assertIn("tools/conto.py", motivo)

    def test_elenco_dei_file_dalla_base_non_dal_lavoro(self):
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi(promuovi.MANIFESTO, "tools/\ntests/\n!tools/conto.py\n")
        self.salva("il lavoro toglie il suo codice dall'elenco")
        motivo = self.motivo()
        self.assertIsNotNone(motivo)
        self.assertIn("tools/conto.py", motivo)

    def test_copia_a_cui_manca_un_file_e_rossa(self):
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tests/test_conto.py", PROVA_SENZA_DOCS)
        self.salva("lavoro")
        with mock.patch.object(sc, "_estrai", return_value=None):  # la copia resta vuota
            motivo = self.motivo()
        self.assertIn(sc.NON_MISURATO, motivo)
        self.assertIn("tools/conto.py", motivo)

    def test_elenco_dei_file_che_git_non_da(self):
        with self.assertRaisesRegex(RuntimeError, "ls-tree"):
            sc._mancanti(self.radice, "0" * 40, self.radice)

    def test_la_copia_non_resta_sul_disco(self):
        self.scrivi("tools/conto.py", CODICE)
        self.scrivi("tests/test_conto.py", PROVA_SENZA_DOCS)
        self.salva("lavoro")
        dove = Path(tempfile.mkdtemp(dir=self.radice.parent))
        self.addCleanup(lambda: dove.rmdir())
        with mock.patch.object(sc, "_cartella_per_la_copia", return_value=dove):
            self.assertIsNone(self.motivo())
        self.assertEqual(list(dove.iterdir()), [])


class DoveNasceLaCopia(unittest.TestCase):
    def test_fuori_dalle_provvisorie_comuni_usa_quella_di_sistema(self):
        with mock.patch.object(sc.tempfile, "gettempdir", return_value="/srv/provvisorie"):
            self.assertEqual(sc._cartella_per_la_copia(), Path("/srv/provvisorie").resolve())

    def test_nella_provvisoria_comune_del_mac_usa_quella_della_casa(self):
        # B42: runs/copie-misura, non runs/.provvisorie: le prove della copia girano nel recinto, che lì la rifiuta
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(sc.tempfile, "gettempdir", return_value=recinto.PROVVISORIE_COMUNI[0]), \
                mock.patch.object(recinto, "casa_della_casa", return_value=Path(t)):
            dove = sc._cartella_per_la_copia()
            self.assertEqual(dove, Path(t) / "runs" / "copie-misura")
            self.assertTrue(dove.is_dir())


if __name__ == "__main__":
    unittest.main()
