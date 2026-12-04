import json
import tempfile
import unittest
from pathlib import Path

from tools import fila_casa


class TestFilaDallUfficio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runs = Path(self.tmp.name)
        cartella = self.runs / "cotti-ordini"
        cartella.mkdir()
        (cartella / "fila.txt").write_text("a.txt\nb.txt\n", encoding="utf-8")
        (cartella / "a.txt").write_text("SPIEGAZIONE SEMPLICE: cambia il colore. Poi la parte tecnica.", encoding="utf-8")

    def test_la_descrizione_e_la_prima_frase(self):
        self.assertEqual(fila_casa.descrizione(self.runs, "a.txt"), "cambia il colore")

    def test_ordine_senza_file_o_fuori_cartella(self):
        self.assertEqual(fila_casa.descrizione(self.runs, "b.txt"), "")
        self.assertEqual(fila_casa.descrizione(self.runs, "../../etc/passwd"), "")

    def test_la_situazione_porta_la_descrizione(self):
        voci = fila_casa.con_descrizioni(self.runs)
        self.assertEqual([v["descrizione"] for v in voci], ["cambia il colore", ""])

    def test_richiesta_valida(self):
        codice, dati = fila_casa.in_testa_da_richiesta(self.runs, json.dumps({"ordine": "b.txt"}).encode(), "1")
        self.assertEqual((codice, dati["ok"]), (200, True))
        self.assertEqual(fila_casa.leggi_fila(self.runs), ["b.txt", "a.txt"])

    def test_richiesta_senza_intestazione_o_storta(self):
        for corpo, intestazione in ((b'{"ordine": "b.txt"}', None), (b"non json", "1"), (b'{"altro": 1}', "1")):
            self.assertEqual(fila_casa.in_testa_da_richiesta(self.runs, corpo, intestazione)[0], 400)

    def test_ordine_non_piu_in_coda(self):
        codice, dati = fila_casa.in_testa_da_richiesta(self.runs, b'{"ordine": "zzz.txt"}', "1")
        self.assertEqual((codice, dati["ok"]), (409, False))


if __name__ == "__main__":
    unittest.main()
