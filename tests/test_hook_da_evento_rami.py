"""Hook piccoli: la funzione da_evento (attese_ravvicinate, casa_al_lavoro, lavori_pesanti, soldi)."""
import os
import tempfile
import unittest
from unittest import mock

from tools.hooks import attese_ravvicinate, casa_al_lavoro, lavori_pesanti, soldi


class Attese(unittest.TestCase):
    def test_da_evento(self):
        self.assertIsNone(attese_ravvicinate.da_evento({}))
        evento = {"tool_name": "ScheduleWakeup", "tool_input": {"delaySeconds": 60}}
        self.assertEqual(attese_ravvicinate.da_evento(evento)[0], "blocca")

    def test_cron_e_monitor(self):
        d = attese_ravvicinate.decidi
        self.assertIsNone(d("CronCreate", {"cron": ""}))
        self.assertIsNone(d("CronCreate", {"cron": "*/x * * * *"}))
        self.assertEqual(d("CronCreate", {"cron": "* * * * *"})[0], "blocca")
        self.assertEqual(d("CronCreate", {"cron": "*/5 * * * *"})[0], "blocca")
        self.assertIsNone(d("CronCreate", {"cron": "0 * * * *"}))
        self.assertIsNone(d("Monitor", {"timeout_ms": 3_600_000}))
        self.assertEqual(d("Monitor", {"timeout_ms": 1000})[0], "blocca")

    def test_bash(self):
        d = attese_ravvicinate.decidi
        self.assertIsNone(d("Bash", {"command": 5}))
        self.assertIsNone(d("Bash", {"command": "sleep 5"}))
        self.assertEqual(d("Bash", {"command": "sleep 300"})[0], "blocca")
        self.assertIsNone(d("Altro", {}))


class CasaAlLavoro(unittest.TestCase):
    def test_processi_in_errore(self):
        with mock.patch.object(casa_al_lavoro.subprocess, "run", side_effect=OSError):
            self.assertEqual(casa_al_lavoro._processi(), [])

    def test_lancio_poi_stop_con_casa_attiva(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"HOOK_STATO": tmp}):
            lancio = {"session_id": "s1", "tool_input": {"command": "python start_house.py"}}
            self.assertIsNone(casa_al_lavoro.da_evento(lancio))
            stop = {"session_id": "s1", "hook_event_name": "Stop"}
            with mock.patch.object(casa_al_lavoro, "_processi", return_value=["python start_house.py ordine"]):
                self.assertEqual(casa_al_lavoro.da_evento(stop)[0], "avvisa")
            with mock.patch.object(casa_al_lavoro, "_processi", return_value=[]):
                self.assertIsNone(casa_al_lavoro.da_evento(stop))


class LavoriPesanti(unittest.TestCase):
    def test_da_evento(self):
        leggero = {"tool_input": {"command": "ls"}}
        self.assertIsNone(lavori_pesanti.da_evento(leggero))
        pesante = {"tool_input": {"command": "python -m unittest discover"}, "cwd": "/x"}
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "tools"))
            open(os.path.join(tmp, "tools", "load_guard.py"), "w").close()
            with mock.patch.object(lavori_pesanti.comune, "git", return_value=tmp):
                self.assertEqual(lavori_pesanti.da_evento(pesante)[0], "chiedi")
            with mock.patch.object(lavori_pesanti.comune, "git", return_value=""):
                self.assertIsNone(lavori_pesanti.da_evento(pesante))


class Soldi(unittest.TestCase):
    def test_da_evento(self):
        bash = {"tool_name": "Bash", "tool_input": {"command": "python x.py --claude x"}}
        self.assertEqual(soldi.da_evento(bash)[0], "chiedi")
        scrittura = {"tool_name": "Write", "tool_input": {"file_path": "a.env", "content": "ANTHROPIC_API_KEY=abcdefghij"}}
        self.assertEqual(soldi.da_evento(scrittura)[0], "blocca")
        self.assertIsNone(soldi.da_evento({"tool_name": "Edit", "tool_input": {"file_path": "a.py", "new_string": "x"}}))


if __name__ == "__main__":
    unittest.main()
