"""pr_chiuse_numeri, stima_coda, limite_tempo, ordine_nomi_file, fila_prossimo, rilancio_non_approvata, pr_bozze_ferme."""
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import (fila_prossimo, limite_tempo, ordine_nomi_file, pr_bozze_ferme, pr_chiuse_numeri,
                   rilancio_non_approvata, stima_coda)


_SPENTO = mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": "0"})  # non dipende da runs/ del Mac


def setUpModule():
    _SPENTO.start()


def tearDownModule():
    _SPENTO.stop()


def esito(codice=0, out=""):
    return subprocess.CompletedProcess([], codice, out, "")


class PrChiuse(unittest.TestCase):
    def setUp(self):
        pr_chiuse_numeri._cache = None
        self.addCleanup(setattr, pr_chiuse_numeri, "_cache", None)

    def test_cache_e_errori(self):
        dati = json.dumps([{"number": 1, "state": "MERGED"}, {"number": 2, "state": "OPEN"}])
        run = mock.Mock(return_value=esito(0, dati))
        self.assertEqual(pr_chiuse_numeri.numeri(run, ora=lambda: 1000.0), {1})
        self.assertEqual(pr_chiuse_numeri.numeri(run, ora=lambda: 1001.0), {1})
        run.assert_called_once()
        pr_chiuse_numeri._cache = None
        self.assertEqual(pr_chiuse_numeri.numeri(mock.Mock(return_value=esito(0, '{"a": 1}'))), set())
        self.assertEqual(pr_chiuse_numeri.numeri(mock.Mock(side_effect=OSError)), set())


class StimaCoda(unittest.TestCase):
    def test_file_rotto_viene_riscritto_e_non_scrivibile_si_ignora(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "stima.json"
            file.write_text("{rotto")
            with mock.patch.object(stima_coda, "_percorso", return_value=file):
                stima_coda.registra("suite", 10.0)
                self.assertEqual(json.loads(file.read_text()), {"suite": [10.0]})
                with mock.patch.object(Path, "open", side_effect=OSError):
                    stima_coda.registra("suite", 11.0)


class LimiteTempo(unittest.TestCase):
    def test_uccide_anche_con_sigterm_ignorato(self):
        with mock.patch.object(limite_tempo.subprocess, "Popen") as popen, \
                mock.patch.object(limite_tempo.os, "getpgid", return_value=7), \
                mock.patch.object(limite_tempo.os, "killpg") as killpg, mock.patch("sys.stderr"), \
                mock.patch.object(limite_tempo, "_processi", return_value={}), \
                mock.patch.object(limite_tempo, "_aspetta", side_effect=subprocess.TimeoutExpired("x", 1)):
            # K55: nessuno resta acceso; K99: il tempo scade nell'attesa che intanto aggiorna l'elenco
            processo = popen.return_value
            processo.wait.side_effect = [subprocess.TimeoutExpired("x", 10), 0]
            self.assertEqual(limite_tempo.esegui_con_limite(["x"], 1), limite_tempo.CODICE_SCADUTO)
        self.assertEqual(killpg.call_count, 2)


class OrdineNomi(unittest.TestCase):
    def test_main(self):
        with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(ordine_nomi_file.main(["x"]), 2)
        self.assertIn("uso:", out.getvalue())


class FilaProssimo(unittest.TestCase):
    def test_main_argomenti_percorso_fuori_e_fila_vera(self):
        self.assertEqual(fila_prossimo.main(["x"]), 2)
        self.assertEqual(fila_prossimo.main(["x", "/etc/hosts", "/etc/hosts"]), 1)
        with tempfile.TemporaryDirectory() as tmp, mock.patch("os.getcwd", return_value=tmp), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            (Path(tmp) / "fila.txt").write_text("a.txt\n")
            (Path(tmp) / "a.txt").write_text("fai x")
            with mock.patch.object(fila_prossimo.ordine_da_eseguire, "da_eseguire", return_value=True):
                self.assertEqual(fila_prossimo.main(["x", str(Path(tmp) / "fila.txt"), str(Path(tmp) / "stato.txt")]), 0)
        self.assertTrue(out.getvalue().strip())


class RilancioNonApprovata(unittest.TestCase):
    def test_righe_rotte(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "s").mkdir()
            (Path(tmp) / "s" / "events.jsonl").write_text('rotta\n{"task": " fai x "}\n')
            self.assertEqual(rilancio_non_approvata.task_originale(Path(tmp), "s"), "fai x")


class BozzeFerme(unittest.TestCase):
    def test_data_non_valida(self):
        pr = {"isDraft": True, "updatedAt": "ieri", "statusCheckRollup": [{"conclusion": "FAILURE"}]}
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr), "")

    def test_diff_in_errore(self):
        self.assertEqual(pr_bozze_ferme.toglie_codice("r", ".", mock.Mock(return_value=esito(1))), [])


if __name__ == "__main__":
    unittest.main()
