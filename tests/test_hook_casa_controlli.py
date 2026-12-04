#!/usr/bin/env python3
"""Test per tools/hooks/casa_controlli.py"""
import json
import os
import sys
import tempfile
import time
import unittest

# Aggiunge la cartella tools/hooks al path per importare il modulo
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools", "hooks"))
import casa_controlli
from casa_controlli import esegui_hook, riassunto


class TestEseguiHook(unittest.TestCase):
    """Test per la funzione esegui_hook."""

    def setUp(self):
        self.tmpdir = tempfile.mkdtemp()
        self.cwd = self.tmpdir

    def tearDown(self):
        # Pulizia file temporanei
        for nome in os.listdir(self.tmpdir):
            percorso = os.path.join(self.tmpdir, nome)
            try:
                os.remove(percorso)
            except OSError:
                pass
        os.rmdir(self.tmpdir)

    def _scrivi_script(self, nome, contenuto):
        """Crea uno script Python nella cartella temporanea."""
        percorso = os.path.join(self.tmpdir, nome)
        with open(percorso, "w", encoding="utf-8") as f:
            f.write(contenuto)
        return percorso

    def test_exit_code_2_restituisce_blocca_con_stderr(self):
        """Script che esce con codice 2 e scrive su stderr."""
        script = self._scrivi_script("exit2.py", """
import sys
sys.stderr.write("qualcosa non va\\n")
sys.exit(2)
""")
        risultato = esegui_hook(script, {"test": "evento"}, self.cwd)
        self.assertIsNotNone(risultato)
        self.assertEqual(risultato[0], "blocca")
        self.assertIn("qualcosa non va", risultato[1])

    def test_permission_decision_ask_restituisce_chiedi(self):
        """Script che stampa JSON con permissionDecision ask."""
        script = self._scrivi_script("ask.py", """
import json
print(json.dumps({"permissionDecision": "ask", "motivo": "serve conferma"}))
""")
        risultato = esegui_hook(script, {"test": "evento"}, self.cwd)
        self.assertIsNotNone(risultato)
        self.assertEqual(risultato[0], "chiedi")
        self.assertEqual(risultato[1], "serve conferma")

    def test_silent_script_restituisce_none(self):
        """Script che esce 0 senza output."""
        script = self._scrivi_script("silent.py", """
# Niente output, exit 0
""")
        risultato = esegui_hook(script, {"test": "evento"}, self.cwd)
        self.assertIsNone(risultato)

    def test_broken_json_restituisce_none(self):
        """Script che stampa testo non JSON."""
        script = self._scrivi_script("broken.py", """
print("questo non e' json valido")
""")
        risultato = esegui_hook(script, {"test": "evento"}, self.cwd)
        self.assertIsNone(risultato)

    def test_timeout_restituisce_none(self):
        """Script che dorme più del timeout."""
        script = self._scrivi_script("slow.py", """
import time
time.sleep(2)
""")
        # timeout=1, lo script dorme 2 secondi
        risultato = esegui_hook(script, {"test": "evento"}, self.cwd, timeout=1)
        self.assertIsNone(risultato)

    def test_decision_block_restituisce_blocca(self):
        """Script che stampa JSON con decision block."""
        script = self._scrivi_script("block.py", """
import json
print(json.dumps({"decision": "block", "reason": "non si può fare"}))
""")
        risultato = esegui_hook(script, {"test": "evento"}, self.cwd)
        self.assertIsNotNone(risultato)
        self.assertEqual(risultato[0], "blocca")
        self.assertEqual(risultato[1], "non si può fare")

    def test_system_message_restituisce_avvisa(self):
        """Script che stampa JSON con systemMessage."""
        script = self._scrivi_script("warn.py", """
import json
print(json.dumps({"systemMessage": "attenzione: c'è un problema"}))
""")
        risultato = esegui_hook(script, {"test": "evento"}, self.cwd)
        self.assertIsNotNone(risultato)
        self.assertEqual(risultato[0], "avvisa")
        self.assertEqual(risultato[1], "attenzione: c'è un problema")


class TestRiassunto(unittest.TestCase):
    """Test per la funzione riassunto."""

    def test_lista_vuota_restituisce_stringa_vuota(self):
        self.assertEqual(riassunto([]), "")

    def test_un_messaggio_formato_corretto(self):
        messaggi = [("documentazione", "avvisa", "manca ARCHITETTURA.md")]
        atteso = "Attenzione (documentazione): manca ARCHITETTURA.md"
        self.assertEqual(riassunto(messaggi), atteso)

    def test_due_messaggi_una_riga_ciascuno(self):
        messaggi = [
            ("lavoro_non_salvato", "blocca", "3 file non salvati"),
            ("pulizia_rami", "avvisa", "rami da cancellare: feature/old"),
        ]
        risultato = riassunto(messaggi)
        righe = risultato.split("\n")
        self.assertEqual(len(righe), 2)
        self.assertEqual(righe[0], "Attenzione (lavoro_non_salvato): 3 file non salvati")
        self.assertEqual(righe[1], "Attenzione (pulizia_rami): rami da cancellare: feature/old")



class TestFormatoVeroDiClaudeCode(unittest.TestCase):
    """Gli script veri rispondono nel formato di Claude Code: qui si prova che la casa li capisce."""

    HOOKS = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/tools/hooks"

    def test_chiedi_dentro_hook_specific_output(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            script = os.path.join(t, "chiede.py")
            with open(script, "w") as f:
                f.write("import json\nprint(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', "
                        "'permissionDecision': 'ask', 'permissionDecisionReason': 'sicuro?'}}))\n")
            self.assertEqual(casa_controlli.esegui_hook(script, {}, t), ("chiedi", "sicuro?"))

    def test_risposta_non_dizionario_si_ignora(self):
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            script = os.path.join(t, "lista.py")
            with open(script, "w") as f:
                f.write("print('[]')\n")
            self.assertIsNone(casa_controlli.esegui_hook(script, {}, t))

    def test_documentazione_vera_scatta_su_codice_senza_documenti(self):
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            for argomenti in (["init", "-q"], ["config", "user.email", "a@b.c"], ["config", "user.name", "x"]):
                subprocess.run(["git", "-C", t, *argomenti], check=True)
            with open(os.path.join(t, "a.py"), "w") as f:
                f.write("x = 1\n")
            subprocess.run(["git", "-C", t, "add", "a.py"], check=True)
            messaggi = casa_controlli.controlla_sessione(t, self.HOOKS, [])
            self.assertIn("documentazione", [m[0] for m in messaggi])


if __name__ == "__main__":
    unittest.main()
