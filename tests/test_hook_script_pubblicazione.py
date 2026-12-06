"""Hook script_pubblicazione: uno script esterno con `land` deve avere verde pubblico, TEST_CMD e notifica."""
import sys
import unittest
from pathlib import Path

HOOKS = Path(__file__).resolve().parent.parent / "tools" / "hooks"
sys.path.insert(0, str(HOOKS))

import script_pubblicazione as hook  # noqa: E402

COMPLETO = """#!/bin/bash
python -m tools.verde_pubblico_prova controlla t "$sha" ~/Ai-Software-House || exit 1
TEST_CMD="/p/python -m unittest tests.x" tools/session_sync.sh land t
osascript -e 'display notification "ok"'
"""
P = "/home/x/.house-notify/verde.sh"


class TestScriptPubblicazione(unittest.TestCase):
    def test_completo_passa(self):
        self.assertIsNone(hook.decidi(P, COMPLETO))

    def test_incompleto_blocca_e_dice_cosa_manca(self):
        esito = hook.decidi(P, "tools/session_sync.sh land t\n")
        self.assertEqual(esito[0], "blocca")
        for parte in ("verde_pubblico_prova", "TEST_CMD", "notifica"):
            self.assertIn(parte, esito[1])

    def test_senza_land_o_non_script_passa(self):
        self.assertIsNone(hook.decidi(P, "osascript -e 'x'\n"))
        self.assertIsNone(hook.decidi("/home/u/altro/s.txt", "tools/session_sync.sh land t\n"))  # non è uno script

    def test_da_evento_write_e_bash(self):
        w = {"tool_name": "Write", "tool_input": {"file_path": P, "content": "tools/session_sync.sh land t"}}
        self.assertEqual(hook.da_evento(w)[0], "blocca")
        b = {"tool_name": "Bash", "tool_input": {"command": "cat > ~/.house-notify/v.sh <<'E'\ntools/session_sync.sh land t\nE"}}
        self.assertEqual(hook.da_evento(b)[0], "blocca")
        self.assertIsNone(hook.da_evento({"tool_name": "Write", "tool_input": {"file_path": P, "content": COMPLETO}}))


if __name__ == "__main__":
    unittest.main()


class BuchiChiusi(unittest.TestCase):
    COMPLETO = ('python -m tools.verde_pubblico_prova controlla t s r\n'
                'TEST_CMD="py -m unittest x" tools/session_sync.sh land t\nosascript -e x\n')

    def test_script_che_spinge_su_sviluppo_senza_land_blocca(self):
        for riga in ("git push origin ai/t:sviluppo", "git push origin main", "gh pr merge 5 --squash",
                     "git push --force origin x"):
            r = hook.decidi("/home/u/.house-notify/a.sh", riga)
            self.assertEqual(r[0], "blocca", riga)

    def test_push_di_ramo_proprio_passa(self):
        self.assertIsNone(hook.decidi("/home/u/.house-notify/a.sh", "git push origin ai/t:ai-house/t"))

    def test_script_fuori_cartelle_con_land_incompleto_blocca(self):
        r = hook.decidi("/home/u/bin/pubblica.sh", "tools/session_sync.sh land t", "/home/u/repo")
        self.assertEqual(r[0], "blocca")

    def test_script_fuori_cartelle_completo_passa(self):
        self.assertIsNone(hook.decidi("/home/u/bin/pubblica.sh", self.COMPLETO, "/home/u/repo"))

    def test_file_dentro_il_repo_o_senza_land_passa(self):
        self.assertIsNone(hook.decidi("/home/u/repo/tools/x.sh", "tools/session_sync.sh land t", "/home/u/repo"))
        self.assertIsNone(hook.decidi("/home/u/bin/x.sh", "echo ciao", "/home/u/repo"))
        self.assertIsNone(hook.decidi("/home/u/bin/note.txt", "tools/session_sync.sh land t", "/home/u/repo"))
        self.assertIsNone(hook.decidi("relativo.sh", "tools/session_sync.sh land t", "/home/u/repo"))

    def test_da_evento_passa_la_cartella(self):
        r = hook.da_evento({"cwd": "/home/u/repo", "tool_input": {"file_path": "/home/u/bin/p.sh",
                                                                   "content": "tools/session_sync.sh land t"}})
        self.assertEqual(r[0], "blocca")
