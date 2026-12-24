import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.nel_recinto import serve_fuori_dal_recinto
from tools import promozione_giro


def finto(righe, rc=0):
    return lambda *a, **k: subprocess.CompletedProcess(a, rc, stdout="\n".join(righe), stderr="")


class PromozioneGiroTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.pop("SONAR_TOKEN", None)

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.cartella = Path(self.d.name)
        self.addCleanup(self.d.cleanup)

    def passo(self, base="sviluppo", ora=10000.0, righe=(), **k):
        chiamate = []
        def promuovi_fn(**kw):
            chiamate.append(kw)
            return "promosso in main: abc"
        with mock.patch.object(promozione_giro, "ramo_base", return_value=base):
            out = promozione_giro.passo(self.cartella, ora=ora, promuovi_fn=promuovi_fn, esegui=finto(righe), **k)
        return out, chiamate

    def test_spenta_con_main_come_base(self):
        out, chiamate = self.passo(base="main")
        self.assertEqual((out, chiamate), ([], []))

    def test_promuove_e_ricorda(self):
        out, chiamate = self.passo()
        self.assertEqual(chiamate, [{"pubblica": True}])
        self.assertIn("promosso in main", out[0])

    def test_una_volta_ogni_dieci_minuti(self):
        self.passo(ora=10000.0)
        out, chiamate = self.passo(ora=10000.0 + 300)
        self.assertEqual((out, chiamate), ([], []))
        out, chiamate = self.passo(ora=10000.0 + 700)
        self.assertEqual(len(chiamate), 1)

    def test_ferma_se_main_ha_lavoro_non_in_sviluppo(self):
        out, chiamate = self.passo(righe=["Unione automatica della PR 5"])
        self.assertEqual(chiamate, [])
        self.assertIn("ferma", out[0])

    def test_promozioni_precedenti_non_fermano(self):
        _, chiamate = self.passo(righe=["Promozione da sviluppo abc1234"])
        self.assertEqual(len(chiamate), 1)

    def test_git_che_non_risponde_ferma(self):
        with mock.patch.object(promozione_giro, "ramo_base", return_value="sviluppo"):
            out = promozione_giro.passo(self.cartella, ora=10000.0, promuovi_fn=lambda **k: "x", esegui=finto([], rc=1))
        self.assertIn("ferma", out[0])

    def test_sonar_peggiorato_scrive_il_blocco(self):
        (self.cartella / "runs").mkdir()
        chiamate = []
        def esegui(cmd, *a, **k):
            chiamate.append(cmd)
            if "tools.sonar_dopo_land" in cmd:
                return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="abc123def4567890abc123def4567890abc12345\n", stderr="")
        with mock.patch.dict(os.environ, {"SONAR_TOKEN": "x"}):
            riga = promozione_giro.sonar_dopo(self.cartella, esegui)
        self.assertIn("SONAR PEGGIORATO", riga)
        self.assertTrue((self.cartella / "runs" / "sonar-blocco.txt").exists())

    def test_sonar_verde_non_scrive_blocco(self):
        def esegui(cmd, *a, **k):
            return subprocess.CompletedProcess(cmd, 0, stdout="abc123\n", stderr="")
        with mock.patch.dict(os.environ, {"SONAR_TOKEN": "x"}):
            self.assertIn("verde", promozione_giro.sonar_dopo(self.cartella, esegui))
        self.assertFalse((self.cartella / "runs" / "sonar-blocco.txt").exists())

    def test_senza_token_scrive_il_blocco_invece_di_tacere(self):
        env = {k: v for k, v in os.environ.items() if k != "SONAR_TOKEN"}
        with mock.patch.dict(os.environ, env, clear=True):
            riga = promozione_giro.sonar_dopo(self.cartella, finto([]))
        self.assertIn("NON CONTROLLATO", riga)
        self.assertTrue((self.cartella / "runs" / "sonar-blocco.txt").exists())

    @serve_fuori_dal_recinto("chiavi")
    def test_token_letto_da_dotenv_se_manca_nell_ambiente(self):
        (self.cartella / ".env").write_text("SONAR_TOKEN=abc\n")
        env = {k: v for k, v in os.environ.items() if k != "SONAR_TOKEN"}
        def esegui(cmd, *a, **k):
            return subprocess.CompletedProcess(cmd, 0, stdout="abc123\n", stderr="")
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertIn("verde", promozione_giro.sonar_dopo(self.cartella, esegui))


if __name__ == "__main__":
    unittest.main()
