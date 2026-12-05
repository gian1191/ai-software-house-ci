import json
import tempfile
import unittest
from pathlib import Path

from tools import spezzatore_scrivi as s

O = lambda n, t="SPIEGAZIONE SEMPLICE: x\nFILE NUOVO: a\nunittest": {"nome": n, "testo": t}


class ScriviTest(unittest.TestCase):
    def test_scrive_due_validi(self):
        with tempfile.TemporaryDirectory() as d:
            ok, p = s.scrivi(json.dumps([O("a"), O("b")]), Path(d), "g")
            self.assertEqual((ok, p), (True, ["g/1-a.txt", "g/2-b.txt"]))

    def test_accetta_recinzione_e_frasi_attorno(self):
        with tempfile.TemporaryDirectory() as d:
            risposta = "Ecco gli ordini:\n```json\n" + json.dumps([O("a"), O("b")]) + "\n```\nFatto."
            self.assertTrue(s.scrivi(risposta, Path(d), "g")[0])

    def test_risposta_vuota_ha_messaggio_chiaro(self):
        with tempfile.TemporaryDirectory() as d:
            ok, m = s.scrivi("  ", Path(d), "g")
            self.assertFalse(ok)
            self.assertIn("nessuna risposta", m[0])

    def test_difetti_non_scrive(self):
        with tempfile.TemporaryDirectory() as d:
            ok, _ = s.scrivi(json.dumps([O("a"), O("b", "niente")]), Path(d), "g")
            self.assertFalse(ok)
            self.assertFalse((Path(d) / "g").exists())
            self.assertEqual(s.scrivi("no", Path(d), "g"), (False, ["la risposta non è JSON"]))
            self.assertFalse(s.scrivi(json.dumps([O("a")]), Path(d), "g")[0])

    def test_accoda(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "fila.txt"
            f.write_text("z\n", encoding="utf-8")
            s.accoda(f, ["g/1-a.txt", "g/2-b.txt"])
            self.assertEqual(f.read_text().splitlines()[:-1], ["g/1-a.txt", "# g/2-b.txt (IN ATTESA: dopo g/1-a.txt in main; poi togliere il #)"])


if __name__ == "__main__":
    unittest.main()
