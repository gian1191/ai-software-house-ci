import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import copia_accesa, promozione_pubblica, sonar_conteggio, sonar_duplicazione, sonar_main, sonar_pr

COPIA = promozione_pubblica.PROGETTO


def interruttore(valore):
    return mock.patch.dict(os.environ, {"CONTROLLI_PUBBLICI": valore, "SONAR_TOKEN": "t"})


class TestSonarProgettoCopia(unittest.TestCase):
    def test_progetto_e_file_del_valore(self):
        file = Path("/x/buono.txt")
        with interruttore("1"):
            self.assertEqual(copia_accesa.progetto_sonar(".", "p"), COPIA)
            self.assertEqual(copia_accesa.file_del_valore(".", file).name, "buono-copia.txt")
            self.assertEqual(sonar_main.progetto(), COPIA)
            self.assertEqual(sonar_conteggio.file_buono().name, "sonar-numero-buono-copia.txt")
            self.assertEqual(sonar_duplicazione.file_buono().name, "sonar-duplicazione-buona-copia.txt")
        with interruttore("0"):
            self.assertEqual(copia_accesa.progetto_sonar(".", "p"), "p")
            self.assertEqual(copia_accesa.file_del_valore(".", file), file)

    def test_pr_letta_col_numero_della_copia(self):
        risposta = mock.Mock()
        risposta.json.return_value = {"paging": {"total": 0}}
        with interruttore("1"), mock.patch("tools.sonar_gate_condizioni.pr_nella_copia", return_value=14), \
                mock.patch("tools.sonar_pr.requests.get", return_value=risposta) as get:
            self.assertEqual(sonar_pr.issue_aperte_pr(744, "t"), 0)
        self.assertEqual(get.call_args.kwargs["params"]["pullRequest"], "14")
        self.assertEqual(get.call_args.kwargs["params"]["componentKeys"], COPIA)

    def test_pr_non_analizzata_ferma(self):
        with interruttore("1"), mock.patch("tools.sonar_gate_condizioni.pr_nella_copia", return_value=None), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(sonar_pr.main(["744"]), 1)

    def test_conteggio_salva_nel_file_della_copia(self):
        with tempfile.TemporaryDirectory() as cartella, interruttore("1"), \
                mock.patch.object(sonar_conteggio, "FILE_BUONO", Path(cartella) / "n.txt"), \
                mock.patch.object(sonar_conteggio, "conta_aperte", return_value=3), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(sonar_conteggio.main(["salva"]), 0)
            self.assertEqual(sonar_conteggio.numero_buono(), 3)
            self.assertTrue((Path(cartella) / "n-copia.txt").is_file())


class TestPrNellaCopia(unittest.TestCase):
    def test_gh_muto(self):
        from tools import sonar_gate_condizioni
        muto = mock.Mock(return_value=mock.Mock(returncode=1, stdout=""))
        self.assertIsNone(sonar_gate_condizioni.pr_nella_copia("t", 1, muto))
        strano = mock.Mock(return_value=mock.Mock(returncode=0, stdout="claude/x\n"))
        self.assertIsNone(sonar_gate_condizioni.pr_nella_copia("t", 1, strano))


if __name__ == "__main__":
    unittest.main()
