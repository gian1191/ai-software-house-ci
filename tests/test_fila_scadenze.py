import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from tools import fila_guardie, fila_prossimo, fila_scadenze
from tools.ordine_da_eseguire import da_eseguire

ADESSO = datetime(2026, 11, 27, 12, 0, 0)
BOCC_VECCHIA = "x: finito 2026-11-26 23:35:25 ⚠️ non approvato dopo 7 cicli"
BOCC_RECENTE = "x: finito 2026-11-27 11:40:00 ⚠️ non approvato dopo 7 cicli"


class ScadenzeTest(unittest.TestCase):
    def test_data_della_riga(self):
        self.assertEqual(fila_scadenze.data_della_riga("a: SALTATO 2026-11-27 12:13:09 freno", " SALTATO "), datetime(2026, 11, 27, 12, 13, 9))
        self.assertIsNone(fila_scadenze.data_della_riga("a: finito 1 ⚠️"))

    def test_senza_data_non_scade(self):
        self.assertFalse(fila_scadenze.scaduta("a: finito 1 ⚠️", fila_scadenze.SCADENZA_FRENO, ADESSO))

    def test_freno_cade_dopo_un_ora(self):
        self.assertEqual(fila_guardie.ultimi_due_bocciati([BOCC_VECCHIA, BOCC_VECCHIA], ADESSO), [])
        self.assertEqual(fila_guardie.ultimi_due_bocciati([BOCC_RECENTE, BOCC_RECENTE], ADESSO), ["x"])

    def test_saltato_recente_non_si_riprende_subito(self):
        recente = "y: SALTATO 2026-11-27 11:50:00 freno serie, bocciato"
        vecchio = "y: SALTATO 2026-11-27 11:00:00 freno serie, bocciato"
        self.assertFalse(da_eseguire("y", [recente], adesso=ADESSO))
        self.assertTrue(da_eseguire("y", [vecchio], adesso=ADESSO))

    def test_la_fila_passa_all_ordine_dopo_quello_saltato(self):
        fila = ["a/1_x.txt", "b/2_y.txt"]
        stato = ["a-1_x: SALTATO 2999-01-01 00:00:00 freno serie, bocciato"]  # data lontana: la pausa non è mai finita
        self.assertEqual(fila_prossimo.prossimo(fila, stato, gia_fatto=None), "b/2_y.txt")

    def test_se_sono_tutti_saltati_non_ne_esce_nessuno(self):
        fila = ["a/1_x.txt"]
        stato = ["a-1_x: SALTATO 2999-01-01 00:00:00 freno serie, bocciato"]
        self.assertEqual(fila_prossimo.prossimo(fila, stato), "")


if __name__ == "__main__":
    unittest.main()
