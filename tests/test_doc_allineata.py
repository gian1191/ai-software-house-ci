import tempfile
import unittest
from pathlib import Path

from tools import doc_allineata, unione_pr


def repo_finto(citato: bool) -> Path:
    r = Path(tempfile.mkdtemp())
    (r / "tools" / "hooks").mkdir(parents=True)
    (r / "docs").mkdir()
    (r / "tools" / "uno.py").write_text("")
    (r / "tools" / "due.py").write_text("")
    (r / "tools" / "hooks" / "tre.py").write_text("")
    (r / "docs" / "A.md").write_text("`tools/uno.py` e `due.py`" + (" e `tools/hooks/tre.py`" if citato else ""))
    return r


class TestDocAllineata(unittest.TestCase):
    def test_segnala_il_modulo_non_citato(self):
        r = repo_finto(False)
        self.assertEqual(doc_allineata.non_citati(r), ["tools/hooks/tre.py"])
        self.assertIn("tools/hooks/tre.py", doc_allineata.controlla(r))

    def test_tutto_citato_nessun_avviso(self):
        self.assertEqual(doc_allineata.controlla(repo_finto(True)), "")

    def test_esito_sempre_zero_e_scrive_il_file(self):
        r = repo_finto(False)
        self.assertEqual(doc_allineata.main(["x"], r), 0)
        self.assertTrue((r / "runs" / "doc-non-allineata.txt").is_file())

    def test_la_casa_lo_lancia_dopo_la_pubblicazione(self):
        nomi = [p["nome"] for p in unione_pr.passi_pr(5, "claude/x", "/r", "R")]
        self.assertLess(nomi.index("pubblica"), nomi.index("documentazione allineata"))
        self.assertLess(nomi.index("documentazione allineata"), nomi.index("chiudi la richiesta"))

    def test_scrivi_genera_l_elenco_e_poi_tutto_e_citato(self):
        r = repo_finto(False)
        (r / "tools" / "uno.py").write_text('"""Fa la prima cosa.\n\nAltro."""\n')
        self.assertEqual(doc_allineata.main(["x", "--scrivi"], r), 0)
        self.assertEqual(doc_allineata.main(["x", "--boh"], r), 2)
        testo = (r / doc_allineata.ELENCO).read_text()
        self.assertIn("| `tools/uno.py` | Fa la prima cosa. |", testo)
        self.assertIn("`tools/hooks/tre.py`", testo)
        self.assertEqual(doc_allineata.controlla(r), "")

    def test_segnala_i_file_nominati_che_non_esistono(self):
        r = repo_finto(True)
        (r / "docs" / "B.md").write_text("vedi `tools/sparito.py` e `tools/uno.py`")
        self.assertEqual(doc_allineata.riferimenti_rotti(r), ["tools/sparito.py (in docs/B.md)"])
        self.assertIn("non esistono più", doc_allineata.controlla(r))
        (r / "docs" / "proposta-x.md").write_text("`tools/ipotetico.py`")
        self.assertEqual(len(doc_allineata.riferimenti_rotti(r)), 1)


if __name__ == "__main__":
    unittest.main()
