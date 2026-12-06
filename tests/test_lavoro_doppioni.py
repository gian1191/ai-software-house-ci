"""Test per tools/lavoro_doppioni.py."""
import unittest

from tools.lavoro_doppioni import una_per_titolo


class TestLavoroDoppioni(unittest.TestCase):
    def test_stesso_titolo_resta_la_piu_recente(self):
        sessioni = [{"id": "a", "titolo": "Stesso", "secondi": 100},
                    {"id": "b", "titolo": " stesso ", "secondi": 5}]
        self.assertEqual([s["id"] for s in una_per_titolo(sessioni)], ["b"])

    def test_senza_titolo_restano_tutte(self):
        sessioni = [{"id": "a", "titolo": ""}, {"id": "b"}]
        self.assertEqual(len(una_per_titolo(sessioni)), 2)

    def test_attive_in_cima_poi_per_eta(self):
        sessioni = [{"id": "a", "titolo": "a", "stato": "ferma", "secondi": 50},
                    {"id": "b", "titolo": "b", "stato": "lavora", "secondi": 80},
                    {"id": "c", "titolo": "c", "stato": "attesa", "secondi": 10}]
        self.assertEqual([s["id"] for s in una_per_titolo(sessioni)], ["b", "c", "a"])


if __name__ == "__main__":
    unittest.main()
