import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import land_senza_rifare as lsr


class PuoSaltareSuiteTest(unittest.TestCase):
    def test_file_diversi_si_salta(self):
        self.assertTrue(lsr.puo_saltare_suite({"tools/a.py", "tests/test_a.py"}, {"tools/b.py"}))

    def test_stesso_file_si_rifa(self):
        self.assertFalse(lsr.puo_saltare_suite({"tools/a.py"}, {"tools/a.py", "tools/b.py"}))

    def test_file_condiviso_in_main_si_rifa(self):
        self.assertFalse(lsr.puo_saltare_suite({"tools/a.py"}, {"requirements.txt"}))

    def test_file_condiviso_nella_pr_si_rifa(self):
        self.assertFalse(lsr.puo_saltare_suite({"tools/session_sync.sh"}, {"tools/b.py"}))

    def test_cartella_condivisa_si_rifa(self):
        self.assertFalse(lsr.puo_saltare_suite({"tools/a.py"}, {".github/workflows/ci.yml"}))

    def test_gruppi_vuoti_si_rifa(self):
        self.assertFalse(lsr.puo_saltare_suite(set(), {"tools/b.py"}))
        self.assertFalse(lsr.puo_saltare_suite({"tools/a.py"}, set()))


def testi(**file):
    """Il contenuto dei file nuovi di main, letto da un dizionario invece che dal disco."""
    return lambda nome: file.get(nome.replace("/", "__").replace(".", "_"))


class LegamiTest(unittest.TestCase):
    """B13: nomi diversi ma stesso pezzo. Una prova nuova di main su un file del lavoro, o un file nuovo di main
    che importa un modulo del lavoro: la suite non si salta, ripartono le prove mirate."""

    def test_prova_nuova_che_importa_il_file_del_lavoro(self):
        leggi = testi(tests__test_a_py="from tools import a\n")
        self.assertFalse(lsr.puo_saltare_suite({"tools/a.py"}, {"tests/test_a.py"}, leggi))
        self.assertEqual(lsr.scelta({"tools/a.py"}, {"tests/test_a.py"}, leggi), lsr.SOLO_MIRATE)

    def test_prova_nuova_che_importa_con_il_nome_intero(self):
        leggi = testi(tests__test_x_py="import tools.a as modulo\n")
        self.assertFalse(lsr.puo_saltare_suite({"tools/a.py"}, {"tests/test_x.py"}, leggi))

    def test_prova_nuova_che_nomina_il_modulo_senza_importarlo(self):
        leggi = testi(tests__test_x_py='SCRIPT = "python -m tools.lavoro_mio"\n')
        self.assertFalse(lsr.puo_saltare_suite({"tools/lavoro_mio.py"}, {"tests/test_x.py"}, leggi))

    def test_prova_nuova_che_nomina_uno_script(self):
        leggi = testi(tests__test_x_py='CMD = ["scripts/avvia.sh", "--prova"]\n')
        self.assertFalse(lsr.puo_saltare_suite({"scripts/avvia.sh"}, {"tests/test_x.py"}, leggi))

    def test_prova_nuova_che_nomina_uno_script_senza_estensione(self):  # un nome con «_» è abbastanza preciso
        leggi = testi(tests__test_x_py='CASA = "avvia_casa"\n')
        self.assertFalse(lsr.puo_saltare_suite({"scripts/avvia_casa.sh"}, {"tests/test_x.py"}, leggi))
        self.assertTrue(lsr.puo_saltare_suite({"scripts/avvia.sh"}, {"tests/test_x.py"}, testi(tests__test_x_py='"avvia"\n')))

    def test_file_nuovo_di_main_che_importa_il_modulo_del_lavoro(self):
        leggi = testi(tools__b_py="from tools import a\n\nprint(a)\n")
        self.assertFalse(lsr.puo_saltare_suite({"tools/a.py"}, {"tools/b.py"}, leggi))
        self.assertEqual(lsr.scelta({"tools/a.py"}, {"tools/b.py"}, leggi), lsr.SOLO_MIRATE)

    def test_file_nuovo_di_main_che_importa_una_funzione_del_lavoro(self):
        leggi = testi(tools__b_py="from tools.a import fai\n")
        self.assertFalse(lsr.puo_saltare_suite({"tools/a.py"}, {"tools/b.py"}, leggi))

    def test_file_nuovo_di_main_con_import_relativo(self):
        leggi = testi(tools__b_py="from . import a\n")
        self.assertFalse(lsr.puo_saltare_suite({"tools/a.py"}, {"tools/b.py"}, leggi))

    def test_cambio_di_un_pacchetto_e_chi_lo_importa(self):
        leggi = testi(tools__b_py="import tools\n")
        self.assertFalse(lsr.puo_saltare_suite({"tools/__init__.py"}, {"tools/b.py"}, leggi))

    def test_file_senza_legami_si_salta_come_oggi(self):
        leggi = testi(tools__b_py="import json\nfrom tools import c\n", tests__test_b_py="from tools import b\n")
        self.assertTrue(lsr.puo_saltare_suite({"tools/a.py"}, {"tools/b.py", "tests/test_b.py"}, leggi))
        self.assertEqual(lsr.scelta({"tools/a.py"}, {"tools/b.py"}, leggi), lsr.SALTA)

    def test_file_che_non_si_legge_non_lega(self):  # tolto da main, o non python: nessun legame da leggere
        self.assertTrue(lsr.puo_saltare_suite({"tools/a.py"}, {"tests/test_tolta.py", "tools/b.py"}, testi()))
        self.assertTrue(lsr.puo_saltare_suite({"tools/a.py"}, {"docs/a.txt"}, testi(docs__a_txt="tools/a.py\n")))

    def test_python_che_non_si_analizza_lega_se_nomina(self):
        leggi = testi(tests__test_x_py="def rotto(:\n    a\n")
        self.assertFalse(lsr.puo_saltare_suite({"tools/a.py"}, {"tests/test_x.py"}, leggi))
        self.assertTrue(lsr.puo_saltare_suite({"tools/a.py"}, {"tools/b.py"}, testi(tools__b_py="def rotto(:\n")))

    def test_i_motivi_forti_restano_rifai(self):
        leggi = testi(tests__test_a_py="from tools import a\n")
        self.assertEqual(lsr.scelta({"tools/a.py"}, {"tools/a.py", "tests/test_a.py"}, leggi), lsr.RIFAI)
        self.assertEqual(lsr.scelta({"tools/a.py"}, {"requirements.txt", "tests/test_a.py"}, leggi), lsr.RIFAI)

    def test_legge_dal_disco_della_cartella_corrente(self):
        with tempfile.TemporaryDirectory() as cartella:
            (Path(cartella) / "tests").mkdir()
            (Path(cartella) / "tests" / "test_a.py").write_text("from tools import a\n")
            prima = os.getcwd()
            os.chdir(cartella)
            try:
                self.assertFalse(lsr.puo_saltare_suite({"tools/a.py"}, {"tests/test_a.py"}))
                self.assertTrue(lsr.puo_saltare_suite({"tools/a.py"}, {"tests/test_manca.py", "../fuori.py"}))
            finally:
                os.chdir(prima)


class FileCambiatiTest(unittest.TestCase):
    def test_nome_strano_non_arriva_a_git(self):
        with mock.patch("subprocess.run") as run:
            self.assertIsNone(lsr.file_cambiati("main; rm -rf x", "HEAD"))
            run.assert_not_called()

    def test_git_che_fallisce_da_none(self):
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=128, stdout="")):
            self.assertIsNone(lsr.file_cambiati("a", "b"))

    def test_legge_i_nomi(self):
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0, stdout="x.py\ny.py\n")):
            self.assertEqual(lsr.file_cambiati("a", "b"), {"x.py", "y.py"})


class MainTest(unittest.TestCase):
    def test_codice_uscita(self):
        with mock.patch.object(lsr, "file_cambiati", side_effect=[{"b.py"}, {"a.py"}]):
            self.assertEqual(lsr.main(["x", "y", "z"]), 0)
        with mock.patch.object(lsr, "file_cambiati", side_effect=[{"a.py"}, {"a.py"}]):
            self.assertEqual(lsr.main(["x", "y", "z"]), 1)
        with mock.patch.object(lsr, "file_cambiati", return_value=None):
            self.assertEqual(lsr.main(["x", "y", "z"]), 1)
        with mock.patch.object(lsr, "file_cambiati", side_effect=[{"tests/test_a.py"}, {"tools/a.py"}]), \
                mock.patch.object(lsr, "_leggi_dal_disco", return_value="from tools import a\n"):
            self.assertEqual(lsr.main(["x", "y", "z"]), 2)  # B13: solo le prove mirate
        self.assertEqual(lsr.main([]), 1)

    def test_stampa_quanti_file_ha_cambiato_la_base(self):  # B34: il land lo scrive nel registro
        for nuovi, della_pr, codice in (({"b.py", "c.txt"}, {"a.py"}, 0), ({"a.py", "b.py"}, {"a.py"}, 1)):
            with self.subTest(codice=codice), mock.patch.object(lsr, "file_cambiati", side_effect=[nuovi, della_pr]), \
                    mock.patch("builtins.print") as stampa:
                self.assertEqual(lsr.main(["x", "y", "z"]), codice)
                stampa.assert_any_call("file cambiati: 2")


if __name__ == "__main__":
    unittest.main()
