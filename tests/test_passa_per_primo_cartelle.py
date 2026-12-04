import json
import tempfile
import unittest
from pathlib import Path

from tools.fila_casa import in_testa_da_richiesta, leggi_fila


class TestPassaPerPrimoCartelle(unittest.TestCase):
    def setUp(self):
        """Crea una directory temporanea con la struttura di runs e una fila di test."""
        self.tmpdir = tempfile.TemporaryDirectory()
        self.runs_dir = Path(self.tmpdir.name) / "runs"
        self.cotti_dir = self.runs_dir / "cotti-ordini"
        self.cotti_dir.mkdir(parents=True, exist_ok=True)
        self.fila_path = self.cotti_dir / "fila.txt"

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_ordine_con_cartella_passa(self):
        """Un ordine con una barra può essere messo per primo."""
        # Inizializza la fila con tre ordini
        self.fila_path.write_text("a/1.txt\nb/2.txt\nc/3.txt\n")

        # Richiedi di mettere c/3.txt per primo
        codice, dati = in_testa_da_richiesta(
            self.runs_dir,
            json.dumps({"ordine": "c/3.txt"}).encode(),
            "1"
        )
        self.assertEqual(codice, 200)

        # Verifica che la prima riga della fila sia ora c/3.txt
        fila = leggi_fila(self.runs_dir)
        self.assertEqual(fila[0], "c/3.txt")

    def test_ordini_non_validi_restituiscono_400(self):
        """Ordini con '..' o che iniziano con '/' devono essere rifiutati."""
        # Inizializza la fila (il contenuto non è rilevante per la validazione)
        self.fila_path.write_text("a/1.txt\nb/2.txt\nc/3.txt\n")

        for ordine in ["../x.txt", "/etc/x.txt"]:
            codice, dati = in_testa_da_richiesta(
                self.runs_dir,
                json.dumps({"ordine": ordine}).encode(),
                "1"
            )
            self.assertEqual(codice, 400)

if __name__ == "__main__":
    unittest.main()
