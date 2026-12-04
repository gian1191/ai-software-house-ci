import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import sonar_gate_condizioni as gate


def _stato(*condizioni, status="OK"):
    return {"projectStatus": {"status": status, "conditions": list(condizioni)}}


def _cond(chiave, stato, valore="1", soglia="1", comparatore="GT"):
    return {"metricKey": chiave, "status": stato, "actualValue": valore,
            "errorThreshold": soglia, "comparator": comparatore}


class TestSeparaCondizioni(unittest.TestCase):
    def test_tutte_verdi_nessuna_riga(self):
        self.assertEqual(gate.separa_condizioni(_stato(_cond("a", "OK"))), ([], []))

    def test_una_rossa_con_valore_e_soglia(self):
        bloccanti, _ = gate.separa_condizioni(_stato(_cond("new_security_rating", "ERROR", "5", "1")))
        self.assertEqual(bloccanti, ["new_security_rating: valore 5, soglia > 1"])

    def test_qualunque_condizione_nuova_e_letta(self):
        bloccanti, _ = gate.separa_condizioni(_stato(_cond("condizione_futura", "ERROR", "10", "80", "LT")))
        self.assertEqual(len(bloccanti), 1)
        self.assertIn("condizione_futura", bloccanti[0])

    def test_avviso_conta_come_rossa(self):
        self.assertEqual(len(gate.separa_condizioni(_stato(_cond("a", "WARN")))[0]), 1)

    def test_condizione_ignorata_a_mano_non_conta(self):
        stato = _stato(_cond("new_security_rating", "ERROR"))
        self.assertEqual(gate.separa_condizioni(stato, {"new_security_rating"}), ([], []))

    def test_copertura_informativa_non_blocca(self):
        stato = _stato(_cond("new_coverage", "ERROR", "10", "80", "LT"))
        bloccanti, informative = gate.separa_condizioni(stato, copertura_blocca=False)
        self.assertEqual(bloccanti, [])
        self.assertEqual(len(informative), 1)

    def test_copertura_bloccante_dopo_la_decisione(self):
        stato = _stato(_cond("new_coverage", "ERROR", "10", "80", "LT"))
        bloccanti, informative = gate.separa_condizioni(stato, copertura_blocca=True)
        self.assertEqual(len(bloccanti), 1)
        self.assertEqual(informative, [])


class TestEsito(unittest.TestCase):
    def test_senza_analisi_non_e_superato(self):
        ok, testo = gate.esito({})
        self.assertFalse(ok)
        self.assertIn("analisi", testo)

    def test_verde(self):
        self.assertTrue(gate.esito(_stato(_cond("a", "OK")))[0])

    def test_solo_copertura_rossa_e_informativa(self):
        ok, testo = gate.esito(_stato(_cond("new_coverage", "ERROR", "10", "80", "LT"), status="ERROR"))
        self.assertTrue(ok)
        self.assertIn("Informativa", testo)

    def test_rosso_senza_elenco_blocca_lo_stesso(self):
        ok, testo = gate.esito(_stato(status="ERROR"))
        self.assertFalse(ok)
        self.assertIn("non elenca", testo)

    def test_rosso_con_elenco_lo_mostra(self):
        ok, testo = gate.esito(_stato(_cond("a", "ERROR"), status="ERROR"))
        self.assertFalse(ok)
        self.assertIn("a: valore", testo)


class TestFile(unittest.TestCase):
    def test_ignora_file_assente(self):
        self.assertEqual(gate.chiavi_ignorate(Path("/non/esiste.txt")), set())

    def test_ignora_legge_chiavi_e_commenti(self):
        with tempfile.TemporaryDirectory() as cartella:
            file = Path(cartella) / "ignora.txt"
            file.write_text("# nota\nnew_duplicated_lines_density  # finché si sistema\n\n", encoding="utf-8")
            self.assertEqual(gate.chiavi_ignorate(file), {"new_duplicated_lines_density"})

    def test_copertura_bloccante_solo_se_il_file_esiste(self):
        with tempfile.TemporaryDirectory() as cartella:
            file = Path(cartella) / "blocca.txt"
            self.assertFalse(gate.copertura_bloccante(file))
            file.write_text("soglia_righe_nuove=100\n", encoding="utf-8")
            self.assertTrue(gate.copertura_bloccante(file))


class TestMain(unittest.TestCase):
    def test_uso_sbagliato(self):
        self.assertEqual(gate.main([]), 1)
        self.assertEqual(gate.main(["pr"]), 1)

    def test_senza_token_esce_con_errore(self):
        with mock.patch.dict("os.environ", {}, clear=True), mock.patch.object(gate, "load_dotenv"):
            self.assertEqual(gate.main(["main"]), 1)

    def test_rosso_esce_con_1_e_verde_con_0(self):
        with mock.patch.dict("os.environ", {"SONAR_TOKEN": "t"}), mock.patch.object(gate, "load_dotenv"), \
                mock.patch.object(gate, "chiavi_ignorate", return_value=set()), \
                mock.patch.object(gate, "copertura_bloccante", return_value=False):
            with mock.patch.object(gate, "leggi_stato", return_value=_stato(_cond("a", "ERROR"))):
                self.assertEqual(gate.main(["pr", "7"]), 1)
            with mock.patch.object(gate, "leggi_stato", return_value=_stato(_cond("a", "OK"))):
                self.assertEqual(gate.main(["main"]), 0)


if __name__ == "__main__":
    unittest.main()
