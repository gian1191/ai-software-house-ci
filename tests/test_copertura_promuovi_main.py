import io
import unittest
from contextlib import redirect_stdout
from unittest import mock

from tools import promuovi


# K07: --senza-prove, --senza-ci e --accetto-peggioramento valgono solo con il foglio di emergenza recente:
# queste prove guardano cosa fanno le opzioni, quindi il foglio c'è (finto).
_EMERGENZA = mock.patch.object(promuovi, "emergenza_recente", return_value=True)


def setUpModule():
    _EMERGENZA.start()


def tearDownModule():
    _EMERGENZA.stop()


def esegui(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        codice = promuovi.main(argv)
    return codice, out.getvalue()


class TestPromuoviMain(unittest.TestCase):
    def test_git_fallito_alza_errore_con_comando(self):
        with self.assertRaises(RuntimeError) as c:
            promuovi._git(["rev-parse", "--verify", "ramo-che-non-esiste-xyz"])
        self.assertIn("git rev-parse", str(c.exception))

    def test_da_promuovere_confronta_gli_alberi(self):
        with mock.patch.object(promuovi, "_git", return_value="aaa\n"), \
                mock.patch.object(promuovi, "albero_filtrato", return_value="bbb"):
            self.assertTrue(promuovi.da_promuovere())
        with mock.patch.object(promuovi, "_git", return_value="bbb\n"), \
                mock.patch.object(promuovi, "albero_filtrato", return_value="bbb"):
            self.assertFalse(promuovi.da_promuovere())

    def test_main_senza_pubblica_non_usa_controlli(self):
        with mock.patch.object(promuovi, "promuovi", return_value="esito") as p:
            codice, testo = esegui([])
        self.assertEqual((codice, testo), (0, "esito\n"))
        p.assert_called_once_with(pubblica=False, verifica=None, ci=None)

    def test_main_pubblica_usa_prove_e_ci(self):
        with mock.patch.object(promuovi, "promuovi", return_value="ok") as p:
            codice, _ = esegui(["--pubblica"])
        self.assertEqual(codice, 0)
        args = p.call_args.kwargs
        self.assertTrue(args["pubblica"])
        self.assertTrue(callable(args["verifica"]))
        self.assertTrue(callable(args["ci"]))

    def test_main_senza_ci_e_senza_prove(self):
        with mock.patch.object(promuovi, "promuovi", return_value="ok") as p:
            esegui(["--pubblica", "--senza-ci"])
            self.assertIsNone(p.call_args.kwargs["ci"])
            self.assertIsNotNone(p.call_args.kwargs["verifica"])
            esegui(["--pubblica", "--senza-prove"])
            self.assertIsNone(p.call_args.kwargs["verifica"])

    def test_main_errore_git_da_codice_1(self):
        with mock.patch.object(promuovi, "promuovi", side_effect=RuntimeError("rotto")):
            codice, testo = esegui([])
        self.assertEqual(codice, 1)
        self.assertIn("Promozione non riuscita: rotto", testo)


if __name__ == "__main__":
    unittest.main()
