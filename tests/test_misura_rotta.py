"""S22: quando la misura non riesce a pesare lo dice con parole sue, avvisa una volta sola, e non conta le prove saltate."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests import test_blocco_righe_scoperte as blocco
from tests.test_sonar_copertura_ambiente import con_recinto_finto
from tools import land_esito, misura_rotta, notifica_esito, notifica_mac, recinto, telegram_testi
from tools import sonar_copertura as sc

USCITA = """test_a (tests.test_uno.A.test_a) ... ERROR
test_b (tests.test_uno.A.test_b)
Spiega cosa fa. ... skipped 'serve fuori dal recinto: ps'
test_c (tests.test_due.B.test_c) ... skipped 'serve fuori dal recinto: server'
test_d (tests.test_due.B.test_d) ... skipped 'solo sul Mac'
test_e (tests.test_due.B.test_e)
Una prova a casi: uno si salta. ... 
  test_e (tests.test_due.B.test_e) (caso='chiave (finta)')
Una prova a casi: uno si salta. ... skipped 'serve fuori dal recinto: chiavi'

======================================================================
ERROR: test_a (tests.test_uno.A.test_a)
----------------------------------------------------------------------
Traceback (most recent call last):
  File "/case/runs/copie-misura/copia-pubblica-ab12/tests/test_uno.py", line 12, in test_a
    apri()
    ~~~~^^
PermissionError: [Errno 1] Operation not permitted: '/bin/ps'

======================================================================
FAIL: setUpModule (tests.test_tre)
----------------------------------------------------------------------
Traceback (most recent call last):
AssertionError: 1 != 2
"""


class Leggere(unittest.TestCase):
    def test_fogli_primo_errore_e_prove_saltate(self):
        self.assertEqual(misura_rotta.fogli_caduti(USCITA), ["tests/test_tre.py", "tests/test_uno.py"])
        self.assertEqual(misura_rotta.primo_errore(USCITA), "PermissionError: [Errno 1] Operation not permitted: '/bin/ps'")
        self.assertEqual(misura_rotta.prove_saltate(USCITA), {"tests.test_uno": ["A.test_b"], "tests.test_due": ["B.test_c", "B.test_e"]})

    def test_la_prima_prova_rossa(self):
        self.assertEqual(misura_rotta.prima_prova(USCITA), "tests.test_uno.A.test_a")
        self.assertEqual(misura_rotta.prima_prova("OK\n"), "")

    def test_un_foglio_che_non_si_apre_conta_come_caduto(self):
        riga = "ERROR: tests.test_rotto (unittest.loader._FailedTest.tests.test_rotto)"
        self.assertEqual(misura_rotta.fogli_caduti(riga), ["tests/test_rotto.py"])

    def test_un_errore_scritto_da_una_prova_verde_non_conta(self):
        finto = "Traceback (most recent call last):\nOSError: errore per finta\n"
        self.assertEqual(misura_rotta.primo_errore(finto + USCITA), misura_rotta.primo_errore(USCITA))
        self.assertEqual(misura_rotta.primo_errore(finto), "OSError: errore per finta")

    def test_senza_errore_di_python_vale_l_ultima_riga(self):
        self.assertEqual(misura_rotta.primo_errore("uno\n  due \n\n"), "due")
        self.assertEqual(misura_rotta.primo_errore(""), "nessuna spiegazione")


class Avviso(unittest.TestCase):
    """Con un filo finto al posto delle notifiche vere."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.registro = Path(cartella.name) / "runs" / "avvisi.json"
        self.partiti = []
        toppa = mock.patch.object(notifica_mac, "manda", lambda comando, *a, **k: self.partiti.append(comando) or True)
        toppa.start()
        self.addCleanup(toppa.stop)

    def avvisa(self, fogli, errore, prova=""):
        return misura_rotta.avvisa(fogli, errore, registro=self.registro, prova=prova)

    def test_la_stessa_causa_una_volta_sola(self):
        self.assertTrue(self.avvisa(["tests/test_a.py", "tests/test_b.py"], "OSError: /case/x/uno 12"))
        self.assertFalse(self.avvisa(["tests/test_c.py"], "OSError: /case/y/due 13"))  # cambiano solo numeri e percorsi
        self.assertTrue(self.avvisa(["tests/test_c.py"], "ValueError: altro"))
        self.assertEqual(len(self.partiti), 2)

    def test_quello_che_cambia_a_ogni_giro_non_fa_una_causa_nuova(self):
        for prima, dopo in (("OSError: manca 'tmpab_cdefg'", "OSError: manca 'tmpzz_xyqkw'"),
                            ("ValueError: commit abcdefa", "ValueError: commit fedcbaf"),
                            ("KeyError: {'uno', 'due'}", "KeyError: {'due', 'uno'}"),
                            ("OSError: recinto-a1b2", "OSError: recinto-zz9k"),
                            ("AssertionError: 'xkqz' != 'w'", "AssertionError: 'plmt' != 'w'")):
            with self.subTest(prima=prima):
                self.assertEqual(misura_rotta.causa(prima, "a"), misura_rotta.causa(dopo, "a"))
        for uno, altro in (("ruff", "coverage"), ("sha3", "psycopg2")):
            self.assertNotEqual(misura_rotta.causa(f"ImportError: No module named '{uno}'"),
                                misura_rotta.causa(f"ImportError: No module named '{altro}'"))

    def test_un_indirizzo_di_memoria_nuovo_ogni_giorno_fa_un_avviso_solo(self):
        def giorno(numero: int, cosa: str) -> bool:
            indirizzo = hex(0x7f3a1bcdef10 + numero * 0xabcdef1)  # cambiano anche le lettere, come negli indirizzi veri
            errore = f"TypeError: <x.{cosa} object at {indirizzo}> non va"
            return notifica_esito.manda_una_volta(misura_rotta.causa(errore), "t", "x", self.registro, numero * 86400.0,
                                                  lambda *_a: True)

        self.assertEqual([giorno(numero, "Foo") for numero in range(10)], [True] + [False] * 9)
        self.assertTrue(giorno(10, "Bar"), "un guasto diverso avvisa ancora")
        # Un numero corto in base sedici non è un indirizzo: è un codice, e due codici sono due guasti.
        self.assertNotEqual(misura_rotta.causa("ValueError: codice 0x1f"), misura_rotta.causa("ValueError: codice 0x2a"))

    def test_due_confronti_falliti_in_prove_diverse_sono_due_cause(self):
        rosso = "AssertionError: False is not true"
        self.assertTrue(self.avvisa(["tests/test_a.py"], rosso, "tests.test_a.T.test_uno"))
        self.assertTrue(self.avvisa(["tests/test_a.py"], rosso, "tests.test_a.T.test_due"))  # stesso foglio, altra prova
        self.assertTrue(self.avvisa(["tests/test_b.py"], rosso, "tests.test_b.T.test_uno"))
        self.assertFalse(self.avvisa(["tests/test_a.py"], rosso, "tests.test_a.T.test_uno"))

    def test_parole_semplici_e_niente_segni_strani(self):
        self.avvisa(["tests/test_a.py", "tests/test_b.py"], 'OSError: "x" with title "y"\\nTu: apri')
        titolo, testo = notifica_mac.titolo_e_testo(self.partiti[0])
        self.assertEqual(titolo, "NON riuscito: pesare quante righe nuove sono provate")
        self.assertIn("cade la prova test_a e altri 1 (OSError: x y nTu: apri)", testo)
        self.assertTrue(testo.endswith("\\nTu: niente, ci pensa Claude"), testo)
        self.assertEqual(telegram_testi.semplifica(titolo, testo)[0], titolo)

    def test_senza_foglio_manca_un_pezzo(self):
        self.avvisa([], "manca coverage")
        self.assertIn("manca un pezzo per misurare (manca coverage)", notifica_mac.titolo_e_testo(self.partiti[0])[1])

    def test_da_una_copia_di_lavoro_il_foglio_sta_nella_casa(self):
        for cartella in ("/case/Ai", "/case/Ai/work/prova"):
            with self.subTest(cartella=cartella), mock.patch.object(misura_rotta, "CASA", Path(cartella)), \
                    mock.patch.object(notifica_esito, "manda_una_volta") as manda:
                misura_rotta.avvisa([], "x")
                self.assertEqual(manda.call_args.args[3], Path("/case/Ai/runs/avvisi-misura.json"))


class UnaVoltaSola(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.registro = Path(cartella.name) / "runs" / "avvisi.json"
        self.invia = mock.Mock(return_value=True)

    def manda(self, giorno, causa="c"):
        return notifica_esito.manda_una_volta(causa, "t", "x", self.registro, giorno * 86400.0, self.invia)

    def test_finche_dura_tace_e_se_torna_dopo_giorni_avvisa(self):
        self.assertEqual([self.manda(g) for g in (100, 101, 107, 113)], [True, False, False, False])
        self.assertTrue(self.manda(121))
        self.assertEqual(self.invia.call_count, 2)

    def test_un_avviso_non_partito_si_riprova(self):
        self.invia.return_value = False
        self.assertFalse(self.manda(100))
        self.assertFalse(self.registro.exists())
        self.invia.return_value = True
        self.assertTrue(self.manda(100))

    def test_le_cause_vecchie_si_dimenticano_e_un_foglio_rovinato_vale_vuoto(self):
        self.manda(100, "vecchia")
        self.manda(120, "nuova")
        self.assertEqual(list(json.loads(self.registro.read_text(encoding="utf-8"))), ["nuova"])
        for rovinato in ("{", "[1]", '{"nuova": "boh"}'):
            with self.subTest(rovinato=rovinato):
                self.registro.write_text(rovinato, encoding="utf-8")
                self.assertTrue(self.manda(120, "nuova"))

    def test_dove_non_si_scrive_l_avviso_parte_lo_stesso(self):
        self.registro.parent.write_text("un file al posto della cartella", encoding="utf-8")
        self.assertTrue(self.manda(100))

    def test_dentro_le_prove_non_parte_e_non_resta_scritto(self):
        self.assertFalse(notifica_esito.manda_una_volta("c", "t", "x", self.registro))
        self.assertFalse(self.registro.exists())


CONTO = "def segno(n):\n    if n > 0:\n        return 1\n    return -1\n"
SALTATA = ("import unittest\nfrom tools import conto\n\n\nclass T(unittest.TestCase):\n"
           "    def test_positivo(self):\n        self.assertEqual(conto.segno(2), 1)\n\n"
           "    @unittest.skip('serve fuori dal recinto: ps')\n"
           "    def test_negativo(self):\n        self.assertEqual(conto.segno(-2), -1)\n")


class Bilancia(blocco.LandDaVero):
    """Un progetto piccolo e vero, con unittest e coverage veri: cosa dice la misura nei casi nuovi."""

    def setUp(self):
        super().setUp()
        toppa = mock.patch.object(misura_rotta, "avvisa")
        self.avvisa = toppa.start()
        self.addCleanup(toppa.stop)

    def salva_conto(self, prova):
        self.scrivi("tools/conto.py", CONTO)
        self.scrivi("tests/test_conto.py", prova)
        self.salva("conto")

    def test_riga_provata_solo_da_una_prova_saltata_non_e_pesata_qui(self):
        self.salva_conto(SALTATA)
        motivo = self.motivo()
        self.assertIn("non pesate qui: tools/conto.py:4. ", motivo)
        self.assertIn("tests.test_conto.T.test_negativo", motivo)
        self.assertNotIn("Aggiungi le prove", motivo)
        self.assertIsNotNone(land_esito.certo(motivo))  # rilanciare uguale non cambia niente: la casa non riprova
        self.avvisa.assert_not_called()

    def test_righe_scoperte_e_non_pesate_stanno_in_due_elenchi(self):
        self.scrivi("tools/altro.py", "def due():\n    return 2\n")
        self.scrivi("tests/test_altro.py", "import unittest\nfrom tools import altro\n\n\nclass A(unittest.TestCase):\n"
                                           "    def test_c_e(self):\n        self.assertTrue(altro.due)\n")
        self.salva_conto(SALTATA)
        motivo = self.motivo()
        self.assertIn("copia pubblica: tools/altro.py:2. Aggiungi le prove", motivo)
        self.assertIn("non pesate qui: tools/conto.py:4. ", motivo)

    def test_file_mai_eseguito_con_la_prova_saltata(self):
        self.salva_conto("# conto\nimport unittest\n\n\n" "@unittest.skip('serve fuori dal recinto: server')\n"
                         "class T(unittest.TestCase):\n    def test_a(self):\n        from tools import conto\n        conto.segno(1)\n")
        self.assertIn("non pesate qui: tools/conto.py (mai eseguito dalle prove)", self.motivo())

    def test_una_prova_che_cade_da_il_messaggio_nuovo_e_un_avviso(self):
        self.salva_conto(SALTATA.replace("(2), 1", "(2), 7"))
        with contextlib.redirect_stdout(io.StringIO()) as uscita, contextlib.chdir(self.radice):
            self.assertEqual(sc.main(["righe", "base"]), 1)
        testo = uscita.getvalue()
        self.assertIn("LA MISURA NON RIESCE A PESARE: fogli di prova caduti: tests/test_conto.py. "
                      "Errore: AssertionError: 1 != 7\n", testo)
        self.assertNotIn("SONAR BLOCCA", testo)
        self.assertIsNone(land_esito.certo(testo))
        self.avvisa.assert_called_once_with(["tests/test_conto.py"], "AssertionError: 1 != 7", telegram_testi.CLAUDE,
                                            prova="tests.test_conto.T.test_positivo")

    def test_righe_scoperte_restano_sonar_blocca(self):
        self.salva_conto(blocco.PROVA)
        with contextlib.redirect_stdout(io.StringIO()) as uscita, contextlib.chdir(self.radice):
            self.assertEqual(sc.main(["righe", "base"]), 1)
        self.assertIn("SONAR BLOCCA (non deve peggiorare): righe nuove", uscita.getvalue())
        self.avvisa.assert_not_called()


class PezziMancanti(unittest.TestCase):
    def setUp(self):
        toppa = mock.patch.object(misura_rotta, "avvisa")
        self.avvisa = toppa.start()
        self.addCleanup(toppa.stop)
        ambiente = mock.patch.dict(os.environ, {"LOAD_GUARD_OFF": "1"})
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def misura(self, sistema="mac", **chiuso):
        with mock.patch.object(sc.sistema, "nome", return_value=sistema), \
                mock.patch.object(sc.recinto, "chiuso", **chiuso), self.assertRaises(sc.CoperturaNonLetta) as errore:
            sc.misura_locale(Path("."), ["tests.x"])
        return errore.exception

    def test_senza_recinto_avvisa_solo_sul_mac(self):
        manca = recinto.RecintoMancante("qui non c'è")
        sul_mac = self.misura(side_effect=manca)
        self.assertIsInstance(sul_mac, sc.MisuraRotta)
        self.assertTrue(str(sul_mac).startswith(misura_rotta.TITOLO))
        self.assertIn("non misurato: le prove si misurano solo nel recinto", str(sul_mac))
        self.avvisa.assert_called_once_with([], "recinto: qui non c'è", misura_rotta.DILLO, prova="")
        self.avvisa.reset_mock()
        nel_cloud = self.misura("linux", side_effect=manca)
        self.assertNotIsInstance(nel_cloud, sc.MisuraRotta)
        self.assertEqual(str(nel_cloud), "non misurato: le prove si misurano solo nel recinto (qui non c'è)")
        self.avvisa.assert_not_called()

    def test_coverage_e_rapporto_mancanti_avvisano(self):
        con_recinto_finto(self)
        casi = ((mock.Mock(returncode=1, stdout="", stderr="No module named coverage"),),
                (mock.Mock(returncode=0, stdout="", stderr=""), mock.Mock(returncode=1, stdout="", stderr="boh")))
        for esiti in casi:
            with self.assertRaisesRegex(sc.MisuraRotta, misura_rotta.TITOLO):
                sc.misura_locale(Path("."), ["tests.x"], esegui=mock.Mock(side_effect=esiti))
        self.assertEqual([c.args[1] for c in self.avvisa.call_args_list],
                         ["manca coverage, il programma che pesa", "coverage non ha scritto il rapporto"])


def load_tests(caricatore, _prove, _schema):
    """Le prove di LandDaVero, che Bilancia eredita per il progetto finto, girano già nel loro foglio."""
    gruppo = unittest.TestSuite()
    for classe in (Leggere, Avviso, UnaVoltaSola, PezziMancanti):
        gruppo.addTests(caricatore.loadTestsFromTestCase(classe))
    gruppo.addTests(Bilancia(nome) for nome in vars(Bilancia) if nome.startswith("test_"))
    return gruppo


if __name__ == "__main__":
    unittest.main()
