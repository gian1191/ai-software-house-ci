import contextlib
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from tools import workspace  # noqa: E402


class TestWorkspaceAmbiente(unittest.TestCase):
    def esegui_env(self):
        finto = lambda *a, **k: contextlib.nullcontext()  # noqa: E731
        with tempfile.TemporaryDirectory() as cartella, \
                mock.patch.object(workspace.load_guard, "slot", finto):
            return workspace.run_tests(Path(cartella), "env")

    def test_i_segreti_non_arrivano_alle_prove(self):
        segreti = {"SONAR_TOKEN": "s1", "ANTHROPIC_API_KEY": "s2", "DATABASE_URL": "s3", "FREELLMAPI_KEY": "s4"}
        with mock.patch.dict(os.environ, segreti):
            uscita = self.esegui_env()["output"]
        for nome in segreti:
            self.assertNotIn(nome, uscita)

    def test_restano_path_e_ci(self):
        uscita = self.esegui_env()["output"]
        self.assertIn("CI=1", uscita)
        self.assertIn("PATH=", uscita)


def setUpModule():
    # Comandi veri: sul Mac dentro il recinto (K03), dove manca solo per le prove senza.
    from tests.recinto_finto import senza_recinto_dove_manca
    senza_recinto_dove_manca()


if __name__ == "__main__":
    unittest.main()
