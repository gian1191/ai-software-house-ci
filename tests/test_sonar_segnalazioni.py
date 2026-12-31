import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import sonar_segnalazioni as ss, telegram_testi

MOTIVO = "sviluppo porta 1 segnalazioni nuove e 0 punti: correggili (tools/a.py:24 python:S8786)"


class SonarSegnalazioniTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.radice = Path(self.dir.name)
        self.avvisi = []

    def manda(self, titolo, testo):
        self.avvisi.append((titolo, testo))

    def rapporti(self):
        return sorted((self.radice / "runs").glob("sonar-segnalazioni-*.txt"))

    def test_scrive_rapporto_blocco_e_un_solo_avviso(self):
        self.assertTrue(ss.registra(self.radice, MOTIVO, self.manda))
        self.assertFalse(ss.registra(self.radice, MOTIVO, self.manda))
        self.assertEqual(len(self.rapporti()), 1)
        self.assertEqual(len(self.avvisi), 1)
        self.assertIn("python:S8786", self.rapporti()[0].read_text(encoding="utf-8"))
        self.assertTrue((self.radice / "runs" / "sonar-blocco.txt").is_file())

    def test_avviso_dopo_un_ora_dice_che_main_e_fermo_e_non_che_e_riuscito(self):
        ss.registra(self.radice, MOTIVO, self.manda)
        inizio = 1_000_000  # un'ora fissa, scelta dalla prova: niente orologio vero
        os.utime(self.radice / "runs" / "sonar-blocco.txt", (inizio, inizio))
        ss.avvisa_se_fermo_da_un_ora(self.radice, self.manda, adesso=inizio + 2 * ss.UN_ORA + 5)
        prima, resto = telegram_testi.semplifica(*self.avvisi[-1])
        self.assertEqual(prima, "NON pubblicato in main: main fermo per Sonar da più di un'ora")
        self.assertIn("Da 2 ore", resto)
        self.assertTrue(resto.endswith("Tu: chiedi a Claude di correggere i problemi"), resto)

    def test_mai_piu_di_tre_file_e_sovrascrive_il_piu_vecchio(self):
        for n in range(1, 5):
            ss.registra(self.radice, f"{MOTIVO} {n}", self.manda)
            time.sleep(0.02)
        testi = [p.read_text(encoding="utf-8") for p in self.rapporti()]
        self.assertEqual(len(testi), 3)
        self.assertNotIn(f"{MOTIVO} 1\n", testi)
        self.assertIn(f"{MOTIVO} 4\n", testi)

    def test_dopo_lettura_pulita_toglie_solo_il_proprio_blocco(self):
        ss.dopo_lettura(MOTIVO, self.radice, self.manda)
        ss.dopo_lettura(None, self.radice, self.manda)
        self.assertFalse((self.radice / "runs" / "sonar-blocco.txt").exists())
        altro = self.radice / "runs" / "sonar-blocco.txt"
        altro.write_text("Sonar peggiorato dopo la promozione\n", encoding="utf-8")
        ss.dopo_lettura(None, self.radice, self.manda)
        self.assertTrue(altro.exists())
        self.assertFalse(ss.sblocca(self.radice / "inesistente"))

    def test_sblocca_con_cancellazione_che_fallisce_risponde_falso_e_lascia_il_blocco(self):
        # Il blocco è nostro, ma il sistema rifiuta di cancellarlo: sblocca non scoppia, dice Falso e il file resta.
        ss.registra(self.radice, MOTIVO, self.manda)
        blocco = self.radice / "runs" / "sonar-blocco.txt"
        with mock.patch.object(Path, "unlink", side_effect=PermissionError("cancellazione rifiutata")):
            self.assertFalse(ss.sblocca(self.radice))
        self.assertTrue(blocco.is_file())

    def test_altri_motivi_non_fanno_niente(self):
        ss.dopo_lettura("la copertura è più bassa", self.radice, self.manda)
        self.assertFalse((self.radice / "runs").exists())

    def test_errore_di_scrittura_non_blocca(self):
        (self.radice / "runs").write_text("file, non cartella", encoding="utf-8")
        self.assertFalse(ss.registra(self.radice, MOTIVO, self.manda))
        ss.dopo_lettura(MOTIVO, self.radice, self.manda)

    def test_un_avviso_che_si_rompe_non_blocca(self):
        def rotto(titolo, testo):
            raise RuntimeError("avviso rotto")
        ss.dopo_lettura(MOTIVO, self.radice, rotto)

    def test_sotto_prova_la_casa_vera_non_si_tocca(self):
        ss.dopo_lettura(MOTIVO, manda=self.manda)
        self.assertEqual(self.avvisi, [])
