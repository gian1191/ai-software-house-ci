import json
import shutil
import unittest

from tests.support_sala_js import esegui


@unittest.skipUnless(shutil.which("node"), "serve node")
class TestClaudeParoleSemplici(unittest.TestCase):
    def cosa(self, strumento, risposta=""):
        return esegui(f"t.cosaFa({json.dumps(strumento)}, {json.dumps(risposta)})")

    def test_gli_strumenti_diventano_frasi(self):
        self.assertEqual(self.cosa("Bash: git status"), "Sta eseguendo un comando")
        self.assertEqual(self.cosa("Read: /a/b.py"), "Sta leggendo un file")
        self.assertEqual(self.cosa("Edit: /a/b.py"), "Sta modificando un file")
        self.assertEqual(self.cosa("Grep: parola"), "Sta cercando nei file")
        self.assertEqual(self.cosa("mcp__hearthbot__post_message"), "Sta scrivendo nella conversazione con Titolare")

    def test_senza_strumento(self):
        self.assertEqual(self.cosa("", ""), "In attesa di una richiesta")
        self.assertEqual(self.cosa("", "fatto"), "Ha scritto una risposta")

    def test_strumento_sconosciuto(self):
        self.assertEqual(self.cosa("QualcosaDiNuovo: x"), "Sta usando uno strumento")

    def test_i_messaggi_automatici_hanno_una_frase_chiara(self):
        automatico = "Messaggio automatico o di un altro thread"
        for testo in ("The note below was written by the coordinator", "toolu_01Wh /private/tmp", "<task-id>x</task-id>"):
            self.assertEqual(esegui(f"t.ultimaRichiesta({json.dumps(testo)})"), automatico)

    def test_una_richiesta_normale_resta_com_e(self):
        self.assertEqual(esegui("t.ultimaRichiesta('Correggi il pulsante')"), "Correggi il pulsante")

    def test_senza_richiesta(self):
        self.assertEqual(esegui("t.ultimaRichiesta('')"), "Nessuna richiesta recente")

    def test_le_richieste_lunghe_si_accorciano(self):
        testo = esegui("t.ultimaRichiesta('a'.repeat(300))")
        self.assertEqual(len(testo), 140)
        self.assertTrue(testo.endswith("…"))


if __name__ == "__main__":
    unittest.main()
