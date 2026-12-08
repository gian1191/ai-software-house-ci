import unittest
from pathlib import Path
from types import SimpleNamespace

from tools import analisi_invio, sonar_copertura

COMMIT = "c" * 40


def script(uscita):
    return lambda *a, **k: SimpleNamespace(stdout=uscita, stderr="", returncode=3)


def rotto(*a, **k):
    raise OSError("no")


class InvioTest(unittest.TestCase):
    def test_tema(self):
        self.assertEqual(analisi_invio.tema(Path("mio tema!")), "mio-tema-")

    def test_invio_riuscito(self):
        uscita = f"candidata: {COMMIT}\npr: 9\n"
        self.assertEqual(analisi_invio.invia("a" * 40, "casa/analisi-x", script(uscita)), (COMMIT, 9))

    def test_invio_non_riuscito(self):
        for esegui, atteso in ((script("NON inviato"), "NON inviato"), (script(""), "nessuna spiegazione"),
                               (rotto, "non risponde")):
            with self.assertRaisesRegex(sonar_copertura.CoperturaNonLetta, atteso):
                analisi_invio.invia("a" * 40, "casa/analisi-x", esegui)


if __name__ == "__main__":
    unittest.main()
