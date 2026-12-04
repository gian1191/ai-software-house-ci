import unittest

from tools.test_rotti import suggerimento

USCITA = (
    "FAIL: test_vecchio (test_house.ResearchTest.test_vecchio)\nTraceback (most recent call last):\n"
    '  File "/x/worktree/tests/test_house.py", line 2073, in test_vecchio\n    self.assertTrue(x)\n'
    "AssertionError\n\n"
    "ERROR: test_due (test_altro.AltroTest.test_due)\nTraceback:\n"
    '  File "/x/worktree/tests/test_altro.py", line 10, in test_due\n    boom()\n'
)


class TestRottiTest(unittest.TestCase):
    def test_elenca_nome_file_e_riga(self):
        out = suggerimento(USCITA)
        self.assertIn("- test_vecchio (tests/test_house.py:2073)", out)
        self.assertIn("- test_due (tests/test_altro.py:10)", out)

    def test_vuoto(self):
        self.assertEqual(suggerimento(""), "")
        self.assertEqual(suggerimento("niente di riconoscibile"), "")


if __name__ == "__main__":
    unittest.main()
