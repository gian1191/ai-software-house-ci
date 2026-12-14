"""Simulazione: le Actions del repo privato sono spente. Con l'interruttore acceso nessuna lettura le deve toccare."""
import json
import unittest
from types import SimpleNamespace
from unittest import mock

from tools import ci_verde, controlli_pubblici as cp, copia_accesa, pr_bozze_ferme, sonar_main, sviluppo_rosso, verde_ufficiale as v

COPIA = cp.REPO_COPIA
SHA = "ab" * 20  # lo sha del ramo sviluppo della copia, nelle prove (K10: contano solo i giri su questo commit)


def acceso(valore="1"):
    return mock.patch.dict("os.environ", {"CONTROLLI_PUBBLICI": valore})


def gh_copia_soltanto(risposte):
    """Un gh finto: risponde solo se la chiamata nomina la copia; ogni altra lettura delle Actions private fallisce."""
    viste = []

    def esegui(comando, **opzioni):
        viste.append(list(comando))
        if comando[:3] == ["git", "ls-remote", v.URL_COPIA]:
            return SimpleNamespace(returncode=0, stdout=f"{SHA}\trefs/heads/sviluppo\n")
        if comando[1] == "api" and f"repos/{COPIA}/actions/runs" in comando:  # K10: i giri della copia, con la testa
            testo = risposte.get("run list", "[]")
            try:
                giri = json.loads(testo)
            except ValueError:
                return SimpleNamespace(returncode=0, stdout=testo)
            if isinstance(giri, list):
                testo = json.dumps([dict(g, testa=COPIA) if isinstance(g, dict) else g for g in giri])
            return SimpleNamespace(returncode=0, stdout=testo)
        if "-R" in comando and COPIA in comando:
            chiave = " ".join(comando[1:3])
            return SimpleNamespace(returncode=0, stdout=risposte.get(chiave, "[]"))
        if comando[1:3] in (["run", "list"], ["run", "view"], ["pr", "checks"]):
            raise AssertionError(f"letta la CI privata: {comando}")
        return SimpleNamespace(returncode=1, stdout="")
    esegui.viste = viste
    return esegui


class FonteUnicaTest(unittest.TestCase):
    def test_sorgente_e_progetto_sono_della_copia(self):
        with acceso():
            opzioni, evento, progetto = v.sorgente()
        self.assertEqual((opzioni, evento), (["-R", COPIA], "pull_request"))
        self.assertEqual(progetto, cp.PROGETTO)

    def test_giri_letti_solo_dalla_copia(self):
        esegui = gh_copia_soltanto({"run list": json.dumps([{"databaseId": 1, "headSha": SHA, "status": "completed", "conclusion": "success"}])})
        with acceso():
            self.assertEqual(v.giri_ci("sviluppo", esegui)[0]["databaseId"], 1)

    def test_giri_con_risposte_rotte_sono_vuoti(self):
        for testo in ("", "non json", "{}", "null"):
            esegui = gh_copia_soltanto({"run list": testo})
            with acceso():
                self.assertEqual(v.giri_ci("sviluppo", esegui), [])

    def test_verde_stati_estremi(self):
        mai = mock.Mock(side_effect=AssertionError("CI privata letta"))
        casi = {cp.VERDE: ci_verde.VERDE, cp.ROSSO: ci_verde.ROSSO, cp.ATTESA: ci_verde.IN_CORSO,
                cp.FERMO: ci_verde.SCONOSCIUTO, "stato mai visto": ci_verde.SCONOSCIUTO}
        for stato, atteso in casi.items():
            with acceso():
                self.assertEqual(v.verde("main", mai, lambda b, s=stato: cp.Esito(s, ""), mai), atteso)

    def test_spento_il_privato_funziona_come_prima(self):
        finto = SimpleNamespace(returncode=0, stdout="a" * 40)
        with acceso("0"):
            self.assertEqual(v.sorgente()[0], [])
            self.assertEqual(v.verde("sviluppo", lambda *a, **k: finto, stato=lambda c: ci_verde.VERDE), ci_verde.VERDE)

    def test_interruttore_vuoto_o_strano_vale_spento(self):
        for valore in ("", "2", "si", " 0 "):
            with acceso(valore):
                self.assertFalse(cp.attivi())
        with acceso(" 1\n"):
            self.assertTrue(cp.attivi())


class PrDallaCopiaTest(unittest.TestCase):
    PR = {"headRefName": "ai-house/x", "isDraft": True, "updatedAt": "2020-01-01T00:00:00Z",
          "statusCheckRollup": [{"conclusion": "FAILURE"}]}

    def test_esiti_della_pr_vengono_dalla_copia(self):
        esegui = gh_copia_soltanto({"pr list": json.dumps([{"statusCheckRollup": [{"conclusion": "SUCCESS"}]}])})
        with acceso():
            self.assertEqual(v.esiti_pr(self.PR, esegui), ["SUCCESS"])
            self.assertFalse(pr_bozze_ferme.sonar_rosso(self.PR, esegui))

    def test_copia_rossa_conta_rosso(self):
        esegui = gh_copia_soltanto({"pr list": json.dumps([{"statusCheckRollup": [{"conclusion": "FAILURE"}]}])})
        with acceso():
            self.assertTrue(pr_bozze_ferme.sonar_rosso(self.PR, esegui))

    def test_copia_senza_controlli_finiti_non_conta_rosso(self):  # B12: «non ha finito» è «non lo so», non rosso
        for dati in ([], [{"conclusion": None, "state": None}], [{"status": "QUEUED", "conclusion": ""}]):
            esegui = gh_copia_soltanto({"pr list": json.dumps([{"statusCheckRollup": dati}])})
            with acceso():
                self.assertFalse(pr_bozze_ferme.sonar_rosso(self.PR, esegui))

    def test_copia_muta_non_decide_niente(self):
        for testo in ("", "rotto", "[]", "[{}]"):
            esegui = gh_copia_soltanto({"pr list": testo})
            with acceso():
                self.assertIsNone(v.esiti_pr(self.PR, esegui))
                self.assertFalse(pr_bozze_ferme.sonar_rosso(self.PR, esegui))

    def test_gh_che_manca_non_rompe(self):
        def senza_gh(*a, **k):
            raise OSError("gh non c'è")
        with acceso():
            self.assertIsNone(v.esiti_pr(self.PR, senza_gh))


class SonarSullaCopiaTest(unittest.TestCase):
    def test_progetto_sonar_della_copia_con_interruttore_acceso(self):
        with acceso():
            self.assertEqual(copia_accesa.progetto_sonar(cp.CASA, "privato"), cp.PROGETTO)
            self.assertEqual(sonar_main.progetto(), cp.PROGETTO)
        with acceso("0"):
            self.assertEqual(copia_accesa.progetto_sonar(cp.CASA, "privato"), "privato")


class SviluppoRossoDallaCopiaTest(unittest.TestCase):
    def test_giro_rosso_letto_solo_dalla_copia(self):
        rosso = json.dumps([{"databaseId": 9, "headSha": SHA, "status": "completed", "conclusion": "failure"}])
        with acceso():
            self.assertEqual(sviluppo_rosso.giro_rosso(gh_copia_soltanto({"run list": rosso}))["databaseId"], 9)

    def test_giro_in_corso_cancellato_o_verde_non_fa_ordini(self):
        casi = [{"status": "in_progress", "conclusion": None}, {"status": "completed", "conclusion": "success"},
                {"status": "completed", "conclusion": "cancelled"}]
        for caso in casi:
            giri = json.dumps([{"databaseId": 1, "headSha": SHA, **caso}])
            with acceso():
                self.assertIsNone(sviluppo_rosso.giro_rosso(gh_copia_soltanto({"run list": giri})))

    def test_nessun_giro_o_copia_che_non_risponde(self):
        with acceso():
            self.assertIsNone(sviluppo_rosso.giro_rosso(gh_copia_soltanto({})))
            self.assertIsNone(sviluppo_rosso.giro_rosso(gh_copia_soltanto({"run list": "xx"})))


if __name__ == "__main__":
    unittest.main()
