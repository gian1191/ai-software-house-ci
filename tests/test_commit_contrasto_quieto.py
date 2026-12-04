"""La riparazione automatica del contrasto non si ferma se il commit non riesce."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import orchestrator


class TestCommitContrastoQuieto(unittest.TestCase):
    def test_commit_che_fallisce_non_blocca(self):
        root = Path(tempfile.mkdtemp())
        (root / "index.html").write_text("<html><body>ciao</body></html>")
        with mock.patch("tools.sanitize.sanitize_invented", return_value=0), \
                mock.patch("tools.sanitize.ensure_html_lang", return_value=False), \
                mock.patch("tools.render_check.render_problems", side_effect=[["testo poco leggibile"], []]), \
                mock.patch("tools.render_check.repair_contrast", return_value=3), \
                mock.patch.object(orchestrator.workspace, "commit_all", side_effect=RuntimeError("git rotto")):
            gaps = orchestrator.frontend_gaps("pagina", root)
        self.assertFalse(any("poco leggibile" in g for g in gaps))


if __name__ == "__main__":
    unittest.main()
