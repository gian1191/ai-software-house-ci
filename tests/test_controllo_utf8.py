import tempfile
import unittest
from pathlib import Path

from tools import controllo_utf8


class ControlloUtf8Test(unittest.TestCase):
    def test_file_validi_non_sono_segnalati(self):
        with tempfile.TemporaryDirectory() as cartella:
            (Path(cartella) / "ok.py").write_text("print('è così')\n", encoding="utf-8")
            self.assertEqual(controllo_utf8.problemi(Path(cartella)), [])

    def test_byte_non_utf8_e_segnalato(self):
        with tempfile.TemporaryDirectory() as cartella:
            (Path(cartella) / "rotto.txt").write_bytes("perché".encode("latin-1"))
            esito = controllo_utf8.problemi(Path(cartella))
        self.assertEqual([p for p, _ in esito], ["rotto.txt"])
        self.assertIn("non UTF-8", esito[0][1])

    def test_bom_e_segnalato(self):
        with tempfile.TemporaryDirectory() as cartella:
            (Path(cartella) / "bom.json").write_bytes(b"\xef\xbb\xbf{}")
            esito = controllo_utf8.problemi(Path(cartella))
        self.assertEqual(esito, [("bom.json", "BOM all'inizio")])

    def test_cartelle_e_estensioni_saltate(self):
        with tempfile.TemporaryDirectory() as cartella:
            (Path(cartella) / "runs").mkdir()
            (Path(cartella) / "runs" / "vecchio.txt").write_bytes(b"\xff\xfe")
            (Path(cartella) / "immagine.png").write_bytes(b"\xff\xfe")
            self.assertEqual(controllo_utf8.problemi(Path(cartella)), [])


if __name__ == "__main__":
    unittest.main()
