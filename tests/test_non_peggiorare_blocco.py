import contextlib
import io
import runpy
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

from tests import senza_chiave_sonar
from tools import promozione_giro, promuovi, sonar_copertura


# K07: --senza-prove, --senza-ci e --accetto-peggioramento valgono solo con il foglio di emergenza recente:
# queste prove guardano cosa fanno le opzioni, quindi il foglio c'è (finto).
_EMERGENZA = mock.patch.object(promuovi, "emergenza_recente", return_value=True)


def setUpModule():
    senza_chiave_sonar.setUpModule()
    _EMERGENZA.start()


def tearDownModule():
    _EMERGENZA.stop()
from tools.hooks import non_peggiorare

RADICE = Path(__file__).resolve().parent.parent


class Promozione(unittest.TestCase):
    def main(self, argv):
        with mock.patch.object(promuovi, "promuovi", return_value="ok") as p, contextlib.redirect_stdout(io.StringIO()):
            promuovi.main(argv)
        return p.call_args.kwargs

    def test_senza_prove_non_toglie_il_blocco(self):
        argomenti = self.main(["--pubblica", "--senza-prove", "--senza-ci"])
        self.assertIs(argomenti["blocco"], sonar_copertura.motivo_promozione)

    def test_forzata_avvisa_e_scrive_il_registro(self):
        uscita = io.StringIO()
        with tempfile.TemporaryDirectory() as t, contextlib.chdir(t), contextlib.redirect_stdout(uscita):
            with mock.patch.object(sonar_copertura, "motivo_promozione", return_value="peggiora"):
                with mock.patch.object(promuovi, "promuovi", return_value="ok") as p:
                    promuovi.main(["--pubblica", "--accetto-peggioramento"])
                self.assertIsNone(p.call_args.kwargs["blocco"]("a" * 40))
            promuovi.forzata("b" * 40, lambda c: None)
            registro = Path(promuovi.REGISTRO_FORZATE).read_text(encoding="utf-8")
        self.assertIn("PROMOZIONE FORZATA", uscita.getvalue())
        self.assertEqual(registro.count("\n"), 1)

    def test_il_blocco_ferma_prima_di_scrivere_main(self):
        with mock.patch.object(promuovi, "albero_filtrato", return_value="nuovo"), \
                mock.patch.object(promuovi, "_git", return_value="vecchio\n") as git:
            esito = promuovi.promuovi(pubblica=True, blocco=lambda c: "peggiora")
        self.assertIn("NON fatta", esito)
        self.assertNotIn("push", [chiamata.args[0][0] for chiamata in git.call_args_list])

    def test_la_promozione_automatica_usa_il_blocco(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(promozione_giro, "ramo_base", return_value="sviluppo"), \
                mock.patch.object(promozione_giro, "main_ha_lavoro_non_in_sviluppo", return_value=False), \
                mock.patch.object(promozione_giro.promuovi, "da_promuovere", return_value=True), \
                mock.patch.object(promozione_giro.promozione_pr, "assicura", return_value=None), \
                mock.patch.object(promozione_giro.promuovi, "promuovi", return_value="ferma") as p:
            promozione_giro.passo(Path(t), ora=10000.0)
        self.assertIs(p.call_args.kwargs["blocco"], sonar_copertura.motivo_promozione)


class Hook(unittest.TestCase):
    def azione(self, comando):
        esito = non_peggiorare.da_evento({"tool_input": {"command": comando}})
        return esito and esito[0]

    def test_scavalcare_chiede_conferma(self):
        self.assertEqual(self.azione("python -m tools.promuovi --pubblica --accetto-peggioramento"), "chiedi")
        self.assertEqual(self.azione("SKIP_CHECKS=1 tools/session_sync.sh land x"), "chiedi")
        self.assertEqual(self.azione("RAMO_BASE=sviluppo SONAR_CORREZIONE=1 tools/session_sync.sh land x"), "chiedi")

    def test_senza_prove_avvisa_e_il_resto_passa(self):
        self.assertEqual(self.azione("python -m tools.promuovi --pubblica --senza-prove"), "avvisa")
        self.assertIsNone(self.azione("python -m tools.promuovi --pubblica"))

    def test_il_land_lancia_il_controllo_e_hook_acceso(self):
        self.assertIn("-m tools.sonar_copertura land origin/$BASE",
                      (RADICE / "tools" / "session_sync.sh").read_text(encoding="utf-8"))
        self.assertIn("hooks/non_peggiorare.py", (RADICE / ".claude" / "settings.json").read_text(encoding="utf-8"))


class AvvioDaRigaDiComando(unittest.TestCase):
    def avvia(self, modulo, ingresso=""):
        with mock.patch.object(sys, "argv", [modulo]), mock.patch.object(sys, "stdin", io.StringIO(ingresso)), \
                contextlib.redirect_stdout(io.StringIO()), warnings.catch_warnings(), \
                self.assertRaises(SystemExit) as fine:
            warnings.simplefilter("ignore", RuntimeWarning)
            runpy.run_module(modulo, run_name="__main__")
        return fine.exception.code

    def test_programma_senza_argomenti_spiega_l_uso(self):
        self.assertEqual(self.avvia("tools.sonar_copertura"), 2)

    def test_hook_con_comando_innocuo_lascia_passare(self):
        self.assertEqual(self.avvia("tools.hooks.non_peggiorare", '{"tool_input": {"command": "ls"}}'), 0)


if __name__ == "__main__":
    unittest.main()
