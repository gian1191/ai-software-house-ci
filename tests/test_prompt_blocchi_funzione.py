import unittest

import orchestrator


def prompt_dev() -> str:
    for valore in orchestrator.__dict__.values():
        if isinstance(valore, dict):
            for sotto in valore.values():
                if isinstance(sotto, dict) and isinstance(sotto.get(orchestrator.DEV), str):
                    return sotto[orchestrator.DEV]
    raise AssertionError("prompt DEV non trovato")


class PromptBlocchiFunzioneTest(unittest.TestCase):
    def test_nuovi_blocchi_nel_prompt(self):
        testo = prompt_dev()
        for parte in ("FUNZIONE:", "ANCORA:", ">>>>>>> FINE", "<<<<<<< SEARCH"):
            self.assertIn(parte, testo)

    def test_funzione_preferita_a_search(self):
        testo = prompt_dev()
        regole = testo[testo.index("Per cambiare una funzione"):]
        self.assertLess(regole.index("FUNZIONE"), regole.index("SEARCH"))


if __name__ == "__main__":
    unittest.main()
