"""Ordine K70 (sessione L97): una sessione non scrive direttamente in `sviluppo` e in `main`, nemmeno in avanti.

In `sviluppo` e `main` si entra solo con una richiesta di unione e i tre sì (S12), o con la promozione. Le strade
ufficiali (`tools/session_sync.sh land`, `python -m tools.unione_pr`, `python -m tools.promuovi`,
`python -m tools.land_automatico`) non sono comandi `git push` scritti a mano: passano.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402


class Base(unittest.TestCase):
    def fermati(self, comandi, ramo="ai/x"):
        for c in comandi:
            with self.subTest(c):
                self.assertEqual(mp.decidi(c, ramo), ("blocca", mp.MOTIVO_MAIN), c)

    def liberi(self, comandi, ramo="ai/x"):
        for c in comandi:
            with self.subTest(c):
                self.assertIsNone(mp.decidi(c, ramo), c)


class TestInvioDiretto(Base):
    def test_il_motivo_nuovo(self):
        self.assertIn("richiesta di unione", mp.MOTIVO_MAIN)
        self.assertIn("sviluppo", mp.MOTIVO_MAIN)
        self.assertIn("S12", mp.MOTIVO_MAIN)

    def test_le_cinque_forme(self):
        self.fermati(("git push origin ai/x:sviluppo", "git push origin HEAD:main", "git push origin sviluppo",
                      "git push origin main"))
        # la quinta: `git push` senza destinazione stando su un ramo protetto
        for ramo in ("sviluppo", "main", "cartella-condivisa"):
            self.fermati(("git push", "git push origin", "git push -u origin"), ramo)

    def test_forme_vicine(self):
        self.fermati(("git push origin HEAD:sviluppo", "git push origin ai/x:refs/heads/sviluppo",
                      "git push -u origin ai/x:sviluppo", "git push origin ai/x:Sviluppo", "git push origin master",
                      "git push --dry-run origin ai/x:sviluppo", "git push origin ai/x:heads/sviluppo",
                      "git push origin cartella-condivisa", "git -C work/x push origin HEAD:sviluppo",
                      "sh -c 'git push origin ai/x:sviluppo'", "env git push origin sviluppo"))

    def test_head_vale_il_ramo_corrente(self):
        self.fermati(("git push origin HEAD", "git push -u origin HEAD", "git push origin @"), "sviluppo")
        self.liberi(("git push origin HEAD", "git push -u origin HEAD", "git push origin @"))

    def test_elenco_dei_rami_dal_progetto(self):
        """La lista dei rami protetti è una sola: quella di tools/ramo_base.PROTETTI (con la scorta del gancio)."""
        from tools.ramo_base import PROTETTI
        for ramo in PROTETTI:
            if ramo != "HEAD":
                self.fermati((f"git push origin ai/x:{ramo}",))


class TestUnioneDaGitHub(Base):
    def test_le_due_forme_del_punto_tre(self):
        self.fermati(("gh pr merge 12", "gh api -X PUT repos/a/b/pulls/3/merge"))

    def test_forme_vicine(self):
        self.fermati(("gh pr merge 12 --squash", "gh pr merge --auto 12", "gh pr merge -R a/b 12",
                      "/usr/local/bin/gh pr merge 12", "gh pr -R a/b merge 12",
                      "gh api --method PUT repos/a/b/pulls/3/merge", "gh api -XPUT repos/{owner}/{repo}/pulls/3/merge/",
                      "gh api -X PUT REPOS/a/b/PULLS/3/MERGE", "gh api -X PUT repositories/123/pulls/3/merge",
                      "gh api repos/a/b/pulls/3/merge -f merge_method=squash",
                      "gh api graphql -f query='mutation { mergePullRequest(input:{pullRequestId:\"x\"}) { clientMutationId } }'"))

    def test_gli_interruttori_non_mangiano_l_indirizzo(self):
        """Un'opzione di `gh api` che non prende un valore (`--paginate`, `-i`) vale una parola sola: l'indirizzo
        scritto subito dopo resta un indirizzo, e l'unione scritta così resta ferma."""
        self.fermati(("gh api --paginate repos/a/b/pulls/3/merge -X PUT", "gh api -i repos/a/b/pulls/3/merge -X PUT",
                      "gh api --silent repos/a/b/pulls/3/merge --method PUT",
                      "gh api -i repos/a/b/pulls/3/merge -f merge_method=squash"))
        self.liberi(("gh api --paginate repos/a/b/pulls", "gh api -i repos/a/b/pulls/3/merge",
                     "gh api --paginate repos/a/b/pulls/3/merge"))

    def test_leggere_resta_libero(self):
        self.liberi(("gh api repos/a/b/pulls/3/merge", "gh pr view 1", "gh pr list", "gh pr checks 3",
                     "gh pr create --base sviluppo", "gh pr create --draft --base sviluppo --head ai/x --title t --body b"))


class TestStradeUfficiali(Base):
    def test_passano(self):
        self.liberi(("git push -u origin ai/x", "git push origin ai/x:ai/y", "tools/session_sync.sh land tema",
                     "python -m tools.unione_pr 123", "python3 -m tools.unione_pr 123", "python -m tools.promuovi",
                     "python -m tools.land_automatico", ".venv/bin/python -m tools.unione_pr 123",
                     "gh pr create --base sviluppo", "gh pr view 1", "git push origin sviluppo:ai/x",
                     "git push origin HEAD:ai/x", "git fetch origin sviluppo", "git merge origin/sviluppo"))

    def test_anche_stando_su_un_ramo_protetto(self):
        self.liberi(("tools/session_sync.sh land tema", "python -m tools.unione_pr 123", "python -m tools.promuovi",
                     "git push origin HEAD:ai/x"), "sviluppo")

    def test_da_evento(self):
        evento = {"tool_input": {"command": "git push origin ai/x:sviluppo"}, "cwd": "."}
        self.assertEqual(mp.da_evento(evento), ("blocca", mp.MOTIVO_MAIN))
        evento = {"tool_input": {"command": "gh pr merge 12"}, "cwd": "."}
        self.assertEqual(mp.da_evento(evento), ("blocca", mp.MOTIVO_MAIN))


if __name__ == "__main__":
    unittest.main()
