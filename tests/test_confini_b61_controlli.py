"""Confini dei controlli che nessuna prova guardava (B61, rilievi R2-8.x): frase lunga, sha vuoto, file senza prove."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import sonar_copertura as sc
from tools import verde_pubblico_prova
from tools.sanitize import sanitize_invented


class ElementoLungoNellaPagina(unittest.TestCase):
    def pulisci(self, html):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "index.html").write_text(html, encoding="utf-8")
            n = sanitize_invented(t, "landing")
            return n, Path(t, "index.html").read_text(encoding="utf-8")

    def test_un_elemento_troppo_lungo_non_si_butta_via_tutto(self):
        lungo = ("Siamo un piccolo laboratorio di quartiere dove ogni giorno prepariamo con cura tanti dolci diversi "
                 "per tutta la famiglia e per gli amici che passano a trovarci dopo il lavoro, chiamaci pure al "
                 "Tel: 0185 770 000 per ordinare")
        self.assertGreater(len(lungo), 140)
        n, uscita = self.pulisci(f"<div><p>{lungo}</p><p>Ciao</p></div>")
        self.assertEqual(n, 1)
        self.assertNotIn("0185", uscita)
        self.assertIn("piccolo laboratorio di quartiere", uscita)  # il resto del paragrafo resta
        self.assertIn("<p>Ciao</p>", uscita)

    def test_un_elemento_corto_si_toglie_intero(self):
        n, uscita = self.pulisci("<ul><li>Dolci fatti a mano</li><li>Tel: 0185 770 000</li></ul>")
        self.assertEqual(n, 1)
        self.assertEqual(uscita.count("<li>"), 1)
        self.assertIn("Dolci fatti a mano", uscita)  # la riga senza dati inventati resta


class ProvaDelVerdePubblico(unittest.TestCase):
    def test_uno_sha_vuoto_non_e_mai_verde(self):
        with tempfile.TemporaryDirectory() as t:
            radice = Path(t)
            verde_pubblico_prova.scrivi(radice, "tema", "")  # file con la sola riga vuota
            self.assertFalse(verde_pubblico_prova.valida(radice, "tema", ""))
            self.assertFalse(verde_pubblico_prova.valida(radice, "tema", "   "))

    def test_lo_stesso_sha_e_verde_uno_diverso_no(self):
        with tempfile.TemporaryDirectory() as t:
            radice = Path(t)
            verde_pubblico_prova.scrivi(radice, "tema", "abc123")
            self.assertTrue(verde_pubblico_prova.valida(radice, "tema", "abc123 "))
            self.assertFalse(verde_pubblico_prova.valida(radice, "tema", "abc124"))


class FileSenzaProveNonPassanoConUnTest(unittest.TestCase):
    def test_un_test_nel_lavoro_non_salva_un_file_senza_prove(self):
        # sviluppo è già peggiorato, il lavoro porta un test: passa solo chi ha prove per i file che tocca
        with mock.patch.object(sc, "copertura", return_value=92.6), mock.patch.object(sc, "senza_test", return_value=["tools/x.py"]), \
                mock.patch.object(sc, "registra_passaggio") as registro, \
                mock.patch.object(sc.test_mirati, "file_cambiati", return_value=["tools/x.py", "tests/test_altro.py"]):
            motivo = sc.motivo_land(Path("."), "origin/main", token="t")
        self.assertIsNotNone(motivo)
        self.assertIn("questi file di codice non hanno nessun test", motivo)
        self.assertIn("tools/x.py", motivo)
        registro.assert_not_called()


if __name__ == "__main__":
    unittest.main()
