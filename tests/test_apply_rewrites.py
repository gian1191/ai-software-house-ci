import tempfile
import unittest
from pathlib import Path

from tools import workspace


class ApplyRewritesTest(unittest.TestCase):
    def test_sostituisce_solo_i_file_richiesti(self):
        with tempfile.TemporaryDirectory() as tmp:
            wt = Path(tmp)
            (wt / "index.html").write_text("vecchio")
            (wt / "altro.txt").write_text("intatto")
            edits = [workspace.Edit("index.html", "", "nuovo"), workspace.Edit("altro.txt", "", "x")]
            files = workspace.apply_rewrites(wt, edits, {"index.html"}, [])
            self.assertEqual(files, ["index.html"])
            self.assertEqual((wt / "index.html").read_text(), "nuovo")
            self.assertEqual((wt / "altro.txt").read_text(), "intatto")

    def test_ignora_blocchi_con_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            wt = Path(tmp)
            (wt / "a.txt").write_text("v")
            files = workspace.apply_rewrites(wt, [workspace.Edit("a.txt", "v", "w")], {"a.txt"}, [])
            self.assertEqual(files, [])
            self.assertEqual((wt / "a.txt").read_text(), "v")


if __name__ == "__main__":
    unittest.main()
