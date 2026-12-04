import os
import subprocess
import sys
import tempfile
import time
import unittest

from tools import limite_tempo


def _esiste(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class LimiteTempoTest(unittest.TestCase):
    def test_finisce_subito(self):
        self.assertEqual(limite_tempo.esegui_con_limite([sys.executable, "-c", "pass"], 20), 0)

    def test_codice_di_uscita(self):
        self.assertEqual(limite_tempo.esegui_con_limite([sys.executable, "-c", "raise SystemExit(3)"], 20), 3)

    def test_scaduto(self):
        inizio = time.time()
        codice = limite_tempo.esegui_con_limite(["sleep", "30"], 1)
        self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)
        self.assertLess(time.time() - inizio, 15)

    def test_ferma_anche_il_figlio(self):
        with tempfile.TemporaryDirectory() as cartella:
            file_pid = os.path.join(cartella, "pid")
            codice_figlio = (
                "import subprocess,sys;"
                "f=subprocess.Popen(['sleep','30']);"
                f"open({file_pid!r},'w').write(str(f.pid));"
                "f.wait()"
            )
            codice = limite_tempo.esegui_con_limite([sys.executable, "-c", codice_figlio], 2)
            self.assertEqual(codice, limite_tempo.CODICE_SCADUTO)
            with open(file_pid, encoding="utf-8") as f:
                pid = int(f.read())
            for _ in range(20):
                if not _esiste(pid):
                    break
                time.sleep(0.2)
            self.assertFalse(_esiste(pid))


if __name__ == "__main__":
    unittest.main()
