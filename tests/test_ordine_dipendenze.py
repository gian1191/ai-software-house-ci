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


def _testi_delle_prove(*nomi: str) -> list[str]:
    """Tutti i testi scritti nelle prove indicate (S13): servono per confrontare la ricerca nuova con quella vecchia."""
    import ast
    from pathlib import Path as _P
    testi: set[str] = set()
    for nome in nomi:
        albero = ast.parse((_P(__file__).parent / nome).read_text(encoding="utf-8"))
        testi |= {n.value for n in ast.walk(albero) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    return sorted(testi)


_TESTI_FATTI_APPOSTA = ["a/" * 25000, "a." * 25000, "-" * 50000]


class TestFileNuoviSenzaRitorni(unittest.TestCase):
    """S13: «file_nuovi» trova gli stessi file di prima, ma non rallenta sui testi fatti apposta."""

    _P = r"[\w./-]+\.\w+"
    VECCHIA = __import__("re").compile(
        rf"(?:FILE NUOVO(?::\s*`?|\s*`|\s+)|nuovo file\s+`?)(?P<uno>{_P})"
        rf"|FILE NUOVI:?\s+(?P<elenco>(?:`?{_P}`?(?:\s*,\s*|\s+e\s+)?)+)",
        __import__("re").IGNORECASE)
    CASI = ["FILE NUOVI x.py e poi e z.py", "file nuovo file x.py", "FILE NUOVO:x.py", "FILE NUOVO: `a/b.c.d-e`.",
            "FILE NUOVI `a.py``b.py`, c/d.js E e.css", "FILE NUOVO .py", "FILE NUOVO ..a", "nuovo file `x`", "FILE NUOVO `t/x.py`",
            "FILE NUOVI: a.py,b.py ,  c.py e", "FILE NUOVI a.py-x b.py", "FILE NUOVO tools/x.py. FILE NUOVO tools/x.py e tests/t.py",
            "FILE NUOVO tools/a.py\nFILE NUOVI tests/a.py, tests/b.py", "FILE NUOVO x.è"]

    def _vecchia(self, testo):
        trovati = []
        for trovato in self.VECCHIA.finditer(testo):
            percorsi = [trovato.group("uno")] if trovato.group("uno") else __import__("re").findall(self._P, trovato.group("elenco"))
            trovati += [p for p in percorsi if p not in trovati]
        return trovati

    def test_stessi_risultati_della_ricerca_vecchia(self):
        testi = _testi_delle_prove("test_ordine_dipendenze.py", "test_regola_ordini_non_partiti.py",
                                   "test_archivio_ordini_destino.py", "test_solo_file_nuovi.py", "test_controllo_ordine.py")
        for testo in testi + self.CASI:
            self.assertEqual(ordine_dipendenze.file_nuovi(testo), self._vecchia(testo), testo[:80])

    def test_testi_fatti_apposta_in_meno_di_un_secondo(self):
        import time
        for corpo in _TESTI_FATTI_APPOSTA:
            for testo in (corpo, "FILE NUOVO " + corpo, "FILE NUOVI " + corpo, "FILE NUOVI a.py e " + corpo):
                atteso = self._vecchia(testo)
                inizio = time.perf_counter()
                trovati = ordine_dipendenze.file_nuovi(testo)
                self.assertLess(time.perf_counter() - inizio, 1.0, testo[:20])
                self.assertEqual(trovati, atteso)


class FinePercorsoTest(unittest.TestCase):
    def test_se_dopo_l_ultimo_punto_non_ci_sono_lettere_torna_al_punto_prima(self):
        self.assertEqual(ordine_dipendenze._fine_percorso("a.py.-x", 0), len("a.py"))


if __name__ == "__main__":
    unittest.main()
