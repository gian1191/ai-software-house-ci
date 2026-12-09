"""Confini dei guardiani (hook) che nessuna prova guardava (B61, rilievo R2-5.13): soglie esatte, file di prova, terza notte."""
import datetime
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "hooks"))
import copertura_mutazioni as cm  # noqa: E402
import copertura_notte as cn  # noqa: E402
import sessione_troppo_lunga as lunga  # noqa: E402
import usa_la_casa  # noqa: E402


class SogliaDelSessantaPerCento(unittest.TestCase):
    def esiti(self, scoperte, totale):
        m = cm.Mutazione("app.py", 3, 4, "==")
        return {"python": [(m, i < scoperte) for i in range(totale)]}

    def test_esattamente_il_sessanta_per_cento_passa(self):
        self.assertEqual(cm.giudica(self.esiti(3, 5)), [])

    def test_appena_sotto_il_sessanta_per_cento_non_passa(self):
        mancanti = cm.giudica(self.esiti(2, 5))
        self.assertIn("le prove si accorgono solo di 2 su 5", mancanti[0])
        self.assertEqual(len(mancanti), 4)  # la frase, più le tre mutazioni vive


class ContestoUgualeAllaSoglia(unittest.TestCase):
    def test_attesa_con_contesto_uguale_alla_soglia_passa(self):
        self.assertIsNone(lunga.decidi_attesa(lunga.SOGLIA_CONTESTO, False))
        self.assertEqual(lunga.decidi_attesa(lunga.SOGLIA_CONTESTO + 1, False)[0], "blocca")

    def test_messaggio_con_contesto_uguale_alla_soglia_passa(self):
        self.assertIsNone(lunga.decidi(0, False, contesto=lunga.SOGLIA_CONTESTO))
        self.assertEqual(lunga.decidi(0, False, contesto=lunga.SOGLIA_CONTESTO + 1)[0], "blocca")

    def test_token_uguali_alla_soglia_passano(self):
        self.assertIsNone(lunga.decidi(lunga.SOGLIA_TOKEN, False))
        self.assertEqual(lunga.decidi(lunga.SOGLIA_TOKEN + 1, False)[0], "blocca")


class FileDiProvaFuoriDaTests(unittest.TestCase):
    def test_un_file_test_fuori_dalla_cartella_tests_si_scrive_a_mano(self):
        self.assertIsNone(usa_la_casa.decidi("Write", "src/test_nuovo.py", []))
        self.assertIsNone(usa_la_casa.decidi("Write", "/progetto/lib/test_altro.js", []))

    def test_un_file_di_codice_normale_resta_bloccato(self):
        self.assertEqual(usa_la_casa.decidi("Write", "src/nuovo.py", [])[0], "blocca")
        self.assertEqual(usa_la_casa.decidi("Write", "src/contest_nuovo.py", [])[0], "blocca")


class AvvisoSoloAllaTerzaNotte(unittest.TestCase):
    def test_alla_quarta_notte_l_avviso_non_si_ripete(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t).resolve()
            progetto = d / "app"
            progetto.mkdir()
            (progetto / "house-config.json").write_text("{}")
            registro, stato, avvisi = d / "r" / "p.txt", d / "s.json", d / "a.txt"
            registro.parent.mkdir()
            registro.write_text(f"{progetto}\n")
            notte = datetime.datetime(2026, 12, 5, 1, 30)
            for giorno in range(5):
                with redirect_stdout(io.StringIO()):
                    cn.giro(lambda g=giorno: notte + datetime.timedelta(days=g), registro, stato, avvisi,
                            lambda p: (3, "FAIL"), lambda p, u: None)
                righe = avvisi.read_text(encoding="utf-8").splitlines() if avvisi.exists() else []
                self.assertEqual(len(righe), 0 if giorno < 2 else 1, f"notte {giorno + 1}")
            self.assertEqual(json.loads(stato.read_text())[str(progetto)]["notti"], 5)


if __name__ == "__main__":
    unittest.main()
