"""Elenco dell'archivio per l'Ufficio."""
import tempfile
import unittest
from pathlib import Path

from tools import archivio_destino_elenco as elenco
from tools import archivio_destino_lavoro as lavoro
from tools import pulizia_sessioni_archivia as pa


class ElencoTest(unittest.TestCase):
    def test_destino_scelto_e_non_scelto(self):
        with tempfile.TemporaryDirectory() as tmp:
            runs = Path(tmp)
            voci = [{"sessione": n, "ordine": "", "motivo": "m", "tipo": pa.SCARTATA, "commit": "c",
                     "archiviata": "20261201", "scadenza": "20261231", "stato": pa.IN_ARCHIVIO} for n in ("a", "b")]
            pa.scrivi_registro(runs, voci)
            lavoro.segna(runs, "a", destino="rilavorazione", perche="piccolo")
            righe = elenco.elenco(runs)
        self.assertEqual([r["sessione"] for r in righe], ["b", "a"])
        self.assertEqual(righe[1]["destino"], "rilavorazione")
        self.assertIn("prossimo giro", righe[0]["destino"])


if __name__ == "__main__":
    unittest.main()
