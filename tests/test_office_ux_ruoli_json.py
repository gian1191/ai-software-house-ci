"""Test di validazione per templates/office/app_ruoli.json.

Verifica che il file JSON si legga correttamente e contenga la struttura
attesa con colori 'scena' tutti univoci.
"""
import json
import unittest
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent.parent
RUOLI_PATH = REPO_ROOT / "templates" / "office" / "app_ruoli.json"


class TestOfficeUxRuoliJson(unittest.TestCase):
    """Verifica la struttura e l'unicità dei colori in app_ruoli.json."""

    def setUp(self):
        """Legge e decodifica il file JSON una sola volta."""
        self.assertTrue(RUOLI_PATH.exists(), f"File non trovato: {RUOLI_PATH}")
        self.data = json.loads(RUOLI_PATH.read_text(encoding="utf-8"))

    def test_file_si_legge_e_decodifica(self):
        """Il file esiste ed è JSON valido (già verificato in setUp)."""
        self.assertIsInstance(self.data, dict)

    def test_ruoli_lista_di_10_con_campi_richiesti(self):
        """'ruoli' è una lista di 10 elementi, ciascuno con id, sigla, forma, scena, scheda."""
        self.assertIn("ruoli", self.data)
        ruoli = self.data["ruoli"]
        self.assertIsInstance(ruoli, list)
        self.assertEqual(len(ruoli), 10)

        required_keys = {"id", "sigla", "forma", "scena", "scheda"}
        for i, ruolo in enumerate(ruoli):
            with self.subTest(indice=i, id=ruolo.get("id")):
                self.assertIsInstance(ruolo, dict)
                self.assertEqual(set(ruolo.keys()), required_keys)
                # Verifica che i valori non siano vuoti
                for key in required_keys:
                    self.assertTrue(ruolo[key], f"Campo {key} vuoto in ruolo {i}")

    def test_riserva_lista_di_4_con_campi_richiesti(self):
        """'riserva' è una lista di 4 elementi, ciascuno con id, scena, scheda."""
        self.assertIn("riserva", self.data)
        riserva = self.data["riserva"]
        self.assertIsInstance(riserva, list)
        self.assertEqual(len(riserva), 4)

        required_keys = {"id", "scena", "scheda"}
        for i, r in enumerate(riserva):
            with self.subTest(indice=i, id=r.get("id")):
                self.assertIsInstance(r, dict)
                self.assertEqual(set(r.keys()), required_keys)
                for key in required_keys:
                    self.assertTrue(r[key], f"Campo {key} vuoto in riserva {i}")

    def test_neutro_oggetto_con_scena_e_scheda(self):
        """'neutro' è un oggetto con chiavi scena e scheda."""
        self.assertIn("neutro", self.data)
        neutro = self.data["neutro"]
        self.assertIsInstance(neutro, dict)
        self.assertEqual(set(neutro.keys()), {"scena", "scheda"})
        self.assertTrue(neutro["scena"])
        self.assertTrue(neutro["scheda"])

    def test_tutti_i_colori_scena_sono_univoci(self):
        """Tutti i 15 valori 'scena' (10 ruoli + 4 riserve + 1 neutro) sono diversi tra loro."""
        scene = []

        # Ruoli
        for ruolo in self.data["ruoli"]:
            scene.append(ruolo["scena"])

        # Riserve
        for r in self.data["riserva"]:
            scene.append(r["scena"])

        # Neutro
        scene.append(self.data["neutro"]["scena"])

        self.assertEqual(len(scene), 15, "Totale colori scena deve essere 15")
        self.assertEqual(len(set(scene)), 15, f"Colori scena duplicati: {[c for c in scene if scene.count(c) > 1]}")


if __name__ == "__main__":
    unittest.main()
