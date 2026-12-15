"""rea_tool: ambiente con Node/Ghidra/Java e errori dei due comandi (timeout, eccezioni, uscita diversa da 0)."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import rea_tool


def esito(codice=0, out="", err=""):
    return subprocess.CompletedProcess([], codice, out, err)


class Ambiente(unittest.TestCase):
    def test_trova_node_ghidra_e_java(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "node-v22-darwin-arm64" / "bin").mkdir(parents=True)
            (base / "ghidra_12.1.2_PUBLIC").mkdir()
            java = base / "java"
            java.mkdir()
            with mock.patch.object(rea_tool, "STRUMENTI_DIRS", [base]), mock.patch.object(rea_tool, "JAVA_HOME", str(java)):
                env = rea_tool._ambiente()
        self.assertTrue(env["GHIDRA_INSTALL_DIR"].endswith("ghidra_12.1.2_PUBLIC"))
        self.assertEqual(env["JAVA_HOME"], str(java))
        self.assertTrue(env["PATH"].startswith(str(java) + "/bin"))
        self.assertIn("node-v22-darwin-arm64", env["PATH"])


class Errori(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = Path(self.tmp.name) / "app.bin"
        self.app.write_bytes(b"x")
        self.uscita = Path(self.tmp.name) / "out"

    def analizza(self, *risposte):
        runner = mock.Mock(side_effect=list(risposte))
        return rea_tool.analizza_app(str(self.app), str(self.uscita), runner=runner)

    def test_primo_comando_in_timeout(self):
        r = self.analizza(subprocess.TimeoutExpired("npx", 5, stderr=b"lento"))
        self.assertFalse(r["ok"])
        self.assertIn("Timeout scaduto", r["errore"])
        self.assertIn("lento", r["errore"])

    def test_primo_comando_con_eccezione(self):
        self.assertIn("Errore esecuzione: boom", self.analizza(RuntimeError("boom"))["errore"])

    def test_secondo_comando_in_timeout_o_eccezione_o_fallito(self):
        r = self.analizza(esito(), subprocess.TimeoutExpired("npx", 5, stderr="piano"))
        self.assertIn("Timeout inspect scaduto", r["errore"])
        self.assertIn("Errore inspect: no", self.analizza(esito(), OSError("no"))["errore"])
        self.assertIn("Inspect fallito (exit 3)", self.analizza(esito(), esito(3, err="male"))["errore"])

    def test_runner_predefinito_usa_subprocess(self):
        # K79: il lancio predefinito è quello in un gruppo di processi suo (non più subprocess.run)
        with mock.patch.object(rea_tool, "_lancia_in_gruppo", return_value=esito(1, err="x")) as run:
            r = rea_tool.analizza_app(str(self.app), str(self.uscita))
        run.assert_called_once()
        self.assertIn("Comando fallito (exit 1)", r["errore"])

    def test_task_senza_percorso_valido(self):
        self.assertIsNone(rea_tool.percorso_da_analizzare(""))


if __name__ == "__main__":
    unittest.main()
