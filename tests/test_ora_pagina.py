import os
import tempfile
import time
import unittest
from pathlib import Path

from tools import visual_office


class TestOraPagina(unittest.TestCase):
    def test_dice_l_ora_del_file_piu_recente(self):
        with tempfile.TemporaryDirectory() as cartella:
            vecchio, nuovo = Path(cartella) / "a.js", Path(cartella) / "b.css"
            vecchio.write_text("x")
            nuovo.write_text("y")
            os.utime(vecchio, (1_700_000_000, 1_700_000_000))
            os.utime(nuovo, (1_800_000_000, 1_800_000_000))
            atteso = time.strftime("%d/%m %H:%M", time.localtime(1_800_000_000))
            self.assertEqual(visual_office.ora_pagina(Path(cartella)), atteso)

    def test_cartella_vuota(self):
        with tempfile.TemporaryDirectory() as cartella:
            self.assertEqual(visual_office.ora_pagina(Path(cartella)), "")


if __name__ == "__main__":
    unittest.main()
