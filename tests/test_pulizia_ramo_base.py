"""Le pulizie confrontano con il ramo base (sviluppo) e non solo con main."""
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from tools import pulizia_fila, pulizia_rami_inutili, pulizia_rami_locali, pulizia_sessioni_inutili


def _finto(chiamate, codice=1):
    def esegui(args, **_):
        chiamate.append(list(args))
        return subprocess.CompletedProcess(args, codice, "", "")
    return esegui


class PuliziaRamoBase(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_rami_locali_guardano_sviluppo(self):
        chiamate = []
        righe = pulizia_rami_locali.passo(Path("."), _finto(chiamate))
        self.assertIn("origin/sviluppo", righe[0])
        self.assertNotIn("origin/main", righe[0])

    def test_rami_inutili_guardano_sviluppo(self):
        chiamate = []
        righe = pulizia_rami_inutili.passo(Path("."), _finto(chiamate))
        self.assertIn("origin/sviluppo", righe[0])

    def test_fila_legge_i_file_da_sviluppo(self):
        chiamate = []
        pulizia_fila._leggi_da_main(Path("."), _finto(chiamate))("tools/x.py")
        testo = " ".join(" ".join(c) for c in chiamate)
        self.assertIn("origin/sviluppo:tools/x.py", testo)
        self.assertNotIn("origin/main", testo)

    def test_sessioni_inutili_guardano_sviluppo(self):
        chiamate = []
        pulizia_sessioni_inutili._ramo_gia_in_main(_finto(chiamate), Path("."), "ramo")
        self.assertTrue(any("origin/sviluppo" in c for c in chiamate))
        self.assertFalse(any("origin/main" in c for c in chiamate))


if __name__ == "__main__":
    unittest.main()
