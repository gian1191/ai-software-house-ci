"""K15: la porta di sviluppo è stretta come quella di main. Basta un problema nuovo su Sonar per dire rosso.

Sonar è finto: risponde come l'API pubblica (elenco delle richieste, segnalazioni, punti di sicurezza, copertura del
codice nuovo). Le due porte di sviluppo (`controlli_pubblici` e `verde_per_unire`) devono chiamare la stessa funzione
della porta di main, `sonar_copertura.nuovi_problemi`: se una smette, queste prove diventano rosse.
"""
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tests import test_verde_per_unire as tv
from tools import controlli_pubblici as cp
from tools import promozione_pubblica, sonar_copertura, sonar_gate_condizioni, sonar_segnalazioni
from tools import verde_per_unire as vpu

ALBERO = "a" * 40
COMMIT = "b" * 40
CASA = Path(__file__).resolve().parent.parent
VERDE_SCRIPT = f"candidata: {COMMIT}\npr: 7\nCI della copia VERDE\n"
S1313 = [{"component": f"{promozione_pubblica.PROGETTO}:tools/pubblico_scanner.py", "line": 129,
          "rule": "python:S1313"}] * 4


class SonarFinto:
    """Risponde a `sonar_copertura._chiedi` come l'API di Sonar e ricorda su quale progetto è stato chiesto."""

    def __init__(self, gate="OK", segnalazioni=(), punti=0, nuova=None, commit=COMMIT, ramo=tv.GEMELLO, rotto=()):
        self.gate, self.segnalazioni, self.punti, self.nuova = gate, list(segnalazioni), punti, nuova
        self.commit, self.ramo, self.rotto = commit, ramo, rotto
        self.progetti: dict[str, str] = {}

    def __call__(self, token, percorso, **parametri):
        self.progetti[percorso] = sonar_copertura.PROGETTO
        if percorso in self.rotto:
            raise sonar_copertura.CoperturaNonLetta("Sonar non risponde (ConnectionError): non posso leggere")
        if percorso == "project_pull_requests/list":
            return {"pullRequests": [{"key": "7", "branch": self.ramo, "commit": {"sha": self.commit},
                                      "status": {"qualityGateStatus": self.gate}}]}
        if percorso == "issues/search":
            return {"total": len(self.segnalazioni), "issues": self.segnalazioni}
        if percorso == "hotspots/search":
            return {"paging": {"total": self.punti}}
        if percorso == "measures/component":
            misure = [] if self.nuova is None else [{"metric": "new_coverage", "value": str(self.nuova)}]
            return {"component": {"measures": misure}}
        raise AssertionError(f"domanda a Sonar non prevista: {percorso}")


def ci_verde(cmd, **_):
    return subprocess.CompletedProcess(cmd, 0, stdout=VERDE_SCRIPT, stderr="")


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        script = Path(d.name) / "sync.sh"
        script.write_text("")
        for toppa in (mock.patch.object(promozione_pubblica, "SCRIPT", script),
                      mock.patch.object(sonar_copertura, "carica_token", return_value="t")):
            toppa.start()
            self.addCleanup(toppa.stop)

    def sonar(self, **kw):
        finto = SonarFinto(**kw)
        toppa = mock.patch.object(sonar_copertura, "_chiedi", side_effect=finto)
        toppa.start()
        self.addCleanup(toppa.stop)
        return finto

    def esame(self):
        return cp.esame(ALBERO, "casa/X", ci_verde)

    def verde_per_unire(self):
        giro = {**tv.giro(), "head_sha": COMMIT}
        return tv.lancia(tv.gh(giri={"workflow_runs": [giro]}))


class LaPortaDiSviluppo(Base):
    def test_cancello_verde_e_zero_problemi_nuovi_e_verde(self):
        finto = self.sonar()
        self.assertEqual(self.esame(), cp.Esito(cp.VERDE, "CI della copia VERDE", 7, True))
        self.assertEqual(finto.progetti["issues/search"], promozione_pubblica.PROGETTO)  # si legge la copia

    def test_un_solo_problema_nuovo_e_rosso_anche_con_il_cancello_verde(self):
        self.sonar(segnalazioni=S1313[:1])
        esito = self.esame()
        self.assertEqual(esito.stato, cp.ROSSO)
        self.assertIn("1 problema nuovo", esito.motivo)
        self.assertIn("tools/pubblico_scanner.py:129 python:S1313", esito.motivo)

    def test_un_punto_di_sicurezza_da_rivedere_basta(self):
        self.sonar(punti=1)
        esito = self.esame()
        self.assertEqual(esito.stato, cp.ROSSO)
        self.assertIn("1 problema nuovo", esito.motivo)

    def test_copertura_del_codice_nuovo_bassa_e_rossa(self):
        self.sonar(nuova=80)
        esito = self.esame()
        self.assertEqual(esito.stato, cp.ROSSO)
        self.assertIn("copertura del codice nuovo è 80.0%", esito.motivo)

    def test_copertura_assente_vale_solo_il_resto(self):
        self.sonar(nuova=None)
        self.assertEqual(self.esame().stato, cp.VERDE)
        self.sonar(nuova=95)
        self.assertEqual(self.esame().stato, cp.VERDE)

    def test_cancello_rosso_resta_il_motivo_di_prima(self):
        self.sonar(gate="ERROR")
        esito = self.esame()
        self.assertEqual((esito.stato, esito.motivo), (cp.ROSSO, "il Quality Gate di Sonar sulla copia è ERROR"))

    def test_senza_l_analisi_di_quel_commit_si_aspetta(self):
        self.sonar(commit="d" * 40)
        self.assertEqual(self.esame().stato, cp.ATTESA)

    def test_sonar_che_non_risponde_e_non_letto_mai_zero(self):
        for rotto in ("issues/search", "hotspots/search", "measures/component"):
            with self.subTest(rotto):
                self.sonar(rotto=(rotto,))
                esito = self.esame()
                self.assertEqual(esito.stato, cp.FERMO)
                self.assertIn("Sonar non risponde", esito.motivo)

    def test_risposta_che_non_si_capisce_e_non_letto(self):
        with mock.patch.object(sonar_copertura, "_chiedi", return_value={"component": {"measures": [
                {"metric": "new_coverage", "value": "tanta"}]}}):
            with self.assertRaises(sonar_copertura.CoperturaNonLetta):
                sonar_copertura.copertura_nuova("t", "7")

    def test_copertura_nuova_letta_anche_dal_periodo(self):
        for misura in ({"metric": "new_coverage", "period": {"value": "71.5"}},
                       {"metric": "new_coverage", "periods": [{"index": 1, "value": "71.5"}]}):
            with self.subTest(misura), mock.patch.object(sonar_copertura, "_chiedi", return_value={
                    "component": {"measures": [{"metric": "altro", "value": "1"}, misura]}}):
                self.assertEqual(sonar_copertura.copertura_nuova("t", "7"), 71.5)
        with mock.patch.object(sonar_copertura, "_chiedi", return_value={"component": {"measures": [
                {"metric": "new_coverage"}]}}):
            self.assertIsNone(sonar_copertura.copertura_nuova("t", "7"))


class LeDuePorteUsanoLaStessaMisura(Base):
    """Aggiunta del 13/12: cancello verde e 4 segnalazioni S1313 → rosso in tutte e due le porte di sviluppo."""

    def test_quattro_segnalazioni_fermano_controlli_pubblici_e_verde_per_unire(self):
        self.sonar(segnalazioni=S1313)
        with mock.patch.object(sonar_copertura, "nuovi_problemi", wraps=sonar_copertura.nuovi_problemi) as misura:
            esito = self.esame()
            self.assertEqual(misura.call_count, 1, "controlli_pubblici non usa più la misura della porta di main")
            uscita, stampato = self.verde_per_unire()
            self.assertEqual(misura.call_count, 2, "verde_per_unire non usa più la misura della porta di main")
        self.assertEqual(esito.stato, cp.ROSSO)
        self.assertIn("4 problemi nuovi", esito.motivo)
        self.assertIn("tools/pubblico_scanner.py:129", esito.motivo)
        self.assertEqual(uscita, 1)
        self.assertTrue(stampato.startswith("no: "), stampato)
        self.assertIn("tools/pubblico_scanner.py:129 python:S1313", stampato)

    def test_la_frase_e_quella_della_porta_di_main(self):
        self.sonar(segnalazioni=S1313[:1])
        with sonar_copertura.su_progetto(promozione_pubblica.PROGETTO):
            di_main = sonar_copertura.nuovi_problemi("t", "7")
        self.assertIn(di_main.removeprefix("sviluppo"), self.esame().motivo)

    def test_verde_per_unire_pulito_dice_si(self):
        self.sonar()
        uscita, stampato = self.verde_per_unire()
        self.assertEqual(uscita, 0, stampato)

    def test_verde_per_unire_senza_l_analisi_del_giro_non_e_letto(self):
        self.sonar(commit="d" * 40)
        uscita, stampato = self.verde_per_unire()
        self.assertEqual(uscita, 2)
        self.assertIn("Sonar non letto", stampato)
        with mock.patch.object(sonar_copertura, "_chiedi", side_effect=AssertionError("non si chiede")):
            with self.assertRaises(sonar_copertura.CoperturaNonLetta):
                cp.problemi_del_ramo(tv.GEMELLO, "")

    def test_verde_per_unire_con_sonar_che_non_risponde_non_e_letto(self):
        self.sonar(rotto=("issues/search",))
        uscita, stampato = self.verde_per_unire()
        self.assertEqual(uscita, 2)
        self.assertIn("Sonar non letto", stampato)


class LaRegolaNelLaPortaDiMain(unittest.TestCase):
    def test_la_porta_di_main_usa_ancora_nuovi_problemi(self):
        with mock.patch.object(sonar_copertura, "copertura", return_value=95.0), \
                mock.patch.object(sonar_copertura, "nuovi_problemi", return_value="sviluppo porta 1 problema nuovo") \
                as misura:
            motivo = sonar_copertura.peggioramenti("t", "5", 95.0)
        misura.assert_called_once_with("t", "5")
        self.assertIn("1 problema nuovo", motivo)


class IlFileIgnoraSiScriveNelRegistro(unittest.TestCase):
    STATO = {"projectStatus": {"status": "ERROR", "conditions": [
        {"metricKey": "new_duplicated_lines_density", "status": "ERROR", "actualValue": "9", "comparator": "GT",
         "errorThreshold": "3"}]}}

    def test_ogni_uso_si_dice(self):
        ok, testo = sonar_gate_condizioni.esito(self.STATO, {"new_duplicated_lines_density"})
        self.assertTrue(ok)
        self.assertIn("Ignorata a mano (sonar-gate-ignora.txt): new_duplicated_lines_density", testo)

    def test_senza_uso_niente_riga(self):
        _, testo = sonar_gate_condizioni.esito(self.STATO, set())
        self.assertNotIn("Ignorata a mano", testo)
        self.assertEqual(sonar_gate_condizioni.ignorate_usate(self.STATO), [])


class UnSoloFileDiImpostazioni(unittest.TestCase):
    def test_il_file_doppio_e_in_archivio(self):
        self.assertFalse((CASA / ".sonarcloud.properties").exists())
        self.assertTrue((CASA / "sonar-project.properties").is_file())
        if (CASA / "docs" / "archivio").is_dir():  # la copia pubblica non porta docs/archivio (manifesto)
            self.assertTrue((CASA / "docs" / "archivio" / "sonarcloud.properties").is_file())


class AvvisoDopoUnOra(unittest.TestCase):
    MOTIVO = "sviluppo porta 1 problema nuovo su Sonar (1 segnalazioni nuove e 0 punti): correggili"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.radice = Path(d.name)
        self.avvisi = []

    def manda(self, titolo, testo):
        self.avvisi.append((titolo, testo))

    def blocca(self, ore_fa):
        sonar_segnalazioni.registra(self.radice, self.MOTIVO, self.manda)
        blocco = self.radice / "runs" / "sonar-blocco.txt"
        prima = time.time() - ore_fa * 3600
        os.utime(blocco, (prima, prima))
        self.avvisi.clear()

    def test_prima_di_un_ora_niente(self):
        self.blocca(0.5)
        self.assertFalse(sonar_segnalazioni.avvisa_se_fermo_da_un_ora(self.radice, self.manda))
        self.assertEqual(self.avvisi, [])

    def test_dopo_un_ora_un_avviso_solo_con_l_ordine(self):
        self.blocca(7.2)
        ordini = self.radice / "runs" / "ordini-casa"
        ordini.mkdir(parents=True)
        (ordini / "rilavora-segnalazioni-abc.txt").write_text("Sonar ha trovato segnalazioni nuove nel ramo sviluppo.")
        (ordini / "rilavora-segnalazioni-zzz.txt").write_text("segnalazioni nuove nel ramo ai-house/x.")
        self.assertTrue(sonar_segnalazioni.avvisa_se_fermo_da_un_ora(self.radice, self.manda))
        self.assertFalse(sonar_segnalazioni.avvisa_se_fermo_da_un_ora(self.radice, self.manda))
        self.assertEqual(len(self.avvisi), 1)
        titolo, testo = self.avvisi[0]
        self.assertIn("più di un'ora", titolo)
        self.assertIn("Da 7 ore niente entra in main", testo)
        self.assertIn("Lo sblocca l'ordine rilavora-segnalazioni-abc.txt", testo)

    def test_senza_ordine_lo_dice(self):
        self.blocca(1.1)
        sonar_segnalazioni.avvisa_se_fermo_da_un_ora(self.radice, self.manda)
        self.assertIn("Da 1 ora", self.avvisi[0][1])
        self.assertIn("Nessun ordine lo sta ancora correggendo", self.avvisi[0][1])

    def test_un_nuovo_motivo_non_sposta_l_ora_del_blocco(self):
        self.blocca(2)
        prima = (self.radice / "runs" / "sonar-blocco.txt").stat().st_mtime
        sonar_segnalazioni.registra(self.radice, self.MOTIVO + " (tools/b.py:3 python:S1)", self.manda)
        self.assertEqual((self.radice / "runs" / "sonar-blocco.txt").stat().st_mtime, prima)

    def test_sbloccato_si_puo_avvisare_di_nuovo_la_prossima_volta(self):
        self.blocca(2)
        sonar_segnalazioni.avvisa_se_fermo_da_un_ora(self.radice, self.manda)
        self.assertTrue(sonar_segnalazioni.sblocca(self.radice))
        self.assertFalse((self.radice / "runs" / sonar_segnalazioni.AVVISATO).exists())

    def test_blocco_d_altra_origine_non_avvisa(self):
        (self.radice / "runs").mkdir()
        blocco = self.radice / "runs" / "sonar-blocco.txt"
        blocco.write_text("altro blocco\n")
        os.utime(blocco, (1, 1))
        self.assertFalse(sonar_segnalazioni.avvisa_se_fermo_da_un_ora(self.radice, self.manda))

    def test_la_lettura_di_ogni_giro_chiama_l_avviso(self):
        self.blocca(3)
        with mock.patch.object(sonar_segnalazioni.notifica_mac, "sotto_prova", return_value=False):
            sonar_segnalazioni.dopo_lettura(self.MOTIVO, self.radice, self.manda)
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("niente entra in main", self.avvisi[0][1])

    def test_cartella_che_non_si_legge_non_rompe(self):
        self.blocca(3)
        with mock.patch.object(Path, "glob", side_effect=OSError("no")):
            self.assertEqual(sonar_segnalazioni.ordine_che_sblocca(self.radice), "")
        with mock.patch.object(Path, "write_text", side_effect=OSError("disco pieno")):
            self.assertFalse(sonar_segnalazioni.avvisa_se_fermo_da_un_ora(self.radice, self.manda))


if __name__ == "__main__":
    unittest.main()
