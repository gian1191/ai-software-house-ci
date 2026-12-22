import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import load_guard


class _Fine(Exception):
    """Ferma l'attesa finta: l'attesa vera non finirebbe mai."""


class _Orologio:
    """Orologio finto: dormire fa passare il tempo, senza aspettare davvero."""

    def __init__(self, fine):
        self.ora, self.fine = 0.0, fine

    def monotonic(self):
        return self.ora

    def sleep(self, secondi):
        self.ora += secondi
        if self.ora > self.fine:
            raise _Fine()

    def strftime(self, *a):
        return "2026-12-07 00:00"


class LoadGuardTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        patch = mock.patch.dict(os.environ, {"LOAD_GUARD_DIR": self.dir.name, "LOAD_GUARD_OFF": ""})
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.dir.cleanup)
        # Nei test il Mac non conta: solo i posti.
        busy = mock.patch.object(load_guard, "busy_reason", return_value=None)
        busy.start()
        self.addCleanup(busy.stop)

    def test_ricerca_un_posto_solo(self):
        first = load_guard.acquire("ricerca", lower=False)
        self.assertIsNone(load_guard._try_take("ricerca"))
        first.release()
        again = load_guard._try_take("ricerca")
        self.assertIsNotNone(again)
        again.release()

    def test_sviluppo_due_posti(self):
        a, b = load_guard._try_take("sviluppo"), load_guard._try_take("sviluppo")
        self.assertIsNotNone(a)
        self.assertIsNotNone(b)
        self.assertIsNone(load_guard._try_take("sviluppo"))
        a.release(), b.release()

    def test_coda_con_messaggio_in_italiano(self):
        held = load_guard._try_take("suite")
        messages = []
        orologio = _Orologio(fine=130)
        with mock.patch.object(load_guard, "time", orologio), self.assertRaises(_Fine):
            load_guard.acquire("suite", say=messages.append, label="prova", max_wait=100, lower=False,
                               notifica=lambda t: None)
        held.release()
        self.assertTrue(any("In attesa: il Mac è occupato" in m for m in messages), messages)
        self.assertFalse(any("parto lo stesso" in m for m in messages), messages)

    def test_dopo_tre_ore_senza_posto_non_parte_e_avvisa_una_volta(self):
        held = load_guard._try_take("suite")
        avvisi, messages = [], []
        orologio = _Orologio(fine=load_guard.MAX_WAIT + 600)
        with tempfile.TemporaryDirectory() as cartella, \
                mock.patch.dict(os.environ, {"LOAD_GUARD_AVVISI": cartella}), \
                mock.patch.object(load_guard, "time", orologio), self.assertRaises(_Fine):
            load_guard.acquire("suite", say=messages.append, lower=False, notifica=avvisi.append)
        held.release()
        self.assertEqual(avvisi, ["in coda da 3 ore: suite"])
        self.assertFalse(any("parto lo stesso" in m for m in messages), messages)

    def test_nuovo_avviso_ogni_tre_ore_e_riga_in_avvisi(self):
        held = load_guard._try_take("suite")
        avvisi = []
        orologio = _Orologio(fine=2 * load_guard.MAX_WAIT + 600)
        with mock.patch.dict(os.environ, {"LOAD_GUARD_AVVISI": self.dir.name}), \
                mock.patch.object(load_guard, "time", orologio), self.assertRaises(_Fine):
            load_guard.acquire("suite", lower=False, notifica=avvisi.append)
        held.release()
        self.assertEqual(avvisi, ["in coda da 3 ore: suite", "in coda da 6 ore: suite"])
        with open(os.path.join(self.dir.name, "coda-suite.txt"), encoding="utf-8") as f:
            self.assertEqual(len(f.read().splitlines()), 2)

    def test_posto_libero_dopo_attesa_parte(self):
        held = load_guard._try_take("suite")
        orologio = _Orologio(fine=10 ** 9)
        vero_sleep = orologio.sleep

        def sleep(sec):
            vero_sleep(sec)
            if orologio.ora > load_guard.MAX_WAIT + 100:
                held.release()

        orologio.sleep = sleep
        with tempfile.TemporaryDirectory() as cartella, \
                mock.patch.dict(os.environ, {"LOAD_GUARD_AVVISI": cartella}), \
                mock.patch.object(load_guard, "time", orologio):
            slot = load_guard.acquire("suite", lower=False, notifica=lambda t: None)
        self.assertIsNotNone(slot._fd)
        slot.release()

    def test_aspetta_se_il_mac_e_carico(self):
        messages = []
        orologio = _Orologio(fine=load_guard.MAX_WAIT + 600)
        with mock.patch.object(load_guard, "busy_reason", return_value="carico alto (9.0 su 8)"), \
                mock.patch.object(load_guard, "time", orologio), self.assertRaises(_Fine):
            load_guard.acquire("sviluppo", say=messages.append, lower=False, notifica=lambda t: None)
        self.assertTrue(any("carico alto" in m for m in messages), messages)
        self.assertFalse(any("parto lo stesso" in m for m in messages), messages)

    def test_posto_liberato_se_il_processo_muore(self):
        code = ("from tools import load_guard; import os; load_guard.acquire('ricerca', lower=False); os._exit(0)")
        subprocess.run([sys.executable, "-c", code], check=True, env=os.environ,
                       cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        slot = load_guard._try_take("ricerca")
        self.assertIsNotNone(slot)
        slot.release()

    def test_classe_sconosciuta(self):
        with self.assertRaises(ValueError):
            load_guard.acquire("boh")

    def test_niced_argv(self):
        argv = load_guard.niced_argv(["ffmpeg", "-i", "x"])
        self.assertEqual(argv[-3:], ["ffmpeg", "-i", "x"])
        self.assertIn("nice", argv)
        with mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "1"}):
            self.assertEqual(load_guard.niced_argv(["ls"]), ["ls"])

    def test_spento(self):
        with mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "1"}):
            a, b = load_guard.acquire("ricerca"), load_guard.acquire("ricerca")
            a.release(), b.release()


class AvvisoDellaCodaTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def avvisi(self, cartella):
        return mock.patch.dict(os.environ, {"LOAD_GUARD_AVVISI": str(cartella)})

    def test_senza_notifica_data_usa_quella_del_mac(self):
        with self.avvisi(self.tmp), mock.patch("tools.rimetti_non_pronti.notifica_mac") as mac:
            load_guard._avvisa_coda("suite", "prova", 2.0)
        mac.assert_called_once_with("in coda da 2 ore: suite")

    def test_notifica_che_si_rompe_non_ferma_la_riga_nel_registro(self):
        rotta = mock.Mock(side_effect=RuntimeError("niente notifiche"))
        with self.avvisi(self.tmp):
            load_guard._avvisa_coda("suite", "prova", 3.0, rotta)
        rotta.assert_called_once()
        self.assertIn("in coda da 3 ore: suite («prova»)", (self.tmp / "coda-suite.txt").read_text(encoding="utf-8"))

    def test_registro_che_non_si_scrive_non_solleva(self):
        occupato = self.tmp / "occupato"
        occupato.write_text("sono un file")
        notifica = mock.Mock()
        with self.avvisi(occupato):
            load_guard._avvisa_coda("suite", "prova", 1.0, notifica)
        notifica.assert_called_once_with("in coda da 1 ore: suite")
        self.assertEqual(occupato.read_text(), "sono un file")


class MemoriaLiberaTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.meminfo = Path(tmp.name) / "meminfo"

    def leggi(self, testo):
        self.meminfo.write_text(testo, encoding="utf-8")
        return load_guard.free_memory_percent(str(self.meminfo), "linux")

    def motivo(self):
        """busy_reason come su Linux, con il file finto e senza carico né disco pieno."""
        vera = load_guard.free_memory_percent
        with mock.patch.object(load_guard.os, "getloadavg", return_value=(0.0, 0.0, 0.0)), \
                mock.patch.object(load_guard, "free_memory_percent", lambda: vera(str(self.meminfo), "linux")), \
                mock.patch.object(load_guard, "disco_pieno", return_value=None), \
                mock.patch.dict(os.environ, {"LOAD_GUARD_MIN_FREE": "", "LOAD_GUARD_MAX_LOAD": ""}):
            return load_guard.busy_reason()

    def test_linux_legge_la_memoria_disponibile(self):
        self.assertEqual(self.leggi("MemTotal:    1000 kB\nMemFree:  10 kB\nMemAvailable: 250 kB\n"), 25)

    def test_linux_file_mancante_non_parla_di_memoria(self):
        self.assertIsNone(load_guard.free_memory_percent(str(self.meminfo), "linux"))
        self.assertIsNone(self.motivo())

    def test_linux_file_senza_le_righe_giuste(self):
        for testo in ("MemTotal: 1000 kB\n", "MemAvailable: 250 kB\n",
                      "MemTotal: 0 kB\nMemAvailable: 0 kB\n", "MemTotal:\nMemAvailable: x kB\n"):
            with self.subTest(testo=testo):
                self.assertIsNone(self.leggi(testo))
                self.assertIsNone(self.motivo())

    def test_linux_memoria_quasi_piena(self):
        self.meminfo.write_text("MemTotal: 1000 kB\nMemAvailable: 50 kB\n", encoding="utf-8")
        self.assertIn("poca memoria libera", self.motivo())

    def test_mac_chiede_ancora_a_sysctl(self):
        risposta = mock.Mock(stdout="42\n")
        with mock.patch.object(load_guard.subprocess, "run", return_value=risposta) as run:
            self.assertEqual(load_guard.free_memory_percent(str(self.meminfo), "darwin"), 42)
        self.assertEqual(run.call_args.args[0], ["sysctl", "-n", "kern.memorystatus_level"])

    def test_senza_indicazioni_usa_il_computer_su_cui_gira(self):
        self.meminfo.write_text("MemTotal: 1000 kB\nMemAvailable: 250 kB\n", encoding="utf-8")
        with mock.patch.object(load_guard.sys, "platform", "linux"):
            self.assertEqual(load_guard.free_memory_percent(str(self.meminfo)), 25)


if __name__ == "__main__":
    unittest.main()
