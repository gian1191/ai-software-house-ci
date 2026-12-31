import io
import subprocess
import unittest
from unittest import mock

from tools import promozione_verifica, promuovi
from tools.prove_senza_suite import Scelta


def esegui_con(esiti):
    """esiti: codice di ritorno per ogni passo, nell'ordine (archivio, tar, compile, prove)."""
    coda = list(esiti)
    def esegui(cmd, *a, **k):
        rc = coda.pop(0)
        return subprocess.CompletedProcess(cmd, rc, stdout=b"" if cmd[0] == "git" else "errore finto", stderr="")
    return esegui


class VerificaTest(unittest.TestCase):
    def prova(self, esiti, con_prove=True):
        with mock.patch.object(promozione_verifica.Path, "is_dir", return_value=con_prove):
            return promozione_verifica.verifica("albero", None, esegui_con(esiti), mirati=False)

    def test_tutto_bene(self):
        self.assertIsNone(self.prova([0, 0, 0, 0]))

    def test_codice_che_non_si_legge(self):
        self.assertIn("non si legge", self.prova([0, 0, 1]))

    def test_prove_che_falliscono(self):
        self.assertIn("le prove falliscono", self.prova([0, 0, 0, 1]))

    def test_senza_prove_non_si_promuove(self):
        self.assertIn("non ci sono le prove", self.prova([0, 0, 0], con_prove=False))


class VerificaMirataTest(unittest.TestCase):
    def prova(self, file_cambiati, scelta):
        lanciati = []
        def esegui(cmd, *a, **k):
            lanciati.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout=file_cambiati if cmd[:2] == ["git", "diff"] else b"", stderr="")
        with mock.patch.object(promozione_verifica.Path, "is_dir", return_value=True), \
             mock.patch.object(promozione_verifica.prove_senza_suite, "scegli", return_value=scelta), \
             mock.patch("sys.stdout", new_callable=io.StringIO):
            esito = promozione_verifica.verifica("albero", None, esegui, mirati=True)
        return esito, lanciati[-1]

    def test_lancia_solo_i_moduli_scelti(self):
        esito, comando = self.prova("tools/a.py\n", Scelta(moduli=["test_a"]))
        self.assertIsNone(esito)
        self.assertEqual(comando[-2:], ["unittest", "tests.test_a"])

    def test_la_pubblicazione_prova_in_primo_piano_ma_sempre_dalla_fila(self):
        """C114: sui processori lenti del Mac le stesse prove duravano il triplo."""
        _, comando = self.prova("tools/a.py\n", Scelta(moduli=["test_a", "test_b"]))
        self.assertEqual(comando[1:], ["-m", "tools.load_guard", "run", "suite", "primo-piano", "--", comando[0],
                                       "-m", "unittest", "tests.test_a", "tests.test_b"])

    def test_chi_prova_senza_pubblicare_resta_in_secondo_piano(self):
        with mock.patch.object(promozione_verifica, "verifica", return_value=None) as verifica:
            self.assertIsNone(promozione_verifica.come_la_pubblicazione(albero="albero"))
        self.assertIs(verifica.call_args.kwargs["primo_piano"], False)

    def test_in_secondo_piano_il_comando_e_quello_di_sempre(self):
        lanciati = []

        def esegui(cmd, *a, **k):
            lanciati.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        with mock.patch.object(promozione_verifica.Path, "is_dir", return_value=True):
            self.assertIsNone(promozione_verifica.verifica("albero", None, esegui, mirati=False, primo_piano=False))
        self.assertEqual(lanciati[-1][2:6], ["tools.load_guard", "run", "suite", "--"])

    def test_python_senza_prove_ferma_senza_lanciare_niente(self):
        esito, comando = self.prova("tools/a.py\n", Scelta(bloccanti=["tools/a.py"]))
        self.assertIn("tools/a.py", esito)
        self.assertNotIn("tools.load_guard", comando)

    def test_niente_da_lanciare_non_diventa_suite_intera(self):
        esito, comando = self.prova("a.txt\n", Scelta(senza_prove=["a.txt"]))
        self.assertIsNone(esito)
        self.assertNotIn("tools.load_guard", comando)


class PromuoviConVerificaTest(unittest.TestCase):
    def test_verifica_negativa_blocca_prima_del_commit(self):
        chiamate = []
        def finto_git(args, env=None, input_=None):
            chiamate.append(args[0])
            if args[0] == "rev-parse" and "^{tree}" in args[1]:
                return "vecchio\n"
            if args[0] == "diff":
                return " 1 file changed\n"
            return "x\n"
        with mock.patch.object(promuovi, "albero_filtrato", return_value="nuovo"), mock.patch.object(promuovi, "_git", finto_git):
            esito = promuovi.promuovi(pubblica=True, verifica=lambda albero: "prove rotte")
        self.assertIn("NON fatta", esito)
        self.assertNotIn("commit-tree", chiamate)
        self.assertNotIn("push", chiamate)


if __name__ == "__main__":
    unittest.main()
