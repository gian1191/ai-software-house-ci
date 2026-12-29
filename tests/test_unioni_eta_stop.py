"""L'età del file «stop» si legge col comando giusto per il sistema (bash vero, comandi finti)."""
import re
import subprocess
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "unioni_automatiche.sh"


class EtaDelloStop(unittest.TestCase):
    def _comando(self, sistema):
        riga = next(r for r in SCRIPT.read_text(encoding="utf-8").splitlines() if r.lstrip().startswith("eta="))
        finto = (f'uname() {{ echo {sistema}; }}\nstat() {{ echo "$1 $2" >&2; echo 0; }}\n'
                 f'STOP=/nessun/file\n{riga}\necho "$eta"')
        esito = subprocess.run(["bash", "-c", finto], capture_output=True, text=True, timeout=30, check=True)
        self.assertTrue(re.fullmatch(r"\d+", esito.stdout.strip()))
        return esito.stderr.strip()

    def test_linux(self):
        self.assertEqual(self._comando("Linux"), "-c %Y")

    def test_mac(self):
        self.assertEqual(self._comando("Darwin"), "-f %m")


if __name__ == "__main__":
    unittest.main()
