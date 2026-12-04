import json
import tempfile
import unittest
from pathlib import Path

from tools import fila_pubblicazione as fp

PR = "https://github.com/x/y/pull/253"


def _sessione(radice: Path, nome: str, testi: list[str]) -> None:
    cartella = radice / nome
    cartella.mkdir()
    (cartella / "events.jsonl").write_text("\n".join(json.dumps({"text": t}) for t in testi), encoding="utf-8")


class TestFilaPubblicazione(unittest.TestCase):
    def test_sessione_da_dettaglio(self):
        self.assertEqual(fp.sessione_da_dettaglio("2026 ✅ approvato dopo 1 cicli (sessione 'S-1')"), "S-1")
        self.assertEqual(fp.sessione_da_dettaglio("niente"), "")
        self.assertEqual(fp.sessione_da_dettaglio(None), "")

    def test_pr_da_eventi_prende_l_ultima(self):
        with tempfile.TemporaryDirectory() as d:
            _sessione(Path(d), "S-1", ["ciao", "PR in bozza: https://github.com/x/y/pull/9", f"PR: {PR}"])
            self.assertEqual(fp.pr_da_eventi(d, "S-1"), PR)
            self.assertEqual(fp.pr_da_eventi(d, "manca"), "")
            self.assertEqual(fp.pr_da_eventi(d, "../S-1"), "")

    def test_frasi(self):
        self.assertIn("unita", fp.frase_pubblicazione("in_attesa"))
        self.assertEqual(fp.frase_pubblicazione("pubblicata"), "Pubblicato in main")
        self.assertEqual(fp.frase_pubblicazione("altro"), "")

    def test_con_pubblicazione(self):
        with tempfile.TemporaryDirectory() as d:
            _sessione(Path(d), "S-1", [PR])
            voci = [
                {"nome": "a", "stato": "in coda", "dettaglio": ""},
                {"nome": "b", "stato": "finito", "dettaglio": "✅ approvato (sessione 'S-1')"},
                {"nome": "c", "stato": "finito", "dettaglio": "❌ non approvato (sessione 'S-1')"},
                {"nome": "d", "stato": "finito", "dettaglio": "✅ approvato (sessione 'S-2')"},
            ]
            chiamate = []

            def stato_pr(sessione, indirizzo):
                chiamate.append((sessione, indirizzo))
                return {"stato": "in_attesa"}

            fuori = fp.con_pubblicazione(voci, d, stato_pr)
            self.assertEqual(chiamate, [("S-1", PR)])
            self.assertEqual(fuori[1]["pubblicazione"], "in_attesa")
            self.assertEqual(fuori[1]["pr"], PR)
            for posto in (0, 2, 3):
                self.assertNotIn("pubblicazione", fuori[posto])
            self.assertNotIn("pubblicazione", voci[1])


if __name__ == "__main__":
    unittest.main()
