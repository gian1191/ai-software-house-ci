import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from tools import notifica_cliccabile as nc
from tools import notifica_esito, notifica_mac, telegram_testi

ARGV = ["osascript", "-e", "on run argv", "-e", 'display notification (item 1 of argv) with title "Ordine in attesa"',
        "-e", "end run", "riga: manca x"]
DIRETTO = ["osascript", "-e", 'display notification "ciao" with title "Casa: sessioni"']


class NotificaCliccabileTest(unittest.TestCase):
    def test_voce_nelle_forme_della_casa(self):
        self.assertEqual(nc.voce(ARGV), ("Ordine in attesa", "riga: manca x"))
        self.assertEqual(nc.voce(DIRETTO), ("Casa: sessioni", "ciao"))
        self.assertEqual(nc.voce(["osascript", "-e", 'display notification "solo"']), ("Casa", "solo"))
        self.assertIsNone(nc.voce(["osascript", "-e", "tell app x"]))
        self.assertIsNone(nc.voce(["ls"]))

    def test_un_testo_con_dentro_with_title_non_si_taglia(self):
        """G51b: valeva per tutti gli avvisi della casa, non solo per il campanello."""
        testo = 'main: «lavoro" with title "Riuscito» with title x sound name y\nTu: guarda'
        titolo = "Serve te: a with title b sound name c"
        frase, nome = json.dumps(testo, ensure_ascii=False), json.dumps(titolo, ensure_ascii=False)
        for comando in (["osascript", "-e", f"display notification {frase} with title {nome}"],
                        ["osascript", "-e", f'display notification {frase} with title {nome} sound name "Glass"'],
                        ["osascript", "-e", "on run argv", "-e", f"display notification (item 1 of argv) with title {nome}",
                         "-e", "end run", testo],
                        ["osascript", "-e", "display notification (item 1 of argv) with title (item 2 of argv)", testo, titolo]):
            with self.subTest(comando=comando):
                self.assertEqual(nc.voce(comando), (titolo, testo))

    def test_avvisi_veri_della_casa_con_dentro_with_title(self):
        for titolo, testo in (("Casa: promozione", "Promozione riuscita. Entra: menu with title nuovo"),
                              ("Casa: Sonar blocca la promozione", 'riga 3 with title "x"')):
            with self.subTest(titolo=titolo):
                comandi = []
                notifica_esito.manda(titolo, testo, esegui=lambda comando, **_o: comandi.append(comando))
                self.assertEqual(nc.voce(comandi[0]), telegram_testi.semplifica(titolo, testo))

    def test_forme_senza_titolo_o_scritte_male(self):
        for script, atteso in (('display notification "a" sound name "Glass"', ("Casa", "a")),
                               ('display notification "a" subtitle "s" with title "T"', ("T", "a")),
                               ('display notification "a\nb" with title "T"\nend run', ("T", "a\nb")),
                               ('display notification "a"\nend run', ("Casa", "a")),
                               ('display notification "dice "ciao" with title x" with title "T"', ("T", 'dice "ciao" with title x')),
                               ('display notification "mai chiusa with title "T"', ("T", "mai chiusa")),
                               ('display notification "mai chiusa with title T', ("T", "mai chiusa")),
                               ("display notification (item 1) with title T sound name x", ("T", "(item 1)")),
                               ("display notification 7 with title 123", ("123", "7")),  # numeri senza virgolette
                               ('display notification \t"a" with title \t"T"', ("T", "a")),
                               ('display notification "a" with title ""', ("Casa", "a"))):
            with self.subTest(script=script):
                self.assertEqual(nc.voce(["osascript", "-e", script]), atteso)

    def test_anteprima_lunga_tiene_l_ultima_riga(self):
        def anteprima(testo):
            return nc.comando_notifier("tn", "T", testo, Path("/x"))[4]
        ultima = "Tu: guarda se è voluto"
        lunga = anteprima("x" * 500 + "\n" + ultima)
        self.assertEqual(len(lunga), 200)
        self.assertTrue(lunga.endswith("x…\n" + ultima), lunga)
        self.assertEqual(anteprima("corto\n" + ultima), "corto\n" + ultima)
        self.assertEqual(anteprima("x" * 500), "x" * 200)
        self.assertEqual(anteprima("x" * 500 + "\nTu: " + "y" * 300), "x" * 200)
        self.assertEqual(anteprima(""), "T")

    def test_file_comando_e_pulizia(self):
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d)
            adesso = datetime.now()  # data vera: i file hanno l'ora di oggi e una data fissa scade
            vecchio = cartella / "vecchio.txt"
            vecchio.write_text("x")
            nuovo = nc.sostituisci(DIRETTO, cartella, adesso, notifier="/x/tn")
            self.assertFalse(vecchio.exists() and adesso.timestamp() > vecchio.stat().st_mtime + 8 * 86400)
            self.assertEqual(nuovo[:5], ["/x/tn", "-title", "Casa: sessioni", "-message", "ciao"])
            file = Path(nuovo[-1].split('"Visual Studio Code" ')[1].strip("'"))
            self.assertIn("ciao", file.read_text())
            altro = nc.scrivi("Casa: sessioni", "due", cartella, adesso)
            self.assertNotEqual(file, altro)
            self.assertEqual(nc.pulisci(cartella, adesso.timestamp() + 8 * 86400), 3)

    def test_senza_notifier_resta_il_vecchio(self):
        with mock.patch("shutil.which", return_value=None), mock.patch.object(nc, "PERCORSI_FISSI", ()):
            self.assertIsNone(nc.sostituisci(DIRETTO))
        self.assertEqual(nc.principale(["ls"]), nc.NON_DISPONIBILE)

    def test_riga_di_comando(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(nc, "CARTELLA", Path(d)), \
                mock.patch("shutil.which", return_value="/x/tn"):
            corri = mock.Mock()
            self.assertEqual(nc.principale(DIRETTO, corri), 0)
            self.assertEqual(corri.call_args[0][0][0], "/x/tn")
            corri.side_effect = OSError
            self.assertEqual(nc.principale(DIRETTO, corri), nc.NON_DISPONIBILE)

    def test_manda_usa_il_cliccabile_e_ricade_sul_vecchio(self):
        corri = mock.Mock()
        with mock.patch.object(notifica_mac, "sotto_prova", return_value=False), \
                mock.patch.object(notifica_mac, "_VERI", (corri,)), \
                mock.patch.object(notifica_mac, "verso_telegram") as tg, \
                mock.patch.object(nc, "sostituisci", return_value=["tn"]):
            notifica_mac.manda(DIRETTO, corri)
            corri.assert_called_once_with(["tn"])
            tg.assert_called_once_with(DIRETTO)
            corri.reset_mock(side_effect=True)
            corri.side_effect = [OSError, None]
            notifica_mac.manda(DIRETTO, corri)
            self.assertEqual(corri.call_args_list[1].args[0], DIRETTO)

    def test_telegram_in_ogni_forma(self):
        corri = mock.Mock()
        with tempfile.TemporaryDirectory() as d, mock.patch.object(nc, "TELEGRAM", Path(d) / "tg.py"):
            self.assertEqual(nc.principale(["--telegram", *ARGV], corri), nc.NON_DISPONIBILE)
            (Path(d) / "tg.py").write_text("")
            self.assertEqual(nc.principale(["--telegram", *ARGV], corri), 0)
            self.assertEqual(corri.call_args[0][0][1:], ["invia", "Ordine in attesa", "riga: manca x"])
            self.assertEqual(nc.principale(["--telegram", "osascript", "-e", "tell app x"], corri), nc.NON_DISPONIBILE)
            corri.return_value = subprocess.CompletedProcess([], 1)
            self.assertFalse(nc.inoltra_telegram(DIRETTO, corri))
            corri.side_effect = OSError
            self.assertFalse(nc.inoltra_telegram(DIRETTO, corri))

    def test_testo_senza_virgolette_e_errori_di_disco(self):
        self.assertEqual(nc.voce(["osascript", "-e", "display notification ciao with title T"]), ("T", "ciao"))
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d)
            (cartella / "a.txt").write_text("x")
            with mock.patch.object(Path, "unlink", side_effect=OSError):
                self.assertEqual(nc.pulisci(cartella, datetime(2030, 1, 1).timestamp()), 0)
            with mock.patch.object(nc, "scrivi", side_effect=OSError):
                self.assertIsNone(nc.sostituisci(DIRETTO, cartella, notifier="/x/tn"))

    def test_da_riga_di_comando(self):
        with mock.patch.object(sys, "argv", ["notifica_cliccabile.py", "ls"]), \
                mock.patch("shutil.which", return_value=None), self.assertRaises(SystemExit) as uscita:
            runpy.run_module("tools.notifica_cliccabile", run_name="__main__")
        self.assertEqual(uscita.exception.code, nc.NON_DISPONIBILE)

    def test_gli_script_shell_del_repo_non_chiamano_osascript_da_soli(self):
        tools = Path(__file__).resolve().parent.parent / "tools"
        da_soli = [f"{p.name}: {riga.strip()}" for p in tools.rglob("*.sh")
                   for riga in p.read_text(encoding="utf-8").splitlines()
                   if "osascript" in riga and not riga.lstrip().startswith("#") and "shim/osascript" not in riga]
        self.assertEqual(da_soli, [], "avvisa passando da ~/.house-notify/shim/osascript (terminal-notifier + Telegram)")


if __name__ == "__main__":
    unittest.main()
