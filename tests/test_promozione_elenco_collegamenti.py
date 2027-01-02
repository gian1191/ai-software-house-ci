import unittest
from pathlib import Path
from types import SimpleNamespace as R
from unittest import mock

from tools import promozione_pr, promuovi


def finto_gh(chiamate):
    def esegui(args, **k):
        chiamate.append(args)
        if args[0] == "gh" and args[2] == "list":
            return R(returncode=0, stdout='[{"number": 7}]')
        return R(returncode=0, stdout="")
    return esegui


class PrConElenco(unittest.TestCase):
    def test_pr_aperta_viene_aggiornata(self):
        chiamate = []
        with mock.patch.object(promozione_pr.promozione_elenco, "modifiche", return_value=["X (#623)"]):
            self.assertIsNone(promozione_pr.assicura(Path("."), finto_gh(chiamate)))
        modifica = [c for c in chiamate if c[:3] == ["gh", "pr", "edit"]]
        self.assertEqual(len(modifica), 1)
        self.assertEqual(modifica[0][3], "7")
        self.assertIn("PR 623", modifica[0][modifica[0].index("--title") + 1])

    def test_senza_modifiche_non_tocca_la_pr(self):
        chiamate = []
        with mock.patch.object(promozione_pr.promozione_elenco, "modifiche", return_value=[]):
            promozione_pr.assicura(Path("."), finto_gh(chiamate))
        self.assertFalse([c for c in chiamate if c[:3] == ["gh", "pr", "edit"]])

    def test_pr_nuova_ha_l_elenco_nel_titolo(self):
        chiamate = []

        def esegui(args, **k):
            chiamate.append(args)
            return R(returncode=0, stdout="[]")
        with mock.patch.object(promozione_pr.promozione_elenco, "modifiche", return_value=["X (#623)"]):
            promozione_pr.assicura(Path("."), esegui)
        creazione = [c for c in chiamate if c[:3] == ["gh", "pr", "create"]][0]
        self.assertIn("PR 623", creazione[creazione.index("--title") + 1])


class CommitConElenco(unittest.TestCase):
    def test_il_messaggio_del_commit_ha_le_pr(self):
        visti = []

        def git(args, **k):
            visti.append(args)
            if args[0] == "rev-parse" and args[-1].endswith("^{tree}"):
                return "altro\n"
            if args[0] == "diff":
                return " 1 file changed\n"
            if args == ["rev-parse", "ab12cd34" * 5]:
                return args[1] + "\n"
            if args[0] == "rev-parse":
                return "ab12cd34" * 5 + "\n"
            if args[0] == "commit-tree":
                return "c0ffee00\n"
            return ""
        with mock.patch.object(promuovi, "albero_filtrato", return_value="albero1"), \
                mock.patch.object(promuovi, "_git", side_effect=git), \
                mock.patch("tools.promozione_elenco.modifiche", return_value=["X (#623)"]):
            promuovi.promuovi(pubblica=True)
        commit = [a for a in visti if a[0] == "commit-tree"][0]
        self.assertTrue(commit[commit.index("-m") + 1].startswith(f"Promozione da sviluppo {'ab12cd34' * 5}: PR 623"))


if __name__ == "__main__":
    unittest.main()
