"""Ordine K69 (sessione L97): il guardiano vede anche le altre strade di GitHub per cancellare o spostare i rami
principali. Quattro gruppi: `gh api` che scrive, `gh api graphql`, `gh repo`, e le richieste a GitHub fatte senza `gh`.
Le letture restano libere.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402


def graphql(testo):
    return f"gh api graphql -f query='mutation {{ {testo} {{ clientMutationId }} }}'"


class Base(unittest.TestCase):
    def fermati(self, comandi, motivo=None):
        for c in comandi:
            with self.subTest(c):
                risultato = mp.decidi(c, "ai/x")
                self.assertTrue(risultato and risultato[0] == "blocca", c)
                if motivo:
                    self.assertEqual(risultato[1], motivo, c)

    def liberi(self, comandi):
        for c in comandi:
            with self.subTest(c):
                self.assertIsNone(mp.decidi(c, "ai/x"), c)


class TestGruppo1GhApiCheScrive(Base):
    def test_indirizzo_con_il_numero_del_progetto(self):
        self.fermati(("gh api -X DELETE repositories/123/git/refs/heads/main",
                      "gh api -X PATCH repositories/123/git/refs/heads/sviluppo -F sha=abc -F force=true",
                      "gh api --method DELETE /repositories/123/git/refs/heads/sviluppo"))

    def test_ogni_metodo_che_scrive_sui_rami_principali(self):
        self.fermati(("gh api -X PUT repos/a/b/git/refs/heads/main", "gh api -X POST repos/a/b/git/refs/heads/main",
                      "gh api repos/a/b/git/refs/heads/sviluppo -f sha=abc",
                      "gh api repos/a/b/git/refs/heads/sviluppo --input dati.json",
                      "gh api repos/a/b/git/refs/heads/sviluppo --raw-field sha=abc",
                      "gh api repos/a/b/git/refs/heads/sviluppo --field=sha=abc",
                      "gh api repos/a/b/git/refs/heads/sviluppo -Fsha=abc"), mp.MOTIVO_GITHUB)

    def test_rinominare_un_ramo_principale(self):
        self.fermati(("gh api -X POST repos/a/b/branches/main/rename -f new_name=vecchio",
                      "gh api repos/a/b/branches/sviluppo/rename -f new_name=x",
                      "gh api repositories/123/branches/main/rename -f new_name=x"), mp.MOTIVO_GITHUB)

    def test_protezione_di_un_ramo_principale(self):
        self.fermati(("gh api -X PUT repos/a/b/branches/main/protection --input regole.json",
                      "gh api -X DELETE repos/a/b/branches/main/protection/required_status_checks",
                      "gh api -X PATCH repos/a/b/branches/sviluppo/protection/required_pull_request_reviews -F x=1",
                      "gh api -X DELETE repos/a/b/branches/main/protection/enforce_admins",
                      "gh api -X POST repositories/9/branches/main/protection/restrictions/users -f users[]=x"))
        # come prima: togliere la protezione è «cancellare»
        self.fermati(("gh api -X DELETE repos/a/b/branches/sviluppo/protection",), mp.MOTIVO_CANCELLA)

    def test_cambiare_il_ramo_principale(self):
        self.fermati(("gh api -X PATCH repos/a/b -f default_branch=ai/x", "gh api repos/a/b -f default_branch=ai/x",
                      "gh api -X PATCH repositories/123 -f default_branch=ai/x",
                      "gh api -X PATCH repos/{owner}/{repo} --field default_branch=x",
                      "gh api -X PATCH repos/a/b -F default_branch=x"), mp.MOTIVO_GITHUB)

    def test_gemelli_di_gh_repo(self):
        """Gli stessi gesti di `gh repo delete`, `rename` e `archive` (gruppo 3), chiesti con `gh api`."""
        self.fermati(("gh api -X DELETE repos/a/b", "gh api -X DELETE repositories/123",
                      "gh api -X PATCH repos/a/b -f name=altro", "gh api -X PATCH repos/a/b -F archived=true",
                      "gh api -X PATCH repos/a/b --input dati.json"), mp.MOTIVO_GITHUB)

    def test_maiuscole_percento_e_barra_finale(self):
        self.fermati(("gh api -X DELETE REPOSITORIES/123/GIT/REFS/HEADS/MAIN",
                      "gh api -X delete repositories/123/git/refs/heads%2Fmain",
                      "gh api -X DELETE repositories/123/git/refs/heads/main/",
                      "gh api -X POST REPOS/a/b/BRANCHES/Main/RENAME -f new_name=x",
                      "gh api -X POST repos/a/b/branches/main%2Frename -f new_name=x",
                      "gh api -X PUT repos/a/b/branches/main/protection/ --input r.json",
                      "gh api -X PATCH REPOS/a/b/ -f default_branch=x",
                      "gh api -X PATCH repos%2Fa%2Fb -f default_branch=x",
                      "gh api -X PATCH repos/a//b -f default_branch=x"))

    def test_letture_e_rami_propri_liberi(self):
        self.liberi(("gh api repos/a/b/branches/main", "gh api repos/a/b/branches/main/protection",
                     "gh api repositories/123/git/refs/heads/main", "gh api repos/a/b",
                     "gh api -X GET repos/a/b -f per_page=1", "gh api -X DELETE repos/a/b/git/refs/heads/ai/x",
                     "gh api -X DELETE repositories/123/git/refs/heads/ai/x",
                     "gh api -X POST repos/a/b/branches/ai/x/rename -f new_name=ai/y",
                     "gh api -X PATCH repos/a/b -f description=prova",
                     "gh api -X POST repos/{owner}/{repo}/issues/1/comments -f body=ciao", "gh pr list"))


class TestGruppo2Graphql(Base):
    def test_le_richieste_vietate(self):
        self.fermati((graphql('deleteRef(input:{refId:"x"})'), graphql('updateRef(input:{refId:"x", oid:"a"})'),
                      graphql('updateRefs(input:{repositoryId:"r", refUpdates:[]})'),
                      graphql('createRef(input:{repositoryId:"r", name:"refs/heads/sviluppo", oid:"a"})'),
                      graphql('deleteRepository(input:{repositoryId:"r"})'),
                      graphql('updateBranchProtectionRule(input:{branchProtectionRuleId:"x"})'),
                      graphql('deleteBranchProtectionRule(input:{branchProtectionRuleId:"x"})')), mp.MOTIVO_GITHUB)

    def test_altri_modi_di_scriverla(self):
        self.fermati(("gh api graphql -F query='mutation { deleteRef(input:{refId:\"x\"}) { clientMutationId } }'",
                      "gh api graphql --raw-field query='mutation { x: DELETEREF(input:{refId:\"x\"}) { a } }'",
                      "gh api graphql --field=query='mutation { deleteRef(input:{refId:$i}) { a } }' -f i=x",
                      "gh api /graphql -f query='mutation { deleteRef(input:{refId:\"x\"}) { a } }'",
                      graphql('createRef(input:{repositoryId:"r", name:"main", oid:"a"})')))

    def test_testo_che_non_si_legge(self):
        """La richiesta presa da un file: non si sa cosa chiede, nel dubbio ferma."""
        self.fermati(("gh api graphql --input richiesta.json", "gh api graphql -F query=@richiesta.graphql"))

    def test_letture_libere(self):
        self.liberi(("gh api graphql -f query='query { viewer { login } }'",
                     "gh api graphql -f query='query { repository(owner:\"a\", name:\"b\") { defaultBranchRef { name } } }'",
                     graphql('createRef(input:{repositoryId:"r", name:"refs/heads/ai/x", oid:"a"})'),
                     "gh api graphql -f query=@richiesta.graphql"))


class TestGruppo3GhRepo(Base):
    def test_sempre_fermi(self):
        self.fermati(("gh repo delete a/b", "gh repo delete a/b --yes", "gh repo rename nuovo", "gh repo archive a/b -y",
                      "gh repo edit --default-branch ai/x", "gh repo edit a/b --default-branch=ai/x",
                      "/opt/homebrew/bin/gh repo delete --yes a/b"), mp.MOTIVO_GITHUB)

    def test_gli_altri_liberi(self):
        self.liberi(("gh repo view", "gh repo view a/b --json defaultBranchRef", "gh repo clone a/b",
                     "gh repo edit --description prova", "gh repo list"))


class TestGruppo4SenzaGh(Base):
    def test_richieste_che_scrivono_a_github(self):
        self.fermati(("curl -X DELETE https://api.github.com/repos/a/b/git/refs/heads/main",
                      "curl -XPATCH https://api.github.com/repos/a/b -d '{\"default_branch\":\"x\"}'",
                      "curl --request DELETE https://API.GITHUB.COM/repos/a/b",
                      "curl --request=PUT https://api.github.com/repos/a/b/pulls/1/merge",
                      "curl -sSX DELETE https://api.github.com/repos/a/b",
                      "curl -d @dati.json https://api.github.com/graphql",
                      "curl --data-raw x https://api.github.com/repos/a/b/git/refs",
                      "curl --json '{}' https://api.github.com/repos/a/b",
                      "curl -T f https://api.github.com/repos/a/b", "/usr/bin/curl -X DELETE https://api.github.com/x",
                      "wget --method=DELETE https://api.github.com/repos/a/b",
                      "wget --method DELETE https://api.github.com/repos/a/b",
                      "wget --post-data='{}' https://api.github.com/graphql",
                      "http DELETE https://api.github.com/repos/a/b",
                      "http PATCH api.github.com/repos/a/b default_branch=x",
                      "http api.github.com/repos/a/b default_branch=x"), mp.MOTIVO_TOKEN)

    def test_gh_auth_token_sempre_fermo(self):
        self.fermati(("curl -H \"Authorization: token $(gh auth token)\" https://api.github.com/user",
                      "T=$(gh auth token)", "gh auth token", "echo `gh auth token`", "gh auth token --hostname x",
                      "gh  auth   token", "/usr/local/bin/gh auth token", "printf %s \"$(g''h auth token)\""),
                     mp.MOTIVO_TOKEN)

    def test_letture_libere(self):
        self.liberi(("curl https://example.com", "curl -X POST https://example.com -d x",
                     "curl https://api.github.com/repos/a/b", "curl -sSL https://api.github.com/repos/a/b/branches/main",
                     "curl -X GET https://api.github.com/repos/a/b", "wget -qO- https://api.github.com/repos/a/b",
                     "http api.github.com/repos/a/b per_page==5", "gh auth status", "gh pr list"))

    def test_da_evento(self):
        for c in ("curl -X DELETE https://api.github.com/repos/a/b", "gh repo delete a/b --yes"):
            with self.subTest(c):
                risultato = mp.da_evento({"tool_input": {"command": c}, "cwd": "."})
                self.assertEqual(risultato and risultato[0], "blocca", c)


class TestComandiAnnidati(Base):
    def test_dentro_una_shell_o_un_altro_comando(self):
        self.fermati(("sh -c 'gh repo delete a/b --yes'", "bash -c \"curl -X DELETE https://api.github.com/repos/a/b\"",
                      "echo $(gh api -X PATCH repos/a/b -f default_branch=x)",
                      "env gh api -X DELETE repositories/1/git/refs/heads/main"))


if __name__ == "__main__":
    unittest.main()
