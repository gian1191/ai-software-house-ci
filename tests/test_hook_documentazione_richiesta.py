"""S24: il guardiano della documentazione ferma anche chi apre una richiesta di unione, o la segna pronta, senza le due guide.

I comandi sono dati al guardiano vero, in un progetto git vero con il suo `origin` in una cartella."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
GUARDIANO = RADICE / "tools" / "hooks" / "documentazione.py"
sys.path.insert(0, str(GUARDIANO.parent))
import documentazione

CREA_API = "gh api repos/gian1191/ai-software-house/pulls -f title=x -f head=ai/lavoro -f base=sviluppo"
APRONO = (
    "gh pr create --draft --base sviluppo --title 'Per: x' --body y",
    "gh pr create -B sviluppo -H ai/lavoro",
    "gh pr new --fill",
    "gh pr create --base=sviluppo --fill",
    "gh pr -R gian1191/ai-software-house create --fill",
    "gh -R gian1191/ai-software-house pr create --fill",
    "gh pr reopen 12",
    "gh pr ready",
    "gh pr ready 12",
    CREA_API,
    "gh api -X POST /repos/gian1191/ai-software-house/pulls --input corpo.json",
    "gh api --method=POST 'repos/{owner}/{repo}/pulls' -F draft=true -fbase=sviluppo -fhead=gian1191:ai/lavoro",
    "gh api repositories/123/pulls --raw-field base=sviluppo",
    "gh api -X POST repos/gian1191/ai-software-house/pulls/12/ccr/ready_for_review",
    "gh api graphql -f query='mutation { markPullRequestReadyForReview(input: {}) { clientMutationId } }'",
    "gh api graphql -f query='mutation { createPullRequest(input: {}) { clientMutationId } }'",
    # comandi composti e altri modi di scriverli
    "git push -u origin ai/lavoro && gh pr create --fill",
    "git status; gh pr create --fill",
    "git push\ngh pr create --fill",
    "gh pr create \\\n  --base sviluppo \\\n  --fill",
    "N=$(gh pr create --fill)",
    "echo `gh pr create --fill`",
    "(gh pr create --fill)",
    "if true; then gh pr create --fill; fi",
    "env GH_PAGER=cat gh pr create --fill",
    "GH_PAGER=cat timeout 60 /opt/homebrew/bin/gh pr create --fill",
    "bash -c 'gh pr create --fill'",
    "eval \"gh pr create --fill\"",
    "bash <<'FINE'\ngh pr create --fill\nFINE",
    "echo 'gh pr create --fill' | bash",
    "GH=gh; $GH pr create --fill",
    'gh "pr" "create" --fill',
    "gh pr create --title x --body \"$(cat <<'FINE'\nl'ordine è fatto\nFINE\n)\"",
    "# l'ultimo passo\ngh pr create --fill",
    "gh pr create --fill && echo 'non chiuso",
)
NON_APRONO = (
    "gh pr list", "gh pr view 12", "gh pr edit 12 --title x", "gh pr ready 12 --undo", "gh pr", "gh",
    "gh api repos/gian1191/ai-software-house/pulls", "gh api 'repos/a/b/pulls?state=open' --jq length",
    "gh api -X GET repos/a/b/pulls -f state=open", "gh api -X PATCH repos/a/b/pulls/12 -f body=x",
    "gh api repos/a/b/pulls/12/ccr/review_threads", "gh api graphql -f query='query { viewer { login } }'",
    'echo "gh pr create"', "grep -rn 'gh pr create' tools", "cat > nota.md <<'FINE'\ngh pr create --fill\nFINE",
    "# gh pr create\nls", "git log --grep 'pr create'", "ls", "",
)


def git(cartella, *argomenti):
    subprocess.run(["git", "-c", "user.email=a@b.c", "-c", "user.name=t", "-c", "commit.gpgsign=false", *argomenti],
                   cwd=cartella, check=True, capture_output=True)


class RichiestaTest(unittest.TestCase):
    def setUp(self):
        cartella = tempfile.TemporaryDirectory()
        self.addCleanup(cartella.cleanup)
        self.progetto = Path(cartella.name, "progetto")
        git(cartella.name, "init", "-q", "-b", "main", str(self.progetto))
        self.salva({"a.txt": "1"})
        git(self.progetto, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.salva({"tools/di_sviluppo.py": "x = 1\n", "docs/architettura/a.md": "1", "docs/guida/a.md": "1"})
        git(self.progetto, "update-ref", "refs/remotes/origin/sviluppo", "HEAD")
        git(self.progetto, "checkout", "-q", "-b", "ai/lavoro")

    def scrivi(self, file):
        for nome, testo in file.items():
            (self.progetto / nome).parent.mkdir(parents=True, exist_ok=True)
            (self.progetto / nome).write_text(testo, encoding="utf-8")

    def salva(self, file):
        self.scrivi(file)
        git(self.progetto, "add", "-A")
        git(self.progetto, "commit", "-q", "-m", "lavoro")

    def giudizio(self, comando, cwd=None):
        with unittest.mock.patch.dict(os.environ, {"RAMO_BASE": "sviluppo"}):
            return documentazione.da_evento({"tool_name": "Bash", "tool_input": {"command": comando},
                                             "cwd": str(cwd or self.progetto)})

    def test_senza_guide_si_ferma_ogni_modo_di_aprirla(self):
        self.salva({"tools/x.py": "x = 1\n"})
        for comando in APRONO:
            with self.subTest(comando=comando):
                azione, motivo = self.giudizio(comando) or ("passa", "")
                self.assertEqual(azione, "blocca")
                self.assertIn("tecnica", motivo)
                self.assertIn("parole semplici", motivo)

    def test_gli_altri_comandi_passano(self):
        self.salva({"tools/x.py": "x = 1\n"})
        for comando in NON_APRONO:
            with self.subTest(comando=comando):
                self.assertIsNone(self.giudizio(comando))

    def test_con_le_due_guide_passa(self):
        self.salva({"tools/x.py": "x = 1\n", "docs/architettura/a.md": "2", "docs/guida/a.md": "2"})
        for comando in APRONO:
            with self.subTest(comando=comando):
                self.assertIsNone(self.giudizio(comando))

    def test_solo_prove_o_solo_documenti_passano(self):
        for file in ({"tests/test_x.py": "x = 1\n"}, {"docs/nota.md": "x"}):
            self.salva(file)
            for comando in APRONO:
                with self.subTest(file=file, comando=comando):
                    self.assertIsNone(self.giudizio(comando))

    def test_guide_scritte_ma_non_salvate_non_bastano(self):
        self.salva({"tools/x.py": "x = 1\n"})
        self.scrivi({"docs/architettura/a.md": "2", "docs/guida/a.md": "2"})
        self.assertEqual(self.giudizio("gh pr create --fill")[0], "blocca")
        self.assertIsNone(self.giudizio("git add -A && git commit -m x && gh pr create --fill"))

    def test_codice_ancora_da_salvare_nello_stesso_comando(self):
        self.scrivi({"tools/x.py": "x = 1\n"})
        self.assertEqual(self.giudizio("git add -A && git commit -m x && git push && gh pr create --fill")[0], "blocca")

    def test_il_confronto_e_con_la_base_scritta_nel_comando(self):
        self.salva({"tools/x.py": "x = 1\n"})
        for ambiente in ("main", "sviluppo"):  # con main la differenza contiene anche le guide degli altri lavori
            with unittest.mock.patch.dict(os.environ, {"RAMO_BASE": ambiente}):
                evento = {"tool_input": {"command": CREA_API}, "cwd": str(self.progetto)}
                self.assertEqual(documentazione.da_evento(evento)[0], "blocca", ambiente)

    def test_conta_il_ramo_della_richiesta_non_quello_aperto(self):
        self.salva({"tools/x.py": "x = 1\n"})
        git(self.progetto, "checkout", "-q", "--detach", "origin/sviluppo")
        self.assertEqual(self.giudizio(CREA_API)[0], "blocca")
        self.assertIsNone(self.giudizio("gh pr create --fill"))
        self.assertIsNone(self.giudizio("gh pr create --head ai/che-non-c-e"))

    def test_segue_la_cartella_del_comando(self):
        self.salva({"tools/x.py": "x = 1\n"})
        with tempfile.TemporaryDirectory() as altrove:
            self.assertIsNone(self.giudizio("gh pr create --fill", altrove))  # lì git non sa dire niente
            self.assertEqual(self.giudizio(f"cd {self.progetto} && gh pr create --fill", altrove)[0], "blocca")

    def test_troppi_comandi_uno_dentro_l_altro_non_si_leggono(self):
        self.salva({"tools/x.py": "x = 1\n"})
        self.assertIsNone(self.giudizio("echo " + "$(" * 6 + "gh pr create --fill" + ")" * 6))

    def test_il_guardiano_vero_blocca_con_uscita_2(self):
        self.salva({"tools/x.py": "x = 1\n"})
        evento = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": CREA_API}, "cwd": str(self.progetto)}
        fatto = subprocess.run([sys.executable, str(GUARDIANO)], input=json.dumps(evento), capture_output=True, text=True, check=False)
        self.assertEqual(fatto.returncode, 2)
        self.assertIn("manca la documentazione", fatto.stderr)

    def test_land_e_commit_restano_come_prima(self):
        self.salva({"tools/x.py": "x = 1\n"})
        self.assertEqual(self.giudizio("tools/session_sync.sh land x")[0], "blocca")
        self.assertEqual(self.giudizio("git commit -m 'gh pr create'")[0], "avvisa")


if __name__ == "__main__":
    unittest.main()
