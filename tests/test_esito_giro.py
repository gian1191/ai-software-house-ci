"""O24: com'è andato un giro pubblico, letto da GitHub. Le righe «verde…» e «Sonar: 0…» ci sono solo se sono vere."""
import contextlib
import io
import runpy
import sys
import unittest
import warnings
from pathlib import Path
from unittest import mock

from tests.github_dei_giri import ALTRO, COMMIT, INIZIO, SHA, SONAR_PULITO, GitHubFinto
from tools import esito_giro, verde_per_unire

RIGA_VERDE = "verde della copia pubblica: sì (https://github.com/gian1191/ai-software-house-ci/actions/runs/100)"
RIGA_SONAR = "Sonar: 0 segnalazioni nuove"


class Base(unittest.TestCase):
    def setUp(self):
        self.github = GitHubFinto()
        self.github.richiesta()

    def leggi(self, commit=COMMIT):
        return esito_giro.leggi(verde_per_unire.richiesta(1, self.github), commit, self.github)

    def lancia(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as uscita, contextlib.redirect_stderr(io.StringIO()):
            codice = esito_giro.main(list(argv), self.github)
        return codice, uscita.getvalue()


class Verde(Base):
    def test_verde_con_le_due_righe_fisse(self):
        self.github.giro()
        lettura = self.leggi()
        self.assertEqual(lettura.stato, "verde")
        self.assertIn("**Giro verde.** Sonar 0 problemi, copertura 100%.", lettura.testo())
        self.assertEqual(lettura.testo().splitlines()[-2:], [RIGA_VERDE, RIGA_SONAR])

    def test_il_comando_da_la_stessa_lettura_senza_sapere_il_commit(self):
        self.github.giro()
        codice, detto = self.lancia("1")
        self.assertEqual(codice, 0)
        self.assertIn(self.leggi().testo(), detto)
        self.assertNotIn("sonarcloud.io", " ".join(self.github.chieste))

    def test_senza_righe_da_misurare_lo_dice(self):
        self.github.giro(sonar="[0 New issues](x) [0 Security Hotspots](x)")
        self.assertIn("nessuna riga nuova", self.leggi().frase)

    def test_i_nomi_dei_controlli_sono_quelli_veri(self):
        foglio = Path(esito_giro.__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml"
        self.assertIn(f"    name: {esito_giro.PROVE[1]}\n", foglio.read_text(encoding="utf-8"))


class NonVerde(Base):
    def senza_verde(self, lettura, stato):
        self.assertEqual(lettura.stato, stato, lettura)
        self.assertNotIn("verde della copia pubblica", lettura.testo())

    def test_una_prova_rossa_porta_file_e_riga(self):
        self.github.giro(fine="failure")
        lettura = self.leggi()
        self.senza_verde(lettura, "rosso")
        self.assertIn("- tests/test_x.py:185 — `test_due`", lettura.testo())
        self.assertIn("- file non scritto nel registro — `test_tre`", lettura.testo())
        self.assertIn(RIGA_SONAR, lettura.testo())  # Sonar da solo è pulito: è vero, e si dice
        self.assertIn("Giro: https://github.com/", lettura.testo())

    def test_senza_nomi_di_prove_dice_il_passo(self):
        self.github.giro(fine="failure")
        self.github.registro = "niente"
        self.assertIn("passo rosso: `Test con misura della copertura`", self.leggi().testo())
        self.github.guasti = {"/logs"}
        self.assertIn("il registro delle prove non si legge", self.leggi().testo())

    def test_un_problema_di_sonar_porta_file_e_riga(self):
        self.github.giro(sonar=SONAR_PULITO.replace("0 New issues", "12 New issues"))
        self.github.note = [{"path": "tools/x.py", "start_line": n, "title": "Togli @questo `ramo`"} for n in range(1, 13)]
        lettura = self.leggi()
        self.senza_verde(lettura, "rosso")
        self.assertNotIn(RIGA_SONAR, lettura.testo())
        self.assertIn("Sonar ha 12 segnalazioni nuove", lettura.testo())
        self.assertIn("- tools/x.py:1 — `Togli @questo 'ramo'`", lettura.testo())
        self.assertIn("- e altri 2", lettura.testo())
        self.github.guasti = {"/annotations"}
        self.assertIn("le segnalazioni di Sonar non si leggono", self.leggi().testo())

    def test_sonar_dice_no_o_copertura_bassa_o_un_punto_da_rivedere(self):
        for scelte, frase in (({"voto": "failure", "sonar": "Failed conditions"}, "Sonar dice di no"),
                              ({"sonar": SONAR_PULITO.replace("100.0%", "40.5%")}, "40.5%"),
                              ({"sonar": SONAR_PULITO.replace("0 Security", "1 Security")}, "1 punti di sicurezza")):
            with self.subTest(frase):
                self.github.giro(**scelte)
                lettura = self.leggi()
                self.senza_verde(lettura, "rosso")
                self.assertIn(frase, lettura.testo())

    def test_nel_dubbio_mai_verde(self):
        self.github.giro(sonar="un riassunto diverso")
        self.senza_verde(self.leggi(), "non so")
        self.assertNotIn(RIGA_SONAR, self.leggi().testo())
        self.github.giro()
        self.github.controlli[COMMIT][0]["name"] = "Un altro nome"
        self.senza_verde(self.leggi(), "non so")

    def test_un_controllo_con_lo_stesso_nome_scritto_da_altri_non_conta(self):
        self.github.giro()
        self.github.controlli[COMMIT][1]["app"]["slug"] = "un-estraneo"
        self.senza_verde(self.leggi(), "attesa")

    def test_conta_l_ultimo_controllo_con_quel_nome(self):
        self.github.giro()
        vecchio = self.github.controlli[COMMIT][0] | {"id": 0, "conclusion": "failure"}
        self.github.controlli[COMMIT].append(vecchio)
        self.assertEqual(self.leggi().stato, "verde")

    def test_giro_in_corso_o_che_non_c_e(self):
        self.senza_verde(self.leggi(), "attesa")
        self.github.giro(stato="in_progress", fine=None)
        self.senza_verde(self.leggi(), "attesa")
        self.assertEqual(self.lancia("1")[0], 3)

    def test_con_il_main_indietro_e_i_numeri_mescolati_non_so(self):
        sporco = SONAR_PULITO.replace("100.0%", "97.0%")
        self.github.giro(sonar=sporco)
        self.assertEqual(self.leggi().stato, "verde")
        self.github.dietro = 2
        self.senza_verde(self.leggi(), "non so")
        self.github.dietro, self.github.main_copia = 0, "Stato di main (copia anonimizzata) 00000000"
        self.senza_verde(self.leggi(), "non so")
        self.github.giro()
        self.assertEqual(self.leggi().stato, "verde")  # 100% e zero ripetute: i numeri non nascondono niente

    def test_un_giro_di_prima_non_vale_per_il_salvataggio_nuovo(self):
        self.github.giro(quando=INIZIO - 10)  # dopo l'ora del salvataggio, ma prima che arrivasse su GitHub
        self.senza_verde(self.leggi(commit=None), "attesa")
        self.senza_verde(self.leggi(commit=ALTRO), "attesa")
        self.github.arrivi = {}
        lettura = self.leggi(commit=None)
        self.senza_verde(lettura, "non so")
        self.assertFalse(lettura.letto)

    def test_risposte_che_non_si_capiscono(self):
        self.github.giro()
        for pezzo, valore in (("activity", "{}"), ("activity", "non json"), ("check-runs", "{}")):
            with self.subTest(pezzo=pezzo, valore=valore):
                vera = self.github.risposta
                self.github.risposta = lambda p, vera=vera, pezzo=pezzo, valore=valore: valore if pezzo in p else vera(p)
                self.assertFalse(self.leggi(commit=None).letto)
                self.github.risposta = vera

    def test_un_ramo_che_non_e_un_lavoro(self):
        self.github.richieste[0]["head"]["ref"] = "altro"
        self.senza_verde(self.leggi(), "non so")


class Comando(Base):
    def test_numero_sbagliato_o_richiesta_che_non_si_legge(self):
        self.assertEqual(self.lancia()[0], 2)
        self.assertEqual(self.lancia("x")[0], 2)
        self.github.guasti = {"pulls"}
        codice, detto = self.lancia("1")
        self.assertEqual(codice, 2)
        self.assertIn("Non riesco a leggere", detto)

    def test_uscita_rossa(self):
        self.github.giro(fine="failure")
        codice, detto = self.lancia("1")
        self.assertEqual(codice, 1)
        self.assertIn(SHA[:8], detto)


class DalTerminale(unittest.TestCase):
    def test_senza_le_parole_giuste_esce_2(self):
        with mock.patch.object(sys, "argv", ["esito_giro", "boh"]), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as uscita, warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            runpy.run_module("tools.esito_giro", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)
