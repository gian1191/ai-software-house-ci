"""Prove dello smistatore: ogni sessione non approvata ha un destino."""

import tempfile
import unittest
import unittest.mock
from pathlib import Path

from tools import smistatore_sessioni as sm

BOCCIATO = "a: finito 2026-11-26 01:00:00 ⚠️ non approvato entro i cicli massimi dopo 7 cicli"
APPROVATO = "a: finito 2026-11-26 02:00:00 ✅ approvato dopo 1 cicli"


class TestSmistatore(unittest.TestCase):
    def test_lavoro_gia_in_main_si_cancella(self):
        self.assertEqual(sm.destino("a", [BOCCIATO], False, True), sm.CANCELLA)

    def test_ordine_poi_approvato_si_cancella(self):
        self.assertEqual(sm.destino("a", [BOCCIATO, APPROVATO], False, False), sm.CANCELLA)

    def test_ordine_gia_in_fila_aspetta(self):
        self.assertEqual(sm.destino("a", [BOCCIATO], True, False), sm.ASPETTA)

    def test_una_bocciatura_fuori_fila_si_rimette(self):
        self.assertEqual(sm.destino("a", [BOCCIATO], False, False), sm.RIMETTI)

    def test_due_bocciature_vanno_allo_spezzatore(self):
        self.assertEqual(sm.destino("a", [BOCCIATO, BOCCIATO], False, False), sm.SPEZZA)

    def test_rilavora_pr_va_allo_spezzatore(self):
        riga = "rilavora-pr-9: finito 2026-11-26 01:00:00 ⚠️ non approvato entro i cicli massimi dopo 5 cicli"
        self.assertEqual(sm.destino("rilavora-pr-9", [riga], False, False), sm.SPEZZA)

    def test_rapporto_scritto_su_file(self):
        righe = sm.rapporto(["a"], [BOCCIATO], set(), set())
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "smistamento.txt"
            sm.scrivi_rapporto(f, righe)
            self.assertEqual(f.read_text(encoding="utf-8"), "a: rimetti-in-fila\n")


if __name__ == "__main__":
    unittest.main()


class TestEsegui(unittest.TestCase):
    def test_rimette_in_fila_solo_il_bocciato_una_volta(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d)
            (c / "uno.txt").write_text("ordine", encoding="utf-8")
            (c / "fila.txt").write_text("altro.txt\n", encoding="utf-8")
            (c / "fila-stato.txt").write_text(BOCCIATO.replace("a:", "uno:") + "\n", encoding="utf-8")
            sm.esegui(c)
            self.assertIn("uno.txt", (c / "fila.txt").read_text(encoding="utf-8").splitlines())
            self.assertEqual((c / "smistamento.txt").read_text(encoding="utf-8"), "uno: rimetti-in-fila\n")
            sm.esegui(c)  # secondo giro: ora è già in fila, non si ripete
            self.assertEqual((c / "fila.txt").read_text(encoding="utf-8").count("uno.txt"), 1)


    def test_percorso_fuori_cartella_non_va_in_fila(self):
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / "ordini"
            c.mkdir()
            (c / "fila.txt").write_text("", encoding="utf-8")
            (c / "fila-stato.txt").write_text(BOCCIATO.replace("a:", "uno:") + "\n", encoding="utf-8")
            with unittest.mock.patch.object(sm, "percorso_ordine", return_value="../fuori.txt"):
                sm.esegui(c)
            self.assertNotIn("fuori", (c / "fila.txt").read_text(encoding="utf-8"))
