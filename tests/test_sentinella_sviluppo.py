"""Sentinella di sviluppo (tools/sentinella_sviluppo.py) con un giro finto: nessuna rete, nessun avviso vero."""
import contextlib
import io
import os
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import sentinella_sviluppo as sentinella

SHA = "c" * 40


class GitFinto:
    """Risponde a pgrep e git come farebbe il Mac, con «sviluppo» avanti di `avanti` commit."""

    def __init__(self, avanti="2", fetch=0, promozione=False):
        self.avanti, self.fetch, self.promozione, self.comandi = avanti, fetch, promozione, []

    def __call__(self, comando, **_):
        self.comandi.append(comando)
        if comando[0] == "pgrep":
            return subprocess.CompletedProcess(comando, 0 if self.promozione else 1)
        if "fetch" in comando:
            return subprocess.CompletedProcess(comando, self.fetch, "", "")
        if "rev-parse" in comando:
            return subprocess.CompletedProcess(comando, 0, SHA + "\n", "")
        return subprocess.CompletedProcess(comando, 0, self.avanti + "\n", "")


class GiroTest(unittest.TestCase):
    def setUp(self):
        self.cartella = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.cartella)], check=False)
        patcher = mock.patch.object(sentinella, "CARTELLA", self.cartella / "sentinella")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.avvisi, self.controlli = [], []

    def accendi(self, valore="1"):
        (self.cartella / "sentinella").mkdir(exist_ok=True)
        (self.cartella / "sentinella" / "attivo").write_text(valore + "\n", encoding="utf-8")

    def giro(self, motivo=None, git=None):
        def controlla(sha):
            self.controlli.append(sha)
            return motivo
        return sentinella.giro(controlla, lambda t, x: self.avvisi.append((t, x)), git or GitFinto())

    def test_interruttore_spento_non_fa_niente(self):
        git = GitFinto()
        self.assertIn("spenta", self.giro(git=git))
        self.accendi("0")
        self.assertIn("spenta", self.giro(git=git))
        self.assertEqual((git.comandi, self.avvisi), ([], []))

    def test_niente_di_nuovo_nessun_invio(self):
        self.accendi()
        self.assertIn("niente in più", self.giro(git=GitFinto(avanti="0")))
        self.assertEqual((self.controlli, self.avvisi), ([], []))

    def test_lavoro_nuovo_un_invio_solo_anche_due_volte(self):
        self.accendi()
        self.assertIn("avvisato", self.giro())
        self.assertIn("già controllato", self.giro())
        self.assertEqual(self.controlli, [SHA])
        self.assertEqual(self.avvisi, [("Sviluppo verde", f"{SHA[:8]}: copertura e Sonar a posto, si può promuovere")])
        self.assertEqual((self.cartella / "sentinella" / "ultimo").read_text().strip(), SHA)

    def test_giro_rosso_avvisa_con_il_motivo(self):
        self.accendi()
        self.giro(motivo="copertura scesa al 70%")
        self.assertEqual(self.avvisi, [("Sviluppo non promuovibile", f"{SHA[:8]}: copertura scesa al 70%")])

    def test_in_attesa_non_avvisa_e_riprova(self):
        self.accendi()
        self.assertIn("in attesa", self.giro(motivo="i controlli sul repo copia pubblico non sono ancora finiti (x)"))
        self.assertEqual(self.avvisi, [])
        self.assertFalse((self.cartella / "sentinella" / "ultimo").exists())

    def test_promozione_in_corso_o_fetch_rotto(self):
        self.accendi()
        self.assertIn("promozione è in corso", self.giro(git=GitFinto(promozione=True)))
        self.assertIn("fetch non riuscito", self.giro(git=GitFinto(fetch=1)))
        self.assertEqual(self.controlli, [])


class MotivoTest(unittest.TestCase):
    def setUp(self):
        for nome, valore in (("albero_filtrato", lambda sha: "a" * 40),):
            patcher = mock.patch("tools.promuovi." + nome, valore)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_attesa_rosso_e_verde(self):
        self.assertIn("non sono ancora finiti", sentinella.motivo_sviluppo(SHA, lambda a: (3, "", "giro-1")))
        self.assertIn("non superati: giro-2", sentinella.motivo_sviluppo(SHA, lambda a: (1, "", "giro-2")))
        with mock.patch("tools.sonar_copertura.su_progetto") as progetto, \
                mock.patch("tools.sonar_copertura.motivo_promozione", return_value=None) as leggi, \
                mock.patch("tools.sonar_segnalazioni.dopo_lettura") as dopo:
            self.assertIsNone(sentinella.motivo_sviluppo(SHA, lambda a: (0, "d" * 40, "verde")))
        progetto.assert_called_once_with("gian1191_ai-software-house-ci")
        leggi.assert_called_once_with("d" * 40)
        dopo.assert_called_once_with(None)


class CandidataTest(unittest.TestCase):
    def test_chiama_il_portiere_del_progetto(self):
        r = subprocess.CompletedProcess([], 0, f"candidata: {'e' * 40}\npr: 3\nCI della copia VERDE: giro\n", "")
        esegui = mock.Mock(return_value=r)
        self.assertEqual(sentinella.candidata("a" * 40, esegui), (0, "e" * 40, "CI della copia VERDE: giro"))
        comando = esegui.call_args.args[0]
        self.assertEqual(comando[1:4], ["-B", "-m", "tools.pubblico_giro"])
        self.assertEqual(esegui.call_args.kwargs["cwd"], str(sentinella.RADICE))

    def test_risposte_strane(self):
        verde_senza_commit = mock.Mock(return_value=subprocess.CompletedProcess([], 0, "", ""))
        self.assertEqual(sentinella.candidata("a" * 40, verde_senza_commit)[2],
                         "il portiere dice verde ma non quale commit ha controllato")
        rosso = mock.Mock(return_value=subprocess.CompletedProcess([], 1, "", "errore: rete\n"))
        self.assertEqual(sentinella.candidata("a" * 40, rosso), (1, "", "errore: rete"))
        vuoto = mock.Mock(return_value=subprocess.CompletedProcess([], 2, "", ""))
        self.assertEqual(sentinella.candidata("a" * 40, vuoto), (2, "", "nessuna spiegazione"))
        rotto = mock.Mock(side_effect=subprocess.TimeoutExpired("x", 1))
        self.assertIn("TimeoutExpired", sentinella.candidata("a" * 40, rotto)[2])


class InstallaEAvvioTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(subprocess.run, ["rm", "-rf", str(self.tmp)], check=False)
        patcher = mock.patch.object(sentinella, "CARTELLA", self.tmp / "sentinella")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_mac_scrive_il_plist_e_lo_accende(self):
        esegui = mock.Mock(return_value=subprocess.CompletedProcess([], 0, "", ""))
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(sentinella.installa(self.tmp, esegui, "darwin"), 0)
        plist = (self.tmp / "Library" / "LaunchAgents" / f"{sentinella.ETICHETTA}.plist").read_text()
        self.assertIn("<string>tools.sentinella_sviluppo</string>", plist)
        self.assertIn("<integer>1200</integer>", plist)
        self.assertIn("installata", uscita.getvalue())
        self.assertEqual([c.args[0][1] for c in esegui.call_args_list], ["bootout", "bootstrap"])

    def test_mac_launchd_dice_di_no(self):
        esegui = mock.Mock(return_value=subprocess.CompletedProcess([], 5, "", "no"))
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(sentinella.installa(self.tmp, esegui, "darwin"), 5)
        self.assertIn("launchd ha detto di no", uscita.getvalue())

    def test_linux_dice_cosa_manca_e_non_installa(self):
        esegui = mock.Mock()
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(sentinella.installa(self.tmp, esegui, "linux"), 1)
        self.assertIn("O05", uscita.getvalue())
        esegui.assert_not_called()
        self.assertFalse((self.tmp / "Library").exists())

    def test_main(self):
        with mock.patch.object(sentinella, "installa", return_value=0) as installa:
            self.assertEqual(sentinella.main(["installa"]), 0)
        installa.assert_called_once_with()
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            self.assertEqual(sentinella.main([]), 0)  # interruttore assente: spenta
            with mock.patch.object(sentinella, "giro", side_effect=RuntimeError("guasto")):
                self.assertEqual(sentinella.main([]), 1)
        self.assertIn("spenta", uscita.getvalue())
        self.assertIn("giro non riuscito: RuntimeError: guasto", uscita.getvalue())

    def test_avvio_come_programma(self):
        with mock.patch.dict(os.environ, {"SENTINELLA_CARTELLA": str(self.tmp / "s")}), \
                mock.patch.object(sys, "argv", ["sentinella_sviluppo"]), mock.patch.dict(sys.modules), \
                contextlib.redirect_stdout(io.StringIO()) as uscita, self.assertRaises(SystemExit) as fine:
            sys.modules.pop("tools.sentinella_sviluppo", None)
            runpy.run_module("tools.sentinella_sviluppo", run_name="__main__")
        self.assertEqual(fine.exception.code, 0)
        self.assertIn("spenta", uscita.getvalue())


if __name__ == "__main__":
    unittest.main()
