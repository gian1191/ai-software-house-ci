import tempfile
import unittest
from pathlib import Path

from tools import visual_office


class TestFileDefinitivi(unittest.TestCase):
    """Tab File: solo i file definitivi per l'utente finale, non quelli di lavoro."""

    def listed(self, files: list[str], mtimes: dict[str, float] | None = None) -> set[str]:
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "s1"
            for rel in files:
                path = base / rel
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("x")
                if mtimes and rel in mtimes:
                    import os
                    os.utime(path, (mtimes[rel], mtimes[rel]))
            return {f["path"] for f in visual_office.session_files(Path(tmp), "s1")}

    def test_sito_e_rapporto_si_vedono(self):
        found = self.listed(["worktree/index.html", "worktree/style.css", "worktree/assets/hero.png", "worktree/LEGGIMI.md",
                             "rapporto-finale.md", "sito.zip"])
        self.assertEqual(found, {"worktree/index.html", "worktree/style.css", "worktree/assets/hero.png",
                                 "worktree/LEGGIMI.md", "rapporto-finale.md", "sito.zip"})

    def test_file_di_lavoro_non_si_vedono(self):
        found = self.listed(["checklist.md", "log.txt", "screens/screen-20261021-165601.png", "ricerca/piano.json",
                             "worktree/tests/a.js", "worktree/app.test.js", "worktree/docs/guida.md", "worktree/screen-prova.png",
                             "worktree/package.json", "worktree/LICENSE", "worktree/main.py", "worktree/checklist.html",
                             "note-interne.md", "finished"])
        self.assertEqual(found, set())

    def test_versioni_con_timestamp_restano_solo_l_ultima_o_la_pulita(self):
        found = self.listed(["worktree/pagina-20261029-100000.html", "worktree/pagina-20261029-110000.html",
                             "worktree/home-20261029-100000.html", "worktree/home.html"],
                            {"worktree/pagina-20261029-100000.html": 100, "worktree/pagina-20261029-110000.html": 200})
        self.assertEqual(found, {"worktree/pagina-20261029-110000.html", "worktree/home.html"})

    def test_il_download_rispetta_lo_stesso_criterio(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "s1"
            (base / "worktree").mkdir(parents=True)
            (base / "worktree" / "index.html").write_text("x")
            (base / "worktree" / "debug.log.txt").write_text("x")
            (base / "checklist.md").write_text("x")
            self.assertIsNotNone(visual_office.resolve_session_file(Path(tmp), "s1", "worktree/index.html"))
            self.assertIsNone(visual_office.resolve_session_file(Path(tmp), "s1", "checklist.md"))
            self.assertIsNone(visual_office.resolve_session_file(Path(tmp), "s1", "worktree/debug.log.txt"))


if __name__ == "__main__":
    unittest.main()
