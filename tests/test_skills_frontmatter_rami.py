"""Copertura di tools/skills.py: frontmatter rotto, elenchi YAML, file illeggibili, ricerca su Chroma, render."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools import skills


class FrontmatterTest(unittest.TestCase):
    def test_senza_trattini_iniziali(self):
        self.assertEqual(skills._parse_frontmatter("ciao"), (None, "ciao"))

    def test_senza_a_capo_dopo_i_trattini(self):
        self.assertEqual(skills._parse_frontmatter("---"), (None, "---"))

    def test_senza_chiusura(self):
        testo = "---\nname: x\nsenza chiusura"
        self.assertEqual(skills._parse_frontmatter(testo), (None, testo))

    def test_elenco_su_piu_righe_e_valori_in_parentesi(self):
        testo = "---\nname: x\nroles:\n  - QA\n  - 'Dev'\ntags: [a, 'b']\nvuoto:\n---\ncorpo\n"
        meta, corpo = skills._parse_frontmatter(testo)
        self.assertEqual(meta["roles"], ["QA", "Dev"])
        self.assertEqual(meta["tags"], ["a", "b"])
        self.assertNotIn("vuoto", meta)
        self.assertEqual(corpo, "corpo\n")


class ParseCaricaTest(unittest.TestCase):
    def test_parse_senza_frontmatter_o_senza_descrizione(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = Path(tmp) / "a.md"
            a.write_text("niente", encoding="utf-8")
            b = Path(tmp) / "b.md"
            b.write_text("---\nname: b\n---\ncorpo", encoding="utf-8")
            self.assertIsNone(skills.parse(a))
            self.assertIsNone(skills.parse(b))

    def test_load_salta_i_file_illeggibili(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.md").write_text("---\nname: a\ndescription: d\n---\nx", encoding="utf-8")
            with mock.patch.object(skills, "parse", side_effect=OSError("no")), self.assertLogs("skills", "WARNING"):
                self.assertEqual(skills.load([tmp]), {})

    def test_load_salta_le_skill_senza_frontmatter(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.md").write_text("niente", encoding="utf-8")
            self.assertEqual(skills.load([tmp, Path(tmp) / "non-esiste"]), {})


class RoleRenderTest(unittest.TestCase):
    def test_skill_senza_ruoli_vale_per_tutti(self):
        self.assertTrue(skills.for_role({"roles": []}, "QA_Agent"))

    def test_render_vuoto_e_troncato(self):
        self.assertEqual(skills.render([]), "")
        grandi = [{"name": "uno", "body": "riga\n" * 50, "casa": True}, {"name": "due", "body": "x", "casa": True}]
        testo = skills.render(grandi, max_chars=60)
        self.assertTrue(testo.startswith("Skill da seguire:"))
        self.assertLessEqual(len(testo), 60)
        self.assertNotIn("## due", testo)


class ChromaTest(unittest.TestCase):
    CAND = [{"hash": "h1", "name": "uno", "description": "d1"}, {"hash": "h2", "name": "due", "description": "d2"}]

    def test_senza_collezione_torna_none(self):
        self.assertIsNone(skills._chroma_rank(self.CAND, "q", {}, 1.0))

    def test_ricerca_aggiunge_le_mancanti_e_filtra_per_distanza(self):
        coll = mock.Mock()
        coll.get.return_value = {"ids": ["h1"]}
        coll.query.return_value = {"ids": [["h2", "h1", "zz"]], "distances": [[0.2, 2.0, 0.1]]}
        with mock.patch.object(skills.memory, "_get_collection", return_value=coll):
            risultato = skills._chroma_rank(self.CAND, "q", {"url": "http://x"}, 1.3)
        self.assertEqual([s["name"] for s in risultato], ["due"])
        coll.add.assert_called_once()

    def test_errore_di_chroma_usa_le_parole_chiave(self):
        coll = mock.Mock()
        coll.get.side_effect = RuntimeError("giù")
        with mock.patch.object(skills.memory, "_get_collection", return_value=coll), self.assertLogs("skills", "WARNING"):
            self.assertIsNone(skills._chroma_rank(self.CAND, "q", {"url": "http://x"}, 1.3))

    def test_select_ripiega_sulle_parole_chiave(self):
        elenco = {"uno": {"name": "uno", "description": "sicurezza pagine", "roles": [], "hash": "h1", "body": ""}}
        with mock.patch.object(skills, "_chroma_rank", return_value=None):
            scelte = skills.select(elenco, "sicurezza delle pagine", "QA", memory_cfg={"url": "x"})
        self.assertEqual([s["name"] for s in scelte], ["uno"])
        self.assertEqual(skills.select(elenco, "q", "QA", k=0), [])


if __name__ == "__main__":
    unittest.main()
