"""Ordine G86 (sessione L307): il guardiano dei rami principali guarda anche le scorciatoie del programma di GitHub.

Creare o importare una scorciatoia di gh (`gh alias set`, anche `--shell`, `gh alias import`) è fermo, come
`git config alias.*`: dopo, un nome corto potrebbe unire una richiesta senza che il guardiano lo riconosca. Guardare
l'elenco (`gh alias list`) e cancellare una scorciatoia (`gh alias delete`) restano liberi.

In fondo, la prova delle famiglie di comandi di gh. Il guardiano elenca i pochi comandi di una parola sola
(`_GH_SEMPLICI`) e tratta ogni altra prima parola come una famiglia (due parole): una famiglia nuova è coperta da sola.
Dove gh è installato, la prova legge il suo riferimento (`gh help reference`, che non esegue nulla) e diventa rossa solo
se una famiglia che gh dichiara (o un suo altro nome) non è trattata come famiglia: una versione di gh con una famiglia
in più (`event`) non la fa diventare rossa. Dove gh non c'è, quella parte si salta e lo dice.
"""
import os
import re
import shlex
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402

RAMI = ("ai/x", "main", "sviluppo")
SCORCIATOIA = (mp.MOTIVO_SCORCIATOIA,)
# dentro un involucro può fermare prima un'altra regola: va bene, basta che sia fermo
INVOLUCRO = (mp.MOTIVO_SCORCIATOIA, mp.MOTIVO_CHIARO, mp.MOTIVO_RETE, mp.MOTIVO_RETE_MAIN, mp.MOTIVO_MAIN,
             mp.MOTIVO_GIT_SENZA_NOME)

FORME = (
    "gh alias set m 'pr merge'",
    "gh alias set --shell m 'gh pr merge 5 --merge'",
    "gh alias set -s m 'gh api -X DELETE repos/o/r/git/refs/heads/main'",
    "gh alias set --clobber m 'pr merge'",
    "gh alias set m 'pr merge' && gh m 5 --merge",
    "gh alias import f.yml",
    "gh alias import - < f.yml",
    "gh alias import --clobber f.yml",
    "cat f.yml | gh alias import -",
    "/usr/bin/gh alias set m 'pr merge'",
    "\"gh\" alias set m 'pr merge'",
    "g''h alias import f.yml",
    "env gh alias set m 'pr merge'",
    "cd .. && gh alias set m 'pr merge'",
    "true; gh alias import f.yml",
    "gh -R o/r alias set m 'pr merge'",
)
LIBERI = (
    "gh alias list", "gh alias ls", "gh alias delete m", "gh alias delete --all", "gh pr list", "gh pr view 5",
    "echo 'gh alias set m x'", "git log --grep 'gh alias set'", "gh config get editor", "gh help alias",
)


def involucri(forma):
    q = shlex.quote(forma)
    return (f"bash -c {q}", f"sh -c {q}", f"eval {q}", f"echo {q} | bash", f"watch {forma}",
            f"git rebase --exec {q} HEAD~1", "python3 -c " + shlex.quote(f"import os; os.system({forma!r})"))


class Base(unittest.TestCase):
    def fermati(self, comandi, motivi, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    risposta = mp.decidi(c, ramo)
                    self.assertIsNotNone(risposta, c)
                    self.assertEqual(risposta[0], "blocca", c)
                    self.assertIn(risposta[1], motivi, c)

    def liberi(self, comandi, rami=RAMI):
        for ramo in rami:
            for c in comandi:
                with self.subTest(comando=c, ramo=ramo):
                    self.assertIsNone(mp.decidi(c, ramo), c)


class TestCreareUnaScorciatoia(Base):
    def test_da_sola_sui_tre_rami(self):
        self.fermati(FORME, SCORCIATOIA)

    def test_dentro_gli_involucri(self):
        for forma in FORME:
            self.fermati(involucri(forma), INVOLUCRO)

    def test_la_rete_da_sola(self):
        self.assertEqual(mp._rete_di_sicurezza("bash -c 'gh alias set m \"pr merge\"'", "ai/x", None),
                         ("blocca", mp.MOTIVO_RETE))

    def test_il_motivo(self):
        for parola in ("gh alias set", "gh alias import", "git config alias", "gh alias list", "gh alias delete"):
            self.assertIn(parola, mp.MOTIVO_SCORCIATOIA)

    def test_il_pezzo_piccolo(self):
        self.assertTrue(mp._gh_crea_scorciatoia(["alias", "set", "m", "pr merge"]))
        self.assertTrue(mp._gh_crea_scorciatoia(["alias", "import", "f.yml"]))
        self.assertTrue(mp._gh_crea_scorciatoia(["--repo", "o/r", "alias", "set", "m", "x"]))
        self.assertFalse(mp._gh_crea_scorciatoia(["alias", "list"]))
        self.assertFalse(mp._gh_crea_scorciatoia(["alias", "delete", "m"]))
        self.assertFalse(mp._gh_crea_scorciatoia(["pr", "set"]))
        self.assertFalse(mp._gh_crea_scorciatoia(["alias"]))
        self.assertFalse(mp._gh_crea_scorciatoia([]))


class TestGuardareECancellareRestanoLiberi(Base):
    def test_liberi_sui_tre_rami(self):
        self.liberi(LIBERI)

    def test_liberi_dentro_una_shell(self):
        self.liberi((f"bash -c {shlex.quote(c)}" for c in LIBERI[:4]))


def _riferimento_di_gh():
    """Il riferimento di tutti i comandi di gh (`gh help reference`): solo testo, non esegue nulla."""
    ambiente = {**os.environ, "GH_NO_UPDATE_NOTIFIER": "1", "GH_PROMPT_DISABLED": "1", "NO_COLOR": "1",
                "GH_SPINNER_DISABLED": "1"}
    fuori = subprocess.run(["gh", "help", "reference"], capture_output=True, text=True, timeout=60, env=ambiente)
    return fuori.stdout


def famiglie_di_gh(riferimento):
    """Le famiglie del riferimento (i comandi con dei sottocomandi, `### gh <nome> <sotto>`) e i loro altri nomi."""
    famiglie = set()
    for blocco in re.split(r"(?m)^## ", riferimento)[1:]:
        nome = blocco.split()[1]
        if not re.search(r"(?m)^### gh " + re.escape(nome) + r" \S", blocco):
            continue
        famiglie.add(nome)
        altri = re.search(r"(?m)^Aliases\n\n(.+)$", blocco)
        famiglie.update(re.findall(r"\bgh ([\w-]+)", altri.group(1)) if altri else ())
    return famiglie


class TestLeFamiglieDiGh(unittest.TestCase):
    ESEMPIO = ("# gh reference\n\n## gh pr <command> [flags]\n\nManage pull requests\n\n### gh pr merge [flags]\n\n"
               "## gh api <endpoint> [flags]\n\nMake a request\n\n## gh codespace\n\nConnect\n\nAliases\n\ngh cs\n\n"
               "### gh codespace list\n\nList\n\n## gh agent-task <command>\n\nAliases\n\ngh agent-tasks, gh agent\n\n"
               "### gh agent-task list [flags]\n")

    def test_lettura_del_riferimento(self):
        self.assertEqual(famiglie_di_gh(self.ESEMPIO), {"pr", "codespace", "cs", "agent-task", "agent-tasks", "agent"})

    def test_una_famiglia_nuova_e_coperta_da_sola(self):
        # `event` c'è in una versione di gh più nuova di quella del Mac; `zzz-nuova` non esiste: famiglie lo stesso
        for nome in ("event", "zzz-nuova", "pr", "repo", "alias", "PR"):
            self.assertTrue(mp._gh_famiglia(nome), nome)
        for nome in ("api", "status", "browse", "co"):
            self.assertFalse(mp._gh_famiglia(nome), nome)
        for comando in ("gh event -R $Y x", "gh zzz-nuova $(echo merge) 5", "gh event a$(echo b)"):
            with self.subTest(comando=comando):
                self.assertEqual((mp.decidi(comando, "ai/x") or ("",))[0], "blocca", comando)

    def test_i_comandi_semplici_sono_pochi_e_non_sono_famiglie(self):
        self.assertLessEqual(len(mp._GH_SEMPLICI), 12)
        self.assertEqual(sorted(mp._GH_SEMPLICI & famiglie_di_gh(self.ESEMPIO)), [])

    @unittest.skipUnless(shutil.which("gh"), "gh non è installato qui: la prova con il riferimento di gh si salta")
    def test_ogni_famiglia_dichiarata_da_gh_e_trattata_come_famiglia(self):
        riferimento = _riferimento_di_gh()
        famiglie = famiglie_di_gh(riferimento)
        self.assertGreater(len(famiglie), 20, "il riferimento di gh non si legge: " + riferimento[:200])
        self.assertEqual(sorted(f for f in famiglie if not mp._gh_famiglia(f)), [],
                         "famiglie di gh che il guardiano legge con una parola sola (_GH_SEMPLICI)")


if __name__ == "__main__":
    unittest.main()
