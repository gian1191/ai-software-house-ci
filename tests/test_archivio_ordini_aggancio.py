import contextlib
import io
import os
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import archivio_ordini_giro as modulo

SCRIPT = Path(__file__).resolve().parent.parent / "tools" / "unioni_automatiche.sh"
RIGA = '.venv/bin/python -m tools.archivio_ordini_giro >> "$LOG" 2>&1 || true'


def git(codice: int = 0, uscita: str = ""):
    return lambda *a, **k: subprocess.CompletedProcess(a, codice, uscita, "")


class AggancioOrdini(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.radice = Path(temporanea.name).resolve()
        self.ordini = self.radice / "runs" / "cotti-ordini"
        self.ordini.mkdir(parents=True)

    def giro(self, esegui) -> tuple[int, str]:
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            codice = modulo.main(self.radice, esegui, lambda prompt: "")
        return codice, uscita.getvalue()

    def test_la_riga_c_e_dopo_lo_smistatore(self):
        testo = SCRIPT.read_text(encoding="utf-8")
        self.assertIn(RIGA, testo)
        self.assertLess(testo.index("tools.smistatore_sessioni"), testo.index(RIGA))

    def test_cartelle_vuote(self):
        self.assertEqual(self.giro(git())[0], 0)
        (self.ordini / modulo.ARCHIVIO).mkdir()
        self.assertEqual(self.giro(git())[0], 0)
        self.assertFalse((self.ordini / "fila.txt").exists())

    def test_rimette_in_fila_attivo(self):
        archivio = self.ordini / modulo.ARCHIVIO
        archivio.mkdir()
        (archivio / "piccolo.txt").write_text("piccolo", encoding="utf-8")
        (archivio / "fatto.txt").write_text("FILE NUOVO: tools/c.py", encoding="utf-8")
        (self.ordini / "fila.txt").write_text("altro.txt\n", encoding="utf-8")
        (self.ordini / "fila-stato.txt").write_text("x: finito\n", encoding="utf-8")
        codice, testo = self.giro(git(uscita="tools/c.py\n"))
        self.assertEqual(codice, 0)
        self.assertIn("già fatto: 1", testo)
        fila = (self.ordini / "fila.txt").read_text(encoding="utf-8")
        self.assertTrue(fila.startswith("altro.txt\n"))
        self.assertIn("\nrimessi/piccolo.txt\n", fila)

    def test_nuovi_solo_quando_i_rimessi_finiscono(self):
        archivio = self.ordini / modulo.ARCHIVIO
        archivio.mkdir()
        for nome in "abc":
            (archivio / f"{nome}.txt").write_text(nome, encoding="utf-8")
        self.giro(git())
        self.assertIn("rilavorazione: 0", self.giro(git())[1])
        stato = self.ordini / "fila-stato.txt"
        stato.write_text("rimessi-a: finito ok\nrimessi-b: avviato\n", encoding="utf-8")
        self.assertIn("rilavorazione: 1", self.giro(git())[1])
        fila = (self.ordini / "fila.txt").read_text(encoding="utf-8")
        self.assertIn("rimessi/c.txt", fila)

    def test_in_corso_ignora_i_commentati(self):
        fila = ["# rimessi/a.txt", "rimessi/b.txt", "altro.txt"]
        self.assertEqual(modulo.in_corso(fila, ["rimessi-c: avviato", "altro: avviato"]), {"rimessi-b", "rimessi-c"})

    def test_i_troppo_grandi_passano_allo_spezzatore(self):
        archivio = self.ordini / modulo.ARCHIVIO
        archivio.mkdir()
        (archivio / "grande.txt").write_text(" ".join(f"tools/f{n}.py" for n in range(6)), encoding="utf-8")
        self.assertIn("grande.txt: nessuna risposta", self.giro(git())[1])

    def test_avvio_da_riga_di_comando_fuori_da_git(self):
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.radice)
        with mock.patch.dict(os.environ, {"GIT_CEILING_DIRECTORIES": str(self.radice.parent)}), \
                contextlib.redirect_stdout(io.StringIO()), self.assertRaises(SystemExit) as uscita:
            runpy.run_module("tools.archivio_ordini_giro", run_name="__main__")
        self.assertEqual(uscita.exception.code, 1)

    def test_git_non_risponde_non_sposta(self):
        self.assertEqual(self.giro(git(1))[0], 1)


if __name__ == "__main__":
    unittest.main()
