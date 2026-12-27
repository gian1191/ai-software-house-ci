"""Ordine K69 (sessione L97): il guardiano vede anche le altre strade di GitHub per cancellare o spostare i rami
principali. Quattro gruppi: `gh api` che scrive, `gh api graphql`, `gh repo`, e le richieste a GitHub fatte senza `gh`.
Le letture restano libere. Ordine G77 (sessione L300): anche le impostazioni che decidono chi può vedere il progetto.
Ordine K99a (sessione L449): gli stessi gesti scritti in altre forme, e le chiavi dell'account.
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
                      "http api.github.com/repos/a/b default_branch=x"), mp.MOTIVO_CHIAVE)

    def test_gh_auth_token_sempre_fermo(self):
        self.fermati(("curl -H \"Authorization: token $(gh auth token)\" https://api.github.com/user",
                      "T=$(gh auth token)", "gh auth token", "echo `gh auth token`", "gh auth token --hostname x",
                      "gh  auth   token", "/usr/local/bin/gh auth token", "printf %s \"$(g''h auth token)\""),
                     mp.MOTIVO_CHIAVE)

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


class TestChiVedeIlProgetto(Base):
    """Ordine G77: le impostazioni che decidono chi può vedere il progetto le cambia solo Titolare, dal sito di GitHub."""

    CAMPI = ("private=false", "private=true", "visibility=public", "visibility=private", "Visibility=PUBLIC", "allow_forking=true")
    VISIBILITA = ("--visibility public", "--visibility=public", "--visibility private", "--VISIBILITY public",
                  "--visibility public --accept-visibility-change-consequences", "--allow-forking", "--allow-forking=true")

    def fermati_come(self, forma, valori, motivo=None):
        self.fermati([forma.replace("§", valore) for valore in valori], motivo)

    def test_campi_del_progetto_con_gh_api(self):
        for forma in ("gh api -X PATCH repos/a/b -f §", "gh api repos/a/b -F §", "gh api -XPATCH repositories/123 --field=§",
                      "gh api --method=patch /repositories/123 --raw-field §", "gh api -X PATCH REPOS/a/b/ -f §",
                      "gh api -X PATCH repos%2Fa%2Fb -f §", "gh api -X PATCH repos/a//b -f §", "gh api -X PATCH repos/./a/b -F§",
                      "gh api -X PATCH https://api.github.com/repos/a/b -f §", "gh api -X PATCH repos/{owner}/{repo} -f §",
                      "gh api -X PATCH repos/a/b -f description=x -f §", "gh api -X PATCH 'repos/a/b?§'",
                      "gh api -X PATCH 'repos/a/b?x=1&§'", "GH api -X PATCH repos/a/b -f §", "g''h a\\pi -X PATCH repos/a/b -f §",
                      "gh api -X PATCH \"repos/$O/$N\" -f §"):
            self.fermati_come(forma, self.CAMPI, mp.MOTIVO_PUBBLICO)

    def test_opzioni_di_gh_repo(self):
        for forma in ("gh repo edit §", "gh repo edit a/b §", "gh repo edit § a/b", "/opt/homebrew/bin/gh repo edit §",
                      "gh repo edit --description x §", "gh repo edit \\\n  §"):
            self.fermati_come(forma, self.VISIBILITA, mp.MOTIVO_PUBBLICO)

    def test_dentro_un_altro_comando(self):
        gesti = ("gh repo edit --visibility public", "gh api -X PATCH repos/a/b -f private=false",
                 "gh api -X PUT repos/a/b/collaborators/x")
        for forma in ("bash -c '§'", "env §", "echo $(§)", "cd x && §", "f() { §; }; f", "echo '§' | sh", "watch -n5 §",
                      "sh <<'EOF'\n§\nEOF", "python3 -c \"import os; os.system('§')\"", "echo x | xargs §"):
            self.fermati_come(forma, gesti)

    def test_pezzi_che_non_si_leggono(self):
        self.fermati(('gh api -X PATCH repos/a/b -f "$X"', 'gh api -X PATCH repos/a/b -F "$X=false"', "gh repo edit $X",
                      'gh repo edit "$X"', "gh repo edit --$X public", "gh repo edit --{x,visibility=public}",
                      "gh repo edit --visib*", "echo '--visibility public' | xargs gh repo edit -d x"), mp.MOTIVO_CHIARO)
        # il valore scritto prima si legge; un indirizzo che non si legge era già fermo
        self.fermati(("X='--visibility public'; gh repo edit $X", "gh api -X PATCH repos/$R -f private=false",
                      "gh api -X PATCH repositories/$ID -f private=false", 'gh api -X PATCH "$U" -f visibility=public'))

    def test_progetto_in_una_variabile_con_il_campo_attaccato(self):
        """Le opzioni attaccate (`-Fx=y`, `--field=x=y`, `--input=f`, `-iX PATCH`) valgono come quelle staccate."""
        for progetto in ('"repos/$R"', "repos/$R", "repositories/$ID", '"$U"', "repos/$(cat r)"):
            for campo in self.CAMPI:
                self.fermati([c.replace("§", progetto).replace("CAMPO", campo) for c in (
                    "gh api § -FCAMPO", "gh api § -fCAMPO", "gh api § --field=CAMPO", "gh api --raw-field=CAMPO §",
                    "gh api -iX PATCH § -FCAMPO", "gh api § -iFCAMPO")], mp.MOTIVO_CHIARO)
            self.fermati([c.replace("§", progetto) for c in (
                "gh api § --input=f.json", "gh api -iX PATCH § --input=f.json", "gh api § -Fdefault_branch=x")], mp.MOTIVO_CHIARO)
        self.fermati(('gh api -iX PUT "repos/$R/collaborators/x"', 'gh api repos/a/b -iX "$M"', 'gh api repos/a/b -F"$X"',
                      'gh api repos/a/b --field="$X=false"', "echo repos/a/b | xargs gh api -Fprivate=false",
                      "echo repos/a/b | xargs gh api --input=f.json", "gh api -X PUT repos/a/b/page?"), mp.MOTIVO_CHIARO)
        self.fermati(("R=$(gh repo view --json nameWithOwner -q .nameWithOwner); gh api \"repos/$R\" -Fprivate=false",))
        self.liberi(('gh api -X GET "repos/$R/pulls" -fstate=open', 'gh api "repos/$R/pulls" --jq=.x', 'gh api -i "repos/$R"',
                     'gh api repos/a/b/issues/3/comments --raw-field=body="$T"', "gh api repos/{owner}/{repo}/issues -ftitle=x",
                     'gh api repos/a/b -XPATCH -fdescription="$D"', "echo repos/a/b | xargs gh api --jq=.x"))

    def test_una_parola_uguale_a_un_gesto_puo_essere_un_titolo(self):
        self.fermati(("gh repo deploy-key add k.pub -t new", "gh repo deploy-key add k.pub -t create",
                      "gh repo deploy-key add k.pub --title edit", "gh repo create x --public -d edit",
                      "gh repo new edit --internal", "gh repo edit new --visibility public", "gh repo edit create --allow-forking"),
                     mp.MOTIVO_PUBBLICO)
        self.liberi(("gh repo create x --private -d edit", "gh repo edit new --description add", "gh repo view new"))

    def test_indirizzi_che_mostrano_il_contenuto(self):
        for progetto in ("repos/a/b", "repositories/123", "/REPOS/a/b", "repos/{owner}/{repo}"):
            self.fermati([c.replace("§", progetto) for c in (
                "gh api §/pages -f source[branch]=main", "gh api -X PUT §/pages -F public=true", "gh api -X POST §/pages/builds",
                "gh api -X PUT §/collaborators/x", "gh api -X PUT §/collaborators/x -f permission=pull",
                "gh api -X PATCH §/invitations/3 -f permissions=admin", "gh api §/keys -f key=x", "gh api §/hooks -f name=web",
                "gh api -X PATCH §/hooks/1/config -f url=x", "gh api §/keys --input chiave.json",
                "gh api §/transfer -f new_owner=x", "gh api §/generate -f name=x", "gh api -X POST §%2Ftransfer/")],
                mp.MOTIVO_PUBBLICO)
        self.fermati(("gh api -X PUT orgs/o/teams/t/repos/a/b", "gh api -X PUT teams/9/repos/a/b",
                      "gh api -X PUT organizations/1/team/2/repos/a/b", "gh api -X PUT user/installations/1/repositories/2",
                      "gh api -X POST user/codespaces/x/publish", "gh repo deploy-key add k.pub",
                      "gh repo deploy-key -R a/b add k.pub"), mp.MOTIVO_PUBBLICO)

    def test_un_progetto_nuovo_gia_aperto(self):
        self.fermati(("gh repo create x --public --source=. --push", "gh repo new x --public", "gh repo create x --internal",
                      "gh repo create --public=true x"), mp.MOTIVO_PUBBLICO)
        self.liberi(("gh repo create x --private", "gh repo new x --private"))

    def test_campo_scritto_con_i_percento(self):
        self.fermati(("gh api -X PATCH 'repos/a/b?%70rivate=false'", "gh api -X PATCH 'repos/a/b?x=1&visibilit%79=public'"),
                     mp.MOTIVO_PUBBLICO)

    def test_con_una_domanda_graphql(self):
        self.fermati((graphql('createRepository(input:{name:"x", visibility:PUBLIC})'),
                      graphql('CREATEREPOSITORY(input:{name:"x", Visibility:PUBLIC})'),
                      graphql('updateTeamsRepository(input:{repositoryId:"x", teamIds:["y"]})'),
                      "gh api graphql -f query='mutation($i:X!) { cloneTemplateRepository(input:$i) { a } }' -f i[name]=x",
                      "gh api graphql -f query='mutation($i:X!) { createRepository(input:$i) { a } }' -f i[visibility]=PUBLIC"),
                     mp.MOTIVO_PUBBLICO)
        self.fermati(("watch " + graphql("createRepository(input:{visibility:PUBLIC})"),
                      "python3 -c \"import os; os.system('gh api graphql -f query=mutation{createRepository(input:{visibility:PUBLIC}){a}}')\"",
                      """python3 -c 'import os; os.system("gh api graphql -f query=\\"mutation { createRepository(input:{visibility:PUBLIC}) { a } }\\"")'"""))
        self.liberi(("gh api graphql -f query='query { repository(owner:\"a\", name:\"b\") { isPrivate visibility } }'",
                     graphql('addComment(input:{subjectId:"x", body:"ciao"})')))

    def test_http_con_il_testo_attaccato(self):
        self.fermati(("http --raw='{\"private\":false}' api.github.com/repos/a/b",
                      "http PATCH api.github.com/repos/a/b private:=false",
                      "curl -X PATCH https://api.github.com/repos/a/b -d '{\"private\":false}'"), mp.MOTIVO_CHIAVE)

    def test_leggere_e_togliere_restano_liberi(self):
        self.liberi(("gh repo view a/b --json visibility,isPrivate", "gh repo list --visibility public", "gh repo edit --help",
                     "gh repo edit --description 'Che cosa fa?'", "gh repo edit \\\n  --description x", "gh repo deploy-key list",
                     "gh repo deploy-key delete 3", "gh api repos/a/b --jq .visibility", "gh api repos/a/b/pages",
                     "gh api -X GET repos/a/b -f visibility=x", "gh api repos/a/b/collaborators", "gh api repos/a/b/hooks",
                     "gh api -X DELETE repos/a/b/pages", "gh api -X DELETE repos/a/b/keys/3",
                     "gh api -X DELETE repos/a/b/collaborators/x", "gh api -X DELETE repos/a/b/hooks/3"))

    def test_i_comandi_di_tutti_i_giorni_restano_liberi(self):
        self.liberi(("gh api -X PATCH repos/a/b -F has_wiki=false", 'gh api -X PATCH repos/a/b -f description="$D"',
                     'gh api repos/a/b/issues -f "$K=x"',
                     "gh api user/repos -f name=x -F private=true", "gh api orgs/o/actions/secrets/x -f visibility=all",
                     "gh api -X PUT repos/a/b/contents/docs/pages -f message=x",
                     "gh api -X PATCH repos/a/b/git/refs/heads/ai/hooks -f sha=x",
                     "gh api repos/a/b/issues/1/comments -f body='private=false visibility'",
                     "gh api -X PATCH repos/a/b/pulls/3 -f body='come mai? private=false'",
                     "gh api repos/a/b/pulls -f title='Per: x' -f head=ai/x -f base=sviluppo", "gh label create new --color fff",
                     "gh pr comment 3 --body 'gh repo edit --visibility public'", "git log --grep='visibility'"))

    def test_da_evento(self):
        for comando in ("gh repo edit --visibility public", "gh api -X PATCH repositories/1 -F private=false"):
            with self.subTest(comando):
                risultato = mp.da_evento({"tool_input": {"command": comando}, "cwd": "."})
                self.assertEqual(risultato, ("blocca", mp.MOTIVO_PUBBLICO), comando)


class TestChiVedeIlProgettoAltreForme(Base):
    """Ordine K99a: le altre forme dei comandi che mostrano un progetto privato o aprono l'account di Titolare."""

    PROGETTO_APERTO = 'gh api -X PATCH "repos/$R" -f private=false'

    def test_le_chiavi_e_la_posta_dell_account(self):
        self.fermati(("gh ssh-key add k.pub", "gh ssh-key add --type signing k.pub -t casa", "gh gpg-key add k.asc",
                      "gh api user/keys -f key=x -f title=y", "gh api -X POST /user/keys --input k.json",
                      "gh api user/gpg_keys -f armored_public_key=x", "gh api user/ssh_signing_keys -f key=x",
                      "gh api user/emails -f emails[]=x", "bash -c 'gh ssh-key add k.pub'"), mp.MOTIVO_PUBBLICO)

    def test_le_persone_di_un_organizzazione(self):
        self.fermati(("gh api orgs/o/invitations -f email=x", "gh api -X PUT orgs/o/memberships/x -f role=admin",
                      "gh api -X PUT orgs/o/outside_collaborators/x", "gh api -X PUT orgs/o/teams/t/memberships/x",
                      "gh api -X PUT teams/3/members/x", "gh api organizations/3/invitations -f email=x",
                      "gh api organizations/3/repos -f name=x", "gh api -X PUT organizations/3/team/4/memberships/x"), mp.MOTIVO_PUBBLICO)

    def test_opzioni_prima_del_nome_del_comando(self):
        self.fermati(("gh --help=false repo edit --visibility public", "gh --visibility public repo edit",
                      "gh repo --visibility=public edit", "gh -X PATCH api repos/a/b -f private=false",
                      "gh -XPATCH api repos/a/b -f private=false", "gh --help=false ssh-key add k"), mp.MOTIVO_PUBBLICO)
        self.fermati(("gh --help=false repo delete a/b --yes", "gh repo --default-branch x edit"), mp.MOTIVO_GITHUB)
        self.fermati(("gh --help=false pr merge 5", "gh -X PUT api repos/a/b/pulls/3/merge"), mp.MOTIVO_MAIN)
        self.fermati(("gh --help=false api -X PATCH \"repos/$R\" -f private=false",), mp.MOTIVO_CHIARO)
        self.liberi(("gh --help", "gh --version", "gh -R a/b pr list", "gh --repo a/b pr view 3 --json title", "gh pr -R a/b view 3",
                     "gh -X GET api repos/a/b", "gh -- repo", "gh", '$PY -m pytest tests "$F"'))

    def test_un_interruttore_con_il_suo_valore(self):
        self.fermati(("gh api -i=t repos/a/b -X PATCH -f private=false", "gh api repos/a/b -i=t -XPATCH -fprivate=false"),
                     mp.MOTIVO_PUBBLICO)
        self.fermati(("gh api -i=t repos/a/b/git/refs/heads/main -XDELETE",), mp.MOTIVO_CANCELLA)
        self.liberi(("gh api -i=t repos/a/b", "gh api -i=true repos/a/b/pulls"))

    def test_un_progetto_nasce_solo_privato(self):
        self.fermati(("gh api user/repos -f name=x", "gh api user/repos -f name=x -F private=false",
                      "gh api user/repos -f name=x -f visibility=private", "gh api user/repos --input r.json",
                      "gh api user/repos --input r.json -F private=true",
                      "gh api orgs/o/repos -f name=x", "gh api orgs/o/repos -f name=x -f visibility=public",
                      "gh api orgs/o/repos -f name=x -F private=true -f visibility=public"), mp.MOTIVO_PUBBLICO)
        self.fermati(('gh api user/repos -f name=x -F private=true -f "$X"',), mp.MOTIVO_CHIARO)
        self.liberi(("gh api user/repos", "gh api user/repos -X GET -f per_page=100", "gh api user/repos -f name=x -F private=true",
                     "gh api orgs/o/repos -f name=x -f visibility=private", "gh api user/repos -f name=x \\\n  -F private=true"))

    def test_un_comando_su_piu_righe_si_legge_intero(self):
        """`--private` può stare nella riga dopo, se la riga continua davvero."""
        self.liberi(("gh api user/repos \\\n  -f name=x \\\n  -F private=true", 'gh repo create "$N" \\\n  --private',
                     "bash -c 'gh api user/repos -f name=x \\\n  -F private=true'"))
        self.fermati(("gh api user/repos -f name=x \\\n  -f a=b", "gh api user/repos -f name=x\nls \\\n  -F private=true",
                      "gh api user/repos -f name=x # \\\n  -F private=true", "gh api user/repos -f name=x\\\\\n -F private=true",
                      'bash -c "gh api user/repos -f name=x \\\\\\\\\n -F private=true"'),
                     mp.MOTIVO_PUBBLICO)
        self.fermati(('gh repo create "$N" \\\n  -d x',), mp.MOTIVO_CHIARO)

    def test_una_parola_in_piu_che_non_si_legge(self):
        self.fermati(("gh api repos/a/b $X", 'gh api -X PATCH repos/a/b "$X"', 'gh api "$X" repos/a/b', 'gh api --"$X" repos/a/b',
                      'gh api -"$X" repos/a/b', 'gh api -i"$X" repos/a/b', 'gh api graphql "$X"', "cat f | xargs gh api repos/a/b",
                      'gh repo create x "$P"', 'gh repo create "$P"', "gh repo create x --private --$P", "cat f | xargs gh repo create x",
                      'gh repo deploy-key "$S" k.pub', "cat f | xargs gh repo deploy-key"), mp.MOTIVO_CHIARO)
        self.fermati(('gh api "$U" "$X"', 'gh api "repos/$R" "$X"', 'gh api "repositories/$ID/keys" --"$X"', 'gh api "$U/keys" "$X"', 'gh api "$U/collaborators/x" --"$X"'),
                     mp.MOTIVO_CHIARO)
        self.liberi(('gh api "repos/$R"', 'gh api repos/a/b --jq "$X"', 'gh api repos/a/b/issues/3/comments "$X"',
                     'gh repo create "$N" --private', 'gh repo create x --private -d "$D"', 'gh repo create x --private -d"$D"',
                     "gh repo create x \\\n  --private", "gh repo deploy-key list", 'gh repo deploy-key delete "$ID"',
                     "echo 3 | xargs -I{} gh api repos/a/b/pulls/{}", "echo a/b | xargs -I{} gh api repos/{}",
                     "echo x | xargs -I{} gh repo create {} --private", 'gh repo view "$X"',
                     "gh api graphql -F owner=$O -f query='query($owner:String!){repository(owner:$owner,name:\"b\"){id}}'"))

    def test_troppe_parole_che_non_si_leggono(self):
        """Oltre 20 il guardiano non le prova una per una: nel dubbio si ferma, e resta veloce."""
        self.fermati(("gh api repos/a/b/issues/3/comments" + ' --"$X"' * 21,), mp.MOTIVO_CHIARO)
        self.liberi(("gh api repos/a/b/issues/3/comments" + ' --"$X"' * 20,))

    def test_un_valore_senza_virgolette_puo_portare_un_opzione(self):
        self.fermati(("gh api -X PATCH repos/a/b -f description=$D", "gh repo create x --private -d $D",
                      "gh api repos/$R -X GET -f a=b", "gh api repos/a/b/keys -X GET -f per_page=$N",
                      'gh api -X GET "repos/$R" -f sha="$S"$X'), mp.MOTIVO_VIRGOLETTE)
        self.liberi(('gh api -X PATCH repos/a/b -f description="$D"', "gh api repos/a/b/issues -f title=$T", "gh api repos/$R",
                     "gh api -X PATCH repos/a/b/pulls/3 -f title=$T", "gh issue create -t $T",
                     "gh api graphql -F owner=$O -f query='{viewer{login}}'"))

    def test_un_indirizzo_che_torna_indietro(self):
        self.fermati(("gh api -X PATCH repos/a/b/x/.. -f private=false", "gh api -X PATCH repos/a/c/../b -f private=false",
                      "gh api -X PUT repos/a/b/x/../collaborators/z", "gh api -X PATCH repos/a/b/. -F private=false"), mp.MOTIVO_PUBBLICO)
        self.liberi(("gh api repos/a/b/x/..", "gh api repos/a/b/compare/x...y", "gh api repos/a/b/contents/.github",
                     "gh api -X PUT repos/a/b/contents/.github/x.yml -f message=x -f branch=ai/x"))

    def test_dentro_un_comando_che_ne_lancia_un_altro(self):
        """Il progetto in una variabile si vede anche nei testi che un altro programma lancerà."""
        for forma in ("watch '§'", "trap '§' EXIT", "ssh h '§'", "tmux new -d '§'", "at now <<< '§'"):
            self.fermati([forma.replace("§", self.PROGETTO_APERTO), forma.replace("§", 'gh api -X PUT "repos/$R/collaborators/x"')])
        self.fermati(("python3 -c 'import os; os.system(f\"gh api -X PATCH repos/{r} -f private=false\")'",
                      "python3 -c 'import os; os.system(\"gh api -X PATCH repos/%s -f private=false\" % r)'",
                      "python3 -c \"import subprocess; subprocess.run(['gh', 'repo', 'edit', '--visibility', 'public'])\"",
                      "echo '-X PATCH repos/a/b -f private=false' | xargs gh api"))
        self.liberi(("watch 'gh api \"repos/$R/pulls\"'", "tmux new -d 'gh run watch 3'", "trap 'gh pr list' EXIT",
                     "python3 -c \"import subprocess; subprocess.run(['gh', 'repo', 'view'])\"", "echo a/b | xargs gh repo view",
                     "git ls-files | xargs grep -n 'gh repo edit'"))

    IN_ALTRI_LINGUAGGI = ('python3 -c "import subprocess as s; s.run([§], check=True)"', "python3 <<'E'\nimport subprocess\nsubprocess.run((§))\nE",
                          'ruby -e "system(§)"', "python3 -c \"import subprocess as s; s.run([§])\" | cat")

    def test_un_comando_scritto_come_elenco_di_parole(self):
        """`['gh', 'repo', 'edit', r, …]`: anche con le variabili, i pezzi sommati e le virgolette con la `f` davanti."""
        for forma in self.IN_ALTRI_LINGUAGGI:
            self.fermati([forma.replace("§", elenco) for elenco in (
                "'gh','repo','edit','--visibility','public'", "'gh', 'repo', 'edit', r, '--visibility', 'public'",
                "'gh', 'repo', 'edit', str(r), '--visibility', 'public'", "'gh', 'repo', 'edit', c['r'], '--visibility', 'public'",
                "'gh', 'repo', 'edit', a.r, '--visibility', v", "'gh', 'repo', 'edit', *altre", "'gh', 'repo', 'delete', r, '--yes'",
                "'gh', 'api', '-X', 'PATCH', 'repos/a/b', '-F', 'private=false'",
                "'gh', 'api', 'repos/a/b', '-X', 'PATCH', '-f', 'private=false'",
                "'gh', 'api', '-X', 'PATCH', f'repos/{r}', '-F', 'private=false'",
                "'gh', 'api', '-X', 'PATCH', 'repos/' + r, '-F', 'private=false'",
                "'gh', 'api', '-iXpatch', f'repositories/{n}', '-iFprivate=false'",
                "'gh', 'api', 'repositories/' + n, '-F', 'private=false'", "'gh', 'api', '-X', 'PUT', 'repos/' + r + '/collaborators/x'",
                "'gh', 'api', 'user/keys', '-f', 'key=x'", "'gh', 'api', 'user/repos', '-f', 'name=x'", "'gh', 'ssh-key', 'add', k",
                "'gh', 'pr', 'merge', n", "'gh' , 'api' , 'repos/a/b' , x")])
        for elenco in ("['repo', 'edit', '--visibility', 'public']", "[`repo`, `edit`, `${r}`, `--visibility`, `public`]",
        "['repo', 'delete', 'a/b', '--yes']",
                       "['api', '-X', 'PATCH', `repos/${r}`, '-F', 'private=false']",
                       "['api', '-X', 'PATCH', 'repos/a/b', '-F', 'private=false']"):
            self.fermati((f"node <<'E'\nrequire('child_process').spawnSync('gh', {elenco})\nE",))
        self.fermati((r"""ruby -e 'system("gh", "api", "-X", "PATCH", "repos/#{r}", "-F", "private=false")'""",
                      "watch 'gh api \"repos/$R\" -f\"private=false\"'", "trap 'gh api \"$U\" -F\"key=x\"' EXIT"))

    def test_un_elenco_di_parole_innocuo_resta_libero(self):
        for forma in self.IN_ALTRI_LINGUAGGI:
            self.liberi([forma.replace("§", elenco) for elenco in (
                "'gh', 'repo', 'view', r", "'gh', 'pr', 'view', str(n), '--json', 'title'", "'gh', 'api', url", "'gh', 'run', 'list', '-L', '5'",
                "'gh', 'api', f'repos/{r}/pulls', '--jq', q", "'gh', 'api', 'repos/' + r + '/pulls'", "'gh', 'repo', 'create', n, '--private'",
                "'gh', 'repo', 'create', str(n), '--private', '--source=.', '--push'",
                "'gh', 'api', 'user/repos', '-f', 'name=x', '-F', 'private=true'",
                "'gh', 'api', '-X', 'GET', f'repos/{r}/pulls', '-f', 'state=open'", "'gh', 'pr', 'create', '--title', t, '--body', b, '--draft'",
                "'gh', 'api', f'repos/{r}/issues/{n}/comments', '-f', f'body={b}'",
                "'gh', 'api', 'repos/a/b/keys', '--jq', '.[] | .name', '--method', 'GET'",
                "'gh', 'api', 'repos/a/b/keys', '-F', 'per_page=3', '--jq', '.[] | .name', '--method', 'GET'")])
        # la barra di `--jq`, in un comando che non è un elenco, resta com'è
        self.liberi(("bash -c 'gh api repos/$R/pulls --jq \".[] | select(.name==\\\"$N\\\")\"'", "bash -c 'gh api user/keys --jq \".[] | .key\"'"))
        self.liberi(("node <<'E'\nrequire('child_process').execFileSync('gh', ['api' , `repos/${r}/pulls/${n}` , '-i'])\nE",
                     "node <<'E'\nrequire('child_process').execFileSync('gh', ['api', `repos/a/b/issues/${n}/comments`, '-f', `body=${t}`])\nE",
                     "node <<'E'\nrequire('child_process').execFileSync('gh', ['repo', 'create', `x-${n}`, '--private'])\nE",
                     "node <<'E'\nrequire('child_process').execFileSync('gh', ['api' , 'user/repos' , '-f' , 'name=x' , '-F' , 'private=true'])\nE",
                     "node -e \"require('child_process').execFileSync('gh', ['pr', 'view', n])\""))

    def test_due_pezzi_variabili_nello_stesso_comando(self):
        """Il progetto, la persona e il numero possono essere tre variabili diverse, scritte in tutti i modi del linguaggio."""
        for forma in self.IN_ALTRI_LINGUAGGI:
            self.fermati([forma.replace("§", elenco) for elenco in (
                "'gh', 'api', '-X', 'PUT', f'repos/{r}/collaborators/{u}'", "'gh', 'api', '-X', 'PUT', f'repos/{r}/pulls/{n}/merge'",
                "'gh', 'api', '-X', 'PUT', f'{base}/collaborators/{u}'", "'gh', 'api', '-X', 'PUT', '%s/collaborators/x' % base",
                "'gh', 'api', '-X', 'PATCH', 'repos/{}'.format(r), '-F', 'private=false'", "'gh', 'api', '-X', 'PATCH', f'repos/{o}/{p}', '-F', 'private=false'",
                "'gh', 'api', '-X', 'PUT', 'repos/%s/pulls/%d/merge' % (r, n)", "'gh', 'api', '-X', 'DELETE', 'repos/{}/git/refs/heads/main'.format(r)",
                "'gh', 'api', '-X', 'PATCH', 'repos/%s' % r, '-F', 'private=false'", "'gh', 'repo', 'edit', o + '/' + n, '--visibility', 'public'",
                "'gh', 'api', 'graphql', '-f', 'query=mutation{createRepository(input:{visibility:PUBLIC}){x}}'")])
        self.fermati(("python3 -c \"import os; os.system(f'gh api -X PUT repos/{r}/pulls/{n}/merge')\"",
                      "python3 -c \"import os; os.system('gh api -X PUT repos/%s/collaborators/%s' % (r, u))\"",
                      "python3 -c \"import subprocess as s; s.run(f'gh api -X PUT repos/{r}/pulls/{n}/merge', shell=True)\"",
                      "python3 <<'E'\nrun([\n    'gh', 'api', '--method', 'PATCH',  # una nota\n    f'repos/{r}',\n    '-F', 'private=false',\n])\nE",
                      "python3 <<'E'\nrun(['gh', 'api', f'repos/{r}/pulls/{n}/merge', '--method=PUT',])\nE"))

    def test_piu_pezzi_variabili_in_un_comando_innocuo(self):
        for forma in self.IN_ALTRI_LINGUAGGI:
            self.liberi([forma.replace("§", elenco) for elenco in (
                "'gh', 'api', '-X', 'PATCH', f'repos/{r}/pulls/{n}', '-f', f'title={t}'", "'gh', 'api', f'repos/{r}/collaborators/{u}'",
                "'gh', 'api', '-X', 'POST', 'repos/{}/issues/{}/comments'.format(r, n), '-f', 'body=' + b",
                "'gh', 'api', '-X', 'POST', 'repos/%s/issues/%s/labels' % (r, n), '-f', 'labels[]=x'", "'gh', 'api', 'repos/%s/pulls' % r",
                "'gh', 'api', '-X', 'PATCH', f'{base}/pulls/{n}', '-f', f'title={t}'", "'gh', 'repo', 'view', o + '/' + n",
                "'gh', 'api', '-X', 'GET', 'repos/%s/%s' % (o, p)", "'gh', 'api', '-X', 'DELETE', 'repos/{}/{}/git/refs/heads/{}'.format(o, p, b)",
                "'gh', 'api', '-X', 'DELETE', f'repos/{r}/git/refs/heads/{b}'", "'gh', 'api', 'graphql', '-f', 'query={viewer{login}}'")])
        self.liberi(("python3 <<'E'\nrun([\n    'gh', 'api', f'repos/{r}/pulls/{n}',  # una nota\n    '--method=GET',\n], check=True)\nE",
                     "python3 <<'E'\nrun([\n    'gh', 'api', 'repos/%s/pulls/%s/merge' % (r, n,),\n    '--method=GET',\n], check=True)\nE"))

    def test_curl_con_il_metodo_dopo_l_uguale(self):
        """Il metodo si legge dov'è scritto: dopo l'uguale, se c'è, se no nella parola dopo."""
        indirizzo = "https://api.github.com/repos/a/b"
        self.liberi([f"curl {metodo} {indirizzo}" for metodo in ("--request=GET", "--req=GET", "--request GET", "--req GET")])
        self.fermati([f"curl {metodo} {indirizzo}" for metodo in ("--request=PUT", "--req=PUT", "--request PUT", "--req PUT")])

    def test_un_altro_linguaggio_che_scrive_a_github(self):
        self.fermati(("python3 -c \"import requests; requests.patch('https://api.github.com/repos/a/b', json={'x': 1})\"",
                      "python3 -c \"import requests; requests.request('PATCH', 'https://api.github.com/repos/a/b')\"",
                      "node -e \"fetch('https://api.github.com/repos/a/b', {method: 'PATCH', body: '{}'})\"",
                      "python3 <<'E'\nimport requests\nrequests.put('https://api.github.com/repos/a/b/collaborators/x')\nE"),
                     mp.MOTIVO_CHIAVE)
        self.liberi(("python3 -c \"import requests; print(requests.get('https://api.github.com/repos/a/b').json())\"",
                     "python3 -c \"import requests; requests.post('https://esempio.it/x', json={})\"",
                     "curl -s https://api.github.com/repos/a/b | python3 -c 'import json,sys; print(json.load(sys.stdin)[\"private\"])'"))

    def test_opzioni_accorciate_e_dati_dalla_barra(self):
        indirizzo = "https://api.github.com/repos/a/b"
        self.fermati([f"{c} {indirizzo}" for c in (
            "curl --reques PATCH", "curl --req=PATCH", "curl --dat x", "curl --js x", "curl --upl f", "curl --expand-data x",
            "wget --meth=PATCH", "wget --me PATCH", "wget --post-d=x", "wget --body-d=x", "wget --exe x",
            "wget --conf f", "echo '{}' | http", "cat f | xh")], mp.MOTIVO_CHIAVE)
        self.fermati((f"http {indirizzo} < f.json", f"http {indirizzo} <<< '{{}}'"), mp.MOTIVO_CHIAVE)
        self.liberi((f"http {indirizzo}", f"echo x | http --ignore-stdin {indirizzo}", f"echo x | http GET {indirizzo}",
                     "echo '{}' | http esempio.it/x", f"curl --retry 3 {indirizzo}", f"wget --metalink-over-http {indirizzo}"))

    def test_un_terminale_finto_che_fa_le_domande(self):
        self.fermati(("script -qec 'gh repo edit' /dev/null", "script -q /dev/null gh repo edit", "unbuffer gh repo edit a/b",
                      "tmux new -d 'gh repo create'", "expect -c 'spawn gh repo edit; send x'"))
        self.liberi(("script -qc 'python x.py' /dev/null", "unbuffer gh repo view", "script -q /dev/null gh pr list"))

    def test_una_lettura_scritta_chiara_resta_libera(self):
        """Con `-X GET` i campi sono solo filtri: leggere un progetto scritto in una variabile non cambia niente."""
        self.liberi(('gh api -X GET -f state=open "repos/$R/pulls"', 'gh api -iX GET -f state=open "repos/$R/pulls"',
                     'gh api --method GET -F per_page=100 "repos/$R/issues/$N/comments"'))
        self.fermati(('gh api -X GET -X PATCH -f state=open "repos/$R"', "cat f | xargs gh api -X GET -f state=open",
                      'gh api -f state=open "repos/$R/pulls"'), mp.MOTIVO_CHIARO)

    def test_i_comandi_di_tutti_i_giorni(self):
        self.liberi(('gh api repos/a/b/pulls -f title="$T" -f base=sviluppo -f head=ai/x -F body=@corpo.md -F draft=true',
                     "gh api -X PATCH repos/a/b/pulls/3 -F body=@corpo.md", "gh api repos/a/b/issues/3/comments -F body=@nota.md",
                     "gh api -X POST repos/a/b/pulls/3/requested_reviewers -f 'reviewers[]=x'", 'gh pr edit "$N" --title "$T"',
                     'gh pr create --draft --title "$T" --body-file c.md', "gh api -X POST repos/a/b/actions/runs/3/rerun-failed-jobs",
                     "gh run list --limit 5", "gh ssh-key list", "gh api user/keys", "gh auth status"))

    def test_da_evento(self):
        for comando in ("gh ssh-key add k.pub", "gh --help=false repo edit --visibility public", "gh api repos/a/b $X",
                        f"watch '{self.PROGETTO_APERTO}'"):
            with self.subTest(comando):
                risultato = mp.da_evento({"tool_input": {"command": comando}, "cwd": "/"})
                self.assertTrue(risultato and risultato[0] == "blocca", comando)


if __name__ == "__main__":
    unittest.main()
