"""Test per le nuove voci ROLES e NODE_LABEL in templates/office/office.js."""
import re
import unittest
from pathlib import Path


class TestOfficeRoles(unittest.TestCase):
    """Verifica che le nuove voci ROLES e NODE_LABEL siano presenti e corrette."""

    @classmethod
    def setUpClass(cls):
        cls.js_path = Path("templates/office/office.js")
        cls.content = cls.js_path.read_text(encoding="utf-8")

        # Estrae l'oggetto ROLES
        roles_match = re.search(r"const ROLES\s*=\s*(\{[\s\S]*?^\});", cls.content, re.MULTILINE)
        if not roles_match:
            raise ValueError("Impossibile trovare const ROLES in office.js")
        roles_js = roles_match.group(1)
        cls.roles = cls._parse_js_object(roles_js)

        # Estrae l'oggetto NODE_LABEL
        label_match = re.search(r"const NODE_LABEL\s*=\s*(\{[\s\S]*?^\});", cls.content, re.MULTILINE)
        if not label_match:
            raise ValueError("Impossibile trovare const NODE_LABEL in office.js")
        label_js = label_match.group(1)
        cls.node_label = cls._parse_js_object(label_js)

    @staticmethod
    def _parse_js_object(js_text: str) -> dict:
        """Parser minimale per object literal JS -> dict Python.
        Gestisce stringhe, numeri, booleani, null, array e oggetti annidati.
        Non esegue codice, fa solo parsing strutturale."""
        # Sostituisce chiavi non quotate: { key: value } -> { "key": value }
        js_text = re.sub(r"([a-zA-Z_$][\w$]*)\s*:", r'"\1":', js_text)
        # Sostituisce true/false/null
        js_text = js_text.replace("true", "True").replace("false", "False").replace("null", "None")
        # Valuta in modo sicuro: solo literal
        return eval(js_text, {"__builtins__": {}}, {})

    def test_roles_has_new_keys(self):
        """ROLES contiene le chiavi planner, researcher, skeptic, synthesizer."""
        for key in ("planner", "researcher", "skeptic", "synthesizer"):
            with self.subTest(key=key):
                self.assertIn(key, self.roles, f"Manca la chiave {key} in ROLES")

    def test_roles_entries_have_required_fields(self):
        """Ogni nuova voce ha tutti i campi richiesti."""
        required = ("name", "title", "color", "hair", "dark", "pants", "home", "desk", "door", "visit")
        for key in ("planner", "researcher", "skeptic", "synthesizer"):
            with self.subTest(key=key):
                entry = self.roles[key]
                for field in required:
                    self.assertIn(field, entry, f"Manca campo {field} in {key}")

    def test_roles_desk_values(self):
        """I valori desk sono quelli attesi."""
        expected = {
            "planner": "desk-planner",
            "researcher": "desk-researcher",
            "skeptic": "desk-skeptic",
            "synthesizer": "desk-synthesizer",
        }
        for key, expected_desk in expected.items():
            with self.subTest(key=key):
                self.assertEqual(self.roles[key]["desk"], expected_desk)

    def test_roles_colors_are_distinct(self):
        """I quattro colori sono diversi tra loro."""
        colors = [self.roles[k]["color"] for k in ("planner", "researcher", "skeptic", "synthesizer")]
        self.assertEqual(len(set(colors)), 4, f"Colori duplicati: {colors}")

    def test_roles_home_y_is_in_front_of_desk(self):
        """Le posizioni home delle nuove voci hanno y = 95.5 (davanti alla scrivania, dentro la stanza Squadra)."""
        for key in ("planner", "researcher", "skeptic", "synthesizer"):
            with self.subTest(key=key):
                home = self.roles[key]["home"]
                self.assertIsInstance(home, (list, tuple), f"home non è lista/tupla in {key}")
                self.assertEqual(len(home), 2, f"home non ha 2 elementi in {key}")
                self.assertEqual(home[1], 95.5, f"home[1] != 95.5 in {key}: {home}")

    def test_node_label_has_new_keys(self):
        """NODE_LABEL contiene le etichette Planner, Researcher, Skeptic, Synthesizer."""
        for key in ("Planner", "Researcher", "Skeptic", "Synthesizer"):
            with self.subTest(key=key):
                self.assertIn(key, self.node_label, f"Manca la chiave {key} in NODE_LABEL")


if __name__ == "__main__":
    unittest.main()
