import tempfile
import unittest
from pathlib import Path

from tools import sessione_unica_togli as togli


def _s(nome: str, status: str, last: int, task: str = "ordine uno") -> dict:
    return {"session": nome, "status": status, "last": last, "started": last, "task": task, "project": "p"}


class TestDaTogliere(unittest.TestCase):
    def test_resta_l_approvata_e_le_non_approvate_vanno_via(self):
        sommari = [_s("a", "non approvata", 1), _s("b", "approvata", 2), _s("c", "non approvata", 3)]
        self.assertEqual({v["session"] for v in togli.da_togliere(sommari)}, {"a", "c"})

    def test_due_non_approvate_ne_resta_una(self):
        voci = togli.da_togliere([_s("a", "non approvata", 1), _s("b", "non approvata", 2)])
        self.assertEqual([v["session"] for v in voci], ["a"])

    def test_in_corso_e_unica_approvata_non_si_tolgono(self):
        sommari = [_s("a", "in corso", 5), _s("b", "approvata", 2), _s("c", "in corso", 1)]
        self.assertEqual(togli.da_togliere(sommari), [])

    def test_ordini_diversi_o_senza_ordine_non_si_toccano(self):
        sommari = [_s("a", "non approvata", 1, "primo"), _s("b", "non approvata", 2, "secondo"),
                   {"session": "c", "status": "non approvata"}, {"session": "d", "status": "non approvata"}]
        self.assertEqual(togli.da_togliere(sommari), [])


class TestCestino(unittest.TestCase):
    def test_sposta_scrive_elenco_e_salta_le_mancanti(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            (runs / "a").mkdir()
            (runs / "a" / "events.jsonl").write_text("x", encoding="utf-8")
            spostate = togli.sposta_nel_cestino(runs, [{"session": "a", "motivo": "vecchia"},
                                                        {"session": "manca", "motivo": "boh"}], "20261116")
            self.assertEqual(spostate, ["a"])
            self.assertFalse((runs / "a").exists())
            self.assertTrue((runs / "cestino-sessioni" / "20261116" / "a" / "events.jsonl").exists())
            elenco = (runs / "cestino-sessioni" / "20261116" / "ELENCO.txt").read_text(encoding="utf-8")
            self.assertIn("a: vecchia", elenco)
            self.assertNotIn("manca", elenco)


if __name__ == "__main__":
    unittest.main()
