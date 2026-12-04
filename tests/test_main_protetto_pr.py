import unittest

from tools.hooks import main_protetto as hook


class PrDaMain(unittest.TestCase):
    def bloccato(self, comando, ramo="ai/tema"):
        return hook.decidi(comando, ramo) == ("blocca", hook.MOTIVO_PR)

    def test_testa_main_scritta(self):
        for comando in ("gh pr create --head main --base sviluppo", "gh pr create -H main -B sviluppo",
                        "gh pr create --head=main", "gh pr create -Hmain", "gh pr create --head gian:main",
                        "gh api repos/a/b/pulls -f head=main -f base=sviluppo"):
            self.assertTrue(self.bloccato(comando), comando)

    def test_testa_sottintesa_su_main(self):
        self.assertTrue(self.bloccato("gh pr create --base sviluppo --fill", "main"))

    def test_le_altre_pr_passano(self):
        for comando, ramo in (("gh pr create --head sviluppo --base main", "main"),
                              ("gh pr create --base main --fill", "ai/tema"),
                              ("gh pr view 633", "main"),
                              ("gh api repos/a/b/pulls", "main"),
                              ("gh api repos/a/b/pulls -f head=ai/tema -f base=main", "main")):
            self.assertIsNone(hook.decidi(comando, ramo), comando)

    def test_il_comando_gh_arriva_al_controllo(self):
        evento = {"tool_input": {"command": "gh pr create --head main --base sviluppo"}, "cwd": "."}
        self.assertEqual(hook.da_evento(evento), ("blocca", hook.MOTIVO_PR))


if __name__ == "__main__":
    unittest.main()
