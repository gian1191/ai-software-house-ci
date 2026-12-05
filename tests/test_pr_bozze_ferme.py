import unittest
from unittest import mock
from datetime import datetime, timezone
from types import SimpleNamespace

from tools import pr_bozze_ferme, pr_superate, pr_superate_giro

_SPENTO = mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": "0"})  # non dipende da runs/ del Mac


def setUpModule():
    _SPENTO.start()


def tearDownModule():
    _SPENTO.stop()


ADESSO = datetime(2026, 11, 24, 12, 0, tzinfo=timezone.utc)
VECCHIA = "2026-11-22T18:00:00Z"
ROSSO = [{"name": "SonarCloud Code Analysis", "conclusion": "FAILURE"}]
VERDE = [{"name": "SonarCloud Code Analysis", "conclusion": "SUCCESS"}]


def pr(numero, **extra):
    return {"number": numero, "headRefName": f"ai-house/r{numero}", "body": f"Ordine: non indicato · ramo: ai-house/r{numero}\n\nStesso testo di partenza",
            "isDraft": False, "updatedAt": VECCHIA, "statusCheckRollup": VERDE, **extra}


class BozzaFermaTest(unittest.TestCase):
    def test_bozza_vecchia_con_sonar_rosso(self):
        self.assertIn("24 ore", pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True, statusCheckRollup=ROSSO), ADESSO))

    def test_senza_esito_conta_come_rosso(self):
        self.assertTrue(pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True, statusCheckRollup=[]), ADESSO))

    def test_non_si_chiude(self):
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr(1, statusCheckRollup=ROSSO), ADESSO), "")  # non in bozza
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True), ADESSO), "")  # Sonar verde
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True, statusCheckRollup=ROSSO, updatedAt="2026-11-24T10:00:00Z"), ADESSO), "")  # recente

    def test_toglie_codice(self):
        def esegui(c, **o):
            return SimpleNamespace(returncode=0, stdout="18\t0\ttests/t.py\n29\t60\ttools/u.py\n5\t3\ttools/v.py\n")
        self.assertEqual(pr_bozze_ferme.toglie_codice("ai-house/x", "/c", esegui), ["tools/u.py"])


class SostituitaTest(unittest.TestCase):
    def test_ignora_la_riga_ordine_con_il_ramo(self):
        self.assertEqual(pr_superate.sostituita_da(pr(1), [pr(1), pr(2)]), 2)


class GiroTest(unittest.TestCase):
    def test_giro_chiude_la_bozza_e_segnala_chi_toglie_codice(self):
        elenco = [pr(5, isDraft=True, statusCheckRollup=ROSSO), pr(6, body="altro")]
        chiamati = []

        def esegui(c, **o):
            chiamati.append(c)
            if c[1] == "merge-tree":
                return SimpleNamespace(returncode=0, stdout="bbb\n")
            if c[1] == "rev-parse":
                return SimpleNamespace(returncode=0, stdout="aaa\n")
            if c[1] == "diff":
                return SimpleNamespace(returncode=0, stdout="29\t60\ttools/u.py\n" if c[-1].endswith("r6") else "")
            return SimpleNamespace(returncode=0, stdout="")
        righe = pr_superate_giro.giro(elenco, "/c", esegui=esegui)
        self.assertIn("PR 5 (ai-house/r5) si può chiudere: bozza ferma", righe[0])
        self.assertIn("PR 6 (ai-house/r6) da decidere", righe[1])
        self.assertFalse([c for c in chiamati if c[0] == "gh"])  # in prova non chiude niente


if __name__ == "__main__":
    unittest.main()
