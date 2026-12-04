"""Il nome del tema che arriva da fuori non deve mai finire negli argomenti di git se non è valido."""
import unittest
from unittest import mock

from tools import pr_solo_vuoti


class TemaSicuroTest(unittest.TestCase):
    def test_temi_non_validi_non_chiamano_git(self):
        for tema in ["--output=/tmp/x", "-x", "a b", "a..b", "", "a;b", "a\nb", "a" * 200]:
            with self.subTest(tema=tema), mock.patch.object(pr_solo_vuoti, "_git") as git:
                self.assertFalse(pr_solo_vuoti.solo_file_vuoti("/x", tema))
                git.assert_not_called()

    def test_tema_valido_chiama_git_come_prima(self):
        with mock.patch.object(pr_solo_vuoti, "_git", return_value=b"") as git:
            self.assertFalse(pr_solo_vuoti.solo_file_vuoti("/x", "pr-522"))
            git.assert_called_once()
            self.assertIn("origin/main...ai/pr-522", git.call_args.args)


if __name__ == "__main__":
    unittest.main()
