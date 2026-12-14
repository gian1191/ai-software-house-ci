"""Prove ballerine (tools/prove_ballerine.py): trova le prove che possono diventare rosse per caso."""
# prova-di-regola
import ast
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

RADICE = Path(__file__).resolve().parent.parent

# I pezzi sono spezzati, così questo file non finisce lui stesso nell'elenco delle sospette.
SONNO = "time" + ".sleep"
ADESSO = "datetime" + ".now()"
COMPILA = "exec(" + "compile("
DECORATORE = "@" + "mock.patch('modulo.datetime.now')"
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
        self.scrivi("test_attesa.py", f"import time\n\n{SONNO}(5)\n{SONNO}(2)\n{SONNO}(0.2)\n# {SONNO}(30) commento\n")
        self.assertEqual(self.motivi(), {("tests/test_attesa.py", 3, pb.ATTESA)})

    def test_attesa_dentro_un_testo_non_conta(self):
        self.scrivi("test_testo.py", f'CODICE = "import time; {SONNO}(30)"\nlenta = ["python", "-c", "import time; {SONNO}(30)"]\n'
                                     f'def prova():\n    """Spiega che {SONNO}(30) aspetta."""\n    x = 1  # {SONNO}(30)\n')
        self.assertEqual(pb.sospette(self.tests), [])

    def test_sleep_di_asyncio_e_attesa_con_nome(self):
        self.scrivi("test_async.py", "import asyncio\n\nasync def a():\n    await asyncio.sleep(5)\n    await asyncio.sleep(1)\n")
        self.scrivi("test_nome.py", f"import time\nATTESA = 10\nPICCOLA = 1\n{SONNO}(ATTESA)\n{SONNO}(PICCOLA)\n{SONNO}(SCONOSCIUTA)\n")
        self.assertEqual(self.motivi(), {("tests/test_async.py", 4, pb.ATTESA), ("tests/test_nome.py", 4, pb.ATTESA)})

    def test_il_giorno_di_oggi_e_sospetto(self):
        self.scrivi("test_oggi.py", "import datetime\nfrom datetime import date, datetime as dt\n\n"
                                    "a = datetime.date.today()\nb = date.today()\nc = dt.utcnow()\nd = datetime.datetime.today()\n")
        self.assertEqual({r for _f, r, _m in self.motivi()}, {4, 5, 7})

    def test_orologio_finto_vale_per_la_prova_non_per_il_file(self):
        self.scrivi("test_due.py", "import datetime\nfrom unittest import mock\n\n\nclass T:\n"
                                   "    def test_finta(self):\n"
                                   "        with mock.patch('modulo.datetime') as orologio:\n            x = datetime.date.today()\n\n"
                                   "    def test_vera(self):\n        x = datetime.date.today()\n")
        self.assertEqual(self.motivi(), {("tests/test_due.py", 11, pb.OROLOGIO)})

    def test_orologio_finto_di_classe_e_side_effect(self):
        self.scrivi("test_classe.py", "import datetime\nfrom unittest import mock\n\n\n" + DECORATORE + "\nclass T:\n"
                                      "    def test_a(self):\n        x = datetime.datetime.now()\n")
        self.scrivi("test_falso.py", "import datetime\nfrom unittest import mock\n\n\ndef test_a():\n"
                                     "    with mock.patch('modulo.altro', side_effect=datetime):\n        x = datetime.datetime.now()\n")
        self.assertEqual(self.motivi(), {("tests/test_falso.py", 7, pb.OROLOGIO)})

    def test_attesa_con_argomento_che_non_si_conosce_non_e_segnalata(self):
        self.scrivi("test_ignoto.py", f"import time\n{SONNO}(calcola())\n{SONNO}()\n{SONNO}(SCONOSCIUTA)\n")
        self.assertEqual(pb.sospette(self.tests), [])

    def test_orologio_finto_con_nome_o_attributo_freezegun(self):
        self.scrivi("test_nome.py", "import datetime\nfrom freezegun import freeze_time\n\n\n@freeze_time('2026-01-01')\n"
                                    "def test_a():\n    x = datetime.date.today()\n")
        self.scrivi("test_attributo.py", "import datetime\nimport freezegun\n\n\ndef test_a():\n"
                                         "    with freezegun.freeze_time('2026-01-01'):\n        x = datetime.date.today()\n")
        self.assertEqual(pb.sospette(self.tests), [])

    def test_orologio_finto_a_livello_di_file_vale_per_le_istruzioni_fuori_dalle_funzioni(self):
        self.scrivi("test_modulo.py", "import datetime\nfrom unittest import mock\n\nmock.patch('m.datetime').start()\n"
                                      "x = datetime.date.today()\n")
        self.assertEqual(pb.sospette(self.tests), [])

    def test_file_che_python_non_legge_viene_saltato(self):
        self.scrivi("test_rotto.py", "def (:\n")
        (self.tests / "test_nullo.py").write_bytes(b"x = 1\x00\n")
        self.assertEqual(pb.sospette(self.tests), [])

    def test_un_nodo_che_non_e_funzione_classe_o_modulo_non_ripara_niente(self):
        self.assertEqual(pb._nodi_del_riparo(ast.Pass()), [])

    def test_le_eccezioni_non_sono_segnalate(self):
        self.scrivi("test_attesa.py", f"import time\n{SONNO}(10)\n")
        self.scrivi("test_altra.py", f"import time\n{SONNO}(10)\n")
        with mock.patch.object(pb, "ECCEZIONI", (("tests/test_attesa.py", "guardata a mano: sicura"),)):
            self.assertEqual(self.motivi(), {("tests/test_altra.py", 2, pb.ATTESA)})
        self.assertEqual(pb.ECCEZIONI, (("tests/test_recinto.py",
                                         "attesa necessaria: si controlla che una cosa non succeda"),))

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

    def test_righe_contate_anche_se_il_testo_ha_un_segnaposto(self):
        """Un testo con segnaposto (f"...") che comincia con un a capo conta come gli altri. Questa prova non
        dipende dall'elenco in docs/architettura: nella copia pubblica quella cartella non c'è, la prova
        dell'elenco si salta e questo caso restava senza prova (promozione del 9/12 ferma per una riga)."""
        segnaposto = 'f"\\' + 'n{nome} = 1"'
        self.scrivi("test_segnaposto.py", f"nome = 'x'\n{COMPILA}{segnaposto}, 'f', 'exec'), {{}})\n")
        self.scrivi("test_segnaposto_in_variabile.py",
                    f"nome = 'x'\ncodice = {segnaposto}\n{COMPILA}codice, 'f', 'exec'), {{}})\n")
        self.scrivi("test_segnaposto_pulito.py", f"nome = 'x'\n{COMPILA}f'{{nome}} = 1', 'f', 'exec'), {{}})\n")
        self.assertEqual(self.motivi(), {("tests/test_segnaposto.py", 2, pb.RIGHE),
                                         ("tests/test_segnaposto_in_variabile.py", 3, pb.RIGHE)})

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

    def test_l_elenco_non_cambia_se_si_spostano_le_righe(self):
        self.scrivi("test_attesa.py", f"import time\n{SONNO}(10)\n")
        prima = pb.testo_elenco(self.radice)
        self.scrivi("test_attesa.py", f"import time\n\n\n# righe nuove\n{SONNO}(10)\n")
        self.assertEqual(pb.testo_elenco(self.radice), prima)
        self.scrivi("test_attesa.py", f"import time\n{SONNO}(10)\n{SONNO}(11)\n")
        self.assertIn("| `tests/test_attesa.py` | 2 |", pb.testo_elenco(self.radice))

    def test_testo_elenco_non_scrive_niente(self):
        self.scrivi("test_attesa.py", f"import time\n{SONNO}(10)\n")
        testo = pb.testo_elenco(self.radice)
        self.assertIn("tests/test_attesa.py", testo)
        self.assertFalse((self.radice / pb.USCITA).exists())


def elenco_scritto(radice: Path) -> str:
    """Il testo dell'elenco scritto nel progetto. Se manca tutta la cartella docs/architettura (la copia pubblica
    non la porta) la prova salta; se la cartella c'è e l'elenco no, è un guasto vero e la prova diventa rossa."""
    file = radice / pb.USCITA
    if not file.parent.is_dir():
        raise unittest.SkipTest("l'elenco sta in docs/architettura, che non viaggia nella copia pubblica")
    if not file.is_file():
        raise AssertionError(f"manca {pb.USCITA}: rigeneralo con `python -m tools.prove_ballerine`")
    return file.read_text(encoding="utf-8")


class ElencoAggiornato(unittest.TestCase):
    """L'elenco in docs/ è uguale a quello che il programma scriverebbe adesso (ordine C40)."""

    def setUp(self):
        self.scritto = elenco_scritto(RADICE)

    def controlla(self, scritto):
        self.assertEqual(scritto, pb.testo_elenco(RADICE),
                         "L'elenco delle prove ballerine è vecchio: rigeneralo con `python -m tools.prove_ballerine`")

    def test_elenco_e_aggiornato(self):
        self.controlla(self.scritto)

    def test_se_manca_una_riga_il_messaggio_dice_cosa_fare(self):
        righe = self.scritto.splitlines(keepends=True)
        senza = "".join(r for i, r in enumerate(righe) if i != len(righe) - 1)
        with self.assertRaises(AssertionError) as errore:
            self.controlla(senza)
        self.assertIn("python -m tools.prove_ballerine", str(errore.exception))


class ElencoAssente(unittest.TestCase):
    """Senza la cartella docs/architettura (copia pubblica) si salta; con la cartella ma senza l'elenco è un guasto."""

    def radice_finta(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        return Path(cartella.name)

    def test_senza_la_cartella_si_salta(self):
        with self.assertRaises(unittest.SkipTest):
            elenco_scritto(self.radice_finta())

    def test_con_la_cartella_ma_senza_elenco_e_rosso_e_dice_cosa_fare(self):
        radice = self.radice_finta()
        (radice / pb.USCITA).parent.mkdir(parents=True)
        with self.assertRaises(AssertionError) as errore:
            elenco_scritto(radice)
        self.assertIn("python -m tools.prove_ballerine", str(errore.exception))

    def test_con_l_elenco_lo_legge(self):
        radice = self.radice_finta()
        (radice / pb.USCITA).parent.mkdir(parents=True)
        (radice / pb.USCITA).write_text("# Prove ballerine\n", encoding="utf-8")
        self.assertEqual(elenco_scritto(radice), "# Prove ballerine\n")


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
