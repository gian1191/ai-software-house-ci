import contextlib
import io
import json
import runpy
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tools import fila_precedenza, pagella


ADESSO = datetime(2026, 12, 7, 12, 0, 0)
IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X)"
MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"


def riga(telefono, ok, ora="2026-12-07 10:00:00"):
    sala, scheda = ("sì", "sì") if ok else ("no", "no")
    messaggio = f"stato pagina: SalaPagine={sala}, scheda Claude costruita={scheda}"
    return json.dumps({"ora": ora, "telefono": telefono, "messaggio": messaggio}, ensure_ascii=False)


class TelefonoTest(unittest.TestCase):
    def test_quattro_iphone_uno_a_posto_e_due_mac(self):
        righe = [riga(IPHONE, True), riga(IPHONE, False), riga(IPHONE, False), riga(IPHONE, False),
                 riga(MAC, True), riga(MAC, False)]
        self.assertEqual(pagella.telefono_a_posto(righe, adesso=ADESSO), (1, 4))

    def test_riga_rotta_saltata(self):
        righe = ["questa non è json", riga(IPHONE, True)]
        self.assertEqual(pagella.telefono_a_posto(righe, adesso=ADESSO), (1, 1))

    def test_vecchie_e_altri_messaggi_non_contano(self):
        vecchia = riga("Android", True, ora="2026-11-01 10:00:00")
        altro = json.dumps({"ora": "2026-12-07 10:00:00", "telefono": IPHONE, "messaggio": "errore: boh"})
        self.assertEqual(pagella.telefono_a_posto([vecchia, altro], adesso=ADESSO), (0, 0))


class OrdiniTest(unittest.TestCase):
    def test_tre_finiti_due_con_spunta(self):
        stato = ["a: avviato 2026-12-01 10:00:00", "a: finito 2026-12-01 10:10:00 ✅ ok",
                 "b: finito 2026-12-02 10:10:00 ❌ no", "c: finito 2026-12-03 10:10:00 ✅ ok"]
        self.assertEqual(pagella.approvati(stato), (2, 3))

    def test_conta_solo_gli_ultimi(self):
        stato = [f"o{i}: finito 2026-12-01 10:00:00 ✅" for i in range(5)] + ["x: finito 2026-12-02 10:00:00 ❌"]
        self.assertEqual(pagella.approvati(stato, ultimi=2), (1, 2))


class StanchiTest(unittest.TestCase):
    def test_attivo_con_tre_avvii_e_commentato_con_cinque(self):
        fila = ["# nota", "", "rilavora-x.txt", "# rilavora-y.txt", "ux/a.txt"]
        stato = ["rilavora-x: avviato 1", "rilavora-x: avviato 2", "rilavora-x: avviato 3"] + \
                [f"rilavora-y: avviato {i}" for i in range(5)]
        self.assertEqual(pagella.rifacimenti_stanchi(fila, stato), 1)

    def test_un_solo_avvio_non_basta(self):
        self.assertEqual(pagella.rifacimenti_stanchi(["rilavora-x.txt"], ["rilavora-x: avviato 1"]), 0)

    def test_stessa_regola_della_fila(self):
        stato = ["rilavora-x: avviato 1", "rilavora-x: avviato 2"]
        self.assertTrue(fila_precedenza.stanco("rilavora-x.txt", stato))
        self.assertEqual(pagella.rifacimenti_stanchi(["rilavora-x.txt"], stato), 1)


class MainTest(unittest.TestCase):
    def test_file_mancanti_non_rompono(self):
        with tempfile.TemporaryDirectory() as cartella:
            fuori = io.StringIO()
            with contextlib.redirect_stdout(fuori):
                codice = pagella.main(radice=Path(cartella))
            self.assertEqual(codice, 0)
            self.assertEqual(fuori.getvalue().count("non misurabile"), 3)

    def test_scrive_pagella_txt(self):
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            (radice / "runs" / "cotti-ordini").mkdir(parents=True)
            (radice / "runs" / "errori-pagina.log").write_text(riga(IPHONE, True, ora=datetime.now().strftime("%Y-%m-%d %H:%M:%S")) + "\n", encoding="utf-8")
            (radice / "runs" / "cotti-ordini" / "fila.txt").write_text("a.txt\n", encoding="utf-8")
            (radice / "runs" / "cotti-ordini" / "fila-stato.txt").write_text("a: finito 2026-12-01 10:00:00 ✅\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(pagella.main(radice=radice), 0)
            testo = (radice / "runs" / "pagella.txt").read_text(encoding="utf-8")
            self.assertIn("1 aperture su 1", testo)
            self.assertIn("1 approvati sugli ultimi 1", testo)
            self.assertIn("Rifacimenti stanchi ancora in fila: 0.", testo)


class PagellaCheNonSiScriveTest(unittest.TestCase):
    def test_se_runs_non_si_puo_creare_la_pagella_si_stampa_lo_stesso(self):
        with tempfile.TemporaryDirectory() as cartella:
            radice = Path(cartella)
            (radice / "runs").write_text("sono un file")
            fuori = io.StringIO()
            with contextlib.redirect_stdout(fuori):
                self.assertEqual(pagella.main(radice=radice), 0)
            self.assertIn("non misurabile", fuori.getvalue())
            self.assertEqual((radice / "runs").read_text(), "sono un file")

    def test_avvio_come_programma(self):
        fuori = io.StringIO()
        # mkdir finto che fallisce: così l'avvio vero non scrive niente nella casa
        with mock.patch.dict(sys.modules), mock.patch.object(Path, "mkdir", side_effect=OSError), \
                contextlib.redirect_stdout(fuori), self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.pagella", None)
            runpy.run_module("tools.pagella", run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)
        self.assertIn("Rifacimenti stanchi", fuori.getvalue())


if __name__ == "__main__":
    unittest.main()
