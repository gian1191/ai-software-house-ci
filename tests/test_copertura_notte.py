"""Il giro notturno delle mutazioni: chi controlla, quando, cosa rilancia."""
import datetime
import io
import json
import plistlib
import runpy
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "hooks"))
import copertura_notte as cn  # noqa: E402
import copertura_totale  # noqa: E402

NOTTE = datetime.datetime(2026, 12, 5, 1, 30)
GIORNO = datetime.datetime(2026, 12, 5, 11, 0)


class NotteTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve()
        self.progetto = self.d / "app"
        self.progetto.mkdir()
        (self.progetto / "house-config.json").write_text("{}")
        self.registro, self.stato, self.avvisi = self.d / "r" / "p.txt", self.d / "s.json", self.d / "a.txt"
        self.registro.parent.mkdir()
        self.registro.write_text(f"{self.progetto}\n{self.d / 'sparito'}\n")

    def giro(self, quando, codice):
        rilanci = []
        with redirect_stdout(io.StringIO()):
            esito = cn.giro(lambda: quando, self.registro, self.stato, self.avvisi,
                            lambda p: (codice, "FAIL: x"), lambda p, u: rilanci.append(p))
        self.assertEqual(len(esito), len(rilanci))
        return len(rilanci)

    def test_solo_di_notte_e_una_volta_a_notte(self):
        self.assertEqual(self.giro(GIORNO, 3), 0)
        self.assertFalse(self.stato.exists())
        self.assertEqual(self.giro(NOTTE, 3), 1)
        self.assertEqual(self.giro(NOTTE, 3), 0)

    def test_con_la_casa_ferma_non_controlla_e_non_rilancia(self):
        interruttore = self.registro.parent / "ferma-tutto.txt"
        interruttore.write_text("spento\n", encoding="utf-8")
        self.assertEqual(self.giro(NOTTE, 3), 0)
        self.assertFalse(self.stato.exists())
        interruttore.unlink()

        def controllo(_):  # fermata mentre si controllava: la casa non riparte
            interruttore.write_text("spento\n", encoding="utf-8")
            return 3, "FAIL: x"

        uscita, rilanci = io.StringIO(), []
        with redirect_stdout(uscita):
            cn.giro(lambda: NOTTE, self.registro, self.stato, self.avvisi, controllo, lambda *p: rilanci.append(p))
        self.assertEqual(rilanci, [])
        self.assertIn("non rilancio, casa ferma", uscita.getvalue())

    def test_dopo_tre_notti_avvisa_e_rilancia_ancora(self):
        for giorni in range(3):
            self.assertEqual(self.giro(NOTTE + datetime.timedelta(days=giorni), 3), 1)
        self.assertIn("da 3 notti", self.avvisi.read_text(encoding="utf-8"))
        self.assertEqual(self.giro(NOTTE + datetime.timedelta(days=3), 0), 0)
        self.assertEqual(json.loads(self.stato.read_text())[str(self.progetto)]["notti"], 0)

    def test_il_rilancio_non_ferma_il_giro(self):
        """B57 (R2-5.12): il primo progetto da rilanciare non fa saltare la notte al secondo."""
        secondo = self.d / "secondo"
        secondo.mkdir()
        (secondo / "house-config.json").write_text("{}")
        self.registro.write_text(f"{self.progetto}\n{secondo}\n")
        orologio, controllati, rilanci = [NOTTE], [], []

        def rilancio(progetto, uscita):  # la casa dura ore: al ritorno è già giorno
            rilanci.append(progetto)
            orologio[0] = GIORNO

        def controllo(progetto):
            controllati.append(progetto)
            return (3, "FAIL: x") if progetto == self.progetto else (0, "")

        with redirect_stdout(io.StringIO()):
            esito = cn.giro(lambda: orologio[0], self.registro, self.stato, self.avvisi, controllo, rilancio)
        self.assertEqual(controllati, [self.progetto, secondo])
        self.assertEqual(rilanci, [self.progetto])
        self.assertEqual(esito, [str(self.progetto)])
        self.assertEqual(sorted(json.loads(self.stato.read_text())), sorted([str(self.progetto), str(secondo)]))

    def test_il_secondo_rilancio_non_parte_di_giorno(self):
        """B57, controllore: due progetti rotti. La casa del primo dura ore e finisce di giorno: il secondo
        rilancio non parte, il progetto resta segnato nello stato (le notti si contano) e riprova la notte dopo."""
        secondo = self.d / "secondo"
        secondo.mkdir()
        (secondo / "house-config.json").write_text("{}")
        self.registro.write_text(f"{self.progetto}\n{secondo}\n")
        orologio, rilanci = [NOTTE], []

        def rilancio(progetto, uscita):
            rilanci.append((progetto, orologio[0].hour))
            orologio[0] = GIORNO

        with redirect_stdout(io.StringIO()) as uscita:
            esito = cn.giro(lambda: orologio[0], self.registro, self.stato, self.avvisi,
                            lambda p: (3, "FAIL: x"), rilancio)
        self.assertEqual(rilanci, [(self.progetto, NOTTE.hour)])
        self.assertEqual(esito, [str(self.progetto)])
        self.assertEqual(json.loads(self.stato.read_text())[str(secondo)]["notti"], 1)
        self.assertIn(f"{secondo}: è giorno, la casa ripartirà la notte prossima", uscita.getvalue())

    def test_nessun_rilancio_se_i_controlli_finiscono_di_giorno(self):
        """Confine: l'ora si guarda anche prima del primo rilancio (i controlli possono durare fino a un'ora)."""
        orologio = [NOTTE]

        def controllo(progetto):
            orologio[0] = GIORNO
            return 3, "FAIL: x"

        rilanci = []
        with redirect_stdout(io.StringIO()):
            esito = cn.giro(lambda: orologio[0], self.registro, self.stato, self.avvisi, controllo,
                            lambda p, u: rilanci.append(p))
        self.assertEqual((esito, rilanci), ([], []))

    def test_avviso_una_volta_sola(self):
        """Confine: l'avviso si scrive alla terza notte, non alla quarta né alla quinta."""
        for giorni in range(5):
            self.assertEqual(self.giro(NOTTE + datetime.timedelta(days=giorni), 3), 1)
        self.assertEqual(len(self.avvisi.read_text(encoding="utf-8").splitlines()), 1)

    def test_registro(self):
        registro = self.d / "nuovo" / "p.txt"
        cn.registra(self.progetto, registro)
        self.assertEqual(cn.progetti(registro), [])  # cartella temporanea: non è un progetto
        with mock.patch.object(cn.tempfile, "gettempdir", return_value="/altrove"):
            cn.registra(self.progetto, registro)
            cn.registra(self.progetto, registro)
        self.assertEqual(cn.progetti(registro), [str(self.progetto)])

    def test_controllo_e_rilancio(self):
        fatto = subprocess.CompletedProcess([], 3, "FAIL: y", "")
        with mock.patch.object(cn.subprocess, "run", return_value=fatto) as lancio:
            self.assertEqual(cn.controlla_progetto(self.progetto), (3, "FAIL: y"))
            self.assertIn("--mutazioni", lancio.call_args.args[0])
            cn.rilancia(self.progetto, "FAIL: y")
            self.assertIn("--free", lancio.call_args.args[0])
        with mock.patch.object(cn.subprocess, "run", side_effect=subprocess.TimeoutExpired("x", 1)):
            self.assertEqual(cn.controlla_progetto(self.progetto)[0], 1)

    def test_installa_e_avvio(self):
        comandi = []
        arrivo = cn.installa(self.d / "agenti", lambda comando, **k: comandi.append(comando))
        with open(arrivo, "rb") as aperto:
            self.assertEqual(plistlib.load(aperto)["StartCalendarInterval"]["Hour"], 1)
        self.assertEqual([c[1] for c in comandi], ["bootout", "bootstrap"])
        with mock.patch.object(cn, "installa", return_value=arrivo), redirect_stdout(io.StringIO()):
            self.assertEqual(cn.main(["--installa"]), 0)
        with mock.patch.object(cn, "installa", side_effect=OSError("disco")), redirect_stdout(io.StringIO()):
            self.assertEqual(cn.main(["--installa"]), 1)
        with mock.patch.object(cn, "giro") as giro:
            self.assertEqual(cn.main([]), 0)
            giro.assert_called_once()
        with mock.patch("sys.argv", ["x"]), mock.patch.object(Path, "is_file", return_value=False):
            with self.assertRaises(SystemExit) as uscita:
                runpy.run_path(cn.__file__, run_name="__main__")
        self.assertEqual(uscita.exception.code, 0)

    def test_di_giorno_il_controllo_non_muta(self):
        with mock.patch.object(copertura_totale, "mutazioni", return_value=["m"]) as muta:
            self.assertEqual(copertura_totale.controlla(self.progetto), (0, []))
            muta.assert_not_called()
            self.assertEqual(copertura_totale.controlla(self.progetto, True), (copertura_totale.SOTTO, ["m"]))
            with mock.patch.object(Path, "cwd", return_value=self.progetto), redirect_stdout(io.StringIO()):
                self.assertEqual(copertura_totale.main(["--mutazioni"]), copertura_totale.SOTTO)

    def test_mutazioni_su_tutti_i_linguaggi(self):
        misura = ("from pathlib import Path\n"
                  "Path('r.info').write_text('SF:app.zig\\nDA:1,1\\nend_of_record\\n')\n")
        voce = {"estensioni": [".zig"], "comando": f"{sys.executable} misura/m.txt", "lcov": "r.info",
                "prepara": f"{sys.executable} -V"}
        file = {"app.zig": "a == b\n", "misura/m.txt": misura, "copertura.json": json.dumps({"misure": [voce]})}
        for nome, testo in file.items():
            (self.progetto / nome).parent.mkdir(exist_ok=True)
            (self.progetto / nome).write_text(testo, encoding="utf-8")
        with redirect_stdout(io.StringIO()):
            codice, mancanti = copertura_totale.controlla(self.progetto, True)
        self.assertEqual(codice, copertura_totale.SOTTO)
        self.assertIn("mutazioni .zig", mancanti[0])  # il rapporto finto non basta
        with mock.patch.object(copertura_totale.copertura_mutazioni, "verifica", return_value=[]) as verifica:
            copertura_totale.mutazioni(self.progetto, {}, [], ([], ["a.test.js"], ["b.test.sh"]), {})
        self.assertEqual([c[1] for c in verifica.call_args.args[2]], ["--test", "b.test.sh"])


if __name__ == "__main__":
    unittest.main()
