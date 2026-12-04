import tempfile
import unittest
from pathlib import Path

from tools import fila_casa


class TestFilaCasaInterrotto(unittest.TestCase):
    def test_solo_l_ultimo_avviato_e_in_corso(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp) / fila_casa.CARTELLA
            cartella.mkdir()
            (cartella / "fila.txt").write_text("a.txt\nb.txt\nc.txt\n", encoding="utf-8")
            (cartella / "fila-stato.txt").write_text(
                "a: avviato 2026-11-02 10:00\nb: avviato 2026-11-02 11:00\n", encoding="utf-8")
            stati = [r["stato"] for r in fila_casa.situazione(Path(tmp), viva=True)]
        self.assertEqual(stati, ["interrotto", "in corso", "in coda"])

    def test_senza_sessione_viva_l_ultimo_avviato_e_in_attesa(self):
        with tempfile.TemporaryDirectory() as tmp:
            cartella = Path(tmp) / fila_casa.CARTELLA
            cartella.mkdir()
            (cartella / "fila.txt").write_text("a.txt\nb.txt\n", encoding="utf-8")
            (cartella / "fila-stato.txt").write_text("a: avviato 2026-11-02 10:00\n", encoding="utf-8")
            stati = [r["stato"] for r in fila_casa.situazione(Path(tmp), viva=False)]
        self.assertEqual(stati, ["in attesa", "in coda"])


if __name__ == "__main__":
    unittest.main()
