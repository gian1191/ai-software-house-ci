"""revisore_cli e revisore_controlli: rami di errore con finti comandi."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import revisore_cli, revisore_controlli


class Cli(unittest.TestCase):
    def test_radice_dal_git_common_dir(self):
        fine = subprocess.CompletedProcess([], 0, "/casa/.git\n", "")
        with mock.patch.object(revisore_cli.subprocess, "run", return_value=fine):
            self.assertEqual(revisore_cli.radice_repo(), "/casa")

    def test_file_richiesta_mancante(self):
        with self.assertRaises(RuntimeError):
            revisore_cli._leggi_richiesta_da_file("/non/esiste.txt")

    def test_richiesta_da_file_illeggibile_esce_con_1(self):
        with mock.patch("sys.stderr"):
            self.assertEqual(revisore_cli.main(["tema", "--richiesta", "@/non/esiste.txt"]), 1)

    def test_revisione_che_fallisce_esce_con_1(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(revisore_cli, "radice_repo", return_value=tmp), \
                mock.patch.object(revisore_cli, "scrivi_stato") as stato, \
                mock.patch.object(revisore_cli, "revisiona", side_effect=RuntimeError("giù")), mock.patch("sys.stderr"):
            self.assertEqual(revisore_cli.main(["tema", "--richiesta", "x"]), 1)
        stato.assert_called_once()

    def test_cartella_di_lavoro_esistente_viene_passata(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(revisore_cli, "radice_repo", return_value=tmp), \
                mock.patch.object(revisore_cli, "scrivi_stato"), \
                mock.patch.object(revisore_cli, "revisiona", return_value=(True, "ok")) as rev, mock.patch("builtins.print"):
            (Path(tmp) / "work" / "tema").mkdir(parents=True)
            self.assertEqual(revisore_cli.main(["tema", "--richiesta", "x"]), 0)
        self.assertTrue(rev.call_args.kwargs["cartella_lavoro"].endswith("work/tema"))


class Controlli(unittest.TestCase):
    def test_diff_in_errore_o_timeout_non_dà_file(self):
        with mock.patch.object(revisore_controlli.subprocess, "run", return_value=subprocess.CompletedProcess([], 1, "", "")):
            self.assertEqual(revisore_controlli.file_di_prova_toccati("/r", "t"), [])
        with mock.patch.object(revisore_controlli.subprocess, "run", side_effect=OSError):
            self.assertEqual(revisore_controlli.file_di_prova_toccati("/r", "t"), [])

    def test_esegui_timeout_errore_e_ultime_righe(self):
        run = revisore_controlli.subprocess
        # Una cartella di lavoro a parte: la casa («.») il recinto la rifiuta (K03).
        cartella = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, cartella, ignore_errors=True)
        with mock.patch.object(run, "run", side_effect=run.TimeoutExpired("x", 1)):
            self.assertEqual(revisore_controlli.esegui(["x"], cartella), (1, "non eseguito: timeout"))
        with mock.patch.object(run, "run", side_effect=OSError("no")):
            self.assertEqual(revisore_controlli.esegui(["x"], cartella), (1, "non eseguito: no"))
        lungo = "\n".join(str(i) for i in range(100))
        with mock.patch.object(run, "run", return_value=subprocess.CompletedProcess([], 3, lungo, "")):
            codice, ultime = revisore_controlli.esegui(["x"], cartella)
        self.assertEqual((codice, len(ultime.splitlines()), ultime.splitlines()[-1]), (3, 40, "99"))


def setUpModule():
    # Comandi veri: sul Mac dentro il recinto (K03), dove manca solo per le prove senza.
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


if __name__ == "__main__":
    unittest.main()
