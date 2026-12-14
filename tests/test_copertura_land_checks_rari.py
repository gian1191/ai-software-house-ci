import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools import land_checks as lc


class TestRari(unittest.TestCase):
    def test_git_rifiuta_argomenti_strani(self):
        # G47: un argomento rifiutato non è «git ha risposto vuoto»: è un errore, e git non parte nemmeno.
        with mock.patch.object(lc.subprocess, "run") as lanciato, self.assertRaises(lc.GitNonLeggibile):
            lc.git("diff", "a b; rm")
        lanciato.assert_not_called()

    def test_argument_findings_file_non_python_valido(self):
        with tempfile.TemporaryDirectory() as d:
            vecchio = os.getcwd()
            os.chdir(d)
            self.addCleanup(os.chdir, vecchio)
            Path("rotto.py").write_text("def (:\n")
            self.assertEqual(lc.argument_findings("rotto.py", {}), [])

    def test_tool_findings_senza_file_python(self):
        self.assertEqual(lc.tool_findings(["a.txt"], {}), [])

    def test_tool_findings_strumento_mancante_e_note(self):
        with tempfile.TemporaryDirectory() as d:
            vecchio = os.getcwd()
            os.chdir(d)
            self.addCleanup(os.chdir, vecchio)
            Path("a.py").write_text("x = 1\n")
            mancante = mock.Mock(stderr="No module named ruff", stdout="")
            with mock.patch.object(lc.subprocess, "run", return_value=mancante), redirect_stdout(io.StringIO()) as out:
                self.assertEqual(lc.tool_findings(["a.py"], {"a.py": {1: "x = 1"}}), [])
            self.assertIn("strumento non installato", out.getvalue())
            nota = mock.Mock(stderr="", stdout="a.py:1: note: info\na.py:1: error: brutto")
            with mock.patch.object(lc.subprocess, "run", return_value=nota):
                trovati = lc.tool_findings(["a.py"], {"a.py": {1: "x = 1"}})
            self.assertEqual([t[2] for t in trovati], ["stile: error: brutto", "tipi: error: brutto"])

    def test_utf8_findings(self):
        with mock.patch.object(lc.controllo_utf8, "problema_file", side_effect=["BOM", ""]):
            self.assertEqual(lc.utf8_findings(["a", "b"]), [("a", 0, "codifica: BOM")])

    def test_main_senza_file_e_con_problemi(self):
        # G47: git risponde vuoto (nessun .gitattributes, nessun commit): la prova non dipende dal .git di chi la lancia.
        git_vuoto = mock.patch.object(lc, "git", return_value="")
        git_vuoto.start()
        self.addCleanup(git_vuoto.stop)
        with mock.patch.object(lc, "added_lines", return_value={}), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(lc.main("base"), 0)
        self.assertIn("nessun file modificato", out.getvalue())
        with mock.patch.object(lc, "added_lines", return_value={"a.txt": {1: "x"}}), \
                mock.patch.object(lc, "tool_findings", return_value=[]), \
                mock.patch.object(lc, "utf8_findings", return_value=[("a.txt", 0, "codifica: BOM")]), \
                mock.patch.object(lc, "rule_findings", return_value=[]), \
                mock.patch.object(lc, "argument_findings", return_value=[]), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(lc.main("base"), 1)
        self.assertIn("NON superati", out.getvalue())
        with mock.patch.object(lc, "added_lines", return_value={"a.txt": {1: "x"}}), \
                mock.patch.object(lc, "tool_findings", return_value=[]), \
                mock.patch.object(lc, "utf8_findings", return_value=[]), \
                mock.patch.object(lc, "rule_findings", return_value=[]), \
                mock.patch.object(lc, "argument_findings", return_value=[]), redirect_stdout(io.StringIO()):
            self.assertEqual(lc.main("base"), 0)


if __name__ == "__main__":
    unittest.main()
