"""load_guard: carico, memoria, disco, priorità e uso di main con argomenti non validi."""
import os
import tempfile
import unittest
from unittest import mock

from tools import load_guard


class Occupato(unittest.TestCase):
    def test_carico_alto(self):
        with mock.patch.dict(os.environ, {"LOAD_GUARD_MAX_LOAD": "2"}), mock.patch("os.getloadavg", return_value=(5.0, 0, 0)):
            self.assertIn("carico alto", load_guard.busy_reason())

    def test_carico_illeggibile_conta_zero_e_poca_memoria_blocca(self):
        with mock.patch("os.getloadavg", side_effect=OSError), \
                mock.patch.object(load_guard, "free_memory_percent", return_value=3):
            self.assertIn("poca memoria libera (3%)", load_guard.busy_reason())

    def test_disco(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"LOAD_GUARD_DIR": tmp}):
            with mock.patch.object(load_guard.spazio_disco, "leggi_spazio", side_effect=OSError):
                self.assertIsNone(load_guard.disco_pieno())
            with mock.patch.object(load_guard.spazio_disco, "leggi_spazio", return_value=(1.0, 500.0)), \
                    mock.patch.object(load_guard.spazio_disco, "livello_spazio", return_value="critico"):
                self.assertIn("poco spazio su disco", load_guard.disco_pieno())

    def test_priorita_non_abbassabile_non_e_un_errore(self):
        with mock.patch("os.nice", side_effect=OSError):
            load_guard.lower_priority("suite")

    def test_su_mac_usa_taskpolicy(self):
        with mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "0"}), mock.patch.object(load_guard.sys, "platform", "darwin"), \
                mock.patch.object(load_guard.Path, "exists", return_value=True), \
                mock.patch.object(load_guard, "_secondo_piano_permesso", return_value=True):
            self.assertEqual(load_guard.niced_argv(["ls"])[:2], ["/usr/sbin/taskpolicy", "-b"])


class Uso(unittest.TestCase):
    def test_solo_una_suite_puo_chiedere_il_primo_piano(self):
        """C114: tutto il resto passa dalla fila come prima, con lo stesso limite di tempo."""
        with mock.patch.object(load_guard, "slot") as slot, mock.patch.object(load_guard.shutil, "which", return_value="/bin/echo"), \
                mock.patch.object(load_guard, "niced_argv", return_value=["finto"]) as prepara, \
                mock.patch.object(load_guard.limite_tempo, "esegui_con_limite", return_value=0) as lancia:
            slot.return_value.__enter__.return_value = None
            for parole in (["suite", "primo-piano"], ["suite"], ["pesante", "primo-piano"]):
                self.assertEqual(load_guard.main(["run", *parole, "--", "echo", "a"]), 0)
        self.assertEqual([c.args for c in prepara.call_args_list],
                         [(["/bin/echo", "a"], "suite", True), (["/bin/echo", "a"], "suite", False),
                          (["/bin/echo", "a"], "pesante", False)])
        self.assertEqual([c.args[1] for c in lancia.call_args_list],
                         [load_guard.secondi_massimi(tipo) for tipo in ("suite", "suite", "pesante")])
        self.assertEqual([c.args[0] for c in slot.call_args_list], ["suite", "suite", "pesante"])

    def test_argomento_non_valido_e_senza_comando(self):
        with mock.patch.object(load_guard, "slot") as slot, mock.patch.object(load_guard.shutil, "which", return_value="/bin/echo"):
            slot.return_value.__enter__.return_value = None
            self.assertEqual(load_guard.main(["run", "suite", "--", "echo", "a;b"]), 2)
        with mock.patch("builtins.print") as stampa:
            self.assertEqual(load_guard.main([]), 2)
        stampa.assert_called_once()


if __name__ == "__main__":
    unittest.main()
