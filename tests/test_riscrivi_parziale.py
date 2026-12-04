import unittest

from tools.riscrivi_parziale import percorsi_falliti


class RiscriviParzialeTest(unittest.TestCase):
    def test_search_non_corrisponde(self):
        err = "in src/a.py il blocco SEARCH non corrisponde al codice:\nx = 1"
        self.assertEqual(percorsi_falliti([err]), ["src/a.py"])

    def test_file_non_esiste_o_esiste_gia(self):
        self.assertEqual(percorsi_falliti(["b.py non esiste", "c.py esiste già: usa un blocco SEARCH"]),
                         ["b.py", "c.py"])

    def test_doppioni_e_lista_vuota(self):
        err = "in a.py il blocco SEARCH non corrisponde al codice:\nx"
        self.assertEqual(percorsi_falliti([err, "a.py non esiste", err]), ["a.py"])
        self.assertEqual(percorsi_falliti([]), [])

    def test_messaggi_reali_di_workspace(self) -> None:
        import tempfile
        from pathlib import Path
        from tools import workspace
        with tempfile.TemporaryDirectory() as t:
            wt = Path(t)
            (wt / "a.py").write_text("x = 1\nx = 1\n")
            (wt / "b.py").write_text("y = 2\n")
            doppio = workspace.Edit("a.py", "x = 1", "x = 3")  # compare 2 volte
            sbagliato = workspace.Edit("b.py", "zzz", "w")
            buono = workspace.Edit("b.py", "y = 2", "y = 5")
            _, errors = workspace.apply_edits_partial(wt, [doppio, sbagliato, buono], [])
            self.assertEqual(percorsi_falliti(errors), ["a.py", "b.py"])
            rejected: list[str] = []
            workspace.parse_edits("FILE: c.py\n<<<<<<< SEARCH\nA\n=======\nB\n<<<<<<< SEARCH\n=======\nC\n>>>>>>> REPLACE\n", rejected)
            self.assertEqual(percorsi_falliti(rejected), ["c.py"])

    def test_orchestrator_riscrive_solo_i_file_falliti(self) -> None:
        import inspect
        import orchestrator
        src = inspect.getsource(orchestrator)
        self.assertIn("if not candidati and not files:", src)
        self.assertNotIn("candidati |= ", src)


if __name__ == "__main__":
    unittest.main()
