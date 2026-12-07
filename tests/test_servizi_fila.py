import contextlib
import io
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from tools import fila_prossimo, servizi_fila


class ServiziFilaTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.radice = Path(tmp.name).resolve()
        self.cartella = self.radice / "runs" / "cotti-ordini"
        self.cartella.mkdir(parents=True)
        self.avvisi: list[str] = []
        self.chiamate = 0

    def giro(self, bene, ora):
        def controllo(_radice):
            self.chiamate += 1
            return bene, "" if bene else "PostgreSQL"

        return servizi_fila.pronti(self.cartella, self.radice, controllo, self.avvisi.append, lambda: ora)

    def test_attesa_crescente_e_una_sola_notifica_per_fermo(self):
        self.assertFalse(self.giro(False, 1000))
        self.assertFalse(self.giro(False, 1100))  # troppo presto: nessun controllo
        self.assertEqual(self.chiamate, 1)
        self.assertFalse(self.giro(False, 1300))
        self.assertFalse(self.giro(False, 1899))
        self.assertEqual(self.chiamate, 2)
        self.assertFalse(self.giro(False, 1900))
        self.assertEqual(servizi_fila._leggi(self.cartella / servizi_fila.STATO)["prossimo"], 2500)
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("PostgreSQL", self.avvisi[0])
        self.assertTrue(self.giro(True, 2500))
        self.assertEqual(len(self.avvisi), 2)
        self.assertFalse((self.cartella / servizi_fila.STATO).exists())
        self.assertTrue(self.giro(True, 2600))
        self.assertEqual(len(self.avvisi), 2)

    def test_stato_rovinato_vale_come_assente(self):
        for testo in ("rotto", "[1]"):
            (self.cartella / servizi_fila.STATO).write_text(testo, encoding="utf-8")
            self.assertTrue(self.giro(True, 1))
        self.assertEqual(self.avvisi, [])

    def finta_casa(self, preflight):
        return types.SimpleNamespace(load_config=lambda r: {}, apply_model_choice=lambda *a: None, preflight=preflight)

    def test_controllo_usa_quello_della_casa_senza_sporcare_lo_stdout(self):
        def preflight(_config):
            print("   ❌ ChromaDB: spento\n      → avvialo")
            return False

        with mock.patch.dict("sys.modules", {"start_house": self.finta_casa(preflight)}):
            with contextlib.redirect_stdout(io.StringIO()) as uscita:
                self.assertEqual(servizi_fila.controlla(self.radice), (False, "ChromaDB"))
        self.assertEqual(uscita.getvalue(), "")

    def test_controllo_rotto_vale_non_pronti_e_il_motivo_va_nel_log(self):
        def preflight(_config):
            raise RuntimeError("boh")

        with mock.patch.dict("sys.modules", {"start_house": self.finta_casa(preflight)}):
            with self.assertLogs("tools.servizi_fila", level="WARNING") as log:
                pronti, motivo = servizi_fila.controlla(self.radice)
        self.assertFalse(pronti)
        self.assertIn("boh", motivo)
        self.assertIn("boh", "\n".join(log.output))

    def test_controllo_che_esce_con_systemexit_non_lascia_partire_la_fila(self):
        def preflight(_config):
            raise SystemExit(1)

        (self.radice / "start_house.py").write_text("", encoding="utf-8")
        (self.cartella / "fila.txt").write_text("a/uno.txt\n", encoding="utf-8")
        with mock.patch.dict("sys.modules", {"start_house": self.finta_casa(preflight)}):
            with self.assertLogs("tools.servizi_fila", level="WARNING"):
                self.assertFalse(servizi_fila.pronti(self.cartella, self.radice, notifica=self.avvisi.append))
            (self.cartella / servizi_fila.STATO).unlink()
            with contextlib.chdir(self.radice), self.assertLogs("tools.servizi_fila", level="WARNING"):
                with mock.patch.object(servizi_fila.rimetti_non_pronti, "notifica_mac"):
                    with contextlib.redirect_stdout(io.StringIO()) as uscita:
                        fila_prossimo.main(["x", "runs/cotti-ordini/fila.txt", "runs/cotti-ordini/fila-stato.txt"])
        self.assertEqual(uscita.getvalue().strip(), "")
        self.assertFalse((self.cartella / "fila-stato.txt").exists())

    def test_la_fila_non_stampa_ordini_con_i_servizi_spenti(self):
        (self.radice / "start_house.py").write_text("", encoding="utf-8")
        (self.cartella / "fila.txt").write_text("a/uno.txt\n", encoding="utf-8")
        with contextlib.chdir(self.radice):
            for bene, atteso in ((False, ""), (True, "a/uno.txt")):
                with mock.patch.object(servizi_fila, "pronti", return_value=bene):
                    with contextlib.redirect_stdout(io.StringIO()) as uscita:
                        fila_prossimo.main(["x", "runs/cotti-ordini/fila.txt", "runs/cotti-ordini/fila-stato.txt"])
                self.assertEqual(uscita.getvalue().strip(), atteso)
        self.assertFalse((self.cartella / "fila-stato.txt").exists())


if __name__ == "__main__":
    unittest.main()
