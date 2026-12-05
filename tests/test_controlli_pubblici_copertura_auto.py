import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import controlli_pubblici as cp
from tools import copertura_pubblico_auto as cpa


class TestAggancio(unittest.TestCase):
    def esegui(self, esito, nome):
        uscita, errori = io.StringIO(), io.StringIO()
        with mock.patch.object(cp, "per_base", return_value=esito), \
                mock.patch.object(cpa, "dopo_esame", return_value=nome) as dopo, \
                contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(errori):
            self.assertEqual(cp.main(["x", "base", "sviluppo"]), 0)
        dopo.assert_called_once_with(esito, "sviluppo")
        return uscita.getvalue(), errori.getvalue()

    def test_rosso_mette_in_fila_e_lo_dice_su_stderr(self):
        uscita, errori = self.esegui(cp.Esito(cp.ROSSO, "gate", 7, True), "rilavora-copertura-sviluppo-1")
        self.assertEqual(uscita, "failure\n")
        self.assertIn("messo in fila l'ordine rilavora-copertura-sviluppo-1", errori)

    def test_senza_ordine_non_dice_niente(self):
        uscita, errori = self.esegui(cp.Esito(cp.VERDE, "ok", 7, True), None)
        self.assertEqual(uscita, "success\n")
        self.assertNotIn("messo in fila", errori)

    def test_il_ramo_della_casa_rilancia_con_i_suoi_file(self):
        esito, errori = cp.Esito(cp.ROSSO, "gate", 7, True), io.StringIO()

        def finto(_esito, _ramo, toccati):
            self.assertEqual(toccati(), ["tools/a.py"])
            return "rilavora-copertura-lavoro-x-1"

        with mock.patch.object(cp, "per_ramo", return_value=esito), \
                mock.patch.object(cp, "_git", return_value="tools/a.py") as git, \
                mock.patch.object(cpa, "dopo_esame_lavoro", side_effect=finto), \
                contextlib.redirect_stdout(io.StringIO()) as uscita, contextlib.redirect_stderr(errori):
            cp.main(["x", "pr", "ai-house/a", "sviluppo"])
        git.assert_called_once_with(["diff", "--name-only", "origin/sviluppo...origin/ai-house/a"])
        self.assertEqual(uscita.getvalue(), "False\n")
        self.assertIn("rilavora-copertura-lavoro-x-1", errori.getvalue())


class TestRilancia(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.runs = Path(d.name)
        self.cartella = self.runs / "cotti-ordini"
        (self.cartella / "g").mkdir(parents=True)
        (self.cartella / "g" / "uno.txt").write_text("FAI UNO\n", encoding="utf-8")
        (self.cartella / "fila.txt").write_text("# note\n\ng/uno.txt\n", encoding="utf-8")
        self.approva("g-uno", "S1")

    def approva(self, ordine, sessione):
        with (self.cartella / "fila-stato.txt").open("a", encoding="utf-8") as f:
            f.write(f"{ordine}: finito 2026-12-05 09:00:00 ✅ approvato dopo 1 cicli (sessione '{sessione}')\n")

    def lancia(self, sessione, scoperte=None, esito=None):
        trovate = {"tools/a.py": [3], "tools/altro.py": [9]} if scoperte is None else scoperte
        with mock.patch.object(cpa, "righe_per_file", return_value=trovate):
            return cpa.dopo_esame_lavoro(esito or cp.Esito(cp.ROSSO, "gate", 7, True), f"ai-house/{sessione}",
                                         lambda: ["tools/a.py"], self.runs, "t")

    def test_rimette_in_cima_il_lavoro_una_volta_per_sessione_fino_a_tre(self):
        primo = self.lancia("S1")
        self.assertEqual(primo, "rilavora-copertura-lavoro-g-uno-1")
        testo = (self.cartella / f"{primo}.txt").read_text(encoding="utf-8")
        self.assertIn("tools/a.py: righe 3", testo)
        self.assertNotIn("tools/altro.py", testo)
        self.assertTrue(testo.endswith("ORDINE ORIGINALE:\nFAI UNO\n"))
        self.assertEqual((self.cartella / "fila.txt").read_text().splitlines()[2], f"{primo}.txt")
        self.assertIsNone(self.lancia("S1"))  # stessa PR riesaminata
        self.approva(primo, "S2")
        secondo = self.lancia("S2")
        self.assertEqual(secondo, "rilavora-copertura-lavoro-g-uno-2")
        self.assertEqual((self.cartella / f"{secondo}.txt").read_text().count("ORDINE ORIGINALE"), 1)
        self.approva(secondo, "S3")
        terzo = self.lancia("S3")
        self.approva(terzo, "S4")
        self.assertIsNone(self.lancia("S4"))

    def test_casi_in_cui_non_rilancia(self):
        self.assertIsNone(self.lancia("ignota"))
        self.assertIsNone(self.lancia("S1", {"tools/altro.py": [1]}))
        self.assertIsNone(self.lancia("S1", esito=cp.Esito(cp.VERDE, "ok", 7, True)))
        self.assertIsNone(self.lancia("S1", esito=cp.Esito(cp.ROSSO, "x", 0, True)))
        (self.runs / cpa.SPENTA).write_text("")
        self.assertIsNone(self.lancia("S1"))

    def test_un_errore_non_nasconde_il_rosso(self):
        (self.cartella / "fila-stato.txt").unlink()
        self.assertIsNone(self.lancia("S1"))


class TestAzzera(unittest.TestCase):
    def test_il_verde_fa_ripartire_il_conto(self):
        with tempfile.TemporaryDirectory() as d:
            runs = Path(d)
            (runs / cpa.STATO).write_text(json.dumps({"sviluppo": {"tentativi": 3, "nome": "n"}, "altro": {}}))
            self.assertIsNone(cpa.dopo_esame(cp.Esito(cp.VERDE, "ok", 7, True), "sviluppo", runs))
            self.assertEqual(json.loads((runs / cpa.STATO).read_text()), {"altro": {}})
            cpa.azzera("sviluppo", runs)  # niente da togliere
            self.assertEqual(json.loads((runs / cpa.STATO).read_text()), {"altro": {}})

    def test_fila_che_non_si_legge(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertFalse(cpa._in_fila(Path(d) / "manca.txt", "n"))


if __name__ == "__main__":
    unittest.main()
