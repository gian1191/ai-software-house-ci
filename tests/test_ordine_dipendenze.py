import tempfile
import unittest
from pathlib import Path

from tools import ordine_dipendenze


class TestOrdineDipendenze(unittest.TestCase):
    def test_trova_i_percorsi_dati_per_presenti(self):
        testo = "Usa tools/a.py e tools/b.py (già in main). Crea tools/c.py."
        self.assertEqual(ordine_dipendenze.percorsi_dati_per_presenti(testo), ["tools/a.py", "tools/b.py"])

    def test_senza_frase_nessun_percorso(self):
        self.assertEqual(ordine_dipendenze.percorsi_dati_per_presenti("Crea tools/c.py."), [])

    def test_file_nuovi_non_contano(self):
        testo = "Usa tools/a.py (già in main). FILE NUOVO: tools/c.py già in main finto"
        self.assertEqual(ordine_dipendenze.percorsi_dati_per_presenti(testo), ["tools/a.py"])

    def test_file_mancanti(self):
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            (radice / "tools").mkdir()
            (radice / "tools" / "a.py").write_text("x = 1\n")
            testo = "Usa tools/a.py e tools/b.py, già in main."
            self.assertEqual(ordine_dipendenze.file_mancanti(testo, radice), ["tools/b.py"])

    def test_tutto_presente(self):
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            (radice / "tools").mkdir()
            (radice / "tools" / "a.py").write_text("x = 1\n")
            self.assertEqual(ordine_dipendenze.file_mancanti("tools/a.py già in main", radice), [])


class AggancioOrchestrator(unittest.TestCase):
    SRC = (Path(__file__).resolve().parent.parent / "orchestrator.py").read_text(encoding="utf-8")

    def test_ordine_senza_dipendenze_non_parte(self):
        self.assertIn("ordine_dipendenze.file_mancanti(task,", self.SRC)

    def test_modifiche_senza_effetto_chiedono_il_file_intero(self):
        self.assertIn("non cambiano nessun file: chiedo il file intero", self.SRC)

class TestOrdineGiaFatto(unittest.TestCase):
    ORDINE = "Crea due file.\nFILE NUOVO: tools/x.py\n```python\nx = 1\n```\nFILE NUOVO: tests/test_x.py\n"

    def test_file_nuovi(self):
        self.assertEqual(ordine_dipendenze.file_nuovi(self.ORDINE + "FILE NUOVO: tools/x.py"), ["tools/x.py", "tests/test_x.py"])

    def test_gia_fatto_se_esistono_tutti(self):
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            for p in ("tools/x.py", "tests/test_x.py"):
                (radice / p).parent.mkdir(parents=True, exist_ok=True)
                (radice / p).write_text("x = 1\n")
            self.assertTrue(ordine_dipendenze.gia_fatto(self.ORDINE, radice))

    def test_non_fatto_se_ne_manca_uno(self):
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            (radice / "tools").mkdir()
            (radice / "tools" / "x.py").write_text("x = 1\n")
            self.assertFalse(ordine_dipendenze.gia_fatto(self.ORDINE, radice))

    def test_senza_file_nuovi_non_e_gia_fatto(self):
        self.assertFalse(ordine_dipendenze.gia_fatto("Modifica tools/a.py.", Path(".")))



if __name__ == "__main__":
    unittest.main()
