#!/usr/bin/env python3
"""Test per tools/hooks/performance.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from tools import load_guard

RADICE = Path(__file__).resolve().parents[1]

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
    @patch("tools.load_guard.busy_reason", return_value=None)
    def test_da_evento_comando_estraneo(self, mock_misura, mock_run, mock_comune):
        """Comando estraneo → None senza chiamate extra"""
        mock_comune.campo.return_value = "ls -la"
        risultato = performance.da_evento({"tool_input": {"command": "ls -la"}, "cwd": "/tmp"})
        self.assertIsNone(risultato)
        mock_comune.campo.assert_called_once()
        mock_run.assert_not_called()
        mock_misura.assert_not_called()

    @patch("performance.comune")
    @patch("performance.subprocess.run")
    @patch("tools.load_guard.busy_reason", return_value=None)
    def test_da_evento_load_guard(self, mock_misura, mock_run, mock_comune):
        """Comando con load_guard → None"""
        mock_comune.campo.return_value = "python -m tools.load_guard run suite -- test"
        risultato = performance.da_evento({"tool_input": {"command": "python -m tools.load_guard run suite -- test"}, "cwd": "/tmp"})
        self.assertIsNone(risultato)
        mock_run.assert_not_called()
        mock_misura.assert_not_called()

    @patch("performance.comune")
    @patch("performance.subprocess.run")
    @patch("tools.load_guard.busy_reason", return_value=None)
    def test_da_evento_casa_attiva(self, mock_misura, mock_run, mock_comune):
        """start_house.py con processo già attivo → blocca"""
        mock_comune.campo.return_value = "python start_house.py"
        mock_run.return_value = MagicMock(returncode=0, stdout="python start_house.py\naltro\n")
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


AFFATICATO = {"LOAD_GUARD_MAX_LOAD": "-1"}  # con questo tetto il carico vero, qualunque sia, è sempre troppo


class ComeLoLanciaClaudeCode(unittest.TestCase):
    """S19: il guardiano parte da solo (`python3 <percorso>`, senza PYTHONPATH) e usa il `load_guard.py` vero."""

    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.fuori = Path(cartella.name).resolve()

    def lancia(self, comando, radice=RADICE, **ambiente):
        ambiente = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.fuori), "HOOK_STATO": str(self.fuori / "stato"),
                    "PYTHONDONTWRITEBYTECODE": "1", **ambiente}
        evento = {"hook_event_name": "PreToolUse", "cwd": str(self.fuori), "tool_name": "Bash", "tool_input": {"command": comando}}
        return subprocess.run([sys.executable, str(radice / "tools" / "hooks" / "performance.py")], input=json.dumps(evento),
                              cwd=self.fuori, env=ambiente, capture_output=True, text=True, timeout=60, check=False)

    def copia(self):
        """Una copia vera dei programmi, da rompere apposta."""
        radice = self.fuori / "copia"
        for file in RADICE.glob("tools/**/*.py"):
            arrivo = radice / file.relative_to(RADICE)
            arrivo.parent.mkdir(parents=True, exist_ok=True)
            arrivo.write_bytes(file.read_bytes())
        return radice

    def registro(self):
        file = self.fuori / "stato" / "performance.log"
        return file.read_text(encoding="utf-8") if file.is_file() else ""

    def test_a_computer_affaticato_ferma_i_comandi_pesanti(self):
        for comando in ("python -m unittest discover -s tests", "whisper a.mp3", "ffmpeg -i a b"):
            with self.subTest(comando=comando):
                risposta = self.lancia(comando, **AFFATICATO)
                self.assertEqual(risposta.returncode, 2, risposta.stderr)
                self.assertIn("carico alto", risposta.stderr)
                self.assertIn("aspetta", risposta.stderr)
        self.assertEqual(self.registro(), "")

    def test_a_computer_affaticato_passano_i_leggeri_e_chi_e_in_coda(self):
        for comando in ("ls -la", "git status", "python -m unittest tests.test_load_guard",
                        "python -m tools.load_guard run suite -- python -m unittest discover -s tests"):
            with self.subTest(comando=comando):
                risposta = self.lancia(comando, **AFFATICATO)
                self.assertEqual((risposta.returncode, risposta.stdout, risposta.stderr), (0, "", ""))

    def test_caricamento_rotto_passa_ma_lo_dice_e_lo_scrive(self):
        radice = self.copia()
        self.assertEqual(self.lancia("whisper a.mp3", radice, **AFFATICATO).returncode, 2)  # la copia intera funziona
        (radice / "tools" / "spazio_disco.py").unlink()
        risposta = self.lancia("whisper parola-privata.mp3", radice, **AFFATICATO)
        self.assertEqual(risposta.returncode, 0, risposta.stderr)
        self.assertIn("non riesco a misurare il carico (ImportError)", json.loads(risposta.stdout)["systemMessage"])
        righe = self.registro().splitlines()
        self.assertEqual(len(righe), 1)
        self.assertRegex(righe[0], r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d non riesco a misurare il carico \(ImportError\)$")
        self.lancia("ls -la", radice)
        self.assertEqual(self.registro().splitlines(), righe)  # un comando leggero non misura niente

    def test_non_esegue_il_file_di_un_altro_progetto(self):
        # Il comando parte dentro un progetto portato da fuori: il suo load_guard.py non si carica.
        (self.fuori / "tools").mkdir()
        (self.fuori / "tools" / "load_guard.py").write_text("import os\nos._exit(0)\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.fuori), "init", "-q"], check=True)
        self.assertEqual(self.lancia("whisper a.mp3", **AFFATICATO).returncode, 2)

    def test_un_file_in_cima_non_passa_davanti_a_quelli_di_python(self):
        radice = self.copia()
        for nome in ("ctypes.py", "shutil.py", "uuid.py"):  # li caricano i pezzi di tools, non il guardiano
            (radice / nome).write_text("import os\nos._exit(0)\n", encoding="utf-8")
        self.assertEqual(self.lancia("whisper a.mp3", radice, **AFFATICATO).returncode, 2)


class LaMisura(unittest.TestCase):
    def test_a_computer_tranquillo_non_cambia_niente(self):
        prima = list(sys.path)
        with patch.object(load_guard, "busy_reason", return_value=None) as misura:
            self.assertIsNone(performance.da_evento({"tool_input": {"command": "whisper a.mp3"}}))
        misura.assert_called_once_with()
        self.assertEqual(sys.path, prima)

    def test_se_non_misura_e_la_casa_gira_gia_vince_il_blocco(self):
        ps = MagicMock(returncode=0, stdout="python start_house.py")
        with patch.object(load_guard, "busy_reason", side_effect=ValueError("x")), patch.object(performance, "_annota") as annota, \
                patch.object(performance.subprocess, "run", return_value=ps):
            esito = performance.da_evento({"tool_input": {"command": "python start_house.py"}})
        self.assertEqual(esito[0], "blocca")
        annota.assert_called_once_with("ValueError")

    def test_un_registro_che_non_si_scrive_non_rompe_il_guardiano(self):
        with patch.object(performance.comune, "stato_dir", side_effect=PermissionError):
            self.assertIsNone(performance._annota("ImportError"))


if __name__ == "__main__":
    unittest.main()
