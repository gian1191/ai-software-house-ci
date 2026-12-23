"""B42: la misura della copertura prende dal .env solo la chiave di Sonar e fa girare le prove senza chiavi, nel recinto.

Con un .env finto che contiene SONAR_TOKEN, ANTHROPIC_API_KEY, TELEGRAM_BOT_TOKEN e GH_TOKEN:
- dopo carica_token nessuna delle chiavi del foglio entra in os.environ, e il token di Sonar si legge lo stesso;
- misura_locale lancia coverage passando dal recinto (recinto.chiuso), con l'ambiente di tools/ambiente_pulito.py:
  nessuna delle quattro chiavi, la casa finta come HOME;
- una prova vera, lanciata dalla misura, scrive le chiavi che vede: non ne vede nessuna.
"""
import contextlib
import importlib.util
import io
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from tools import ambiente_pulito, recinto
from tools import sonar_copertura as sc

CHIAVI = {"SONAR_TOKEN": "sonarF", "ANTHROPIC_API_KEY": "modelF",
          "TELEGRAM_BOT_TOKEN": "teleF", "GH_TOKEN": "ghubF"}
ALTRE = ("ANTHROPIC_API_KEY", "TELEGRAM_BOT_TOKEN", "GH_TOKEN")
ENV_FINTO = "".join(f"{nome}={valore}\n" for nome, valore in CHIAVI.items())


class RecintoFinto:
    """Al posto di recinto.chiuso: segna con cosa è chiamato e mette davanti al comando un segno riconoscibile.
    Con `vero=True` il comando resta quello vero, così gira davvero (il recinto del Mac non c'è dappertutto)."""

    SEGNO = "<<recinto>>"

    def __init__(self, vero=False):
        self.chiamate = []
        self.vero = vero
        self.case_finte = []

    @contextlib.contextmanager
    def __call__(self, comando, lavoro, *args, **kwargs):
        self.chiamate.append(([str(p) for p in comando], Path(lavoro)))
        with tempfile.TemporaryDirectory() as provvisoria:
            casa = Path(provvisoria) / "casa"
            casa.mkdir()
            self.case_finte.append(casa)
            argv = [str(p) for p in comando] if self.vero else [self.SEGNO, *map(str, comando)]
            yield recinto.Chiuso(argv, Path(provvisoria), casa)


def con_recinto_finto(caso: unittest.TestCase, vero=False) -> RecintoFinto:
    """Per le prove che lanciano la misura: il recinto finto al posto di quello vero, tolto alla fine della prova."""
    finto = RecintoFinto(vero)
    toppa = mock.patch.object(sc.recinto, "chiuso", finto)
    toppa.start()
    caso.addCleanup(toppa.stop)
    return finto


class SoloIlTokenDiSonar(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cartella = Path(tmp.name)
        (self.cartella / ".env").write_text(ENV_FINTO, encoding="utf-8")
        ambiente = mock.patch.dict(os.environ, {})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        for nome in CHIAVI:
            os.environ.pop(nome, None)

    def foglio_leggibile(self):
        try:
            (self.cartella / ".env").read_text(encoding="utf-8")
        except PermissionError:  # dentro il recinto i fogli .env non si leggono, nemmeno quelli finti: va bene così
            self.skipTest("qui (nel recinto) i fogli .env non si leggono")

    def test_le_altre_chiavi_non_entrano_nell_ambiente(self):
        self.foglio_leggibile()
        self.assertEqual(sc.carica_token((self.cartella,)), "sonarF")
        for nome in CHIAVI:
            self.assertNotIn(nome, os.environ, nome)

    def test_vale_il_primo_foglio_che_ha_il_token(self):
        vuota = self.cartella / "vuota"
        vuota.mkdir()
        self.foglio_leggibile()
        self.assertEqual(sc.carica_token((vuota, self.cartella)), "sonarF")

    def test_il_token_dell_ambiente_vince_sul_foglio(self):
        os.environ["SONAR_TOKEN"] = " dall-ambiente "
        self.assertEqual(sc.carica_token((self.cartella,)), "dall-ambiente")

    def test_foglio_senza_token_blocca(self):
        (self.cartella / ".env").write_text("GH_TOKEN=solo-github\n", encoding="utf-8")
        with self.assertRaisesRegex(sc.CoperturaNonLetta, "manca SONAR_TOKEN"):
            sc.carica_token((self.cartella,))
        self.assertNotIn("GH_TOKEN", os.environ)

    def test_foglio_illeggibile_conta_come_vuoto(self):
        with mock.patch.object(sc, "dotenv_values", side_effect=OSError("negato")):
            self.assertEqual(sc._token_dal_foglio(self.cartella / ".env"), "")

    def test_senza_cartelle_cerca_nella_casa_e_nella_cartella_condivisa(self):
        letti = []
        with mock.patch.object(sc, "_token_dal_foglio", side_effect=lambda f: letti.append(f) or ""):
            with self.assertRaises(sc.CoperturaNonLetta):
                sc.carica_token()
        self.assertEqual(letti, [sc.CASA / ".env", sc.CASA.parent.parent / ".env"])


class LaMisuraGiraSenzaChiavi(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.lavoro = Path(tmp.name).resolve()
        posto = mock.patch.object(sc.load_guard, "slot", lambda *a, **k: contextlib.nullcontext())
        posto.start()
        self.addCleanup(posto.stop)
        ambiente = mock.patch.dict(os.environ, {**CHIAVI, "RAMO_BASE": "sviluppo", "SONAR_CORREZIONE": "1"})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        self.recinto = con_recinto_finto(self)

    def test_coverage_parte_dal_recinto_con_l_ambiente_pulito(self):
        lanci = []

        def esegui(argv, **opzioni):
            lanci.append((argv, opzioni))
            return types.SimpleNamespace(returncode=0 if len(lanci) == 1 else 1,
                                         stdout="" if len(lanci) == 1 else "No data to report.", stderr="")

        self.assertEqual(sc.misura_locale(self.lavoro, ["tests.x"], esegui=esegui), {})
        self.assertEqual(len(lanci), 2)
        self.assertEqual([lavoro for _, lavoro in self.recinto.chiamate], [self.lavoro, self.lavoro])
        self.assertEqual(self.recinto.chiamate[0][0][1:], ["-m", "coverage", "run", "-m", "unittest", "-v", "tests.x"])
        self.assertEqual(self.recinto.chiamate[1][0][1:4], ["-m", "coverage", "xml"])
        for (argv, opzioni), casa in zip(lanci, self.recinto.case_finte):
            self.assertEqual(argv[0], RecintoFinto.SEGNO)  # si lancia il comando che dà il recinto, non quello nudo
            env = opzioni["env"]
            for nome in (*CHIAVI, "RAMO_BASE", "SONAR_CORREZIONE"):
                self.assertNotIn(nome, env, nome)
            attese = {k: v for k, v in env.items() if k not in ("COVERAGE_FILE", "LOAD_GUARD_OFF")}
            self.assertEqual(attese, ambiente_pulito.ambiente(casa))
            self.assertEqual(env["HOME"], str(casa))
            self.assertEqual(env["LOAD_GUARD_OFF"], "1")
            self.assertEqual(Path(env["COVERAGE_FILE"]).parent.parent, self.lavoro)  # dentro il lavoro: il recinto ci scrive
        self.assertEqual([p.name for p in self.lavoro.iterdir()], [])  # la cartella della misura non resta

    def test_senza_recinto_non_misura(self):
        def senza(*_a, **_k):
            raise recinto.RecintoMancante("recinto mancante: qui non c'è")

        with mock.patch.object(sc.recinto, "chiuso", senza):
            with self.assertRaisesRegex(sc.CoperturaNonLetta, sc.NON_MISURATO):
                sc.misura_locale(self.lavoro, ["tests.x"], esegui=self.fail)

    def test_una_prova_vera_non_vede_nessuna_chiave(self):
        if importlib.util.find_spec("coverage") is None:
            self.skipTest("coverage non è installato")
        vero = con_recinto_finto(self, vero=True)
        (self.lavoro / "tests").mkdir()
        (self.lavoro / "tests" / "__init__.py").write_text("", encoding="utf-8")
        (self.lavoro / "tests" / "test_spia.py").write_text(
            "import json, os, unittest\nfrom pathlib import Path\n\n\nclass Spia(unittest.TestCase):\n"
            "    def test_scrive_quello_che_vede(self):\n"
            "        visti = {n: os.environ.get(n) for n in " + repr(sorted(CHIAVI)) + " if n in os.environ}\n"
            "        Path('visti.json').write_text(json.dumps({'chiavi': visti, 'home': os.environ.get('HOME')}))\n",
            encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            sc.misura_locale(self.lavoro, ["tests.test_spia"])
        visti = json.loads((self.lavoro / "visti.json").read_text(encoding="utf-8"))
        self.assertEqual(visti["chiavi"], {})
        self.assertEqual(visti["home"], str(vero.case_finte[0]))
        self.assertTrue(Path(vero.chiamate[0][0][0]).samefile(sys.executable))


class LaCasaDelRecinto(unittest.TestCase):
    def test_il_lavoro_che_e_la_casa_usa_la_cartella_principale(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, {}), \
                mock.patch.object(sc.recinto, "casa_della_casa", return_value=Path(t).resolve()), \
                mock.patch.object(sc.prove_di_regola, "casa_per_il_recinto", return_value=Path("/casa/vera")):
            os.environ.pop("ASH_HOME", None)
            with sc._casa_del_recinto(Path(t)):
                self.assertEqual(os.environ["ASH_HOME"], str(Path("/casa/vera")))
            self.assertNotIn("ASH_HOME", os.environ)
            os.environ["ASH_HOME"] = "/prima"
            with sc._casa_del_recinto(Path(t)):
                self.assertEqual(os.environ["ASH_HOME"], str(Path("/casa/vera")))
            self.assertEqual(os.environ["ASH_HOME"], "/prima")

    def test_un_altro_lavoro_lascia_la_casa_com_e(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(os.environ, {"ASH_HOME": "/prima"}), \
                mock.patch.object(sc.prove_di_regola, "casa_per_il_recinto") as cerca:
            with sc._casa_del_recinto(Path(t)):
                self.assertEqual(os.environ["ASH_HOME"], "/prima")
        cerca.assert_not_called()

    def test_la_copia_sul_mac_nasce_dove_il_recinto_la_accetta(self):
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(sc.tempfile, "gettempdir", return_value=recinto.PROVVISORIE_COMUNI[0]), \
                mock.patch.dict(os.environ, {"ASH_HOME": t}):
            casa = Path(t).resolve()
            dove = sc._cartella_per_la_copia()
            self.assertEqual(dove, casa / "runs" / "copie-misura")
            self.assertTrue(dove.is_dir())
            recinto._controlla_lavoro(dove / "copia-pubblica-x", casa=casa)  # non alza: il recinto la accetta


if __name__ == "__main__":
    unittest.main()
