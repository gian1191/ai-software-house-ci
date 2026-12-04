import unittest

from tools.risposta_spazzatura import e_spazzatura

ITALIANO = [{"role": "user", "content": "Scrivi una modifica: è più semplice così."}]


class TestRispostaSpazzatura(unittest.TestCase):
    def test_casi(self):
        casi = [
            ("testo italiano con accenti", "Ecco la modifica, perché è più semplice.", ITALIANO, False),
            ("json normale", '{"ok": true, "nome": "città"}', ITALIANO, False),
            ("lettere giapponesi a caso", "DepthScriptsでしょうeszt", ITALIANO, True),
            ("carattere di sostituzione", "ok \ufffd ok", ITALIANO, True),
            ("cinese chiesto davvero", "你好，世界", [{"role": "user", "content": "Rispondi in 中文"}], False),
            ("arabo con prompt italiano", "مرحبا بالعالم", ITALIANO, True),
            ("contenuto non testo", "Ciao", [{"role": "user", "content": [{"type": "text"}]}, "x"], False),
        ]
        for nome, risposta, messaggi, atteso in casi:
            with self.subTest(nome):
                self.assertEqual(e_spazzatura(risposta, messaggi), atteso)


if __name__ == "__main__":
    unittest.main()
