"""Promozione ferma perché Sonar non ha analizzato sviluppo: la CI si rilancia una volta, da sola."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import promozione_giro
from tools import sonar_copertura as s

COMMIT = "abcdef0123456789"


def finto(stato="completed", elenco=0, rilancio=0, testo=None, chiamate=None):
    def esegui(cmd, **_):
        if chiamate is not None:
            chiamate.append(cmd)
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, COMMIT + "\n", "")
        if cmd[:3] == ["gh", "run", "list"]:
            uscita = testo if testo is not None else json.dumps([{"databaseId": 9, "status": stato}])
            return subprocess.CompletedProcess(cmd, elenco, uscita, "")
        if cmd[:3] == ["gh", "run", "rerun"]:
            return subprocess.CompletedProcess(cmd, rilancio, "", "")
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return esegui


class RianalisiTest(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.cartella = Path(temporanea.name)

    def test_rilancia_una_volta_sola_per_commit(self):
        chiamate: list = []
        self.assertIn("rilanciata", s.rianalizza(COMMIT, self.cartella, finto(chiamate=chiamate)) or "")
        self.assertIn(["gh", "run", "rerun", "9"], chiamate)
        self.assertIsNone(s.rianalizza(COMMIT, self.cartella, finto()))

    def test_non_rilancia_se_non_si_puo(self):
        for caso in (finto(stato="in_progress"), finto(elenco=1), finto(testo="[]"), finto(testo="rotto"), finto(rilancio=1)):
            self.assertIsNone(s.rianalizza(COMMIT, self.cartella, caso))
        self.assertFalse((self.cartella / "runs" / s.RICHIESTE).exists())

    def test_il_giro_di_promozione_chiede_la_rianalisi(self):
        esito = f"promozione NON fatta, main resta com'è: {s.NON_ANALIZZATO} abcdef01 di sviluppo"
        with mock.patch.object(promozione_giro, "ramo_base", return_value="sviluppo"), \
                mock.patch.object(promozione_giro, "main_ha_lavoro_non_in_sviluppo", return_value=False):
            righe = promozione_giro.passo(self.cartella, ora=10_000.0, promuovi_fn=lambda **_: esito, esegui=finto())
        self.assertTrue(any("rilanciata" in riga for riga in righe), righe)
        with mock.patch.object(promozione_giro, "ramo_base", return_value="sviluppo"), \
                mock.patch.object(promozione_giro, "main_ha_lavoro_non_in_sviluppo", return_value=False):
            dopo = promozione_giro.passo(self.cartella, ora=20_000.0, promuovi_fn=lambda **_: esito, esegui=finto())
        self.assertEqual(dopo, [f"promozione: {esito}"])


if __name__ == "__main__":
    unittest.main()
