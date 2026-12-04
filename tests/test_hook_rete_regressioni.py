import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import rete_regressioni as hook  # noqa: E402

RADICE = Path(__file__).resolve().parent.parent


class TestReteRegressioni(unittest.TestCase):
    def test_comando_non_pertinente_passa(self):
        self.assertIsNone(hook.decidi("ls -la", ["Fix x"], [], []))

    def test_land_blocca_commit_avvisa(self):
        azione, motivo = hook.decidi("tools/session_sync.sh land t", ["Fix della fila"], ["tools/a.py"], [])
        self.assertEqual(azione, "blocca")
        self.assertIn("Fix della fila", motivo)
        azione, _ = hook.decidi("git commit -m 'Fix x'", ["Fix x"], ["tools/a.py"], [])
        self.assertEqual(azione, "avvisa")

    def test_con_prova_o_senza_problemi_passa(self):
        self.assertIsNone(hook.decidi("tools/session_sync.sh land t", ["Fix x"], ["tests/test_a.py"], []))
        self.assertIsNone(hook.decidi("tools/session_sync.sh land t", ["Nuova pagina"], ["tools/a.py"], []))

    def test_js_e_shell_senza_prove_bloccano(self):
        azione, motivo = hook.decidi("tools/session_sync.sh land t", ["Pagina"], ["templates/office/a.js", "tools/x.sh"], [])
        self.assertEqual(azione, "blocca")
        self.assertIn("JavaScript cambiato senza prove in tests/js/", motivo)
        self.assertIn("script shell cambiato senza prove", motivo)
        self.assertIsNone(hook.decidi("tools/session_sync.sh land t", ["Pagina"],
                                      ["templates/office/a.js", "tests/js/a.test.js", "tools/x.sh", "tests/test_shell_prove.py"], []))

    def test_problemi_del_consolidato_bloccano(self):
        azione, motivo = hook.decidi("tools/session_sync.sh land t", ["Nuova pagina"], [], ["tools/a.py: `f` è stato tolto"])
        self.assertEqual(azione, "blocca")
        self.assertIn("`f` è stato tolto", motivo)

    def test_da_evento_usa_git_e_il_messaggio_del_commit(self):
        with tempfile.TemporaryDirectory() as d:
            for argv in (["init", "-q", "-b", "main"], ["config", "user.email", "a@b.c"], ["config", "user.name", "t"]):
                subprocess.run(["git", *argv], cwd=d, check=True)
            (Path(d) / "tools").mkdir()
            (Path(d) / "tools" / "a.py").write_text("x = 1\n")
            subprocess.run(["git", "add", "-A"], cwd=d, check=True)
            evento = {"tool_input": {"command": 'git commit -m "Fix della pagina"'}, "cwd": d}
            with mock.patch.dict(os.environ, {"RAMO_BASE": "main"}), mock.patch.object(hook.non_rompere, "problemi", return_value=[]):
                risultato = hook.da_evento(evento)
        self.assertEqual(risultato[0], "avvisa")
        self.assertIsNone(hook.da_evento({"tool_input": {"command": "ls"}}))

    def test_da_evento_non_si_rompe_se_non_rompere_fallisce(self):
        evento = {"tool_input": {"command": "tools/session_sync.sh land t"}, "cwd": tempfile.gettempdir()}
        with mock.patch.object(hook.non_rompere, "problemi", side_effect=OSError("no")):
            self.assertIsNone(hook.da_evento(evento))

    def test_come_programma_risponde_con_codice_2_al_land(self):
        evento = {"hook_event_name": "PreToolUse", "tool_input": {"command": "ls"}}
        esito = subprocess.run([sys.executable, str(RADICE / "tools" / "hooks" / "rete_regressioni.py")], input=json.dumps(evento),
                               capture_output=True, text=True, check=False)
        self.assertEqual(esito.returncode, 0)


if __name__ == "__main__":
    unittest.main()


class TestCasaPassaDallaStessaRete(unittest.TestCase):
    def test_controlli_di_sessione_della_casa_includono_la_rete(self):
        sys.path.insert(0, str(RADICE / "tools" / "hooks"))
        import casa_controlli
        with tempfile.TemporaryDirectory() as d:
            cartella = Path(d) / "hooks"
            cartella.mkdir()
            (cartella / "rete_regressioni.py").write_text(
                'import sys\nprint("Rete: correzione senza prova", file=sys.stderr)\nsys.exit(2)\n', encoding="utf-8")
            messaggi = casa_controlli.controlla_sessione(d, str(cartella), [])
        self.assertEqual([(n, a) for n, a, _ in messaggi], [("rete_regressioni", "blocca")])
        self.assertIn("correzione senza prova", messaggi[0][2])

    def test_settings_di_claude_accende_l_hook(self):
        testo = (RADICE / ".claude" / "settings.json").read_text(encoding="utf-8")
        self.assertIn("tools/hooks/rete_regressioni.py", testo)
