import contextlib
import io
import json
import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import esito_ripreso, fila_prossimo

FINE_OK = {"phase": "session_end", "outcome": "approved"}
FINE_NO = {"phase": "session_end", "outcome": "interrupted"}
INIZIO = {"phase": "session_start"}


class EsitoRipresoTest(unittest.TestCase):
    def setUp(self):
        temporanea = tempfile.TemporaryDirectory()
        self.addCleanup(temporanea.cleanup)
        self.runs = Path(temporanea.name).resolve() / "runs"
        self.cartella = self.runs / "cotti-ordini"
        self.cartella.mkdir(parents=True)
        self.stato = self.cartella / "fila-stato.txt"

    def prepara(self, nome, eventi, riga="finito 2026-12-03 16:18:18 "):
        sessione = f"Casa-{nome}"
        (self.cartella / f"fila-{nome}.log").write_text(f"x\n🧵 Sessione: {sessione}\n", encoding="utf-8")
        (self.runs / sessione).mkdir()
        testo = "non json\n" + "".join(json.dumps(e) + "\n" for e in eventi)
        (self.runs / sessione / "events.jsonl").write_text(testo, encoding="utf-8")
        with open(self.stato, "a", encoding="utf-8") as scritto:
            scritto.write(f"{nome}: {riga}\n")

    def test_segna_solo_gli_approvati_dopo(self):
        self.prepara("buono", [INIZIO, FINE_NO, INIZIO, FINE_OK])
        self.prepara("ancora", [INIZIO, FINE_OK, INIZIO])
        self.prepara("male", [INIZIO, FINE_NO])
        self.prepara("avviato", [FINE_OK], "avviato 2026-12-03 16:00:00")
        self.assertEqual(esito_ripreso.registra(self.stato, "2026-12-03 17:00:00"), ["buono"])
        ultima = self.stato.read_text(encoding="utf-8").splitlines()[-1]
        self.assertEqual(ultima, "buono: finito 2026-12-03 17:00:00 ✅ approvato "
                                 "(ripreso fuori dalla fila, sessione 'Casa-buono')")
        self.assertEqual(esito_ripreso.registra(self.stato), [])

    def test_senza_log_o_nome_fuori_cartella(self):
        self.stato.write_text("../../x: finito 2026\nignoto: finito 2026\nriga senza", encoding="utf-8")
        self.assertEqual(esito_ripreso.registra(self.stato), [])
        self.assertEqual(esito_ripreso.sessione_dell_ordine(self.cartella, "x/../../../fuori"), "")

    def test_stato_senza_a_capo(self):
        self.prepara("buono", [FINE_OK])
        self.stato.write_text("buono: finito 2026", encoding="utf-8")
        self.assertEqual(esito_ripreso.registra(self.stato), ["buono"])
        self.assertEqual(len(self.stato.read_text(encoding="utf-8").splitlines()), 2)

    def test_la_fila_non_rifa_l_ordine_ripreso(self):
        self.prepara("rilavora-a", [FINE_OK])
        (self.cartella / "fila.txt").write_text("rilavora-a.txt\nb.txt\n", encoding="utf-8")
        prima = os.getcwd()
        os.chdir(self.runs.parent)
        self.addCleanup(os.chdir, prima)
        uscita = io.StringIO()
        with contextlib.redirect_stdout(uscita):
            self.assertEqual(fila_prossimo.main(["x", "runs/cotti-ordini/fila.txt", "runs/cotti-ordini/fila-stato.txt"]), 0)
        self.assertEqual(uscita.getvalue().strip(), "b.txt")

    def test_ripresa_avviata_da_riga_di_comando(self):
        """fila-unica.sh chiama il modulo con «python -m tools.esito_interrotta»."""
        modulo = Path(__file__).resolve().parent.parent / "tools" / "esito_interrotta.py"
        with mock.patch("sys.argv", ["x"]), self.assertRaises(SystemExit) as uscita:
            runpy.run_path(str(modulo), run_name="__main__")
        self.assertEqual(uscita.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
