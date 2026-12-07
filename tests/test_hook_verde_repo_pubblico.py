"""Hook verde_repo_pubblico: blocca la creazione di una PR, tace per il resto e con l'interruttore spento."""
import sys
import tempfile
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "tools" / "hooks"
sys.path.insert(0, str(HOOKS))

import verde_repo_pubblico as hook  # noqa: E402


def _bash(comando):
    return {"hook_event_name": "PreToolUse", "cwd": "/tmp", "tool_name": "Bash", "tool_input": {"command": comando}}


class TestVerdeRepoPubblico(unittest.TestCase):
    def test_blocca_pr_senza_prova(self):
        esito = hook.da_evento(_bash("gh pr create --base sviluppo --title x"))
        self.assertEqual(esito[0], "blocca")
        self.assertIn("controlli_pubblici", esito[1])

    def test_l_avviso_dice_la_strada_nuova_senza_rami_gemelli(self):
        """Ordine S07: con S06 anche i rami ai/<nome> delle sessioni hanno il verde: niente più gemelli."""
        esito = hook.da_evento(_bash("gh pr create --base sviluppo --title x"))
        self.assertIn("ai/<nome>", esito[1])
        self.assertIn("ai-house/<nome>", esito[1])
        self.assertNotIn("gemell", esito[1].lower())
        self.assertNotIn("gemell", hook.__doc__.lower())

    def test_avvisa_su_strumento_github(self):
        evento = {"tool_name": "mcp__github__create_pull_request", "tool_input": {"base": "sviluppo", "head": "a"}, "cwd": "/tmp"}
        self.assertEqual(hook.da_evento(evento)[0], "blocca")

    def test_passa_con_la_prova_nel_corpo(self):
        self.assertIsNone(hook.da_evento(_bash("gh pr create --base sviluppo --body 'Verde pubblico: True (PR 5)'")))
        evento = {"tool_name": "mcp__github__create_pull_request", "cwd": "/tmp",
                  "tool_input": {"base": "sviluppo", "head": "a", "body": "x\nVerde pubblico: True"}}
        self.assertIsNone(hook.da_evento(evento))
        self.assertEqual(hook.da_evento(_bash("gh pr create --body 'Verde pubblico: False'"))[0], "blocca")

    def test_tace_se_non_apre_una_pr(self):
        self.assertIsNone(hook.da_evento(_bash("git status")))
        self.assertIsNone(hook.da_evento(_bash("gh pr view 1")))

    def test_spento_con_interruttore_a_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "runs").mkdir()
            (Path(tmp) / "runs" / "controlli-pubblici.txt").write_text("0", encoding="utf-8")
            self.assertTrue(hook.spento(tmp))
            (Path(tmp) / "runs" / "controlli-pubblici.txt").write_text("1\n", encoding="utf-8")
            self.assertFalse(hook.spento(tmp))
            self.assertFalse(hook.spento(tmp + "/manca"))


if __name__ == "__main__":
    unittest.main()
