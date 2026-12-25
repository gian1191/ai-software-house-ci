"""S19c: la coda dei lavori pesanti è una sola per tutto il computer, anche fra due copie del progetto.

Prima i posti stavano nella cartella `runs/.load-guard` della copia che lanciava: due copie non si vedevano, e
«una suite alla volta» non valeva fra loro (visto sul Mac il 25/12/2026 con due lavori finti da 20 secondi).
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.test_guardiani_python_vecchio import PATH_CORTO, python_vecchio
from tools import load_guard

RADICE = Path(__file__).resolve().parents[1]

# Prova a prendere il posto, dice se l'ha preso e la cartella, poi lo tiene finché non arriva una riga.
TIENE = """
import sys
sys.path.insert(0, sys.argv[1])
from tools import load_guard
posto = load_guard._try_take("suite")
print(posto is not None, load_guard._dir(), flush=True)
sys.stdin.readline()
"""

# load_guard.main vero, senza la priorità bassa (dentro un recinto il Mac vieta taskpolicy).
LANCIA = """
import sys
sys.path.insert(0, sys.argv[1])
from tools import load_guard
load_guard.niced_argv = lambda argv, kind="pesante": list(argv)
sys.exit(load_guard.main(sys.argv[2:]))
"""


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.casa = self.tmp / "casa"
        self.casa.mkdir()

    def copia(self, nome: str) -> Path:
        cima = self.tmp / nome
        shutil.copytree(RADICE / "tools", cima / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        return cima


class UnaCodaSola(Base):
    def tiene(self, cima: Path) -> "tuple[bool, str]":
        ambiente = {k: v for k, v in os.environ.items() if not k.startswith("LOAD_GUARD")}
        processo = subprocess.Popen([sys.executable, "-c", TIENE, str(cima)], env={**ambiente, "HOME": str(self.casa)},
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

        def chiudi():
            processo.communicate("\n", timeout=30)

        self.addCleanup(chiudi)
        preso, cartella = processo.stdout.readline().split(maxsplit=1)
        return preso == "True", cartella.strip()

    def test_due_copie_si_vedono(self):
        prima = self.tiene(self.copia("a"))
        seconda = self.tiene(self.copia("b"))
        comune = str(self.casa / ".ai-software-house" / "coda")
        self.assertEqual(prima, (True, comune))
        self.assertEqual(seconda, (False, comune))


class DoveStannoIPosti(Base):
    def ambiente(self, **variabili):
        patch = mock.patch.dict(os.environ, {"HOME": str(self.casa), "LOAD_GUARD_DIR": "", "LOAD_GUARD_OFF": "",
                                             **variabili})
        patch.start()
        self.addCleanup(patch.stop)
        busy = mock.patch.object(load_guard, "busy_reason", return_value=None)
        busy.start()
        self.addCleanup(busy.stop)

    def test_la_cartella_scelta_a_mano_vince(self):
        self.ambiente(LOAD_GUARD_DIR=str(self.tmp / "mia"))
        self.assertEqual(load_guard._dir(), self.tmp / "mia")
        self.assertFalse((self.casa / ".ai-software-house").exists())

    def test_se_la_cartella_comune_non_si_scrive_resta_la_copia_e_lo_dice(self):
        (self.casa / ".ai-software-house").write_text("non è una cartella", encoding="utf-8")
        self.ambiente()
        copia = self.tmp / "copia" / "runs" / ".load-guard"
        detti = []
        with mock.patch.object(load_guard, "_della_copia", return_value=copia):
            load_guard.acquire("ricerca", detti.append, lower=False).release()
            self.assertEqual(load_guard._dir(), copia)
        self.assertEqual(len(detti), 1, detti)
        self.assertIn("solo i lavori di questa copia", detti[0])

    def test_la_cartella_di_riserva_e_quella_di_sempre(self):
        self.assertEqual(load_guard._della_copia(), RADICE / "runs" / ".load-guard")

    def test_con_la_coda_comune_non_dice_niente(self):
        self.ambiente()
        detti = []
        load_guard.acquire("ricerca", detti.append, lower=False).release()
        self.assertEqual(detti, [])
        self.assertTrue((self.casa / ".ai-software-house" / "coda" / "ricerca.0.lock").is_file())


@unittest.skipUnless(python_vecchio(), "su questo computer non c'è un Python 3.9")
class ComandoConsigliatoConPythonVecchio(Base):
    def test_un_lavoro_riuscito_esce_0_e_uno_fallito_con_il_suo_codice(self):
        ambiente = {"PATH": PATH_CORTO, "HOME": str(self.casa), "LOAD_GUARD_DIR": str(self.tmp / "posti"),
                    "LOAD_GUARD_MAX_LOAD": "100000", "LOAD_GUARD_MIN_FREE": "0"}
        for comando, codice in ((["sh", "-c", "exit 0"], 0), (["sh", "-c", "exit 7"], 7)):
            esito = subprocess.run([python_vecchio(), "-c", LANCIA, str(RADICE), "run", "ricerca", "--", *comando],
                                   env=ambiente, capture_output=True, text=True, timeout=60, check=False)
            self.assertEqual(esito.returncode, codice, esito.stdout + esito.stderr)


if __name__ == "__main__":
    unittest.main()
