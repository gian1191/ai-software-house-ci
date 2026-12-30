import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tests.senza_chiave_sonar import setUpModule  # noqa: F401
from tools import promozione_giro, promozione_pubblica as pp, promuovi, sonar_copertura

ALBERO = "a" * 40
COPIA = "b" * 40


def risposte(*coppie):
    code = list(coppie)

    def esegui(cmd, **kw):
        rc, testo = code.pop(0) if len(code) > 1 else code[0]
        return subprocess.CompletedProcess(cmd, rc, stdout=testo, stderr="")
    return esegui


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.cartella = Path(d.name)
        (self.cartella / "runs").mkdir()
        script = self.cartella / "sync.sh"
        script.write_text("")
        senza = {k: v for k, v in os.environ.items() if k != pp.VARIABILE}
        for toppa in (mock.patch.object(pp, "SCRIPT", script), mock.patch.dict(os.environ, senza, clear=True),
                      mock.patch.object(promuovi, "albero_filtrato", return_value=ALBERO)):
            toppa.start()
            self.addCleanup(toppa.stop)


class InterruttoreTest(Base):
    def test_spento_di_default(self):
        self.assertFalse(pp.attiva(self.cartella))

    def test_acceso_dal_file_e_la_variabile_vince(self):
        (self.cartella / "runs" / pp.INTERRUTTORE).write_text("1\n")
        self.assertTrue(pp.attiva(self.cartella))
        with mock.patch.dict(os.environ, {pp.VARIABILE: "0"}):
            self.assertFalse(pp.attiva(self.cartella))


class CandidataTest(Base):
    def test_verde_con_il_commit_della_copia(self):
        esito = pp.candidata(ALBERO, risposte((0, f"candidata: {COPIA}\nCI: VERDE\n")))
        self.assertEqual(esito, (0, COPIA, "CI: VERDE"))

    def test_albero_strano_e_script_mancante_fermano(self):
        self.assertEqual(pp.candidata("--help")[0], 1)
        with mock.patch.object(pp, "SCRIPT", self.cartella / "non-c-e"):
            self.assertIn("manca lo script", pp.candidata(ALBERO)[2])

    def test_verde_senza_commit_non_vale(self):
        self.assertEqual(pp.candidata(ALBERO, risposte((0, "tutto bene")))[0], 1)

    def test_script_che_non_risponde(self):
        def scade(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, 1)
        self.assertIn("non ha risposto", pp.candidata(ALBERO, scade)[2])


class MotiviTest(Base):
    def test_aspetta_e_poi_verde(self):
        pause = []
        motivo = pp.motivo_ci("c", esegui=risposte((3, "in corso"), (0, f"candidata: {COPIA}\n")), dormi=pause.append)
        self.assertIsNone(motivo)
        self.assertEqual(pause, [pp.PASSO])

    def test_senza_attesa_dice_di_riprovare(self):
        self.assertIn("non sono ancora finiti", pp.motivo_ci("c", attesa=0, esegui=risposte((3, "in corso"))))

    def test_rosso_ferma(self):
        self.assertIn("non superati", pp.motivo_ci("c", esegui=risposte((1, "CI rossa"))))

    def test_sonar_si_legge_sul_progetto_copia_e_poi_torna_quello_di_prima(self):
        visti = []
        def finto(commit):
            visti.append((commit, sonar_copertura.PROGETTO))
            return None
        prima = sonar_copertura.PROGETTO
        with mock.patch.object(sonar_copertura, "motivo_promozione", finto):
            self.assertIsNone(pp.motivo_sonar("c", risposte((0, f"candidata: {COPIA}\n"))))
        self.assertEqual(visti, [(COPIA, pp.PROGETTO)])
        self.assertEqual(sonar_copertura.PROGETTO, prima)

    def test_sonar_non_si_legge_se_la_copia_non_e_verde(self):
        self.assertIn("non sono verdi", pp.motivo_sonar("c", risposte((2, "bloccato dallo scanner"))))


class CollegamentiTest(Base):
    def argomenti(self, *argv):
        with mock.patch.object(promuovi, "promuovi", return_value="ok") as finta:
            self.assertEqual(promuovi.main(list(argv)), 0)
        return finta.call_args.kwargs

    def test_comando_a_mano_con_e_senza_interruttore(self):
        di_sempre = self.argomenti("--pubblica")
        self.assertIsNot(di_sempre["ci"], pp.motivo_ci)
        self.assertIs(di_sempre["blocco"], sonar_copertura.motivo_promozione)
        acceso = self.argomenti("--pubblica", "--verifica-pubblica")
        self.assertIs(acceso["ci"], pp.motivo_ci)
        self.assertIs(acceso["blocco"], pp.motivo_sonar)

    def test_giro_acceso_usa_la_copia_e_non_rilegge_sonar_privato(self):
        (self.cartella / "runs" / pp.INTERRUTTORE).write_text("1")
        viste = {}
        def finta(**kw):
            viste.update(kw)
            return "promosso in main: abc"
        def git(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        with mock.patch.object(promozione_giro, "ramo_base", return_value="sviluppo"), \
             mock.patch.object(promuovi, "da_promuovere", return_value=True), \
             mock.patch.object(promozione_giro.promozione_pr, "assicura", return_value=None), \
             mock.patch.object(promuovi, "promuovi", finta), \
             mock.patch("tools.promozione_allinea.porta_main_in_sviluppo", return_value="allineato"):
            righe = promozione_giro.passo(self.cartella, ora=10000.0, esegui=git)
        self.assertIs(viste["blocco"], pp.motivo_sonar)
        self.assertIsInstance(viste["ci"].__self__, promozione_giro.ProveInsieme)  # C112: legge la copia con motivo_ci
        self.assertIs(viste["ci"].__self__, viste["verifica"].__self__)
        self.assertIn("non riletto", righe[1])


if __name__ == "__main__":
    unittest.main()
