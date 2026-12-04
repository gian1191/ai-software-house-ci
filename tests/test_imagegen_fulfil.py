"""fulfil_image_requests: percorsi ammessi, nessuna sovrascrittura, nessun errore verso la sessione."""
import tempfile
import unittest
from pathlib import Path

from tools.imagegen import fulfil_image_requests


class TestFulfilImageRequests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.calls = []

    def fake(self, prompt, dest):
        self.calls.append((prompt, Path(dest)))
        Path(dest).parent.mkdir(parents=True, exist_ok=True)
        Path(dest).write_bytes(b"\xff\xd8\xff")

    def test_crea_il_file_dentro_il_worktree(self):
        out = fulfil_image_requests(self.root, [("assets/hero.jpg", "a quiet harbour at dawn")], generate_fn=self.fake)
        self.assertEqual(out, ["creata assets/hero.jpg"])
        self.assertTrue((self.root / "assets" / "hero.jpg").is_file())
        self.assertIn("no text, no watermark", self.calls[0][0])

    def test_cartelle_ed_estensioni_non_ammesse(self):
        reqs = [("src/hero.jpg", "x" * 10), ("assets/run.py", "x" * 10), ("hero.jpg", "x" * 10)]
        out = fulfil_image_requests(self.root, reqs, generate_fn=self.fake)
        self.assertTrue(all(line.startswith("saltata") for line in out), out)
        self.assertEqual(self.calls, [])

    def test_non_esce_dal_progetto(self):
        out = fulfil_image_requests(self.root, [("assets/../../x.jpg", "x" * 10), ("/etc/x.jpg", "x" * 10)],
                                    generate_fn=self.fake)
        self.assertTrue(all(line.startswith("saltata") for line in out), out)
        self.assertEqual(self.calls, [])

    def test_non_sovrascrive(self):
        (self.root / "assets").mkdir()
        (self.root / "assets" / "hero.jpg").write_bytes(b"old")
        out = fulfil_image_requests(self.root, [("assets/hero.jpg", "x" * 10)], generate_fn=self.fake)
        self.assertIn("file esistente", out[0])
        self.assertEqual((self.root / "assets" / "hero.jpg").read_bytes(), b"old")

    def test_errore_di_rete_non_solleva(self):
        def boom(prompt, dest):
            raise OSError("rete assente")
        out = fulfil_image_requests(self.root, [("images/a.png", "x" * 10)], generate_fn=boom)
        self.assertTrue(out[0].startswith("saltata images/a.png"))

    def test_rispetta_max_images(self):
        reqs = [(f"assets/{i}.jpg", "x" * 10) for i in range(6)]
        self.assertEqual(len(fulfil_image_requests(self.root, reqs, max_images=3, generate_fn=self.fake)), 3)


if __name__ == "__main__":
    unittest.main()
