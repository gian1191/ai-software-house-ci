"""Promozione ferma perché Sonar non ha analizzato sviluppo: la CI si rilancia una volta, da sola."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.senza_chiave_sonar import setUpModule  # noqa: F401
from tools import promozione_giro
from tools import sonar_copertura as s

COMMIT = "abcdef0123456789"


def finto(stato="completed", elenco=0, rilancio=0, testo=None, chiamate=None, richiesta=None):
    def esegui(cmd, **_):
        if chiamate is not None:
            chiamate.append(cmd)
        if cmd[:2] == ["git", "rev-parse"]:
            return subprocess.CompletedProcess(cmd, 0, COMMIT + "\n", "")
        if cmd[:3] == ["gh", "run", "list"]:
            uscita = testo if testo is not None else json.dumps([{"databaseId": 9, "status": stato}])
            return subprocess.CompletedProcess(cmd, elenco, uscita, "")
        if cmd[:3] == ["gh", "pr", "view"]:
            return subprocess.CompletedProcess(cmd, 0 if richiesta is not None else 1, richiesta or "", "")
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

    def test_guarda_il_giro_pull_request_mai_il_push(self):
        chiamate: list = []
        s.rianalizza(COMMIT, self.cartella, finto(chiamate=chiamate))
        elenco = next(c for c in chiamate if c[:3] == ["gh", "run", "list"])
        self.assertEqual(elenco[elenco.index("--event") + 1], "pull_request")
        self.assertNotIn("push", elenco)

    def test_senza_giro_e_con_conflitti_lo_dice_senza_rilanciare(self):
        for richiesta in ('{"mergeable": "CONFLICTING", "mergeStateStatus": "DIRTY"}', '{"mergeStateStatus": "DIRTY"}'):
            chiamate: list = []
            frase = s.rianalizza(COMMIT, self.cartella, finto(testo="[]", richiesta=richiesta, chiamate=chiamate))
            self.assertIn("conflitti", frase or "")
            self.assertFalse(any(c[:3] == ["gh", "run", "rerun"] for c in chiamate))
        self.assertFalse((self.cartella / "runs" / s.RICHIESTE).exists())

    def test_senza_giro_e_senza_conflitti_non_dice_niente(self):
        sana = '{"mergeable": "MERGEABLE", "mergeStateStatus": "CLEAN"}'
        for caso in (finto(testo="[]", richiesta=sana), finto(testo="[]"), finto(testo="[]", richiesta="rotto")):
            self.assertIsNone(s.rianalizza(COMMIT, self.cartella, caso))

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
