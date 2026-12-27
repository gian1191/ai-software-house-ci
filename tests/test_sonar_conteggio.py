import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import requests

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from tools import promozione_giro, promozione_pubblica, sonar_conteggio as sc, sonar_segnalazioni  # noqa: E402
from tools.sonar_conteggio import peggiorato  # noqa: E402

FINTO = "finto"


def segnalazione(chiave="K1", tipo="VULNERABILITY", file="tools/visual_office.py", **altro):
    return {"key": chiave, "type": tipo, "rule": "pythonsecurity:S2083", "component": f"progetto:{file}", "line": 330,
            "message": "Un nome che arriva da fuori diventa un percorso.", **altro}


class TestSonarConteggio(unittest.TestCase):
    def test_numero_che_sale_e_peggiorato(self):
        self.assertTrue(peggiorato(8, 14))

    def test_numero_uguale_o_che_scende_non_e_peggiorato(self):
        self.assertFalse(peggiorato(14, 14))
        self.assertFalse(peggiorato(14, 3))


class SonarFinto:
    """Risponde a `requests.get` con le segnalazioni aperte su main, a pagine come quello vero."""

    def __init__(self, *segnalazioni, rotto=False):
        self.segnalazioni, self.rotto, self.chieste = list(segnalazioni), rotto, []

    def get(self, indirizzo, params=None, **_):
        self.chieste.append(params)
        if self.rotto:
            raise requests.ConnectionError("Sonar non risponde")
        inizio = (params["p"] - 1) * params["ps"]
        risposta = mock.Mock()
        risposta.json.return_value = {"paging": {"total": len(self.segnalazioni)},
                                      "issues": self.segnalazioni[inizio:inizio + params["ps"]]}
        return risposta


class AvvisoSicurezzaTest(unittest.TestCase):
    """S28: una segnalazione di sicurezza aperta su main, anche vecchia, fa partire un avviso. Uno solo."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.casa = Path(d.name)
        (self.casa / "runs").mkdir()
        self.avvisi: list[tuple[str, str]] = []
        for toppa in (mock.patch.dict("os.environ", {"SONAR_TOKEN": FINTO, "PROMOZIONE_VERIFICA_PUBBLICA": "1",
                                                     "CONTROLLI_PUBBLICI": "1"}),
                      mock.patch.object(sc.notifica_esito, "manda", self.manda)):
            toppa.start()
            self.addCleanup(toppa.stop)

    def manda(self, titolo, testo):
        self.avvisi.append((titolo, testo))
        return True

    def giro(self, sonar, adesso=1000.0):
        with mock.patch.object(sc.requests, "get", sonar.get):
            return sc.avvisa_sicurezza(self.casa, adesso)

    def rapporti(self):
        return [p.read_text(encoding="utf-8") for p in sorted((self.casa / "runs").glob("sonar-segnalazioni-*.txt"))]

    def test_una_segnalazione_un_avviso_solo(self):
        sonar = SonarFinto(segnalazione())
        for ora in (1000.0, 1600.0, 2200.0):
            righe = self.giro(sonar, ora)
            self.assertIn("1 segnalazione di sicurezza aperta", righe[0])
        self.assertEqual(len(self.avvisi), 1)
        titolo, testo = self.avvisi[0]
        self.assertIn("tools/visual_office.py", titolo)
        self.assertIn("pythonsecurity:S2083", testo)
        self.assertIn("\nTu: ", testo)
        self.assertEqual(len(self.rapporti()), 1)
        self.assertIn("tools/visual_office.py:330 pythonsecurity:S2083", self.rapporti()[0])

    def test_legge_main_della_copia_pubblica(self):
        sonar = SonarFinto()
        self.assertEqual(self.giro(sonar), [])
        self.assertEqual(sonar.chieste[0]["componentKeys"], promozione_pubblica.PROGETTO)
        self.assertEqual((sonar.chieste[0]["branch"], sonar.chieste[0]["resolved"]), ("main", "false"))
        self.assertEqual((self.avvisi, self.rapporti()), ([], []))

    def test_una_seconda_segnalazione_ha_il_suo_avviso(self):
        self.giro(SonarFinto(segnalazione()))
        self.giro(SonarFinto(segnalazione(), segnalazione("K2", file="tools/revisione_firma.py")))
        self.assertEqual([t.count("revisione_firma") for t, _ in self.avvisi], [0, 1])

    def test_conta_solo_la_sicurezza(self):
        nuova_forma = segnalazione("K3", "CODE_SMELL", impacts=[{"softwareQuality": "SECURITY", "severity": "BLOCKER"}])
        altra = segnalazione("K4", "CODE_SMELL", impacts=[{"softwareQuality": "MAINTAINABILITY"}])
        self.giro(SonarFinto(segnalazione("K5", "BUG"), altra, nuova_forma))
        self.assertEqual(len(self.avvisi), 1)

    def test_le_legge_tutte_anche_se_sono_su_piu_pagine(self):
        sonar = SonarFinto(*(segnalazione(f"B{n}", "BUG") for n in range(sc.PAGINA)), segnalazione())
        self.giro(sonar)
        self.assertEqual((len(sonar.chieste), len(self.avvisi)), (2, 1))

    def test_non_mette_il_blocco_se_no_la_correzione_non_entra(self):
        self.giro(SonarFinto(segnalazione()))
        self.assertFalse((self.casa / "runs" / "sonar-blocco.txt").exists())

    def test_avviso_non_partito_si_riprova(self):
        with mock.patch.object(sc.notifica_esito, "manda", return_value=False):
            self.giro(SonarFinto(segnalazione()))
        self.giro(SonarFinto(segnalazione()))
        self.assertEqual(len(self.avvisi), 1)

    def test_sonar_muto_lo_dice_e_non_ferma_il_giro(self):
        righe = self.giro(SonarFinto(rotto=True))
        self.assertIn("non letta", righe[0])
        self.assertEqual(self.avvisi, [])

    def test_risposta_che_non_si_capisce_lo_dice(self):
        risposta = mock.Mock()
        risposta.json.return_value = {"errors": []}
        with mock.patch.object(sc.requests, "get", return_value=risposta):
            self.assertIn("non letta", sc.avvisa_sicurezza(self.casa)[0])

    def test_senza_chiave_non_chiede_niente(self):
        sonar = SonarFinto(segnalazione())
        with mock.patch.dict("os.environ", {"SONAR_TOKEN": ""}):
            self.assertEqual(self.giro(sonar), [])
        self.assertEqual(sonar.chieste, [])

    def test_rapporto_che_non_si_scrive_non_ferma_l_avviso(self):
        with mock.patch.object(sonar_segnalazioni, "_scegli", side_effect=PermissionError("no")):
            self.giro(SonarFinto(segnalazione()))
        self.assertEqual(len(self.avvisi), 1)

    def passo(self, sonar, ora, esito="promosso in main: abc", base="sviluppo"):
        with mock.patch.object(sc.requests, "get", sonar.get), \
                mock.patch.object(promozione_giro, "ramo_base", return_value=base), \
                mock.patch.object(promozione_giro, "main_ha_lavoro_non_in_sviluppo", return_value=False), \
                mock.patch("tools.promozione_allinea.porta_main_in_sviluppo", return_value="allineato"):
            return promozione_giro.passo(self.casa, ora=ora, promuovi_fn=lambda **_: esito)

    def test_il_giro_della_promozione_avvisa_una_volta_sola(self):
        sonar = SonarFinto(segnalazione())
        righe = self.passo(sonar, 10_000.0)
        self.assertIn("promosso in main", righe[0])
        self.assertIn("segnalazione di sicurezza aperta", righe[-1])
        self.passo(sonar, 20_000.0, esito="niente da promuovere")
        self.assertEqual(len(self.avvisi), 1)

    def test_il_giro_legge_anche_quando_non_c_e_niente_da_promuovere(self):
        self.passo(SonarFinto(), 10_000.0)
        self.passo(SonarFinto(segnalazione()), 10_100.0)  # analisi di main arrivata dopo la promozione
        self.assertEqual(len(self.avvisi), 1)

    def test_con_main_come_ramo_base_il_giro_resta_spento(self):
        sonar = SonarFinto(segnalazione())
        self.assertEqual(self.passo(sonar, 10_000.0, base="main"), [])
        self.assertEqual(sonar.chieste, [])

    def test_a_mano_elenca_e_non_avvisa(self):
        for sonar, atteso, parole in ((SonarFinto(segnalazione()), 1, "tools/visual_office.py:330"),
                                      (SonarFinto(), 0, "0 segnalazioni di sicurezza aperte")):
            uscita = io.StringIO()
            with mock.patch.object(sc.requests, "get", sonar.get), mock.patch.object(sc, "load_dotenv"), redirect_stdout(uscita):
                self.assertEqual(sc.main(["sicurezza"]), atteso)
            self.assertIn(parole, uscita.getvalue())
        self.assertEqual(self.avvisi, [])

    def test_a_mano_se_sonar_e_muto_o_manca_la_chiave_lo_dice(self):
        for toppa in (mock.patch.object(sc.requests, "get", SonarFinto(rotto=True).get),
                      mock.patch.object(sc.sonar_copertura, "carica_token", side_effect=sc.sonar_copertura.CoperturaNonLetta("manca"))):
            uscita = io.StringIO()
            with toppa, mock.patch.object(sc, "load_dotenv"), redirect_stdout(uscita):
                self.assertEqual(sc.main(["sicurezza"]), 1)
            self.assertIn("non letta", uscita.getvalue())

    def test_il_registro_ricorda_la_chiave_della_segnalazione(self):
        self.giro(SonarFinto(segnalazione()))
        self.assertEqual(list(json.loads((self.casa / "runs" / sc.AVVISATE).read_text(encoding="utf-8"))), ["K1"])


if __name__ == "__main__":
    unittest.main()
