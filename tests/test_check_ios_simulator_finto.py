"""scripts/check_ios_simulator.py con xcrun e Simulator finti: nessun Mac richiesto."""
import importlib.util
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

RADICE = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("check_ios_simulator", RADICE / "scripts" / "check_ios_simulator.py")
assert spec is not None and spec.loader is not None
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


def esito(codice=0, out="", err=""):
    return subprocess.CompletedProcess([], codice, out, err)


def telefono(nome, udid, stato="Shutdown", runtime="com.apple.CoreSimulator.SimRuntime.iOS-17-0"):
    return {"name": nome, "udid": udid, "state": stato, "runtime": runtime}


class ElencoTest(unittest.TestCase):
    def test_versione_del_runtime(self):
        self.assertEqual(ci.runtime_version("com.apple.CoreSimulator.SimRuntime.iOS-27-1"), (27, 1))
        self.assertEqual(ci.runtime_version("watchOS-10"), (0, 0))

    def test_simctl_chiama_xcrun(self):
        with mock.patch.object(ci.subprocess, "run", return_value=esito()) as run:
            ci.simctl("list", timeout=5)
        self.assertEqual(run.call_args.args[0], ["xcrun", "simctl", "list"])

    def test_solo_iphone_ios(self):
        dati = {"devices": {"com.apple.CoreSimulator.SimRuntime.iOS-17-0": [{"name": "iPhone 15", "udid": "A"},
                                                                            {"name": "iPad Pro", "udid": "B"}],
                            "com.apple.CoreSimulator.SimRuntime.watchOS-10-0": [{"name": "iPhone Watch", "udid": "C"}]}}
        with mock.patch.object(ci, "simctl", return_value=esito(0, json.dumps(dati))):
            self.assertEqual([d["udid"] for d in ci.list_iphones()], ["A"])

    def test_simctl_rotto_esce(self):
        with mock.patch.object(ci, "simctl", return_value=esito(1, err="guasto")):
            with self.assertRaises(SystemExit) as c:
                ci.list_iphones()
        self.assertIn("guasto", str(c.exception))


class ScelteTest(unittest.TestCase):
    DISPOSITIVI = [telefono("iPhone 15", "A"), telefono("iPhone 16", "B", runtime="com.apple.CoreSimulator.SimRuntime.iOS-18-0"),
                   telefono("iPhone 15", "C", runtime="com.apple.CoreSimulator.SimRuntime.iOS-18-0")]

    def test_per_nome_prende_il_runtime_piu_recente(self):
        self.assertEqual(ci.pick_device(self.DISPOSITIVI, "iPhone 15")["udid"], "C")
        self.assertEqual(ci.pick_device(self.DISPOSITIVI, "A")["udid"], "A")

    def test_nome_inesistente_esce(self):
        with self.assertRaises(SystemExit):
            ci.pick_device(self.DISPOSITIVI, "iPhone 99")

    def test_senza_richiesta_prima_l_acceso_poi_il_piu_recente(self):
        acceso = [*self.DISPOSITIVI, telefono("iPhone SE", "D", "Booted")]
        self.assertEqual(ci.pick_device(acceso, None)["udid"], "D")
        self.assertIn(ci.pick_device(self.DISPOSITIVI, None)["udid"], {"B", "C"})


class BootTest(unittest.TestCase):
    def prova(self, dispositivo, risposte):
        with mock.patch.object(ci, "simctl", side_effect=risposte) as simctl, \
                mock.patch.object(ci.subprocess, "run") as run:
            ci.boot(dispositivo)
        return simctl, run

    def test_gia_acceso_apre_solo_simulator_e_aspetta(self):
        simctl, run = self.prova(telefono("iPhone", "A", "Booted"), [esito()])
        self.assertEqual(simctl.call_count, 1)
        self.assertEqual(run.call_args.args[0][:3], ["open", "-a", "Simulator"])

    def test_spento_lo_avvia(self):
        simctl, _ = self.prova(telefono("iPhone", "A"), [esito(), esito()])
        self.assertEqual(simctl.call_args_list[0].args[:2], ("boot", "A"))

    def test_avvio_fallito_esce_ma_gia_acceso_va_bene(self):
        with self.assertRaises(SystemExit):
            self.prova(telefono("iPhone", "A"), [esito(1, err="errore")])
        self.prova(telefono("iPhone", "A"), [esito(1, err="current state: Booted"), esito()])

    def test_boot_non_completato_esce(self):
        with self.assertRaises(SystemExit):
            self.prova(telefono("iPhone", "A", "Booted"), [esito(1, err="lento")])

    def test_risponde(self):
        with mock.patch.object(ci, "simctl", return_value=esito(0)):
            self.assertTrue(ci.responds("A"))
        with mock.patch.object(ci, "simctl", return_value=esito(1)):
            self.assertFalse(ci.responds("A"))


class EnvTest(unittest.TestCase):
    def test_aggiorna_aggiunge_e_limita_i_permessi(self):
        with tempfile.TemporaryDirectory() as t:
            casa = Path(t).resolve()
            (casa / "scripts").mkdir()
            env = casa / "sotto" / "prova.env.txt"
            env.parent.mkdir()
            env.write_text("ALTRO=1\nIOS_SIMULATOR_UDID=vecchio\n")
            with mock.patch.object(ci, "ENV_PATH", env), mock.patch.object(ci, "__file__", str(casa / "scripts" / "x.py")):
                ci.upsert_env({"IOS_SIMULATOR_UDID": "nuovo", "IOS_SIMULATOR_NAME": "iPhone"})
            self.assertEqual(env.read_text(), "ALTRO=1\nIOS_SIMULATOR_UDID=nuovo\nIOS_SIMULATOR_NAME=iPhone\n")
            self.assertEqual(env.stat().st_mode & 0o777, 0o600)

    def test_crea_il_file_se_manca(self):
        with tempfile.TemporaryDirectory() as t:
            casa = Path(t).resolve()
            env = casa / "nuova" / "prova.env.txt"
            with mock.patch.object(ci, "ENV_PATH", env), mock.patch.object(ci, "__file__", str(casa / "scripts" / "x.py")):
                ci.upsert_env({"A": "1"})
            self.assertEqual(env.read_text(), "A=1\n")

    def test_env_fuori_dalla_cartella_rifiutato(self):
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as altra:
            with mock.patch.object(ci, "ENV_PATH", Path(altra) / ".env"), \
                    mock.patch.object(ci, "__file__", str(Path(t) / "scripts" / "x.py")):
                with self.assertRaises(ValueError):
                    ci.upsert_env({"A": "1"})


class MainTest(unittest.TestCase):
    def lancia(self, argv, **patches):
        with mock.patch.object(ci.sys, "argv", ["x", *argv]), mock.patch("builtins.print"), \
                mock.patch.multiple(ci, **patches):
            return ci.main()

    def test_flusso_completo(self):
        salva = mock.Mock()
        dispositivo = telefono("iPhone 15", "A")
        self.lancia(["--device", "iPhone 15"], list_iphones=lambda: [dispositivo], boot=mock.Mock(),
                    responds=lambda u: True, upsert_env=salva)
        salva.assert_called_once_with({"IOS_SIMULATOR_UDID": "A", "IOS_SIMULATOR_NAME": "iPhone 15"})

    def test_nessun_simulatore(self):
        with self.assertRaises(SystemExit):
            self.lancia([], list_iphones=lambda: [])

    def test_non_risponde(self):
        with self.assertRaises(SystemExit):
            self.lancia([], list_iphones=lambda: [telefono("iPhone", "A")], boot=mock.Mock(), responds=lambda u: False)


if __name__ == "__main__":
    unittest.main()
