import unittest

from tools import workspace


class ParseEditsFileInteroTest(unittest.TestCase):
    def test_file_intero_diventa_file_nuovo(self):
        edits = workspace.parse_edits("FILE: tools/x.py\n```python\nx = 1\n```\n")
        self.assertEqual([(e.path, e.search, e.replace) for e in edits], [("tools/x.py", "", "x = 1\n")])

    def test_search_replace_ha_la_precedenza(self):
        reply = ("FILE: a.py\n<<<<<<< SEARCH\nvecchio\n=======\nnuovo\n>>>>>>> REPLACE\n"
                 "FILE: b.py\n```\nintero\n```\n")
        edits = workspace.parse_edits(reply)
        self.assertEqual([e.path for e in edits], ["a.py"])

    def test_senza_blocchi_nessuna_modifica(self):
        self.assertEqual(workspace.parse_edits("solo parole"), [])


if __name__ == "__main__":
    unittest.main()
