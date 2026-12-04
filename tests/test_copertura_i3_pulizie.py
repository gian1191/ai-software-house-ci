"""Pulizie: ultimi rami rari (sessione viva, cartella in uso, git che fallisce, registro non scrivibile, avvio da script)."""
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tests import test_pulizia_rami_locali as base
from tools import pulizia_automatica, pulizia_rami_locali


def esegui_blocco_main(modulo, globali, ultima=1):
    """Esegue solo il blocco `if __name__ == "__main__"` del modulo, con i numeri di riga veri."""
    sorgente = Path(modulo.__file__)
    righe = sorgente.read_text().splitlines()
    n = next(i for i in range(len(righe), 0, -1) if righe[i - 1].startswith('if __name__ == "__main__"'))
    corpo = "\n".join(righe[n - 1:n + ultima])
    exec(compile("\n" * (n - 1) + corpo + "\n", str(sorgente), "exec"), {"__name__": "__main__", **globali})


class RamiLocaliRariTest(unittest.TestCase):
    def setUp(self):
        base.RamiLocaliTest.setUp(self)
        patcher = mock.patch.object(pulizia_rami_locali, "riferimento", return_value="origin/main")
        patcher.start()
        self.addCleanup(patcher.stop)

    tearDown = base.RamiLocaliTest.tearDown

    def test_sessione_viva_lascia_il_ramo(self):
        base.g(self.c, "branch", "ai/vivo")
        with mock.patch.object(pulizia_rami_locali, "_sessione_viva", return_value=True):
            pulizia_rami_locali.passo(self.c)
        self.assertIn("ai/vivo", base.rami(self.c))

    def test_ramo_della_cartella_in_uso_resta(self):
        base.g(self.c, "checkout", "-q", "-b", "ai/corrente")
        pulizia_rami_locali.passo(self.c)
        self.assertIn("ai/corrente", base.rami(self.c))

    def test_git_status_che_fallisce_non_e_pulito(self):
        fallito = SimpleNamespace(returncode=1, stdout="", stderr="")
        self.assertFalse(pulizia_rami_locali._cartella_pulita(str(self.c), self.c, lambda *a, **k: fallito))

    def test_avvio_da_script_stampa_le_righe(self):
        passo = mock.Mock(return_value=["riga uno"])
        with mock.patch("builtins.print") as stampa:
            esegui_blocco_main(pulizia_rami_locali, {"passo": passo, "Path": Path}, ultima=2)
        stampa.assert_called_once_with("riga uno")


class RegistroTest(unittest.TestCase):
    def test_registro_non_scrivibile_non_fa_fallire(self):
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(pulizia_automatica.log_tetto, "aggiungi", side_effect=OSError("pieno")):
            pulizia_automatica.registra(Path(tmp), ["Cancellato qualcosa"])

    def test_avvio_da_script_chiama_main(self):
        main = mock.Mock()
        esegui_blocco_main(pulizia_automatica, {"main": main})
        main.assert_called_once()
