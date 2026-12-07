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


class TestFileNuoviScrittiInAltriModi(unittest.TestCase):
    # Frasi come le scrivono gli ordini ux (ux/3 e ux/5): il testo intero degli ordini non è nel repo.
    UX5 = (
        "PARTE TECNICA: file NUOVI templates/office/app_nav.js e templates/office/app_nav.css; "
        "poi nuovo file tests/js/app_nav.test.js"
    )

    def test_ux5_dice_i_due_file(self):
        nuovi = ordine_dipendenze.file_nuovi(self.UX5)
        self.assertEqual(nuovi[:2], ["templates/office/app_nav.js", "templates/office/app_nav.css"])
        self.assertIn("tests/js/app_nav.test.js", nuovi)

    def test_file_nuovo_minuscolo_con_spazio(self):
        self.assertEqual(ordine_dipendenze.file_nuovi("Crea file NUOVO tools/a.py."), ["tools/a.py"])

    def test_elenco_con_virgole_e_apici(self):
        self.assertEqual(
            ordine_dipendenze.file_nuovi("file NUOVI `a/x.css`, `a/y.svg` e `a/z.js`"),
            ["a/x.css", "a/y.svg", "a/z.js"],
        )

    def test_css_e_svg_contano_come_percorsi_gia_in_main(self):
        testo = "Usa templates/office/app.css e img/x.svg (già in main)."
        self.assertEqual(ordine_dipendenze.percorsi_dati_per_presenti(testo), ["templates/office/app.css", "img/x.svg"])

    def test_un_ordine_con_file_nuovi_in_altro_modo_e_gia_fatto(self):
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            for p in ("templates/office/app_nav.js", "templates/office/app_nav.css", "tests/js/app_nav.test.js"):
                (radice / p).parent.mkdir(parents=True, exist_ok=True)
                (radice / p).write_text("x\n")
            self.assertTrue(ordine_dipendenze.gia_fatto(self.UX5, radice))

    def test_nuovo_file_minuscolo_non_taglia_la_frase(self):
        testo = "Il nuovo file tools/x.py usa tools/y.py (già in main)."
        self.assertIn("tools/y.py", ordine_dipendenze.percorsi_dati_per_presenti(testo))


if __name__ == "__main__":
    unittest.main()
