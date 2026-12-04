import tempfile
import unittest
from pathlib import Path

from tools import workspace as w


class BlocchiInCodaTest(unittest.TestCase):
    def test_file_nuovo_diviso_in_piu_blocchi_si_somma(self):
        with tempfile.TemporaryDirectory() as t:
            edits = [w.Edit("index.html", "", "<html>\n<body>\n"), w.Edit("index.html", "", "<p>x</p>\n"),
                     w.Edit("index.html", "", "</body></html>\n")]
            files, errors = w.apply_edits_partial(Path(t), edits, [])
            self.assertEqual((files, errors), (["index.html"], []))
            self.assertEqual(Path(t, "index.html").read_text(), "<html>\n<body>\n<p>x</p>\n</body></html>\n")

    def test_stessa_cosa_con_apply_edits(self):
        with tempfile.TemporaryDirectory() as t:
            w.apply_edits(Path(t), [w.Edit("a.txt", "", "uno\n"), w.Edit("a.txt", "", "due\n")], [])
            self.assertEqual(Path(t, "a.txt").read_text(), "uno\ndue\n")

    def test_file_esistente_non_si_sovrascrive_con_search_vuoto(self):
        with tempfile.TemporaryDirectory() as t:
            Path(t, "a.txt").write_text("vecchio testo importante\n" * 8)
            files, errors = w.apply_edits_partial(Path(t), [w.Edit("a.txt", "", "nuovo\n")], [])
            self.assertEqual(files, [])
            self.assertEqual(len(errors), 1)
            self.assertEqual(Path(t, "a.txt").read_text(), "vecchio testo importante\n" * 8)

    def test_un_blocco_con_search_dopo_il_primo_funziona_ancora(self):
        with tempfile.TemporaryDirectory() as t:
            files, errors = w.apply_edits_partial(
                Path(t), [w.Edit("a.txt", "", "uno\ndue\n"), w.Edit("a.txt", "due", "tre")], [])
            self.assertEqual(errors, [])
            self.assertEqual(Path(t, "a.txt").read_text(), "uno\ntre\n")


if __name__ == "__main__":
    unittest.main()


class SalvaFileInterrottoTest(unittest.TestCase):
    def reply(self, righe):
        return "Ecco.\nFILE: index.html\n<<<<<<< SEARCH\n=======\n" + "\n".join(righe)

    def test_tiene_le_righe_scritte_e_butta_l_ultima_tagliata(self):
        righe = ["<p>riga %d</p>" % i for i in range(30)] + ["<p>riga tagl"]
        closed, path, tail = w.salvage_new_file(self.reply(righe))
        self.assertEqual(path, "index.html")
        self.assertIn("<p>riga 29</p>", closed)
        self.assertNotIn("riga tagl", closed)
        self.assertTrue(closed.rstrip().endswith(">>>>>>> REPLACE"))
        self.assertIn("<p>riga 29</p>", tail)
        edits = w.parse_edits(closed)
        self.assertEqual(len(edits), 1)

    def test_file_esistente_con_search_pieno_non_si_salva(self):
        r = "FILE: a.html\n<<<<<<< SEARCH\nvecchio\n=======\n" + "\n".join("x" for _ in range(30))
        self.assertIsNone(w.salvage_new_file(r))

    def test_blocco_chiuso_o_troppo_corto_non_si_tocca(self):
        chiuso = "FILE: a\n<<<<<<< SEARCH\n=======\nuno\n>>>>>>> REPLACE\n"
        self.assertIsNone(w.salvage_new_file(chiuso))
        self.assertIsNone(w.salvage_new_file(self.reply(["a", "b"])))

    def test_continuazione_si_somma_ma_ripartire_da_capo_sostituisce(self):
        with tempfile.TemporaryDirectory() as t:
            primo = "<!doctype html>\n<html>\n<head>\n<title>x</title>\n"
            w.apply_edits(Path(t), [w.Edit("i.html", "", primo), w.Edit("i.html", "", "<body>\nciao\n</body></html>\n")], [])
            self.assertEqual(Path(t, "i.html").read_text(), primo + "<body>\nciao\n</body></html>\n")
            w.apply_edits(Path(t), [w.Edit("j.html", "", primo), w.Edit("j.html", "", primo + "<body>nuovo</body>\n")], [])
            self.assertEqual(Path(t, "j.html").read_text(), primo + "<body>nuovo</body>\n")


class SviluppatoreContinuaTest(unittest.TestCase):
    def test_file_interrotto_poi_continuato_da_dove_si_era_fermato(self):
        from unittest import mock
        import orchestrator
        prima = "FILE: index.html\n<<<<<<< SEARCH\n=======\n" + "\n".join("<p>riga %d</p>" % i for i in range(40)) + "\n<p>tagl"
        seconda = ("FILE: index.html\n<<<<<<< SEARCH\n=======\n"
                   + "\n".join("<p>riga %d</p>" % i for i in range(40, 60)) + "\n>>>>>>> REPLACE\n")
        replies, calls = iter([prima, seconda]), []

        def fake(messages, project_context=None, **kwargs):
            calls.append(messages)
            return next(replies)

        with tempfile.TemporaryDirectory() as tmp:
            config = orchestrator.load_config(Path(tmp))
            config["memory"]["enabled"] = False
            nodes = orchestrator.HouseNodes(config)
            state = {**orchestrator.initial_state("Scrivi una pagina", "s"), "worktree": tmp,
                     "dev_task": "Scrivi index.html", "selection": {"files": [], "keywords": []}, "cycle": 1}
            with mock.patch.object(orchestrator, "call_free_model", fake), \
                    mock.patch.object(w, "commit_all", return_value="abc"):
                update = nodes.developer(state)
            testo = Path(tmp, "index.html").read_text()
        self.assertEqual(update["edit_error"], "")
        self.assertEqual(len(calls), 2)
        self.assertIn("<p>riga 0</p>", testo)
        self.assertIn("<p>riga 59</p>", testo)
        self.assertNotIn("tagl", testo)
        self.assertEqual(testo.count("<p>riga 39</p>"), 1)
