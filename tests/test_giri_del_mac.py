"""O27: il Mac fa da solo il suo pezzo dei giri: il main della copia pubblica e le richieste con l'etichetta giro-mac."""
import contextlib
import io
import runpy
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from tests import test_giri_da_soli as oracle
from tests.github_dei_giri import ALTRO, SHA, SONAR_PULITO
from tools import giri_da_soli, giri_del_mac, servizi_elenco
from tools.controlli_pubblici import ATTESA, FERMO, Esito

VECCHIO, NUOVO = "1" * 40, "2" * 40


class PortiereFinto:
    """Il portiere del Mac: porta nella copia il main vero, e si segna fin dove è arrivato."""

    def __init__(self):
        self.vero = self.copia = VECCHIO
        self.codice, self.chiamate = 0, []

    def __call__(self, comando, **_):
        self.chiamate.append(comando)
        if isinstance(self.codice, Exception):
            raise self.codice
        if self.codice == 0:
            self.copia = self.vero
        return subprocess.CompletedProcess(comando, self.codice, "", "")

    def leggi(self, nome):
        assert nome == "ultimo_sha.txt"
        return self.copia


class SulMac(oracle.Base):
    def setUp(self):
        super().setUp()
        self.portiere = PortiereFinto()
        pezzo = mock.patch.object(giri_del_mac.pubblico_giro, "leggi", self.portiere.leggi)
        pezzo.start()
        self.addCleanup(pezzo.stop)

    def etichettata(self, numero=1, ramo="ai/l1-tema", **cambi):
        self.github.richiesta(numero, ramo, **cambi)
        self.github.richieste[-1]["labels"].append({"name": "giro-mac"})

    def gira(self, solo=None, dopo=0):
        self.adesso += dopo
        giro = giri_del_mac.nuovo(self.registri / "mac.json", self.github)
        giro.adesso, giro.lancia = self.adesso, self.per_ramo
        giri_del_mac.un_giro(giro, solo, self.portiere)
        return giro


class MainDellaCopia(SulMac):
    def test_dopo_una_promozione_si_aggiorna_da_solo(self):
        self.assertEqual(self.gira().dette, [])
        self.portiere.vero = NUOVO
        giro = self.gira(dopo=600)
        self.assertEqual((self.portiere.copia, giro.guai), (NUOVO, False))
        self.assertEqual(giro.dette, ["main della copia pubblica aggiornato a 22222222."])
        self.assertEqual(self.gira(dopo=600).dette, [])
        self.assertEqual(self.portiere.chiamate, [[str(giri_del_mac.copia.SCRIPT)]] * 3)

    def test_se_non_riesce_lo_dice_e_i_giri_vanno_avanti(self):
        for codice, frase in ((1, "stato.txt"), (2, "non deve uscire"), (OSError("no"), "OSError"),
                              (subprocess.TimeoutExpired("x", 1), "TimeoutExpired")):
            with self.subTest(frase):
                self.portiere.codice, self.lanciati = codice, []
                self.github = oracle.GitHubPronto()
                (self.registri / "mac.json").unlink(missing_ok=True)
                self.etichettata()
                giro = self.gira()
                self.assertIn(frase, giro.dette[0])
                self.assertTrue(giro.guai)
                self.assertEqual(len(self.lanciati), 1)

    def test_si_aggiorna_anche_se_github_non_fa_leggere_le_richieste(self):
        self.portiere.vero = NUOVO
        self.github.guasti = {"pulls?"}
        with self.assertRaises(giri_da_soli.NonLetto):
            self.gira()
        self.assertEqual(self.portiere.copia, NUOVO)


class GiriConEtichetta(SulMac):
    def test_un_giro_e_un_commento_nello_stesso_formato_di_oracle(self):
        self.etichettata()
        self.gira()
        self.assertEqual(self.lanciati, [("ai/l1-tema", "sviluppo", 0)])
        self.gira(dopo=60)
        self.assertEqual(self.github.commenti, {})
        for _ in range(3):
            self.gira(dopo=oracle.MEZZORA)
        self.assertEqual(len(self.lanciati), 1)
        mio, = self.github.commenti[1]
        self.assertIn("Scritto da un programmino sul Mac, senza Claude", mio)

        self.registri = self.registri / "oracle"  # lo stesso lavoro, senza etichetta, fatto da Oracle
        self.registri.mkdir()
        self.github, self.adesso = oracle.GitHubPronto(), oracle.INIZIO + 60
        self.github.richiesta()
        oracle.Base.gira(self)
        oracle.Base.gira(self, dopo=oracle.MEZZORA)
        suo, = self.github.commenti[1]
        self.assertEqual(mio.replace("sul Mac", "sulla macchina Oracle"), suo)

    def test_rosso(self):
        self.etichettata()
        self.gira()
        self.github.giro(fine="failure", quando=self.adesso + 1)
        self.gira(dopo=oracle.MEZZORA)
        self.assertIn("rosso", self.github.commenti[1][0].lower())

    def test_senza_etichetta_e_di_oracle(self):
        self.github.richiesta()
        self.etichettata(2, "ai/l2-tema")
        self.gira()
        self.assertEqual([voce[0] for voce in self.lanciati], ["ai/l2-tema"])
        self.gira(solo=1)
        self.assertEqual(len(self.lanciati), 1)

    def test_anche_qui_solo_dopo_la_pronta_e_il_main_va_avanti_lo_stesso(self):
        self.etichettata()
        giro_mac = self.github.richieste[0]["labels"][-1]
        self.portiere.vero = NUOVO
        for etichette in ([giro_mac], [giro_mac, oracle.pronta(ALTRO)]):
            self.github.richieste[0]["labels"] = etichette
            giro = self.gira(dopo=600)
            self.assertIn("1: aspetto la «pronta» del controllore", " ".join(giro.dette))
            self.assertEqual((giro.voci, self.lanciati, self.github.commenti), ({}, [], {}))
        self.assertEqual(self.portiere.copia, NUOVO)
        self.github.richieste[0]["labels"] = [giro_mac, oracle.pronta(SHA)]
        self.gira(dopo=600)
        self.assertEqual(len(self.lanciati), 1)

    def test_mai_lo_stesso_ramo_insieme_a_oracle(self):
        self.etichettata()
        self.github.giro(stato="in_progress")
        self.assertIn("sta già girando", " ".join(self.gira().dette))
        oracle.Base.gira(self)  # e Oracle, dalla sua parte, salta l'etichetta
        self.assertEqual(self.lanciati, [])
        for voce in self.github.giri:
            voce.update(status="completed", conclusion="failure")
        oracle.Base.gira(self)
        self.assertEqual(self.lanciati, [])
        self.gira()
        self.assertEqual(len(self.lanciati), 1)

    def test_al_massimo_tre_insieme_contando_quelli_di_oracle(self):
        self.etichettata()
        for numero in range(7, 10):
            self.github.giro(f"ai/l{numero}-tema", stato="queued")
        self.assertIn("ci sono già 3 giri insieme", " ".join(self.gira().dette))
        self.assertEqual(self.lanciati, [])

    def test_i_controlli_di_github_li_puo_cambiare_solo_da_qui(self):
        self.etichettata()
        self.github.file[1] = [{"filename": ".github/workflows/ci.yml"}]
        self.gira()
        self.assertEqual(len(self.lanciati), 1)

    def test_il_portiere_che_dice_no_si_scrive(self):
        self.etichettata()
        self.esito = Esito(FERMO, "NON inviato: lo scanner ha trovato 1 casi")
        self.gira()
        self.assertIn("non è partito", self.github.commenti[1][0])
        self.esito = Esito(ATTESA, "in corso", 9)
        self.assertEqual(self.gira(dopo=600).dette, [])

    def test_non_sicuro_non_e_verde(self):
        self.etichettata()
        self.github.main_copia = "Stato di main (copia anonimizzata) 00000000"
        self.gira()
        self.github.giro(sonar=SONAR_PULITO.replace("100.0%", "97.0%"), quando=self.adesso + 1)
        self.gira(dopo=oracle.MEZZORA)
        self.assertIn("Giro: non so", self.github.commenti[1][0])


class ProveDelMac(SulMac, oracle.ConGit):
    """Dopo un verde: prove di regola e prove dei file cambiati, nel recinto e con il posto di load_guard."""

    def setUp(self):
        super().setUp()
        self.ferme.stop()
        self.git(self.fonte, "checkout", "-q", "sviluppo")
        self.salva("tests/test_regola.py", "# prova-di-regola\n")
        self.salva("tests/test_altro.py", "import altro\n")
        self.git(self.fonte, "checkout", "-q", "-B", "ai/l1-tema")
        self.salva("tests/test_pezzo.py", "import pezzo\n")
        self.sha = self.salva("tools/pezzo.py", "x = 1\n")
        self.etichettata(sha=self.sha)
        self.github.giro()
        self.comandi: list[list[str]] = []
        self.uscita, self.codice = "Ran 2 tests\nOK (skipped=1)\n", 0
        self.posto = mock.Mock()
        self.carico = None
        for bersaglio, nome, valore in (
                (giri_da_soli, "_stessi_file", lambda *_: True), (giri_da_soli.recinto, "chiuso", self.chiuso),
                (giri_da_soli.load_guard, "busy_reason", lambda: self.carico), (giri_da_soli.verde_per_unire, "CASA", self.casa),
                (giri_da_soli.load_guard, "_try_take", mock.Mock(side_effect=lambda _tipo: self.posto))):
            pezzo = mock.patch.object(bersaglio, nome, valore)
            pezzo.start()
            self.addCleanup(pezzo.stop)

    @contextlib.contextmanager
    def chiuso(self, comando, cartella):
        self.comandi.append(comando)
        self.assertEqual(cartella, self.casa / "work" / "prove-1")
        yield mock.Mock(argv=[sys.executable, "-c", f"import sys; print({self.uscita!r}); sys.exit({self.codice})"], casa_finta=self.registri)

    def test_verdi_nel_recinto_e_un_secondo_commento(self):
        self.gira()
        self.assertEqual([c[1:] for c in self.comandi], [["-m", "unittest", "-v", "tests.test_regola", "tests.test_pezzo"]])
        giri_da_soli.load_guard._try_take.assert_called_once_with("suite")
        self.posto.release.assert_called_once_with()
        _, testo = self.github.commenti[1]
        for frase in (f"giri-da-soli {self.sha} prove-mac ", "**Prove del Mac: verdi.**", "di regola: 1 fogli", "cambiati: test_pezzo",
                      "`OK (skipped=1)`", "sul Mac, senza Claude"):
            self.assertIn(frase, testo)
        self.gira(dopo=600)
        self.assertEqual((len(self.comandi), len(self.github.commenti[1])), (1, 2))

    def test_rosse(self):
        self.uscita, self.codice = 'FAIL: test_x (tests.test_x.Uno.test_x)\n  File "/a/work/prove-1/tests/test_x.py", line 7, in x\n', 1
        self.assertTrue(self.gira().guai)
        testo = self.github.commenti[1][1]
        self.assertIn("**Prove del Mac: rosse.**", testo)
        self.assertIn("tests/test_x.py:7", testo)
        self.assertIn("nessuna riga finale", testo)

    def test_mac_occupato_o_carico_si_riprova(self):
        self.posto = None
        self.assertIn("le prove del Mac aspettano", " ".join(self.gira().dette))
        self.posto, self.carico = mock.Mock(), "carico alto"
        self.assertIn("carico alto", " ".join(self.gira().dette))
        self.assertEqual(self.comandi, [])

    def test_senza_recinto_non_partono(self):
        with mock.patch.object(giri_da_soli.recinto, "chiuso", side_effect=giri_da_soli.recinto.RecintoMancante("manca")):
            self.assertIn("prove del Mac non eseguite: manca", " ".join(self.gira().dette))

    def test_un_file_che_nessuna_prova_nomina_lascia_i_fogli_cambiati(self):
        self.sha = self.salva("tools/sconosciuto.py", "y = 1\n")
        self.github.richieste.clear()
        self.etichettata(sha=self.sha)
        self.gira()
        self.assertEqual(self.comandi[0][-2:], ["tests.test_regola", "tests.test_pezzo"])


class Comando(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.registri = Path(cartella.name)

    def lancia(self, *argv, giro=None, pronto=True):
        with mock.patch.object(giri_del_mac, "pronto", return_value=pronto), mock.patch.object(giri_del_mac, "un_giro", giro or (lambda *_: None)), \
                contextlib.redirect_stdout(io.StringIO()) as uscita, contextlib.redirect_stderr(io.StringIO()):
            return giri_del_mac.main(list(argv), self.registri), uscita.getvalue()

    def test_uscite(self):
        codice, detto = self.lancia()
        self.assertEqual((codice, "Niente da fare" in detto), (0, True))
        self.assertEqual(self.lancia("--solo", "x")[0], 2)
        codice, detto = self.lancia(pronto=False)
        self.assertEqual((codice, "solo il Mac" in detto), (1, True))

    def test_github_muto_non_perde_quello_che_si_e_fatto(self):
        def muto(giro, _solo):
            giro.di("main aggiornato")
            raise giri_da_soli.NonLetto("GitHub non risponde")
        codice, detto = self.lancia(giro=muto)
        self.assertEqual(codice, 1)
        self.assertIn("main aggiornato", detto)
        self.assertIn("NON FATTO: GitHub non risponde", detto)

    def test_pronto_solo_sul_mac_con_il_portiere_e_mai_nelle_prove(self):
        script = self.registri / "portiere.sh"
        with mock.patch.object(giri_del_mac.copia, "SCRIPT", script), mock.patch.object(giri_del_mac.sistema, "nome", return_value="mac"):
            self.assertFalse(giri_del_mac.pronto(lambda: False))
            script.touch()
            self.assertTrue(giri_del_mac.pronto(lambda: False))
            self.assertFalse(giri_del_mac.pronto())
            with mock.patch.object(giri_del_mac.sistema, "nome", return_value="linux"):
                self.assertFalse(giri_del_mac.pronto(lambda: False))

    def test_dal_terminale(self):
        with mock.patch.object(sys, "argv", ["giri_del_mac", "boh"]), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as uscita, warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            runpy.run_module("tools.giri_del_mac", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)

    def test_il_servizio(self):
        servizio, = servizi_elenco.GRUPPI["giri-mac"]
        foglio = servizi_elenco.testo_launchd(servizio, Path("/casa"), self.registri)
        self.assertIn("tools.giri_del_mac", foglio)
        self.assertIn("<integer>600</integer>", foglio)
        self.assertIn("/opt/homebrew/bin", foglio)  # solo-mac: ok (il PATH scritto nel foglio)


if __name__ == "__main__":
    unittest.main()
