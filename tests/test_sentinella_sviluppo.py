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
        self.in_main = set()  # C97: i commit la cui produzione è già uguale a main
        patcher = mock.patch("tools.promuovi.da_promuovere", lambda s="", m="": s not in self.in_main)
        patcher.start()
        self.addCleanup(patcher.stop)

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
        attesa = sentinella.Attesa("i controlli sul repo copia pubblico non sono ancora finiti (x)")
        self.assertIn("in attesa", self.giro(motivo=attesa))
        self.assertEqual(self.avvisi, [])
        self.assertFalse((self.cartella / "sentinella" / "ultimo").exists())

    def portiere(self, codice, uscita):
        """Un giro intero con un portiere finto che esce con `codice` e stampa `uscita`."""
        finto = mock.Mock(return_value=subprocess.CompletedProcess([], codice, uscita, ""))
        with mock.patch("tools.promuovi.albero_filtrato", lambda sha: "a" * 40):
            return sentinella.giro(lambda sha: sentinella.motivo_sviluppo(sha, lambda a: sentinella.candidata(a, finto)),
                                   lambda t, x: self.avvisi.append((t, x)), GitFinto())

    def test_errore_di_rete_del_portiere_e_un_attesa_non_un_rosso(self):
        """GitHub non risponde: il portiere scrive che riprova. Non è «non promuovibile», e il commit si ricontrolla."""
        self.accendi()
        uscita = ("09/12/2026 10:00:00\nERRORE: gh run list non riuscito: timed out\nriprovo al prossimo giro\n"
                  "giro non riuscito (dettaglio tecnico): gh run list non riuscito: timed out\n"
                  "errore: gh run list non riuscito: timed out\n")
        self.assertIn("in attesa", self.portiere(1, uscita))
        self.assertEqual(self.avvisi, [])
        self.assertFalse((self.cartella / "sentinella" / "ultimo").exists())

    def test_portiere_fermo_senza_parole_private_e_un_attesa(self):
        self.accendi()
        uscita = ("09/12/2026 10:00:00\nFERMO, niente invio: in parole-private.txt servono almeno 2 parole private, "
                  "ne ho trovate 0\nil file sta nella cartella del portiere\nriprovo al prossimo giro\n"
                  "FERMO, niente invio: in parole-private.txt servono almeno 2 parole private, ne ho trovate 0\n")
        self.assertIn("in attesa", self.portiere(1, uscita))
        self.assertEqual(self.avvisi, [])
        self.assertFalse((self.cartella / "sentinella" / "ultimo").exists())

    def test_rosso_vero_del_portiere_avvisa_e_segna_il_commit(self):
        self.accendi()
        for codice, ultima in ((1, "CI della copia ROSSO: giro-9"), (2, "NON inviato: lo scanner ha trovato 1 casi")):
            with self.subTest(codice=codice):
                self.avvisi.clear()
                (self.cartella / "sentinella" / "ultimo").unlink(missing_ok=True)
                self.assertIn("avvisato", self.portiere(codice, f"candidata: {'e' * 40}\npr: 3\n{ultima}\n"))
                self.assertEqual([a[0] for a in self.avvisi], ["Sviluppo non promuovibile"])
                self.assertIn(ultima, self.avvisi[0][1])
                self.assertEqual((self.cartella / "sentinella" / "ultimo").read_text().strip(), SHA)

    def fermo(self, giri, impronta="abc123", errore="gh run list non riuscito: timed out"):
        """Un giro con il portiere che si ferma sullo stesso errore da `giri` giri di fila."""
        uscita = (f"09/12/2026 10:00:00\nERRORE: {errore}\nriprovo al prossimo giro: stesso errore da {giri} "
                  f"giri di fila (impronta {impronta})\ngiro non riuscito (dettaglio tecnico): {errore}\n"
                  f"errore: {errore}\n")
        return self.portiere(1, uscita)

    def test_portiere_fermo_cinque_giri_attesa_il_sesto_avvisa_una_volta(self):
        """G40: cinque giri con lo stesso errore sono un'attesa; dal sesto «non promuovibile», una volta sola."""
        self.accendi()
        for giri in range(1, 6):
            self.assertIn("in attesa", self.fermo(giri))
        self.assertEqual(self.avvisi, [])
        self.assertIn("avvisato", self.fermo(6))
        self.assertEqual(self.avvisi, [("Sviluppo non promuovibile",
                                        f"{SHA[:8]}: il portiere è fermo da 6 giri (errore: gh run list non riuscito: "
                                        "timed out)\nTu: questo errore non passa da solo, guarda stato.txt del portiere")])
        self.assertEqual(len(self.avvisi[0][1].splitlines()) + 1, 3)  # titolo più due righe
        self.assertIn("già avvisato", self.fermo(7))
        self.assertEqual(len(self.avvisi), 1)
        self.assertFalse((self.cartella / "sentinella" / "ultimo").exists())  # il commit si ricontrolla

    def test_errore_diverso_o_giro_riuscito_ripartono_da_capo(self):
        self.accendi()
        self.fermo(6)
        self.assertIn("avvisato", self.fermo(6, impronta="def456", errore="git push non riuscito"))
        self.assertEqual(len(self.avvisi), 2)
        self.assertIn("git push non riuscito", self.avvisi[1][1])
        self.assertIn("in attesa", self.fermo(1))  # il portiere ha ricominciato a contare: il segno si toglie
        self.assertFalse((self.cartella / "sentinella" / "fermo").exists())
        self.assertIn("avvisato", self.fermo(6, impronta="def456", errore="git push non riuscito"))
        self.assertEqual(len(self.avvisi), 3)

    def test_portiere_in_corso_aspetta(self):
        self.accendi()
        self.assertIn("in attesa", self.portiere(3, f"candidata: {'e' * 40}\nCI della copia IN CORSO: giro-4\n"))
        self.assertEqual(self.avvisi, [])
        self.assertFalse((self.cartella / "sentinella" / "ultimo").exists())

    def test_promozione_in_corso_o_fetch_rotto(self):
        self.accendi()
        self.assertIn("promozione è in corso", self.giro(git=GitFinto(promozione=True)))
        self.assertIn("fetch non riuscito", self.giro(git=GitFinto(fetch=1)))
        self.assertEqual(self.controlli, [])

    def test_giro_che_non_compare_ancora_tace_e_il_giro_dopo_ricontrolla(self):
        """C97, l'avviso falso del 14/12: i controlli stanno solo girando."""
        self.accendi()
        uscita = f"candidata: {'e' * 40}\nCI della copia IN CORSO: il giro non compare ancora\n"
        for _ in range(2):
            self.assertIn("in attesa", self.portiere(3, uscita))
        self.assertEqual(self.avvisi, [])
        self.assertFalse((self.cartella / "sentinella" / "ultimo").exists())

    def pubblica_durante_il_controllo(self, motivo, commit=SHA):
        def controlla(sha):
            self.in_main.add(commit)
            return motivo
        git = GitFinto()
        detto = sentinella.giro(controlla, lambda t, x: self.avvisi.append((t, x)), git)
        return detto, git

    def test_lavoro_pubblicato_durante_il_controllo_nessun_avviso(self):
        self.accendi()
        for motivo in ("copertura scesa al 70%", None):
            with self.subTest(motivo=motivo):
                self.in_main.clear()
                (self.cartella / "sentinella" / "ultimo").unlink(missing_ok=True)
                detto, git = self.pubblica_durante_il_controllo(motivo)
                self.assertEqual(detto, f"{SHA[:8]} già pubblicato in main, non avviso")
                self.assertEqual(self.avvisi, [])
                self.assertEqual((self.cartella / "sentinella" / "ultimo").read_text().strip(), SHA)
                self.assertEqual(len([c for c in git.comandi if "fetch" in c]), 2)  # main si rilegge prima di parlare

    def test_pubblicato_uno_sviluppo_piu_nuovo_nessun_avviso(self):
        self.accendi()
        detto, _ = self.pubblica_durante_il_controllo("copertura scesa al 70%", "origin/sviluppo")
        self.assertIn("già pubblicato", detto)
        self.assertEqual(self.avvisi, [])

    def test_portiere_fermo_su_lavoro_gia_pubblicato_tace(self):
        self.accendi()
        self.in_main.add(SHA)
        self.assertIn("già pubblicato", self.fermo(6))
        self.assertEqual(self.avvisi, [])

    def test_main_non_riletto_l_avviso_parte_lo_stesso(self):
        """Senza rete il guasto vero si deve sapere: non si tace solo perché il secondo fetch non riesce."""
        self.accendi()
        git = GitFinto()

        def controlla(sha):
            git.fetch = 1
            return "copertura scesa al 70%"
        sentinella.giro(controlla, lambda t, x: self.avvisi.append((t, x)), git)
        self.assertEqual([a[0] for a in self.avvisi], ["Sviluppo non promuovibile"])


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

    def test_l_attesa_e_un_esito_esplicito(self):
        """C97: chi decide se aspettare guarda il tipo del motivo, non le parole che contiene."""
        def motivo(esito, dettaglio, sonar=None):
            with mock.patch("tools.sonar_copertura.su_progetto"), \
                    mock.patch("tools.sonar_copertura.motivo_promozione", return_value=sonar), \
                    mock.patch("tools.sonar_segnalazioni.dopo_lettura"):
                return sentinella.motivo_sviluppo(SHA, lambda a: (esito, "d" * 40, dettaglio))

        for caso in ((3, "giro-1"), (1, "errore: rete (riprovo al prossimo giro)"),
                     (0, "verde", "Sonar non ha la PR sviluppo→main: riprovo al prossimo giro")):
            with self.subTest(caso=caso):
                self.assertIsInstance(motivo(*caso), sentinella.Attesa)
        for caso in ((1, "CI della copia ROSSO: giro-2"), (0, "verde", "copertura scesa al 70%")):
            with self.subTest(caso=caso):
                self.assertNotIsInstance(motivo(*caso), sentinella.Attesa)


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
        riprova = mock.Mock(return_value=subprocess.CompletedProcess([], 1, "riprovo al prossimo giro\nerrore: rete\n", ""))
        self.assertEqual(sentinella.candidata("a" * 40, riprova), (1, "", "errore: rete (riprovo al prossimo giro)"))
        contato = subprocess.CompletedProcess(
            [], 1, "riprovo al prossimo giro: stesso errore da 4 giri di fila (impronta 0a1b)\nerrore: rete\n", "")
        self.assertEqual(sentinella.candidata("a" * 40, mock.Mock(return_value=contato)),
                         (1, "", "errore: rete (riprovo al prossimo giro: stesso errore da 4 giri di fila (impronta 0a1b))"))
        # la frase conta solo quando il portiere non ha dato un esito: un «in corso» o un verde restano quelli che sono
        for codice in (0, 3):
            r = subprocess.CompletedProcess([], codice, f"riprovo al prossimo giro\ncandidata: {'e' * 40}\nCI: x\n", "")
            self.assertEqual(sentinella.candidata("a" * 40, mock.Mock(return_value=r)), (codice, "e" * 40, "CI: x"))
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
