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

    def test_senza_controlli_non_si_chiude(self):  # B12: nessun controllo vuol dire «non lo so», non «rosso»
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True, statusCheckRollup=[]), ADESSO), "")
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True, statusCheckRollup=None), ADESSO), "")

    def test_controllo_in_corso_non_si_chiude(self):  # B12: in coda o in corso l'esito è vuoto
        in_corso = [{"name": "SonarCloud Code Analysis", "status": "IN_PROGRESS", "conclusion": ""}]
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True, statusCheckRollup=in_corso), ADESSO), "")

    def test_controllo_in_attesa_non_si_chiude(self):  # B12: un controllo di stato in attesa dà PENDING
        in_attesa = [{"context": "SonarCloud", "state": "PENDING"}]
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True, statusCheckRollup=in_attesa), ADESSO), "")

    def test_esiti_che_non_sono_fallimenti_non_chiudono(self):
        for esito in ("QUEUED", "IN_PROGRESS", "EXPECTED", "PENDING", "", "STALE"):
            with self.subTest(esito=esito):
                self.assertFalse(pr_bozze_ferme.sonar_rosso(pr(1, statusCheckRollup=[{"conclusion": esito}])))

    def test_ogni_fallimento_vero_e_rosso(self):
        for esito in ("FAILURE", "ERROR", "CANCELLED", "TIMED_OUT", "ACTION_REQUIRED"):
            with self.subTest(esito=esito):
                self.assertTrue(pr_bozze_ferme.sonar_rosso(pr(1, statusCheckRollup=[{"conclusion": esito}])))
        self.assertTrue(pr_bozze_ferme.sonar_rosso(pr(1, statusCheckRollup=[{"state": "ERROR"}])))

    def test_un_fallimento_vero_conta_anche_con_altri_in_corso(self):
        misti = [{"conclusion": ""}, {"state": "PENDING"}, {"conclusion": "FAILURE"}, {"conclusion": "SUCCESS"}]
        self.assertIn("24 ore", pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True, statusCheckRollup=misti), ADESSO))

    def test_fonte_che_non_sa_non_e_rosso(self):
        with mock.patch.object(pr_bozze_ferme.verde_ufficiale, "esiti_pr", return_value=None):
            self.assertFalse(pr_bozze_ferme.sonar_rosso(pr(1, statusCheckRollup=ROSSO)))

    def test_ventiquattro_ore_esatte_si_chiude(self):  # confine: «da più di 24 ore» comincia a 24 ore esatte
        esatte = pr(1, isDraft=True, statusCheckRollup=ROSSO, updatedAt="2026-11-23T12:00:00Z")
        self.assertIn("24 ore", pr_bozze_ferme.bozza_ferma(esatte, ADESSO))
        quasi = pr(1, isDraft=True, statusCheckRollup=ROSSO, updatedAt="2026-11-23T12:00:01Z")
        self.assertEqual(pr_bozze_ferme.bozza_ferma(quasi, ADESSO), "")

    def test_data_illeggibile_non_si_chiude(self):
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True, statusCheckRollup=ROSSO, updatedAt="ieri"), ADESSO), "")

    def test_non_si_chiude(self):
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr(1, statusCheckRollup=ROSSO), ADESSO), "")  # non in bozza
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True), ADESSO), "")  # Sonar verde
        self.assertEqual(pr_bozze_ferme.bozza_ferma(pr(1, isDraft=True, statusCheckRollup=ROSSO, updatedAt="2026-11-24T10:00:00Z"), ADESSO), "")  # recente

    def test_toglie_codice(self):
        def esegui(c, **o):
            return SimpleNamespace(returncode=0, stdout="18\t0\ttests/t.py\n29\t60\ttools/u.py\n5\t3\ttools/v.py\n")
        self.assertEqual(pr_bozze_ferme.toglie_codice("ai-house/x", "/c", esegui), ["tools/u.py"])

    def test_toglie_quanto_aggiunge_non_si_segnala(self):  # confine: tolte uguali alle aggiunte
        def esegui(c, **o):
            return SimpleNamespace(returncode=0, stdout="40\t40\ttools/u.py\n40\t41\ttools/v.py\n0\t19\ttools/w.py\n"
                                                        "-\t-\timmagine.png\n")
        self.assertEqual(pr_bozze_ferme.toglie_codice("ai-house/x", "/c", esegui), ["tools/v.py"])

    def test_git_che_fallisce_non_segnala_niente(self):
        self.assertEqual(pr_bozze_ferme.toglie_codice("ai-house/x", "/c", lambda c, **o: SimpleNamespace(returncode=128, stdout="")), [])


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
