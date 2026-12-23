"""C95: la promozione aspetta il suo turno al portiere, ha la precedenza sui controlli, e il portiere non resta
occupato dopo un errore.

Il portiere è vero (tools/pubblico_giro.main) con un blocco vero in una cartella provvisoria; il lavoro dietro al
blocco (giro di main o candidata) è finto, così non serve né git né la rete. L'orologio della promozione è finto.
"""
import contextlib
import fcntl
import io
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from tools import notifica_cliccabile, notifica_mac, promozione_giro, promozione_pubblica as pp, pubblico_giro as giro

ALBERO = "a" * 40
COPIA = "b" * 40


class Portiere(unittest.TestCase):
    """Cartella del portiere provvisoria e lavoro finto dietro al blocco."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.casa = Path(d.name)
        self.lavori = []
        for nome, valore in (("CASA", str(self.casa)), ("PROVA", False),
                             ("giro", lambda: self.lavori.append("giro") or 0),
                             ("candidata", lambda rev, ramo, titolo, guide: self.lavori.append(ramo) or 0)):
            toppa = mock.patch.object(giro, nome, valore)
            toppa.start()
            self.addCleanup(toppa.stop)
        ambiente = mock.patch.dict(os.environ)
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def chiedi(self, *argv):
        with contextlib.redirect_stdout(io.StringIO()) as uscita:
            codice = giro.main(list(argv))
        return codice, uscita.getvalue()

    @contextlib.contextmanager
    def blocco_preso(self):
        with open(self.casa / ".blocco", "w") as blocco:
            fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    def libero(self):
        """Vero se un altro può prendere il blocco adesso."""
        with open(self.casa / ".blocco", "w") as blocco:
            try:
                fcntl.flock(blocco, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return False
            fcntl.flock(blocco, fcntl.LOCK_UN)
            return True

    def in_attesa(self, secondi_fa):
        (self.casa / giro.IN_ATTESA).write_text(f"{time.time() - secondi_fa:.0f} 14/12/2026 14:08:16\n")


class PrecedenzaTest(Portiere):
    def test_promozione_con_blocco_preso_si_mette_in_attesa(self):
        with self.blocco_preso():
            codice, uscita = self.chiedi("--candidata", ALBERO, giro.PROMOZIONE)
        self.assertEqual((codice, uscita.strip()), (3, giro.OCCUPATO))
        self.assertTrue(giro.promozione_in_attesa())

    def test_con_la_promozione_in_attesa_un_controllo_riceve_occupato(self):
        self.in_attesa(60)
        self.assertEqual(self.chiedi("--candidata", ALBERO, "--ramo", "casa/claude-x"), (3, giro.OCCUPATO + "\n"))
        self.assertEqual(self.chiedi("--candidata", ALBERO), (3, giro.OCCUPATO + "\n"))  # sentinella
        self.assertEqual(self.chiedi(), (0, giro.OCCUPATO + "\n"))  # giro di main
        self.assertEqual(self.lavori, [])
        self.assertTrue(self.libero())

    def test_attesa_scaduta_o_illeggibile_non_ferma_nessuno(self):
        self.in_attesa(giro.SCADENZA_ATTESA + 1)
        self.assertEqual(self.chiedi("--candidata", ALBERO, "--ramo", "casa/claude-x")[0], 0)
        self.in_attesa(-120)  # data nel futuro: orologio sbagliato, non vale
        self.assertEqual(self.chiedi()[0], 0)
        for testo in ("", "non è una data"):
            (self.casa / giro.IN_ATTESA).write_text(testo)
            self.assertFalse(giro.promozione_in_attesa())
        self.assertEqual(self.lavori, ["casa/claude-x", "giro"])

    def test_la_promozione_passa_e_toglie_la_sua_attesa(self):
        self.in_attesa(60)
        self.assertEqual(self.chiedi("--candidata", ALBERO, giro.PROMOZIONE)[0], 0)
        self.assertEqual(self.lavori, ["sviluppo"])
        self.assertFalse((self.casa / giro.IN_ATTESA).exists())
        self.assertEqual(self.chiedi("--candidata", ALBERO, giro.PROMOZIONE)[0], 0)  # senza file: nessun errore


class RegistroTest(Portiere):
    def righe(self):
        return [r.split("\t") for r in (self.casa / giro.REGISTRO_BLOCCO).read_text().splitlines()]

    def test_chi_prende_e_lascia_il_blocco(self):
        self.chiedi()
        self.chiedi("--candidata", ALBERO, giro.PROMOZIONE)
        self.chiedi("--candidata", ALBERO, "--ramo", "casa/claude-x")
        self.assertEqual([r[1:3] for r in self.righe()],
                         [["preso", "giro di main"], ["lasciato", "giro di main"],
                          ["preso", "promozione"], ["lasciato", "promozione"],
                          ["preso", "candidata casa/claude-x"], ["lasciato", "candidata casa/claude-x"]])
        self.assertRegex(self.righe()[0][0], r"^\d\d/\d\d/\d{4} \d\d:\d\d:\d\d$")
        self.assertEqual(self.righe()[0][3], f"pid {os.getpid()}")

    def test_il_registro_non_cresce_per_sempre(self):
        (self.casa / giro.REGISTRO_BLOCCO).write_text("vecchia\n" * (giro.RIGHE_REGISTRO + 50))
        self.chiedi()
        righe = self.righe()
        self.assertEqual(len(righe), giro.RIGHE_REGISTRO)
        self.assertEqual(righe[-1][1:3], ["lasciato", "giro di main"])


class ErroreTest(Portiere):
    def test_dopo_un_errore_il_blocco_e_libero_prima_della_notifica(self):
        visto = []

        def rotto(rev, ramo, titolo, guide):
            raise RuntimeError("git clone non riuscito: rete")

        def notifica(comando, esegui, **opzioni):
            visto.append(self.libero())

        with mock.patch.object(giro, "candidata", rotto), mock.patch.object(giro.notifica_mac, "manda", notifica):
            codice, uscita = self.chiedi("--candidata", ALBERO, giro.PROMOZIONE)
        self.assertEqual(codice, 1)
        self.assertEqual(visto, [True])
        self.assertIn("errore: git clone non riuscito", uscita)
        self.assertIn(giro.RIPROVO, (self.casa / "stato.txt").read_text())
        self.assertEqual((self.casa / "notificato.txt").read_text().strip(), "errore git clone non riuscito: rete")
        self.assertEqual([r.split("\t")[1] for r in (self.casa / giro.REGISTRO_BLOCCO).read_text().splitlines()],
                         ["preso", "lasciato"])


class PromozioneInFilaTest(unittest.TestCase):
    """La promozione bussa ogni 30 secondi finché il portiere è occupato, al massimo 8 minuti (orologio finto)."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        script = Path(d.name) / "sync.sh"
        script.write_text("")
        for toppa in (mock.patch.object(pp, "SCRIPT", script),
                      mock.patch.object(pp.promuovi, "albero_filtrato", return_value=ALBERO)):
            toppa.start()
            self.addCleanup(toppa.stop)
        self.adesso, self.pause, self.comandi = 0.0, [], []

    def dormi(self, secondi):
        self.pause.append(secondi)
        self.adesso += secondi

    def portiere(self, *risposte):
        coda = list(risposte)

        def esegui(comando, **opzioni):
            self.comandi.append(comando)
            rc, testo = coda.pop(0) if len(coda) > 1 else coda[0]
            return subprocess.CompletedProcess(comando, rc, stdout=testo, stderr="")
        return esegui

    def candidata(self, esegui):
        return pp.candidata(ALBERO, esegui, dormi=self.dormi, orologio=lambda: self.adesso)

    def test_blocco_preso_per_40_secondi_passa_al_secondo_tentativo(self):
        esegui = self.portiere((3, giro.OCCUPATO + "\n"), (3, giro.OCCUPATO + "\n"),
                               (0, f"candidata: {COPIA}\nCI: VERDE\n"))
        self.assertEqual(self.candidata(esegui), (0, COPIA, "CI: VERDE"))
        self.assertEqual(self.pause, [pp.RIPROVA_OCCUPATO, pp.RIPROVA_OCCUPATO])
        self.assertTrue(all(giro.PROMOZIONE in c for c in self.comandi))

    def test_blocco_preso_per_sempre_rinuncia_dopo_il_tempo_massimo(self):
        esito = self.candidata(self.portiere((3, giro.OCCUPATO + "\n")))
        self.assertEqual(esito, (3, "", giro.OCCUPATO))
        self.assertEqual(sum(self.pause), pp.ATTESA_OCCUPATO)
        self.assertEqual(len(self.comandi), pp.ATTESA_OCCUPATO // pp.RIPROVA_OCCUPATO + 1)

    def test_la_frase_della_rinuncia_resta_quella_di_oggi(self):
        motivo = pp.motivo_ci("c", attesa=0, esegui=self.portiere((3, giro.OCCUPATO)), dormi=self.dormi,
                              orologio=lambda: self.adesso)
        self.assertEqual(motivo, "i controlli sul repo copia pubblico non sono ancora finiti "
                                 f"({giro.OCCUPATO}): riprova tra poco")

    def test_la_ci_in_corso_non_fa_aspettare(self):
        self.assertEqual(self.candidata(self.portiere((3, f"candidata: {COPIA}\nCI IN CORSO\n"))),
                         (3, COPIA, "CI IN CORSO"))
        self.assertEqual(self.pause, [])

    def test_i_numeri_stanno_dentro_il_passo_della_casa(self):
        self.assertEqual((pp.RIPROVA_OCCUPATO, pp.ATTESA_OCCUPATO), (30, 8 * 60))
        self.assertLess(pp.ATTESA_OCCUPATO, promozione_giro.INTERVALLO)
        self.assertLess(pp.ATTESA_OCCUPATO, giro.SCADENZA_ATTESA)


class NotificaConTempoMassimoTest(unittest.TestCase):
    """terminal-notifier che non torna: si va avanti entro 10 secondi e lo si scrive nel registro (stderr)."""

    def test_notifica_che_non_torna(self):
        chiamate = []

        def appeso(comando, **opzioni):
            chiamate.append(opzioni)
            raise subprocess.TimeoutExpired(comando, opzioni["timeout"])

        with mock.patch.object(subprocess, "run", appeso), \
                mock.patch.object(notifica_cliccabile, "sostituisci", return_value=["tn", "-execute", "x"]), \
                contextlib.redirect_stderr(io.StringIO()) as errori:
            notifica_mac._manda_cliccabile(["osascript"], subprocess.run, check=False, timeout=60)
            notifica_cliccabile.sostituisci.return_value = None
            notifica_mac._manda_cliccabile(["osascript"], subprocess.run, check=False)
        self.assertEqual(chiamate, [{"check": False, "timeout": notifica_mac.TEMPO_NOTIFICA}] * 2)
        self.assertEqual(notifica_mac.TEMPO_NOTIFICA, 10)
        self.assertEqual(errori.getvalue().splitlines(),
                         ["notifica: tn non è tornato entro 10 secondi, vado avanti",
                          "notifica: osascript non è tornato entro 10 secondi, vado avanti"])

    def test_tempo_piu_corto_del_chiamante_resta_e_solo_il_vero_run_lo_riceve(self):
        chiamate = []
        with mock.patch.object(subprocess, "run", lambda c, **o: chiamate.append(o)), \
                mock.patch.object(notifica_cliccabile, "sostituisci", return_value=None):
            notifica_mac._manda_cliccabile(["osascript"], subprocess.run, timeout=5)
            notifica_mac._manda_cliccabile(["osascript"], lambda c, **o: chiamate.append(o), stdout=1)
        self.assertEqual(chiamate, [{"timeout": 5}, {"stdout": 1}])


if __name__ == "__main__":
    unittest.main()
