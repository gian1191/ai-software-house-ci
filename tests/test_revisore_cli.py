"""Test per tools/revisore_cli.py"""
import unittest
from unittest import mock
import tempfile
import os

from tools import revisore_cli


class TestRevisoreCLI(unittest.TestCase):
    @mock.patch("tools.revisore_cli.radice_repo")
    @mock.patch("tools.revisore_cli.revisiona")
    @mock.patch("tools.revisore_cli.scrivi_stato")
    def test_approvata(self, mock_scrivi_stato, mock_revisiona, mock_radice):
        mock_radice.return_value = "/fake/radice"
        mock_revisiona.return_value = (True, "ok")

        risultato = revisore_cli.main(["prova", "--richiesta", "x"])

        self.assertEqual(risultato, 0)
        mock_revisiona.assert_called_once_with(
            "/fake/radice", "prova", "x", cartella_lavoro=None
        )
        mock_scrivi_stato.assert_any_call("/fake/radice", "prova", "in corso")
        mock_scrivi_stato.assert_any_call("/fake/radice", "prova", "approvata", "ok")

    @mock.patch("tools.revisore_cli.radice_repo")
    @mock.patch("tools.revisore_cli.revisiona")
    @mock.patch("tools.revisore_cli.scrivi_stato")
    def test_non_approvata(self, mock_scrivi_stato, mock_revisiona, mock_radice):
        mock_radice.return_value = "/fake/radice"
        mock_revisiona.return_value = (False, "problema")

        risultato = revisore_cli.main(["prova", "--richiesta", "x"])

        self.assertEqual(risultato, 1)
        mock_revisiona.assert_called_once_with(
            "/fake/radice", "prova", "x", cartella_lavoro=None
        )
        mock_scrivi_stato.assert_any_call("/fake/radice", "prova", "in corso")
        mock_scrivi_stato.assert_any_call("/fake/radice", "prova", "bocciata", "problema")

    @mock.patch("tools.revisore_cli.radice_repo")
    @mock.patch("tools.revisore_cli.revisiona")
    @mock.patch("tools.revisore_cli.scrivi_stato")
    def test_runtime_error(self, mock_scrivi_stato, mock_revisiona, mock_radice):
        mock_radice.return_value = "/fake/radice"
        mock_revisiona.side_effect = RuntimeError("boom")

        risultato = revisore_cli.main(["prova", "--richiesta", "x"])

        self.assertEqual(risultato, 1)
        mock_scrivi_stato.assert_called_once_with("/fake/radice", "prova", "in corso")
        mock_scrivi_stato.assert_called_once_with("/fake/radice", "prova", "in corso")

    @mock.patch("tools.revisore_cli.radice_repo")
    @mock.patch("tools.revisore_cli.revisiona")
    @mock.patch("tools.revisore_cli.scrivi_stato")
    def test_richiesta_da_file(self, mock_scrivi_stato, mock_revisiona, mock_radice):
        mock_radice.return_value = "/fake/radice"
        mock_revisiona.return_value = (True, "ok")

        with tempfile.NamedTemporaryFile(mode="w", delete=False, encoding="utf-8") as f:
            f.write("testo dal file")
            temp_path = f.name

        try:
            risultato = revisore_cli.main(["prova", "--richiesta", f"@{temp_path}"])
            self.assertEqual(risultato, 0)
            mock_revisiona.assert_called_once_with(
                "/fake/radice", "prova", "testo dal file", cartella_lavoro=None
            )
            mock_scrivi_stato.assert_any_call("/fake/radice", "prova", "in corso")
            mock_scrivi_stato.assert_any_call("/fake/radice", "prova", "approvata", "ok")
        finally:
            os.unlink(temp_path)


if __name__ == "__main__":
    unittest.main()
