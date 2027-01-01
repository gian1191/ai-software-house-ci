"""Prove sulle prove di notte (tools/mutazioni_critici.py), su un finto repo con un modulo e le sue prove."""
import contextlib
import datetime
import json
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import mutazioni_critici as mc, recinto

GIORNO = datetime.date(2026, 12, 4)
CODICE = "def grande(a):\n    return a > 1\n\n\ndef pari(n):\n    return n % 2 == 0 and n != 7\n"
PROVA_FORTE = (
    "import unittest\nfrom tools import calcolo\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n"
    "        self.assertTrue(calcolo.grande(2))\n        self.assertFalse(calcolo.grande(1))\n"
    "        self.assertTrue(calcolo.pari(4))\n        self.assertFalse(calcolo.pari(3))\n"
    "        self.assertFalse(calcolo.pari(7))\n")
PROVA_DEBOLE = "import unittest\nfrom tools import calcolo\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertIsNotNone(calcolo.grande)\n"


def setUpModule():
    # K46: le prove della notte girano nel recinto; dove manca (Linux, fino a O05) lascia passare il comando
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


def finto_repo(radice: Path, prova: str | None = PROVA_FORTE, codice: str = CODICE) -> Path:
    (radice / "tools").mkdir(parents=True)
    (radice / "tests").mkdir()
    (radice / "tools" / "calcolo.py").write_text(codice, encoding="utf-8")
    if prova is not None:
        (radice / "tests" / "test_calcolo.py").write_text(prova, encoding="utf-8")
    (radice / "runs").mkdir()
    (radice / "runs" / "grosso.txt").write_text("non si copia", encoding="utf-8")
    return radice


class TestMutazioni(unittest.TestCase):
    def test_punti_solo_nel_codice(self):
        testo = 'x = a == b  # c == d\ny = "a == b"\nif __name__ == "__main__":\n    pass\nz = [i for i in r if i]\nfor k in r:\n    pass\nok = True\n'
        trovati = [(m.riga, m.prima) for m in mc.punti(testo, "m.py")]
        self.assertEqual(trovati, [(1, "=="), (5, "in"), (8, "True")])
        self.assertEqual(mc.punti("def (:\n  '''", "m.py"), [])

    def test_muta(self):
        m = mc.punti("a = b == c\n", "m.py")[0]
        self.assertEqual(mc.muta("a = b == c\n", m), "a = b != c\n")

    def test_campione_stabile_nel_giorno_e_limitato(self):
        a = mc.campione(CODICE, "m.py", GIORNO, 3)
        self.assertEqual(len(a), 3)
        self.assertEqual(a, mc.campione(CODICE, "m.py", GIORNO, 3))
        tutti = {m for g in range(1, 40) for m in mc.campione(CODICE, "m.py", datetime.date(2026, 1, 1) + datetime.timedelta(g), 3)}
        self.assertGreater(len(tutti), 3)

    def test_prove_del_e_copia(self):
        with tempfile.TemporaryDirectory() as d:
            radice = finto_repo(Path(d) / "r")
            self.assertEqual(mc.prove_del("tools/calcolo.py", radice), ["tests.test_calcolo"])
            copia = Path(d) / "c"
            mc.copia_repo(radice, copia)
            self.assertTrue((copia / "tools" / "calcolo.py").is_file())
            self.assertFalse((copia / "runs").exists())

    def test_la_copia_non_porta_le_chiavi(self):
        """Il recinto vieta di leggere `.env`: se è nella copia, le prove che lo caricano muoiono prima di partire."""
        chiavi = [".env", ".ENV", ".env.locale", "telegram.env", "finta.pem", "finta.key", "finta.p12"]
        with tempfile.TemporaryDirectory() as d:
            radice, copia = finto_repo(Path(d) / "r"), Path(d) / "c"
            self.assertEqual(mc._da_non_copiare(str(radice), [*chiavi, ".env.example", "jest.env.js", "tools"]), set(chiavi))
            (radice / "sotto").mkdir()
            for nome in (".env", "sotto/.env", ".env.example"):
                (radice / nome).write_text("CHIAVE=finta\n", encoding="utf-8")
            mc.copia_repo(radice, copia)
            self.assertEqual(sorted(str(p.relative_to(copia)) for p in copia.rglob("*.env*")), [".env.example"])
            self.assertTrue((radice / ".env").is_file())  # nella casa resta dov'è

    def test_la_copia_nasce_con_la_data_di_adesso(self):
        """S29: il Mac ogni notte toglie dalla cartella provvisoria i file fermi da 3 giorni, anche quelli della copia."""
        with tempfile.TemporaryDirectory() as d:
            radice, copia = finto_repo(Path(d) / "r"), Path(d) / "c"
            vecchio = radice / "tools" / "calcolo.py"
            vecchio.chmod(0o755)
            os.utime(vecchio, (1_000_000_000, 1_000_000_000))
            mc.copia_repo(radice, copia)
            nuovo = (copia / "tools" / "calcolo.py").stat()
            self.assertGreater(min(nuovo.st_mtime, nuovo.st_atime), 1_600_000_000)
            self.assertEqual(nuovo.st_mode & 0o777, 0o755)  # i programmi restano eseguibili
            self.assertEqual(vecchio.stat().st_mtime, 1_000_000_000)  # nella casa non cambia niente

    def test_prove_che_non_partono_dicono_perche(self):
        rotta = "raise PermissionError('lettura vietata')\n"
        with tempfile.TemporaryDirectory() as d:
            esito = mc.prova_modulo(finto_repo(Path(d) / "r", prova="# calcolo\n" + rotta), "tools/calcolo.py", GIORNO, 8)
        self.assertTrue(esito["base_rossa"])
        self.assertEqual(esito["base_motivo"], "non partite: codice 1, PermissionError: lettura vietata")
        self.assertIn("Perché: stanotte si sono fermate prima di partire",
                      mc._avviso_base(["tools/calcolo.py"], {"tools/calcolo.py": esito}))

    def test_le_prove_passano(self):
        with tempfile.TemporaryDirectory() as d:
            radice = finto_repo(Path(d) / "r")
            self.assertTrue(mc.le_prove_passano(["tests.test_calcolo"], radice))
            (radice / "tools" / "calcolo.py").write_text(CODICE.replace("> 1", "< 1"), encoding="utf-8")
            self.assertFalse(mc.le_prove_passano(["tests.test_calcolo"], radice))
            lenta = "import time, unittest\n\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        time.sleep(5)\n"
            (radice / "tests" / "test_calcolo.py").write_text(lenta, encoding="utf-8")
            self.assertFalse(mc.le_prove_passano(["tests.test_calcolo"], radice, 0.5))


class TestNelRecinto(unittest.TestCase):
    """K46: le prove della notte girano nel recinto, senza le variabili del computer."""

    def test_le_prove_girano_avvolte_e_senza_le_chiavi_del_computer(self):
        cartelle = []

        @contextlib.contextmanager
        def finto(cmd, cartella, **opzioni):
            cartelle.append(cartella)
            yield recinto.Chiuso(["avvolto", *cmd], Path("/provvisoria"), Path("/provvisoria/casa"))

        with mock.patch.object(recinto, "chiuso", finto), mock.patch.dict(os.environ, {"CHIAVE_FINTA": "segreta"}), \
                mock.patch.object(mc.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as lancio:
            self.assertTrue(mc.le_prove_passano(["tests.test_x"], Path("/copia")))
        self.assertEqual(cartelle, [Path("/copia")])
        self.assertEqual(lancio.call_args.args[0], ["avvolto", sys.executable, "-m", "unittest", "tests.test_x"])
        ambiente = lancio.call_args.kwargs["env"]
        self.assertNotIn("CHIAVE_FINTA", ambiente)
        self.assertEqual((ambiente["HOME"], ambiente["PYTHONDONTWRITEBYTECODE"]), ("/provvisoria/casa", "1"))

    def test_senza_recinto_le_prove_non_partono(self):
        mancante = mock.patch.object(recinto, "chiuso", side_effect=recinto.RecintoMancante("recinto mancante: prova"))
        with mancante, mock.patch.object(mc.subprocess, "run") as lancio, tempfile.TemporaryDirectory() as d:
            self.assertEqual(mc.base(["tests.test_x"], Path(d)), ("non eseguito: recinto mancante: prova", []))
            self.assertFalse(mc.le_prove_passano(["tests.test_x"], Path(d)))
            esito = mc.prova_modulo(finto_repo(Path(d) / "r"), "tools/calcolo.py", GIORNO, 8)
        lancio.assert_not_called()
        self.assertEqual((esito["base_rossa"], esito["base_motivo"]), (True, "non eseguito: recinto mancante: prova"))
        avviso = mc._avviso_base(["tools/calcolo.py"], {"tools/calcolo.py": esito})
        self.assertIn("Perché: stanotte non sono partite, il recinto mancava", avviso)


class TestProvaModulo(unittest.TestCase):
    def esito(self, **kw):
        with tempfile.TemporaryDirectory() as d:
            radice = finto_repo(Path(d) / "r", **kw)
            risultato = mc.prova_modulo(radice, "tools/calcolo.py", GIORNO, 8)
            self.assertEqual((radice / "tools" / "calcolo.py").read_text(encoding="utf-8"), kw.get("codice", CODICE))
            return risultato

    def test_prove_forti_scoprono_tutto(self):
        e = self.esito()
        self.assertGreater(e["provate"], 3)
        self.assertEqual(e["scoperte"], e["provate"])
        self.assertFalse(mc.sotto_soglia(e))

    def test_prove_deboli_lasciano_vive_le_mutazioni(self):
        e = self.esito(prova=PROVA_DEBOLE)
        self.assertEqual(e["scoperte"], 0)
        self.assertTrue(e["vive"][0].startswith("tools/calcolo.py:"))
        self.assertTrue(mc.sotto_soglia(e))
        self.assertIn("return a > 1", " ".join(e["testi_vivi"]))

    def test_senza_prove_o_con_prove_gia_rosse(self):
        senza = self.esito(prova=None)
        self.assertEqual((senza["prove"], senza["provate"]), (0, 0))
        self.assertTrue(mc.sotto_soglia(senza))
        rossa = self.esito(prova=PROVA_FORTE.replace("assertTrue(calcolo.grande(2))", "assertFalse(calcolo.grande(2))"))
        self.assertTrue(rossa["base_rossa"])
        self.assertTrue(mc.sotto_soglia(rossa))

    def test_mutazione_non_valida_non_conta(self):
        prova = PROVA_FORTE.split("    def test_a")[0] + "    def test_a(self):\n        self.assertEqual(calcolo.f([1, 0]), [1])\n"
        e = self.esito(codice="def f(r):\n    return [x for x in r if x]\n", prova=prova)
        self.assertEqual(e["provate"], 0)
        self.assertFalse(mc.sotto_soglia(e))


class TestGiroEAvvisi(unittest.TestCase):
    def test_giro_scrive_il_rapporto(self):
        with tempfile.TemporaryDirectory() as d:
            radice = finto_repo(Path(d) / "r", prova=PROVA_DEBOLE)
            rapporto = Path(d) / "out" / "rapporto.json"
            mc.giro(radice, GIORNO - datetime.timedelta(1), ("tools/calcolo.py",), rapporto)
            risultato = mc.giro(radice, GIORNO, ("tools/calcolo.py", "tools/non_c_e.py"), rapporto)
            self.assertEqual(risultato["deboli"], ["tools/calcolo.py"])
            self.assertEqual(list(risultato["moduli"]), ["tools/calcolo.py"])
            self.assertEqual(json.loads(rapporto.read_text(encoding="utf-8"))["giorno"], "2026-12-04")
            with mock.patch.object(mc.datetime, "date", wraps=datetime.date) as finta:
                finta.today.return_value = GIORNO
                self.assertEqual(mc.giro(radice, None, (), rapporto)["giorno"], "2026-12-04")

    def test_installa(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(subprocess, "run") as finto:
            percorso = mc.installa(Path(d) / "r", Path(d) / "casa")
            self.assertEqual(percorso.name, "com.ai-software-house.mutazioni-critici.plist")
            self.assertIn(b"mutazioni_critici", percorso.read_bytes())
            self.assertEqual(finto.call_args.args[0][:2], ["launchctl", "bootstrap"])
            (Path(d) / "r" / ".venv" / "bin").mkdir(parents=True)
            (Path(d) / "r" / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
            mc.installa(Path(d) / "r", Path(d) / "casa")
            with mock.patch.object(Path, "home", return_value=Path(d) / "altra"):
                self.assertTrue(mc.installa(Path(d) / "r").is_file())


class TestMain(unittest.TestCase):
    def test_main(self):
        risultato = {"moduli": {"tools/a.py": {"provate": 2, "scoperte": 1, "vive": ["a:1"], "prove": 1, "base_rossa": False},
                                "tools/b.py": {"provate": 0, "scoperte": 0, "vive": [], "prove": 1, "base_rossa": True}},
                     "deboli": ["tools/a.py", "tools/b.py"]}
        with mock.patch.object(mc, "installa", return_value=Path("x")) as inst, mock.patch.object(mc, "giro", return_value=risultato) as giro, \
                mock.patch.object(mc, "avvisa") as avvisa:
            self.assertEqual(mc.main(["--installa"]), 0)
            inst.assert_called_once()
            with mock.patch.object(mc, "ORE_NOTTE", range(0)):
                self.assertEqual(mc.main([]), 0)
                giro.assert_not_called()
                self.assertEqual(mc.main(["--forza"]), 1)
                giro.assert_called_once()
            with mock.patch.object(mc, "ORE_NOTTE", range(24)):
                self.assertEqual(mc.main([]), 1)
                giro.return_value = {"moduli": {}, "deboli": []}
                self.assertEqual(mc.main(["--forza"]), 0)
            self.assertEqual(giro.call_count, 3)
            self.assertEqual(avvisa.call_count, 3)

    def test_come_script(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(subprocess, "run"), mock.patch.dict("os.environ", {"HOME": d}), \
                mock.patch.object(sys, "argv", ["x", "--installa"]), self.assertRaises(SystemExit) as uscita:
            runpy.run_module("tools.mutazioni_critici", run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
