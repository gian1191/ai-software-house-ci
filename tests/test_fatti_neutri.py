import unittest
import orchestrator

class TestFattiNeutri(unittest.TestCase):
    def test_fact_re(self):
        re_obj = orchestrator.FACT_RE
        # Casi POSITIVI (devono matchare)
        positivi = [
            "Il nostro sommelier Marco",
            "la nostra pasticcera Giulia",
            "Since 1998 we cook",
            "award-winning bakery",
            "Over 30 years of craft",
            "founded by Anna",
            "di Marco, il filatore",
            "nel 2030",
        ]
        for txt in positivi:
            with self.subTest(txt=txt):
                self.assertIsNotNone(re_obj.search(txt), f"Dovrebbe matchare: {txt}")

        # Casi NEGATIVI (NON devono matchare)
        negativi = [
            "Pesce fresco ogni mattina",
            "© 2026 Forno",
            "Aperti dal martedì",
            "Il nostro pane è fresco",
        ]
        for txt in negativi:
            with self.subTest(txt=txt):
                self.assertIsNone(re_obj.search(txt), f"Non dovrebbe matchare: {txt}")

if __name__ == "__main__":
    unittest.main()
