"""Hook Stop della pulizia automatica: cartella non git, segno recente, elenco e esecuzione."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools.hooks import pulizia_automatica as hook

EVENTO = {"hook_event_name": "Stop", "cwd": "/finto"}


class HookPulizia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        ambiente = mock.patch.dict(os.environ, {"HOOK_STATO": self.tmp.name}, clear=False)
        ambiente.start()
        self.addCleanup(ambiente.stop)
        os.environ.pop("PULIZIA_SOLO_ELENCO", None)
        self.segno = Path(self.tmp.name) / "pulizia-automatica"

    def con_git(self, risposta="true"):
        return mock.patch.object(hook.comune, "git", return_value=risposta)

    def test_fuori_da_un_repo_git_non_fa_nulla(self):
        with self.con_git("false"):
            self.assertIsNone(hook.da_evento(EVENTO))
        self.assertFalse(self.segno.exists())

    def test_segno_recente_salta_il_giro(self):
        self.segno.touch()
        with self.con_git(), mock.patch("tools.pulizia_automatica.piano") as piano:
            self.assertIsNone(hook.da_evento(EVENTO))
        piano.assert_not_called()

    def test_segno_vecchio_o_illeggibile_fa_ripartire(self):
        self.segno.touch()
        vecchio = time.time() - 3600
        os.utime(self.segno, (vecchio, vecchio))
        with self.con_git(), mock.patch("tools.pulizia_automatica.piano", return_value=[]) as piano:
            self.assertIsNone(hook.da_evento(EVENTO))
        piano.assert_called_once()
        # Con Python 3.13 exists() chiama stat(): va finto anche lui, se no l'errore esce da exists().
        with self.con_git(), mock.patch.object(Path, "exists", return_value=True), \
                mock.patch.object(Path, "stat", side_effect=OSError), \
                mock.patch("tools.pulizia_automatica.piano", return_value=[]) as piano:
            hook.da_evento(EVENTO)
        piano.assert_called_once()

    def test_solo_elenco_dice_cosa_toglierebbe(self):
        with self.con_git(), mock.patch.dict(os.environ, {"PULIZIA_SOLO_ELENCO": "1"}), \
                mock.patch("tools.pulizia_automatica.piano", return_value=[{"ramo": "ai/x"}]), \
                mock.patch("tools.pulizia_automatica.esegui") as esegui:
            risultato = hook.da_evento(EVENTO)
        self.assertEqual(risultato, ("avvisa", "Pulizia automatica: toglierei ai/x."))
        esegui.assert_not_called()

    def test_esegue_i_lavori_e_avvisa(self):
        with self.con_git(), mock.patch("tools.pulizia_automatica.piano", return_value=[{"ramo": "ai/x"}]), \
                mock.patch("tools.pulizia_automatica.esegui", return_value=["tolto ai/x."]):
            risultato = hook.da_evento(EVENTO)
        self.assertEqual(risultato, ("avvisa", "Pulizia automatica: tolto ai/x."))
        self.assertTrue(self.segno.exists())


if __name__ == "__main__":
    unittest.main()
