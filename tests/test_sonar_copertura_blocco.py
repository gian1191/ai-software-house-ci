import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import requests

from tools import sonar_copertura as sc


def misure(da_coprire, scoperte):
    return {"component": {"measures": [{"metric": "lines_to_cover", "value": str(da_coprire)},
                                       {"metric": "uncovered_lines", "value": str(scoperte)}]}}


class Risposta:
    def __init__(self, dati):
        self.dati = dati

    def raise_for_status(self):
        pass

    def json(self):
        return self.dati


class Lettura(unittest.TestCase):
    def test_stessa_precisione_mostrata_non_blocca(self):
        self.assertIsNone(sc.confronto(99.996, 99.998, "sviluppo"))
        self.assertIn("più bassa", sc.confronto(99.98, 99.998, "sviluppo"))

    def test_calcola_la_percentuale_dalle_righe(self):
        with mock.patch.object(sc.requests, "get", return_value=Risposta(misure(1000, 100))):
            self.assertAlmostEqual(sc.copertura("t", branch="main"), 90.0)

    def test_senza_misura_blocca(self):
        with mock.patch.object(sc.requests, "get", return_value=Risposta({"component": {"measures": []}})):
            with self.assertRaises(sc.CoperturaNonLetta):
                sc.copertura("t", branch="main")

    def test_sonar_muto_blocca(self):
        with mock.patch.object(sc.requests, "get", side_effect=requests.ConnectionError("giu")):
            with self.assertRaises(sc.CoperturaNonLetta) as e:
                sc.copertura("t", branch="main")
        self.assertIn("non risponde", str(e.exception))

    def test_numeri_strani_bloccano(self):
        dati = {"component": {"measures": [{"metric": "lines_to_cover", "value": "abc"}]}}
        with mock.patch.object(sc.requests, "get", return_value=Risposta(dati)):
            with self.assertRaises(sc.CoperturaNonLetta):
                sc.copertura("t", branch="main")

    def test_token_mancante_blocca(self):
        with mock.patch.dict(os.environ, {"SONAR_TOKEN": ""}), mock.patch.object(sc, "_token_dal_foglio", return_value=""):
            with self.assertRaises(sc.CoperturaNonLetta) as e:
                sc.carica_token()
        self.assertIn("SONAR_TOKEN", str(e.exception))

    def test_token_presente(self):
        with mock.patch.dict(os.environ, {"SONAR_TOKEN": " abc "}), mock.patch.object(sc, "_token_dal_foglio", return_value=""):
            self.assertEqual(sc.carica_token(), "abc")


class Confronto(unittest.TestCase):
    def test_uguale_passa(self):
        self.assertIsNone(sc.confronto(92.6, 92.6, "sviluppo"))

    def test_piu_alta_passa(self):
        self.assertIsNone(sc.confronto(93.0, 92.6, "sviluppo"))

    def test_piu_bassa_blocca_con_tolleranza_zero(self):
        self.assertIn("più bassa", sc.confronto(92.59, 92.6, "sviluppo"))

    def test_tolleranza_esplicita(self):
        self.assertIsNone(sc.confronto(92.5, 92.6, "sviluppo", tolleranza=0.2))


class Promozione(unittest.TestCase):
    def test_senza_token_blocca(self):
        with mock.patch.object(sc, "carica_token", side_effect=sc.CoperturaNonLetta("manca SONAR_TOKEN")):
            self.assertIn("SONAR_TOKEN", sc.motivo_promozione("a" * 40))

    def test_senza_pr_riprova(self):
        with mock.patch.object(sc, "pr_sviluppo", return_value=None):
            self.assertIn("non ha la PR", sc.motivo_promozione("a" * 40, token="t"))

    def test_commit_non_ancora_analizzato(self):
        with mock.patch.object(sc, "pr_sviluppo", return_value=("5", "b" * 40)):
            self.assertIn("non ha ancora analizzato", sc.motivo_promozione("a" * 40, token="t"))

    def test_copertura_sotto_main_blocca(self):
        valori = {"pullRequest": 91.0, "branch": 92.6}
        with mock.patch.object(sc, "pr_sviluppo", return_value=("5", "a" * 40)), \
                mock.patch.object(sc, "copertura", side_effect=lambda t, **k: next(iter(valori.values())) if "pullRequest" in k else 92.6), \
                mock.patch.object(sc, "nuovi_problemi", return_value=None), \
                mock.patch.object(sc, "righe_scoperte", return_value=None):
            self.assertIn("più bassa", sc.motivo_promozione("a" * 40, token="t"))

    def test_copertura_uguale_passa(self):
        with mock.patch.object(sc, "pr_sviluppo", return_value=("5", "a" * 40)), \
                mock.patch.object(sc, "copertura", return_value=92.6), mock.patch.object(sc, "nuovi_problemi", return_value=None), \
                mock.patch.object(sc, "righe_scoperte", return_value=None):
            self.assertIsNone(sc.motivo_promozione("a" * 40, token="t"))

    def test_trova_la_pr_di_sviluppo(self):
        dati = {"pullRequests": [{"key": "9", "branch": "altro", "base": "main"},
                                 {"key": "651", "branch": "sviluppo", "base": "main", "commit": {"sha": "abc"}}]}
        with mock.patch.object(sc.requests, "get", return_value=Risposta(dati)):
            self.assertEqual(sc.pr_sviluppo("t"), ("651", "abc"))

    def test_nessuna_pr_di_sviluppo(self):
        with mock.patch.object(sc.requests, "get", return_value=Risposta({"pullRequests": []})):
            self.assertIsNone(sc.pr_sviluppo("t"))


class Land(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.radice = Path(cartella.name)
        finta = mock.patch.object(sc, "CASA", self.radice / "work" / "tema")
        finta.start()
        self.addCleanup(finta.stop)

    def test_senza_token_blocca(self):
        with mock.patch.object(sc, "carica_token", side_effect=sc.CoperturaNonLetta("manca SONAR_TOKEN")):
            self.assertIn("SONAR_TOKEN", sc.motivo_land(Path("."), "origin/main"))

    def test_file_senza_test_blocca(self):
        with mock.patch.object(sc, "copertura", return_value=92.6), mock.patch.object(sc, "senza_test", return_value=["tools/x.py"]):
            self.assertIn("tools/x.py", sc.motivo_land(Path("."), "origin/main", token="t"))

    def test_sviluppo_sotto_main_blocca(self):
        with mock.patch.object(sc, "senza_test", return_value=[]), mock.patch.object(sc, "pr_sviluppo", return_value=("5", "a")), \
                mock.patch.object(sc, "copertura", side_effect=lambda t, **k: 90.0 if "pullRequest" in k else 92.6), \
                mock.patch.object(sc, "nuovi_problemi", return_value=None), \
                mock.patch.object(sc.test_mirati, "file_cambiati", return_value=["tools/x.py"]):
            self.assertIn("più bassa", sc.motivo_land(Path("."), "origin/main", token="t"))

    def test_correzione_lascia_passare_ma_legge_sonar(self):
        with mock.patch.object(sc, "copertura", return_value=92.6), mock.patch.object(sc, "senza_test", return_value=["tools/x.py"]):
            self.assertIsNone(sc.motivo_land(Path("."), "origin/main", correzione=True, token="t"))
        registro = (self.radice / "runs" / "land-forzati.log").read_text(encoding="utf-8")
        self.assertIn("SONAR_CORREZIONE=1", registro)
        self.assertIn("tools/x.py", registro)

    def test_tutto_a_posto(self):
        with mock.patch.object(sc, "copertura", return_value=92.6), mock.patch.object(sc, "senza_test", return_value=[]), \
                mock.patch.object(sc, "pr_sviluppo", return_value=None):
            self.assertIsNone(sc.motivo_land(Path("."), "origin/main", token="t"))

    def test_sonar_muto_durante_land_blocca(self):
        with mock.patch.object(sc, "copertura", side_effect=sc.CoperturaNonLetta("Sonar non risponde")):
            self.assertIn("non risponde", sc.motivo_land(Path("."), "origin/main", token="t"))


class Sicurezza(unittest.TestCase):
    def setUp(self):
        registro = mock.patch.object(sc, "registra_passaggio")
        self.registro = registro.start()
        self.addCleanup(registro.stop)

    def chiedi(self, quante, punti):
        return lambda t, percorso, **k: {"total": quante} if percorso == "issues/search" else {"paging": {"total": punti}}

    def test_pulita_passa(self):
        with mock.patch.object(sc, "_chiedi", side_effect=self.chiedi(0, 0)):
            self.assertIsNone(sc.nuovi_problemi("t", "5"))

    def test_segnalazione_o_punto_bloccano(self):
        for quante, punti in ((1, 0), (0, 1)):
            with mock.patch.object(sc, "_chiedi", side_effect=self.chiedi(quante, punti)):
                self.assertIn("segnalazioni nuove", sc.nuovi_problemi("t", "5"))

    def test_dice_file_riga_e_regola(self):
        voci = [{"component": "p:tools/a.py", "line": 24, "rule": "python:S8786"}, {"component": "p:b.py", "rule": "python:S1"}]
        def chiedi(t, percorso, **k):
            return {"total": 2, "issues": voci} if percorso == "issues/search" else {"paging": {"total": 0}}
        with mock.patch.object(sc, "_chiedi", side_effect=chiedi):
            testo = sc.nuovi_problemi("t", "5")
        self.assertIn("tools/a.py:24 python:S8786", testo)
        self.assertIn("b.py:? python:S1", testo)
        self.assertEqual(sc._dove([{"x": 1}]), "")

    def test_risposta_strana_blocca(self):
        with mock.patch.object(sc, "_chiedi", return_value={}):
            with self.assertRaises(sc.CoperturaNonLetta):
                sc.nuovi_problemi("t", "5")

    def test_una_correzione_con_test_passa_il_land(self):
        with mock.patch.object(sc, "copertura", return_value=92.6), mock.patch.object(sc, "senza_test", return_value=[]), \
                mock.patch.object(sc, "pr_sviluppo", return_value=("5", "a")), \
                mock.patch.object(sc, "nuovi_problemi", return_value="1 segnalazione"), \
                mock.patch.object(sc.test_mirati, "file_cambiati", return_value=["tests/test_x.py"]):
            self.assertIsNone(sc.motivo_land(Path("."), "origin/main", token="t"))


class SenzaTest(unittest.TestCase):
    def test_trova_solo_i_file_senza_prove(self):
        with tempfile.TemporaryDirectory() as t:
            cartella = Path(t)
            (cartella / "tools").mkdir()
            (cartella / "tests").mkdir()
            (cartella / "tools" / "con_prove.py").write_text("x = 1\n", encoding="utf-8")
            (cartella / "tools" / "senza_prove.py").write_text("x = 1\n", encoding="utf-8")
            (cartella / "tests" / "test_a.py").write_text("from tools import con_prove\n", encoding="utf-8")
            cambiati = ["tools/con_prove.py", "tools/senza_prove.py", "tests/test_a.py", "docs/a.md", "tools/cancellato.py"]
            with mock.patch.object(sc.test_mirati, "file_cambiati", return_value=cambiati):
                self.assertEqual(sc.senza_test(cartella, "origin/main"), ["tools/senza_prove.py"])


class Principale(unittest.TestCase):
    def test_uso_sbagliato(self):
        self.assertEqual(sc.main([]), 2)

    def test_land_bloccato(self):
        with mock.patch.object(sc, "motivo_land", return_value="Sonar non risponde"):
            self.assertEqual(sc.main(["land"]), 1)

    def test_land_passa(self):
        with mock.patch.object(sc, "motivo_land", return_value=None), \
                mock.patch.object(sc, "motivo_righe_nuove", return_value=None), \
                mock.patch.object(sc, "come_la_pubblicazione", return_value=None):
            self.assertEqual(sc.main(["land", "origin/sviluppo"]), 0)

    def test_land_prova_anche_come_la_pubblicazione(self):
        # G25: nel land, dopo le righe nuove, la stessa prova della pubblicazione con la base del land
        with mock.patch.object(sc, "motivo_land", return_value=None), \
                mock.patch.object(sc, "motivo_righe_nuove", return_value=None), \
                mock.patch.object(sc.promozione_verifica, "come_la_pubblicazione",
                                  return_value="fallirebbe quando la casa pubblica") as prova:
            self.assertEqual(sc.main(["land", "origin/sviluppo"]), 1)
        prova.assert_called_once_with(Path.cwd(), main="origin/sviluppo")

    def test_promozione(self):
        # Git qui è finto, e si finge nel punto dove la misura lo chiama: prima di lanciarlo la casa gli fa altre domande (G74h).
        with mock.patch.object(sc, "motivo_promozione", return_value="più bassa") as motivo, \
                mock.patch.object(sc.workspace, "lancia_git", return_value=mock.Mock(stdout="a" * 40 + "\n")) as git:
            self.assertEqual(sc.main(["promozione"]), 1)
        git.assert_called_once_with(Path.cwd(), "rev-parse", "origin/sviluppo", text=True)
        motivo.assert_called_once_with("a" * 40)


if __name__ == "__main__":
    unittest.main()
