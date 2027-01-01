"""S38: la prova di notte su main è divisa in pezzi, finisce, e lascia passare chi pubblica."""
import datetime
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import load_guard, main_rosso, suite_a_pezzi as sap

RADICE = Path(__file__).resolve().parent.parent
PROVA_VERDE = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n"
PROVA_ROSSA = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.fail('no')\n"


def git(cartella, *args):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    return subprocess.run(["git", "-c", "user.name=p", "-c", "user.email=p@example.invalid", *args],
                          cwd=cartella, env=env, check=True, capture_output=True, text=True).stdout.strip()


class Progetto(unittest.TestCase):
    """Un progetto finto, con main su un origin finto."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.origine = self.tmp / "origine"
        self.origine.mkdir()
        git(self.origine, "init", "-q", "-b", "main")
        self.scrivi({"tests/test_uno.py": PROVA_VERDE, "tests/test_due.py": PROVA_VERDE,
                     "tests/test_tre.py": PROVA_VERDE, "tools/__init__.py": ""})
        self.casa = self.tmp / "casa"
        git(self.tmp, "clone", "-q", str(self.origine), str(self.casa))
        self.sha = git(self.casa, "rev-parse", "origin/main")
        self.avvisi = []

    def scrivi(self, file):
        for nome, testo in file.items():
            percorso = self.origine / nome
            percorso.parent.mkdir(parents=True, exist_ok=True)
            percorso.write_text(testo, encoding="utf-8")
        git(self.origine, "add", "-A")
        git(self.origine, "commit", "-q", "-m", "x")

    def notte(self, **altro):
        altro.setdefault("lancia", lambda argv, cartella: subprocess.run(
            argv[5:], cwd=cartella, capture_output=True, text=True, check=False))  # senza la coda
        altro.setdefault("dormi", lambda secondi: None)
        altro.setdefault("aspetta_notte", lambda casa: None)
        return sap.notte(self.casa, quanti=2, avvisa=self.avvisi.append, **altro)

    def esito(self):
        return (self.casa / "runs" / "suite-su-main.txt").read_text(encoding="utf-8")


class CasaFerma(Progetto):
    def interruttore(self, testo):
        (self.casa / "runs").mkdir(exist_ok=True)
        (self.casa / "runs" / "ferma-tutto.txt").write_text(testo, encoding="utf-8")

    def test_non_parte(self):
        self.interruttore("spento\n")
        self.assertEqual(self.notte(), 2)
        self.assertFalse((self.casa / "runs" / "suite-su-main.txt").exists())

    def test_fermata_fra_un_pezzo_e_l_altro(self):
        self.assertEqual(self.notte(dormi=lambda _: self.interruttore("spento\n")), 2)
        self.assertIn("suite non finita", self.esito())
        self.assertIn("hai premuto «Ferma tutto»", self.avvisi[0])
        self.assertIn("Finiti 1 pezzi su 2", (self.casa / "runs" / "suite-su-main.log").read_text(encoding="utf-8"))


class PezziTest(unittest.TestCase):
    def test_la_somma_dei_pezzi_e_l_elenco_intero(self):
        with tempfile.TemporaryDirectory() as tmp:
            radice = Path(tmp)
            (radice / "tests" / "sotto").mkdir(parents=True)
            nomi = [f"tests/test_{i:03}.py" for i in range(60)] + ["tests/sotto/test_dentro.py"]
            for nome in [*nomi, "tests/aiuto.py"]:
                (radice / nome).write_text("", encoding="utf-8")
            tutti = sap.fogli(radice)
        self.assertEqual(tutti, sorted(nomi))
        self.assertEqual([f for pezzo in sap.pezzi(tutti) for f in pezzo], tutti)
        self.assertEqual([len(p) for p in sap.pezzi(tutti)], [25, 25, 11])
        self.assertTrue(load_guard.coda_accetta(["x", *tutti]))


class NotteTest(Progetto):
    def test_tutto_verde(self):
        self.assertEqual(self.notte(), 0)
        self.assertIn(f"main {self.sha[:8]}: suite VERDE", self.esito())
        self.assertFalse(main_rosso.main_rosso(self.casa / "runs" / "suite-su-main.txt", self.sha))
        self.assertEqual(self.avvisi, [])
        self.assertEqual(len(git(self.casa, "worktree", "list").splitlines()), 1)

    def test_un_pezzo_rosso_e_gli_altri_si_provano_lo_stesso(self):
        self.scrivi({"tests/test_due.py": PROVA_ROSSA})
        self.assertEqual(self.notte(), 1)
        sha = git(self.casa, "rev-parse", "origin/main")
        self.assertTrue(main_rosso.main_rosso(self.casa / "runs" / "suite-su-main.txt", sha))
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("2 pezzi su 2", (self.casa / "runs" / "suite-su-main.log").read_text(encoding="utf-8"))

    def test_un_pezzo_mancante_non_da_mai_verde(self):
        for caso in (lambda a, c: subprocess.CompletedProcess(a, 124, "", ""),
                     lambda a, c: subprocess.CompletedProcess(a, 0, "", ""),
                     lambda a, c: subprocess.CompletedProcess(a, 0, "PEZZO-FINITO fogli=1 prove=1 verde\n", "")):
            with self.subTest(caso=caso):
                self.assertEqual(self.notte(lancia=caso), 2)
                self.assertNotIn("VERDE", self.esito())
                self.assertIn("suite non finita", self.esito())

    def test_non_finita_non_cancella_un_rosso_di_prima(self):
        (self.casa / "runs").mkdir()
        esito = self.casa / "runs" / "suite-su-main.txt"
        esito.write_text(f"2026-12-30 23:00:00 main {self.sha[:8]}: suite ROSSO (log: x)\n", encoding="utf-8")
        self.notte(lancia=lambda a, c: subprocess.CompletedProcess(a, 124, "", ""))
        self.assertTrue(main_rosso.main_rosso(esito, self.sha))

    def test_un_processo_che_muore_a_meta_non_e_finito(self):
        self.scrivi({"tests/test_due.py": "import os\nos._exit(0)\n"})
        self.assertEqual(self.notte(), 2)
        self.assertNotIn("VERDE", self.esito())

    def test_dentro_un_pezzo_il_riparo_degli_avvisi_sa_di_essere_sotto_prova(self):
        foglio = (RADICE / "tools" / "notifica_mac.py").as_posix()
        self.scrivi({"tests/test_uno.py": (
            "import importlib.util, sys, unittest\n"
            f"sys.path.append({str(RADICE)!r})\n"
            f"s = importlib.util.spec_from_file_location('avvisi_veri', {foglio!r})\n"
            "m = importlib.util.module_from_spec(s)\n"
            "with __import__('unittest.mock').mock.patch.dict(sys.modules):\n"
            "    s.loader.exec_module(m)\n"
            "class T(unittest.TestCase):\n"
            "    def test_a(self):\n"
            "        self.assertTrue(m.sotto_prova())\n")})
        self.assertEqual(self.notte(), 0, (self.casa / "runs" / "suite-su-main.log").read_text(encoding="utf-8"))

    def test_un_foglio_tolto_o_svuotato_a_meta_notte_non_da_mai_verde(self):
        for caso, rovina in (("tolto", lambda f: f.unlink()), ("svuotato", lambda f: f.write_text("", "utf-8"))):
            with self.subTest(caso=caso):
                fatti = []

                def lancia(argv, cartella, rovina=rovina, fatti=fatti):
                    fatto = subprocess.run(argv[5:], cwd=cartella, capture_output=True, text=True, check=False)
                    if not fatti:
                        rovina(cartella / "tests" / "test_uno.py")  # sta nel secondo pezzo
                    fatti.append(fatto)
                    return fatto

                self.assertEqual(self.notte(lancia=lancia), 2)
                self.assertNotIn("VERDE", self.esito())

    def test_main_cambia_a_meta_notte_si_finisce_sul_salvataggio_di_partenza(self):
        def lancia(argv, cartella):
            if not hasattr(self, "cambiato"):
                self.cambiato = True
                self.scrivi({"tests/test_tre.py": PROVA_ROSSA})
                git(self.casa, "fetch", "-q", "origin")
            return subprocess.run(argv[5:], cwd=cartella, capture_output=True, text=True, check=False)

        self.assertEqual(self.notte(lancia=lancia), 0)
        self.assertIn(f"main {self.sha[:8]}: suite VERDE", self.esito())

    def test_ogni_pezzo_passa_dalla_coda_col_posto_suite(self):
        chiesti = []

        def lancia(argv, cartella):
            chiesti.append(argv)
            return subprocess.CompletedProcess(argv, 124, "", "")

        self.notte(lancia=lancia)
        self.assertEqual(len(chiesti), 2)
        for argv in chiesti:
            self.assertEqual(argv[:4], ["-m", "tools.load_guard", "run", "suite"])

    def test_una_pubblicazione_in_attesa_aspetta_al_massimo_un_pezzo(self):
        ordine = []
        coda = self.tmp / "coda"

        def pubblica():
            posto = load_guard.acquire("suite", lower=False)
            ordine.append("pubblicazione")
            posto.release()

        chi = threading.Thread(target=pubblica)

        def lancia(argv, cartella):
            with load_guard.slot("suite", lower=False):
                ordine.append("pezzo")
                if len(ordine) == 1:
                    chi.start()
                    time.sleep(0.2)  # la pubblicazione è in fila
            return subprocess.CompletedProcess(argv, 124, "", "")

        with mock.patch.dict(os.environ, {"LOAD_GUARD_DIR": str(coda), "LOAD_GUARD_OFF": ""}), \
                mock.patch.object(load_guard, "CHECK_EVERY", 0.05), \
                mock.patch.object(load_guard, "busy_reason", return_value=None):
            self.notte(lancia=lancia, dormi=time.sleep)
            chi.join(10)
        self.assertEqual(ordine, ["pezzo", "pubblicazione", "pezzo"])

    def test_una_sola_notte_alla_volta(self):
        def lancia(argv, cartella):
            self.assertEqual(self.notte(), 2)
            return subprocess.CompletedProcess(argv, 124, "", "")

        self.notte(lancia=lancia)

    def test_senza_main_non_scrive_verde(self):
        git(self.casa, "remote", "remove", "origin")
        self.assertEqual(self.notte(), 2)
        self.assertFalse((self.casa / "runs" / "suite-su-main.txt").exists())


class ProveSulleProveTest(unittest.TestCase):
    """Fra le 02:15 e la fine delle prove sulle prove non partono pezzi nuovi."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.casa = Path(tmp.name)
        self.rapporto = self.casa / "runs" / "mutazioni-critici.json"
        self.rapporto.parent.mkdir()

    def aspetta(self, ora, rapporto_alle=None):
        adesso = [datetime.datetime(2026, 12, 31, *ora)]
        if rapporto_alle is not None:
            self.rapporto.write_text("{}", encoding="utf-8")
            quando = rapporto_alle.timestamp()
            os.utime(self.rapporto, (quando, quando))

        def dormi(secondi):
            adesso[0] += datetime.timedelta(seconds=secondi)

        sap.aspetta_le_prove_sulle_prove(self.casa, adesso=lambda: adesso[0], dormi=dormi)
        return adesso[0]

    def test_aspetta_che_il_rapporto_di_stanotte_sia_scritto_o_le_cinque(self):
        ieri = datetime.datetime(2026, 12, 30, 2, 50)
        self.assertEqual((self.aspetta((2, 20), ieri).hour), 5)

    def test_parte_subito_fuori_orario_o_a_rapporto_fatto_o_se_non_installate(self):
        ieri = datetime.datetime(2026, 12, 30, 2, 50)
        fatto = datetime.datetime(2026, 12, 31, 2, 55)
        for ora, rapporto in (((23, 0), ieri), ((3, 0), fatto), ((6, 0), ieri)):
            with self.subTest(ora=ora):
                self.assertEqual(self.aspetta(ora, rapporto), datetime.datetime(2026, 12, 31, *ora))
        self.rapporto.unlink()
        self.assertEqual(self.aspetta((2, 20)), datetime.datetime(2026, 12, 31, 2, 20))


class ComandoTest(unittest.TestCase):
    def test_il_pezzo_carica_i_fogli_e_dice_che_e_finito(self):
        import contextlib
        import io
        for numero, (testo, codice, colore) in enumerate(((PROVA_VERDE, 0, "verde"), (PROVA_ROSSA, 1, "rosso"))):
            with self.subTest(colore=colore), tempfile.TemporaryDirectory() as tmp:
                radice = Path(tmp).resolve()
                (radice / "tests" / f"sotto{numero}").mkdir(parents=True)
                (radice / "tests" / f"sotto{numero}" / "__init__.py").write_text("", encoding="utf-8")
                nomi = [f"tests/test_in_cima_{numero}.py", f"tests/sotto{numero}/test_dentro_{numero}.py"]
                for nome in nomi:
                    (radice / nome).write_text(testo, encoding="utf-8")
                prima, uscita = Path.cwd(), io.StringIO()
                os.chdir(radice)
                try:
                    with mock.patch.object(sys, "path", list(sys.path)), contextlib.redirect_stdout(uscita), \
                            mock.patch.object(sys, "warnoptions", ["d"] if colore == "rosso" else []), \
                            contextlib.redirect_stderr(io.StringIO()):
                        self.assertEqual(sap.main(["pezzo", *nomi]), codice)
                finally:
                    os.chdir(prima)
                self.assertIn(f"PEZZO-FINITO fogli=2 prove=2 {colore}", uscita.getvalue())

    def test_lanciato_come_programma(self):
        import runpy
        with mock.patch.object(sys, "argv", ["suite_a_pezzi", "--boh"]), mock.patch("builtins.print"), \
                self.assertRaises(SystemExit) as fine:
            runpy.run_path(str(RADICE / "tools" / "suite_a_pezzi.py"), run_name="__main__")
        self.assertEqual(fine.exception.code, 2)

    def test_il_lancio_vero_e_l_avviso(self):
        fatto = sap._lancia(["-c", "print('ciao')"], RADICE)
        self.assertEqual((fatto.returncode, fatto.stdout), (0, "ciao\n"))
        with mock.patch("tools.notifica_esito.manda") as manda:
            sap._avvisa("tre righe")
        manda.assert_called_once_with("Casa: prove di notte", "tre righe")

    def test_le_parole_del_comando(self):
        with mock.patch.object(sap, "notte", return_value=0) as notte, mock.patch.object(sap, "installa") as installa:
            self.assertEqual(sap.main([]), 0)
            self.assertEqual(sap.main(["--installa"]), 0)
            self.assertEqual(sap.main(["--boh"]), 2)
        notte.assert_called_once_with()
        installa.assert_called_once_with()


class InstallaTest(unittest.TestCase):
    def setUp(self):
        mac = mock.patch("tools.sistema.gestore_servizi", return_value="launchd")
        self.gestore = mac.start()
        self.addCleanup(mac.stop)

    def test_dove_non_c_e_il_mac_non_installa_niente(self):
        self.gestore.return_value = "systemd"
        with tempfile.TemporaryDirectory() as casa, mock.patch.object(sap.subprocess, "run") as run:
            with self.assertRaises(OSError):
                sap.installa(radice=RADICE, casa=Path(casa))
            self.assertEqual(list(Path(casa).iterdir()), [])
        run.assert_not_called()

    def test_il_lavoro_del_mac_lancia_il_programma_nuovo_alle_22_30(self):
        import plistlib
        with tempfile.TemporaryDirectory() as casa, mock.patch.object(sap.subprocess, "run") as run:
            percorso = sap.installa(radice=RADICE, casa=Path(casa))
            dati = plistlib.loads(percorso.read_bytes())
        self.assertEqual(dati["ProgramArguments"][1:], ["-m", "tools.suite_a_pezzi"])
        self.assertEqual(dati["StartCalendarInterval"], {"Hour": 22, "Minute": 30})
        self.assertIn("bootstrap", run.call_args_list[-1].args[0])

    def test_il_lavoro_di_prima_si_spegne_qualunque_nome_abbia(self):
        import plistlib
        with tempfile.TemporaryDirectory() as casa, mock.patch.object(sap.subprocess, "run") as run:
            agenti = Path(casa) / "Library" / "LaunchAgents"
            agenti.mkdir(parents=True)
            vecchio = agenti / "it.esempio.notte.plist"
            vecchio.write_bytes(plistlib.dumps({"Label": "it.esempio.notte", "ProgramArguments": [
                "bash", "/x/runs/cotti-ordini/suite-su-main.sh"]}))
            altro = agenti / "it.esempio.altro.plist"
            altro.write_bytes(plistlib.dumps({"Label": "it.esempio.altro", "ProgramArguments": ["true"]}))
            rotto = agenti / "rotto.plist"
            rotto.write_text("non è un plist", encoding="utf-8")
            sap.installa(radice=RADICE, casa=Path(casa))
            self.assertFalse(vecchio.exists())
            self.assertTrue(vecchio.with_suffix(".plist.spento").exists())
            self.assertTrue(altro.exists() and rotto.exists())
        self.assertTrue(any(c.args[0][-1].endswith("/it.esempio.notte") for c in run.call_args_list))


if __name__ == "__main__":
    unittest.main()
