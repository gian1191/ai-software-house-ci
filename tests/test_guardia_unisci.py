"""O37: se lo script che unisce si ferma parte un avviso solo; l'elenco dei servizi li accende insieme, solo sul Mac."""
import contextlib
import io
import runpy
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from tests.test_servizi_installa import Progetto
from tools import guardia_unisci, servizi_elenco, unisci_pronte

ADESSO, DIECI = 1_800_000_000.0, 600


class Guardia(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.registri, self.adesso = Path(temporanea.name), ADESSO
        self.mandati: list[str] = []
        self.telegram = True

    def manda(self, testo):
        self.mandati.append(testo)
        return self.telegram

    def passano(self, minuti, vivo=False, riuscito=True):
        for _ in range(minuti // 10):
            self.adesso += DIECI
            if vivo:
                unisci_pronte.batti(self.registri / "x.json", riuscito, self.adesso)
            riga = guardia_unisci.occhiata(self.registri, self.adesso, self.manda)
        return riga

    def test_finche_e_vivo_tace(self):
        self.assertEqual(self.passano(180, vivo=True), "Tutto a posto.")
        self.assertEqual(self.mandati, [])

    def test_fermo_da_un_ora_un_avviso_solo(self):
        self.passano(30, vivo=True)
        self.passano(60)
        self.assertEqual(self.mandati, [])
        self.assertIn("avviso mandato", self.passano(10))
        self.assertIn("già detto", self.passano(300))
        self.assertEqual(len(self.mandati), 1)
        self.assertIn("da più di un'ora", self.mandati[0])
        self.passano(10, vivo=True)  # torna a posto, poi si ferma di nuovo: è un guaio nuovo
        self.passano(80)
        self.assertEqual(len(self.mandati), 2)

    def test_mai_partito(self):
        self.passano(60)
        self.assertEqual(self.mandati, [])
        self.passano(20)
        self.assertEqual(len(self.mandati), 1)

    def test_tre_giri_andati_male(self):
        self.passano(20, vivo=True, riuscito=False)
        self.assertEqual(self.mandati, [])
        self.passano(60, vivo=True, riuscito=False)
        self.assertEqual(len(self.mandati), 1)
        self.assertIn("3 giri di fila", self.mandati[0])

    def test_se_telegram_non_lo_prende_riprova(self):
        self.telegram = False
        self.assertIn("riprovo", self.passano(90))
        self.telegram, prima = True, len(self.mandati)
        self.passano(60)
        self.assertEqual(len(self.mandati), prima + 1)

    def test_il_computer_dormiva(self):
        self.passano(20, vivo=True)
        self.adesso += 8 * 3600
        self.passano(60)
        self.assertEqual(self.mandati, [])
        self.passano(20)
        self.assertEqual(len(self.mandati), 1)

    def test_dal_comando(self):
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita), contextlib.redirect_stderr(uscita):
            self.assertEqual(guardia_unisci.main(["x"], self.registri), 2)
            with mock.patch.object(unisci_pronte, "perche_non_qui", return_value="qui no"):
                self.assertEqual(guardia_unisci.main([], self.registri), 1)
            self.assertEqual(list(self.registri.iterdir()), [])
            with mock.patch.object(unisci_pronte, "perche_non_qui", return_value=None):
                self.assertEqual(guardia_unisci.main([], self.registri), 0)
        self.assertIn("NON FATTO: qui no", uscita.getvalue())
        self.assertIn("Tutto a posto", uscita.getvalue())

    def test_avvio_come_programma(self):
        with mock.patch.object(sys, "argv", ["guardia_unisci", "x"]), contextlib.redirect_stderr(io.StringIO()), \
                warnings.catch_warnings(), self.assertRaises(SystemExit) as uscita:
            warnings.simplefilter("ignore")
            runpy.run_module("tools.guardia_unisci", run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


class Servizi(unittest.TestCase):
    def test_due_servizi_a_tempo_insieme(self):
        unisci, guardia = servizi_elenco.GRUPPI["unisci"]
        self.assertEqual([(uno.comando[-1], uno.ogni_minuti) for uno in (unisci, guardia)],
                         [("tools.unisci_pronte", 10), ("tools.guardia_unisci", 10)])
        for uno in (unisci, guardia):
            self.assertIn("/opt/homebrew/bin", uno.percorsi_mac)  # solo-mac: ok (PATH del Mac)
            self.assertNotIn(uno, servizi_elenco.SERVIZI)
            for gruppo in set(servizi_elenco.GRUPPI) - {"unisci"}:
                self.assertNotIn(uno.registro, [altro.registro for altro in servizi_elenco.GRUPPI[gruppo]])

    def test_si_accendono_solo_sul_mac(self):
        a = Progetto(self, "launchd")
        self.assertEqual(a.fai("installa", "unisci").returncode, 0)
        accesi = " ".join(r for r in a.di("launchctl") if " bootstrap " in r)  # solo-mac: ok (comando finto)
        self.assertIn("com.ai-software-house.unisci.plist", accesi)
        self.assertIn("com.ai-software-house.guardia-unisci.plist", accesi)
        b = Progetto(self, "systemd")
        esito = b.fai("installa", "unisci")
        self.assertNotEqual(esito.returncode, 0)
        self.assertIn("controllo di sicurezza", esito.stderr)
        self.assertEqual(b.di("systemctl"), [])


if __name__ == "__main__":
    unittest.main()
