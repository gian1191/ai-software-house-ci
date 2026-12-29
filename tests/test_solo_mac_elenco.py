import contextlib
import io
import runpy
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import solo_mac_elenco


RADICE = Path(__file__).resolve().parent.parent


class TestSoloMacElenco(unittest.TestCase):
    def test_cartella_finta(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            (r / "tools").mkdir()
            (r / "tests").mkdir()
            (r / "tools" / "a.py").write_text("x = 1\nsubprocess.run(['osascript'])\n")
            (r / "tools" / "b.sh").write_text("launchctl list\n")
            (r / "tools" / "c.py").write_text("osascript  # solo-mac: ok\n")
            (r / "tools" / "d.py").write_text("print('ciao')\n")
            (r / "tests" / "test_x.py").write_text("osascript\n")
            self.assertEqual(solo_mac_elenco.trova(r), {"tools/a.py": [2], "tools/b.sh": [1]})

    def test_main_scrive_la_guida(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            (r / "a.sh").write_text("caffeinate -i\n")
            self.assertEqual(solo_mac_elenco.main(r), 0)
            guida = (r / "docs/guida/pezzi-solo-mac.md").read_text()
            self.assertIn("`a.sh`: righe 1", guida)

    def test_il_totale_vero_non_supera_il_tetto(self):
        totale = len(solo_mac_elenco.trova(RADICE))
        self.assertLessEqual(totale, solo_mac_elenco.tetto(RADICE), "Nuovi pezzi solo-Mac: usa tools/sistema.py o segna «# solo-mac: ok»")


def _progetto(tmp, salvato, **file):
    r = Path(tmp)
    (r / "tools").mkdir()
    for nome, righe in file.items():
        (r / "tools" / nome.replace("_", ".", 1)).write_text("launchctl\n" * righe)
    if salvato is not None:
        (r / solo_mac_elenco.FILE_TETTO).write_text(salvato)
    return r


class ConteggiCheScendono(unittest.TestCase):
    def test_un_file_gia_contato_con_una_riga_in_piu(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = _progetto(tmp, "1\ntools/a.py 2\n", a_py=3)
            problemi = solo_mac_elenco.problemi(r)
            self.assertEqual(len(problemi), 1)
            self.assertIn("tools/a.py", problemi[0])

    def test_un_file_nuovo_e_il_formato_vecchio_sono_rossi(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = _progetto(tmp, "9\n", a_py=1)
            self.assertIn("tools/a.py", solo_mac_elenco.problemi(r)[0])

    def test_meno_righe_va_bene(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = _progetto(tmp, "2\ntools/a.py 2\ntools/via.py 4\n", a_py=1)
            self.assertEqual(solo_mac_elenco.problemi(r), [])

    def test_js_e_plist_esempio_contano(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = _progetto(tmp, None, a_js=1, b_plist=1)
            (r / "tools" / "c.plist.esempio").write_text("launchctl\n")
            self.assertEqual(sorted(solo_mac_elenco.trova(r)), ["tools/a.js", "tools/c.plist.esempio"])

    def test_tetto_piu_alto_di_sviluppo(self):
        prima = "1\ntools/a.py 2\n"
        for salvato, atteso in (("2\ntools/a.py 2\n", "tetto"), ("1\ntools/a.py 3\n", "tools/a.py"),
                                ("1\ntools/b.py 1\n", "tools/b.py")):
            with self.subTest(salvato=salvato):
                self.assertIn(atteso, " ".join(solo_mac_elenco.peggiorati(salvato, prima)))
        self.assertEqual(solo_mac_elenco.peggiorati("1\ntools/a.py 1\n", prima), [])

    def test_sviluppo_nel_formato_vecchio_vale_per_i_vecchi_tipi_di_file(self):
        nuovo = "2\ntools/a.py 2\ntools/c.plist.esempio 1\n"
        self.assertEqual(solo_mac_elenco.peggiorati(nuovo, "1\n"), [])
        for salvato in ("3\ntools/a.py 2\ntools/c.plist.esempio 1\n", "2\ntools/a.py 2\ntools/b.sh 1\n"):
            with self.subTest(salvato=salvato):
                self.assertTrue(solo_mac_elenco.peggiorati(salvato, "1\n"))

    def test_il_comando_non_alza_mai_il_conto(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = _progetto(tmp, "1\ntools/a.py 1\n", a_py=2)
            with contextlib.redirect_stdout(io.StringIO()) as detto:
                self.assertEqual(solo_mac_elenco.main(r), 1)
            self.assertIn("tools/a.py", detto.getvalue())
            self.assertEqual((r / solo_mac_elenco.FILE_TETTO).read_text(), "1\ntools/a.py 1\n")

    def test_il_comando_scrive_i_conti_quando_scendono(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = _progetto(tmp, "2\ntools/a.py 3\ntools/via.py 1\n", a_py=2)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(solo_mac_elenco.main(r), 0)
            self.assertEqual((r / solo_mac_elenco.FILE_TETTO).read_text(), "1\ntools/a.py 2\n")

    def test_prima_riga_vuota_o_non_numero_non_da_conti(self):
        for testo in ("", "tanti\ntools/a.py 2\n"):
            with self.subTest(testo=testo):
                self.assertEqual(solo_mac_elenco.leggi_conti(testo), (0, {}))

    def test_riga_senza_numero_saltata(self):
        self.assertEqual(solo_mac_elenco.leggi_conti("1\ntools/a.py 2\ntools/b.py tanti\n"),
                         (1, {"tools/a.py": 2}))

    def test_file_del_tetto_che_manca(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = _progetto(tmp, None, a_py=1)
            self.assertIn("tools/a.py", solo_mac_elenco.problemi(r)[0])

    def test_git_che_non_risponde(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(solo_mac_elenco.tetto_di_sviluppo(Path(tmp)))
        with mock.patch.object(solo_mac_elenco, "lancia_git", side_effect=OSError):
            self.assertIsNone(solo_mac_elenco.tetto_di_sviluppo(RADICE))

    def test_i_conti_veri_non_crescono(self):
        self.assertEqual(solo_mac_elenco.problemi(RADICE), [])

    def test_i_conti_veri_non_superano_quelli_di_sviluppo(self):
        prima = solo_mac_elenco.tetto_di_sviluppo(RADICE)
        if prima is None:
            self.skipTest("origin/sviluppo non si legge: confronto con sviluppo saltato")
        salvato = (RADICE / solo_mac_elenco.FILE_TETTO).read_text()
        self.assertEqual(solo_mac_elenco.contro_sviluppo(RADICE, salvato, prima), [])


class ParoleNuove(unittest.TestCase):
    def test_trova_le_parole_nuove(self):
        righe = ('stat -f %m x', 'pbcopy', 'pbpaste', 'ls /Applications', 'sysctl -n hw', 'open -a Docker',
                 'x = ["open", "-g", "-a", nome]', 'Library/Application Support/x', 'h / "Application Support"',
                 'XCUITestOptions()')
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            (r / "a.py").write_text("\n".join(righe))
            self.assertEqual(solo_mac_elenco.trova(r)["a.py"], list(range(1, len(righe) + 1)))

    def test_la_guida_vera_nomina_i_pezzi_che_mancavano(self):
        trovati = solo_mac_elenco.trova(RADICE)
        for file in ("tools/avvio_servizi.py", "tools/claude_al_lavoro.py", "tools/qa_tools.py"):
            self.assertIn(file, trovati)
            self.assertIn(f"`{file}`", (RADICE / solo_mac_elenco.FILE_GUIDA).read_text())
        righe = (RADICE / "tools" / "unioni_automatiche.sh").read_text().splitlines()
        self.assertTrue(any("stat -f" in righe[n - 1] for n in trovati["tools/unioni_automatiche.sh"]))

    def _contro(self, parole_prima, di_prima, oggi, salvato=None):
        """Ramo finto: «sviluppo» ha parole_prima e il file tools/a.py con di_prima; qui c'è oggi."""
        finti = {"tools/solo_mac_elenco.py": f"PAROLE = {parole_prima!r}\n", "tools/a.py": di_prima}
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            (r / "tools").mkdir()
            (r / "tools" / "a.py").write_text(oggi)
            conto = len(solo_mac_elenco.trova(r).get("tools/a.py", []))
            with mock.patch.object(solo_mac_elenco, "_di_sviluppo", side_effect=lambda _, f: finti.get(f)):
                return solo_mac_elenco.contro_sviluppo(r, salvato or f"1\ntools/a.py {conto}\n", "0\n")

    def test_il_conto_sale_solo_per_righe_che_c_erano_gia(self):
        vecchie = tuple(p for p in solo_mac_elenco.PAROLE if p != "pbcopy")
        self.assertEqual(self._contro(vecchie, "pbcopy\n", "pbcopy\n"), [])
        self.assertIn("tools/a.py", self._contro(vecchie, "pbcopy\n", "pbcopy\npbcopy\n")[0])
        self.assertIn("tools/a.py", self._contro(vecchie, "x\n", "pbcopy\n")[0])
        self.assertIn("conto vero", self._contro(vecchie, "pbcopy\n", "pbcopy\n", "1\ntools/a.py 9\n")[0])

    def test_parola_tolta_e_parole_uguali(self):
        piu = solo_mac_elenco.PAROLE + ("inventata",)
        self.assertEqual(self._contro(piu, "", "pbcopy\n"), ["parola tolta dal cercatore: inventata"])
        # parole uguali: vale il confronto stretto di sempre fra i due file del tetto
        self.assertTrue(self._contro(solo_mac_elenco.PAROLE, "pbcopy\n", "pbcopy\n"))

    def test_parole_di_sviluppo_che_non_si_leggono(self):
        for testo in (None, "x = (", "PAROLE = tuple(x)\n", "y = 1\n"):
            with self.subTest(testo=testo), mock.patch.object(solo_mac_elenco, "_di_sviluppo", return_value=testo):
                self.assertIsNone(solo_mac_elenco.parole_di_sviluppo(RADICE))


class TettoEAvvio(unittest.TestCase):
    def test_tetto_che_manca_o_non_si_legge_vale_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            r = Path(tmp)
            self.assertEqual(solo_mac_elenco.tetto(r), 0)
            file = r / solo_mac_elenco.FILE_TETTO
            file.parent.mkdir(parents=True, exist_ok=True)
            for testo in ("", "tanti\n"):
                file.write_text(testo)
                self.assertEqual(solo_mac_elenco.tetto(r), 0)
            file.write_text("7\n")
            self.assertEqual(solo_mac_elenco.tetto(r), 7)

    def test_avvio_come_programma(self):
        # scrittura finta: l'avvio vero non deve cambiare la guida del progetto
        with mock.patch.dict(sys.modules), mock.patch.object(Path, "write_text", autospec=True) as scrive, \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            sys.modules.pop("tools.solo_mac_elenco", None)
            runpy.run_module("tools.solo_mac_elenco", run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)
        destinazione, testo = scrive.call_args.args
        self.assertEqual(destinazione, RADICE / solo_mac_elenco.FILE_GUIDA)
        self.assertTrue(testo.startswith("# Pezzi solo per Mac"))


if __name__ == "__main__":
    unittest.main()
