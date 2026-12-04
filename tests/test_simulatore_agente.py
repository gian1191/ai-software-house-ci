import unittest
import tools.visual_office as visual_office


class TestSimulatoreAgente(unittest.TestCase):
    """Verifica che il nuovo agente Simulatore_iPhone sia registrato correttamente."""

    def test_avatar_of_has_simulatore(self):
        self.assertIn("Simulatore_iPhone", visual_office.AVATAR_OF)
        self.assertEqual(visual_office.AVATAR_OF["Simulatore_iPhone"], "iphone")

    def test_start_text_has_simulatore(self):
        self.assertIn("Simulatore_iPhone", visual_office.START_TEXT)
        self.assertEqual(
            visual_office.START_TEXT["Simulatore_iPhone"],
            "Provo la pagina come su un iPhone e controllo che si tocchi bene…"
        )

    def test_node_label_has_simulatore(self):
        self.assertIn("Simulatore_iPhone", visual_office.NODE_LABEL)
        self.assertEqual(visual_office.NODE_LABEL["Simulatore_iPhone"], "Simulatore iPhone")

    def test_existing_agents_still_present(self):
        """Verifica che gli agenti esistenti non siano stati rimossi."""
        self.assertIn("Pentest_Agent", visual_office.AVATAR_OF)
        self.assertEqual(visual_office.AVATAR_OF["Pentest_Agent"], "hacker")
        self.assertIn("QA_Agent", visual_office.AVATAR_OF)
        self.assertEqual(visual_office.AVATAR_OF["QA_Agent"], "qa")

        self.assertIn("Pentest_Agent", visual_office.START_TEXT)
        self.assertEqual(visual_office.START_TEXT["Pentest_Agent"], "Attacco il codice in locale per trovare falle…")
        self.assertIn("QA_Agent", visual_office.START_TEXT)
        self.assertEqual(visual_office.START_TEXT["QA_Agent"], "Controllo il diff rispetto ai criteri…")

        self.assertIn("Pentest_Agent", visual_office.NODE_LABEL)
        self.assertEqual(visual_office.NODE_LABEL["Pentest_Agent"], "Pentest")
        self.assertIn("QA_Agent", visual_office.NODE_LABEL)
        self.assertEqual(visual_office.NODE_LABEL["QA_Agent"], "QA")


if __name__ == "__main__":
    unittest.main()
