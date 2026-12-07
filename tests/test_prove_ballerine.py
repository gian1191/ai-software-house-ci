"""Prove ballerine (tools/prove_ballerine.py): trova le prove che possono diventare rosse per caso."""
import io
import os
import runpy
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from tools import prove_ballerine as pb


# I pezzi sono spezzati, così questo file non finisce lui stesso nell'elenco delle sospette.
SONNO = "time" + ".sleep"
ADESSO = "datetime" + ".now()"
COMPILA = "exec(" + "compile("
A_CAPO = '"\\' + 'n"'


class Sospette(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.radice = Path(cartella.name)
        self.tests = self.radice / "tests"
        self.tests.mkdir()

    def scrivi(self, nome, testo):
        (self.tests / nome).write_text(testo)

    def motivi(self):
        return {(s.file, s.riga, s.motivo) for s in pb.sospette(self.tests)}

    def test_attesa_lunga_solo_oltre_due_secondi(self):
        self.scrivi("test_attesa.py", f"import time\n\n{SONNO}(5)\n{SONNO}(2)\n{SONNO}(0.2)\n# {SONNO}(30) commento\n"
                                      f'CODICE = "import time; {SONNO}(30)"\n')
        self.assertEqual(self.motivi(), {("tests/test_attesa.py", 3, pb.ATTESA),
                                         ("tests/test_attesa.py", 7, pb.ATTESA)})

    def test_orologio_vero_senza_orologio_finto(self):
        self.scrivi("test_data.py", f"from datetime import datetime\n\nadesso = {ADESSO}\n")
        self.scrivi("test_finto.py", f"from datetime import datetime\nfrom unittest import mock\n\n"
                                     f"with mock.patch('modulo.datetime') as orologio:\n    x = {ADESSO}\n")
        self.scrivi("test_altro.py", f"import datetime\n\nx = datetime.{ADESSO}\n")
        self.assertEqual(self.motivi(), {("tests/test_data.py", 3, pb.OROLOGIO),
                                         ("tests/test_altro.py", 3, pb.OROLOGIO)})

    def test_righe_contate_con_exec_compile(self):
        self.scrivi("test_righe.py", f"righe = []\n{COMPILA}{A_CAPO} * 33 + 'x = 1', 'f', 'exec'), {{}})\n")
        self.scrivi("test_variabile.py", f"codice = {A_CAPO} * (n - 1) + 'x = 1'\n{COMPILA}codice, 'f', 'exec'), {{}})\n")
        self.scrivi("test_pulito.py", f"{COMPILA}'x = 1', 'f', 'exec'), {{}})\n")
        self.assertEqual(self.motivi(), {("tests/test_righe.py", 2, pb.RIGHE),
                                         ("tests/test_variabile.py", 2, pb.RIGHE)})

    def test_file_pulito_non_e_sospetto(self):
        self.scrivi("test_buono.py", "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n")
        self.assertEqual(pb.sospette(self.tests), [])

    def test_elenco_viene_creato(self):
        self.scrivi("test_attesa.py", f"import time\n{SONNO}(10)\n")
        uscita = self.radice / "docs" / "architettura" / "prove-ballerine.md"
        trovate = pb.scrivi_elenco(self.tests, uscita)
        self.assertEqual(len(trovate), 1)
        testo = uscita.read_text()
        self.assertIn("tests/test_attesa.py", testo)
        self.assertIn(pb.ATTESA, testo)
        self.assertIn("python -m tools.prove_ballerine", testo)

    def test_elenco_vuoto_lo_dice(self):
        uscita = self.radice / "prove-ballerine.md"
        self.assertEqual(pb.scrivi_elenco(self.tests, uscita), [])
        self.assertIn("Nessuna prova sospetta", uscita.read_text())



class SoloDentroLaRadice(unittest.TestCase):
    """S13: la radice viene dalla riga di comando, quindi l'elenco si scrive solo dentro di lei."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.base = Path(cartella.name).resolve()
        self.radice = self.base / "progetto"
        self.radice.mkdir()
        self.fuori = self.base / "fuori"
        self.fuori.mkdir()

    def _contenuto(self, cartella):
        return sorted(str(p.relative_to(cartella)) for p in cartella.rglob("*"))

    def test_radice_senza_tests_esce_con_2_e_non_crea_niente(self):
        prima = self._contenuto(self.base)
        self.assertEqual(pb.main([str(self.radice)]), 2)
        self.assertEqual(self._contenuto(self.base), prima)

    def test_uscita_che_passa_da_un_link_fuori_rifiutata(self):
        (self.radice / "tests").mkdir()
        os.symlink(self.fuori, self.radice / "docs")
        self.assertEqual(pb.main([str(self.radice)]), 2)
        self.assertEqual(self._contenuto(self.fuori), [])

    def test_uscita_fuori_dalla_radice_rifiutata(self):
        (self.radice / "tests").mkdir()
        with self.assertRaises(ValueError):
            pb.scrivi_elenco(self.radice / "tests", self.radice / ".." / "fuori" / "elenco.md")
        self.assertEqual(self._contenuto(self.fuori), [])

    def test_caso_normale_scrive_lo_stesso_elenco(self):
        (self.radice / "tests").mkdir()
        (self.radice / "tests" / "test_attesa.py").write_text(f"import time\n{SONNO}(10)\n")
        self.assertEqual(pb.main([str(self.radice)]), 0)
        atteso = pb.elenco_md(pb.sospette(self.radice / "tests"))
        self.assertEqual((self.radice / pb.USCITA).read_text(encoding="utf-8"), atteso)


class CacheEAvvio(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.radice = Path(cartella.name)

    def test_i_file_dentro_pycache_non_contano(self):
        cache = self.radice / "tests" / "__pycache__"
        cache.mkdir(parents=True)
        (cache / "test_vecchio.py").write_text(f"import time\n{SONNO}(30)\n")
        self.assertEqual(pb.sospette(self.radice / "tests"), [])

    def test_avvio_come_programma_senza_cartella_tests(self):
        errori = io.StringIO()
        with mock.patch.dict(sys.modules), \
                mock.patch.object(sys, "argv", ["prove_ballerine", str(self.radice)]), \
                redirect_stderr(errori), self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.prove_ballerine", None)
            runpy.run_module("tools.prove_ballerine", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)
        self.assertIn("non c'è la cartella tests", errori.getvalue())


if __name__ == "__main__":
    unittest.main()
