"""L'hook main_protetto non lascia cancellare main, master e sviluppo."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "hooks"))
import main_protetto as mp  # noqa: E402


class TestCancellaProtetti(unittest.TestCase):
    def blocca(self, comando):
        r = mp.decidi(comando, "ai/x")
        return bool(r) and r[1] == mp.MOTIVO_CANCELLA

    def test_bloccati(self):
        for c in ("git push origin --delete sviluppo", "git push origin -d main", "git push origin :sviluppo",
                  "git push --delete origin refs/heads/sviluppo", "git branch -D sviluppo",
                  "git branch -d main", "cd x && git push origin --delete master"):
            self.assertTrue(self.blocca(c), c)

    def test_permessi(self):
        for c in ("git push origin --delete ai/x", "git branch -D ai/x", "git push origin ai/x", "git branch sviluppo"):
            self.assertFalse(self.blocca(c), c)


if __name__ == "__main__":
    unittest.main()
