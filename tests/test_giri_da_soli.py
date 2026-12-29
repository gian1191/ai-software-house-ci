"""O24: la macchina Oracle lancia da sola i giri pubblici, si ferma quando deve e scrive un commento solo."""
import contextlib
import fcntl
import io
import runpy
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from tests.github_dei_giri import ALTRO, COMMIT, INIZIO, SHA, SONAR_PULITO, GitHubFinto
from tools import controlli_pubblici, giri_da_oracle, giri_da_soli
from tools.controlli_pubblici import ATTESA, CONFLITTO, FERMO, Esito

MEZZORA = giri_da_soli.PRIMA_DI_LEGGERE


class Base(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.registri = Path(temporanea.name)
        self.github = GitHubFinto()
        self.adesso = INIZIO + 60
        self.lanciati: list[tuple] = []
        self.allarme = lambda: None
        self.esito = Esito(ATTESA, "in corso", 9)
        self.commit = COMMIT
        self.finito = True
        pulito = mock.patch.dict(controlli_pubblici._PROVATI, clear=True)
        pulito.start()
        self.addCleanup(pulito.stop)

    def per_ramo(self, ramo, base, attesa):
        self.lanciati.append((ramo, base, attesa))
        if self.esito.pr:
            self.github.giro(ramo, self.commit, stato="completed" if self.finito else "in_progress", quando=self.adesso)
        return self.esito

    def gira(self, solo=None, dopo=0):
        self.adesso += dopo
        giro = giri_da_soli.Giro(self.github, self.registri / "giri.json", self.adesso, self.per_ramo, self.allarme)
        giri_da_soli.un_giro(giro, solo)
        return giro

    def fermo(self, frase, solo=None):
        giro = self.gira(solo)
        self.assertEqual(self.lanciati, [])
        self.assertIn(frase, " ".join(giro.dette))
        return giro


class Parte(Base):
    def test_una_richiesta_nuova_parte_da_sola_e_dopo_mezz_ora_c_e_un_commento(self):
        self.github.richiesta()
        self.gira()
        self.assertEqual(self.lanciati, [("ai/l1-tema", "sviluppo", 0)])
        self.assertEqual(self.github.commenti, {})
        self.gira(dopo=600)
        self.assertEqual(self.github.commenti, {})  # una lettura sola, dopo mezz'ora
        self.gira(dopo=MEZZORA)
        testo, = self.github.commenti[1]
        self.assertIn("**Giro verde.** Sonar 0 problemi, copertura 100%.", testo)
        self.assertIn("verde della copia pubblica: sì (https://github.com/", testo)
        self.assertIn("Sonar: 0 segnalazioni nuove", testo)
        self.assertIn(SHA[:8], testo)
        for _ in range(3):
            self.gira(dopo=MEZZORA)
        self.assertEqual((len(self.github.commenti[1]), len(self.lanciati)), (1, 1))

    def test_un_salvataggio_nuovo_vuole_un_giro_nuovo(self):
        self.github.richiesta()
        self.gira()
        self.github.richieste[0]["head"]["sha"] = ALTRO
        self.commit = "e" * 40
        self.gira(dopo=MEZZORA)  # l'esito di prima non si scrive più
        self.assertEqual(len(self.lanciati), 2)
        self.assertEqual(self.github.commenti, {})

    def test_se_il_ramo_si_muove_durante_l_invio_conta_quello_provato_davvero(self):
        self.github.richiesta()
        controlli_pubblici._PROVATI["ai/l1-tema"] = ALTRO
        giro = self.gira()
        self.assertEqual(giro.voci["1"]["sha"], ALTRO)

    def test_se_il_ramo_si_muove_durante_la_lettura_non_si_scrive(self):
        self.github.richiesta()
        self.gira()
        vera = self.github.risposta
        spostata = {"head": {"ref": "ai/l1-tema", "sha": ALTRO}, "base": {"ref": "sviluppo"}}
        self.github.risposta = lambda p: spostata if p.endswith("pulls/1") else vera(p)
        self.gira(dopo=MEZZORA)
        self.assertEqual(self.github.commenti, {})

    def test_un_rosso_porta_file_e_riga_e_niente_verde(self):
        self.github.richiesta()
        self.gira()
        self.github.giro(fine="failure", quando=self.adesso + 1)
        self.gira(dopo=MEZZORA)
        testo, = self.github.commenti[1]
        self.assertIn("**Giro rosso.**", testo)
        self.assertIn("tests/test_x.py:185", testo)
        self.assertNotIn("verde della copia pubblica", testo)

    def test_un_problema_di_sonar_non_dice_zero(self):
        self.github.richiesta()
        self.gira()
        self.github.giro(sonar=SONAR_PULITO.replace("0 New", "1 New"), quando=self.adesso + 1)
        self.gira(dopo=MEZZORA)
        self.assertNotIn("0 segnalazioni nuove", self.github.commenti[1][0])

    def test_col_registro_perso_non_scrive_due_volte(self):
        self.github.richiesta()
        self.gira()
        self.gira(dopo=MEZZORA)
        (self.registri / "giri.json").unlink()
        self.gira(dopo=60)
        self.gira(dopo=MEZZORA)
        self.assertEqual(len(self.github.commenti[1]), 1)

    def test_una_richiesta_sola(self):
        self.github.richiesta(1)
        self.github.richiesta(2, "ai/l2-tema")
        self.gira(solo=2)
        self.assertEqual([voce[0] for voce in self.lanciati], ["ai/l2-tema"])
        self.gira(solo=1)
        self.assertEqual(sorted(self.gira(solo=1).voci), ["1", "2"])

    def test_un_giro_che_non_finisce_si_riguarda_e_dopo_tre_ore_si_dice(self):
        self.github.richiesta()
        self.finito = False
        self.gira()
        self.gira(dopo=MEZZORA)
        self.assertEqual(self.github.commenti, {})
        self.gira(dopo=giri_da_soli.TROPPO)
        self.assertIn("Giro: attesa", self.github.commenti[1][0])


class NonParte(Base):
    def setUp(self):
        super().setUp()
        self.github.richiesta()

    def test_allarme_acceso(self):
        self.allarme = lambda: "un estraneo ha scritto nella copia pubblica"
        self.assertTrue(self.fermo("allarme: un estraneo").guai)

    def test_allarme_che_non_si_puo_guardare(self):
        def muto():
            raise giri_da_oracle.ReteMuta("GitHub non risponde")
        self.allarme = muto
        self.fermo("non riesco a guardare l'allarme")

    def test_con_l_allarme_acceso_l_esito_gia_lanciato_si_scrive_lo_stesso(self):
        self.gira()
        self.allarme = lambda: "acceso"
        self.gira(dopo=MEZZORA)
        self.assertEqual(len(self.github.commenti[1]), 1)

    def test_tre_giri_insieme_poi_aspetta(self):
        for numero in range(2, 5):
            self.github.richiesta(numero, f"ai/l{numero}-tema")
        self.finito = False
        giro = self.gira()
        self.assertEqual(len(self.lanciati), 3)
        self.assertIn("4: non lancio, ci sono già 3 giri insieme, aspetta", " ".join(giro.dette))
        self.gira(dopo=600)
        self.assertEqual(len(self.lanciati), 3)
        for voce in self.github.giri:
            voce["status"] = "completed"
        self.gira(dopo=60)
        self.assertEqual(self.lanciati[-1][0], "ai/l4-tema")

    def test_un_giro_appena_mandato_conta_anche_se_github_non_lo_mostra(self):
        for numero in range(2, 5):
            self.github.richiesta(numero, f"ai/l{numero}-tema")
        self.gira()
        self.assertEqual(len(self.lanciati), 3)
        self.gira(dopo=60)  # GitHub non dice «in corso» per nessuno dei tre
        self.assertEqual(len(self.lanciati), 3)
        self.gira(dopo=giri_da_soli.APPENA_PARTITO)
        self.assertEqual(len(self.lanciati), 4)

    def test_i_giri_del_mac_contano(self):
        for numero in range(7, 10):
            self.github.giro(f"ai/mac-{numero}", stato="queued")
        self.fermo("ci sono già 3 giri insieme")

    def test_lo_stesso_ramo_sta_gia_girando(self):
        self.github.giro(stato="in_progress")
        self.fermo("sta già girando")

    def test_cambia_i_controlli_di_github(self):
        cento = [{"filename": f"tools/{n}.py"} for n in range(100)]
        for file in ([{"filename": ".github/workflows/ci.yml"}], [*cento, {"filename": ".github/workflows/nuovo.yml"}],
                     [{"filename": "docs/ci.yml", "previous_filename": ".github/workflows/ci.yml"}], cento * 30):
            with self.subTest(len(file)):
                self.github.file[1] = file
                self.fermo("lo fa solo il Mac")

    def test_etichetta_giro_mac(self):
        self.github.richieste[0]["labels"] = [{"name": "giro-mac"}]
        self.fermo("etichetta giro-mac")

    def test_main_della_copia_indietro(self):
        self.github.main_copia = "Stato di main (copia anonimizzata) 00000000"
        with mock.patch.object(giri_da_soli, "giri_da_oracle", mock.Mock(spec=["NonPronto"], NonPronto=giri_da_oracle.NonPronto)):
            self.fermo("il main della copia pubblica è indietro")

    def test_con_l_ordine_o23_il_main_indietro_non_ferma(self):
        self.github.main_copia = "Stato di main (copia anonimizzata) 00000000"
        con_o23 = mock.Mock(spec=["NonPronto", "MainIndietro"], NonPronto=giri_da_oracle.NonPronto)
        with mock.patch.object(giri_da_soli, "giri_da_oracle", con_o23):
            self.gira()
        self.assertEqual(len(self.lanciati), 1)

    def test_richieste_che_non_sono_lavori_delle_sessioni(self):
        self.github.richieste.clear()
        self.github.richiesta(1, "sviluppo", base={"ref": "main"})
        self.github.richiesta(2, "ai-house/x")
        self.github.richiesta(3, "ai/x", base={"ref": "main"})
        self.github.richiesta(4, "ai/x", head={"repo": {"full_name": "estraneo/copia"}})
        self.github.richiesta(5, "ai/x", head={"repo": None})
        self.assertEqual(self.gira().dette, [])
        self.assertEqual(self.lanciati, [])


class Guai(Base):
    def setUp(self):
        super().setUp()
        self.github.richiesta()

    def test_un_conflitto_si_dice_una_volta_e_non_si_riprova(self):
        for esito in (Esito(CONFLITTO, "Il ramo è in conflitto con sviluppo"), Esito(FERMO, "NON inviato: lo scanner ha trovato 1 casi")):
            with self.subTest(esito.motivo):
                self.esito, self.lanciati = esito, []
                self.github.commenti.clear()
                (self.registri / "giri.json").unlink(missing_ok=True)
                self.gira()
                self.gira(dopo=600)
                self.assertEqual(len(self.lanciati), 1)
                testo, = self.github.commenti[1]
                self.assertIn(esito.motivo, testo)
                self.assertIn("Serve un salvataggio nuovo", testo)

    def test_un_guaio_che_puo_passare_si_riprova_e_dopo_un_ora_si_dice(self):
        self.esito = Esito(FERMO, "questa macchina non è a posto")
        for _ in range(giri_da_soli.TENTATIVI - 1):
            self.gira(dopo=600)
        self.assertEqual(self.github.commenti, {})
        self.gira(dopo=600)
        self.gira(dopo=600)
        self.assertEqual(len(self.github.commenti[1]), 1)
        self.esito = Esito(ATTESA, "in corso", 9)
        self.gira(dopo=600)
        self.gira(dopo=MEZZORA)
        self.assertIn("Giro verde", self.github.commenti[1][1])

    def test_posto_occupato_si_riprova(self):
        self.esito = Esito(ATTESA, "un altro giro sta usando la cartella")
        giro = self.gira()
        self.assertEqual(giro.voci, {})
        self.assertFalse(giro.guai)

    def test_github_che_non_risponde_non_perde_il_commento(self):
        self.gira()
        self.github.guasti = {"comments"}
        self.assertTrue(self.gira(dopo=MEZZORA).guai)
        self.github.guasti = set()
        self.gira(dopo=60)
        self.assertEqual(len(self.github.commenti[1]), 1)

    def test_il_commento_rifiutato_si_riprova(self):
        self.gira()
        vero = self.github.__call__
        for guasto in (subprocess.TimeoutExpired("gh", 1), None):
            def rotto(comando, guasto=guasto, **scelte):
                if "POST" not in comando:
                    return vero(comando, **scelte)
                if guasto:
                    raise guasto
                return subprocess.CompletedProcess(comando, 1, "", "HTTP 403")
            giro = giri_da_soli.Giro(rotto, self.registri / "giri.json", self.adesso + MEZZORA, self.per_ramo, self.allarme)
            giri_da_soli.un_giro(giro)
            self.assertTrue(giro.guai)
        self.gira(dopo=MEZZORA + 60)
        self.assertEqual(len(self.github.commenti[1]), 1)

    def test_una_lettura_non_riuscita_si_rifa(self):
        self.gira()
        self.github.guasti = {"check-runs"}
        self.gira(dopo=MEZZORA)
        self.assertEqual(self.github.commenti, {})
        self.github.guasti = set()
        self.gira(dopo=MEZZORA)
        self.assertIn("Giro verde", self.github.commenti[1][0])

    def test_un_errore_su_una_non_ferma_le_altre(self):
        self.github.richiesta(2, "ai/l2-tema")
        self.github.guasti = {"pulls/1/files"}
        self.assertTrue(self.gira().guai)
        self.assertEqual([voce[0] for voce in self.lanciati], ["ai/l2-tema"])

    def test_risposte_che_non_si_capiscono(self):
        self.github.richieste.append({"number": 3})
        with self.assertRaises(giri_da_soli.NonLetto):
            self.gira()
        self.github.giri = None
        with self.assertRaises(giri_da_soli.NonLetto):
            giri_da_soli.in_corso(self.github)


class Comando(Base):
    def lancia(self, *argv, pronto=True, collegato=None):
        @contextlib.contextmanager
        def finto():
            if collegato:
                raise collegato
            yield self.github
        with mock.patch.object(giri_da_oracle, "pronto", return_value=pronto), \
                mock.patch.object(giri_da_soli.aiutante_richieste, "collegato", finto), \
                mock.patch.object(giri_da_soli.Giro, "__init__", self._giro(giri_da_soli.Giro.__init__)), \
                contextlib.redirect_stdout(io.StringIO()) as uscita, contextlib.redirect_stderr(io.StringIO()):
            return giri_da_soli.main(list(argv), self.registri), uscita.getvalue()

    def _giro(self, vero):
        return lambda giro, esegui, registro, adesso: vero(giro, esegui, registro, adesso, self.per_ramo, self.allarme)

    def test_un_giro_dal_comando(self):
        self.assertEqual(self.lancia()[0], 0)
        self.assertIn("Niente da fare", self.lancia()[1])
        self.github.richiesta()
        codice, detto = self.lancia("--solo", "1")
        self.assertEqual(codice, 0)
        self.assertIn("giro lanciato", detto)

    def test_guai_e_parole_sbagliate(self):
        self.assertEqual(self.lancia("--solo", "x")[0], 2)
        self.assertEqual(self.lancia("altro")[0], 2)
        self.assertIn("solo dalla macchina Oracle", self.lancia(pronto=False)[1])
        codice, detto = self.lancia(collegato=giri_da_oracle.NonPronto("manca la chiave"))
        self.assertEqual((codice, "manca la chiave" in detto), (1, True))
        self.github.richiesta()
        self.allarme = lambda: "acceso"
        self.assertEqual(self.lancia()[0], 1)

    def test_due_insieme_no(self):
        with open(self.registri / "ai-software-house-giri.blocco", "w", encoding="utf-8") as blocco:
            fcntl.flock(blocco, fcntl.LOCK_EX)
            codice, detto = self.lancia()
        self.assertEqual((codice, "già in corso" in detto), (0, True))

    def test_nelle_prove_non_parte_mai_un_giro_vero(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(giri_da_soli.main([], self.registri), 1)


class DalTerminale(unittest.TestCase):
    def test_senza_le_parole_giuste_esce_2(self):
        with mock.patch.object(sys, "argv", ["giri_da_soli", "boh"]), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as uscita, warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            runpy.run_module("tools.giri_da_soli", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)
