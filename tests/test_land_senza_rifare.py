import unittest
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
        self.assertEqual(lsr.main([]), 1)


if __name__ == "__main__":
    unittest.main()
