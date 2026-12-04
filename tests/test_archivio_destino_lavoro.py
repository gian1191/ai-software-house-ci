"""Testo, modifiche e destino salvato di un lavoro archiviato."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools import archivio_destino_lavoro as lavoro

S = "Casa-20261201-094622"


class LavoroTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = Path(tmp.name).resolve()
        self.runs = self.cwd / "runs"
        (self.runs / "cotti-ordini").mkdir(parents=True)

    def test_segna_e_rilegge(self):
        lavoro.segna(self.runs, S, destino="scartato")
        lavoro.segna(self.runs, S, chiuso=True)
        self.assertEqual(lavoro.leggi_destini(self.runs)[S], {"destino": "scartato", "chiuso": True})

    def test_testo_dal_cestino(self):
        self.assertEqual(lavoro.testo_lavoro(self.runs, S, ""), "")
        sessione = self.runs / "cestino-sessioni" / "20261204" / S
        sessione.mkdir(parents=True)
        (sessione / "events.jsonl").write_text('{"task": "dal registro"}\n', encoding="utf-8")
        self.assertEqual(lavoro.testo_lavoro(self.runs, S, ""), "dal registro")

    def test_testo_da_ordine_archiviato(self):
        archivio = self.runs / "cotti-ordini" / "archivio-ordini-x"
        archivio.mkdir()
        (archivio / "ordine-a.txt").write_text("fai", encoding="utf-8")
        self.assertEqual(lavoro.testo_lavoro(self.runs, S, "ordine-a"), "fai")

    def test_gia_dentro(self):
        patch = self.cwd / "p.patch"
        esiti = iter([0, 0, 0, 1])
        finto = lambda cmd, **_kw: subprocess.CompletedProcess(cmd, next(esiti), "", "")
        self.assertFalse(lavoro.gia_dentro(self.cwd, patch, finto))
        patch.write_text("x", encoding="utf-8")
        self.assertTrue(lavoro.gia_dentro(self.cwd, patch, finto))
        self.assertFalse(lavoro.gia_dentro(self.cwd, patch, finto))


if __name__ == "__main__":
    unittest.main()
