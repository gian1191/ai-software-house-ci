import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import revisore_cli, revisore_stato


class TestRevisoreCliStato(unittest.TestCase):
    def _lancia(self, esito):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(revisore_cli, "radice_repo", return_value=tmp), \
                 mock.patch.object(revisore_cli, "revisiona", return_value=esito):
                codice = revisore_cli.main(["prova", "--richiesta", "testo"])
            return codice, revisore_stato.leggi_stato(Path(tmp))

    def test_approvata_scrive_stato_approvata(self):
        codice, stato = self._lancia((True, "ok"))
        self.assertEqual(codice, 0)
        self.assertEqual(stato["stato"], "approvata")

    def test_bocciata_scrive_stato_bocciata(self):
        codice, stato = self._lancia((False, "no"))
        self.assertEqual(codice, 1)
        self.assertEqual(stato["stato"], "bocciata")


if __name__ == "__main__":
    unittest.main()
