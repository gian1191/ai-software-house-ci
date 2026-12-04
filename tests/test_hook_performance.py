#!/usr/bin/env python3
"""Test per tools/hooks/performance.py"""
import os
import sys
import unittest
from unittest.mock import patch, MagicMock

# Aggiunge tools/hooks al path per importare performance
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "hooks"))
import performance


class TestHookPerformance(unittest.TestCase):
    """Test per la funzione decidi di performance.py"""

    def test_comando_che_non_centra(self):
        """Comando estraneo (es. ls -la) → None"""
        self.assertIsNone(performance.decidi("ls -la", "", []))
        self.assertIsNone(performance.decidi("echo hello", "", []))
        self.assertIsNone(performance.decidi("git status", "", []))

    def test_comando_con_load_guard(self):
        """Comando che contiene load_guard → None (passa già dalla coda)"""
        self.assertIsNone(performance.decidi("python -m tools.load_guard run suite -- test", "", []))
        self.assertIsNone(performance.decidi("load_guard run sviluppo -- qualcosa", "carico alto", []))
        self.assertIsNone(performance.decidi("tools/load_guard.py run pesante -- ffmpeg", "poca memoria", []))

    def test_casa_gia_attiva(self):
        """ps mostra start_house.py senza grep → blocca"""
        righe = ["python start_house.py", "altro processo"]
        risultato = performance.decidi("python start_house.py", "", righe)
        self.assertEqual(risultato, ("blocca", "C'è già una sessione della casa in corso: ne parte una alla volta. Aspetta che finisca."))

    def test_mac_occupato(self):
        """motivo_occupato non vuoto → blocca con messaggio italiano"""
        risultato = performance.decidi("python start_house.py", "carico alto (5.2 su 6)", [])
        self.assertEqual(risultato, ("blocca", "Il Mac è troppo occupato (carico alto (5.2 su 6)): aspetta e riprova più tardi."))

        risultato = performance.decidi("whisper audio.mp3", "poca memoria libera (5%)", [])
        self.assertEqual(risultato, ("blocca", "Il Mac è troppo occupato (poca memoria libera (5%)): aspetta e riprova più tardi."))

    def test_mac_libero_e_nessuna_casa(self):
        """Mac libero, nessuna casa attiva → None"""
        self.assertIsNone(performance.decidi("python start_house.py", "", []))
        self.assertIsNone(performance.decidi("whisper file.mp3", "", []))
        self.assertIsNone(performance.decidi("ffmpeg -i in.mp4 out.mp4", "", []))
        self.assertIsNone(performance.decidi("python -m unittest discover -s tests", "", []))

    def test_riga_con_grep_ignorata(self):
        """Riga con grep in ps non fa scattare il blocco"""
        righe = ["grep start_house.py", "ps -axo command="]
        self.assertIsNone(performance.decidi("python start_house.py", "", righe))

        # Mix: una riga con grep e una vera → blocca
        righe = ["grep start_house.py", "python start_house.py --flag"]
        risultato = performance.decidi("python start_house.py", "", righe)
        self.assertEqual(risultato, ("blocca", "C'è già una sessione della casa in corso: ne parte una alla volta. Aspetta che finisca."))

    def test_whisper_con_mac_occupato(self):
        """whisper con Mac occupato → blocca con messaggio italiano"""
        risultato = performance.decidi("whisper audio.mp3", "carico alto (4.5 su 3)", [])
        self.assertEqual(risultato, ("blocca", "Il Mac è troppo occupato (carico alto (4.5 su 3)): aspetta e riprova più tardi."))

        risultato = performance.decidi("whisper --model large file.wav", "poca memoria libera (8%)", [])
        self.assertEqual(risultato, ("blocca", "Il Mac è troppo occupato (poca memoria libera (8%)): aspetta e riprova più tardi."))

    def test_messaggio_blocco_italiano_semplice(self):
        """Verifica che i messaggi di blocco siano in italiano semplice"""
        # Test sessione casa già attiva
        righe = ["python start_house.py"]
        risultato = performance.decidi("python start_house.py", "", righe)
        self.assertIsNotNone(risultato)
        self.assertEqual(risultato[0], "blocca")
        self.assertIn("sessione della casa", risultato[1])
        self.assertIn("una alla volta", risultato[1])
        self.assertIn("Aspetta che finisca", risultato[1])

        # Test Mac occupato
        risultato = performance.decidi("ffmpeg -i x.mp4", "carico alto", [])
        self.assertIsNotNone(risultato)
        self.assertEqual(risultato[0], "blocca")
        self.assertIn("Il Mac è troppo occupato", risultato[1])
        self.assertIn("aspetta e riprova più tardi", risultato[1])


class TestHookPerformanceRispondi(unittest.TestCase):
    """Test per comune.rispondi con azione blocca (codice 2)"""

    def test_rispondi_blocca_codice_2(self):
        """comune.rispondi('PreToolUse', ('blocca', 'x')) → codice 2"""
        # Importa comune dal modulo performance (che l'ha già importato)
        import comune
        codice, out, err = comune.rispondi("PreToolUse", ("blocca", "motivo di test"))
        self.assertEqual(codice, 2)
        self.assertEqual(out, "")
        self.assertEqual(err, "motivo di test")


class TestHookPerformanceDaEvento(unittest.TestCase):
    """Test di integrazione per da_evento (mockato)"""

    @patch("performance.comune")
    @patch("performance.subprocess.run")
    @patch("performance.importlib.util.spec_from_file_location")
    def test_da_evento_comando_estraneo(self, mock_spec, mock_run, mock_comune):
        """Comando estraneo → None senza chiamate extra"""
        mock_comune.campo.return_value = "ls -la"
        risultato = performance.da_evento({"tool_input": {"command": "ls -la"}, "cwd": "/tmp"})
        self.assertIsNone(risultato)
        mock_comune.campo.assert_called_once()
        mock_run.assert_not_called()
        mock_spec.assert_not_called()

    @patch("performance.comune")
    @patch("performance.subprocess.run")
    @patch("performance.importlib.util.spec_from_file_location")
    def test_da_evento_load_guard(self, mock_spec, mock_run, mock_comune):
        """Comando con load_guard → None"""
        mock_comune.campo.return_value = "python -m tools.load_guard run suite -- test"
        mock_comune.git.return_value = "/project/root"
        risultato = performance.da_evento({"tool_input": {"command": "python -m tools.load_guard run suite -- test"}, "cwd": "/tmp"})
        self.assertIsNone(risultato)
        mock_run.assert_not_called()
        mock_spec.assert_not_called()

    @patch("performance.comune")
    @patch("performance.subprocess.run")
    @patch("performance.importlib.util.spec_from_file_location")
    def test_da_evento_casa_attiva(self, mock_spec, mock_run, mock_comune):
        """start_house.py con processo già attivo → blocca"""
        mock_comune.campo.return_value = "python start_house.py"
        mock_comune.git.return_value = "/project/root"
        mock_run.return_value = MagicMock(returncode=0, stdout="python start_house.py\naltro\n")
        mock_spec.return_value = None  # load_guard non trovato o errore → motivo vuoto

        risultato = performance.da_evento({"tool_input": {"command": "python start_house.py"}, "cwd": "/tmp"})
        self.assertEqual(risultato, ("blocca", "C'è già una sessione della casa in corso: ne parte una alla volta. Aspetta che finisca."))
        mock_run.assert_called_once_with(["ps", "-axo", "command="], capture_output=True, text=True, timeout=5)



class TestSoloSeLanciaDavvero(unittest.TestCase):
    CASA = ["python start_house.py --task x"]

    def test_citare_il_nome_non_basta(self):
        for comando in ("ps -axo command | grep start_house.py", "pgrep -f start_house.py",
                        "cat start_house.py", "grep -n whisper tools/a.py", "git log -- start_house.py",
                        "echo ffmpeg"):
            self.assertIsNone(performance.decidi(comando, "carico alto", self.CASA), comando)

    def test_lancio_vero_della_casa(self):
        for comando in ("python start_house.py --task x", ".venv/bin/python start_house.py --sviluppo",
                        "cd ~/p && nohup .venv/bin/python3 start_house.py --task x &", "./start_house.py"):
            self.assertEqual(performance.decidi(comando, "", self.CASA)[0], "blocca", comando)

    def test_lavori_pesanti_veri(self):
        self.assertEqual(performance.decidi("whisper a.mp3", "carico alto", [])[0], "blocca")
        self.assertEqual(performance.decidi("ffmpeg -i a b", "poca memoria", [])[0], "blocca")
        self.assertEqual(performance.decidi(".venv/bin/python -m unittest discover -s tests", "carico alto", [])[0], "blocca")
        self.assertIsNone(performance.decidi(".venv/bin/python -m unittest discover -s tests", "", []))


class TestLanciDifficili(unittest.TestCase):
    def test_avvolti_in_altri_comandi(self):
        for comando in ('bash -c "python start_house.py --task x"', "sleep 1 & python start_house.py",
                        "caffeinate -i python start_house.py", "env A=1 python start_house.py",
                        "python -X dev start_house.py", "(cd p && python start_house.py)",
                        "sudo -u me python3 start_house.py"):
            self.assertEqual(performance.decidi(comando, "carico alto", []), ("blocca", "Il Mac è troppo occupato (carico alto): aspetta e riprova più tardi."), comando)

    def test_la_coda_non_si_aggira_con_una_citazione(self):
        self.assertEqual(performance.decidi("echo load_guard; python start_house.py", "carico alto", [])[0], "blocca")
        self.assertIsNone(performance.decidi("python -m tools.load_guard run suite -- python -m unittest discover", "carico alto", []))
        self.assertIsNone(performance.decidi("python tools/load_guard.py run ricerca -- whisper a.mp3", "carico alto", []))

    def test_processi_che_citano_il_nome_non_sono_la_casa(self):
        citano = ["tail -f runs/x/start_house.py.log", "vim start_house.py", "/bin/zsh -c grep start_house.py x"]
        self.assertIsNone(performance.decidi("python start_house.py", "", citano))
        self.assertEqual(performance.decidi("python start_house.py", "", ["/usr/bin/python3 /p/start_house.py --task x"])[0], "blocca")

    def test_da_riga_esce_con_2_se_occupato(self):
        import json
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, "tools"))
            subprocess.run(["git", "-C", t, "init", "-q"], check=True)
            with open(os.path.join(t, "tools", "load_guard.py"), "w") as f:
                f.write("def busy_reason():\n    return 'carico alto (9 su 4)'\n")
            r = subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(performance.__file__)), "performance.py")],
                               input=json.dumps({"hook_event_name": "PreToolUse", "cwd": t, "tool_name": "Bash",
                                                 "tool_input": {"command": "whisper a.mp3"}}),
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 2)
            self.assertIn("carico alto", r.stderr)


if __name__ == "__main__":
    unittest.main()
