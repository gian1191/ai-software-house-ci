import unittest

from tools import research


class TestLimiteVideo(unittest.TestCase):
    def test_numero_scritto_dall_utente_vince(self):
        ask = lambda messages, **kw: '{"max_video": 10}'  # noqa: E731
        plan = research.make_plan("Vedi https://www.youtube.com/@x/videos, al massimo 30 video", ask)
        self.assertEqual(plan["max_video"], 30)

    def test_senza_numero_resta_quello_del_modello(self):
        ask = lambda messages, **kw: '{"max_video": 7}'  # noqa: E731
        plan = research.make_plan("Vedi https://www.youtube.com/@x/videos", ask)
        self.assertEqual(plan["max_video"], 7)


if __name__ == "__main__":
    unittest.main()
